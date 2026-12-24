# How it works

1. **Reading.** Every raw frame is one uncompressed chunk at a fixed place in its HDF5 file. So the few detector rows that show a height can be read as byte ranges, straight into memory, without downloading a file (`bucket.py`, `reader.py`). A slice needs about 13 of the 2,160 rows of a frame.
2. **Merging.** Three detector tiles lie side by side, and the scroll turns once in 3,600 steps (half-acquisition: the axis lies in the first tile). Lens distortion, detector roll, blending and the shift between tiles are applied in one resampling (`views.py`, `geometry.py`). The two inner tiles show the scroll and are read in full. The outermost one shows only case and air, and one view in eight is enough.
3. **Corrections.** Flat field, damaged pixels, ring removal, and the angle that passes while the rolling shutter reads the rows.
4. **Back-projection.** The filtered views are added up in Fourier space with a non-uniform FFT, one transform per batch of slices (`backproject.py`). `nufft.py` does it with cuFINUFFT on an NVIDIA card, with PyTorch alone where that can't be loaded, and with FINUFFT on the processor.
5. **Writing.** Smoothing of 1.2 voxels in all directions. Stored value = attenuation (1/cm) x 212 + 100, cut to 1..255, so air is about 100. 0 means "not covered".

**`look` and the viewer read less.** The shadow of a small window falls on one detector tile at most angles. Those views are read in full number; the other tile only touches the window through the smooth tail of the filter, and one view in sixteen is enough for that. A window of 4 mm takes about 200 MB (150 to 350, depending on the place) instead of 500 (`look.py`; the viewer does the same in JavaScript, in `live.js` on the [gh-pages branch](https://github.com/passhatk/scrollrebuild/tree/gh-pages)).

## Coordinates

Voxels of 7.91 µm. x and y as in a published slice, with the same handedness as the published PHerc. 172 volumes. z counts against the height of the stage, so it most likely rises from the lower to the upper end of the scroll as it stood in the scanner. The axis lies at (4096, 4096) in y and x, for PHerc. 842 at y 4608 and x 3072.

## Where the geometry comes from

Lens map, timing and tile steps come from the organisers' calibration tool, [vc_tomography_calibration](https://github.com/ScrollPrize/villa/tree/main/foundation/vc_tomography), run on one pair of rows of PHerc. 115, 802, 842 and 1212, with a small change of ours so that it reads the frames as a stream instead of from disk. That change is not part of this repository. Without it the tool needs both rows on disk, about 260 GB. PHerc. 803, 804, 1455 and 1542 use the map and timing of PHerc. 1212.

The rotation axis was then measured in every row of every scroll, by matching views half a turn apart (`axis.py`). Six scrolls were scanned in two parts, with a jack that moved the scroll in between. `join.py` puts the parts together: about 13 mm of the scroll are in both, and there the same angle must give the same view.

| scroll | rows of tiles | slices (z) | height |
|---|---|---|---|
| PHerc. 115 | 10 + 4 | 43 to 16,946 | 134 mm |
| PHerc. 802 | 10 + 9 | 43 to 23,272 | 184 mm |
| PHerc. 803 | 10 + 8 | 43 to 22,005 | 174 mm |
| PHerc. 804 | 10 + 8 | 43 to 22,001 | 174 mm |
| PHerc. 842 | 9 | -148 to 11,159 | 89 mm |
| PHerc. 1212 | 10 + 10 | 43 to 24,531 | 194 mm |
| PHerc. 1455 | 10 + 4 | 43 to 16,948 | 134 mm |
| PHerc. 1542 | 10 | 41 to 13,498 | 106 mm |
| PHerc. 172 (two rows, for the comparison) | 2 | 3,132 to 6,476 | 26 mm |

## Limits

- Only grid scans from beamline I12 of Diamond Light Source with three tiles per row and 3,600 projections. Scans from ESRF BM18 need another tool.
- No phase retrieval. The newest published PHerc. 172 volume has a Paganin filter (delta/beta 80, by its file name). It is sharper and noisier than the default here, which smooths by 1.2 voxels and is about as smooth as the older published volume (20241024131838). `--sigma 0.5` keeps the finest detail.
- The calibration is a fit to one pair of rows. A drift within a scan is not corrected.
- Upper parts are shifted and turned into place, not tilted. The scrolls leaned by up to 0.09 degrees between the two scans, so at the seam a sheet can be off in height by up to 6 voxels at the rim (PHerc. 803; 1 voxel in PHerc. 1212) and by less than 1 near the middle.
- Two or three faint rings remain close to the axis, and a faint wide one can remain where two detector tiles overlap.
