"""Patches of sheets through a rebuilt block, grown by the organisers' own tracer.

VC3D's two command-line programs do the work: one draws the sheets' directions (normal grids), the other grows a patch from a starting point.  This
module chooses the starting points, holds every patch at its own, reads the patches back, measures how much of each lies on papyrus, and draws them
over a slice.  VC3D (ScrollPrize/villa, GPL) is not part of this repository."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np

GRIDS, GROW = "vc_gen_normalgrids", "vc_grow_seg_from_seed"
GET = "https://github.com/ScrollPrize/villa/releases/tag/latest"
SIDE = 40          # starting points stay this far from the sides of the block
ALONG = 30         # a line of a sheet has to be this long to get a patch of its own
COLOURS = ((255, 77, 77), (255, 210, 63), (61, 220, 132), (77, 166, 255), (255, 140, 66), (199, 125, 255), (0, 229, 255), (255, 102, 196), (184, 255, 60), (255, 255, 255))


class Tracer:
    """the two programs, in a folder, in VC3D's AppImage, or on the PATH"""

    def __init__(self, where: str | None = None):
        if where and os.path.isfile(where):
            if not os.access(where, os.X_OK):
                raise PermissionError(where)
            self.start = {name: [os.path.abspath(where), name] for name in (GRIDS, GROW)}
            return
        self.start = {name: [shutil.which(name, path=where)] for name in (GRIDS, GROW)}
        missing = [name for name, (path,) in self.start.items() if not path]
        if missing:
            raise FileNotFoundError(" and ".join(missing))

    def run(self, name: str, *arguments) -> None:
        done = subprocess.run([*self.start[name], *map(str, arguments)], capture_output=True, text=True, errors="replace")
        if done.returncode:
            said = (done.stderr + done.stdout).strip().splitlines()
            raise RuntimeError(f"{name} ended with code {done.returncode}: {said[-1] if said else 'no message'}")

    def grids(self, sheets: str, out: str) -> None:
        self.run(GRIDS, "generate", "-i", sheets, "-o", out, "--threshold", 128, "--preview-every", 0)

    def grow(self, sheets: str, grids: str, start: tuple[int, int, int], rounds: int, shape: tuple[int, ...], out: str) -> None:
        """one patch from ``start`` (z, y, x of the block) into the folder ``out``.  A new patch stops as a whole when its first row reaches the top or the
        bottom of the block, a resumed one goes on along the sheet.  So it is grown, and then resumed"""
        z, y, x = map(float, start)
        settings = {"mode": "seed", "normal_grid_path": os.path.abspath(grids), "generations": rounds, "seed_anchor_xyz": [x, y, z], "min_area_cm": 0, "thread_limit": 1}
        for axis, n in zip("zyx", shape):
            settings |= {f"{axis}_min": 0, f"{axis}_max": n - 1}
        with tempfile.TemporaryDirectory() as folder:
            file, first = os.path.join(folder, "settings.json"), os.path.join(folder, "patch")
            with open(file, "w") as f:
                json.dump(settings, f)
            common = ("-v", os.path.abspath(sheets), "-p", file, "--segment-name", os.path.basename(out), "--rng-seed", 0)
            self.run(GROW, *common, "--seed", x, y, z, "-t", first)
            self.run(GROW, *common, "--resume", first, "--resume-opt", "skip", "-t", os.path.abspath(out))


def load(folder: str) -> np.ndarray:
    """a patch in VC3D's format (x.tif, y.tif, z.tif) -> its points (rows, columns, zyx), NaN where it has none"""
    from PIL import Image

    points = np.stack([np.asarray(Image.open(os.path.join(folder, f"{axis}.tif")), "f8") for axis in "zyx"], -1)
    points[(points == -1).all(-1)] = np.nan
    return points


def dense(patch: np.ndarray, times: int = 10) -> tuple[np.ndarray, np.ndarray]:
    """points between the points of a patch, and the direction across the sheet at each"""
    rows, columns = patch.shape[:2]
    if min(rows, columns) < 2:
        return np.zeros((0, 0, 3)), np.zeros((0, 0, 3))
    v, u = (np.linspace(0, n - 1, (n - 1) * times + 1) for n in (rows, columns))
    i, j = np.minimum(v.astype(int), rows - 2), np.minimum(u.astype(int), columns - 2)
    a, b = (v - i)[:, None, None], (u - j)[None, :, None]
    points = (1 - a) * ((1 - b) * patch[i][:, j] + b * patch[i][:, j + 1]) + a * ((1 - b) * patch[i + 1][:, j] + b * patch[i + 1][:, j + 1])
    with np.errstate(invalid="ignore", divide="ignore"):
        across = np.cross(np.gradient(points, axis=0), np.gradient(points, axis=1))
        across /= np.linalg.norm(across, axis=-1, keepdims=True)
    return points, across


def within(points: np.ndarray, shape: tuple[int, ...]) -> np.ndarray:
    """which points lie in the block (NaN doesn't)"""
    return ((points >= 0) & (points <= np.array(shape) - 1)).all(-1)


def area(patch: np.ndarray, shape: tuple[int, ...]) -> float:
    """voxels squared, as far as the patch lies in the block"""
    inside = within(patch, shape)
    whole = inside[1:, 1:] & inside[:-1, 1:] & inside[1:, :-1] & inside[:-1, :-1]
    quads = np.linalg.norm(np.cross(patch[1:, 1:] - patch[:-1, :-1], patch[1:, :-1] - patch[:-1, 1:]), axis=-1) / 2
    return float(quads[whole].sum())


def crossing(patch: np.ndarray, z: float) -> np.ndarray:
    """where the patch runs through slice ``z``: points (y, x)"""
    points = dense(patch)[0]
    found = [np.zeros((0, 2))]
    for axis in (0, 1):
        one, two = (points[:-1], points[1:]) if axis == 0 else (points[:, :-1], points[:, 1:])
        above, below = one[..., 0] - z, two[..., 0] - z
        cut = (above * below <= 0) & (above != below)
        share = (above[cut] / (above[cut] - below[cut]))[:, None]
        found.append((one[cut] + share * (two[cut] - one[cut]))[:, 1:])
    return np.concatenate(found)


def papyrus(grey: np.ndarray, air: float | None = None) -> tuple[float, float]:
    """(the grey value between air and papyrus, the share of the block that is papyrus).  Otsu's value splits a block best in two, but it does so with a
    block that has no air as well.  So where the grey value of ``air`` is known, the limit lies halfway from there to the middle of the brighter part"""
    from scipy.ndimage import gaussian_filter

    values = gaussian_filter(grey.astype("f4"), 1)[grey > 0]
    count, edge = np.histogram(values, 256)
    middle = (edge[1:] + edge[:-1]) / 2
    low, total = np.cumsum(count), np.cumsum(count * middle)
    high = low[-1] - low
    with np.errstate(invalid="ignore", divide="ignore"):
        between = low * high * (total / low - (total[-1] - total) / high) ** 2
    limit = float(edge[1:][np.nanargmax(between)])
    if air is not None:
        limit = (air + float(np.median(values[values > limit]))) / 2
    return limit, float((values > limit).mean())


def on_papyrus(patch: np.ndarray, block, limit: float) -> float:
    """share of the patch with papyrus within 3 voxels across the sheet.  ``block``: a Volume of ``sheets``"""
    from scipy.ndimage import gaussian_filter, map_coordinates

    points, across = dense(patch, 5)
    use = within(points, block.shape) & np.isfinite(across).all(-1)
    if not use.any():
        return 0.0
    points, across = points[use], across[use]
    low, high = np.maximum(np.floor(points.min(0)).astype(int) - 7, 0), np.ceil(points.max(0)).astype(int) + 8
    soft = gaussian_filter(block.box(low[0], high[0], low[1], high[1], low[2], high[2]).astype("f4"), 1)
    values = [map_coordinates(soft, (points - low + t * across).T, order=1, mode="nearest") for t in range(-3, 4)]
    return float((np.max(values, 0) > limit).mean())


def middles(chance: np.ndarray) -> np.ndarray:
    """the middle lines of the sheets in one slice of ``sheets``"""
    from scipy.ndimage import distance_transform_edt, maximum_filter

    depth = distance_transform_edt(chance >= 128)
    return (depth > 0) & (depth >= maximum_filter(depth, 3))


def nearest(chance: np.ndarray, y: int, x: int, reach: int = 20) -> tuple[int, int] | None:
    """the point of a sheet's middle line that lies closest to (y, x)"""
    points = np.argwhere(middles(chance))
    if not len(points):
        return None
    away = np.hypot(*(points - (y, x)).T)
    return tuple(int(v) for v in points[away.argmin()]) if away.min() <= reach else None


def every_sheet(chance: np.ndarray, grow, at_once: int):
    """starts patches until every sheet of the slice has one.  ``grow(y, x)`` makes a patch and gives its line in this slice, or None -> yields what it gave"""
    from scipy.ndimage import binary_dilation, label

    rng, near = np.random.default_rng(0), np.ones((3, 3), bool)
    left = middles(chance)
    left[:SIDE], left[-SIDE:], left[:, :SIDE], left[:, -SIDE:] = False, False, False, False
    with ThreadPoolExecutor(at_once) as pool:
        while True:
            pieces, _ = label(binary_dilation(left, near), near)
            points = np.argwhere(left)
            number = pieces[tuple(points.T)]
            long = np.flatnonzero(np.bincount(number, minlength=1) >= ALONG)
            starts = [tuple(int(v) for v in rng.permutation(points[number == k])[0]) for k in long if k]
            if not starts:
                return
            for start, line in zip(starts, pool.map(lambda s: grow(*s), starts)):
                done = np.zeros_like(left)
                done[start] = True
                if line is not None and len(line):
                    at = np.round(line).astype(int)
                    done[tuple(at[within(at, left.shape)].T)] = True
                left &= ~binary_dilation(done, near, iterations=4)
                yield start, line


def new(line: np.ndarray, kept: list[np.ndarray]) -> bool:
    """does the patch show a sheet that no other patch shows?  At least three tenths of its line lie more than 4 voxels from theirs"""
    from scipy.spatial import cKDTree

    if not len(line):
        return False
    others = [k for k in kept if len(k)]
    return not others or (cKDTree(np.concatenate(others)).query(line)[0] > 4).mean() >= 0.3


def picture(grey: np.ndarray, lines: list[np.ndarray]):
    """the slice, and over it every patch in a colour of its own"""
    from PIL import Image

    times = max(1, round(900 / max(grey.shape)))
    low, high = np.percentile(grey[grey > 0], (0.5, 99.5)) if grey.any() else (0, 255)
    plain = ((grey.astype("f4") - low) * (225 / max(high - low, 1))).clip(0, 225).astype("u1")
    image = np.array(Image.fromarray(plain).resize((grey.shape[1] * times, grey.shape[0] * times), Image.Resampling.BICUBIC).convert("RGB"))
    for n, line in enumerate(lines):
        at = np.round((line + 0.5) * times - 0.5).astype(int)
        for dy in range(-(times // 2), times // 2 + 1):
            for dx in range(-(times // 2), times // 2 + 1):
                dot = at + (dy, dx)
                image[tuple(dot[within(dot, image.shape[:2])].T)] = COLOURS[n % len(COLOURS)]
    return Image.fromarray(image)
