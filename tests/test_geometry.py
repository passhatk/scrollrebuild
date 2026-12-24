"""The nine geometry files: the lens map must invert, the tiles must meet without gaps, and every slice must be covered exactly once."""
import glob
import os

import numpy as np
import pytest

import scrollrebuild
from scrollrebuild.geometry import COLS, ROWS, U_LEFT, Scan, blend_weights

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
            y = H - scan.map.roll * U
            x = tile.axis + U + scan.map.roll * (y - (ROWS - 1) / 2)
            inside = (line >= 0) & (line <= ROWS - 1)
            assert np.abs(column + du - x)[inside].max() < 1e-3 and np.abs(line + dv - y)[inside].max() < 1e-3      # there and back, in pixels
    low, high = scan.covered()
    batches = scan.batches(low, high, 128)
    assert (np.concatenate([z for z, _, _ in batches]) == np.arange(low, high)).all()
    for z, row, h in batches:
        assert len(z) <= 128 and h.min() >= 0 and h.max() <= ROWS - 1


def test_there_are_nine():
    assert len(FILES) == 9
