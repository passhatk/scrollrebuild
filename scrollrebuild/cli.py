"""scrollrebuild: Herculaneum scrolls from their raw X-ray frames.

  scrollrebuild list                                                the scrolls and how far their scans reach
  scrollrebuild look PHerc1212                                      a whole slice as a picture, no graphics card needed
  scrollrebuild look PHerc1212 --at 13511 4500 4000                 the same and an 8 mm window at full resolution
  scrollrebuild block PHerc1212 --at 13511 4500 4000 --out a.zarr   a volume (OME-Zarr), quicker with an NVIDIA card
  scrollrebuild sheets a.zarr                                       the sheets of papyrus in it, found by the organisers' public model
  scrollrebuild check                                               is this computer ready?
  (also: overview, several heights on one picture; compare, against a published volume)

Coordinates are z y x in voxels of 7.91 um, the same as in the volumes and on the page https://passhatk.github.io/scrollrebuild/"""
from __future__ import annotations

import argparse
import os
import sys
import time
from importlib import resources
from math import prod

from . import __version__

EIGHT = ("PHerc0115", "PHerc0802", "PHerc0803", "PHerc0804", "PHerc0842", "PHerc1212", "PHerc1455", "PHerc1542")
CREDIT = "Raw X-ray frames: Vesuvius Challenge, CC BY-NC 4.0. Rebuilt with scrollrebuild."


NO_TORCH = """A volume needs PyTorch. Without a graphics card:
  pip install torch --index-url https://download.pytorch.org/whl/cpu
With an NVIDIA card:
  pip install "scrollrebuild[gpu] @ https://github.com/passhatk/scrollrebuild/archive/main.zip"
A picture needs neither: scrollrebuild look"""


class Problem(Exception):
    """something that the user can put right; shown without a traceback"""


def scan_file(name: str) -> str:
    """path of a geometry file: a scroll's name in any spelling (PHerc1212, pherc1212, 1212), or a file"""
    if os.path.isfile(name):
        return name
    digits = "".join(c for c in name if c.isdigit()).zfill(4)
    found = sorted(p.name for p in (resources.files("scrollrebuild") / "scans").iterdir() if p.name.startswith(f"PHerc{digits}"))
    if not found:
        raise Problem(f"I have no geometry for '{name}'. The scrolls are {', '.join(EIGHT)}.\nFor another Diamond I12 scan see docs/new_scan.md.")
    return str(resources.files("scrollrebuild") / "scans" / found[0])


def load(name: str):
    from .geometry import Scan

    path = scan_file(name)
    scan = Scan.load(path)
    return os.path.basename(path).removesuffix(".json"), scan, scan.covered()


def inside(name: str, z0: int, z1: int, covered: tuple[int, int]) -> None:
    if z0 < covered[0] or z1 > covered[1] + 1:
        raise Problem(f"This scan of {name} reaches from z {covered[0]:,} to {covered[1]:,}, you asked for z {z0:,}" + (f" to {z1:,}." if z1 - z0 > 1 else "."))


def in_field(y0: int, y1: int, x0: int, x1: int) -> None:
    from .look import FIELD

    if min(y0, x0) < FIELD[0] or max(y1, x1) > FIELD[1]:
        raise Problem(f"y {y0:,} to {y1:,}, x {x0:,} to {x1:,} lies outside the scan: y and x go from 0 to 8,191.\nThe order is z y x.")


def voxel(text: str) -> int:
    """a coordinate, also as it is written on the page: 13,511"""
    return int(text.strip(",").replace(",", "").replace("_", ""))


voxel.__name__ = "whole number"          # argparse shows this name in its message


def target(out: str, picture: bool = True) -> str:
    """where a result goes.  Tried before anything is read, so that nobody waits for a picture that can't be saved"""
    if picture:
        ending = os.path.splitext(out)[1].lower()
        if not ending:
            out += ".png"
        elif ending not in (".png", ".jpg", ".jpeg", ".webp"):
            raise Problem(f"--out {out}: please name a picture, .png or .jpg")
    folder = os.path.dirname(os.path.abspath(out))
    try:
        os.makedirs(folder, exist_ok=True)
    except OSError as e:
        raise Problem(f"--out {out}: the folder can't be made ({e.strerror}).") from None
    if not os.access(folder, os.W_OK):
        raise Problem(f"--out {out}: I may not write into {folder}. Choose another place.")
    return out


def reach_bucket(scan) -> None:
    """one byte of the raw data, to say at once that a computer is offline"""
    from . import bucket

    bucket.read_range_into([None], scan.rows[0].tiles[0].key, 0, memoryview(bytearray(1)), tries=2, timeout=10)


# ------------------------------------------------------------------ commands
def cmd_list(a) -> None:
    print("scroll        first z    last z   height   scanned in")
    for name in EIGHT:
        _, scan, (low, high) = load(name)
        parts = 1 + any(r.shift != (0.0, 0.0) for r in scan.rows)
        print(f"{name}   {low:8,} {high:9,}   {(high - low) * 7.91e-3:3.0f} mm   {parts} part{'s' * (parts > 1)}")


def cmd_look(a) -> None:
    from .look import FIELD, Slice, ticker
    from .picture import sheet

    name, scan, covered = load(a.scroll)
    z, y, x = a.at or (a.z if a.z is not None else (covered[0] + covered[1]) // 2, None, None)
    inside(name, z, z + 1, covered)
    start = time.time()
    if a.at and not a.mm >= 0.5:
        raise Problem(f"--mm {a.mm:g}: the window has to be at least 0.5 mm wide.")
    out = target(a.out or f"{name}_z{z}" + (f"_y{y}_x{x}" if a.at else "") + (f"_{a.mm:g}mm" if a.at and a.mm != 8.1 else "") + (f"_every{a.every}" if a.every > 1 else "") + ".png")
    s = Slice(scan, z, threads=a.connections, progress=ticker, at=(y, x) if a.at else None)
    whole = (*FIELD, *FIELD)
    wanted = s.views_for(whole, max(a.every, 2))
    box = None
    if a.at:
        half = max(int(a.mm * 1000 / 7.91 / 2 + 0.5), 32)
        box = (y - half, y + half, x - half, x + half)
        in_field(*box)
        import numpy as np

        wanted = [np.union1d(p, q) for p, q in zip(wanted, s.views_for(box, a.every))]
    reach_bucket(scan)
    print(f"{name}, z {z:,}: reading raw X-ray views from the public bucket (nothing is stored)", file=sys.stderr)
    s.read(wanted)
    big = s.image(whole, 4)
    small = s.image(box) if box else None
    seconds = time.time() - start
    note = f"{CREDIT}  {s.views:,} views, {s.bytes / 1e6:,.0f} MB, {seconds:.0f} s."
    sheet(name, z, big, FIELD, 4, small, box, note).save(out)
    print(f"{out}   ({seconds:.0f} s)")
    if not a.at:
        print(f"Pick a spot with the grid in the picture, and see it at full resolution, for example\n  scrollrebuild look {name} --at {z} 4500 4000")


def cmd_overview(a) -> None:
    import numpy as np

    from .overview import overview, sheet

    name, scan, covered = load(a.scroll)
    heights = a.z or [int(z) for z in np.linspace(*covered, a.heights + 2)[1:-1]]
    for z in heights:
        inside(name, z, z + 1, covered)
    out = target(a.out or f"{name}_overview.png")
    reach_bucket(scan)
    print(f"{name}: {len(heights)} heights, about 230 MB and 20 seconds each", file=sys.stderr)
    sheet(overview(scan, heights, a.every, a.connections), heights, name, CREDIT).save(out)
    print(out)


def has_card() -> bool:
    """asks the driver and not CUDA itself, because the reading processes are forked later"""
    os.environ.setdefault("PYTORCH_NVML_BASED_CUDA_CHECK", "1")
    import torch

    return torch.cuda.is_available()


def free_memory() -> float | None:
    """gigabytes that this process may still take; None if the system doesn't say"""
    try:
        with open("/proc/meminfo") as f:
            free = next(int(line.split()[1]) * 1024 for line in f if line.startswith("MemAvailable"))
        for file in ("/sys/fs/cgroup/memory.max", "/sys/fs/cgroup/memory/memory.limit_in_bytes"):      # rented machines are containers with a limit of their own
            if os.path.exists(file):
                with open(file) as f:
                    limit = f.read().strip()
                if limit.isdigit():
                    free = min(free, int(int(limit) * 0.85))
        return free / 1e9
    except (OSError, StopIteration, ValueError):
        pass
    try:
        return os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE") * 0.6 / 1e9
    except (AttributeError, ValueError, OSError):
        return None


def in_memory(slices: int, card: bool, free: float | None, batch: int | None = None, buffers: int | None = None, beyond: int = 0, sights: int = 1, waiting: float = 0) -> tuple[int, int]:
    """slices per batch, and batches held at the same time, so that the raw rows fit into ``free`` gigabytes.  Larger batches read fewer rows twice.
    ``beyond``: rows that the phase filter needs on both sides of a batch; ``sights``: rows of tiles that are read at once for the
    same slices; ``waiting``: gigabytes per slice that waits for its second row"""
    parts = -(-slices // (batch or 128))
    held = buffers or (3 if card else 2)
    rest = 0.5 if card else 3.5 + 0.28 * beyond * sights     # without a card, the merged views and the pictures lie in the same memory
    size = lambda: batch or -(-slices // parts)
    need = lambda: (size() + 40 + 2 * beyond) * 2560 * 4 * 3750 * sights * min(held, parts) / 1e9 + rest + (0 if card else size() * waiting)
    if free:
        while need() > 0.75 * free and held > 1 and not buffers:
            held -= 1
        while need() > 0.75 * free and size() > 16 and not batch:
            parts += 1
        if need() > 0.95 * free:
            raise Problem(f"This needs {need():.1f} GB of memory, and {free:.1f} GB are free. " + ("Leave --batch and --buffers out, then the tool chooses them itself." if batch or buffers else "Close other programs, or try the notebook in Google Colab."))
    return size(), min(held, parts)


def recipe(a):
    """what --recipe and --sigma ask for"""
    from dataclasses import replace

    from .rebuild import RECIPES

    r = RECIPES[a.recipe]
    return r if a.sigma is None else replace(r, sigma=a.sigma)


def cmd_compare(a) -> None:
    from .compare import compare

    name, scan, _ = load(a.scroll)
    try:
        import torch  # noqa: F401
    except ImportError:
        raise Problem(NO_TORCH) from None
    if a.picture:
        a.picture = target(a.picture)
    reach_bucket(scan)
    compare(scan, tuple(a.box), a.volume, recipe(a), a.device, a.picture)


def cmd_block(a) -> None:
    name, scan, covered = load(a.scroll)
    if a.part != "whole":
        try:
            scan, covered = scan.alone(a.part)
        except ValueError:
            raise Problem(f"{name} was scanned in one part, so there is no {a.part} one.") from None
    if a.box:
        box = tuple(a.box)
    elif a.at:
        box = tuple(v for c, n in zip(a.at, a.size) for v in (c - n // 2, c - n // 2 + n))
    else:
        raise Problem("Say where: --at Z Y X (with --size Z Y X), or --box Z0 Z1 Y0 Y1 X0 X1.")
    if any(box[i + 1] <= box[i] for i in (0, 2, 4)):
        raise Problem(f"The box {box} is empty: the second number of each pair has to be larger than the first.")
    in_field(*box[2:])
    if a.at and not a.box:                          # a block that sticks out at the end of the scan is moved inside
        inside(name, a.at[0], a.at[0] + 1, covered)
        n = box[1] - box[0]
        low = min(max(box[0], covered[0] + 5), covered[1] - 5 - n)
        if low != box[0]:
            print(f"The scan ends here, so the block is moved by {low - box[0]:+,} slices.")
        box = (low, low + n, *box[2:])
    inside(name, box[0], box[1], covered)
    out = target(a.out, picture=False)
    try:
        card = a.device != "cpu" and has_card()
    except ImportError:
        raise Problem(NO_TORCH) from None
    from .rebuild import one_by_one, rebuild, to_compute

    chosen = recipe(a)
    voxels = (box[1] - box[0]) * (box[3] - box[2]) * (box[5] - box[4])
    minutes = voxels / 2**28 * 4
    if not card and voxels > 2**28 and not a.yes:
        raise Problem(f"No NVIDIA card found, and {voxels / 1e6:,.0f} million voxels take about {f'{minutes:.0f} minutes' if minutes < 90 else f'{minutes / 60:.0f} hours'} on 4 cores.\nTry --size 256 1024 1024 first (about four minutes on a fast line), or add --yes if you mean it.")
    if os.path.exists(out) and not a.yes:
        raise Problem(f"{out} exists already. Choose another --out, or add --yes to write into it.")
    slices, twice = to_compute(scan, box, chosen.sigma), a.rows == "all"
    alone = one_by_one(a.batch or min(slices, 128), box)
    batch, buffers = in_memory(slices, card, free_memory(), a.batch, a.buffers, chosen.beyond, 1 if alone or not twice else 2, (box[3] - box[2]) * (box[5] - box[4]) * 4e-9 * (alone and twice))
    reach_bucket(scan)
    print(f"{name}, z {box[0]:,}..{box[1]:,}, y {box[2]:,}..{box[3]:,}, x {box[4]:,}..{box[5]:,}, on {'the graphics card' if card else 'the processor'}")
    about = {"command": f"scrollrebuild block {name} --box {' '.join(map(str, box))} --recipe {a.recipe}" + ("" if a.sigma is None else f" --sigma {a.sigma:g}") + ("" if a.frames == "all" else f" --frames {a.frames}") + ("" if a.rows == "all" else f" --rows {a.rows}") + ("" if a.part == "whole" else f" --part {a.part}") + f" --out {name}.zarr",
             "version": __version__, "value": f"attenuation (1/cm) x {chosen.gain:g} + {chosen.air:g}, 0: not covered", "source": CREDIT}
    middle = rebuild(scan, box, out, chosen, batch, a.processes or (8 if card else 4), 16, a.slices_at_once, a.frames, a.rows, None if card else "cpu", buffers, about=about)
    from PIL import Image

    from .picture import to_grey

    preview = os.path.splitext(os.path.normpath(out))[0] + ".png"
    Image.fromarray(to_grey(middle.astype("f4"), chosen.air - 0.118 * chosen.gain, chosen.air + 0.542 * chosen.gain)).save(preview)
    print(f"Its middle slice is in {preview}.\nThe first voxel of {out} is z {box[0]}, y {box[2]}, x {box[4]} of the scroll. " + ("Open it with numpy.load." if out.endswith(".npy") else "Open it in napari (with napari-ome-zarr) or in VC3D."))


def cmd_sheets(a) -> None:
    if not os.path.exists(a.volume):
        raise Problem(f"There is no {a.volume} here. Make a block first: scrollrebuild block PHerc1212 --at 13511 4500 4000 --out a.zarr")
    stem = os.path.splitext(os.path.normpath(a.volume))[0]
    out = target(a.out or stem + "_sheets.zarr", picture=False)
    if os.path.exists(out) and not a.yes:
        raise Problem(f"{out} exists already. Choose another --out, or add --yes to write into it.")
    try:
        import einops  # noqa: F401
        import timm  # noqa: F401
        import torch
    except ImportError as e:
        raise Problem(f"The model needs {e.name}: pip install torch timm einops") from None
    from . import sheets

    try:
        volume = sheets.Volume(a.volume)
    except (OSError, ValueError, KeyError) as e:
        raise Problem(f"{a.volume} can't be read as a block: {e}") from None
    device = a.device or ("cuda" if torch.cuda.is_available() else "cpu")
    count = prod(len(sheets.cubes(n)[0]) for n in volume.shape)
    if device == "cpu" and count > 16 and not a.yes:
        raise Problem(f"No NVIDIA card found. This block needs {count} cubes of one to two minutes each on 4 cores. Try a smaller one first (128 x 320 x 320 voxels are 4 cubes), or add --yes if you mean it.")
    print(f"{a.volume}: {' x '.join(f'{n:,}' for n in volume.shape)} voxels, {count} cube{'s' * (count > 1)}, on {'the graphics card' if device != 'cpu' else 'the processor'}", file=sys.stderr)
    middle, grey, chance = sheets.sheets(volume, out, device, log=lambda text: print(text, file=sys.stderr, flush=True))
    preview = os.path.splitext(os.path.normpath(out))[0] + ".png"
    sheets.picture(grey, chance).save(preview)
    print(f"{out}: 0 to 255 for the chance that a sheet runs through a voxel, in the same place as the block.\nSlice {middle} with its sheets is in {preview}.")


def cmd_check(a) -> None:
    from .check import run

    sys.exit(0 if run(a.quick) else 1)


def joined(argv: list[str]) -> list[str]:
    """PHerc. 1212 is one name, also with the space that it has on the page"""
    out: list[str] = []
    for word in argv:
        if out and out[-1].lower() in ("pherc", "pherc.") and word.isdigit():
            out[-1] = "PHerc" + word
        else:
            out.append(word)
    return out


def with_recipe(q) -> None:
    q.add_argument("--recipe", choices=("smooth", "published"), default="smooth", help="published: phase filter and grey values of the organisers' newest PHerc0172 volume, for models that were trained on such volumes")
    q.add_argument("--sigma", type=float, help="Gaussian smoothing in voxels (smooth: 1.2, about as smooth as the older published PHerc0172 volume; published: 0)")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="scrollrebuild", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="command", metavar="COMMAND")
    q = sub.add_parser("list", help="the scrolls and how far their scans reach")
    q.set_defaults(run=cmd_list)
    q = sub.add_parser("look", help="a slice as a picture, no graphics card needed")
    q.add_argument("scroll", help="PHerc1212, or just 1212")
    q.add_argument("--at", nargs=3, type=voxel, metavar=("Z", "Y", "X"), help="middle of a window that is shown at full resolution beside the slice")
    q.add_argument("--z", type=voxel, help="height of the slice (default: the middle of the scan)")
    q.add_argument("--mm", type=float, default=8.1, help="width of the window (default 8.1 mm = 1,024 voxels)")
    q.add_argument("--every", type=int, default=1, choices=(1, 2, 4), help="2 or 4 read fewer views: faster and noisier")
    q.add_argument("--connections", type=int, default=32)
    q.add_argument("--out", help="picture (.png or .jpg)")
    q.set_defaults(run=cmd_look)
    q = sub.add_parser("overview", help="a few heights of a scroll on one picture, with a grid of coordinates")
    q.add_argument("scroll")
    q.add_argument("--heights", type=int, default=6, help="number of heights, evenly spaced over the scan")
    q.add_argument("--z", type=voxel, nargs="+", help="these slices instead")
    q.add_argument("--every", type=int, default=2, choices=(1, 2, 4))
    q.add_argument("--connections", type=int, default=32)
    q.add_argument("--out", help="picture (.png or .jpg)")
    q.set_defaults(run=cmd_overview)
    q = sub.add_parser("block", help="a volume as OME-Zarr, on an NVIDIA card or the processor")
    q.add_argument("scroll")
    q.add_argument("--at", nargs=3, type=voxel, metavar=("Z", "Y", "X"), help="middle of the block")
    q.add_argument("--size", nargs=3, type=voxel, default=(256, 1024, 1024), metavar=("Z", "Y", "X"), help="voxels (default 256 1024 1024 = 2 x 8 x 8 mm)")
    q.add_argument("--box", nargs=6, type=voxel, metavar=("Z0", "Z1", "Y0", "Y1", "X0", "X1"), help="instead of --at and --size")
    q.add_argument("--out", required=True, help="NAME.zarr (OME-Zarr with pyramid) or NAME.npy")
    with_recipe(q)
    q.add_argument("--frames", choices=("all", "even", "odd"), default="all", help="even and odd give two independent volumes, for noise estimates")
    q.add_argument("--rows", choices=("all", "best"), default="all", help="where two rows of detector tiles saw a slice: all averages them, best reads only the brighter one, which is faster and noisier")
    q.add_argument("--part", choices=("whole", "lower", "upper"), default="whole", help="six scrolls were scanned in two parts: use only one of them. About 8 mm, z 11,320 to 12,385, are in both, twice the same papyrus with independent noise")
    q.add_argument("--batch", type=int, help="slices per batch (less memory with fewer)")
    q.add_argument("--buffers", type=int, help="batches held in memory (1 needs least)")
    q.add_argument("--processes", type=int, help="reading processes")
    q.add_argument("--slices-at-once", type=int, default=4, help="lower it if the card runs out of memory")
    q.add_argument("--device", help="cpu, to leave the card alone")
    q.add_argument("--yes", action="store_true", help="don't ask whether it is too large or exists already")
    q.set_defaults(run=cmd_block)
    q = sub.add_parser("sheets", help="the sheets in a block, found by the organisers' public model (fetched once, 1.2 GB)")
    q.add_argument("volume", help="NAME.zarr or NAME.npy, made with block")
    q.add_argument("--out", help="NAME_sheets.zarr")
    q.add_argument("--device", help="cpu, cuda, cuda:1")
    q.add_argument("--yes", action="store_true", help="don't ask whether it is too large or exists already")
    q.set_defaults(run=cmd_sheets)
    q = sub.add_parser("compare", help="a small piece against a published volume, or the two parts of a scroll against each other")
    q.add_argument("scroll")
    q.add_argument("--box", nargs=6, type=voxel, required=True, metavar=("Z0", "Z1", "Y0", "Y1", "X0", "X1"))
    q.add_argument("--volume", help="folder of a published zarr in the bucket; left out: lower against upper part of a scroll that was scanned in two parts")
    with_recipe(q)
    q.add_argument("--picture", help="also save the two pieces side by side")
    q.add_argument("--device")
    q.set_defaults(run=cmd_compare)
    q = sub.add_parser("check", help="is this computer ready? tests network, libraries and graphics card")
    q.add_argument("--quick", action="store_true", help="only the libraries")
    q.set_defaults(run=cmd_check)
    return p


def main(argv: list[str] | None = None) -> None:
    p = parser()
    a = p.parse_args(joined(sys.argv[1:] if argv is None else argv))
    if not a.command:
        p.print_help()
        return
    try:
        a.run(a)
    except Problem as e:
        sys.exit(f"\n{e}")
    except KeyboardInterrupt:
        sys.exit("\nstopped")
    except OSError as e:
        text = str(e)
        if "HTTP 404" in text or "HTTP 403" in text:
            sys.exit(f"\nThe public bucket doesn't give this file any more: {text}\nPlease open an issue, the organisers may have moved the raw frames.")
        if "HTTP" in text or "resolve" in text or "ssl" in text.lower() or "timed out" in text or "connect" in text.lower() or "getaddrinfo" in text:
            sys.exit(f"\nThe public bucket can't be reached: {text}\nIs this computer online, and may it open https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com ?")
        raise


if __name__ == "__main__":
    main()
