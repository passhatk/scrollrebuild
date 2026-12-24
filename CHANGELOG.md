# What changed

To update, run the install line again. An older version comes back with its number: `pip install https://github.com/passhatk/scrollrebuild/archive/v0.1.0.zip`.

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
