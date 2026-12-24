"""The transform by PyTorch alone, which steps in where cuFINUFFT can't be loaded, against the plain sum."""
import numpy as np
import pytest

torch = pytest.importorskip("torch")

from scrollrebuild import nufft


@pytest.mark.parametrize("make", [nufft.TorchPlan, lambda shape, count, device: nufft.plan(shape, count, device)], ids=["pytorch", "finufft"])
@pytest.mark.parametrize("shape, count", [((64, 64), 1), ((50, 83), 3)])
def test_against_the_plain_sum(make, shape, count):
    rng, n = np.random.default_rng(0), 2000
    angle, radius = rng.random(n) * 2 * np.pi, rng.random(n) * np.pi
    ky, kx = radius * np.sin(angle), radius * np.cos(angle)
    values = rng.normal(size=(count, n)) + 1j * rng.normal(size=(count, n))
    row, column = np.arange(shape[0]) - shape[0] // 2, np.arange(shape[1]) - shape[1] // 2
    exact = np.einsum("cn,yn,xn->cyx", values, np.exp(1j * row[:, None] * ky), np.exp(1j * column[:, None] * kx), optimize=True)
    plan, out = make(shape, count, "cpu"), torch.empty((count, *shape), dtype=torch.complex64)
    plan.setpts(torch.tensor(ky, dtype=torch.float32), torch.tensor(kx, dtype=torch.float32))
    data = torch.tensor(values, dtype=torch.complex64)
    plan.execute(data[0] if count == 1 else data, out[0] if count == 1 else out)
    assert np.linalg.norm(out.numpy() - exact) < 5e-3 * np.linalg.norm(exact)
