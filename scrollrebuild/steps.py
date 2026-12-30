"""Where every row of tiles was, and where the scroll stood, measured in the raw frames.

    python -m scrollrebuild.steps lower.json --out lower.json

``axis.py`` takes the height of every row from the stage, and the step from tile to tile within a row from the calibration of one pair of rows.  In the scans of
March 2025 the stage is off by up to 8 µm from one row to the next, which is a whole slice.  Neighbouring rows overlap, and 2 mm of the scroll were in the light
of both.  There the same angle must give the same picture, so the frames themselves tell how far the rows lie apart.  The same holds for tiles side by side.

A scroll that was just put on the stage settles.  In some scans it moved sideways by more than a voxel until the second row was scanned.  The frames show that
too: a point that moved lies off by a distance that goes up and down once per turn."""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .axis import _band
from .cli import scan_file
from .geometry import COLS, PROJECTIONS, ROWS, Scan, Tile

LIT = 300, 1845       # detector rows that had enough light


def _details(tile: Tile, row0: int, row1: int, frames: list[int], pool) -> dict[int, np.ndarray]:
    """fine detail of the line integrals, detector rows row0..row1"""
    from scipy.ndimage import gaussian_filter

    darks, flats = range(4, 100, 24), range(101, 200, 12)
    need = [*darks, *flats, *(200 + f for f in frames)]
    raw = dict(zip(need, pool.map(lambda i: _band(tile.key, i, row0, row1), need)))
    dark = np.mean([raw[i] for i in darks], 0)
    flat = np.maximum(np.mean([raw[i] for i in flats], 0) - dark, 50)

    def one(f: int) -> np.ndarray:
        line = -np.log(np.maximum((raw[200 + f] - dark) / flat, 1e-3))
        return gaussian_filter(line, 1.0) - gaussian_filter(line, 9.0)

    return {f: one(f) for f in frames}


def between(scan: Scan, a: Tile, b: Tile, heights: np.ndarray, distances: np.ndarray, pool, views: int = 16) -> dict | None:
    """Heights (above the zero of the stage) and distances from the axis that both tiles saw: by how much tile ``a`` shows the papyrus further on than ``b``,
    in ``rows`` and in ``columns``, and how far the scroll itself had ``moved`` sideways (x, y) from ``b`` to ``a``, which shows once per turn.  Each with its
    standard error, and ``match``, the correlation of the pictures.  None if they don't match"""
    from scipy import fft
    from scipy.ndimage import map_coordinates

    def lines(t: Tile) -> tuple[int, int]:
        return max(int(heights[0] - t.z0) - 25, 0), min(int(heights[-1] - t.z0) + 27, ROWS)

    def sample(picture: np.ndarray, t: Tile, down: float, along: float) -> np.ndarray:
        column, row = scan.map.raw_position(t.axis, heights - t.z0 - down, distances - along)
        return np.where((column > 20) & (column < COLS - 20), map_coordinates(picture, (row - lines(t)[0], column), order=3), 0)

    # the beam opens, so tile b sees the angle of view v of tile a between two of its own views
    later = a.turn - b.turn + scan.fan * (a.axis - b.axis)
    first = int(np.floor(later))
    part = later - first
    chosen = np.linspace(40, PROJECTIONS - 100, views).astype(int)
    A = _details(a, *lines(a), [int(v) for v in chosen], pool)
    B = _details(b, *lines(b), sorted({int(v) + first + k for v in chosen for k in (0, 1)}), pool)
    window = np.hanning(len(heights))[:, None] * np.hanning(len(distances))[None]
    ours = {v: sample(A[v], a, 0, 0) * window for v in A}
    turn = np.deg2rad((np.array(list(ours)) + a.turn) * 0.1)
    once = np.stack([np.ones(len(turn)), np.cos(turn), np.sin(turn)], 1)       # a scroll that moved by (x, y) lies further from the axis by x cos + y sin
    down, along = 0.0, np.zeros(3)
    for _ in range(2):      # the second time at the place that the first one found

        def shift(v: int, there: float) -> tuple[float, float, float]:
            x, y = ours[v], sample((1 - part) * B[v + first] + part * B[v + first + 1], b, down, there) * window
            c = fft.irfft2(fft.rfft2(x) * np.conj(fft.rfft2(y)), x.shape)
            peak, place = np.unravel_index(c.argmax(), c.shape), []
            for axis in (0, 1):
                before, here, after = (c[tuple((p + (d if k == axis else 0)) % n for k, (p, n) in enumerate(zip(peak, c.shape)))] for d in (-1, 0, 1))
                p = peak[axis] + (before - after) / (2 * (before - 2 * here + after))
                place.append(p if p < c.shape[axis] / 2 else p - c.shape[axis])
            return place[0] * (heights[1] - heights[0]), place[1] * (distances[1] - distances[0]), c.max() / np.sqrt((x * x).sum() * (y * y).sum())

        found = np.array([shift(v, x) for v, x in zip(ours, once @ along)])
        good = (found[:, 2] > 0.2) & (abs(found[:, :2]) < 6).all(1)
        if good.sum() < views / 2:
            return None
        middle = np.median(found[good, 0])
        for _ in range(4):
            fit = np.linalg.lstsq(once[good], found[good, 1], rcond=None)[0]
            off = abs(found[:, 1] - once @ fit)
            good &= off < max(4 * 1.48 * np.median(off[good]), 0.05)
        down, along = down + middle, along + fit
    n = good.sum()
    error = 1.48 * np.median(abs(found[good, 0] - middle)) / np.sqrt(n), 1.48 * np.median(off[good]) / np.sqrt(n - 3)
    return dict(rows=float(down), columns=float(along[0]), moved=(float(along[1]), float(along[2])), error=(float(error[0]), float(error[1])), match=float(np.median(found[:, 2])))


def side_by_side(scan: Scan, row: int, pool) -> dict | None:
    """the first two tiles of a row, over 700 detector rows.  They share 240 columns"""
    a, b = scan.rows[row].tiles[:2]
    return between(scan, a, b, np.arange(a.z0 + 600, a.z0 + 1300), np.arange(22 - b.axis, COLS - 26 - a.axis), pool)


def one_above_the_other(scan: Scan, below: int, above: int, pool) -> dict | None:
    """the first tile of two rows that follow each other in height"""
    a, b = scan.rows[below].tiles[0], scan.rows[above].tiles[0]
    last = a.z0 + LIT[1]
    first = max(b.z0 + LIT[0], last - 420)
    return between(scan, a, b, np.arange(first, last), np.arange(-190.0, 2250, 2), pool) if last - first > 100 else None


def moves(scan: Scan, steps: dict[tuple[int, int], tuple[float, float, float]]) -> np.ndarray:
    """By how much every row lies higher than the file says, and how far the scroll stood sideways (x, y) while it was scanned, from the steps {(below, above):
    the same}.  Where a scroll was scanned in two parts, the two rows at the joint stay, because the joint was measured with them.  Otherwise the mean height
    stays, and the place where the scroll stood in most rows"""
    out = np.zeros((len(scan.rows), 3))
    places = {r.place for r in scan.rows}
    for place in places:
        part = sorted((k for k, r in enumerate(scan.rows) if r.place == place), key=lambda k: scan.rows[k].height)
        way = np.cumsum([(0.0, 0.0, 0.0)] + [steps.get(pair, (0.0, 0.0, 0.0)) for pair in zip(part, part[1:])], 0)
        if len(places) == 1:
            way -= [way[:, 0].mean(), *np.median(way[:, 1:], 0)]
        else:       # the lower part of the scroll was scanned with the stage high up, and its lowest row meets the highest one of the other part
            way -= way[0 if scan.rows[part[0]].shift == (0.0, 0.0) else -1]
        out[part] = way
    return out


def move(config: dict, way: np.ndarray, rows: float, columns: float) -> dict:
    """the geometry with every row moved by ``way``, and from tile to tile in a row by ``rows`` higher and by ``columns`` further from the axis than before"""
    config = json.loads(json.dumps(config))
    for r, (h, x, y) in zip(config["rows"], np.asarray(way).tolist()):
        r["height"] += h
        r["drift"] = [round(old + new, 3) for old, new in zip(r.get("drift", (0.0, 0.0)), (x, y))]
        for k, t in enumerate(r["tiles"]):
            t["z0"] += h + k * rows
            t["axis"] -= k * columns
    return config


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("file", help="geometry file, or the name of a scroll")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    with open(scan_file(a.file)) as f:
        config = json.load(f)
    scan, steps, beside = Scan(config), {}, []
    order = sorted(range(len(scan.rows)), key=lambda k: scan.rows[k].height)
    with ThreadPoolExecutor(32) as pool:
        for k in sorted({int(round(x)) for x in np.linspace(0, len(order) - 1, 4)}):
            m = side_by_side(scan, k, pool)
            print(f"row {k}, first tile against the second: " + (f"{m['rows']:+.2f} +- {m['error'][0]:.2f} rows, {m['columns']:+.2f} +- {m['error'][1]:.2f} columns, match {m['match']:.2f}" if m else "no match"), flush=True)
            beside += [(m["rows"], m["columns"])] if m else []
        for i, j in zip(order, order[1:]):
            if scan.rows[i].place != scan.rows[j].place:
                continue
            m = one_above_the_other(scan, i, j, pool)
            print(f"rows {i} and {j}, {scan.rows[j].height - scan.rows[i].height:.1f} apart by the stage: " + (f"{m['rows']:+.2f} +- {m['error'][0]:.2f} more by the frames, and the scroll moved by x {-m['moved'][0]:+.2f} y {-m['moved'][1]:+.2f} +- {m['error'][1]:.2f}, match {m['match']:.2f}" if m else "no match"), flush=True)
            if m:
                steps[i, j] = m["rows"], -m["moved"][0], -m["moved"][1]
    rows, columns = np.median(beside, 0) if beside else (0.0, 0.0)
    with open(a.out, "w") as f:
        json.dump(move(config, moves(scan, steps), float(rows), float(columns)), f, indent=1)


if __name__ == "__main__":
    main()
