"""The phase filter against its formula, and its bookkeeping: a batch cut in two gives the same slices."""
from importlib.resources import files

import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("finufft")

from frames import raw_frames

from scrollrebuild.backproject import BackProjector
from scrollrebuild.geometry import Scan
from scrollrebuild.phase import PhaseFilter
from scrollrebuild.views import Views


@pytest.mark.parametrize("way", ["_on_processor", "_on_card"])
@pytest.mark.parametrize("along_rows, along_columns", [(0, 0), (0.5, 0), (0, 0.5), (1.2, 0.7), (3, 3)])
def test_ripples_shrink_as_the_formula_says(along_rows, along_columns, way):
    f = PhaseFilter()
    z, x = np.arange(40 + 2 * f.rows)[:, None, None], np.arange(900)[None, None]
    ripple = 1e-3 * np.cos(along_rows * z + along_columns * x)
    out = torch.exp(-getattr(f, way)(-torch.log(1 + torch.tensor(ripple)))).numpy() - 1
    wanted = ripple[f.rows:-f.rows] / (1 + f.p * (2 - np.cos(along_rows) - np.cos(along_columns)))
    assert np.abs(out - wanted)[..., 40:-40].max() < 2e-6


def test_both_ways_give_the_same():
    f, views = PhaseFilter(), torch.rand((8 + 2 * PhaseFilter().rows, 11, 700)) * 2
    one, two = f._on_processor(views.clone()), f._on_card(views.clone())
    assert one.shape == (8, 11, 700) and one.dtype == torch.float32 and (one - two).abs().max() < 1e-5


def test_a_batch_cut_in_two_gives_the_same_slices():
    scan = Scan.load(str(files("scrollrebuild.scans") / "PHerc1212.json"))
    frames = np.arange(0, 3600, 120)
    [(_, [(row, heights, _)])] = scan.batches(13500, 13520, 20)
    projector = BackProjector((4000, 4064, 4000, 4064), (scan.cy, scan.cx), 0.0, "cpu")
    views = Views(scan, projector, frames, phase=PhaseFilter())

    def slices(h):
        batch = views.plan(row, h)
        batch.tiles[2].row0, batch.tiles[2].row1 = 1000, 1012          # the outer tile's rows follow the middle of the batch; here they stay
        views.jobs([batch])
        return np.stack([image.numpy() for _, image in views.slices(raw_frames([batch]), [batch])])

    whole, halves = slices(heights), np.concatenate([slices(heights[:7]), slices(heights[7:])])
    assert whole.shape == (20, 64, 64) and whole.std() > 1e-3
    assert np.abs(whole - halves).max() < 0.01 * whole.std()
