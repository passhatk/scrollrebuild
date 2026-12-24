# Look around in a scroll

For someone who only wants to look. The [viewer](https://passhatk.github.io/scrollrebuild/) does all of this without an install; this page is for the command line.

**1. Which scroll?** `scrollrebuild list` shows how far each scan reaches.

**2. Get an overview.** Six heights with a grid of coordinates, about two minutes:

```bash
scrollrebuild overview PHerc0802 --out PHerc0802.png
```

**3. Go closer.** Read z, y and x off the grid (y and x go from 0 to 8,191). At z 9334 the windings turn around a small core near y 4450, x 5100:

```bash
scrollrebuild look PHerc0802 --at 9334 4450 5100
```

The left half is the whole slice (73 mm), the right half shows 8 mm at full resolution: one pixel is 7.91 µm, so 126 pixels are a millimetre. `--mm 4` or `--mm 16` changes the width of the window (the picture grows with it), `--every 2` reads half of the views, which is faster and noisier, and `--every 4` a quarter.

**4. See how it goes on.** Another height is another z. 126 slices are 1 mm:

```bash
for z in 9084 9210 9334 9460 9586; do scrollrebuild look PHerc0802 --at $z 4450 5100; done
```

**What am I looking at?** A slice cuts across the roll. Papyrus is grey, air is dark, dense material such as sand or minerals is white. The bright frame with small bubbles is the case. Ink is not visible to the eye in these scans.
