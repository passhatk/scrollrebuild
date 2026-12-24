"""Geometry of every row of a scroll from one calibrated pair of rows.

    python -m scrollrebuild.axis PHerc1212/projections/20250328174740 --part part0 --reference PHerc1212 --out PHerc1212_part0.json

The organisers' calibration tool (vc_tomography_calibration) solves lens map, roll, timing and tile steps for a pair of rows, which takes long.
Between rows only the column of the rotation axis moves by a fraction of a pixel.  It is measured here in the first tile of every row, which sees both
sides of the axis: view i must be the mirror image of view i + 180 degrees.  Heights and angles come from the stage positions in the .nxs files."""
from __future__ import annotations

import argparse
import io
import json
import re
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import bucket
from .cli import scan_file
from .geometry import COLS, FIRST_FRAME, FRAME_STRIDE, PROJECTIONS, LensMap

PIXEL_MM = 7.91e-3
BLUR = (1.2, 12)      # band of column frequencies used for the match


def scans(prefix: str, part: str | None) -> dict[int, dict[int, dict]]:
    """row -> tile column -> {frames, height in mm, angles in degrees}, from the titles (..r05c1) and stage positions of all scans below ``prefix``"""
    import h5py

    def read(key: str) -> dict:
        with h5py.File(io.BytesIO(bucket.read(key)), "r") as f:
            title = f["/entry1/title"][()]
            stage = f["/entry1/before_scan/ss1"]
            angles = f["/entry1/tomo_entry/data/rotation_angle"][()][f["/entry1/instrument/image_key/image_key"][()] == 0]
            return dict(title=title.decode() if isinstance(title, bytes) else str(title), key=key, height=float(stage["ss1_y1"][()]) + float(stage["ss1_y3"][()]), angles=angles)

    with ThreadPoolExecutor(16) as pool:
        found = list(pool.map(read, [k for k, _, _ in bucket.listing(prefix) if k.endswith(".nxs")]))
    rows: dict[int, dict[int, dict]] = {}
    for s in found:
        if part and part not in s["title"]:
            continue
        r, c = map(int, re.search(r"r(\d+)c(\d+)", s["title"]).groups())
        folder, name = s["key"].rsplit("/", 1)
        rows.setdefault(r, {})[c] = dict(frames=f"{folder}/pco1-{name.replace('.nxs', '.hdf')}", height=s["height"], angles=s["angles"])
    return rows


def recorded(angles: list[np.ndarray], knots: int = 360) -> tuple[np.ndarray, np.ndarray]:
    """What the recorded angles (degrees) of many scans have in common beyond 0.1 degrees per frame, at evenly spaced frames, and how much every scan lies
    above that, both in tenths of a degree.  The stage counts in steps of 0.005 degrees; the mean of many scans is much finer."""
    frames = np.arange(PROJECTIONS)
    beyond = np.array([a[:PROJECTIONS] for a in angles]) * 10 - frames
    curve = beyond.mean(0)
    between = np.stack([np.interp(frames, np.arange(knots) * (PROJECTIONS / knots), one) for one in np.eye(knots)], 1)
    return np.linalg.lstsq(between, curve, rcond=None)[0], (beyond - curve).mean(1)


def _band(key: str, frame: int, row0: int, row1: int) -> np.ndarray:
    buffer = bytearray((row1 - row0) * COLS * 2)
    bucket.read_range_into([None], key, FIRST_FRAME + frame * FRAME_STRIDE + row0 * COLS * 2, memoryview(buffer))
    return np.frombuffer(buffer, "<u2").reshape(row1 - row0, COLS).astype("f4")


def _lanczos(image: np.ndarray, column: np.ndarray, row: np.ndarray) -> np.ndarray:
    fc, fr, taps = np.floor(column), np.floor(row), np.arange(-2, 4)

    def weights(d):
        w = np.sinc(d) * np.sinc(d / 3)
        return w / w.sum(-1, keepdims=True)

    wc, wr = weights((column - fc)[..., None] - taps), weights((row - fr)[..., None] - taps)
    out = 0
    for p in range(6):
        for q in range(6):
            r = np.clip(fr.astype(int) + p - 2, 0, image.shape[0] - 1)
            c = np.clip(fc.astype(int) + q - 2, 0, image.shape[1] - 1)
            out = out + wr[..., p] * wc[..., q] * image[r, c]
    return out


def find_axis(lens: LensMap, key: str, guess: float, pool: ThreadPoolExecutor, views: int = 20, row0: int = 760, row1: int = 1400) -> tuple[float, float]:
    """-> (axis column, mean squared mismatch of the mirrored views)"""
    from scipy.ndimage import gaussian_filter1d

    index = np.linspace(0, 1799, views).astype(int)
    darks, flats = range(0, 100, 8), range(100, 200, 4)
    need = [*darks, *flats, *(200 + index), *(2000 + index)]
    frames = dict(zip(need, pool.map(lambda i: _band(key, int(i), row0, row1), need)))
    dark = np.mean([frames[i] for i in darks], 0)
    flat = np.maximum(np.mean([frames[i] for i in flats], 0) - dark, 50)
    lines = {i: -np.log(np.maximum((frames[i] - dark) / flat, 1e-3)) for i in need if i >= 200}
    h, u = np.arange(row0 + 20, row1 - 20, 6.0), np.arange(-215, 216.0)

    def band_pass(x):
        return (gaussian_filter1d(x, BLUR[0], axis=1) - gaussian_filter1d(x, BLUR[1], axis=1))[:, 25:-25]

    axis = guess
    for _ in range(6):
        column, row = lens.raw_position(axis, h, u)
        above = below = mismatch = 0.0
        for i in index:
            p = band_pass(_lanczos(lines[200 + i], column, row - row0))
            q = band_pass(_lanczos(lines[2000 + i], column, row - row0)[:, ::-1])
            slope = np.gradient((p + q) / 2, axis=1)
            above += ((q - p) * slope).sum()
            below += (slope * slope).sum()
            mismatch += ((p - q) ** 2).mean()
        step = above / below / 2       # the two views are shifted against each other by twice the error
        axis += step
        if abs(step) < 0.003:
            break
    return axis, mismatch / views


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("prefix", help="folder of the projections in the bucket")
    p.add_argument("--reference", required=True, help="geometry file with calibrated lens map and rows, or the name of a scroll whose map is borrowed")
    p.add_argument("--part", help="only scans whose title contains this, e.g. part0 (scrolls that were lifted by a jack between two parts)")
    p.add_argument("--centre", nargs=2, type=int, default=(4096, 4096), metavar=("CX", "CY"), help="place of the rotation axis in the output frame")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    with open(scan_file(a.reference)) as f:
        g = json.load(f)
    known = g["rows"]
    steps = [np.mean([r["tiles"][k]["axis"] - r["tiles"][0]["axis"] for r in known]) for k in range(3)]
    lifts = [np.mean([r["tiles"][k]["z0"] - r["tiles"][0]["z0"] for r in known]) for k in range(3)]
    lens, guess, rows = LensMap(g["map"]), known[0]["tiles"][0]["axis"], []
    found = scans(a.prefix, a.part)
    curve, above = recorded([tiles[k]["angles"] for tiles in found.values() for k in range(3)])
    above = dict(zip([(r, k) for r in found for k in range(3)], above))
    with ThreadPoolExecutor(32) as pool:
        for r, tiles in sorted(found.items()):
            height = tiles[0]["height"] / PIXEL_MM
            axis, mismatch = find_axis(lens, tiles[0]["frames"], guess, pool)
            print(f"row {r}: height {height:.2f} px, axis {axis:.3f}, mismatch {mismatch:.2e}", flush=True)
            rows.append(dict(height=height, tiles=[dict(key=tiles[k]["frames"], axis=axis + steps[k], z0=height + lifts[k], turn=round(float(above[r, k]), 4)) for k in range(3)]))
    g["rows"], g["recorded"] = rows, curve.round(3).tolist()
    g["frame"] = dict(cx=a.centre[0], cy=a.centre[1], cz=int(np.ceil((max(r["height"] for r in rows) + 2160) / 8) * 8))
    with open(a.out, "w") as f:
        json.dump(g, f, indent=1)


if __name__ == "__main__":
    main()
