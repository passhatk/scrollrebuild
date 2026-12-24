# Checks

## Against the organisers' volume

PHerc. 172 was scanned in the same way and has published volumes. A piece of 640 x 896 voxels, compared with the newest one, slice 5,218. Correlation by size of detail:

| detail (voxels per cycle) | 40 | 13 | 8 | 5.7 | 4.4 | 3.6 | 3.1 | 2.7 | 2.4 | 2.1 |
|---|---|---|---|---|---|---|---|---|---|---|
| default smoothing (1.2 voxels) | 1.00 | 0.99 | 0.97 | 0.90 | 0.82 | 0.75 | 0.64 | 0.52 | 0.26 | 0.07 |
| `--sigma .5` | 0.99 | 0.98 | 0.96 | 0.90 | 0.85 | 0.80 | 0.74 | 0.69 | 0.63 | 0.53 |

With the default smoothing the finest detail is lost to rounding to 8 bits. The pieces lie on each other to a quarter of a voxel. This tool on the left, the published volume on the right:

![The same piece of PHerc. 172 from this tool and from the published volume](PHerc0172_side_by_side.jpg)

## Lower against upper part

Six scrolls have about 13 mm that both parts show: two independent scans of the same papyrus. The same piece (1,024 x 1,024 voxels) was rebuilt from each part alone and compared:

| scroll | off by (slices, rows, columns) | 40 | 13.3 | 8 | 5.7 | 4.4 | 3.6 | 3.1 |
|---|---|---|---|---|---|---|---|---|
| PHerc. 115 | 0, 0.34, 0.26 | 0.99 | 0.93 | 0.70 | 0.41 | 0.18 | 0.06 | 0.02 |
| PHerc. 802 | 0, 0.21, 0.29 | 0.98 | 0.94 | 0.77 | 0.43 | 0.20 | 0.04 | 0.01 |
| PHerc. 803 | 0, 0.02, 0.14 | 0.98 | 0.88 | 0.43 | 0.07 | 0.03 | 0.01 | 0.01 |
| PHerc. 804 | 0, 0.03, 0.70 | 0.98 | 0.81 | 0.29 | -0.03 | -0.01 | 0.00 | 0.00 |
| PHerc. 1212 | 0, 0.06, 0.24 | 0.97 | 0.96 | 0.87 | 0.67 | 0.40 | 0.16 | 0.04 |
| PHerc. 1455 | 0, 0.04, 0.14 | 0.99 | 0.89 | 0.55 | 0.20 | 0.06 | 0.02 | 0.00 |

Finer detail agrees less than in the first table: here both scans have their own noise, and the lean between them is not corrected.

## The three ways to a slice

The same window of PHerc. 1212 (512 x 512 voxels, slice 13,508, middle at y 4500, x 4000), by size of detail:

| detail (voxels per cycle) | 80 | 29 | 13 | 8 | 5.7 | 4.4 | 3.6 | 3.1 | all |
|---|---|---|---|---|---|---|---|---|---|
| `look` against `block` | 1.000 | 1.000 | 0.998 | 0.998 | 0.998 | 0.996 | 0.990 | 0.963 | 0.999 |
| viewer against `block` | 1.000 | 1.000 | 0.998 | 0.998 | 0.997 | 0.993 | 0.980 | 0.926 | 0.999 |

`look` and the viewer read fewer views of the tile that a window's shadow misses, and interpolate a little more simply.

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

| voxels (z, y, x) | raw frames read | whole command | memory at most |
|---|---|---|---|
| 16 x 1,024 x 1,024 | 2.5 GB | 39 s, of it 22 s reading | 5.6 GB |
| 256 x 1,024 x 1,024 | 14.6 GB | 211 s, of it 79 s reading | 10.2 GB |

On a processor, one sparse matrix for all views corrects the lens eleven times faster than the card's method would there. The two methods differ by 5e-7 at most in the corrected frames. In a block of PHerc. 172 (192 x 352 x 352 voxels), 1.3% of the voxels came out one grey value apart and none more.

## Precision of the transform

It is asked for 0.1%. Against an exact one, the processor's transform changes the window of the first picture by 0.03 grey values (root mean square) and by 0.5 at most. Rounding to whole grey values alone does 0.29.

## Tests

`pip install "scrollrebuild[test] @ https://github.com/passhatk/scrollrebuild/archive/main.zip"`, then `python -m pytest` in a copy of the repository: phantoms with known values through both paths, the PyTorch transform against the plain sum, the lens maps of all geometry files and both ways to apply them, ring removal, the zarr writer, the steps that are chosen for a given memory, and that a failed download is tried again and then ends the run with a message.
