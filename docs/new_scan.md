# Geometry of a new scan

For another grid scan from beamline I12 of Diamond Light Source: three tiles per row, 3,600 projections of 2,160 x 2,560 pixels, raw frames in the public bucket.

1. Calibrate one pair of rows with the organisers' tool, [vc_tomography_calibration](https://github.com/ScrollPrize/villa/tree/main/foundation/vc_tomography): lens map, roll, timing, steps between tiles. Put the numbers into a copy of one of the files in `scrollrebuild/scans/`. A borrowed lens map does nearly as well: the ones that we measured differ from each other by 0.07 to 0.34 pixels (root mean square) and by less than 1 pixel at most. Don't borrow the timing (`row_time`). It differs by up to 43% between the scans, and a wrong one twists the slices of a row against each other by up to a voxel at the rim.
2. Measure the axis of every row (needs `pip install h5py`):

   ```bash
   python -m scrollrebuild.axis PHerc1212/projections/20250328174740 --part part0 --reference PHerc1212 --out lower.json
   python -m scrollrebuild.axis PHerc1212/projections/20250328174740 --part part1 --reference PHerc1212 --out upper.json
   ```

   `--reference` is the file from step 1, or the name of a scroll whose map you borrow. The second line is for a scroll that was scanned in two parts.

   Without the calibration of its own scan the mismatch that it prints tells you how well the borrowed map fits. The command also takes the angle of every frame from the scan files ([why](how_it_works.md#the-angle-of-every-view)).
3. Join the two parts, if there are two. `--lift-mm` is the difference of `y_lab_jack` in the metadata of the two scans:

   ```bash
   python -m scrollrebuild.join lower.json upper.json --lift-mm 105 --out whole.json
   ```
4. Look at it. Every command takes a file instead of a name: `scrollrebuild look whole.json --at 9000 4096 4096`.

A sharp picture is the test. If sheets look double or have a shadow on one side, the axis is off by a fraction of a pixel.
