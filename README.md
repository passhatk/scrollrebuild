# scrollrebuild

**Look inside eight Herculaneum scrolls that were published only as raw X-ray frames, at any place, in your browser or with one command.**

[![PHerc. 1212: a whole slice on the left, 8 mm of it at full resolution on the right](docs/PHerc1212.jpg)](https://passhatk.github.io/scrollrebuild/)

### [Open the viewer in your browser](https://passhatk.github.io/scrollrebuild/)

Nothing to install. Leaf through all eight scrolls, turn, bend and compare the slices, then tap a place and press "Rebuild this spot": your browser computes it at full resolution from about 150 MB of raw X-ray frames. (On a real phone we have not tried that last step yet.)

Herculaneum scrolls are papyrus rolls that Vesuvius charred in 79 AD. They are too brittle to unroll, so the [Vesuvius Challenge](https://scrollprize.org), an open competition, reads them from X-ray scans. PHerc. and a number is the name of a scroll. On 20 December 2026 the Challenge published the raw X-ray frames of PHerc. 115, 802, 803, 804, 842, 1212, 1455 and 1542, 16 TB together.

Raw frames show a scroll from the side. This tool turns them into slices across the scroll, and into volumes, which are stacks of such slices. It reads only the few detector rows that it needs, and the geometry of all eight scrolls comes with it. There is nothing to read in the pictures yet: ink can't be seen by eye in these scans. Whoever looks for it needs a volume first.

**Made with it:** two days after the first version came out, AndreasHad04 had rebuilt the whole of PHerc. 842 with version 0.2.0 and unrolled the scroll in that volume: [105 turns, 7.4 m](https://github.com/AndreasHad04/voluta-pherc0842). The author calls it a first pass. 30% of the papyrus is still missing, and some turns change to the wrong sheet on the way. Did you make something too? [Tell us](https://github.com/passhatk/scrollrebuild/issues/new/choose), and it goes here.

## Your first picture, in less than five minutes

No graphics card is needed. Python 3.10 or newer, on Linux, macOS or Windows:

```bash
pip install https://github.com/passhatk/scrollrebuild/archive/main.zip
scrollrebuild look PHerc1212 --at 13511 4500 4000
```

This made the picture above, in 34 seconds on a computer with 4 cores: it read 254 MB of the raw frames and stored nothing but the picture. You find it in the folder where you are, as `PHerc1212_z13511_y4500_x4000.png`. The three numbers are z, y and x in voxels of 7.91 µm. z runs along the scroll (`scrollrebuild list` shows from where to where), y and x go from 0 to 8,191. The viewer shows them for every place that you tap, together with the ready command.

To get a newer version later, run the install line again ([what changed](CHANGELOG.md)). If something doesn't work, `scrollrebuild check` says what is missing.

- pip answers `externally-managed-environment`: run `python3 -m venv scrolls` and `source scrolls/bin/activate` first.
- Your computer doesn't know the word `scrollrebuild`: write `python -m scrollrebuild` instead.

No Python at hand? [Try it in Google Colab](https://colab.research.google.com/github/passhatk/scrollrebuild/blob/main/notebooks/try_it_in_colab.ipynb), free and with a graphics card.

## Good places to start

| | command | what you see |
|---|---|---|
| PHerc. 1212 | `scrollrebuild look 1212 --at 13511 4500 4000` | the loose core, the clearest place that we know in the eight scrolls |
| PHerc. 842 | `scrollrebuild look 842 --at 7202 4450 3350` | the innermost windings, still nearly round |
| PHerc. 802 | `scrollrebuild look 802 --at 9334 4450 5100` | windings pushed around a small core |
| PHerc. 803 | `scrollrebuild look 803 --at 3337 3000 5750` | sheets that came apart |
| PHerc. 804 | `scrollrebuild look 804 --at 14865 4600 1500` | a cracked, dense lump at the rim |
| PHerc. 115 | `scrollrebuild look 115 --at 11875 4500 4950` | a sickle of dense material between two windings, more than 2 cm long |
| PHerc. 1455 | `scrollrebuild look 1455 --at 10186 2950 2800` | grains in a broken zone |
| PHerc. 1542 | `scrollrebuild look 1542 --at 9460 3950 3350` | papyrus wound around a dense body |

`scrollrebuild look 802` without a place shows a whole slice with a grid of coordinates, and `scrollrebuild overview 802` several heights at once.

## A volume for VC3D, napari or your own model

No graphics card is needed here either:

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu
scrollrebuild block PHerc1212 --at 13511 4500 4000 --size 256 1024 1024 --out PHerc1212.zarr
```

You get an OME-Zarr with a pyramid, 2 x 8 x 8 mm of scroll. This took four minutes on 4 cores, with a line of 2 Gbit/s. It reads 14 GB of raw frames and stores only the volume, so at 100 Mbit/s the reading alone takes 20 minutes. Try it first with `--size 16 1024 1024`, which reads 2.4 GB and took 45 seconds. The tool fits its steps to the memory that is free, 6 GB at least.

**With an NVIDIA card** the first line is `pip install "scrollrebuild[gpu] @ https://github.com/passhatk/scrollrebuild/archive/main.zip"`, and whole cross-sections come within reach: ten millimetres of PHerc. 842 took 7 to 8 minutes on an RTX A5000 with an earlier version of this code. A free Colab card made 64 x 1,024 x 1,024 voxels in 38 seconds. If the fast transform can't be loaded, PyTorch takes over, and `scrollrebuild check` says which one is in use. [Numbers](docs/checks.md).

**Made like the published volumes.** Add `--recipe published` and the block gets the organisers' newest recipe: their phase filter and their grey values. A model or a setting that was made for published volumes then finds what it knows.

**Where are the sheets?** One more line runs the organisers' public model for sheets on your block. It needs neither Python 3.14 nor a compiler. Without a graphics card start with a small block: the one in [From raw frames to sheets](docs/example_sheets.md) is done in five minutes. We tested it on PHerc. 172 at three places drawn by lot. At two of them the model draws the same sheets in our block as in the published volume. At the third, at the dark end of the scan, it misses most of them, so the mark that we had set beforehand, 0.90 for all three together, was missed (0.80, [numbers](docs/checks.md#the-organisers-sheet-model-on-a-rebuilt-block)).

```bash
pip install timm einops
scrollrebuild sheets PHerc1212.zarr
```

[![A slice of PHerc. 1212, plain on the left, on the right with the sheets that the model found](docs/PHerc1212_sheets.jpg)](docs/example_sheets.md)

**Follow each of them.** With VC3D, the organisers' program for tracing, on your computer, `scrollrebuild trace PHerc1212.zarr --vc3d FOLDER_OR_APPIMAGE` grows a patch along every sheet. [Six patches took seven seconds](docs/example_sheets.md#follow-each-sheet-through-the-block), and VC3D opens them. At eight places drawn by lot, one in each scroll, the whole way gave 81 patches in seven of them ([table and pictures](docs/example_sheets.md#on-all-eight-scrolls)).

## What will you do with it?

- **I only want to look.** Use the [viewer](https://passhatk.github.io/scrollrebuild/), or read [Look around in a scroll](docs/example_look.md).
- **I trace sheets.** [From raw frames to sheets](docs/example_sheets.md) goes from the frames to patches that you can open in VC3D, in ten minutes.
- **I train an ink model.** [A block of a scroll as zarr](docs/example_volume.md) shows size, scale, noise volumes and how to read it in Python.
- **I want to check your geometry.** [Test it yourself](docs/example_check.md) compares a piece with the organisers' volume of PHerc. 172, and the two scans of a scroll with each other.
- **I rebuild these scans with a program of my own.** [The geometry in numbers](docs/geometry.md) has what we measured in the raw frames, and a short function that says where a voxel lies in them.
- **I have another scan from the same beamline.** [Geometry of a new scan](docs/new_scan.md).

Found something, or something is wrong? [Open an issue](https://github.com/passhatk/scrollrebuild/issues/new/choose). "Copy link" in the viewer is the quickest way to show a place.

**One exception: if you think that you see letters, please don't post them.** Hidden text may only be published with the written approval of the [Vesuvius Challenge](https://scrollprize.org), so tell them first.

## How far to trust it

**Versions 0.1 and 0.2 put places near the rim up to 6 slices too high.** If you made something with them, read [what changed](CHANGELOG.md).

- **Against another program, on the scrolls themselves.** SuperOptimizer has made whole volumes of all eight with [recon](https://github.com/SuperOptimizer/recon), a program with its own geometry. We laid them on ours with one shift and one turn for each scroll. Whole slices lie 0.2 voxels off in height and 0.8 sideways (median of 5,242 patches of 4 x 4 mm in 38 slices, from the middle to the rim), and nine of ten patches lie within 0.7 and 1.8 ([table](docs/checks.md#against-another-program)). PHerc. 1212 was a blind test: recon's volume of it came out when our geometry was finished, and nothing was changed after we had seen it. In one point the two differ: six scrolls leaned a little in the upper part of the scan. A block from this tool takes that out and recon leaves it in, so near the rim there a place can lie up to 7 slices higher or lower ([by how much](docs/checks.md#the-same-place-in-both)). These are places that we had drawn by lot, seen by both:

  ![Eight places, one in each scroll, each rebuilt by this tool and by recon](docs/side_by_side.jpg)

  The comparison also showed us three faults, corrected in version 0.3. Rows of detector tiles lay up to a slice off against their neighbours ([the stage](docs/checks.md#how-far-the-rows-of-tiles-lie-apart)). The scroll itself had moved between the rows, once by 3.6 voxels, and recon measures the same moves to 0.03 voxels ([how far](docs/checks.md#how-the-scroll-moved-between-the-rows)). And near the rim, heights were up to 6 slices off and detail was smeared, because the usual calibration takes one angle where the frames show two ([the camera](docs/checks.md#the-camera-against-the-axis)). Single grains near the rims of five scrolls, cut along the scroll, before and after:

  ![The brightest grain at each of six places near the rim, with one angle and with the two measured ones](docs/grains_near_the_rim.jpg)
- **In the raw frames themselves, with nothing rebuilt.** We followed three dense grains, 15 to 20 mm from the axis, over the turn of their scrolls. Their height in the frames lies within 0.5 to 0.6 pixels of the calculated one (root mean square). With version 0.2 it was 1.0 to 1.6, in a wave over the turn ([picture and table](docs/geometry.md#does-it-hold-single-grains-in-the-raw-frames)).
- **Against the organisers' volume.** PHerc. 172 was scanned in the same way and has published volumes. For it we take the organisers' calibration as it is and lined up our frame with the newest volume, so this tests the calculation, not the geometry. At three places drawn by lot, a block from this tool lies 0.1 to 0.3, 0.2 to 0.4 and about 0.6 voxels off sideways, and within one slice in height. At the dark end of the scan, where its light fades, it is up to 1.3 voxels. With `--recipe published`, the piece that we show correlates with the published volume by 0.99 for detail of 8 voxels, 0.95 for 4.4 and 0.85 for 2.4, where 1 would be identical. With the default smoothing it is 0.98, 0.90 and 0.35. Outside of the dark end, the three places by lot reach 0.78 to 0.99 for 8 voxels and 0.61 to 0.96 for 4.4, and in it 0.57 to 0.74 and 0.47 to 0.63. [Tables and picture](docs/checks.md).
- **Without anything to compare with.** The scanner's stage swings a little while it turns. The tool uses the angle that was recorded for every frame, and in six places near the rims of five scrolls the picture is sharpest close to that (at 0.9 to 1.2 times the recorded swing) ([how we tested it](docs/checks.md#the-angle-of-every-view)).
- **Lower against upper part.** Six scrolls were scanned in two parts, and 8 mm of each are in both. Rebuilt from each part alone, ten of twelve pieces lie in the same slice, the other two one slice off, and none is more than 0.9 voxels off sideways. Half of them are near the rim ([table](docs/checks.md#lower-against-upper-part)).
- **Viewer and Python tool** give nearly the same window, although the viewer reads much less: it correlates with a full `block` by 0.999 at the place of the first picture and by 0.99 near the rim of PHerc. 802 ([by size of detail](docs/checks.md#the-three-ways-to-a-slice)).

And what to be careful with:

- 3,600 views are few for scrolls this thick. Far from the middle of the scan, fine detail turns into thin streaks. The published volumes of scans like these have them too.
- At both ends of every scan the light fades: the first 2.6 mm and the last 2.0 mm, counted from the lowest and the highest slice. Expect noise there, and places that can be a voxel or more off.
- Bright or dark circles around the middle come from the detector.
- Coordinates belong to this tool. If the organisers publish their own volumes, those will have their own. [What changed](CHANGELOG.md) says how far a new version moved them.

[How it works](docs/how_it_works.md) explains the calculation in five steps.

## Other programs for these scans

**You want a whole scroll?** SuperOptimizer's [recon](https://github.com/SuperOptimizer/recon) has made whole volumes of all eight since 28 December 2026, with a graphics card and some 400 GB of disk. They are in the [community uploads](https://dl.ash2txt.org/community-uploads/forrest/), with a first unrolling of PHerc. 842, and [this table](docs/checks.md#the-same-place-in-both) says where a place that you rebuild lies in them.

**The organisers' library** is [vc_tomography](https://github.com/ScrollPrize/villa/tree/main/foundation/vc_tomography). It is more general and will probably make the final volumes of these scrolls. Its calibration tool takes one angle where the frames of these scans show two ([numbers](docs/checks.md#the-camera-against-the-axis)). It reads scans of this kind from disk, and one scroll is 1.2 to 2.6 TB.

**What this repository adds:** any place of all eight scrolls within minutes, without a graphics card and without storing a scan, because it reads only the needed rows from the public bucket. The geometry of all eight, measured in the raw frames: how the camera stood against the axis, where every row of tiles was and the scroll with it, how the two parts of a scan join, and the angle of every frame ([in numbers](docs/geometry.md)). And the viewer.

## Data, licence, thanks

The raw frames are published by the Vesuvius Challenge under [CC BY-NC 4.0](https://creativecommons.org/licenses/by-nc/4.0/):

> Giorgio Angelotti, Stephen Parsons, Sean Johnson, Elian Rafael Dal Prà, Johannes Rudolph, Paul Tafforeau, Alessandro Mirone, Paul Henderson, Hendrik Schilling, Forrest McDonald, David Josey, Youssef Nader, C. Seth Parker, W. Brent Seales. Vesuvius Challenge - CT Scans of Herculaneum Papyri. Vesuvius Challenge.

Code and geometry files: MIT. The pictures in `docs/` and in the viewer are made with this tool from Vesuvius Challenge scans (rebuilt, smoothed, scaled down) and stay under CC BY-NC 4.0: name the source, no commercial use ([details](PICTURES.md)). The same holds for a volume that you make. Please send the command and not the volume to others: the Data Agreement of the Vesuvius Challenge asks for written approval before data is passed on, and anyone can make the same volume from the command.

The geometry rests on the organisers' own [calibration tool](https://github.com/ScrollPrize/villa/tree/main/foundation/vc_tomography), and the conventions for blending and damaged pixels follow it. The transform is [FINUFFT](https://finufft.readthedocs.io).
