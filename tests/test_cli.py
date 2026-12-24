"""The choices that the command line makes by itself."""
import pytest

from scrollrebuild.cli import Problem, in_memory, main, parser, recipe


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


def test_recipes():
    ask = "block PHerc1212 --at 13511 4500 4000 --out a.zarr".split()
    plain, theirs = recipe(parser().parse_args(ask)), recipe(parser().parse_args([*ask, "--recipe", "published"]))
    assert (plain.sigma, plain.beyond) == (1.2, 0) and (theirs.sigma, theirs.beyond) == (0, 7)
    assert recipe(parser().parse_args([*ask, "--sigma", "0.5"])).sigma == 0.5
    assert in_memory(192, False, 9, beyond=7)[0] < in_memory(192, False, 9)[0]          # the filter's extra rows are counted


def test_one_part_alone(capsys):
    from scrollrebuild.cli import load

    _, scan, (first, last) = load("PHerc0803")
    lower, (a, b) = scan.alone("lower")
    upper, (c, d) = scan.alone("upper")
    assert (a, d) == (first, last) and 1000 < b - c < 1100              # 8 mm were scanned twice
    assert len(lower.rows) == 10 and len(upper.rows) == 8 and not {t.key for r in lower.rows for t in r.tiles} & {t.key for r in upper.rows for t in r.tiles}
    with pytest.raises(SystemExit, match="reaches from z 43 to 12,3"):
        main("block 803 --at 13000 4000 4000 --size 16 64 64 --part lower --out a.npy".split())
    with pytest.raises(SystemExit, match="scanned in one part"):
        main("block 842 --at 5000 4000 4000 --size 16 64 64 --part upper --out a.npy".split())


def test_sheets_says_what_is_missing(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(SystemExit, match="Make a block first"):
        main(["sheets", "nothing.zarr"])
