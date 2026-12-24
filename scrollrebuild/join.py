"""One geometry file for a scroll that was scanned in two parts.

    python -m scrollrebuild.join lower.json upper.json --lift-mm 105 --out whole.json

For the upper part a jack lowered the scroll by about ``--lift-mm`` against the detector, and it did not come to rest at quite the same place.  Lower and upper part
show about 13 mm of the scroll twice.  There the same angle must give the same view, so lift, sideways shift and turn are measured from the raw views themselves."""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .axis import PIXEL_MM, _band
from .geometry import PROJECTIONS, ROWS, Row, Scan

ANGLES = 12           # views compared for lift and shift
TURNS = range(-4, 5)  # tenths of a degree tried for the turn


def _views(row: Row, frames: list[int]) -> dict[int, np.ndarray]:
    """line integrals of the tile that holds the axis"""
    darks, flats = range(0, 100, 10), range(100, 200, 5)
    key, need = row.tiles[0].key, [*darks, *flats, *(200 + f for f in frames)]
    with ThreadPoolExecutor(16) as pool:
        raw = dict(zip(need, pool.map(lambda i: _band(key, i, 0, ROWS), need)))
    dark = np.mean([raw[i] for i in darks], 0)
    flat = np.maximum(np.mean([raw[i] for i in flats], 0) - dark, 50)
    return {f: -np.log(np.maximum((raw[200 + f] - dark) / flat, 1e-3)) for f in frames}


class Overlap:
    """The lowest row of the upper part against the highest row of the lower part, on the ideal detector"""

    def __init__(self, lower: Scan, upper: Scan, lift: float):
        self.a, self.b = min(lower.rows, key=lambda r: r.height), max(upper.rows, key=lambda r: r.height)
        self.offset = lift + self.a.height - self.b.height      # the plane at height h of row a is expected at h + offset in row b
        first, last = max(60, 60 - self.offset), min(ROWS - 60, ROWS - 60 - self.offset)
        self.h, self.u = np.arange(np.ceil(first), np.floor(last)), np.arange(-150, 2200.0)
        self.at_a = lower.map.raw_position(self.a.tiles[0].axis, self.h, self.u)
        self.at_b = upper.map.raw_position(self.b.tiles[0].axis, self.h + self.offset, self.u)
        self.window = np.hanning(len(self.h))[:, None] * np.hanning(len(self.u))[None]

    def spectrum(self, view: np.ndarray, at) -> np.ndarray:
        from scipy.ndimage import gaussian_filter, map_coordinates

        image = map_coordinates(view, [at[1], at[0]], order=1)
        image = (gaussian_filter(image, 1.5) - gaussian_filter(image, 14)) * self.window
        return np.fft.rfft2(image / np.sqrt((image**2).sum()))

    def shift(self, A: np.ndarray, B: np.ndarray) -> tuple[float, float, float]:
        """(rows, columns) by which view B lies further on than view A, and their correlation there"""
        c = np.fft.irfft2(B * np.conj(A), (len(self.h), len(self.u)))
        peak, place = np.unravel_index(c.argmax(), c.shape), []
        for axis in (0, 1):
            before, here, after = (c[tuple((p + (d if k == axis else 0)) % n for k, (p, n) in enumerate(zip(peak, c.shape)))] for d in (-1, 0, 1))
            x = peak[axis] + (before - after) / (2 * (before - 2 * here + after))
            place.append(x if x < c.shape[axis] / 2 else x - c.shape[axis])
        return place[0], place[1], float(c.max())


def measure(lower: Scan, upper: Scan, lift: float, log=print) -> dict:
    both = Overlap(lower, upper, lift)
    angles = [k * (PROJECTIONS // ANGLES) for k in range(ANGLES)]
    tried = angles[::3]
    A = {i: both.spectrum(v, both.at_a) for i, v in _views(both.a, angles).items()}
    B = {j: both.spectrum(v, both.at_b) for j, v in _views(both.b, sorted({(i + k) % PROJECTIONS for i in tried for k in TURNS})).items()}
    score = np.mean([[both.shift(A[i], B[(i + k) % PROJECTIONS])[2] for k in TURNS] for i in tried], 0)
    top = int(np.clip(score.argmax(), 1, len(score) - 2))
    turn = TURNS[top] + (score[top - 1] - score[top + 1]) / (2 * (score[top - 1] - 2 * score[top] + score[top + 1]))
    log("  match by turn (tenths of a degree): " + ", ".join(f"{k:+d} {s:.3f}" for k, s in zip(TURNS, score)) + f" -> {turn:+.2f}")
    near = round(turn)
    left = [(i + near) % PROJECTIONS for i in angles if (i + near) % PROJECTIONS not in B]
    B |= {j: both.spectrum(v, both.at_b) for j, v in _views(both.b, left).items()}
    found = np.array([both.shift(A[i], B[(i + near) % PROJECTIONS]) for i in angles])
    t = np.deg2rad((np.array(angles) + near - turn) * 0.1)
    M = np.stack([np.cos(t), np.sin(t), np.ones(len(t))], 1)
    (dx, dy, off), (ca, sa, up) = np.linalg.lstsq(M, found[:, 1], rcond=None)[0], np.linalg.lstsq(M, found[:, 0], rcond=None)[0]
    rest = (found[:, 1] - M @ [dx, dy, off]).std()
    tilt = np.hypot(ca, sa) / self_middle(both)
    log(f"  lift {lift + up:.2f} px ({(lift + up) * PIXEL_MM:.3f} mm), shift x {dx:+.2f} y {dy:+.2f} px (left over {rest:.2f}), axes differ by {off:+.2f} px, tilt {tilt * 1e3:.2f} px per 1000, correlation of the views {found[:, 2].mean():.2f}")
    return dict(lift=lift + up, shift=[dx, dy], turn=-turn, left_over=rest, tilt_per_1000=tilt * 1e3, correlation=float(found[:, 2].mean()))


def self_middle(both: Overlap) -> float:
    """distance from the axis on which the window rests"""
    return float((np.hanning(len(both.u)) * both.u).sum() / np.hanning(len(both.u)).sum())


def join(lower: dict, upper: dict, found: dict) -> dict:
    """the upper rows, moved into the frame of the lower part"""
    rows = [dict(r) for r in lower["rows"]]
    for r in upper["rows"]:
        tiles = [dict(t, z0=t["z0"] - found["lift"]) for t in r["tiles"]]
        rows.append(dict(height=r["height"] - found["lift"], tiles=tiles, shift=found["shift"], turn=found["turn"]))
    return dict(lower, rows=rows, join=found)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("lower")
    p.add_argument("upper")
    p.add_argument("--lift-mm", type=float, default=105.0, help="difference of y_lab_jack in the scan's metadata")
    p.add_argument("--out", required=True)
    a = p.parse_args()
    with open(a.lower) as f, open(a.upper) as g:
        lower, upper = json.load(f), json.load(g)
    print(a.lower)
    whole = join(lower, upper, measure(Scan(lower), Scan(upper), a.lift_mm / PIXEL_MM))
    with open(a.out, "w") as f:
        json.dump(whole, f, indent=1)


if __name__ == "__main__":
    main()
