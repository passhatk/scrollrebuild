# The geometry in numbers, for your own program

For whoever rebuilds these scans with another program, or wants to know where in the raw frames a place lies. What we measured stands in one JSON file for each scroll, in [scrollrebuild/scans](../scrollrebuild/scans), under the MIT licence. You need nothing of our code to use it.

**If you have a geometry of your own already**, compare these parts with it. The first one a usual calibration doesn't give. The organisers' tool finds the heights, the places and the lean too when it gets all rows of a scan together, and it uses the recorded angles:

| | in the file | how much it is |
|---|---|---|
| The axis leans, the rows are straight | `map.roll` and `map.row_roll` | about 0.0020 and 0.0002 at most. One angle for both puts places near the rim up to 6 slices off ([measured](checks.md#the-camera-against-the-axis)) |
| How high the rows of tiles really stood | `height` of a row | the stage was off by up to 1.1 lines from one row to the next ([measured](checks.md#how-far-the-rows-of-tiles-lie-apart)) |
| Where the scroll stood while a row was scanned | `drift` of a row | up to 3.6 voxels from one row to the next ([measured](checks.md#how-the-scroll-moved-between-the-rows)) |
| The angle of every view | `recorded` | swings by up to 0.02 degrees around even steps ([measured](checks.md#the-angle-of-every-view)) |
| How the upper part of a scan lies on the lower one | `shift`, `turn` and `lean` of a row | up to 55 voxels, 0.05 degrees and 0.09 degrees ([how](how_it_works.md#where-the-geometry-comes-from)) |

## From a voxel to its place in a raw frame

This is all of it, and it needs only numpy. Give it the voxel as the viewer shows it, and it says which line and column of the raw frame show that place:

```python
import json
import numpy as np

def where(scan, row, tile, z, y, x, i):
    """raw (line, column) of tile 0 or 1 of a row of tiles that shows the voxel (z, y, x) in projection i (0 to 3,599, may be an array)"""
    f, r, m = scan["frame"], scan["rows"][row], scan["map"]
    t, i = r["tiles"][tile], np.asarray(i, float)
    X, Y = x - f["cx"], f["cy"] - y
    lean, shift, drift = (r.get(k, (0, 0)) for k in ("lean", "shift", "drift"))
    h = f["cz"] - z + lean[0] * X + lean[1] * Y
    X, Y = X + shift[0] + drift[0], Y + shift[1] + drift[1]
    wobble = np.interp(i, np.arange(len(scan["recorded"])) * 3600 / len(scan["recorded"]), scan["recorded"])
    line, column = np.full(i.shape, 1079.5), np.full(i.shape, 1279.5)
    for _ in range(6):
        angle = i + wobble + r.get("turn", 0) + t.get("turn", 0) + scan["row_time"] * abs(line - 1079.5) + scan["fan"] * (column - 1279.5)
        u = X * np.cos(np.radians(angle / 10)) + Y * np.sin(np.radians(angle / 10))
        b = h - t["z0"] - m.get("row_roll", m["roll"]) * u
        a = t["axis"] + u + m["roll"] * (b - 1079.5)
        p, q = (column - m["c0"]) / m["cs"], (line - m["v0"]) / m["vs"]
        terms = [p**j * q**k for j, k in zip(m["i"], m["j"])]
        column, line = a - sum(e * s for e, s in zip(m["eu"], terms)), b - sum(e * s for e, s in zip(m["ev"], terms))
    return line, column


scan = json.load(open("PHerc0115.json"))      # from scrollrebuild/scans
print(where(scan, row=5, tile=0, z=8014.3, y=4275.6, x=1572.3, i=990))      # line 473, column 478: the small grain in the picture below
```

- **Which row?** One whose `cz - z - height` lies between 300 and 1,850, because the other lines got little light. Two rows can do. In scrolls that were scanned in two parts, the rows with a `shift` belong to the upper part, the others to the lower one.
- **Which tile?** The one for which the column comes out between 0 and 2,559. Tile 0 holds the axis, tile 1 is its neighbour, tile 2 shows case and air. A place far from the axis is seen from one side only: in half of the views it lies beyond the edge of tile 0.
- **Which frame of the file?** `tiles[].key` is the name of the file in the public bucket (`vesuvius-challenge-open-data`). Frames 0 to 99 are dark, 100 to 199 show the empty beam, and projection `i` is frame `200 + i`. They are not compressed: frame `n` starts at byte 2,097,152 + 11,534,336 n, with 2,160 lines of 2,560 numbers of 16 bits.
- **What is left out?** The beam opens in height as well. At the rim that moves a place by up to 0.4 lines, up in some views and down in others.

## Does it hold? Single grains in the raw frames

A dense grain can be seen in the raw frames themselves. So we measured where such a grain lies in many views, and asked how well one fixed place in the scroll explains that. Nothing is rebuilt for this test.

![A small dense grain in six single raw frames, with the places where version 0.2 and version 0.3 put it, and the height error over the turn for three grains: a clear wave of up to four lines with version 0.2, flat with version 0.3](one_grain.jpg)

Above, one of the grains in single raw frames: the cross marks where version 0.2 puts it, the circle where version 0.3 does. Below, the measured height minus the calculated one, for the three grains that lie far from the axis. With version 0.2 they go up and down in a wave over the turn, because it let the rows lean along with the axis. With version 0.3 the wave is gone. (A place so far from the axis is on the detector in half of the views only.)

What is left over, in pixels of the detector (root mean square, then the largest), in all views in which the grain stands out from the noise:

| scroll | slice | from the axis | the grain stands out in | height, version 0.2 | height, version 0.3 | column, version 0.3 |
|---|---|---|---|---|---|---|
| PHerc. 115 | 8,014 | 20.0 mm | 98 of 106 views | 1.64, 4.0 | **0.49**, 1.6 | 0.66, 3.0 |
| PHerc. 1542 | 6,578 | 19.1 mm | 17 of 18 mean views | 1.61, 3.3 | **0.59**, 1.6 | 0.29, 0.7 |
| PHerc. 1455 | 5,648 | 15.4 mm | 18 of 19 mean views | 0.96, 1.8 | **0.60**, 1.5 | 0.58, 1.7 |
| PHerc. 115 | 5,027 | 5.4 mm | 12 of 21 mean views | 1.91, 3.1 | **1.51**, 2.6 | 0.71, 1.3 |

- The first grain we chose because it is plain to see in single frames. It was measured in every 18th view, as the mean of three frames.
- The others are the largest grains in the blocks that we had [drawn by lot](example_sheets.md#on-all-eight-scrolls), one in each scroll. They are fainter, so each view is the mean of 50 frames (10 degrees) along the calculated path. In the other five scrolls the largest grain stands out in too few views to be followed.
- The last one lies nearer to the axis, where the two versions differ less. Its measured height jumps by 3.7 lines from one view to the next, so there something else slips into the window.
- The scroll around a grain leaves level bands in such a picture, which pull at the measured height, so we took them out first. Without that step 1.43 and 1.11 lines are left for PHerc. 1542 (version 0.2 and 0.3, in the 12 of 18 views in which the grain still stands out). In PHerc. 1455 it stands out in 4 of 19 views only.
- Six larger ones, half a millimetre across, say nothing: their neighbours slip into the window, and the measured place jumps by several pixels, whichever version one takes.

## Every field

Lengths are in pixels of the detector, which are the voxels of the volume (7.91 µm). Angles of the turning stage are in tenths of a degree, because that is one step from view to view. The other angles are in radians.

| field | what it says |
|---|---|
| `frame.cx`, `cy`, `cz` | where the axis lies in the volume, and the slice at which the zero of the stage lies |
| `rows[].height` | how high the first line of tile 0 stands above the zero of the stage. Slice `z` lies near line `cz - z - height` |
| `rows[].drift` | how far (x, y) the scroll stood from its usual place while this row was scanned |
| `rows[].shift`, `turn`, `lean` | only for the upper part of a scroll that was scanned in two parts: how far it stood aside (x, y), how far it was turned, and how much it leaned (lines per pixel in x and in y), all against the lower part |
| `rows[].tiles[].key` | the file with the raw frames of this tile |
| `rows[].tiles[].axis` | column at which the axis lies. For tiles 1 and 2 that is far outside of the picture |
| `rows[].tiles[].z0` | the same for each tile. The neighbours stand up to a line higher |
| `rows[].tiles[].turn` | how far the recorded angles of this tile lie above those of the whole scroll |
| `recorded` | recorded angle minus even steps, mean of all tiles, from projection 0 on in even distances |
| `row_time` | by how much the angle changes per line, counted from the middle line to both edges. It is negative: the outer lines were read first |
| `fan` | by how much the direction of the rays changes from one column to the next |
| `map.i`, `j`, `eu`, `ev`, `c0`, `cs`, `v0`, `vs` | the lens: a polynomial of the raw column and line that gives how far the ideal point lies from the raw one |
| `map.roll` | how much the axis leans along the lines of the picture (columns per line) |
| `map.row_roll` | how much the lines are turned against the circles in which the scroll turns (lines per column) |
| `join` | how the two parts were laid on each other. Only for the record |

The signs are those of the function above. Lens map, `row_time` and the steps from tile to tile come from the organisers' calibration tool, everything else from `axis.py`, `steps.py` and `join.py` ([Geometry of a new scan](new_scan.md)).
