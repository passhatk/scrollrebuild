# Test the geometry yourself

For someone who wants to know whether the numbers in this repository are right. Both commands work without a graphics card, in a few minutes (`pip install torch --index-url https://download.pytorch.org/whl/cpu` first).

**Against the organisers' volume.** PHerc. 172 was scanned in the same way and has published volumes. Its geometry file follows the organisers' calibration, so that the two can be laid on each other. This rebuilds 4 slices of 640 x 896 voxels from its raw frames and compares them with the newest volume:

```bash
scrollrebuild compare PHerc0172 --box 5216 5220 1700 2340 6080 6976 \
    --volume PHerc0172/volumes/20261206143101-7.910um-53keV-vctomo-pag80-masked.zarr --picture side_by_side.jpg
```

It prints where the two fit best, and how well they agree for coarse and fine detail. [Our numbers](checks.md).

**Two scans of the same papyrus.** Six scrolls were scanned in two parts, and about 8 mm of each were in the light of both scans. Without `--volume` the tool rebuilds the same piece from each part alone and compares:

```bash
scrollrebuild compare PHerc1212 --box 11800 11804 3600 4624 3000 4024
```

**Only half of the views.** `scrollrebuild block ... --frames even` and `--frames odd` give two volumes from separate views. What they don't share is noise, and the streaks that half the views leave in fine detail: those come out light in one volume where they are dark in the other.

**The numbers themselves** are in `scrollrebuild/scans/*.json`: for every row of tiles its height, the place of the scroll while it was scanned (`shift` and `drift`) and the axis column of each tile, plus lens map, timing, and the two angles between camera and axis (`roll` and `row_roll`). `python -m scrollrebuild.axis --help`, `python -m scrollrebuild.steps --help` and `python -m scrollrebuild.join --help` show how rows and seams were measured, so you can measure them again (`pip install h5py`).

If you find a better value, please [open an issue](https://github.com/passhatk/scrollrebuild/issues/new/choose) with the command and what you saw.
