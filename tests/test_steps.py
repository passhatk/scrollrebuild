"""Rows of tiles that stand elsewhere than the geometry file says: the made-up frames of both have to tell by how much."""
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pytest

pytest.importorskip("scipy")

from frames import LENS, grains

from scrollrebuild import steps
from scrollrebuild.geometry import LensMap, Scan

FAN = -8.9e-5
LENS = dict(LENS, roll=-1.9e-3, row_roll=0.1e-3)


def config(rows: list[tuple], **more) -> dict:
    """rows of (height, shift)"""
    def tiles(n, z0):
        return [dict(key=f"{n}{k}", axis=254.0 - 2285.0 * k, z0=z0 + 0.6 * k, turn=0.02 * k) for k in range(3)]

    return dict(map=LENS, row_time=0.0, fan=FAN, frame=dict(cx=4096, cy=4096, cz=9000), rows=[dict(height=h, tiles=tiles(n, h), shift=s, **more) for n, (h, s) in enumerate(rows)])


def test_tiles_come_back_to_their_places(monkeypatch):
    said = config([(0.0, (0.0, 0.0)), (1264.2, (0.0, 0.0))])
    # the second row 0.7 higher than the file says, the scroll by then moved by (0.9, -0.6), and the second tile 0.2 lower and 0.2 nearer
    true = {"00": (254.0, 0.0), "10": (254.0, 1264.9, 0.9, -0.6), "01": (-2030.8, 0.4)}
    rng = np.random.default_rng(3)
    n = 9000
    r, a, h = 2600 * np.sqrt(rng.uniform(0, 1, n)), rng.uniform(0, 2 * np.pi, n), rng.uniform(1500, 1900, n)
    scan = Scan(said)
    with ThreadPoolExecutor(4) as pool:
        monkeypatch.setattr(steps, "_band", grains(LensMap(LENS), true, r * np.cos(a), r * np.sin(a), h, FAN))
        up = steps.one_above_the_other(scan, 0, 1, pool)
        monkeypatch.setattr(steps, "_band", grains(LensMap(LENS), true, r * np.cos(a), r * np.sin(a), 580 + (h - 1500) * 1.85, FAN))
        side = steps.side_by_side(scan, 0, pool)
    assert abs(up["rows"] - 0.7) < 0.05 and abs(up["columns"]) < 0.08 and up["match"] > 0.8
    assert np.allclose(up["moved"], (-0.9, 0.6), atol=0.08)
    assert abs(side["rows"] + 0.2) < 0.06 and abs(side["columns"] + 0.2) < 0.1 and side["match"] > 0.5
    moved = steps.move(said, steps.moves(scan, {(0, 1): (up["rows"], -up["moved"][0], -up["moved"][1])}), side["rows"], side["columns"])
    (low, high), first = moved["rows"], moved["rows"][0]["tiles"]
    assert abs(high["height"] - low["height"] - 1264.9) < 0.05 and abs(high["height"] + low["height"] - 1264.2) < 1e-6
    assert abs(first[1]["z0"] - first[0]["z0"] - 0.4) < 0.06 and abs(first[1]["axis"] + 2030.8) < 0.1
    assert np.allclose(np.subtract(high["drift"], low["drift"]), (0.9, -0.6), atol=0.08) and np.allclose(np.add(high["drift"], low["drift"]), 0, atol=2e-3)
    assert Scan(moved).rows[1].stand == tuple(high["drift"])
    assert said["rows"][1]["height"] == 1264.2 and "drift" not in said["rows"][1]


def test_the_joint_stays_where_it_was_measured():
    upper = (12.0, -3.0)
    scan = Scan(config([(3000.0, (0.0, 0.0)), (1740.0, (0.0, 0.0)), (500.0, (0.0, 0.0)), (400.0, upper), (-860.0, upper)]))
    way = steps.moves(scan, {(2, 1): (0.5, 0, 0), (1, 0): (0.25, 3.0, -1.0), (4, 3): (-0.4, 0, 0.2)})
    assert np.allclose(way, [(0.75, 3, -1), (0.5, 0, 0), (0, 0, 0), (0, 0, 0), (0.4, 0, -0.2)])


def test_a_joint_keeps_how_the_scroll_moved():
    from scrollrebuild.join import join

    lower, upper = (dict(config([(0.0, (0.0, 0.0))]), rows=[dict(height=h, drift=d, tiles=[dict(key="k", axis=254.0, z0=h)])]) for h, d in ((0.0, [0.5, 0.0]), (900.0, [-1.0, 2.0])))
    whole = Scan(join(lower, upper, dict(lift=100.0, shift=[3.0, -4.0], turn=0.1, lean=[0.0, 0.0])))
    assert [r.stand for r in whole.rows] == [(0.5, 0.0), (2.0, -2.0)] and whole.rows[1].height == 800 and len(whole.parts()[1].rows) == 1


def test_most_rows_say_where_the_scroll_came_to_rest():
    scan = Scan(config([(1264.0 * k, (0.0, 0.0)) for k in range(5, 0, -1)]))      # the row at the top was scanned first
    way = steps.moves(scan, {(1, 0): (0.5, 2.0, -1.0)})
    assert np.allclose(way[:, 1:], [(2, -1), (0, 0), (0, 0), (0, 0), (0, 0)]) and np.allclose(way[:, 0], [0.4, -0.1, -0.1, -0.1, -0.1])
