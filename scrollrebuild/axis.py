"""Geometry of every row of a scroll from one calibrated pair of rows.

    python -m scrollrebuild.axis PHerc1212/projections/20250328174740 --part part0 --reference PHerc1212 --out PHerc1212_part0.json

The organisers' calibration tool (vc_tomography_calibration) solves lens map, timing and tile steps for a pair of rows, which takes long.
Between rows only the column of the rotation axis moves by a fraction of a pixel.  It is measured here in the first tile of every row, which sees both
sides of the axis: view i must be the mirror image of view i + 180 degrees.  The same pictures tell how much the axis leans along the rows of the camera,
and how much the rows are turned against the circles in which the scroll turns.  The calibration tool takes the two as one angle, and these scans don't
bear that out.  Heights and angles come from the stage positions in the .nxs files."""
from __future__ import annotations

import argparse
import io
import json
import re
from concurrent.futures import ThreadPoolExecutor
from copy import copy

import numpy as np

from . import bucket
from .cli import scan_file
from .geometry import COLS, FIRST_FRAME, FRAME_STRIDE, PROJECTIONS, ROWS, LensMap

PIXEL_MM = 7.91e-3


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


def find_axis(lens: LensMap, key: str, guess: float, pool: ThreadPoolExecutor, views: int = 24, row0: int = 420, row1: int = 1700) -> dict:
    """The strip around the axis, seen half a turn apart and mirrored: where the axis lies in the middle of the picture (``axis``), how much it leans along
    the rows (``roll``), how much the rows are turned against the circles in which the scroll turns (``row_roll``), and ``match``, the correlation of the
    mirrored pictures.  ``error`` holds the standard errors of the three, from leaving out one pair of views at a time"""
    from scipy.ndimage import gaussian_filter, map_coordinates, spline_filter

    index = np.linspace(5, PROJECTIONS // 2 - 6, views).astype(int)
    darks, flats = range(2, 100, 8), range(100, 200, 4)
    need = [*darks, *flats, *(200 + index), *(200 + PROJECTIONS // 2 + index)]
    frames = dict(zip(need, pool.map(lambda i: _band(key, int(i), row0, row1)[:, :600], need)))
    dark = np.mean([frames[i] for i in darks], 0)
    flat = np.maximum(np.mean([frames[i] for i in flats], 0) - dark, 50)

    def detail(i: int) -> np.ndarray:
        line = -np.log(np.maximum((frames[i] - dark) / flat, 1e-3))
        return spline_filter(gaussian_filter(line, 1.0) - gaussian_filter(line, 9.0), 3).astype("f4")

    pairs = list(zip(pool.map(detail, 200 + index), pool.map(detail, 200 + PROJECTIONS // 2 + index)))
    reach = min(220.0, guess - 30)
    h, u = np.arange(row0 + 70, row1 - 70, 3.0), np.arange(-reach, reach + 1, 2.0)
    H, U = np.meshgrid(h, u, indexing="ij")
    shape = np.stack([np.ones_like(H), U / 100, (H - (ROWS - 1) / 2) / 500])      # the mirrored picture may lie elsewhere by a shift, a turn and a stretch
    lens, axis = copy(lens), guess
    for _ in range(9):
        c1, r1 = lens.raw_position(axis, h, u)
        c2, r2 = lens.raw_position(axis, h, -u)

        def compare(pair: tuple) -> tuple:
            p = map_coordinates(pair[0], (r1 - row0, c1), order=3, prefilter=False)
            q = map_coordinates(pair[1], (r2 - row0, c2), order=3, prefilter=False)
            down, along = np.gradient((p + q) / 2)
            slopes = np.concatenate([down / 3 * shape, along / 2 * shape]).reshape(6, -1)
            return slopes @ slopes.T, slopes @ (p - q - (p - q).mean()).ravel(), (p * q).sum() / np.sqrt((p * p).sum() * (q * q).sum())

        normal, right, match = (list(x) for x in zip(*pool.map(compare, pairs)))
        N, b = sum(normal), sum(right)
        step = np.linalg.solve(N, b)
        lens.row_roll += step[1] / 200
        lens.roll -= step[5] / 1000
        axis -= step[3] / 2
        if abs(step[[1, 3, 5]]).max() < 2e-3:
            break
    without = np.array([np.linalg.solve(N - n, b - r) for n, r in zip(normal, right)])
    error = np.sqrt((views - 1) / views * ((without - without.mean(0)) ** 2).sum(0))
    return dict(axis=float(axis), roll=float(lens.roll), row_roll=float(lens.row_roll), match=float(np.mean(match)), error=(float(error[3] / 2), float(error[5] / 1000), float(error[1] / 200)))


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
    camera = []
    with ThreadPoolExecutor(32) as pool:
        for r, tiles in sorted(found.items()):
            height = tiles[0]["height"] / PIXEL_MM
            m = find_axis(lens, tiles[0]["frames"], guess, pool)
            print(f"row {r}: height {height:.2f} px, axis {m['axis']:.3f} +- {m['error'][0]:.3f}, leans by {1e3 * m['roll']:+.3f} +- {1e3 * m['error'][1]:.3f} mrad, rows turned by {1e3 * m['row_roll']:+.3f} +- {1e3 * m['error'][2]:.3f} mrad, match {m['match']:.3f}", flush=True)
            camera.append((m["roll"], m["row_roll"]))
            rows.append(dict(height=height, tiles=[dict(key=tiles[k]["frames"], axis=m["axis"] + steps[k], z0=height + lifts[k], turn=round(float(above[r, k]), 4)) for k in range(3)]))
    g["map"]["roll"], g["map"]["row_roll"] = np.median(camera, 0).tolist()       # the camera stands still, so all rows share the two angles
    g["rows"], g["recorded"] = rows, curve.round(3).tolist()
    g["frame"] = dict(cx=a.centre[0], cy=a.centre[1], cz=int(np.ceil((max(r["height"] for r in rows) + 2160) / 8) * 8))
    with open(a.out, "w") as f:
        json.dump(g, f, indent=1)


if __name__ == "__main__":
    main()
