"""Made-up frames of a scroll that turns in front of a camera: the axis leans along the rows of the picture, and the rows are turned by another angle.  Both have to come back."""
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

pytest.importorskip("scipy")

from frames import LENS, grains

from scrollrebuild import axis
from scrollrebuild.geometry import ROWS, LensMap


def test_two_angles(monkeypatch):
    place, lean, turn = 254.3, -1.9e-3, 0.3e-3
    rng = np.random.default_rng(1)
    n = 5000
    x, depth, h = rng.uniform(-420, 420, n), rng.uniform(-420, 420, n), rng.uniform(430, 1690, n)      # grains around the axis, in pixels
    monkeypatch.setattr(axis, "_band", grains(LensMap(dict(LENS, roll=lean, row_roll=turn)), {"": (place, 0.0)}, x, depth, h, width=640))
    with ThreadPoolExecutor(4) as pool:
        found = axis.find_axis(LensMap(dict(LENS, roll=-1.0e-3)), "", 254.0, pool, views=8)      # starts from a rigid camera
    assert abs(found["axis"] - place) < 0.03
    assert abs(found["roll"] - lean) < 5e-5 and abs(found["row_roll"] - turn) < 8e-5
    assert found["match"] > 0.95 and max(found["error"]) < 0.05


def test_a_rigid_camera_has_one_angle():
    """without ``row_roll`` in the file, as in the organisers' calibration, the rows turn with the axis"""
    one, two = LensMap(dict(LENS, roll=1e-3)), LensMap(dict(LENS, roll=1e-3, row_roll=0.0))
    h, u = np.array([(ROWS - 1) / 2]), np.array([-200.0, 2000.0])
    (c1, r1), (c2, r2) = one.raw_position(254.0, h, u), two.raw_position(254.0, h, u)
    assert np.allclose(r2 - r1, 1e-3 * u, atol=0.02) and np.allclose(c1, c2, atol=0.03)
