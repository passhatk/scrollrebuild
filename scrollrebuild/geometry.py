"""Where every raw pixel belongs: lens map, the camera's two angles, tile positions, blending weights, and the filter of the back-projection.

The numbers stand in one JSON file per scroll (scans/).  Lens map, timing and the steps between tiles come from the organisers' calibration tool
(vc_tomography_calibration), everything else from axis.py, steps.py and join.py.  docs/geometry.md explains every field.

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


def shadow(x: float, y: float, radius: float, angles: np.ndarray, first: float, last: float) -> np.ndarray:
    """A box of ``radius`` lies at (x, y) from the axis.  In every view, the distance u in the middle of what the columns first..last see of it."""
    t = np.deg2rad(np.asarray(angles) * 0.1)
    middle = x * np.cos(t) + y * np.sin(t)
    return np.clip((np.maximum(middle - radius, first) + np.minimum(middle + radius, last)) / 2, first, last)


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
    """Polynomial distortion of the camera, and how it stands against the scroll's axis: ``roll`` is how much the axis leans along the rows of the picture,
    ``row_roll`` how much the rows are turned against the circles in which the scroll turns.  In a rigid camera the two are the same angle, and the
    organisers' calibration tool takes them as one.  In the raw frames of these scans they are not (docs/checks.md); axis.py measures both"""

    def __init__(self, m: dict):
        self.i, self.j = np.array(m["i"], int), np.array(m["j"], int)
        self.eu, self.ev = np.array(m["eu"]), np.array(m["ev"])
        self.c0, self.cs, self.v0, self.vs, self.roll = m["c0"], m["cs"], m["v0"], m["vs"], m["roll"]
        self.row_roll = m.get("row_roll", self.roll)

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
        y = H - self.row_roll * U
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


# How much light the beam gives the detector rows, as a share of the brightest one, from the flat fields of all scans.  Slits cut the beam off at rows 260
# and 1,885.  Just inside of them the numbers go down to nothing, so that a row of tiles fades in and out.
LIGHT = ((270, 0.0), (310, 0.72), (420, 0.80), (540, 0.89), (720, 0.98), (900, 1.0), (1080, 0.94), (1260, 0.83), (1440, 0.69), (1620, 0.52), (1800, 0.35), (1835, 0.32), (1875, 0.0))


def light(row: np.ndarray) -> np.ndarray:
    return np.interp(row, *np.transpose(LIGHT))


@dataclass
class Tile:
    key: str       # object with the raw frames
    axis: float    # column of the rotation axis
    z0: float      # height of the tile's first row, minus the stage offset
    turn: float = 0.0   # its recorded angles lie so much above the scroll's curve, in tenths of a degree


@dataclass
class Row:
    height: float
    tiles: list[Tile]   # from the one that holds the axis outwards
    shift: tuple[float, float] = (0.0, 0.0)   # place of the scroll against the frame of the volume, in pixels (x, y): upper parts of scrolls scanned in two parts
    turn: float = 0.0                         # and its turn, in tenths of a degree
    lean: tuple[float, float] = (0.0, 0.0)    # it also leaned a little: a point at (x, y) from the axis lies lean[0] x + lean[1] y rows further on
    drift: tuple[float, float] = (0.0, 0.0)   # a scroll settles while its first rows are scanned: how far it stood from its place at rest, in pixels (x, y)

    @property
    def place(self) -> tuple:
        """the same for all rows that were scanned without moving the scroll"""
        return self.shift, self.turn, self.lean

    @property
    def stand(self) -> tuple[float, float]:
        """where the scroll stood against the frame of the volume while this row was scanned, in pixels (x, y)"""
        return self.shift[0] + self.drift[0], self.shift[1] + self.drift[1]


class Scan:
    """One scroll: rows of three tiles, lens map, timing, and the frame of the output volume."""

    def __init__(self, config: dict):
        self.map = LensMap(config["map"])
        self.row_time = config["row_time"]   # projections per detector row (rolling shutter while the stage turns)
        self.fan = config["fan"]             # change of angle from one column to the next: the beam opens from its source 51 m away
        # The stage does not turn evenly: the recorded angles swing by up to 0.02 degrees around 0.1 degrees per frame, about 22 times per turn
        recorded = config.get("recorded", [0.0])
        self.recorded = np.interp(np.arange(PROJECTIONS), np.linspace(0, PROJECTIONS, len(recorded), endpoint=False), recorded)
        frame = config["frame"]
        self.cx, self.cy, self.cz = frame["cx"], frame["cy"], frame["cz"]
        self.rows = [Row(r["height"], [Tile(t["key"], t["axis"], t["z0"], t.get("turn", 0.0)) for t in r["tiles"]], tuple(r.get("shift", (0.0, 0.0))), r.get("turn", 0.0), tuple(r.get("lean", (0.0, 0.0))), tuple(r.get("drift", (0.0, 0.0)))) for r in config["rows"]]

    @classmethod
    def load(cls, path: str) -> "Scan":
        with open(path) as f:
            return cls(json.load(f))

    def angle(self, row: Row, tile: Tile, frames: np.ndarray, line: float, column) -> np.ndarray:
        """Direction of the rays that meet a tile at raw ``line`` and ``column``, in tenths of a degree: the angle that the stage recorded for the frame,
        the moment at which the camera read that line, and the opening of the beam."""
        return frames + self.recorded[frames] + row.turn + tile.turn + self.row_time * abs(line - (ROWS - 1) / 2) + self.fan * (column - (COLS - 1) / 2)

    def covered(self) -> tuple[int, int]:
        """first and last output slice that the rows of tiles hold, without the outermost 40 detector rows"""
        top, bottom = max(r.height for r in self.rows), min(r.height for r in self.rows)
        return int(np.ceil(self.cz - top - ROWS + 40)), int(self.cz - bottom - 40)

    def dim(self, z0: int, z1: int, least: float = 0.36) -> list[tuple[int, int]]:
        """where slices z0..z1 got less than this share of the full light from every row of tiles: (first, last) of each stretch.  That is the case at the
        very ends of a scan"""
        z = np.arange(z0, z1)
        dark = z[light(self.cz - z - np.array([r.height for r in self.rows])[:, None]).max(0) < least]
        return [(int(s[0]), int(s[-1])) for s in np.split(dark, np.flatnonzero(np.diff(dark) > 1) + 1) if len(s)]

    def parts(self) -> tuple["Scan", "Scan"]:
        """lower and upper part of a scroll that was scanned in two parts, both in the common frame"""
        lower, upper = copy(self), copy(self)
        lower.rows = [r for r in self.rows if r.shift == (0.0, 0.0)]
        upper.rows = [r for r in self.rows if r.shift != (0.0, 0.0)]
        if not upper.rows:
            raise ValueError("this scroll was scanned in one part")
        return lower, upper

    def alone(self, part: str) -> tuple["Scan", tuple[int, int]]:
        """the "lower" or "upper" scan of a scroll without the other one, and its first and last slice, not counting the dark edge that lies inside the scroll"""
        scan = self.parts()[part == "upper"]
        first, last = scan.covered()
        z = np.arange(first, last + 1)
        lit = z[light(self.cz - z - np.array([r.height for r in scan.rows])[:, None]).max(0) > 0]
        return scan, ((int(lit[0]), last) if part == "upper" else (first, int(lit[-1])))

    def climb(self, lean: tuple[float, float], y, x):
        """by how many slices a leaning part has to be cut lower at (y, x) than on the axis"""
        return lean[0] * (x - self.cx) - lean[1] * (y - self.cy)

    def stretches(self, z0: int, z1: int) -> list[tuple["Scan", tuple[float, float], int, int]]:
        """slices z0..z1 where they belong to one part of the scroll: (that part alone, its lean, first slice, end)"""
        out = []
        for z, [(row, _, _)] in self.batches(z0, z1, z1 - z0, "best"):
            place = row.place
            if out and out[-1][0] == place:
                out[-1][2] = int(z[-1]) + 1
            else:
                out.append([place, int(z[0]), int(z[-1]) + 1])
        parts = []
        for place, a, b in out:
            part = copy(self)
            part.rows = [r for r in self.rows if r.place == place]
            parts.append((part, place[2], a, b))
        return parts

    def seen(self, z: np.ndarray, rows: str = "all") -> np.ndarray:
        """Shares of the rows of tiles in slices z, (rows, slices).  Rows overlap: where two saw a slice, both count by the light they had.  With
        rows="best" only the brighter one does.  Lower and upper part of a scroll are not mixed, because the scroll stood in two places."""
        h = self.cz - np.asarray(z, float) - np.array([r.height for r in self.rows])[:, None]
        share = light(h)
        best = (share - 1e-6 * abs(h - 932)).argmax(0)              # at the ends of a scan, beyond the light, the nearest one
        number = np.arange(len(self.rows))[:, None]
        if rows == "best":
            return (number == best).astype(float)
        together = np.array([[p.place == q.place for q in self.rows] for p in self.rows])
        share = np.where(number == best, np.maximum(share, 1e-3), share * together[:, best])
        share[share < 0.03 * share.max(0)] = 0                      # not worth reading
        return share / share.sum(0)

    def batches(self, z0: int, z1: int, size: int, rows: str = "all") -> list[tuple[np.ndarray, list[tuple[Row, np.ndarray, np.ndarray]]]]:
        """Output slices z0..z1 in batches that the same rows of tiles saw: (slices, [(row, detector heights, its shares), ...])."""
        z = np.arange(z0, z1)
        share = self.seen(z, rows)
        out, a = [], 0
        while a < len(z):
            b = a + 1
            while b < len(z) and b - a < size and ((share[:, b] > 0) == (share[:, a] > 0)).all():
                b += 1
            out.append((z[a:b], [(row, self.cz - z[a:b].astype(float) - row.height, w) for row, w in zip(self.rows, share[:, a:b]) if w[0] > 0]))
            a = b
        return out
