# Geometry of a new scan

For another grid scan from beamline I12 of Diamond Light Source: three tiles per row, 3,600 projections of 2,160 x 2,560 pixels, raw frames in the public bucket.

1. Calibrate one pair of rows with the organisers' tool, [vc_tomography_calibration](https://github.com/ScrollPrize/villa/tree/main/foundation/vc_tomography): lens map, timing, steps between tiles. Put the numbers into a copy of one of the files in `scrollrebuild/scans/` ([what every field means](geometry.md#every-field)). A borrowed lens map does nearly as well: the ones that we measured differ from each other by 0.07 to 0.34 pixels (root mean square) and by less than 1 pixel at most. Don't borrow the timing (`row_time`). It differs by up to 43% between the scans, and a wrong one twists the slices of a row against each other by up to a voxel at the rim.
2. Measure the axis of every row, and how the camera stands against it (needs `pip install h5py`, reads about 0.5 GB per row):

   ```bash
   python -m scrollrebuild.axis PHerc1212/projections/20250328174740 --part part0 --reference PHerc1212 --out lower.json
   python -m scrollrebuild.axis PHerc1212/projections/20250328174740 --part part1 --reference PHerc1212 --out upper.json
   ```

   `--reference` is the file from step 1, or the name of a scroll whose map you borrow. The second line is for a scroll that was scanned in two parts.

   For every row it prints the column of the axis, two angles with their errors, and how well views half a turn apart match (0.7 to 0.85 in our scans). The angles should be the same in all rows, because the camera stands still. The first says how much the axis leans along the rows of the picture (`roll` in the file), the second how much the rows are turned (`row_roll`). The calibration tool has one number for both; in these scans that was wrong ([why it matters](checks.md#the-camera-against-the-axis)). The command also takes the angle of every frame from the scan files ([why](how_it_works.md#the-angle-of-every-view)).
3. Measure how far the rows of tiles really lie apart, and how far the scroll moved sideways between them. The stage is off by up to a slice from one row to the next ([numbers](checks.md#how-far-the-rows-of-tiles-lie-apart)), and the scroll moved by up to 3.6 voxels ([numbers](checks.md#how-the-scroll-moved-between-the-rows)). This reads about 0.2 GB per row and takes less than a minute for each:

   ```bash
   python -m scrollrebuild.steps lower.json --out lower.json
   python -m scrollrebuild.steps upper.json --out upper.json
   ```

   For every pair of rows it prints by how much the frames disagree with the stage, how far the scroll had moved, and how well the two pictures match (0.7 to 0.9 in our scans).
4. Join the two parts, if there are two. `--lift-mm` is the difference of `y_lab_jack` in the metadata of the two scans:

   ```bash
   python -m scrollrebuild.join lower.json upper.json --lift-mm 105 --out whole.json
   ```
5. Look at it. Every command takes a file instead of a name: `scrollrebuild look whole.json --at 9000 4096 4096`.

A sharp picture is the test. If sheets look double or have a shadow on one side, the axis is off by a fraction of a pixel.
