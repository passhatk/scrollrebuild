# Checks

## Against the organisers' volume

PHerc. 172 was scanned in the same way and has published volumes. A piece of 640 x 896 voxels, compared with the newest one, slice 5,218. Correlation by size of detail:

| detail (voxels per cycle) | 40 | 13 | 8 | 5.7 | 4.4 | 3.6 | 3.1 | 2.7 | 2.4 | 2.1 |
|---|---|---|---|---|---|---|---|---|---|---|
| default | 1.00 | 0.99 | 0.98 | 0.95 | 0.90 | 0.84 | 0.78 | 0.67 | 0.35 | 0.10 |
| `--sigma 0.5` | 0.99 | 0.98 | 0.97 | 0.95 | 0.93 | 0.91 | 0.90 | 0.89 | 0.85 | 0.74 |
| `--recipe published` | 1.00 | 1.00 | 0.99 | 0.97 | 0.95 | 0.92 | 0.91 | 0.89 | 0.85 | 0.74 |

With the default smoothing the finest detail is lost to rounding to 8 bits. These pieces lie on each other to a tenth of a voxel. This tool on the left, the published volume on the right:

![The same piece of PHerc. 172 from this tool and from the published volume](PHerc0172_side_by_side.jpg)

Two rows of tiles saw slice 4,802, and there the step from version 0.1 is largest (`--recipe published`, the same piece):

| detail (voxels per cycle) | 40 | 13 | 8 | 5.7 | 4.4 | 3.6 | 3.1 | 2.7 | 2.4 | 2.1 |
|---|---|---|---|---|---|---|---|---|---|---|
| version 0.1's geometry, one row of tiles | 0.99 | 0.98 | 0.93 | 0.82 | 0.71 | 0.63 | 0.56 | 0.51 | 0.44 | 0.34 |
| version 0.2 | 1.00 | 0.99 | 0.98 | 0.96 | 0.93 | 0.90 | 0.88 | 0.86 | 0.81 | 0.67 |

**Three places drawn by lot.** We chose the piece above ourselves, and we lined up the frame of PHerc. 172 with the published volume at five places around the axis, 2,500 voxels from it (0.3 voxels at most are left there). So we also drew three blocks by lot, 192 slices of 352 x 352 voxels each, and compared them with the newest volume slice by slice, with `--recipe published`:

| slices | place (y, x) | voxels from the axis | off sideways, in voxels | detail of 13 | 8 | 5.7 | 4.4 | 3.6 | 3.1 | 2.7 |
|---|---|---|---|---|---|---|---|---|---|---|
| 3,813 to 3,984 | 2,848, 2,487 | 2,150 | 0.1 to 0.3 | 0.99 to 1.00 | 0.97 to 0.99 | 0.95 to 0.98 | 0.93 to 0.96 | 0.89 to 0.93 | 0.87 to 0.92 | 0.84 to 0.90 |
| 4,635 to 4,806 | 703, 3,408 | 2,900 | 0.2 to 0.4 | 0.99 | 0.95 to 0.99 | 0.91 to 0.97 | 0.81 to 0.94 | 0.69 to 0.91 | 0.57 to 0.86 | 0.52 to 0.84 |
| 3,463 to 3,535 | 2,138, 2,134 | 2,730 | 0.5 to 0.7 | 0.89 to 0.97 | 0.78 to 0.90 | 0.67 to 0.77 | 0.61 to 0.66 | 0.48 to 0.55 | 0.41 to 0.52 | 0.34 to 0.46 |
| the same block, 3,364 to 3,454 | | | 0.6 to 1.3 | 0.52 to 0.87 | 0.57 to 0.74 | 0.59 to 0.70 | 0.47 to 0.63 | 0.35 to 0.52 | 0.33 to 0.47 | 0.25 to 0.48 |

In height all of them agree to within one slice. The third block lies at the lower end of what this tool knows of PHerc. 172. Slits cut the beam off there, the light fades below z 3,460, and below z 3,377 there is no direct light left. The organisers had the next row of tiles there as well, this tool has only two rows of this scroll. The eight scrolls have such dark ends at the bottom and at the top of the scan, the first 2.6 mm and the last 2.0 mm. Don't rely on exact places in them.

To repeat it at the first place:

```bash
scrollrebuild compare PHerc0172 --box 3890 3906 2672 3024 2311 2663 --recipe published \
    --volume PHerc0172/volumes/20261206143101-7.910um-53keV-vctomo-pag80-masked.zarr
```

## The camera against the axis

Take two frames half a turn apart and mirror one of them. Near the axis both show the same papyrus, once from the front and once from behind, so the two pictures must fall on each other. How they miss each other says how the camera stands: how much the axis of the turning scroll leans along the rows of the picture, and how much the rows themselves are turned against the circles in which the scroll moves. A camera that merely stands oblique shows the same angle twice. That is what the organisers' calibration tool takes for granted, and so did this tool up to version 0.2. We measured the two angles separately, in every row of detector tiles of the eight scrolls, from 16 pairs of frames each. In thousandths of a radian (1 is 0.057 degrees):

| scroll | rows of tiles | the axis leans by | the rows are turned by | version 0.2 took for both | which put a place 3,500 voxels from the axis too high by |
|---|---|---|---|---|---|
| PHerc. 115 | 14 | 2.16 ± 0.03 | 0.09 ± 0.02 | 2.17 | 4.6 slices |
| PHerc. 802 | 19 | 1.94 ± 0.02 | 0.11 ± 0.01 | 1.79 | 3.7 slices |
| PHerc. 803 | 18 | 1.91 ± 0.02 | -0.05 ± 0.01 | 1.73 | 4.0 slices |
| PHerc. 804 | 18 | 1.97 ± 0.01 | 0.23 ± 0.01 | 1.89 | 3.7 slices |
| PHerc. 842 | 9 | 2.00 ± 0.01 | -0.05 ± 0.01 | 1.80 | 4.1 slices |
| PHerc. 1212 | 20 | 1.91 ± 0.01 | 0.01 ± 0.01 | 1.73 | 3.8 slices |
| PHerc. 1455 | 14 | 1.95 ± 0.01 | -0.03 ± 0.01 | 1.73 | 3.9 slices |
| PHerc. 1542 | 10 | 1.92 ± 0.02 | -0.07 ± 0.01 | 1.73 | 4.0 slices |

The axis leans in all of them, and the rows are straight, or nearly so. So version 0.2 tilted every view by about 0.1 degrees too much. That did nothing in the middle of a scroll. Far from the axis it put every place too high, and because the views from different sides disagreed about the height, it smeared fine detail along z. Version 0.3 takes the two measured angles.

**Is the picture sharper?** With one angle a small grain near the rim is drawn out into a triangle, because the views from different sides put it at different heights. With the two measured angles it gets its own shape back:

![The brightest grain at each of six places near the rim, cut along the scroll, rebuilt from the same frames with one angle and with two](grains_near_the_rim.jpg)

This is the brightest grain at each of six places near the rims of five scrolls, picked by the same rule everywhere. For numbers we took the same six places, which are those of the test of the [recorded angles](#the-angle-of-every-view), and rebuilt each of them four times from the same frames. The measure was fixed before we looked: how far the 40 brightest grains of a picture stand out from what is around them (median, the largest number is in bold). In brackets kurtosis, which says how far the finest detail as a whole stands out:

| scroll | place (z, y, x) | voxels from the axis | as far off the other way | measured (0.3) | half way | one angle (0.2) |
|---|---|---|---|---|---|---|
| PHerc. 803 | 1,691, 1,110, 4,689 | 3,044 | 0.663 (4.41) | **0.677** (4.71) | 0.662 (4.65) | 0.668 (4.47) |
| PHerc. 804 | 6,631, 1,677, 2,539 | 2,877 | 0.588 (3.96) | **0.597** (4.17) | 0.579 (4.05) | 0.559 (3.86) |
| PHerc. 1212 | 19,634, 4,416, 688 | 3,423 | **0.749** (4.12) | 0.737 (4.15) | 0.744 (4.13) | 0.724 (4.08) |
| PHerc. 1455 | 4,552, 1,706, 6,817 | 3,622 | 0.714 (4.52) | **0.718** (4.20) | 0.716 (4.21) | 0.707 (4.33) |
| PHerc. 1455 | 7,368, 4,128, 7,289 | 3,193 | 0.664 (4.19) | **0.687** (4.18) | 0.676 (4.17) | 0.676 (4.14) |
| PHerc. 1542 | 6,322, 602, 5,063 | 3,625 | 0.584 (7.89) | **0.597** (11.68) | 0.580 (10.62) | 0.548 (8.31) |

With the two measured angles the grains stand out more than with the one angle of version 0.2 in all six places, by 1 to 9 percent, and in five of the six more than with anything else that we tried. In PHerc. 1212 the rows tilted the other way did a little better still. Kurtosis agrees in five and in four of the six places. The grains are also shorter along the scroll than with one angle in five places, by 1 to 8 percent, and in the sixth (PHerc. 1455, slice 7,368) they are 3 percent taller. The gain in these numbers is small. The shape of the grains, and the heights, say it more clearly.

**Are the heights right?** Another program, recon, rebuilt all eight scrolls too and keeps the rows straight. This is by how many slices our places lie higher than its places, patch by patch over whole slices (the middle value of all scrolls, [how](#against-another-program)):

| voxels from the axis | 250 | 750 | 1,250 | 1,750 | 2,250 | 2,750 | 3,250 | 3,750 |
|---|---|---|---|---|---|---|---|---|
| version 0.2 | -1.9 | -1.2 | -0.8 | -0.1 | +0.3 | +1.1 | +1.9 | +2.2 |
| version 0.3 | -0.1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | +0.1 |

That is how we found the fault: with version 0.2 the two programs lay on each other along a cone. The raw frames say the same with nothing rebuilt: [three grains, followed over the turn of their scrolls](geometry.md#does-it-hold-single-grains-in-the-raw-frames).

**PHerc. 172 has it too.** Its frames say 1.32 for the axis and 0.32 for the rows. Its newest published volume was made with one angle for both: near the rim (slices 4,712 to 4,727, 2,900 voxels from the axis) our block fits that volume when we take one angle as well (1.20), and with the two measured ones it lies two slices off and fits less well (0.77 instead of 0.85 for detail of 4.4 voxels). The organisers' volume of 2024 (20241024131839), made by another program from the same frames, lies on the newest one along a cone as well: 1.0 slice per 1,000 voxels from the axis, in 797 patches at five heights. By the angles in the frames, a little more than half of that comes from the newest volume. The geometry file of PHerc. 172 in this tool keeps the one angle, because it is there to be laid on that volume.

To measure the angles yourself: `python -m scrollrebuild.axis --help` ([Geometry of a new scan](new_scan.md)).

## How far the rows of tiles lie apart

A scroll was scanned in 9 to 20 rows of detector tiles, most of them 1,264 slices (10 mm) apart. Up to version 0.2 we took the height of every row from the scan files, as the stage reported it. But each time 2 mm of the scroll were in the light of two rows. So the frames can tell: the same tile, the same eight angles, and by how much does the papyrus lie further on in one row than in the other? In slices of 7.91 µm:

| scroll | pairs of rows | the stage was off by (root mean square) | at most | error of one measurement | rows of tiles moved by |
|---|---|---|---|---|---|
| PHerc. 115 | 12 | 0.50 | 0.84 | 0.05 | -1.4 to +0.2 |
| PHerc. 802 | 17 | 0.51 | 0.93 | 0.06 | -1.5 to +1.2 |
| PHerc. 803 | 16 | 0.45 | 1.02 | 0.04 | -1.6 to +0.1 |
| PHerc. 804 | 16 | 0.51 | 0.84 | 0.03 | -2.3 to +1.0 |
| PHerc. 842 | 8 | 0.54 | 0.99 | 0.03 | -0.7 to +1.0 |
| PHerc. 1212 | 18 | 0.47 | 1.08 | 0.04 | -2.1 to +0.3 |
| PHerc. 1455 | 12 | 0.50 | 1.04 | 0.03 | -1.1 to +0.5 |
| PHerc. 1542 | 9 | 0.46 | 0.71 | 0.03 | -0.9 to +1.1 |

It is not the lens: the second tile of the same rows, which looks past the scroll's middle, gave the same number to 0.07 slices (root mean square of 36 pairs). Nor is it the scroll: the stage goes wrong in the same way every time. From one of its heights to the next it was 1 slice short in all seven scrolls that were scanned there, from another 0.6 too far in all five. For the same two heights the steps of different scrolls agree to 0.15 slices (standard deviation).

What it means for the volume: where one row gives way to the next, a sheet made a step of that size, and slices that `block` takes from both rows were blurred by it. The other program shows it too. This is how much the height between its slices and ours goes up and down along a scroll, from the five slices of the [comparison](#against-another-program) (highest minus lowest, in slices; its volumes of PHerc. 802 and 1212 weren't there yet when we did this):

| scroll | heights from the stage | measured in the frames |
|---|---|---|
| PHerc. 115 | 1.4 | 0.8 |
| PHerc. 803 | 1.4 | 0.5 |
| PHerc. 804 | 1.5 | 1.2 |
| PHerc. 842 | 1.6 | 0.2 |
| PHerc. 1455 | 1.7 | 0.9 |
| PHerc. 1542 | 2.7 | 1.0 |

recon measures these heights by itself as well. For the 97 pairs of rows that both have, its steps and ours agree to 0.07 slices (root mean square, after one scale for each scroll).

To measure the rows of another scan: `python -m scrollrebuild.steps --help` ([Geometry of a new scan](new_scan.md)).

## How the scroll moved between the rows

A row of tiles took ten minutes and a whole scan more than an hour and a half, and a scroll doesn't stand quite still for that long. When it has moved sideways, every point lies off in the frames by a distance that rises and falls once a turn. So the same pairs of rows tell that too, here at sixteen angles each. This is how far the scrolls moved from one row to the next, in voxels of 7.91 µm (rows numbered from 0 in the order of the scan):

| scroll | pairs of rows | half of the moves are below | the largest | between rows | error of one measurement | farthest two places within one scan |
|---|---|---|---|---|---|---|
| PHerc. 115 | 12 | 0.20 | 1.09 | 0 and 1 | 0.02 | 3.3 |
| PHerc. 802 | 17 | 0.08 | 3.55 | 0 and 1 | 0.03 | 3.6 |
| PHerc. 803 | 16 | 0.10 | 1.93 | 0 and 1 | 0.02 | 2.0 |
| PHerc. 804 | 16 | 0.10 | 0.26 | 0 and 1 | 0.02 | 0.7 |
| PHerc. 842 | 8 | 0.07 | 0.47 | 1 and 2 | 0.02 | 0.7 |
| PHerc. 1212 | 18 | 0.08 | 0.13 | 15 and 16 | 0.02 | 0.4 |
| PHerc. 1455 | 12 | 0.11 | 0.17 | 0 and 1 | 0.02 | 0.6 |
| PHerc. 1542 | 9 | 0.10 | 0.67 | 2 and 3 | 0.01 | 1.0 |

The large moves came at the start: the first row of PHerc. 802 stood 3.6 voxels (0.03 mm) from the second one, in PHerc. 803 it was 1.9 and in PHerc. 115 1.1. Of all 108 moves, 93 are below 0.2. The second tile, scanned three minutes after the first, gave the same move to 0.18 voxels or better in the four pairs that we tried, so the scroll moved between the rows and not while one was scanned. Small moves often go the same way and add up: in the lower part of PHerc. 115 the two places farthest apart are 3.3 voxels from each other.

Up to version 0.2 this tool didn't follow that. Fine detail in slices that `block` takes from two rows showed twice, that far apart, and a sheet made a step sideways where one row gives way to the next. Now every row has its own place (`drift` in the geometry files). Two checks that took no part in the measurement:

**Another program measured the same.** [recon](#against-another-program) doesn't look at the frames for this. It lays the finished slices of neighbouring rows on each other, and writes into its volumes where it found every row. For the 97 pairs of rows that both have, in all eight scrolls, the two agree to 0.03 voxels in each direction (root mean square), a quarter of a thousandth of a millimetre:

| scroll | pairs of rows in both | the largest move | the two differ by (root mean square, each direction) | at most |
|---|---|---|---|---|
| PHerc. 115 | 10 | 1.09 | 0.04 | 0.09 |
| PHerc. 802 | 15 | 3.55 | 0.04 | 0.09 |
| PHerc. 803 | 14 | 1.93 | 0.03 | 0.10 |
| PHerc. 804 | 14 | 0.26 | 0.02 | 0.06 |
| PHerc. 842 | 8 | 0.47 | 0.04 | 0.12 |
| PHerc. 1212 | 16 | 0.13 | 0.03 | 0.07 |
| PHerc. 1455 | 11 | 0.17 | 0.03 | 0.09 |
| PHerc. 1542 | 9 | 0.67 | 0.02 | 0.04 |

The largest move of all is the clearest test. By the raw frames, the first row of PHerc. 802 stood 3.55 voxels from the second one. recon's volume of that scroll came out while we were finishing this version, and we first saw it after our moves were measured. It has 3.50 voxels, in the same direction.

**One slice, two rows.** The same slice, rebuilt from one row alone and from the other row alone. So many voxels lie between the two pictures, from about 1,200 patches all over the cross-section:

| scroll | rows | slice | before | now |
|---|---|---|---|---|
| PHerc. 802 | 0 and 1 | 1,860 | 3.73 | 0.04 |
| PHerc. 803 | 0 and 1 | 1,861 | 1.89 | 0.07 |
| PHerc. 1542 | 3 and 4 | 5,652 | 0.46 | 0.05 |
| PHerc. 115 | 5 and 6 | 8,183 | 0.15 | 0.04 |

## Against another program

Two programs have rebuilt these scrolls so far, as far as we know: this one, and [recon](https://github.com/SuperOptimizer/recon) by SuperOptimizer, whose whole volumes came to the [community uploads](https://dl.ash2txt.org/community-uploads/forrest/volcomp/) on 29 December 2026. Both start from the same raw frames, but each has its own code, and each measured lens, axis and joins for itself. So where they agree, neither has made a mistake of its own.

We laid each volume on ours with one shift and one turn for the whole scroll. Then we measured what is left over, in patches of 4 x 4 mm over whole slices, 32 µm a pixel (`overview` against level 2 of the volume). Offsets in voxels of 7.91 µm:

| scroll | slices | patches | off sideways, median | 9 of 10 within | off in height, median | 9 of 10 within | correlation, median |
|---|---|---|---|---|---|---|---|
| PHerc. 115 | 5 | 721 | 0.9 | 1.6 | 0.3 | 0.6 | 0.88 |
| PHerc. 802 | 4 | 599 | 0.9 | 2.1 | 0.4 | 1.1 | 0.91 |
| PHerc. 803 | 5 | 715 | 1.0 | 1.9 | 0.2 | 0.4 | 0.90 |
| PHerc. 804 | 5 | 837 | 1.0 | 2.0 | 0.3 | 0.8 | 0.90 |
| PHerc. 842 | 5 | 404 | 0.7 | 1.7 | 0.2 | 0.5 | 0.92 |
| PHerc. 1212 | 4 | 382 | 0.9 | 2.0 | 0.2 | 0.6 | 0.93 |
| PHerc. 1455 | 5 | 728 | 0.6 | 1.2 | 0.2 | 0.6 | 0.90 |
| PHerc. 1542 | 5 | 856 | 0.7 | 1.5 | 0.2 | 0.5 | 0.92 |
| all | 38 | 5,242 | 0.8 | 1.8 | 0.2 | 0.7 | 0.91 |

**One of the eight was a blind test.** What we saw in the others had led us to the faults that version 0.3 corrects. recon's volume of PHerc. 1212 came out on 29 December at 23:58 UTC, when the geometry of this version was finished. We laid it on ours as it was, and nothing was changed afterwards.

The largest offset of a patch is 4.2 voxels sideways and 2.1 in height. The slices lie all along the scrolls, in both parts of the scan where there are two. (Each slice of `overview` comes from one row of tiles, so the [moves of the rows](#how-the-scroll-moved-between-the-rows), which shift it as a whole, were added to these numbers afterwards. PHerc. 802 and 1212 were done last and have them already.) Fibres and layers run through a patch in few directions, and along them an offset can hardly be seen, so part of what is left over is the measurement itself. Another part is size: in PHerc. 803 our slices are 0.04% smaller than recon's and in PHerc. 804 0.04% larger, which makes 1.5 voxels at the rim. Nobody knows the size of a voxel in these scans that well. If every scroll may have a size of its own, half of the patches lie within 0.7 voxels sideways.

**In the upper part of a scan the two differ near the rim, by up to 7 slices.** Six scrolls were scanned in two parts, and in the second scan they leaned by 0.02 to 0.09 degrees against the first one. The whole slices above are left as the scan saw them, by both programs. But `block`, `look --at` and "Rebuild this spot" in the viewer take the lean out, so that a sheet runs on across the seam, and recon leaves it in. So from slice 11,660 on, what our block shows near the rim lies up to 7 slices higher or lower in recon's volume ([by how much](#the-same-place-in-both)). Both programs measured the lean. Its size, in thousandths of a radian (a difference of 0.3 makes one slice at the rim):

| | PHerc. 115 | PHerc. 802 | PHerc. 803 | PHerc. 804 | PHerc. 1212 | PHerc. 1455 |
|---|---|---|---|---|---|---|
| this tool, from the raw frames | 0.99 | 1.31 | 1.31 | 1.38 | 0.40 | 1.48 |
| recon, from its finished slices | 1.31 | 1.09 | 1.26 | 1.28 | 0.28 | 1.36 |

**At full resolution, at places drawn by lot.** For the [test of the whole way](example_sheets.md#on-all-eight-scrolls) we had drawn one place in every scroll. There we laid our block (192 x 320 x 320 voxels, `--recipe published`) on recon's volume at full resolution. First, how far it lies from where the one fit for the whole scroll puts it. Then the correlation by size of detail, in voxels per cycle:

| scroll | place (z, y, x) | off by (slices, rows, columns) | 40 | 13 | 8 | 5.7 | 4.4 | 3.6 | 3.1 |
|---|---|---|---|---|---|---|---|---|---|
| PHerc. 115 | 5,098, 4,413, 4,781 | -0.1, 0.0, -0.1 | 0.99 | 0.99 | 0.98 | 0.96 | 0.91 | 0.85 | 0.75 |
| PHerc. 802 | 17,041, 4,895, 3,998 | +0.3, -0.1, -0.6 | 1.00 | 1.00 | 0.99 | 0.97 | 0.94 | 0.87 | 0.76 |
| PHerc. 803 | 17,704, 2,421, 6,287 | -0.7, -0.4, -0.9 | 1.00 | 0.98 | 0.95 | 0.89 | 0.79 | 0.66 | 0.51 |
| PHerc. 804 | 1,220, 4,680, 4,615 | +0.3, +0.1, 0.0 | 1.00 | 1.00 | 0.99 | 0.97 | 0.91 | 0.81 | 0.68 |
| PHerc. 842 | 8,506, 5,470, 3,236 | -0.1, -0.3, 0.0 | 1.00 | 1.00 | 0.99 | 0.97 | 0.92 | 0.82 | 0.67 |
| PHerc. 1212 | 14,950, 4,930, 2,372 | +0.6, -0.6, 0.0 | 1.00 | 0.99 | 0.96 | 0.93 | 0.86 | 0.74 | 0.59 |
| PHerc. 1455 | 5,649, 4,483, 6,025 | +0.1, +0.1, +0.6 | 1.00 | 0.98 | 0.93 | 0.86 | 0.79 | 0.71 | 0.61 |
| PHerc. 1542 | 6,542, 2,375, 5,860 | 0.0, -0.1, -0.1 | 0.99 | 0.99 | 0.95 | 0.88 | 0.78 | 0.68 | 0.55 |

Three of these places lie in the upper part, so the lean is in their numbers. By it alone recon's volume should lie +0.9, -1.3 and +0.7 slices off in PHerc. 802, 803 and 1212, and we measured +0.3, -0.7 and +0.6. The lean shows within a block too. Per 1,000 voxels in y and in x, the difference in height changes by 1.1 and 0.5 slices in PHerc. 802 (our lean says 1.2 and 0.5), by 1.3 and 0.4 in PHerc. 803 (1.3 and 0.4) and by 0.3 and -0.2 in PHerc. 1212 (0.3 and -0.3).

![The same eight places, by this tool and by recon](side_by_side.jpg)

The two pictures of a pair have the same contrast settings. recon's phase filter is stronger than ours (delta/beta 125, ours 80 as in the organisers' newest volume), so its pictures are a little softer, and its volumes are stored with some loss.

**Near the rim.** A wrong direction of a view, or a wrong angle of the camera, draws things out along the circle around the axis, and the more so the farther out they lie. The two programs differ there: this one gives every view the angle that the stage recorded, recon takes even steps from view to view. So we took the six places of the [test of the recorded angles](#the-angle-of-every-view), laid our block (64 x 320 x 320 voxels) on its volume, and measured the 40 brightest grains of the two together: how wide are they along that circle, and how wide across it? The filters of the two programs cancel in this ratio. 1 is round:

| scroll | slice | voxels from the axis | this tool | recon |
|---|---|---|---|---|
| PHerc. 803 | 1,691 | 3,044 | 1.14 | 1.17 |
| PHerc. 804 | 6,631 | 2,877 | 1.04 | 1.06 |
| PHerc. 1212 | 19,634 | 3,423 | 1.13 | 1.16 |
| PHerc. 1455 | 4,552 | 3,622 | 1.15 | 1.17 |
| PHerc. 1455 | 7,368 | 3,193 | 1.03 | 1.05 |
| PHerc. 1542 | 6,322 | 3,625 | 1.20 | 1.25 |

In all six places the grains are a little rounder in our block: 12% wider along the circle on average, 14% in recon's volume. Neither program is perfect there.

### The same place in both

Whoever finds a place in the viewer and wants the whole scroll around it can look it up in recon's volume. For a place in a block, in `look --at` or under "Rebuild this spot" the numbers are good to about two voxels. The whole slices in the viewer are older than version 0.3 and lie up to 7 slices off near the rim, in the upper part up to 13, so rebuild the spot first there.

| scroll | recon's z | recon's y | recon's x | upper part, add to z |
|---|---|---|---|---|
| PHerc. 115 | z - 288 | y + 638 | x + 259 | 0.70 X + 0.69 Y |
| PHerc. 802 | z - 288 | y + 765 | x + 387 | 0.54 X + 1.19 Y |
| PHerc. 803 | z - 288 | y + 511 | x - 1 | 0.37 X + 1.26 Y |
| PHerc. 804 | z - 287 | y + 895 | x + 257 | 0.58 X + 1.25 Y |
| PHerc. 842 | z - 95 | y - 641 | x |  |
| PHerc. 1212 | z - 289 | y + 255 | x + 384 | -0.30 X + 0.27 Y |
| PHerc. 1455 | z - 287 | y + 127 | x - 256 | 0.90 X + 1.18 Y |
| PHerc. 1542 | z - 284 | y + 127 | x - 255 |  |

The last column counts from slice 11,660 on: add it to recon's z. X is x - 4096 and Y is y - 4096, both in thousands of voxels. It puts back the [lean](#against-another-program) that recon leaves in. For PHerc. 1455 at z 14,000, y 1,621, x 1,972 that makes -4.8 slices. We laid single windows and blocks on recon's volume at places 2,400 to 4,500 voxels from the axis, in all six scrolls, and the column was right to 1.1 slices. The largest difference that we measured is 6.8 slices, in PHerc. 804 at z 14,000, y -340, x 3,535.

## The angle of every view

The stage swings around its even turn, and [every view gets the angle that the stage recorded](how_it_works.md#the-angle-of-every-view). Are those angles right? A picture can answer that without anything to compare it with: with the right directions grains and edges are sharp, with wrong ones they smear. So we rebuilt the same views with 0, 0.5, 1, 1.5, 2 and 3 times the recorded swing, and once the other way round, and measured how far fine detail stands out (kurtosis of detail between about 4 and 12 voxels). The same for the opening of the beam. If both are right, the picture is sharpest at 1:

| scroll | place (z, y, x) | voxels from the axis | swing | opening |
|---|---|---|---|---|
| PHerc. 803 | 1,691, 1,110, 4,689 | 3,044 | 0.9 | 0.8 |
| PHerc. 804 | 6,631, 1,677, 2,539 | 2,877 | 1.1 | 1.1 |
| PHerc. 1212 | 19,634, 4,416, 688 | 3,423 | 1.1 | 1.1 |
| PHerc. 1455 | 4,552, 1,706, 6,817 | 3,622 | 0.9 | -0.4 |
| PHerc. 1455 | 7,368, 4,128, 7,289 | 3,193 | 1.1 | 1.6 |
| PHerc. 1542 | 6,322, 602, 5,063 | 3,625 | 1.2 | 0.7 |

The recorded swing is right within the scatter: 1.0 on average, and in all six places the picture is less sharp without it. The places were picked before the test, as clusters of bright grains far from the axis in the viewer's pictures. (Measured with version 0.2. The angles of the views are the same in 0.3.)

The opening of the beam changes a picture less, so its column scatters more (0.8 on average). There the organisers' volume of PHerc. 172 is the better judge. Detail of 2.7 voxels in slice 5,698, 2,900 voxels from the axis, agrees with it like this:

| | correlation |
|---|---|
| even steps, one direction for a whole tile | 0.75 |
| recorded angles only | 0.82 |
| opening only | 0.82 |
| both | 0.90 |
| both, but the swing the wrong way round | 0.66 |
| both, but the opening the wrong way round | 0.58 |

## Lower against upper part

About 8 mm of six scrolls were in the light of two scans: twice the same papyrus, with independent noise. The same piece (1,024 x 1,024 voxels) was rebuilt from each part alone and compared, again by size of detail in voxels per cycle:

| scroll | off by (slices, rows, columns) | 40 | 13.3 | 8 | 5.7 | 4.4 | 3.6 | 3.1 |
|---|---|---|---|---|---|---|---|---|
| PHerc. 115 | 0, +0.06, +0.09 | 0.99 | 0.96 | 0.82 | 0.55 | 0.26 | 0.10 | 0.04 |
| PHerc. 802 | +1, +0.12, +0.04 | 0.99 | 0.95 | 0.80 | 0.45 | 0.21 | 0.05 | 0.02 |
| PHerc. 803 | 0, -0.07, +0.06 | 0.98 | 0.90 | 0.50 | 0.14 | 0.05 | 0.02 | 0.01 |
| PHerc. 804 | 0, +0.06, +0.23 | 0.99 | 0.84 | 0.35 | 0.01 | 0.01 | 0.00 | -0.01 |
| PHerc. 1212 | 0, -0.09, +0.04 | 0.98 | 0.96 | 0.88 | 0.68 | 0.40 | 0.15 | 0.03 |
| PHerc. 1455 | 0, +0.13, -0.12 | 0.99 | 0.89 | 0.59 | 0.22 | 0.07 | 0.02 | 0.01 |

Finer detail agrees less than in the first table, because here both scans have their own noise: a frame of these scrolls got 3 ms of light, one of PHerc. 172 got 20. The streaks of 3,600 views differ too, unless the scroll came to rest at nearly the same angle, as PHerc. 1212 did.

Between the two scans the scrolls leaned by 0.02 to 0.09 degrees, and near the rim that shows. So the test was repeated there, with pieces of 512 x 512 voxels in the direction in which each scroll leans. The places and the marks were written down before. Slices by which the upper part lies off:

| scroll | y, x | version 0.1 | version 0.2 | version 0.3 |
|---|---|---|---|---|
| PHerc. 115 | 5,716, 5,729 | +3 | +1 | +1 |
| PHerc. 802 | 6,735, 5,299 | +4 | +1 | 0 |
| PHerc. 803 | 1,315, 3,274 | -4 | 0 | 0 |
| PHerc. 804 | 1,949, 2,299 | -4 | +1 | 0 |
| PHerc. 1212 | 6,748, 3,197 | +1 | 0 | 0 |
| PHerc. 1455 | 6,430, 5,817 | +5 | 0 | 0 |

Sideways the two parts lie within 0.7 voxels of each other there, in rows and in columns.

## The three ways to a slice

The same window of PHerc. 1212 (512 x 512 voxels, slice 13,508, middle at y 4500, x 4000), by size of detail:

| detail (voxels per cycle) | 80 | 29 | 13 | 8 | 5.7 | 4.4 | 3.6 | 3.1 | all |
|---|---|---|---|---|---|---|---|---|---|
| `look` against `block` | 1.000 | 0.999 | 0.998 | 0.998 | 0.998 | 0.996 | 0.990 | 0.963 | 0.999 |
| viewer against `block` | 1.000 | 0.999 | 0.998 | 0.998 | 0.997 | 0.993 | 0.980 | 0.927 | 0.999 |

`look` and the viewer read fewer views of the tile that a window's shadow misses, and interpolate a little more simply. Near the rim (PHerc. 802, slice 14,400, 2,900 voxels from the axis) `look` agrees with `block` to 0.998 at 8 voxels and 0.995 at 4.4, and 0.997 in all. The viewer reaches 0.992, 0.91 and 0.992: the views that it leaves out show there as a faint pattern in the finest detail.

## The organisers' sheet model on a rebuilt block

`scrollrebuild sheets` runs the organisers' model for sheets on a block from this tool. Does it draw the same sheets there as in a published volume? PHerc. 172 can tell, because it has raw frames and a published volume. We wrote the question and the marks down on 24 December 2026, before anything was computed, and used the three places drawn by lot from the [first section](#against-the-organisers-volume), 160 slices of 320 x 320 voxels each.

The yardstick is what the model draws in the organisers' newest volume. We compared the middle lines of the sheets in every eighth slice: for how much of the yardstick's lines is there a line within 2 voxels in the other volume, and the other way round? The table has the mean of the two shares. How far the model agrees with itself stands beside it, on the same volume with its cubes moved by 8 voxels:

| slices | the model with itself | this tool, `--recipe published` | this tool, as it comes | the organisers' older volume |
|---|---|---|---|---|
| 3,803 to 3,962 | 0.93 | 0.95 | 0.90 | 0.73 |
| 4,625 to 4,784 | 0.99 | 0.99 | 0.99 | 0.96 |
| 3,354 to 3,513, the dark end of the scan | 0.86 | 0.50 | 0.57 | 0.54 |
| all three together | 0.92 | 0.80 | 0.81 | 0.74 |
| a block against another place | | 0.27 | 0.29 | |

**Two of our three marks hold, and one is missed.** Our blocks do better than the organisers' older volume of the same scan, and another place agrees only by chance, by less than 0.5. But we had asked for 0.90 over all three places, and it is 0.80 and 0.81. At the first two places the model agrees with the yardstick about as well as with itself. The third place lies where the light fades. There it leaves out most of the sheets in our block: it draws 14% of the yardstick's lines with `--recipe published`, and 39% as the block comes. What it does draw is mostly right (86% and 76%). With more light it gets better, from 0.26 in the lowest slice to 0.71 in the highest. So don't expect the sheets at the dark ends of a scan, and if you try it there, leave out `--recipe published`.

One thing helps our blocks here: this tool's frame of PHerc. 172 is lined up with the newest volume, and the older volume is not. Laid on the newest one too, the older volume reaches 0.77. With our blocks moved back to where they lay before we lined them up, they reach 0.68 and 0.69. The blocks were made with version 0.2, and for this scroll version 0.3 makes the same: three pieces of 32 slices, made again, differ by one grey value at most.

**And the tracer?** From 58 starting points, drawn by lot on the yardstick's lines, VC3D's tracer grew a patch in each volume. It is on the same sheet as the yardstick's patch if at least 90% of it lies within 4 voxels, and if the two share at least half of the smaller one:

| | same sheet | middle distance, in voxels |
|---|---|---|
| the newest volume, the model's cubes moved | 25 of 58 | 0.2 |
| this tool, `--recipe published` | 24 of 58 | 0.5 |
| this tool, as it comes | 22 of 58 | 0.4 |
| the organisers' older volume | 21 of 58 | 0.3 |

So a rebuilt block leads to the same sheet about as often as a published volume does, which was our mark here. But not even two runs on the same volume often end on the same sheet: at the second place 18 of 19 starting points do in every volume, and at the other two no more than 4 of 19 or 20 do in any. Whoever traces in such places has to look at every patch.

## On a graphics card

A free Colab session (Tesla T4, 16 GB, driver 580.82, Python 3.13, PyTorch 2.14.1 with CUDA 13.0, cuFINUFFT 2.6.0), 24 December 2026:

| | |
|---|---|
| 64 x 1,024 x 1,024 voxels with cuFINUFFT | 38 s (4.3 GB read in 18 s, computed in 16 s) |
| the same with PyTorch alone | 42 s (computed in 20 s) |
| the two volumes against each other | correlation 0.99997 |
| OME-Zarr, 32 slices | 32 s, the same voxels as the plain array |
| `look`, on the processor | 39 s |

`scrollrebuild check` compares your card with the processor. A difference of 0.1 to 0.3% is normal and can't be seen: in a picture it is a few hundredths of a grey value, far less than rounding to 8 bits does.

## Without a graphics card

4 cores (Intel Xeon, 2.60 GHz), 16 GB of memory, a line of about 2 Gbit/s, 24 December 2026:

| voxels (z, y, x) | raw frames read | whole command |
|---|---|---|
| 16 x 1,024 x 1,024 | 2.4 GB | 45 s, of it 22 s reading |
| 256 x 1,024 x 1,024 | 14.7 GB | 247 s, of it 73 s reading |

On a processor, one sparse matrix for all views corrects the lens eleven times faster than the card's method would there. The two methods differ by 5e-7 at most in the corrected frames. In a block of PHerc. 172 (192 x 352 x 352 voxels), 1.3% of the voxels came out one grey value apart and none more.

## Precision of the transform

It is asked for 0.1%. Against an exact one, the processor's transform changes the window of the first picture by 0.03 grey values (root mean square) and by 0.5 at most. Rounding to whole grey values alone does 0.29.

## Tests

`pip install "scrollrebuild[test] @ https://github.com/passhatk/scrollrebuild/archive/main.zip"`, then `python -m pytest` in a copy of the repository: phantoms with known values through both paths, the PyTorch transform against the plain sum, the lens maps of all geometry files and both ways to apply them, ring removal, the zarr writer, the two angles of the camera, the heights of the rows of tiles and the moves of the scroll found again in made-up data, what `trace` does around the tracer, the steps that are chosen for a given memory, and that a failed download is tried again and then ends the run with a message.
