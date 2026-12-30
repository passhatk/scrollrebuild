"""A processor and a graphics card resample the raw frames in different ways, which must give the same numbers.  And two rows of tiles that saw the
same slices give the average of what each of them gives alone."""
from importlib.resources import files

import numpy as np
import pytest

torch = pytest.importorskip("torch")

from frames import raw_frames

from scrollrebuild.backproject import BackProjector
from scrollrebuild.geometry import COLS, Scan, damaged_pixels
from scrollrebuild.views import Views


def test_processor_and_card_resample_alike():
    scan = Scan.load(str(files("scrollrebuild.scans") / "PHerc1212.json"))
    frames, rng = np.arange(0, 3600, 300), np.random.default_rng(0)
    [(_, [(row, heights, _)])] = scan.batches(13500, 13506, 6)
    results = []
    for device in ("cpu", "cpu:0"):         # the second name takes the way of the cards
        views = Views(scan, BackProjector((4000, 4064, 4000, 4064), (scan.cy, scan.cx), 1.2, device), frames)
        batch = views.plan(row, heights)
        tile = batch.tiles[1]
        shape = tile.row1 - tile.row0, COLS
        if not results:
            raw = rng.integers(3000, 30000, (len(frames), *shape), dtype="u2")
            dark, flat = np.full(shape, 100, "f4"), rng.uniform(38000, 42000, shape).astype("f4")
            flat[shape[0] // 2, 1000:1003] = 150            # dead pixels
        rows, cols, near = damaged_pixels(flat)
        data = raw, torch.as_tensor(dark), 1 / torch.as_tensor(flat - dark), tuple(map(torch.as_tensor, (rows, cols, near[:, :, 0], near[:, :, 1])))
        total = torch.zeros((len(heights), len(frames), batch.inner))
        views._warp(total, heights, tile, data, batch.weights[1], batch.u)
        results.append(total.numpy())
    assert results[0].max() > 0.5
    assert np.abs(results[0] - results[1]).max() < 1e-5


def test_two_rows_of_tiles_are_averaged():
    pytest.importorskip("finufft")
    scan = Scan.load(str(files("scrollrebuild.scans") / "PHerc1212.json"))
    [(z, sights)] = scan.batches(4200, 4206, 6)
    sights[1][0].drift = (2.6, -1.7)            # and the scroll had moved in between
    assert len(sights) == 2 and np.allclose(sum(share for _, _, share in sights), 1)
    views = Views(scan, BackProjector((4000, 4064, 4000, 4064), (scan.cy, scan.cx), 1.2, "cpu"), np.arange(0, 3600, 120))

    def slices(*asked):
        batches = [views.plan(*sight) for sight in asked]
        views.jobs(batches)
        return np.stack([image.numpy() for _, image in views.slices(raw_frames(batches), batches)])

    both, (first, second) = slices(*sights), [slices((row, heights, None)) for row, heights, _ in sights]
    wanted = sights[0][2][:, None, None] * first + sights[1][2][:, None, None] * second
    assert both.shape == (6, 64, 64) and np.abs(first - second).max() > 1e-3
    assert np.abs(both - wanted).max() < 1e-3 * both.std()
