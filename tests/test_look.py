"""The light path of ``look``: a scroll with known values, seen through a made-up detector, must come back from fewer views as well."""
import numpy as np
import pytest

from scrollrebuild import bucket
from scrollrebuild.cli import load
from scrollrebuild.geometry import COLS, FIRST_FRAME, FRAME_STRIDE, PIXEL_CM
from scrollrebuild.look import AIR, GAIN, Slice

DISCS = [(120.0, -300.0, 90.0, 1.2), (-420.0, 210.0, 60.0, 2.0), (30.0, 20.0, 25.0, 1.5), (3100.0, 900.0, 150.0, 1.0)]      # x, y, radius (pixels), attenuation per cm


def detector(slice_: Slice):
    """raw rows as the camera would have written them; the same absorption in every row, flat field 20,000, dark field 100"""
    tiles = {t.key: t for t in slice_.tiles}

    def read(conn, key, start, view, tries=9):
        t = tiles[key]
        frame, rest = divmod(start - FIRST_FRAME, FRAME_STRIDE)
        assert rest == t.row0 * COLS * 2 and len(view) == t.size
        line = np.full(COLS, 100.0)
        if frame >= 100:
            line += 20000
        if frame >= 200:
            theta = np.deg2rad(slice_.scan.angle(t.row, t.tile, np.array(frame - 200), t.height, np.arange(COLS)) * 0.1)      # every column has its own direction
            u = np.interp(np.arange(COLS), t.columns, t.distance)
            absorbed = np.zeros(COLS)
            for x, y, r, mu in DISCS:
                d = u - (x * np.cos(theta) + y * np.sin(theta))
                absorbed += 2 * mu * PIXEL_CM * np.sqrt(np.clip(r * r - d * d, 0, None))
            line = 100 + 20000 * np.exp(-absorbed)
        view[:] = np.repeat(np.round(line).astype("<u2")[None], t.row1 - t.row0, 0).tobytes()

    return read


@pytest.mark.parametrize("box, every", [((3840, 4352, 3840, 4352), 1), ((3000, 3512, 7000, 7512), 1), ((3840, 4352, 3840, 4352), 2)], ids=["middle", "rim", "every second view"])
def test_values_come_back(monkeypatch, box, every):
    _, scan, _ = load("PHerc1212")
    s = Slice(scan, 13500, threads=4)
    monkeypatch.setattr(bucket, "read_range_into", detector(s))
    s.read(s.views_for(box, every))
    image = (s.image(box) - AIR) / GAIN
    y0, y1, x0, x1 = box
    Y, X = np.mgrid[y0:y1, x0:x1]
    X, Y = X - scan.cx + s.row.shift[0], -(Y - scan.cy) + s.row.shift[1]
    checked, outside = 0, np.ones(X.shape, bool)
    for x, y, r, mu in DISCS:
        distance = np.hypot(X - x, Y - y)
        inside = distance < r - 6
        outside &= distance > r + 8
        if inside.sum() > 500:
            assert abs(image[inside].mean() / mu - 1) < 0.03
            checked += 1
    assert checked >= 1
    assert abs(image[outside].mean()) < 0.03
