import json

import numpy as np
import pytest

pytest.importorskip("numcodecs")

from scrollrebuild.store import OmeZarr


def test_round_trip_and_pyramid(tmp_path):
    rng = np.random.default_rng(0)
    volume = np.zeros((150, 200, 260), "u1")
    volume[20:140, 30:180, 40:250] = rng.integers(1, 255, (120, 150, 210), dtype="u1")
    store = OmeZarr(str(tmp_path / "v.zarr"), volume.shape, 7.91, (0, 0, 0), levels=3, about={"command": "scrollrebuild block ..."})
    assert json.loads((tmp_path / "v.zarr" / ".zattrs").read_text())["scrollrebuild"] == {"command": "scrollrebuild block ..."}
    for z in range(150):
        store.put(z, volume[z])
    store.finish()
    fine = np.concatenate([store._read_layer(0, k) for k in range(2)])
    assert (fine == volume).all()
    half = store._read_layer(1, 0)
    expected = volume.reshape(75, 2, 100, 2, 130, 2).mean((1, 3, 5)).round()
    assert half.shape == (75, 100, 130) and np.abs(half - expected).max() <= 1
