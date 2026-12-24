"""Where every raw pixel belongs: lens map, detector roll, tile positions, blending weights, and the filter of the back-projection.

The numbers come from the organisers' calibration tool (vc_tomography_calibration), one JSON file per scroll and pair of rows.

Coordinates of a row of tiles
    u   horizontal distance from the rotation axis on the ideal detector, in pixels (tiles are half-acquisition: the axis lies in the first one)
    h   height on the ideal detector, in rows of the first tile
Output frame of the volume:  x = cx + x_scroll,  y = cy - y_scroll,  z = cz - H  (H = row height + h), as in the published PHerc0172 volumes."""
from __future__ import annotations

import json
from copy import copy
from dataclasses import dataclass

import numpy as np

ROWS, COLS = 2160, 2560            # raw detector
FIRST_FRAME, FRAME_STRIDE = 2097152, 11534336   # bytes: every frame is one uncompressed chunk
DARKS, FLATS = np.arange(0, 100, 2), np.arange(100, 200)   # frame numbers: 100 darks, 100 flats, then the projections
PROJECTIONS = 3600                 # a tenth of a degree apart, one full turn
PIXEL_CM = 7.91e-4
U_LEFT = 230                       # how far the merged view reaches to the far side of the axis
PAD = 16384                        # length of the filtered views


def smoothstep(x: np.ndarray) -> np.ndarray:
    x = np.clip(x, 0, 1)
    return x * x * (3 - 2 * x)


def ramp_filter(sigma: float) -> np.ndarray:
    """Band-limited ramp (Kak and Slaney) times a Gaussian of ``sigma`` pixels, as a real FFT of length PAD."""
    n = np.arange(-PAD // 2, PAD // 2)
    kernel = np.zeros(PAD)
    kernel[n == 0] = 0.25
    odd = n % 2 == 1
    kernel[odd] = -1 / (np.pi * n[odd]) ** 2
    ramp = np.fft.rfft(np.fft.ifftshift(kernel)).real.astype("f4")
    f = np.fft.rfftfreq(PAD)
    return ramp * np.exp(-2 * np.pi**2 * sigma**2 * f**2)


class LensMap:
    """Polynomial distortion of the camera, and its roll."""

    def __init__(self, m: dict):
        self.i, self.j = np.array(m["i"], int), np.array(m["j"], int)
        self.eu, self.ev = np.array(m["eu"]), np.array(m["ev"])
        self.c0, self.cs, self.v0, self.vs, self.roll = m["c0"], m["cs"], m["v0"], m["vs"], m["roll"]

    def displacement(self, column: np.ndarray, row: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        x = (np.clip(column, -32, COLS + 31) - self.c0) / self.cs
        y = (np.clip(row, 0, ROWS - 1) - self.v0) / self.vs
        du, dv = np.zeros_like(column), np.zeros_like(column)
        for i, j, a, b in zip(self.i, self.j, self.eu, self.ev):
            t = x ** int(i) * y ** int(j)
            du += a * t
            dv += b * t
        return du, dv

    def raw_position(self, axis: float, h, u) -> tuple[np.ndarray, np.ndarray]:
        """Raw (column, row) that shows the ideal points (h, u) of a tile whose rotation axis lies at column ``axis``."""
        H, U = np.meshgrid(np.asarray(h, float), np.asarray(u, float), indexing="ij")
        y = H - self.roll * U
        x = axis + U + self.roll * (y - (ROWS - 1) / 2)
        column, row = x.copy(), y.copy()
        for _ in range(6):   # the map is given from raw to ideal, so it is inverted by iteration
            du, dv = self.displacement(column, row)
            column, row = x - du, y - dv
        return column, row


def blend_weights(axes: list[float], u: np.ndarray) -> np.ndarray:
    """(tiles, len(u)): smooth cross-fades where neighbouring tiles overlap; 0 outside the lit part of a tile."""
    out = []
    for k, axis in enumerate(axes):
        c = u + axis
        rise = smoothstep((c - 24) / 190.0) if k > 0 else smoothstep((c - 14) / 20.0)
        fall = smoothstep((2535 - c) / 190.0) if k < len(axes) - 1 else smoothstep((2535 - c) / 60.0)
        out.append(np.where((c > 14) & (c < 2545), rise * fall, 0))
    w = np.array(out)
    total = w.sum(0)
    return w / np.maximum(total, 1e-6) * (total > 1e-3)


SATURATED = 64000      # the camera stops at 65535; a scratch on the scintillator is brighter than that in every flat, and leaves rings if it is not taken out


def damaged_pixels(flat: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Hot, dead and dusty pixels of a flat image, and for each the (row, column) of its 8 nearest good neighbours."""
    from scipy.ndimage import binary_dilation, median_filter

    local = median_filter(flat, (9, 9), mode="nearest")
    bad = binary_dilation((flat > SATURATED) | (flat > 1.6 * local + 200) | (flat < 0.55 * local - 20))
    rows, cols = np.where(bad)
    d = np.arange(-9, 10)
    dy, dx = (a.ravel() for a in np.meshgrid(d, d, indexing="ij"))
    order = np.argsort(dy**2 + dx**2, kind="stable")
    dy, dx = dy[order], dx[order]
    neighbours = np.zeros((len(rows), 8, 2), np.int64)
    for n, (r, c) in enumerate(zip(rows, cols)):
        yy, xx = r + dy, c + dx
        keep = (yy >= 0) & (yy < flat.shape[0]) & (xx >= 0) & (xx < flat.shape[1])
        yy, xx = yy[keep], xx[keep]
        good = ~bad[yy, xx]
        yy, xx = yy[good][:8], xx[good][:8]
        if len(yy) == 0:
            yy, xx = np.array([r]), np.array([c])
        neighbours[n, :, 0], neighbours[n, :, 1] = np.resize(yy, 8), np.resize(xx, 8)
    return rows, cols, neighbours


@dataclass
class Tile:
    key: str       # object with the raw frames
    axis: float    # column of the rotation axis
    z0: float      # height of the tile's first row, minus the stage offset


@dataclass
class Row:
    height: float
    tiles: list[Tile]   # from the one that holds the axis outwards
    shift: tuple[float, float] = (0.0, 0.0)   # place of the scroll against the frame of the volume, in pixels (x, y): upper parts of scrolls scanned in two parts
    turn: float = 0.0                         # and its turn, in tenths of a degree


class Scan:
    """One scroll: rows of three tiles, lens map, timing, and the frame of the output volume."""

    def __init__(self, config: dict):
        self.map = LensMap(config["map"])
        self.row_time = config["row_time"]   # projections per detector row (rolling shutter while the stage turns)
        self.fan = config["fan"]             # remaining change of angle across the columns
        frame = config["frame"]
        self.cx, self.cy, self.cz = frame["cx"], frame["cy"], frame["cz"]
        self.rows = [Row(r["height"], [Tile(t["key"], t["axis"], t["z0"]) for t in r["tiles"]], tuple(r.get("shift", (0.0, 0.0))), r.get("turn", 0.0)) for r in config["rows"]]

    @classmethod
    def load(cls, path: str) -> "Scan":
        with open(path) as f:
            return cls(json.load(f))

    def covered(self) -> tuple[int, int]:
        """first and last output slice that the rows of tiles hold, without the outermost 40 detector rows"""
        top, bottom = max(r.height for r in self.rows), min(r.height for r in self.rows)
        return int(np.ceil(self.cz - top - ROWS + 40)), int(self.cz - bottom - 40)

    def parts(self) -> tuple["Scan", "Scan"]:
        """lower and upper part of a scroll that was scanned in two parts, both in the common frame"""
        lower, upper = copy(self), copy(self)
        lower.rows = [r for r in self.rows if r.shift == (0.0, 0.0)]
        upper.rows = [r for r in self.rows if r.shift != (0.0, 0.0)]
        if not upper.rows:
            raise ValueError("this scroll was scanned in one part")
        return lower, upper

    def batches(self, z0: int, z1: int, size: int) -> list[tuple[np.ndarray, Row, np.ndarray]]:
        """Output slices z0..z1 in batches that each lie in one row of tiles: (slices, row, detector heights)."""
        z = np.arange(z0, z1)
        H = self.cz - z.astype(float)
        middle = (ROWS - 1) / 2
        nearest = np.array([int(np.argmin([abs(h - r.height - middle) for r in self.rows])) for h in H])
        out, a = [], 0
        while a < len(z):
            b = a
            while b < len(z) and b - a < size and nearest[b] == nearest[a]:
                b += 1
            row = self.rows[nearest[a]]
            out.append((z[a:b], row, H[a:b] - row.height))
            a = b
        return out
