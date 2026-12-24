"""Slices combined along z: smoothing, the ends, and a part of a scroll that leaned in the scanner."""
import numpy as np
import pytest

torch = pytest.importorskip("torch")

from scrollrebuild.cli import scan_file
from scrollrebuild.geometry import Scan
from scrollrebuild.join import plane
from scrollrebuild.rebuild import Stack, reach

Y, X = np.meshgrid(np.arange(40.0), np.arange(60.0), indexing="ij")


def scene(z):
    """something with detail of 9 voxels along z"""
    return np.sin(2 * np.pi * z / 9 + X / 7) + 0.3 * np.cos(Y / 5) + 0.01 * z


def cut(sigma, climb, first=100, end=130):
    out, low, high = {}, *reach(sigma, climb)
    stack = Stack(sigma, first, end, lambda z, image: out.setdefault(z, image.numpy().copy()), None if climb is None else torch.as_tensor(climb))
    for z in range(first + low, end + high):
        stack.push(z, torch.as_tensor(scene(z), dtype=torch.float32))
    stack.flush()
    assert sorted(out) == list(range(first, end)) and not stack.window
    return out


def test_without_anything_the_slices_stay():
    out = cut(0.0, None)
    assert all(np.abs(image - scene(z)).max() < 1e-5 for z, image in out.items())


@pytest.mark.parametrize("sigma", [0.0, 1.2])
def test_a_lean_is_taken_out(sigma):
    climb = (0.05 * (X - 20) - 0.08 * (Y - 10)).astype("f4")
    keeps = np.exp(-0.5 * (2 * np.pi / 9 * sigma) ** 2)                 # of the waves, after the Gaussian
    for z, image in cut(sigma, climb).items():
        place = z - climb
        wanted = keeps * np.sin(2 * np.pi * place / 9 + X / 7) + 0.3 * np.cos(Y / 5) + 0.01 * place
        assert np.abs(image - wanted).max() < 0.012


def test_at_the_end_of_a_scan_the_last_slice_is_repeated():
    out = {}
    stack = Stack(1.2, 0, 4, out.__setitem__)
    for z in range(4):
        stack.push(z, torch.full((2, 2), 5.0))
    stack.flush()
    assert len(out) == 4 and all(torch.allclose(image, torch.tensor(5.0)) for image in out.values())


def test_a_block_across_the_seam_is_cut_from_both_parts():
    scan = Scan.load(scan_file("PHerc1212"))
    stretches = scan.stretches(11600, 12100)
    assert [(a, b) for _, _, a, b in stretches] == [(11600, stretches[0][3]), (stretches[0][3], 12100)]
    lower, upper = scan.parts()
    assert [len(part.rows) for part, *_ in stretches] == [len(lower.rows), len(upper.rows)]
    assert len(scan.stretches(5000, 6000)) == 1


def test_the_lean_is_found_among_bad_matches():
    rng = np.random.default_rng(1)
    U = rng.uniform(-2000, 2000, (60, 2))
    rows = U @ [1.2e-3, -0.7e-3] + 0.4 + rng.normal(0, 0.05, 60)
    rows[::7] += rng.uniform(-40, 40, len(rows[::7]))
    lean, up, left = plane(U, rows, np.ones(60))
    assert np.allclose(lean, [1.2e-3, -0.7e-3], atol=3e-5) and abs(up - 0.4) < 0.05 and left < 0.1
