"""One geometry file for a scroll that was scanned in two parts.

    python -m scrollrebuild.join lower.json upper.json --lift-mm 105 --out whole.json

For the upper part a jack lowered the scroll by about ``--lift-mm`` against the detector, and it did not come to rest at quite the same place.  Lower and upper part
overlap by about 13 mm, of which 8 mm had light in both.  There the same angle must give the same view, so lift, sideways shift, turn and lean are measured from the raw views themselves."""
from __future__ import annotations

import argparse
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from scipy import fft

from .axis import PIXEL_MM, _band
from .geometry import PROJECTIONS, ROWS, Row, Scan

ANGLES = 12           # views compared for lift and shift
TURNS = range(-4, 5)  # tenths of a degree tried for the turn
STRIPS = (300, 700, 1100, 1500, 1900)      # distances from the axis at which the height is compared, for the lean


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

    def image(self, view: np.ndarray, at) -> np.ndarray:
        from scipy.ndimage import gaussian_filter, map_coordinates

        image = map_coordinates(view, [at[1], at[0]], order=1)
        return gaussian_filter(image, 1.5) - gaussian_filter(image, 14)

    def spectrum(self, image: np.ndarray, distance: float | None = None) -> np.ndarray:
        """of the whole image, or of a strip of 600 columns at a distance from the axis"""
        window = self.window
        if distance is not None:
            window = np.hanning(len(self.h))[:, None] * (np.cos(np.clip((self.u - distance) / 300, -1, 1) * np.pi / 2) ** 2)[None]
        image = (image * window).astype("f4")
        return fft.rfft2(image / np.sqrt((image**2).sum()), workers=-1)

    def shift(self, A: np.ndarray, B: np.ndarray) -> tuple[float, float, float]:
        """(rows, columns) by which view B lies further on than view A, and their correlation there"""
        c = fft.irfft2(B * np.conj(A), (len(self.h), len(self.u)), workers=-1)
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
    a = {i: both.image(v, both.at_a) for i, v in _views(both.a, angles).items()}
    b = {j: both.image(v, both.at_b) for j, v in _views(both.b, sorted({(i + k) % PROJECTIONS for i in tried for k in TURNS})).items()}
    A, B = ({i: both.spectrum(v) for i, v in views.items()} for views in (a, b))
    score = np.mean([[both.shift(A[i], B[(i + k) % PROJECTIONS])[2] for k in TURNS] for i in tried], 0)
    top = int(np.clip(score.argmax(), 1, len(score) - 2))
    turn = TURNS[top] + (score[top - 1] - score[top + 1]) / (2 * (score[top - 1] - 2 * score[top] + score[top + 1]))
    log("  match by turn (tenths of a degree): " + ", ".join(f"{k:+d} {s:.3f}" for k, s in zip(TURNS, score)) + f" -> {turn:+.2f}")
    # The right angle lies between two raw views.  From one to the next what is near moves against what is far by up to 10 pixels, so both are compared,
    # and the place between them that leaves least over is the turn.
    first = int(np.floor(turn))
    pairs = [[(i + k) % PROJECTIONS for i in angles] for k in (first, first + 1)]
    b |= {j: both.image(v, both.at_b) for j, v in _views(both.b, sorted({j for p in pairs for j in p} - set(b))).items()}
    found = np.array([[both.shift(A[i], B[j] if j in B else both.spectrum(b[j])) for i, j in zip(angles, p)] for p in pairs])
    t = np.deg2rad(np.array(angles) * 0.1)
    M, step = np.stack([np.cos(t), np.sin(t), np.ones(len(t))], 1), found[1, :, 1] - found[0, :, 1]
    dx, dy, off, part = np.linalg.lstsq(np.c_[M, -step], found[0, :, 1], rcond=None)[0]
    if not -0.2 < part < 1.2:
        part = turn - first
        dx, dy, off = np.linalg.lstsq(M, found[0, :, 1] + part * step, rcond=None)[0]
    turn = first + part
    rest = (found[0, :, 1] + part * step - M @ [dx, dy, off]).std()
    strips = np.array([[both.shift(both.spectrum(a[i], u), both.spectrum(b[j], u)) for i, j in zip(angles, p) for u in STRIPS] for p in pairs])
    strips = (1 - part) * strips[0] + part * strips[1]
    U = np.repeat(M[:, :2], len(STRIPS), 0) * np.tile(STRIPS, len(angles))[:, None]
    lean, up, uneven = plane(U, strips[:, 0], strips[:, 2])
    match = float((1 - part) * found[0, :, 2].mean() + part * found[1, :, 2].mean())
    log(f"  lift {lift + up:.2f} px ({(lift + up) * PIXEL_MM:.3f} mm), shift x {dx:+.2f} y {dy:+.2f} px (left over {rest:.2f}), turn {turn:+.3f}, axes differ by {off:+.2f} px, lean {lean[0] * 1e3:+.3f} {lean[1] * 1e3:+.3f} rows per 1000 px (left over {uneven:.2f} rows), correlation of the views {match:.2f}")
    turn += both.b.tiles[0].turn - both.a.tiles[0].turn          # what the stage recorded is in the angles already
    dx, dy = dx + both.a.drift[0] - both.b.drift[0], dy + both.a.drift[1] - both.b.drift[1]      # the same for how far the scroll had moved by these rows
    return dict(lift=float(lift + up), shift=[float(dx), float(dy)], turn=float(-turn), lean=lean, left_over=float(rest), left_over_rows=uneven, correlation=match)


def plane(U: np.ndarray, rows: np.ndarray, weight: np.ndarray) -> tuple[list[float], float, float]:
    """rows = U @ lean + up, with matches that lie far off left out -> (lean, up, what is left over)"""
    M, use = np.c_[U, np.ones(len(U))], np.ones(len(U), bool)
    for _ in range(5):
        w = np.sqrt(np.maximum(weight, 0)) * use
        fit = np.linalg.lstsq(M * w[:, None], rows * w, rcond=None)[0]
        off = abs(rows - M @ fit)
        use = off < max(3 * 1.4826 * np.median(off), 0.3)
    return [float(fit[0]), float(fit[1])], float(fit[2]), float((rows - M @ fit)[use].std())


def join(lower: dict, upper: dict, found: dict) -> dict:
    """the upper rows, moved into the frame of the lower part"""
    rows = [dict(r) for r in lower["rows"]]
    for r in upper["rows"]:
        tiles = [dict(t, z0=t["z0"] - found["lift"]) for t in r["tiles"]]
        rows.append(dict(r, height=r["height"] - found["lift"], tiles=tiles, shift=found["shift"], turn=found["turn"], lean=found["lean"]))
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
