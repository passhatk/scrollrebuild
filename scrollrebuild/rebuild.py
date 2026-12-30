"""Raw frames in the public bucket -> volume, on one graphics card or on the processor, without storing the raw data.

One group of reading processes fills the buffers in turn while the slices of the one before are computed, so reading and computing overlap."""
from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass
from functools import partial

import numpy as np

from .geometry import COLS, DARKS, FLATS, PROJECTIONS, Scan
from .phase import PhaseFilter
from .reader import Reader
from .store import Npy, OmeZarr

VOXEL_UM = 7.91


@dataclass(frozen=True)
class Recipe:
    """How views become voxels.  Stored value = attenuation (1/cm) * gain + air, cut to 1..255 (0 means: not covered)."""

    sigma: float = 1.2             # Gaussian in voxels, in all directions
    delta_beta: float = 0.0        # Paganin's phase filter, see phase.py
    gain: float = 212.0
    air: float = 100.0

    @property
    def scale(self) -> str:
        """kept with every block; ``sheets.Volume`` reads the grey value of air from it"""
        return f"attenuation (1/cm) x {self.gain:g} + {self.air:g}, 0: not covered"

    @property
    def beyond(self) -> int:
        """detector rows that a batch needs on both sides"""
        return PhaseFilter(self.delta_beta).rows if self.delta_beta else 0


SMOOTH = Recipe()
PUBLISHED = Recipe(sigma=0.0, delta_beta=80.0, gain=425.0, air=63.75)      # volume 20261206143101 of PHerc0172: 0 to 255 is -0.15 to 0.45 per cm
RECIPES = {"smooth": SMOOTH, "published": PUBLISHED}


class Stack:
    """Slices arrive in rising order and leave combined along z: smoothed by a Gaussian, and, where the scroll leaned in the scanner, cut at that lean.
    ``climb`` holds for every pixel by how many slices lower it has to be cut.  Beyond the ends the outermost slice is repeated."""

    def __init__(self, sigma: float, first: int, end: int, emit, climb=None):
        self.sigma, self.next, self.end, self.emit, self.climb = sigma, first, end, emit, climb
        self.low, self.high = reach(sigma, climb)
        self.window: dict[int, object] = {}

    def weight(self, distance):
        """of a slice that lies ``distance`` slices from the wanted place, a number or a map"""
        import torch

        d = torch.as_tensor(distance, dtype=torch.float32)
        if self.sigma > 0:
            return torch.exp(-0.5 * (d / self.sigma) ** 2) * (d.abs() < 5.5)
        return torch.sinc(d) * torch.sinc(d / 3) * (d.abs() < 3)          # Lanczos: keeps the detail between two slices

    def push(self, z: int, image) -> None:
        self.window[z] = image
        while self.next < self.end and z >= self.next + self.high:
            self._cut()

    def flush(self) -> None:
        while self.next < self.end:
            self._cut()
        self.window.clear()

    def _cut(self) -> None:
        lowest, highest = min(self.window), max(self.window)
        if self.low == self.high == 0:
            image = self.window[self.next]
        else:
            image = total = 0
            for k in range(self.next + self.low, self.next + self.high + 1):
                w = self.weight(k - self.next if self.climb is None else k - self.next + self.climb)
                image, total = image + w * self.window[min(max(k, lowest), highest)], total + w
            image = image / total
        self.emit(self.next, image)
        self.next += 1
        for z in [z for z in self.window if z < self.next + self.low and z < highest]:
            del self.window[z]


def reach(sigma: float, climb) -> tuple[int, int]:
    """how many slices below and above the wanted one are needed"""
    if climb is None:
        return (-5, 5) if sigma > 0 else (0, 0)
    radius = 5 if sigma > 0 else 3
    return int(np.floor(-float(climb.max()))) - radius, int(np.ceil(-float(climb.min()))) + radius


def cuts(scan: Scan, box: tuple[int, int, int, int, int, int], sigma: float) -> list[tuple]:
    """the parts of a scroll that a box touches: (that part alone, its climb over the box, first slice, end, slices needed below and above)"""
    z0, z1, y0, y1, x0, x1 = box
    y, x = np.arange(y0, y1, dtype="f4")[:, None], np.arange(x0, x1, dtype="f4")[None]
    out = []
    for part, lean, a, b in scan.stretches(z0, z1):
        climb = scan.climb(lean, y, x).astype("f4") if any(lean) else None
        out.append((part, climb, a, b, *reach(sigma, climb)))
    return out


def to_compute(scan: Scan, box: tuple[int, int, int, int, int, int], sigma: float) -> int:
    """slices that one part of the scroll has to be computed at for this box, at most"""
    return max(b + high - a - low for _, _, a, b, low, high in cuts(scan, box, sigma))


def one_by_one(batch: int, box: tuple[int, int, int, int, int, int]) -> bool:
    """Where two rows of tiles saw the same slices, they are read one after the other, and the slices from the first wait for the second.  Whole
    cross-sections would take too much memory for that: there both rows are read at once and go into one back-projection."""
    return batch * (box[3] - box[2]) * (box[5] - box[4]) * 4 < 2.2e9


def rebuild(scan: Scan, box: tuple[int, int, int, int, int, int], out: str, recipe: Recipe = SMOOTH, batch: int = 128, processes: int = 8, threads: int = 16, slices_at_once: int = 4, frames: str = "all", rows: str = "all", device: str | None = None, buffers: int = 3, log=partial(print, flush=True), about: dict | None = None) -> np.ndarray:
    """writes ``out`` and returns its middle slice; ``rows``: of tiles, "all" that saw a slice or only the "best"; ``about`` is stored with a zarr"""
    z0, z1, y0, y1, x0, x1 = box
    used = {"all": np.arange(PROJECTIONS), "even": np.arange(0, PROJECTIONS, 2), "odd": np.arange(1, PROJECTIONS, 2)}[frames]
    parts = cuts(scan, box, recipe.sigma)                   # lower and upper part of a scroll are cut each for itself
    batches = [(k, *found, False) for k, (part, _, a, b, low, high) in enumerate(parts) for found in part.batches(a + low, b + high, batch, rows)]
    if one_by_one(batch, box):
        batches = [(k, z, [sight], n > 1) for k, z, sights, _ in batches for n, sight in zip(range(len(sights), 0, -1), sights)]       # n > 1: more to come
    phase = PhaseFilter(recipe.delta_beta) if recipe.delta_beta else None
    size = (batch + 48 + (2 * phase.rows if phase else 0)) * COLS * 2 * 2 * (len(used) + len(DARKS) + len(FLATS)) + 16 * COLS * 2 * (PROJECTIONS // 8 + 200)
    reader = Reader(buffers, size * max(len(sights) for _, _, sights, _ in batches), processes, threads)      # forks, therefore before anything touches the GPU

    import torch

    from .backproject import BackProjector
    from .views import Views

    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    projector = BackProjector((y0, y1, x0, x1), (scan.cy, scan.cx), recipe.sigma, device)
    views = Views(scan, projector, used, slices_at_once, phase)
    shape = (z1 - z0, y1 - y0, x1 - x0)
    store = Npy(out, shape) if out.endswith(".npy") else OmeZarr(out, shape, VOXEL_UM, (z0, y0, x0), about=about)
    plans = [[views.plan(*sight) for sight in sights] for _, _, sights, _ in batches]
    jobs = [views.jobs(p) for p in plans]
    log(f"reading {sum(n for _, n in jobs) / 1e9:.1f} GB of raw frames, which are not stored; the volume has {np.prod(shape) / 1e9:.2f} GB before compression")

    to_disk: queue.Queue = queue.Queue(48)

    trouble: list[Exception] = []

    def write() -> None:
        while (item := to_disk.get()) is not None:
            if not trouble:
                try:
                    store.put(*item)
                except Exception as e:      # a full disk, for instance: keep emptying the queue, and let the main loop stop
                    trouble.append(e)

    writer = threading.Thread(target=write, daemon=True)
    writer.start()

    middle = []

    def emit(z: int, image) -> None:
        grey = (image * recipe.gain + recipe.air).round().clamp(1, 255).to(torch.uint8).cpu().numpy()
        to_disk.put((z - z0, grey))
        if z == (z0 + z1) // 2:
            middle.append(grey)

    stacks = [Stack(recipe.sigma, a, b, emit, None if climb is None else torch.as_tensor(climb, device=device)) for _, climb, a, b, _, _ in parts]
    ready: queue.Queue = queue.Queue(2)
    free = threading.Semaphore(max(buffers - 1, 1))      # batches that may be read or waiting at the same time

    def feed() -> None:
        try:
            for n, (todo, _) in enumerate(jobs):
                free.acquire()
                t = time.time()
                reader.start(n % buffers, todo)
                reader.wait()
                ready.put((n, time.time() - t))
        except Exception as e:      # the main loop waits for this queue, so it has to hear of every failure
            ready.put(e)

    threading.Thread(target=feed, daemon=True).start()
    start, total, waiting = time.time(), 0, {}
    for at, (part, z, _, more) in enumerate(batches):
        got = ready.get()
        if isinstance(got, Exception):
            raise got
        n, reading = got
        t = time.time()
        if trouble:
            raise trouble[0]
        for j, image in views.slices(memoryview(reader.buffers[n % buffers])[: jobs[n][1]], plans[n]):
            image = image + waiting.pop(int(z[j]), 0)
            if more:
                waiting[int(z[j])] = image
            else:
                stacks[part].push(int(z[j]), image)
        if at + 1 == len(batches) or batches[at + 1][0] != part:
            stacks[part].flush()
        free.release()
        total += jobs[n][1]
        parts = ", ".join(f"{k} {v:.0f} s" for k, v in views.seconds.items())
        log(f"slices {z[0]}-{z[-1]}: read {jobs[n][1] / 1e9:.1f} GB in {reading:.0f} s, computed in {time.time() - t:.0f} s ({parts}); {total / 1e9:.0f} GB after {time.time() - start:.0f} s")
    to_disk.put(None)
    writer.join()
    if trouble:
        raise trouble[0]
    store.finish()
    reader.close()
    log(f"done: {out} {shape} in {time.time() - start:.0f} s")
    return middle[0]
