"""Patches of sheets: what is ours around VC3D's tracer.  The tracer itself is played by a few lines of Python that put up a flat wall."""
import csv
import os
import stat
import sys

import numpy as np
import pytest
from PIL import Image

from scrollrebuild import cli, trace
from scrollrebuild.rebuild import PUBLISHED
from scrollrebuild.sheets import Volume
from scrollrebuild.store import OmeZarr

SHAPE, WALLS = (96, 200, 240), (50, 110, 180)
FAKE = '''#!{python}
import json, os, sys
import numpy as np
from PIL import Image
give = dict(zip(sys.argv[1::2], sys.argv[2::2]))
if "generate" in sys.argv:
    os.makedirs(sys.argv[sys.argv.index("-o") + 1] + "/xy")
    sys.exit(0)
if "--resume" in sys.argv:
    seed, reach = [np.load(give["--resume"] + "/seed.npy")[k] for k in range(3)], 10
else:
    at = sys.argv.index("--seed")
    seed, reach = list(map(float, sys.argv[at + 1:at + 4])), 2
assert json.load(open(give["-p"]))["seed_anchor_xyz"] == list(seed)
x, y, z = seed
out = give["-t"]
os.makedirs(out)
if x == {broken}:
    sys.exit("lost")
rows, columns = np.mgrid[-2:3, -reach:reach + 1] * 20.0
points = np.stack([np.full(rows.shape, x), y + columns, z + rows])
points[:, ((points[1] < -10) | (points[1] > {ny} + 10))] = -1
for name, values in zip("xyz", points):
    Image.fromarray(values.astype("f4")).save(out + "/" + name + ".tif")
np.save(out + "/seed.npy", seed)
'''


@pytest.fixture
def block(tmp_path):
    """three walls of papyrus, five voxels thick, with the sheet in the middle of each"""
    grey, chance = np.full(SHAPE, 60, "u1"), np.zeros(SHAPE, "u1")
    grey += np.random.default_rng(0).integers(0, 10, SHAPE, dtype="u1")
    for x in WALLS:
        grey[:, :, x - 2:x + 3] = 150
        chance[:, :, x - 1:x + 2] = 230
    for name, values in (("a.zarr", grey), ("a_sheets.zarr", chance)):
        store = OmeZarr(str(tmp_path / name), SHAPE, 7.91, (1000, 2000, 3000))
        for z, image in enumerate(values):
            store.put(z, image)
        store.finish()
    return tmp_path


def programs(folder, broken=-1):
    folder.mkdir()
    for name in (trace.GRIDS, trace.GROW):
        file = folder / name
        file.write_text(FAKE.format(python=sys.executable, broken=broken, ny=SHAPE[1]))
        file.chmod(file.stat().st_mode | stat.S_IEXEC)
    return str(folder)


def wall(x, rows=5, columns=9, step=20.0):
    z, y = np.mgrid[:rows, :columns] * step
    return np.stack([z, y, np.full(z.shape, float(x))], -1)


def test_area_counts_what_lies_in_the_block():
    assert trace.area(wall(50), SHAPE) == pytest.approx(80 * 160)
    patch = wall(50)
    patch[0, 0] = np.nan
    assert trace.area(patch, SHAPE) == pytest.approx(80 * 160 - 400)
    assert trace.area(wall(50, rows=7), SHAPE) == pytest.approx(80 * 160)        # two rows stick out at the bottom
    assert trace.area(wall(500), SHAPE) == 0


def test_a_patch_crosses_a_slice_in_a_line():
    slope = wall(50)
    slope[..., 2] += slope[..., 0] / 4                                             # it leans: x grows by a voxel every four slices
    line = trace.crossing(slope, 30.0)
    assert np.allclose(line[:, 1], 57.5) and line[:, 0].min() == 0 and line[:, 0].max() == 160
    assert np.diff(np.sort(line[:, 0])).max() < 2.1
    assert len(trace.crossing(slope, 200.0)) == 0 and len(trace.crossing(np.full((3, 3, 3), np.nan), 5.0)) == 0


def test_a_patch_beside_the_papyrus_is_noticed(block):
    grey = Volume(str(block / "a.zarr"))
    limit, filled = trace.papyrus(grey.box(0, 64, 0, SHAPE[1], 0, SHAPE[2]))
    assert 70 < limit < 150 and filled == pytest.approx(15 / 240, abs=0.02)
    assert trace.on_papyrus(wall(50), grey, limit) == 1
    assert trace.on_papyrus(wall(80), grey, limit) == 0
    assert trace.on_papyrus(wall(500), grey, limit) == 0


def test_a_block_without_air_is_papyrus_throughout(tmp_path):
    noise = np.random.default_rng(1).normal(140, 40, (64, 120, 120)).clip(1, 255).astype("u1")       # after smoothing it still spreads by 5
    limit, filled = trace.papyrus(noise)
    assert 0.4 < filled < 0.6                                                                        # cut in two, though it is one thing
    store = OmeZarr(str(tmp_path / "a.zarr"), noise.shape, 7.91, (0, 0, 0), about={"value": PUBLISHED.scale})
    for z, image in enumerate(noise):
        store.put(z, image)
    store.finish()
    block = Volume(str(tmp_path / "a.zarr"))
    limit, filled = trace.papyrus(noise, block.air)
    assert block.air == 63.75 and limit == pytest.approx(103, abs=3) and filled == 1
    assert trace.on_papyrus(wall(50, rows=3, columns=5), block, limit) == 1


def test_every_sheet_gets_a_patch_once(block):
    chance = Volume(str(block / "a_sheets.zarr")).box(48, 49, 0, SHAPE[1], 0, SHAPE[2])[0]
    line = lambda y, x: np.stack([np.arange(SHAPE[1]), np.full(SHAPE[1], x)], -1).astype("f8")
    starts = [start for start, _ in trace.every_sheet(chance, line, 2)]
    assert sorted(x for _, x in starts) == list(WALLS) and all(trace.SIDE <= y < SHAPE[1] - trace.SIDE for y, _ in starts)
    assert 3 <= len(list(trace.every_sheet(chance, lambda y, x: None, 2))) < 100     # a tracer that never succeeds comes to an end
    assert trace.nearest(chance, 100, 116) == (100, 110) and trace.nearest(chance, 100, 145) is None
    assert trace.new(line(0, 50), []) and not trace.new(line(0, 52), [line(0, 50)]) and trace.new(line(0, 60), [line(0, 50)])


@pytest.mark.skipif(sys.platform == "win32", reason="the played tracer is a script")
def test_the_command(block, monkeypatch, capsys):
    monkeypatch.chdir(block)
    cli.main(["trace", "a.zarr", "--vc3d", programs(block / "vc3d")])
    said = capsys.readouterr().out
    assert "3 patches" in said and "100% lies on papyrus" in said
    with open("a_patches/patches.csv", newline="") as f:
        rows = list(csv.DictReader(f))
    assert sorted(int(r["start_x"]) - 3000 for r in rows) == list(WALLS) and {r["start_z"] for r in rows} == {"1048"}
    assert all(os.path.exists(f"a_patches/{r['patch']}/x.tif") for r in rows) and os.path.isdir("a_normal_grids/xy")
    assert Image.open("a_patches.png").size == (960, 800)
    with pytest.raises(SystemExit):
        cli.main(["trace", "a.zarr", "--vc3d", "vc3d"])                             # not over an older result without --yes
    cli.main(["trace", "a.zarr", "--vc3d", "vc3d", "--yes", "--at", "1040", "2100", "3105"])
    with open("a_patches/patches.csv", newline="") as f:
        assert [r["patch"] for r in csv.DictReader(f)] == ["patch_1040_2100_3110"]


@pytest.mark.skipif(sys.platform == "win32", reason="the played tracer is a script")
def test_a_patch_that_fails_does_not_stop_the_others(block, monkeypatch, capsys):
    monkeypatch.chdir(block)
    cli.main(["trace", "a.zarr", "--vc3d", programs(block / "vc3d", broken=110)])
    said = capsys.readouterr()
    assert "2 patches" in said.out and "lost" in said.err


@pytest.mark.skipif(sys.platform == "win32", reason="the played tracer is a script")
def test_a_slice_without_lines_is_named(block, monkeypatch, capsys):
    monkeypatch.chdir(block)
    none = OmeZarr("none.zarr", SHAPE, 7.91, (1000, 2000, 3000))
    for z in range(SHAPE[0]):
        none.put(z, np.zeros(SHAPE[1:], "u1"))
    none.finish()
    with pytest.raises(SystemExit) as e:
        cli.main(["trace", "a.zarr", "--sheets", "none.zarr", "--vc3d", programs(block / "vc3d")])
    assert "in slice 1,048, so there is nowhere to start from" in str(e.value) + capsys.readouterr().err


def test_what_is_missing_is_said(block, monkeypatch, capsys):
    monkeypatch.chdir(block)
    monkeypatch.setenv("PATH", str(block))
    for words, expected in ((["trace", "b.zarr"], "scrollrebuild block"), (["trace", "a.zarr"], trace.GET)):
        with pytest.raises(SystemExit) as e:
            cli.main(words)
        assert expected in str(e.value) + capsys.readouterr().err
    if os.name != "nt":                                                          # an AppImage as the browser leaves it
        (block / "VC3D.AppImage").write_text("downloaded")
        with pytest.raises(SystemExit) as e:
            cli.main(["trace", "a.zarr", "--vc3d", "VC3D.AppImage"])
        assert "chmod +x VC3D.AppImage" in str(e.value) + capsys.readouterr().err
