"""One slice, or one window of it, with numpy and FINUFFT alone: no PyTorch, no graphics card, 250 to 400 MB of raw data.

The same calculation as in ``views.py`` and ``backproject.py`` for a single height.  What makes it light is the choice of the views: the shadow of a
small window falls on one detector tile at most angles.  Those views are read in full number.  The other tile only touches the window through the
smooth tail of the filter, and one view in sixteen is enough for that."""
from __future__ import annotations

import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import bucket
from .geometry import COLS, FIRST_FRAME, FRAME_STRIDE, PAD, PIXEL_CM, PROJECTIONS, ROWS, U_LEFT, Scan, blend_weights, ramp_filter, shadow, smoothstep

GAIN, AIR = 212.0, 100.0          # grey value = attenuation in 1/cm * GAIN + AIR, as in the volumes
FAR, OUTER = 16, 48               # one view in so many for a tile that the window's shadow misses, and for the outermost tile
DARKS, FLATS = np.arange(5, 100, 10), np.arange(101, 200, 4)
FIELD = (-512, 8704)              # x and y of a whole slice


class Tile:
    """What one detector tile adds to the views of one height: which raw rows are needed, and the weights that turn them into line integrals."""

    def __init__(self, scan: Scan, row, k: int, height: float, u: np.ndarray, weights: np.ndarray, sigma: float):
        lit = np.where(weights[k] > 0)[0]
        self.key, self.k, self.first = row.tiles[k].key, k, int(u[lit[0]])
        span = slice(lit[0], lit[-1] + 1)
        self.weight = weights[k, span].astype("f4")
        self.distance = u[span]
        axis, shift = row.tiles[k].axis, row.tiles[k].z0 - row.height if k < 2 else 0.0
        column, line = (a[0] for a in scan.map.raw_position(axis, np.array([height - shift]), u[span]))
        self.columns = column = np.clip(column, 1, COLS - 3)
        if k < 2:
            self.row0, self.row1 = max(int(np.floor(line.min())) - 3, 0), min(int(np.floor(line.max())) + 5, ROWS)
        else:                     # case and air only: four rows from the middle of the detector will do
            middle = int(np.clip(np.round(line.mean()), 260, 1890))
            self.row0, self.row1 = middle - 2, middle + 2
        self.at = np.interp(np.arange(COLS), column, line)        # detector row that belongs to every raw column
        self.sigma = sigma
        whole = np.floor(column).astype(int)
        f = (column - whole).astype("f4")
        self.index = whole[:, None] + np.arange(-1, 3)            # cubic interpolation along the row
        self.taps = np.stack([-0.5 * f + f**2 - 0.5 * f**3, 1 - 2.5 * f**2 + 1.5 * f**3, 0.5 * f + 2 * f**2 - 1.5 * f**3, 0.5 * (f**3 - f**2)], 1)
        share = weights[k] / np.maximum(weights[:2].sum(0), 1e-6) if k < 2 else weights[k]
        self.lit = u[share > 0.5][[0, -1]]                        # what the tile sees, first and last column
        self.scan, self.row, self.tile, self.height = scan, row, row.tiles[k], height

    def angles(self, views: np.ndarray, x: float, y: float, radius: float) -> np.ndarray:
        """In every view, the direction of the rays that meet a box of ``radius`` at (x, y) from the axis, in tenths of a degree"""
        if self.k == 2:
            return self.scan.angle(self.row, self.tile, views, (ROWS - 1) / 2, (COLS - 1) / 2)
        column = shadow(x, y, radius, views + self.row.turn, *self.lit) + self.tile.axis
        return self.scan.angle(self.row, self.tile, views, self.height, column)

    @property
    def size(self) -> int:
        return (self.row1 - self.row0) * COLS * 2

    def place(self, frame: int) -> int:
        return FIRST_FRAME + frame * FRAME_STRIDE + self.row0 * COLS * 2

    def calibrate(self, darks: np.ndarray, flats: np.ndarray) -> None:
        from scipy.ndimage import binary_dilation, median_filter

        dark, flat = darks.mean(0, dtype="f4"), flats.mean(0, dtype="f4")
        local = median_filter(flat, (9, 9), mode="nearest")
        bad = binary_dilation((flat > 64000) | (flat > 1.6 * local + 200) | (flat < 0.55 * local - 20), np.ones((3, 3)))
        d = (np.arange(self.row0, self.row1)[:, None] - self.at) / self.sigma if self.k < 2 else np.zeros_like(flat)
        g = np.exp(-0.5 * d**2) * ~bad                            # Gaussian across the slice, damaged pixels left out
        total = g.sum(0)
        self.dead = total < 0.25
        g = np.where(self.dead, 0, g / np.maximum(total, 0.25) / np.maximum(flat - dark, 50))
        self.gain, self.offset = g.astype("f4"), (g * dark).sum(0).astype("f4")

    def line(self, raw: np.ndarray) -> np.ndarray:
        seen = np.einsum("rc,rc->c", self.gain, raw, dtype="f4") - self.offset
        absorbed = -np.log(np.maximum(seen, 1e-3))
        if self.dead.any():
            good = np.where(~self.dead)[0]
            absorbed[self.dead] = np.interp(np.where(self.dead)[0], good, absorbed[good])
        return (absorbed[self.index] * self.taps).sum(1) * self.weight


class Slice:
    """The views of one height, read as far as they are needed.  ``at``: (y, x) where the height is meant, for a part of a scroll that leaned."""

    def __init__(self, scan: Scan, z: int, sigma: float = 1.2, threads: int = 32, progress=None, at: tuple[int, int] | None = None):
        self.scan, self.z, self.sigma, self.threads = scan, z, sigma, threads
        self.progress = progress or (lambda done, total, megabytes: None)
        [(_, [(self.row, h, _)])] = scan.batches(z, z + 1, 1, "best")
        height = float(h[0]) + (scan.climb(self.row.lean, *at) if at else 0.0)
        axes = [t.axis for t in self.row.tiles]
        u = np.arange(-U_LEFT, int(2540 - axes[-1])).astype(float)
        weights = blend_weights(axes, u) * smoothstep((u + U_LEFT - 10) / (2 * U_LEFT - 20.0))
        self.tiles = [Tile(scan, self.row, k, height, u, weights, sigma) for k in range(3)]
        self.lines: list[dict[int, np.ndarray]] = [{}, {}, {}]
        self.bytes, self.views = 0, 0
        self._local, self._ready = threading.local(), False

    def _fetch(self, tile: Tile, frame: int) -> np.ndarray:
        if not hasattr(self._local, "conn"):
            self._local.conn = [None]
        raw = bytearray(tile.size)
        bucket.read_range_into(self._local.conn, tile.key, tile.place(int(frame)), memoryview(raw))
        self.bytes += tile.size
        return np.frombuffer(raw, "<u2").reshape(-1, COLS)

    def read(self, wanted: list[np.ndarray]) -> None:
        """wanted[k]: numbers of the views (0..3599) that tile k should have; what is there already is not read again"""
        todo = [(k, int(v)) for k in range(3) for v in wanted[k] if int(v) not in self.lines[k]]
        np.random.default_rng(0).shuffle(todo)
        with ThreadPoolExecutor(self.threads) as pool:
            if not self._ready:
                for t in self.tiles:
                    frames = list(pool.map(lambda f, t=t: self._fetch(t, f), np.r_[DARKS, FLATS]))
                    t.calibrate(np.stack(frames[: len(DARKS)]), np.stack(frames[len(DARKS):]))
                self._ready = True

            def one(job):
                k, v = job
                self.lines[k][v] = self.tiles[k].line(self._fetch(self.tiles[k], 200 + v))

            for n, _ in enumerate(pool.map(one, todo), 1):
                self.views += 1
                if n % 25 == 0 or n == len(todo):
                    self.progress(n, len(todo), self.bytes / 1e6)

    # ------------------------------------------------------------ which views a window needs
    def _seen(self, box: tuple[int, int, int, int]) -> tuple[float, float, float]:
        y0, y1, x0, x1 = box
        return (x0 + x1 - 1) / 2 - self.scan.cx + self.row.shift[0], -((y0 + y1 - 1) / 2 - self.scan.cy) + self.row.shift[1], np.hypot(x1 - x0, y1 - y0) / 2 + 8

    def views_for(self, box: tuple[int, int, int, int], every: int = 1) -> list[np.ndarray]:
        X, Y, reach = self._seen(box)
        out = []
        for t in self.tiles[:2]:
            a = np.deg2rad(t.angles(np.arange(PROJECTIONS), X, Y, reach) * 0.1)
            middle = X * np.cos(a) + Y * np.sin(a)
            near = (middle + reach > t.first - 48) & (middle - reach < t.first + len(t.weight) + 48)
            v = np.arange(PROJECTIONS)
            out.append(np.where((near & (v % every == 0)) | (v % FAR == 0))[0])
        return out + [np.arange(0, PROJECTIONS, OUTER)]

    # ------------------------------------------------------------ views -> picture
    def image(self, box: tuple[int, int, int, int], step: int = 1) -> np.ndarray:
        """grey values of every step-th pixel of the box (y0, y1, x0, x1), from all views that have been read"""
        import finufft
        from scipy import fft

        y0, y1, x0, x1 = box
        ny, nx = (y1 - y0) // step, (x1 - x0) // step
        mx = x0 + nx // 2 * step + (step - 1) / 2 - self.scan.cx + self.row.shift[0]
        my = -(y0 + ny // 2 * step + (step - 1) / 2 - self.scan.cy) + self.row.shift[1]
        diagonal = np.hypot(x1 - x0, y1 - y0)
        L = next((n for n in (1024, 1536, 2048, 3072, 4096, 6144, 8192) if diagonal + 64 < n), 8192)
        half = min(int(np.ceil(diagonal / 2)) + 24, L // 2)
        blur = max(self.sigma, 0.7 * step)
        extra = np.sqrt(max(blur**2 - 0.0, 1e-9))
        ramp = ramp_filter(extra)
        F = min(L // (2 * step), int(np.sqrt(np.log(2000) / (2 * np.pi**2 * blur**2)) * L) + 1)
        k = np.arange(F) / L
        edge = np.arange(2 * half)
        window = (smoothstep((edge + 0.5) / 16) * smoothstep((2 * half - edge - 0.5) / 16)).astype("f4")
        KX, KY, C = [], [], []
        for t, lines in zip(self.tiles, self.lines):
            v = np.array(sorted(lines))
            if len(v) == 0:
                continue
            gap = np.diff(np.r_[v[-1] - PROJECTIONS, v, v[0] + PROJECTIONS])
            share = (gap[:-1] + gap[1:]) / 2                      # part of the turn that every view stands for
            data = np.stack([lines[i] for i in v])
            if t.k < 2 and len(v) > 500:
                data = data - self._rings(data, t.k)
            theta = np.deg2rad(t.angles(v, mx, my, diagonal / 2) * 0.1)
            cos, sin = np.cos(theta), np.sin(theta)
            for a in range(0, len(v), 200):
                s = slice(a, a + 200)
                q = fft.irfft(fft.rfft(data[s], PAD, axis=1, workers=-1) * ramp, PAD, axis=1, workers=-1)
                centre = cos[s] * mx + sin[s] * my
                start = np.round(centre).astype(int) - half
                cut = np.take_along_axis(q, (start[:, None] - t.first + edge) % PAD, 1) * window
                spectrum = fft.rfft(cut, L, axis=1, workers=-1)[:, :F] * np.exp(2j * np.pi * (centre - start)[:, None] * k).astype("c8")
                spectrum[:, 0] *= 0.5
                C.append((spectrum * share[s][:, None]).astype("c8").ravel())
                KX.append((2 * np.pi * step * cos[s][:, None] * k).astype("f4").ravel())
                KY.append((-2 * np.pi * step * sin[s][:, None] * k).astype("f4").ravel())
        out = finufft.nufft2d1(np.concatenate(KY), np.concatenate(KX), np.concatenate(C), (ny, nx), isign=1, eps=1e-3, upsampfac=1.25)
        return (out.real * (2 / L * 2 * np.pi / PROJECTIONS / PIXEL_CM * GAIN) + AIR).astype("f4")

    @staticmethod
    def _rings(data: np.ndarray, k: int) -> np.ndarray:
        """what stays at one column through all views is the detector, not the scroll"""
        from scipy.ndimage import gaussian_filter1d, median_filter

        mean = data.mean(0)
        ring = mean - gaussian_filter1d(median_filter(mean, 15, mode="nearest"), 2)
        if k == 0:
            ring[:8] = 0
        return ring


def ticker(done: int, total: int, megabytes: float, start: list = []) -> None:
    """one line that counts up on the screen"""
    if done >= total or not start or time.time() - start[0] > 0.2:
        start[:] = [time.time()]
        print(f"\r  {done:,} of {total:,} raw views, {megabytes:,.0f} MB", end="\n" if done >= total else "", file=sys.stderr, flush=True)
