# What changed

To update, run the install line again. An older version comes back with its number: `pip install https://github.com/passhatk/scrollrebuild/archive/v0.1.0.zip`.

## 0.3.0, 30 December 2026

- **Heights far from the axis were wrong, and now they are right.** In the pictures of these scans the axis of the scroll leans by 0.11 to 0.12 degrees along the rows of the camera. Up to version 0.2 the tool took the rows to be turned by the same angle, as the organisers' calibration tool does. The raw frames show that they are straight, in all eight scrolls. So every place lay too high, by 1.1 to 1.3 slices for every 1,000 voxels from the axis, which makes up to 6 slices at the rim, and fine detail there was smeared along z. Both angles are now measured in every row of tiles, and the viewer has them too ([how we found it, and what changed](docs/checks.md#the-camera-against-the-axis)).
- **Checked on the scrolls themselves.** Since 29 December there are whole volumes of all eight by another program, recon by SuperOptimizer. The first of them brought the fault to light. Laid on ours with one shift and one turn for each scroll, whole slices lie 0.2 slices off in height now, from the middle to the rim (the middle of 5,242 patches of 4 x 4 mm). A block from the upper part of six scrolls still lies up to 7 slices from recon's volume near the rim, because it takes out how the scroll leaned there, and recon leaves that in ([table](docs/checks.md#against-another-program), with the coordinates of a place in both).
- **Rows of detector tiles lie where the frames show them.** The eight scrolls were scanned in 9 to 20 rows of tiles, 10 mm apart, and the stage was off by up to a slice (8 µm) from one row to the next. Neighbouring rows saw 2 mm of the same papyrus, so the new command `python -m scrollrebuild.steps` measures in the raw frames how far they really lie apart. A sheet no longer makes a small step where one row gives way to the next, and the 3 of 10 slices that were seen by two rows are no longer blurred by it ([numbers](docs/checks.md#how-far-the-rows-of-tiles-lie-apart)).
- **The scroll moved between the rows, and now that is followed.** It didn't always stand where it had stood for the row before: the first row of PHerc. 802 lay 3.6 voxels off, in PHerc. 803 it was 1.9 and in PHerc. 115 1.1, and most of the other moves are below 0.2. Fine detail in slices that two rows had seen showed twice, that far apart. `python -m scrollrebuild.steps` measures this from the same frames, the geometry files have it for every row, and for the 97 pairs that recon measured too, the 3.6 voxels among them, the two agree to 0.03 voxels ([numbers](docs/checks.md#how-the-scroll-moved-between-the-rows)).
- **The two parts of a scan join a little better.** Near the rim they lie in the same slice in five of the six scrolls now, before in three ([table](docs/checks.md#lower-against-upper-part)).
- **`scrollrebuild trace`** follows every sheet of a block with the organisers' own tracer, from VC3D, and writes patches that VC3D opens. It picks the starting points, says how much of each patch lies on papyrus, and draws them over a slice ([From raw frames to sheets](docs/example_sheets.md#follow-each-sheet-through-the-block)). At eight places drawn by lot, one in each scroll, the way from the raw frames to patches worked in seven ([table and pictures](docs/example_sheets.md#on-all-eight-scrolls)).
- **`scrollrebuild sheets`, tested.** On blocks of PHerc. 172 the organisers' model draws the same sheets as in their newest volume at two places drawn by lot, and misses most of them at the third, at the dark end of the scan ([table](docs/checks.md#the-organisers-sheet-model-on-a-rebuilt-block)).
- **The geometry for other programs.** A [new page](docs/geometry.md) explains every number in the geometry files and has a short function that says where a voxel lies in the raw frames. It also has a direct test: three dense grains far from the axis, followed through the frames with nothing rebuilt.
- **A quarter less to read.** With straight rows a slice needs fewer rows of the detector: "Rebuild this spot" in the viewer takes about 150 MB instead of 200 (middle value of 400 places), and the first picture of the README 254 MB instead of 348.
- `python -m scrollrebuild.axis` measures the two angles of the camera together with the place of the axis, and says how sure it is.
- `block` and `look` say it when a slice lies at the dark end of a scan, where places can be a voxel or more off.
- If a command is killed from outside, its reading processes end too. Before, on Linux, they stayed and kept their memory.

**Coordinates moved.** A place that lay at z in version 0.2 lies lower now, by the same share of its distance R from the axis everywhere in a scroll:

| scroll | lower by, in slices |
|---|---|
| PHerc. 115 | 1.33 x R / 1,000 |
| PHerc. 802 | 1.07 x R / 1,000 |
| PHerc. 803 | 1.13 x R / 1,000 |
| PHerc. 804 | 1.06 x R / 1,000 |
| PHerc. 842 | 1.18 x R / 1,000 |
| PHerc. 1212 | 1.09 x R / 1,000 |
| PHerc. 1455 | 1.12 x R / 1,000 |
| PHerc. 1542 | 1.14 x R / 1,000 |

R is the distance from (4096, 4096) in voxels, for PHerc. 842 from y 4608, x 3072. The numbers are the average over all directions: a sheet that runs around the axis moved by up to half as much again, one that runs outwards by less. On top of that, whole rows of tiles moved up or down by up to 2.3 slices. y and x changed by up to 3.4 voxels in the lowest 1,900 slices of PHerc. 802, by 1.8 in those of PHerc. 803, and in PHerc. 115 by 3.3 there and by less and less up to slice 8,000, because the scroll had moved (see above). Elsewhere it is 0.7 at most. If you traced something in a volume of version 0.2, keep that volume with it.

## 0.2.0, 24 December 2026

- **Sharper, above all far from the axis.** The stage doesn't turn evenly: the angles that it recorded swing by up to 0.02 degrees around 0.1 degrees per frame. Version 0.1 took even steps, which smeared detail at the rim by half a voxel. Every view now has its recorded angle, and the opening of the beam is followed along the detector. Against the organisers' volume of PHerc. 172 (slice 4,802), detail of 3.6 voxels agrees to 0.90 now, before to 0.63 ([checks](docs/checks.md)). The viewer has it too.
- **Less noise.** Rows of detector tiles overlap, so 3 of 10 slices were seen twice. `block` now uses both rows, as the organisers do. `look` and the viewer take the one with more light. Before, the slice was taken from the row whose middle was closer, and the darkest slices had less than half of the light.
- **Own timing for every scroll.** PHerc. 803, 804, 1455 and 1542 borrowed lens map and camera timing from PHerc. 1212. Now each has its own timing, and PHerc. 804 its own lens map. For the other three their own map didn't make the picture sharper, so they keep the borrowed one ([how we compared](docs/how_it_works.md#where-the-geometry-comes-from)).
- **A sheet runs on across the seam.** Six scrolls were scanned in two parts and leaned a little between the two scans. `block` now cuts the upper part at that lean, and `look` and the viewer's "Rebuild this spot" pick the right height for their window.
- **PHerc. 172 lies on the organisers' volume all around.** Its frame was turned by 0.025 degrees and shifted by one voxel, which made up to 2 voxels at places that version 0.1 had not looked at. At the five places that we lined it up with, 2,500 voxels from the axis, 0.3 voxels at most are left. (Corrected later the same day: the README said 0.3 voxels wherever we looked. Three more places, drawn by lot, gave up to 0.3, 0.4 and 0.7, and up to 1.3 at the dark end of the scan. [All numbers](docs/checks.md#against-the-organisers-volume).)
- **`--recipe published`** makes a block with the phase filter and the grey values of the organisers' newest volume.
- **`scrollrebuild sheets`** finds the sheets in a block with the organisers' public model.
- **`block --part lower` and `--part upper`** use one of the two scans of a scroll alone. 8 mm of six scrolls are in both, twice the same papyrus with independent noise ([where](docs/example_volume.md)).
- A zarr keeps the command that makes it again, in `.zattrs`.

**Coordinates moved a little.** Each scroll as a whole turned by 0.02 degrees around the axis, because the angles now start where the stage says. That is 1.5 voxels at the rim (3,500 voxels from the axis) and nothing in the middle. In the upper part (z above about 12,070) of the six scrolls that were scanned in two parts, places at the rim also moved by up to 5 slices in height, and by up to 2.3 voxels sideways in all.

## 0.1.0, 24 December 2026

First version: the viewer, `look`, `overview`, `block`, `compare`, and the geometry of eight scrolls.
