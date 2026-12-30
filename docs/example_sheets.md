# From raw X-ray frames to sheets

For someone who traces sheets, or wants to see how the windings of a scroll run. Three commands: a block from the raw frames, its sheets, and a patch along each of them.

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu      # with an NVIDIA card: pip install torch
pip install timm einops
scrollrebuild block PHerc1212 --at 13511 4500 4000 --size 192 320 320 --recipe published --out PHerc1212.zarr
scrollrebuild sheets PHerc1212.zarr
```

The first command makes a block from the raw frames, 1.5 x 2.5 x 2.5 mm. The second one runs the organisers' newest public model for sheets, [winding_surface_model_v3](https://huggingface.co/scrollprize/winding_surface_model_v3) of 18 December 2026, on it.

![A slice of PHerc. 1212, plain on the left, on the right with the sheets that the model found](PHerc1212_sheets.jpg)

**What you get.** `PHerc1212_sheets.zarr`, an OME-Zarr of the same shape in the same place: 0 to 255 for the chance that the surface of a sheet runs through a voxel. A tracer can follow it, or you can lay it over the block in napari. `PHerc1212_sheets.png` shows the middle slice, plain and with its sheets.

**Why a command for it?** The organisers' own runner, `infer_volume.py` in [villa](https://github.com/ScrollPrize/villa), also gives winding phases and surfaces ready for VC3D, and whoever has it running should use it. It needs Python 3.14 and parts that have to be compiled. This command only takes the network: it fetches ten source files from their repository at a fixed version and the weights (1.2 GB) once, checks both, and needs nothing but PyTorch, `timm` and `einops`. (Six of the files are under the MIT licence, three under Apache 2.0 and one under the DINOv3 licence, see [their notices](https://github.com/ScrollPrize/villa/blob/main/dinovol/THIRD_PARTY_NOTICES.md). None of them is part of this repository.)

**Can you trust it on a rebuilt block?** Where the scan has light, as much as on a published volume. At the dark ends of a scan, no. We tested it on PHerc. 172, which has raw frames and a published volume, at three places drawn by lot. At two of them the lines in our block and in the published volume agree to 0.95 and 0.99, where 1 would be the same lines everywhere. The model run twice on the published volume gives 0.93 and 0.99. The third place lies at the dark end of the scan. There the model left out most of the sheets in our block (0.50), so the mark that we had set beforehand, 0.90 for all three together, was missed: it is 0.80 ([table](checks.md#the-organisers-sheet-model-on-a-rebuilt-block)). The dark ends are the first 2.6 mm and the last 2.0 mm of every scan. Elsewhere, too, look at the picture first: do the lines follow the sheets that you see?

**How long it takes.** On 4 cores and a line of 2 Gbit/s the first command took 2.4 minutes and read 11.4 GB of raw frames. The second took 2.6 minutes, and the first time it also downloads the model (1.2 GB). The model looks at cubes of 192 voxels, this block has four, and each took 40 seconds. It needs 11 GB of memory. An NVIDIA card should be much faster, but we haven't run this on one yet. [Tell us](https://github.com/passhatk/scrollrebuild/issues/new/choose) how it went.

The model is the organisers' work, not ours. If you show results, name it.

## Follow each sheet through the block

[VC3D](https://github.com/ScrollPrize/villa/tree/main/volume-cartographer) is the organisers' program for tracing. If you have it, one more line gives every sheet in the middle slice a patch of its own:

```bash
chmod +x VC3D-VERSION-linux-x86_64.AppImage
scrollrebuild trace PHerc1212.zarr --vc3d VC3D-VERSION-linux-x86_64.AppImage
```

![The same slice. Each line in a colour of its own is a patch that follows a sheet](PHerc1212_patches.jpg)

**What you get.** `PHerc1212_patches/` has a folder for each patch, in VC3D's own format (tifxyz), and `patches.csv` with its size, its start and how much of it lies on papyrus. The picture above is `PHerc1212_patches.png`. To go on by hand, start VC3D, attach `PHerc1212.zarr` as a volume and `PHerc1212_normal_grids` as a normal grid, then choose *File, Import from Folder..., tifxyz surfaces*. With `--at Z Y X` you get one patch only, from the sheet nearest to that place.

**What does the work?** Two of VC3D's command-line programs, `vc_gen_normalgrids` and `vc_grow_seg_from_seed`. The command around them picks the starting points and holds each patch at its own, because a free one can slide over to the next sheet. It lets the patch grow to the sides of the block, drops patches that show the same sheet twice, and puts those that run through air into `doubtful/`. Air is what is darker than halfway between the grey values of air and of papyrus.

**Which version?** The newest one: it has to be from 3 December 2026 or later. It is [here](https://github.com/ScrollPrize/villa/releases/tag/latest). On Linux give the AppImage (after `chmod +x`, because a downloaded file may not be run yet), on Windows the folder with the programs, on a Mac `VC3D.app/Contents/MacOS`. We tested the command on Linux, with programs compiled from the source of 23 December 2026, and not with the ready-made downloads yet. [Tell us](https://github.com/passhatk/scrollrebuild/issues/new/choose) if one of them doesn't work.

**How good are the patches?** This block gave six, 19.2 mm² of sheet in 7 seconds on 4 cores, and a seventh ran partly through air. The six lie on papyrus over their whole area (100%), while papyrus fills 22% of the slices around. In a test with 60 starting points drawn by lot in the same block, 53 patches lay on papyrus over at least 95% of their area. That doesn't say that it is always the same sheet: where two sheets touch, or one splits in two, a patch can change over. In PHerc. 172 only 24 of 58 patches followed the same sheet in our block as in the published volume, and 25 of 58 when the model ran twice on that volume ([numbers](checks.md#the-organisers-sheet-model-on-a-rebuilt-block)). So look at the picture, and go through such places in VC3D.

## On all eight scrolls

The block above was chosen, because its sheets stand apart. So the same three commands also ran in each of the eight scrolls, at one place that was drawn by lot, with everything as it comes. The lot had three limits: at least 90% of the block inside the scroll's outline, not at the dark ends of the scan, and at most 3,700 voxels from the axis.

![The middle slice of the eight blocks. Every line in a colour of its own is a patch that follows a sheet](eight_places.jpg)

| scroll | place (z, y, x) | patches | mm² of sheet | on papyrus (papyrus fills) | angle to the layers (by chance) | left out, through air |
|---|---|---|---|---|---|---|
| PHerc. 115 | 5,098, 4,413, 4,781 | none | | | | |
| PHerc. 802 | 17,041, 4,895, 3,998 | 13 | 57 | 98% (87%) | 9° (24°) | 0 |
| PHerc. 803 | 17,704, 2,421, 6,287 | 15 | 66 | 100% (96%) | 20° (24°) | 0 |
| PHerc. 804 | 1,220, 4,680, 4,615 | 9 | 44 | 97% (81%) | 16° (28°) | 0 |
| PHerc. 842 | 8,506, 5,470, 3,236 | 11 | 35 | 96% (47%) | 6° (25°) | 4 |
| PHerc. 1212 | 14,950, 4,930, 2,372 | 11 | 58 | 99% (88%) | 13° (21°) | 0 |
| PHerc. 1455 | 5,649, 4,483, 6,025 | 17 | 65 | 99% (87%) | 12° (21°) | 0 |
| PHerc. 1542 | 6,542, 2,375, 5,860 | 5 | 19 | 100% (93%) | 10° (30°) | 0 |

In PHerc. 115 the tracer had nowhere to start: the papyrus lies flat in the slice there, so you see its fibres cross, and no sheet makes a line. The command says so and stops.

"On papyrus" is the share of the patches that lies on papyrus, and beside it how much of the slices around is papyrus, which is what a patch gets that lies anywhere. "Angle to the layers" compares a patch with the direction of the layers in the grey values of the block, which neither the model nor the tracer was told; beside it, what the same patches give at other places of the block. Both are middle values. In PHerc. 803 the two are almost the same, because the layers can hardly be made out there.

None of this says that a patch stays on one sheet. Sheets don't cross, so where two lines meet in these pictures, as in PHerc. 804 and 1455, one of them has changed over to a neighbour. And where the sheets are pressed together, as in PHerc. 803, a picture can't tell. For a clear start look for a place where they stand apart: the [viewer](https://passhatk.github.io/scrollrebuild/) shows where.

Two things were changed on the way. PHerc. 1212 and 842 had already run once, with the geometry of version 0.2 (9 patches with 50.2 mm² and 11 with 34.0 mm²). When the fault in the heights was found, all eight ran with the new geometry, at the same places. And in PHerc. 803, the first one of that run, the command took the darker half of a block that has hardly any air for air, and put 18 of 19 patches aside. Since then it knows the grey value of air. The patches of the first two scrolls were made again after that, the others came later. Nothing else was tried twice. All eight blocks were made just before the tool followed the [moves of the scroll](checks.md#how-the-scroll-moved-between-the-rows). At these places that shifts a block as a whole by 0 to 1.2 voxels, and one part of it against another by less than 0.2.
