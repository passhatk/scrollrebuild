"""The nine geometry files: the lens map must invert, the tiles must meet without gaps, and every slice must be covered exactly once."""
import glob
import os

import numpy as np
import pytest

import scrollrebuild
from scrollrebuild.axis import recorded
from scrollrebuild.geometry import COLS, PROJECTIONS, ROWS, U_LEFT, Scan, blend_weights

FILES = sorted(glob.glob(os.path.join(os.path.dirname(scrollrebuild.__file__), "scans", "*.json")))


@pytest.mark.parametrize("path", FILES, ids=os.path.basename)
def test_geometry(path):
    scan = Scan.load(path)
    for row in scan.rows:
        axes = [t.axis for t in row.tiles]
        u = np.arange(-U_LEFT, int(2540 - axes[-1])).astype(float)
        weights = blend_weights(axes, u)
        seen = u + axes[0] > 16      # PHerc0172's axis lies 28 columns closer to the edge of the detector than U_LEFT asks for
        assert np.allclose(weights.sum(0)[seen][:-60], 1)      # the last columns fade out in air
        for tile, w in zip(row.tiles, weights):
            lit = u[w > 0][::50]
            h = np.array([0.0, 700.0, 1500.0, ROWS - 1.0])
            column, line = scan.map.raw_position(tile.axis, h, lit)
            assert column.min() > -32 and column.max() < COLS + 31
            du, dv = scan.map.displacement(column, line)
            H, U = np.meshgrid(h, lit, indexing="ij")
            y = H - scan.map.row_roll * U
            x = tile.axis + U + scan.map.roll * (y - (ROWS - 1) / 2)
            inside = (line >= 0) & (line <= ROWS - 1)
            assert np.abs(column + du - x)[inside].max() < 1e-3 and np.abs(line + dv - y)[inside].max() < 1e-3      # there and back, in pixels
    low, high = scan.covered()
    batches = scan.batches(low, high, 128)
    assert (np.concatenate([z for z, _ in batches]) == np.arange(low, high)).all()
    for z, sights in batches:
        assert len(z) <= 128 and len({row.place for row, _, _ in sights}) == 1 and np.allclose(sum(share for _, _, share in sights), 1)
        for row, h, share in sights:
            assert h.min() >= 0 and h.max() <= ROWS - 1 and share.min() > 0
    assert 0.2 < sum(len(z) for z, sights in batches if len(sights) == 2) / (high - low) < 0.35 or len(scan.rows) == 2      # many slices were seen twice
    assert all(len(sights) == 1 for _, sights in scan.batches(low, high, 128, "best"))


@pytest.mark.parametrize("path", FILES, ids=os.path.basename)
def test_dim_only_at_the_ends(path):
    scan = Scan.load(path)
    low, high = scan.covered()
    (a, b), (c, d) = scan.dim(low, high + 1)
    assert a == low and d == high and 100 < b - a < 400 and 100 < d - c < 400
    assert scan.dim(low + 400, high - 400) == [] and scan.dim(low, low + 1) == [(low, low)]


def test_there_are_nine():
    assert len(FILES) == 9


@pytest.mark.parametrize("path", FILES, ids=os.path.basename)
def test_recorded_angles(path):
    """The stage swings by up to 0.02 degrees; the direction of a ray also depends on the line that the camera reads and on the column."""
    scan = Scan.load(path)
    assert len(scan.recorded) == PROJECTIONS and 0.05 < scan.recorded.std() < 0.1 and abs(scan.recorded).max() < 0.5
    row, frames, middle = scan.rows[0], np.arange(PROJECTIONS), ((ROWS - 1) / 2, (COLS - 1) / 2)
    angle = scan.angle(row, row.tiles[0], frames, *middle)
    assert np.allclose(angle, frames + scan.recorded + row.turn + row.tiles[0].turn)
    assert (np.diff(angle) > 0.9).all()
    assert np.allclose(scan.angle(row, row.tiles[0], frames, middle[0] + 100, middle[1] + 1000) - angle, 100 * scan.row_time + 1000 * scan.fan)


def test_common_curve_of_many_scans():
    """recorded in steps of 0.005 degrees, the first scan a little behind the others"""
    frames, rng = np.arange(PROJECTIONS + 1), np.random.default_rng(0)
    swing = 0.09 * np.sin(2 * np.pi * 22 * frames / 3600) + 3e-5 * frames
    behind = np.r_[-0.03, 0.01 * rng.random(39)]
    angles = [np.round((frames + swing + b) * 0.1 / 0.005) * 0.005 for b in behind]
    curve, above = recorded(angles)
    curve = np.interp(frames[:-1], np.arange(360) * 10, curve)
    assert abs(curve - behind.mean() - swing[:-1]).max() < 0.03
    assert abs(above - (behind - behind.mean())).max() < 0.003
