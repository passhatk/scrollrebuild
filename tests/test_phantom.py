"""A disc phantom with known attenuation, projected exactly, must come back at the right place with the right value."""
import numpy as np
import pytest

torch = pytest.importorskip("torch")
pytest.importorskip("finufft")

from scrollrebuild.backproject import BackProjector
from scrollrebuild.geometry import U_LEFT, shadow

DISCS = [(120.0, -300.0, 90.0, 0.010), (-420.0, 210.0, 60.0, 0.020), (30.0, 20.0, 25.0, 0.015)]      # x, y, radius (pixels), attenuation per pixel


def project(angles_deg: np.ndarray, u: np.ndarray, shift: tuple[float, float] = (0.0, 0.0)) -> np.ndarray:
    view = np.zeros((len(angles_deg), len(u)), "f4")
    for x, y, r, mu in DISCS:
        t = np.deg2rad(angles_deg)
        distance = u[None] - ((x + shift[0]) * np.cos(t) + (y + shift[1]) * np.sin(t))[:, None]
        view += (2 * mu * np.sqrt(np.clip(r * r - distance**2, 0, None))).astype("f4")
    return view


@pytest.mark.parametrize("box, step, shift", [((-512, 512, -512, 512), 1, (0, 0)), ((100, 484, -30, 226), 1, (0, 0)), ((-512, 512, -512, 512), 1, (37.4, -51.8)), ((-512, 512, -512, 512), 4, (0, 0))])
def test_disc_values(box, step, shift):
    """whole field; a small box; a scroll that stands beside its place (upper parts); a coarse picture"""
    frames = np.arange(0, 3600, 2)
    u = np.arange(-U_LEFT, 700).astype(float)
    p = BackProjector(box, (0.0, 0.0), 1.0 if step == 1 else 2.8, "cpu", step)
    p.place(shift)
    views = project(frames * 0.1, u, shift)
    # half acquisition: what lies more than U_LEFT beyond the axis is seen from the other side; cross-fade around the axis
    fade = np.clip((u + U_LEFT - 10) / (2 * U_LEFT - 20.0), 0, 1)
    fade = fade * fade * (3 - 2 * fade)
    filtered = p.filtered(torch.from_numpy(views * fade.astype("f4")), len(u))
    image = p.adjoint([filtered[None]], [-U_LEFT - p.tail], [np.ones(filtered.shape[1])], [frames.astype(float)])[0].numpy() * (2 * np.pi / len(frames))
    y0, y1, x0, x1 = box
    Y, X = np.mgrid[y0:y1:step, x0:x1:step] + (step - 1) / 2
    checked = 0
    for x, y, r, mu in DISCS:
        inside = (X - x) ** 2 + (Y + y) ** 2 < (r - 5 - 2 * step) ** 2      # rows of the image count downwards
        if inside.sum() > 100 / step**2:
            assert abs(image[inside].mean() / mu - 1) < 0.01
            checked += 1
    assert checked >= 1
    outside = np.ones(X.shape, bool)
    for x, y, r, _ in DISCS:
        outside &= (X - x) ** 2 + (Y + y) ** 2 > (r + 8 + 4 * step) ** 2
    assert abs(image[outside].mean()) < 2e-4


def test_uneven_turn_and_opening_beam():
    """A small disc far from the axis, a stage that swings around its mean speed and a beam that opens: with the direction of the rays that meet the box the
    disc comes back as from an even turn and parallel rays."""
    frames, u, fan = np.arange(3600), np.arange(-U_LEFT, 3300).astype(float), 1e-4         # tenths of a degree per column
    swing = 0.15 * np.sin(2 * np.pi * 22 * frames / 3600)
    x, y, r, mu = 1800.0, 2300.0, 6.0, 0.05
    box, fade = (-2332, -2268, 1768, 1832), np.clip((u + U_LEFT - 10) / (2 * U_LEFT - 20.0), 0, 1)

    def seen(directions):
        t = np.deg2rad(directions * 0.1)
        d = u[None] - (x * np.cos(t) + y * np.sin(t))
        return torch.from_numpy((2 * mu * np.sqrt(np.clip(r * r - d * d, 0, None)) * fade).astype("f4"))

    def rebuilt(views, angles):
        p = BackProjector(box, (0.0, 0.0), 0.7, "cpu")
        return p.adjoint([p.filtered(views, len(u))[None]], [-U_LEFT - p.tail], [np.ones(len(u) + p.tail)], [angles])[0].numpy()

    even = rebuilt(seen(frames[:, None] + 0 * u[None]), frames.astype(float))
    raw = seen((frames + swing)[:, None] + fan * u[None])
    column = shadow(x, y, 45.0, frames, u[0], u[-1])
    corrected, plain = rebuilt(raw, frames + swing + fan * column), rebuilt(raw, frames + fan * u.mean())
    assert abs(corrected - even).max() < 0.03 * even.max()
    assert abs(plain - even).max() > 0.15 * even.max()
