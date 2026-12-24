"""Raw frames in the public bucket -> volume, on one graphics card or on the processor, without storing the raw data.

One group of reading processes fills the buffers in turn while the slices of the one before are computed, so reading and computing overlap."""
from __future__ import annotations

import queue
import threading
import time
from functools import partial

import numpy as np

from .geometry import COLS, DARKS, FLATS, PROJECTIONS, Scan
from .reader import Reader
from .store import Npy, OmeZarr

VOXEL_UM = 7.91
GAIN, AIR = 212.0, 100.0      # stored value = attenuation in 1/cm * GAIN + AIR, cut to 1..255 (0 means: not covered)


class SliceSmoother:
    """Gaussian along z over a stream of slices; at the ends the outermost slice is repeated"""

    def __init__(self, sigma: float, emit):
        self.radius = 5 if sigma > 0 else 0
        k = np.arange(-self.radius, self.radius + 1)
        kernel = np.exp(-0.5 * (k / max(sigma, 1e-6)) ** 2)
        self.kernel, self.emit, self.window = kernel / kernel.sum(), emit, []      # window: [z, image, already written]

    def push(self, z: int, image) -> None:
        if self.window and z != self.window[-1][0] + 1:
            self.flush()
        self.window.append([z, image, False])
        self._advance(last=False)

    def flush(self) -> None:
        self._advance(last=True)
        self.window.clear()

    def _advance(self, last: bool) -> None:
        W, R = self.window, self.radius
        while True:
            k = next((i for i, w in enumerate(W) if not w[2]), None)
            if k is None or (not last and k + R >= len(W)):
                return
            image = sum(float(self.kernel[j]) * W[min(max(k + j - R, 0), len(W) - 1)][1] for j in range(2 * R + 1)) if R else W[k][1]
            self.emit(W[k][0], image)
            W[k][2] = True
            while len(W) > 2 * R + 1 and W[R][2]:
                W.pop(0)


def rebuild(scan: Scan, box: tuple[int, int, int, int, int, int], out: str, sigma: float = 1.2, batch: int = 128, processes: int = 8, threads: int = 16, slices_at_once: int = 4, frames: str = "all", device: str | None = None, buffers: int = 3, log=partial(print, flush=True)) -> np.ndarray:
    """writes ``out`` and returns its middle slice"""
    z0, z1, y0, y1, x0, x1 = box
    used = {"all": np.arange(PROJECTIONS), "even": np.arange(0, PROJECTIONS, 2), "odd": np.arange(1, PROJECTIONS, 2)}[frames]
    margin = 5 if sigma > 0 else 0
    batches = scan.batches(z0 - margin, z1 + margin, batch)
    size = (batch + 48) * COLS * 2 * 2 * (len(used) + len(DARKS) + len(FLATS)) + 16 * COLS * 2 * (PROJECTIONS // 8 + 200)
    reader = Reader(buffers, size, processes, threads)      # forks, therefore before anything touches the GPU

    import torch

    from .backproject import BackProjector
    from .views import Views

    device = device or ("cuda" if torch.cuda.is_available() else "cpu")
    projector = BackProjector((y0, y1, x0, x1), (scan.cy, scan.cx), sigma, device)
    views = Views(scan, projector, used, slices_at_once)
    shape = (z1 - z0, y1 - y0, x1 - x0)
    store = Npy(out, shape) if out.endswith(".npy") else OmeZarr(out, shape, VOXEL_UM, (z0, y0, x0))
    plans = [views.plan(row, heights) for _, row, heights in batches]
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
        if z0 <= z < z1:
            grey = (image * GAIN + AIR).round().clamp(1, 255).to(torch.uint8).cpu().numpy()
            to_disk.put((z - z0, grey))
            if z == (z0 + z1) // 2:
                middle.append(grey)

    smoother = SliceSmoother(sigma, emit)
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
    start, total = time.time(), 0
    for z, _, _ in batches:
        got = ready.get()
        if isinstance(got, Exception):
            raise got
        n, reading = got
        t = time.time()
        if trouble:
            raise trouble[0]
        for j, image in views.slices(memoryview(reader.buffers[n % buffers])[: jobs[n][1]], plans[n]):
            smoother.push(int(z[j]), image)
        free.release()
        total += jobs[n][1]
        parts = ", ".join(f"{k} {v:.0f} s" for k, v in views.seconds.items())
        log(f"slices {z[0]}-{z[-1]}: read {jobs[n][1] / 1e9:.1f} GB in {reading:.0f} s, computed in {time.time() - t:.0f} s ({parts}); {total / 1e9:.0f} GB after {time.time() - start:.0f} s")
    smoother.flush()
    to_disk.put(None)
    writer.join()
    if trouble:
        raise trouble[0]
    store.finish()
    reader.close()
    log(f"done: {out} {shape} in {time.time() - start:.0f} s")
    return middle[0]
