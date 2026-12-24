"""The bookkeeping around the organisers' sheet model; the model itself (1.2 GB) is not fetched here."""
import numpy as np
import pytest

torch = pytest.importorskip("torch")

from scrollrebuild.sheets import CUBE, MARGIN, Volume, cubes, picture, sheets
from scrollrebuild.store import OmeZarr


@pytest.mark.parametrize("n", [40, 192, 193, 256, 320, 321, 1000, 1024, 8192])
def test_every_voxel_is_given_once_and_not_from_a_rim(n):
    begin, border = cubes(n)
    assert border[0] == 0 and border[-1] == n and len(border) == len(begin) + 1
    for k, a in enumerate(begin):
        assert a <= border[k] < border[k + 1] <= a + CUBE
        assert k == 0 or border[k] - a >= MARGIN
        assert k == len(begin) - 1 or a + CUBE - border[k + 1] >= MARGIN


class Copy:
    """stands in for the model: a voxel's grey value is its chance"""

    def __call__(self, x):
        return {"band": torch.logit((x.float() / 255).clamp(1e-4, 1 - 1e-4))}


def test_the_result_lies_where_the_block_lies(tmp_path):
    rng, shape = np.random.default_rng(0), (70, 230, 330)
    block = rng.integers(1, 256, shape, dtype="u1")
    block[:, :40] = 0                                        # outside the scroll
    store = OmeZarr(str(tmp_path / "a.zarr"), shape, 7.91, (500, 600, 700))
    for z, image in enumerate(block):
        store.put(z, image)
    store.finish()
    volume = Volume(str(tmp_path / "a.zarr"))
    assert (volume.box(3, 90, 100, 300, 5, 400)[:67, :130, :325] == block[3:, 100:, 5:]).all()
    middle, grey, chance = sheets(volume, str(tmp_path / "b.zarr"), "cpu", Copy(), log=lambda text: None)
    result = Volume(str(tmp_path / "b.zarr"))
    assert result.shape == shape and result.origin == [500, 600, 700]
    assert np.abs(result.box(0, 70, 0, 230, 0, 330).astype(int) - block).max() <= 1
    assert middle == 35 and (grey == block[35]).all() and np.abs(chance.astype(int) - block[35]).max() <= 1
    assert picture(grey, chance).size == (2 * 330 + 12, 230)
