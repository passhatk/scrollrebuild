# How it works

1. **Reading.** Every raw frame is one uncompressed chunk at a fixed place in its HDF5 file. So the few detector rows that show a height can be read as byte ranges, straight into memory, without downloading a file (`bucket.py`, `reader.py`). A slice needs about 10 of the 2,160 rows of a frame.
2. **Merging.** Three detector tiles lie side by side, and the scroll turns once in 3,600 steps (half-acquisition: the axis lies in the first tile). Lens distortion, the stance of the camera, blending and the shift between tiles are applied in one resampling (`views.py`, `geometry.py`). The two inner tiles show the scroll and are read in full. The outermost one shows only case and air, and one view in eight is enough. Rows of tiles overlap, so 3 of 10 slices were seen by two of them. `block` uses both, each weighted by the light it had: the beam doesn't light the detector evenly, and one end of a row gets half as much as the middle. `look` and the viewer take the brighter row, which reads less.
3. **Corrections.** Flat field, damaged pixels, ring removal, and the direction of every ray: the angle that the stage recorded for the frame, the angle that passes while the rolling shutter reads the rows, and the opening of the beam ([more](#the-angle-of-every-view)).
4. **Back-projection.** The filtered views are added up in Fourier space with a non-uniform FFT, one transform per batch of slices (`backproject.py`). `nufft.py` does it with cuFINUFFT on an NVIDIA card, with PyTorch alone where that can't be loaded, and with FINUFFT on the processor.
5. **Writing.** Smoothing of 1.2 voxels in all directions. Stored value = attenuation (1/cm) x 212 + 100, cut to 1..255, so air is about 100. 0 means "not covered". With `--recipe published` a phase filter takes the place of the smoothing (between steps 2 and 4, `phase.py`), and the value is attenuation x 425 + 63.75, both as in the organisers' newest volume of PHerc. 172.

**`look` and the viewer read less.** The shadow of a small window falls on one detector tile at most angles. Those views are read in full number; the other tile only touches the window through the smooth tail of the filter, and one view in sixteen is enough for that. A window of 4 mm takes about 150 MB (110 to 240, depending on the place) instead of some 400 (`look.py`; the viewer does the same in JavaScript, in `live.js` on the [gh-pages branch](https://github.com/passhatk/scrollrebuild/tree/gh-pages)).

## Coordinates

Voxels of 7.91 µm. x and y as in a published slice, with the same handedness as the published PHerc. 172 volumes. z counts against the height of the stage, so it most likely rises from the lower to the upper end of the scroll as it stood in the scanner. The axis lies at (4096, 4096) in y and x, for PHerc. 842 at y 4608 and x 3072.

## Where the geometry comes from

Lens map, timing and the steps from tile to tile in a row come from the organisers' calibration tool, [vc_tomography_calibration](https://github.com/ScrollPrize/villa/tree/main/foundation/vc_tomography), run in its quick mode on one pair of rows of every scroll. The timing of each scroll is its own: the camera needs 8 to 10 µs to read a row, and its settings, which are in the scan files, give 9. We ran the tool with a small change of ours so that it reads the frames as a stream instead of from disk. That change is not part of this repository. Without it the tool needs both rows on disk, about 260 GB.

For PHerc. 803, 804, 1455 and 1542 we compared two lens maps, their own and the one of PHerc. 1212, at two places each: how strong is the detail that two slices next to each other share? PHerc. 804 is sharper with its own map, PHerc. 1455 and 1542 come out the same, and PHerc. 803 is a little less sharp. So PHerc. 804 has its own map, and the other three use the one of PHerc. 1212.

**What we measure ourselves: how the camera stands against the scroll's axis.** Two views half a turn apart show the same papyrus from the front and from behind, so near the axis one is the mirror image of the other. From that, `axis.py` measures in every row of tiles where the axis lies, how much it leans along the rows of the picture, and how much the rows themselves are turned. A camera that merely stands oblique would show one angle for both, and the calibration tool takes them as one, as this tool did up to version 0.2. The raw frames show two: the axis leans by 0.11 to 0.12 degrees, and the rows are straight to 0.01 degrees. The one angle put places near the rim up to 6 slices too high and blurred them along z ([numbers](checks.md#the-camera-against-the-axis)).

**And where every row of tiles was.** The scan files say how high the stage stood for every row. The frames show that it was off by up to 8 µm, a whole slice, from one row to the next, now up, now down. Neighbouring rows overlap, and 2 mm of the scroll were in the light of both. There `steps.py` compares the same tile at the same angles and measures how far the rows really lie apart ([numbers](checks.md#how-far-the-rows-of-tiles-lie-apart)). Without that, a sheet makes a small step wherever one row gives way to the next, and the slices that `block` takes from both rows are blurred along z.

**And how the scroll itself moved.** The same frames show that a scroll doesn't stand still between the rows. In PHerc. 802 the first row stood 3.6 voxels from the second one, and most of the other moves are below 0.2, but they add up. So every row has its own place for the scroll, measured by `steps.py` as well ([numbers](checks.md#how-the-scroll-moved-between-the-rows)).

Six scrolls were scanned in two parts, with a jack that moved the scroll in between. `join.py` puts the parts together: about 8 mm of the scroll were in the light of both, and there the same angle must give the same view. That gives the lift, the sideways shift, the turn, and the lean. For between the two scans the scroll leaned by 0.02 to 0.09 degrees, which is up to 6 slices at the rim. The slices of the upper part are therefore cut at that lean, and a sheet runs on across the seam.

| scroll | rows of tiles | slices (z) | height |
|---|---|---|---|
| PHerc. 115 | 10 + 4 | 43 to 16,946 | 134 mm |
| PHerc. 802 | 10 + 9 | 42 to 23,273 | 184 mm |
| PHerc. 803 | 10 + 8 | 44 to 22,007 | 174 mm |
| PHerc. 804 | 10 + 8 | 42 to 22,003 | 174 mm |
| PHerc. 842 | 9 | -149 to 11,159 | 89 mm |
| PHerc. 1212 | 10 + 10 | 45 to 24,532 | 194 mm |
| PHerc. 1455 | 10 + 4 | 43 to 16,949 | 134 mm |
| PHerc. 1542 | 10 | 40 to 13,499 | 106 mm |
| PHerc. 172 (two rows, for the comparison) | 2 | 3,132 to 6,476 | 26 mm |

## The angle of every view

The stage is asked for 0.1 degrees per frame, but it swings around that by up to 0.02 degrees, about 22 times per turn. Near the rim of a scroll 0.02 degrees are more than a voxel. The scan files record the angle of every frame in steps of 0.005 degrees. All scans of a scroll swing in the same way, so the geometry files hold their mean, which is much finer than one step, and for every tile how far it lies from that mean (0.004 degrees at most).

The beam comes from a source 51 m away and opens a little: from one edge of a tile to the other the rays turn by 0.02 degrees. So every view gets the direction of those rays that meet the box, and not one direction for the whole tile. For whole cross-sections it is still one per tile.

Version 0.1 took even steps. That smeared detail at the rim by half a voxel (root mean square). [How we know that the recorded angles are right](checks.md#the-angle-of-every-view).

## Limits

- Only grid scans from beamline I12 of Diamond Light Source with three tiles per row and 3,600 projections. Scans from ESRF BM18 need another tool.
- The phase filter of `--recipe published` is the simple one of the organisers' newest volume (Paganin, one material, delta/beta 80). It works on single views, before the back-projection.
- The lens map is a fit to one pair of rows. The wobble of the stage, below 0.1 voxels, is not corrected.
- The beam also opens in height. At the rim, slices that the outermost rows of a tile saw are blurred by up to 0.4 voxels in z. Following that too made a test piece at the rim of PHerc. 803 sharper by less than 0.1%, so the tool leaves it out.
- 3,600 views are few for a scroll of 7,000 voxels across. Detail finer than about 6 voxels in the middle of the largest scrolls, and finer than about 12 at their rim, comes with faint streaks from dense places far away. More smoothing hides them, but doesn't bring the detail back.
- Whole slices, in the viewer and in `look` without a place, are not cut at the lean, because it can't be seen at that size.
- Two or three faint rings remain close to the axis, and a faint wide one can remain where two detector tiles overlap.
