# Geometry of a new scan

For another grid scan from beamline I12 of Diamond Light Source: three tiles per row, 3,600 projections of 2,160 x 2,560 pixels, raw frames in the public bucket.

1. Calibrate one pair of rows with the organisers' tool, [vc_tomography_calibration](https://github.com/ScrollPrize/villa/tree/main/foundation/vc_tomography): lens map, roll, timing, steps between tiles. Put the numbers into a copy of one of the files in `scrollrebuild/scans/`. Or start with the map of PHerc. 1212: the four maps that we calibrated differ by 0.1 to 0.5 pixels typically.
2. Measure the axis of every row (needs `pip install h5py`):

   ```bash
   python -m scrollrebuild.axis PHerc1212/projections/20250328174740 --part part0 --reference PHerc1212 --out lower.json
   python -m scrollrebuild.axis PHerc1212/projections/20250328174740 --part part1 --reference PHerc1212 --out upper.json
   ```

   `--reference` is the file from step 1, or the name of a scroll whose map you borrow. The second line is for a scroll that was scanned in two parts.

   Without the calibration of its own scan the mismatch that it prints tells you how well the borrowed map fits.
3. Join the two parts, if there are two. `--lift-mm` is the difference of `y_lab_jack` in the metadata of the two scans:

   ```bash
   python -m scrollrebuild.join lower.json upper.json --lift-mm 105 --out whole.json
   ```
4. Look at it. Every command takes a file instead of a name: `scrollrebuild look whole.json --at 9000 4096 4096`.

A sharp picture is the test. If sheets look double or have a shadow on one side, the axis is off by a fraction of a pixel.
