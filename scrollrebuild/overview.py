"""Quick pictures of a whole scroll: the full field at a few heights, with a grid of voxel coordinates.

About 230 MB of raw data and 15 to 25 seconds per height; no PyTorch and no graphics card."""
from __future__ import annotations

import numpy as np

from .geometry import Scan
from .look import FIELD, Slice, ticker
from .picture import DEEP, _font, grid, to_grey

STEP = 4                  # voxels per pixel


def overview(scan: Scan, heights: list[int], every: int = 2, connections: int = 32, progress=ticker) -> list[np.ndarray]:
    """one picture for every height, one pixel for STEP x STEP voxels of FIELD, on the same scale as the volumes"""
    out = []
    for z in heights:
        s = Slice(scan, z, threads=connections, progress=progress)
        s.read(s.views_for((*FIELD, *FIELD), every))
        out.append(s.image((*FIELD, *FIELD), STEP))
    return out


def sheet(images: list[np.ndarray], heights: list[int], name: str, note: str = "", size: int = 1024):
    """all heights side by side on one picture, and below them where the data come from"""
    from PIL import Image, ImageDraw

    columns = int(np.ceil(np.sqrt(len(images))))
    rows, foot = -(-len(images) // columns), size // 20
    out = Image.new("RGB", (columns * size, rows * size + foot), DEEP)
    for k, (image, z) in enumerate(zip(images, heights)):
        tile = Image.fromarray(to_grey(image, 80, 215)).resize((size, size), Image.LANCZOS).convert("RGB")
        grid(tile, FIELD, f"{name}   z {z:,}")
        out.paste(tile, (k % columns * size, k // columns * size))
    ImageDraw.Draw(out).text((size // 64, rows * size + foot // 2), note, fill=(227, 205, 182), font=_font(size / 48), anchor="lm")
    return out
