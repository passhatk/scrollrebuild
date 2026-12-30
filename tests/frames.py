"""Made-up raw frames, for tests that run a whole batch without the network."""
import re

import numpy as np

from scrollrebuild.geometry import COLS, LensMap
from scrollrebuild.views import Batch

LENS = dict(i=[0, 2, 1, 2], j=[2, 0, 1, 1], eu=[-0.4, 0.07, -0.7, 0.1], ev=[-0.3, -0.44, 0.1, 6.0], c0=1280.0, cs=1280.0, v0=1079.5, vs=1080.0)


def raw_frames(sights: list[Batch]) -> bytes:
    """made-up frames in which every pixel depends on its place on the detector and the frame's number"""
    parts = []
    c = np.arange(COLS)[None, None]
    for tile in (tile for batch in sights for tile in batch.tiles):
        n = int(re.findall(r"\d+", tile.key)[-1]) % 7                 # the same tile always shows the same
        i, r = tile.frames[:, None, None], np.arange(tile.row0, tile.row1)[None, :, None]
        shade = 0.55 + 0.25 * np.sin(0.31 * r + 0.8 * n) * np.cos(0.23 * c + 0.05 * i) + 0.1 * np.sin(1.9 * r + 1.3 * c + 0.7 * i)
        parts.append(np.where(i < 100, 100, np.where(i < 200, 40000, 100 + 39900 * shade)).astype("<u2").tobytes())
    return b"".join(parts)


def grains(lens: LensMap, tiles: dict[str, tuple[float, ...]], x: np.ndarray, depth: np.ndarray, h: np.ndarray, fan: float = 0.0, width: int = COLS):
    """A stand-in for ``axis._band``: grains at (x, depth) from the axis and at height h turn in front of tiles that stand where ``tiles`` says, as key -> (column
    of the axis, height), and if the grains had moved by then, also how far in x and depth.  Only the first ``width`` columns show them"""
    strength = np.random.default_rng(2).uniform(0.02, 0.08, len(x))

    def band(key: str, number: int, row0: int, row1: int) -> np.ndarray:
        picture = np.full((row1 - row0, COLS), 100.0 if number < 100 else 40100.0, "f4")
        if number < 200:
            return picture
        place, height, by_x, by_depth = (*tiles[key], 0.0, 0.0)[:4]
        t = np.deg2rad((number - 200) * 0.1)
        u = (x + by_x) * np.cos(t) + (depth + by_depth) * np.sin(t)
        t = t + np.deg2rad(0.1) * fan * (place + u - (COLS - 1) / 2)       # the beam opens a little
        u = (x + by_x) * np.cos(t) + (depth + by_depth) * np.sin(t)
        seen = (place + u > 0) & (place + u < width) & (h - height > row0 - 20) & (h - height < row1 + 20)
        u, up, dark = u[seen], h[seen] - height, strength[seen]
        found = []
        for k in range(0, len(u), 300):                                    # raw_position wants a grid, so every grain is one entry of a diagonal
            c, r = lens.raw_position(place, up[k:k + 300], u[k:k + 300])
            found.append((np.diagonal(c), np.diagonal(r)))
        column, row = (np.concatenate(v) for v in zip(*found))
        shade, d = np.zeros((row1 - row0, width), "f4"), np.arange(-6, 7)
        for c, r, s in zip(column, row - row0, dark):
            i, j = int(round(r)), int(round(c))
            if 6 <= i < len(shade) - 6 and 6 <= j < width - 6:
                shade[i - 6:i + 7, j - 6:j + 7] += s * np.outer(np.exp(-((i + d - r) ** 2) / 8), np.exp(-((j + d - c) ** 2) / 8))
        picture[:, :width] = 100 + 40000 * np.exp(-shade)
        return picture

    return band
