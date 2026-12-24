"""The choices that the command line makes by itself."""
import pytest

from scrollrebuild.cli import Problem, in_memory


@pytest.mark.parametrize("card", [True, False])
@pytest.mark.parametrize("slices", [11, 26, 266, 1274])
def test_batches_fit_into_memory(card, slices):
    held_before = 0
    for free in (8, 14, 30, 60):
        batch, buffers = in_memory(slices, card, free)
        assert 1 <= batch <= 128 and buffers >= 1
        assert (batch + 40) * 2560 * 4 * 3750 * buffers / 1e9 + (0 if card else 3) < free
        assert batch * buffers >= held_before           # more memory is never used less
        held_before = batch * buffers


def test_a_small_block_is_read_at_once():
    assert in_memory(26, False, 14) == (26, 1)


def test_wishes_are_kept_or_refused():
    assert in_memory(266, True, 64, batch=30, buffers=2) == (30, 2)
    with pytest.raises(Problem, match="GB are free"):
        in_memory(266, False, 4)
