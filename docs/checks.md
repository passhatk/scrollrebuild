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

The recorded swing is right within the scatter: 1.0 on average, and in all six places the picture is less sharp without it. The places were picked before the test, as clusters of bright grains far from the axis in the viewer's pictures.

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
| PHerc. 115 | 0, +0.13, -0.08 | 0.99 | 0.95 | 0.81 | 0.55 | 0.26 | 0.09 | 0.04 |
| PHerc. 802 | +1, +0.25, +0.21 | 0.99 | 0.95 | 0.80 | 0.45 | 0.21 | 0.06 | 0.02 |
| PHerc. 803 | 0, +0.00, +0.24 | 0.98 | 0.89 | 0.49 | 0.12 | 0.05 | 0.01 | 0.01 |
| PHerc. 804 | 0, +0.10, +0.20 | 0.99 | 0.83 | 0.36 | 0.01 | 0.00 | 0.00 | 0.00 |
| PHerc. 1212 | 0, -0.05, +0.19 | 0.98 | 0.96 | 0.88 | 0.68 | 0.39 | 0.15 | 0.03 |
| PHerc. 1455 | +1, -0.16, +0.18 | 0.99 | 0.89 | 0.60 | 0.25 | 0.08 | 0.02 | 0.00 |

Finer detail agrees less than in the first table, because here both scans have their own noise: a frame of these scrolls got 3 ms of light, one of PHerc. 172 got 20. The streaks of 3,600 views differ too, unless the scroll came to rest at nearly the same angle, as PHerc. 1212 did.

Between the two scans the scrolls leaned by 0.02 to 0.08 degrees, and near the rim that shows. So the test was repeated there, with pieces of 512 x 512 voxels in the direction in which each scroll leans. The places and the marks were written down before. Slices by which the upper part lies off:

| scroll | y, x | version 0.1 | version 0.2 |
|---|---|---|---|
| PHerc. 115 | 5,716, 5,729 | +3 | +1 |
| PHerc. 802 | 6,735, 5,299 | +4 | +1 |
| PHerc. 803 | 1,315, 3,274 | -4 | 0 |
| PHerc. 804 | 1,949, 2,299 | -4 | +1 |
| PHerc. 1212 | 6,748, 3,197 | +1 | 0 |
| PHerc. 1455 | 6,430, 5,817 | +5 | 0 |

## The three ways to a slice

The same window of PHerc. 1212 (512 x 512 voxels, slice 13,508, middle at y 4500, x 4000), by size of detail:

| detail (voxels per cycle) | 80 | 29 | 13 | 8 | 5.7 | 4.4 | 3.6 | 3.1 | all |
|---|---|---|---|---|---|---|---|---|---|
| `look` against `block` | 1.000 | 0.999 | 0.998 | 0.997 | 0.996 | 0.993 | 0.987 | 0.960 | 0.999 |
| viewer against `block` | 1.000 | 1.000 | 0.998 | 0.998 | 0.997 | 0.993 | 0.980 | 0.928 | 0.999 |

`look` and the viewer read fewer views of the tile that a window's shadow misses, and interpolate a little more simply. Near the rim (PHerc. 802, slice 14,400, 2,900 voxels from the axis) the viewer agrees with `block` to 0.995 at 8 voxels, 0.99 at 5.7 and 0.99 in all.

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
| 16 x 1,024 x 1,024 | 2.5 GB | 45 s, of it 22 s reading |
| 256 x 1,024 x 1,024 | 14.7 GB | 247 s, of it 73 s reading |

On a processor, one sparse matrix for all views corrects the lens eleven times faster than the card's method would there. The two methods differ by 5e-7 at most in the corrected frames. In a block of PHerc. 172 (192 x 352 x 352 voxels), 1.3% of the voxels came out one grey value apart and none more.

## Precision of the transform

It is asked for 0.1%. Against an exact one, the processor's transform changes the window of the first picture by 0.03 grey values (root mean square) and by 0.5 at most. Rounding to whole grey values alone does 0.29.

## Tests

`pip install "scrollrebuild[test] @ https://github.com/passhatk/scrollrebuild/archive/main.zip"`, then `python -m pytest` in a copy of the repository: phantoms with known values through both paths, the PyTorch transform against the plain sum, the lens maps of all geometry files and both ways to apply them, ring removal, the zarr writer, the steps that are chosen for a given memory, and that a failed download is tried again and then ends the run with a message.
