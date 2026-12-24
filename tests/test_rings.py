"""What a detector column adds to every view must go, and what the scroll shows must stay."""
import numpy as np
import pytest

torch = pytest.importorskip("torch")

from scrollrebuild.views import Views


def test_column_faults_are_removed_and_the_scroll_stays():
    rng = np.random.default_rng(1)
    heights, frames, columns = 3, 720, 1500
    t = np.deg2rad(np.arange(frames) * 0.5)
    u = np.arange(columns) - 230.0
    scroll = np.zeros((frames, columns), "f4")
    for x, y, r in [(300, 100, 60), (-150, 700, 40), (900, -200, 80)]:      # discs that go round the axis
        distance = u[None] - (x * np.cos(t) + y * np.sin(t))[:, None]
        scroll += (0.01 * np.sqrt(np.clip(r * r - distance**2, 0, None))).astype("f4")
    fault = np.zeros(columns, "f4")
    places = rng.choice(np.arange(20, columns - 20), 40, replace=False)
    fault[places] = rng.normal(0, 0.02, 40)
    views = torch.from_numpy(np.repeat((scroll + fault)[None], heights, 0).copy())
    remover = Views.__new__(Views)
    remover.device, remover.ring = "cpu", 0.0
    remover._remove_rings(views)
    left = views.numpy() - scroll
    assert np.abs(left[:, :, places].mean(1)).mean() < 0.25 * np.abs(fault[places]).mean()      # three quarters of the fault gone at least
    clean = np.setdiff1d(np.arange(20, columns - 20), (places[:, None] + np.arange(-9, 10)).ravel())
    assert np.abs(left[:, :, clean].mean(1)).max() < 0.02 * scroll.max()      # nothing worth mentioning taken from the scroll
