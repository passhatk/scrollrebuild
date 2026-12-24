"""Turns grey values into pictures that can be passed on: scale bar, coordinates, and where they come from."""
from __future__ import annotations

import numpy as np

UM = 7.91
RED, DEEP, BONE = (154, 47, 32), (94, 26, 17), (246, 236, 219)


def to_grey(image: np.ndarray, darkest: float, brightest: float) -> np.ndarray:
    return ((image - darkest) * (255 / (brightest - darkest))).clip(0, 255).astype("u1")


def _font(size: float):
    from PIL import ImageFont

    return ImageFont.load_default(size=max(int(size), 10))


def _bar(draw, x: int, y: int, voxels_per_pixel: float, size: int) -> None:
    """scale bar of a round length, about a fifth of the picture"""
    mm = max((m for m in (0.1, 0.2, 0.5, 1, 2, 5, 10, 20) if m * 1000 / UM / voxels_per_pixel < size * 0.28), default=0.1)
    n, h = mm * 1000 / UM / voxels_per_pixel, max(size // 170, 2)
    draw.rectangle([x - 2, y - h - 2, x + n + 2, y + 2], fill=(0, 0, 0))
    draw.rectangle([x, y - h, x + n, y], fill=BONE)
    draw.text((x, y - h - size // 120), f"{mm:g} mm", fill=BONE, font=_font(size / 34), anchor="lb", stroke_width=max(size // 400, 2), stroke_fill=(0, 0, 0))


def grid(image, field: tuple[int, int], title: str = "") -> None:
    """lines at every 1,000 voxels, with the numbers that ``--at`` and ``--box`` want"""
    from PIL import ImageDraw

    draw, size, (low, high) = ImageDraw.Draw(image, "RGBA"), image.width, field
    font = _font(size / 60)
    for v in range(-(-low // 1000) * 1000, high, 1000):
        p = round((v - low) / (high - low) * size)
        draw.line([(p, 0), (p, size)], fill=(*BONE, 46))
        draw.line([(0, p), (size, p)], fill=(*BONE, 46))
        draw.text((p + 4, 3), f"x {v:,}", fill=(*BONE, 215), font=font)
        draw.text((4, p + 3), f"y {v:,}", fill=(*BONE, 215), font=font)
    if title:
        draw.text((size - size // 80, size - size // 80), title, fill=BONE, font=_font(size / 34), anchor="rd", stroke_width=max(size // 340, 2), stroke_fill=(0, 0, 0))


def sheet(name: str, z: int, whole: np.ndarray, field: tuple[int, int], step: int, window: np.ndarray | None = None, box: tuple[int, int, int, int] | None = None, note: str = "", size: int = 1024):
    """The whole slice, and if there is a window, the window at full resolution beside it (a very large one is scaled down to 4,096 pixels)."""
    from PIL import Image, ImageDraw

    if window is not None:
        size = min(max(size, window.shape[1]), 4096)
    gap, foot = size // 64, size // 9
    wide = size * 2 + gap * 3 if window is not None else size + gap * 2
    out = Image.new("RGB", (wide, size + gap + foot), DEEP)
    left = Image.fromarray(to_grey(whole, 80, 215)).resize((size, size), Image.LANCZOS).convert("RGB")
    draw = ImageDraw.Draw(left)
    scale = whole.shape[1] * step / size          # voxels per pixel of the left picture
    _bar(draw, size // 40, size - size // 40, scale, size)
    if box is None:
        grid(left, field)
    else:
        y0, y1, x0, x1 = box
        corner = [(x0 - field[0]) / scale, (y0 - field[0]) / scale, (x1 - field[0]) / scale, (y1 - field[0]) / scale]
        draw.rectangle([c + d for c, d in zip(corner, (-3, -3, 3, 3))], outline=(0, 0, 0), width=8)
        draw.rectangle([c + d for c, d in zip(corner, (-1, -1, 1, 1))], outline=BONE, width=4)
    out.paste(left, (gap, gap))
    if window is not None:
        right = Image.fromarray(to_grey(window, 75, 215)).resize((size, size), Image.LANCZOS).convert("RGB")
        _bar(ImageDraw.Draw(right), size // 40, size - size // 40, window.shape[1] / size, size)
        out.paste(right, (size + gap * 2, gap))
    draw = ImageDraw.Draw(out)
    place = f"z {z:,}" if box is None else f"z {z:,}   y {(box[0] + box[1]) // 2:,}   x {(box[2] + box[3]) // 2:,}"
    draw.text((gap, size + gap + foot * 0.2), f"PHerc. {name[5:].split('_')[0].lstrip('0')}   {place}", fill=BONE, font=_font(size / 26))
    draw.text((gap, size + gap + foot * 0.62), note, fill=(227, 205, 182), font=_font(size / 48))
    return out
