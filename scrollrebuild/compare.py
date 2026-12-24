"""Rebuilds a small piece of a scroll and compares it with a volume that is already published, or, for a scroll that was scanned in two parts,
rebuilds a piece that both parts show from each of them and compares the two.

Prints where the two fit best and how well they agree for coarse and fine detail.  Needs 3 to 5 GB of raw data per run and about a minute, also without a graphics card."""
from __future__ import annotations

import json
import os
import tempfile
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from . import bucket
from .geometry import Scan
from .rebuild import Recipe, rebuild

SEARCH = 8        # slices looked through above and below


def published(prefix: str, box: tuple[int, int, int, int, int, int]) -> np.ndarray:
    """one box of a public zarr (v2) volume at full resolution"""
    import numcodecs

    meta = json.loads(bucket.read(f"{prefix}/0/.zarray"))
    codec = numcodecs.get_codec(meta["compressor"]) if meta["compressor"] else None
    chunks, shape, dot = meta["chunks"], meta["shape"], meta.get("dimension_separator", ".")
    low, high = np.array(box[::2]), np.array(box[1::2])
    out = np.zeros(high - low, meta["dtype"])

    def one(index: tuple[int, ...]) -> None:
        key = f"{prefix}/0/{dot.join(map(str, index))}"
        if not any(k == key for k, _, _ in bucket.listing(key)):      # empty chunks are not stored
            return
        data = bucket.read(key)
        block = np.frombuffer(codec.decode(data) if codec else data, meta["dtype"]).reshape(chunks)
        start = np.array(index) * chunks
        a, b = np.maximum(low, start), np.minimum(high, start + chunks)
        out[tuple(slice(p, q) for p, q in zip(a - low, b - low))] = block[tuple(slice(p, q) for p, q in zip(a - start, b - start))]

    ranges = [range(max(lo, 0) // c, (min(hi, s) - 1) // c + 1) for lo, hi, c, s in zip(low, high, chunks, shape)]
    with ThreadPoolExecutor(32) as pool:
        list(pool.map(one, [(i, j, k) for i in ranges[0] for j in ranges[1] for k in ranges[2]]))
    return out


def agreement(mine: np.ndarray, other: np.ndarray) -> dict:
    """mine: one slice; other: 2 * SEARCH + 1 slices around the same height -> best offset and correlation by detail size"""
    window = np.multiply.outer(np.hanning(mine.shape[0] + 2)[1:-1], np.hanning(mine.shape[1] + 2)[1:-1])
    fy, fx = np.fft.fftfreq(mine.shape[0])[:, None], np.fft.rfftfreq(mine.shape[1])[None]
    f = np.hypot(fy, fx)
    coarse = np.exp(-((f / 0.12) ** 2)) * (1 - np.exp(-((f / 0.02) ** 2)))

    def spectrum(image):
        image = image.astype(float)
        return np.fft.rfft2((image - image.mean()) * window)

    A, best = spectrum(mine), None
    for d in range(len(other)):
        B = spectrum(other[d])
        c = np.fft.irfft2(B * np.conj(A) * coarse, mine.shape)
        c /= np.sqrt((abs(A) ** 2 * coarse).sum() * (abs(B) ** 2 * coarse).sum()) * 2 / mine.size
        if best is None or c.max() > best[0]:
            j = np.unravel_index(c.argmax(), c.shape)
            best = c.max(), d, [int(q if q < n // 2 else q - n) for q, n in zip(j, c.shape)], B
    score, d, (dy, dx), B = best
    phase = np.angle(B * np.conj(A) * np.exp(2j * np.pi * (fy * dy + fx * dx)))
    weight = abs(A * B) * (f < 0.12) * (f > 0.01)
    normal = np.array([[(weight * fy * fy).sum(), (weight * fy * fx).sum()], [(weight * fy * fx).sum(), (weight * fx * fx).sum()]])
    rest = np.linalg.solve(normal, [(weight * fy * phase).sum(), (weight * fx * phase).sum()]) / (-2 * np.pi)
    A = A * np.exp(-2j * np.pi * (fy * (dy + rest[0]) + fx * (dx + rest[1])))
    rows = []
    for low in np.arange(0, 0.5, 0.05):
        ring = (f >= low) & (f < low + 0.05)
        both = (B[ring] * np.conj(A[ring])).sum().real
        rows.append((1 / (low + 0.025), both / np.sqrt((abs(A[ring]) ** 2).sum() * (abs(B[ring]) ** 2).sum())))
    return dict(slices=d - SEARCH, rows=dy + rest[0], columns=dx + rest[1], coarse=score, by_detail=rows)


def report(r: dict) -> None:
    print(f"best fit: {r['slices']:+d} slices, {r['rows']:+.2f} rows, {r['columns']:+.2f} columns; correlation of coarse detail {r['coarse']:.3f}")
    print("voxels per cycle  " + " ".join(f"{size:5.1f}" for size, _ in r["by_detail"]))
    print("correlation       " + " ".join(f"{c:5.2f}" for _, c in r["by_detail"]))


def side_by_side(mine: np.ndarray, other: np.ndarray, file: str, gap: int = 12) -> None:
    """both pieces at full size, this tool's on the left; each is stretched between its own darkest and brightest half per cent"""
    from PIL import Image

    def stretched(image):
        low, high = np.percentile(image, (0.5, 99.5))
        return ((image.astype(float) - low) * (255 / max(high - low, 1))).clip(0, 255).astype("u1")

    line = np.full((mine.shape[0], gap), 255, "u1")
    Image.fromarray(np.hstack([stretched(mine), line, stretched(other)])).save(file, quality=92)


def rebuilt(scan: Scan, box: tuple[int, ...], recipe: Recipe, device: str | None) -> np.ndarray:
    with tempfile.TemporaryDirectory() as folder:
        file = os.path.join(folder, "piece.npy")
        rebuild(scan, box, file, recipe, batch=min(box[1] - box[0] + 10, 128), processes=4, device=device, buffers=1)
        return np.load(file)


def compare(scan: Scan, box: tuple[int, ...], volume: str | None, recipe: Recipe, device: str | None, picture: str | None) -> None:
    z0, z1, *field = box
    middle = (z0 + z1) // 2
    around = (middle - SEARCH, middle + SEARCH + 1, *field)
    if volume:
        mine = rebuilt(scan, box, recipe, device)
        other = published(volume, around)
    else:
        lower, upper = scan.parts()
        mine = rebuilt(lower, box, recipe, device)
        other = rebuilt(upper, around, recipe, device)
    fit = agreement(mine[middle - z0], other)
    report(fit)
    if picture:
        side_by_side(mine[middle - z0], other[fit["slices"] + SEARCH], picture)
