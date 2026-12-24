# A block of a scroll as zarr

For someone who traces sheets, trains an ink model, or wants to run their own code.

```bash
scrollrebuild block PHerc1212 --at 13511 4500 4000 --size 256 1024 1024 --out PHerc1212.zarr
```

`--at` is the middle and `--size` the extent, both z y x in voxels. `--box Z0 Z1 Y0 Y1 X0 X1` does the same with corners. This one reads 15 GB of raw frames, and nothing of them is stored. On 4 cores without a graphics card it took four minutes, with a line of 2 Gbit/s. At 100 Mbit/s the reading alone takes 20 minutes, so try `--size 16 1024 1024` first (2.5 GB, 45 seconds here).

**What you get.** An OME-Zarr (zarr v2, chunks of 128, 5 levels), `uint8`, and a `meta.json` for VC3D. Beside it lies `PHerc1212.png`, its middle slice. The first voxel's place in the scroll is stored as `voxel_origin_zyx` in `.zattrs`, so you can always go back to the coordinates of the viewer. The command that makes the volume again stands there too.

Read it in Python (`pip install zarr`):

```python
import json, zarr

volume = zarr.open("PHerc1212.zarr", mode="r")["0"]              # z, y, x
origin = json.load(open("PHerc1212.zarr/.zattrs"))["voxel_origin_zyx"]
middle = volume[volume.shape[0] // 2]
print(volume.shape, origin, middle.mean())
```

**Open it in a viewer.**

- napari: `pip install "napari[all]" napari-ome-zarr`, then `napari --plugin napari-ome-zarr PHerc1212.zarr`. The plugin finds all five levels and the size of a voxel.
- VC3D, the organisers' program for tracing sheets: *File, New Project*, then *File, Attach Volume...* and pick the folder `PHerc1212.zarr`. Levels, names and `meta.json` follow what VC3D's source code asks for, but we haven't opened a volume in VC3D itself yet. [Tell us](https://github.com/passhatk/scrollrebuild/issues/new/choose) if it complains.

**Grey values.** By default, value = attenuation (1/cm) x 212 + 100. Air is about 100, papyrus around 130 to 150, 0 means "not covered". The scale is the same in all eight scrolls, but it isn't the one of the published volumes: at one place of PHerc. 172 the darkest 1%, the middle and the brightest 1% lie at 80, 122 and 168 here, at 19, 104 and 199 in the newest published volume and at 106, 153 and 208 in an older one. So let a model normalise a block by the block's own mean and spread, and don't reuse fixed limits.

**Noise volumes.** `--frames even` and `--frames odd` use every second view and give two independent volumes of the same place: for denoising without clean data, or to see what is noise. With half the views, streaks appear twice as close to dense places, and with opposite signs in the two volumes.

Six scrolls (115, 802, 803, 804, 1212, 1455) offer something better: 8 mm of each, z 11,320 to 12,385, were scanned twice. `--part lower` and `--part upper` rebuild a place from one of the two scans alone. The papyrus is the same in both volumes, noise and rings are not, and neither are the streaks (except in PHerc. 1212, which came to rest at the same angle twice).

**Like the organisers' volumes.** `--recipe published` makes the volume as they made their newest one (20261206143101 of PHerc. 172): Paganin's phase filter with delta/beta 80 instead of the Gaussian, and grey values from 0 to 255 for -0.15 to 0.45 per cm. It is sharper and noisier than the default, and at every size of detail at least as close to that volume ([table](checks.md)). Take it for a model that was trained on published volumes, or if your settings come from them. It needs about a third more computing.

**Other smoothing.** `--sigma` sets the Gaussian, in voxels. The default of 1.2 is about as smooth as the older published volume (20241024131838), 0.5 keeps the finest detail and the noise.

**Bigger.** The run streams batch by batch, so height costs only time: the full cross-section of PHerc. 842 over 10 mm took 7 to 8 minutes on an RTX A5000 with an earlier version of this code. It reads about 65 GB. The tool fits its steps to the free memory. With a card it needs 3 GB of main memory at least and uses about 20 GB for full speed, without one 6 GB at least (`--batch`, `--buffers` and `--slices-at-once` override its choice). On disk a volume takes about one byte per voxel. If the card runs out of memory, add `--slices-at-once 1`.

**Please don't pass rebuilt volumes on.** The scans are under CC BY-NC 4.0 (name the source, no commercial use), and the Data Agreement of the Vesuvius Challenge also asks for written approval before data is redistributed. Send the command instead, it is stored in the volume's `.zattrs`: anyone can make the same volume.
