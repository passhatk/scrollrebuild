# From raw X-ray frames to sheets

For someone who traces sheets, or wants to see how the windings of a scroll run.

```bash
pip install torch --index-url https://download.pytorch.org/whl/cpu      # with an NVIDIA card: pip install torch
pip install timm einops
scrollrebuild block PHerc1212 --at 13511 4500 4000 --size 192 320 320 --recipe published --out PHerc1212.zarr
scrollrebuild sheets PHerc1212.zarr
```

The first command makes a block from the raw frames, 1.5 x 2.5 x 2.5 mm. The second one runs the organisers' newest public model for sheets, [winding_surface_model_v3](https://huggingface.co/scrollprize/winding_surface_model_v3) of 18 December 2026, on it.

![A slice of PHerc. 1212, plain on the left, on the right with the sheets that the model found](PHerc1212_sheets.jpg)

**What you get.** `PHerc1212_sheets.zarr`, an OME-Zarr of the same shape in the same place: 0 to 255 for the chance that the surface of a sheet runs through a voxel. A tracer can follow it, or you can lay it over the block in napari. `PHerc1212_sheets.png` shows the middle slice, plain and with its sheets.

**Why a command for it?** The organisers' own runner, `infer_volume.py` in [villa](https://github.com/ScrollPrize/villa), also gives winding phases and surfaces ready for VC3D, and whoever has it running should use it. It needs Python 3.14 and parts that have to be compiled. This command only takes the network: it fetches ten source files from their repository at a fixed version and the weights (1.2 GB) once, checks both, and needs nothing but PyTorch, `timm` and `einops`.

**Can you trust it on a rebuilt block?** We haven't measured that yet. The organisers use their model on voxels of 9.6 µm, and a rebuilt block has 7.91 µm. So look at the picture first: do the lines follow the sheets that you see?

**How long it takes.** The model looks at cubes of 192 voxels, and on 4 cores each takes about a minute. This block has four, so the second command was done in five minutes, with the model's download (1.2 GB, only the first time). It needs 11 GB of memory. The first command reads 12 GB of raw frames. An NVIDIA card should be much faster, but we haven't run this on one yet. [Tell us](https://github.com/passhatk/scrollrebuild/issues/new/choose) how it went.

The model is the organisers' work, not ours. If you show results, name it.
