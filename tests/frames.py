"""Made-up raw frames, for tests that run a whole batch without the network."""
import re

import numpy as np

from scrollrebuild.geometry import COLS
from scrollrebuild.views import Batch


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
