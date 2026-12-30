"""Sheets in a rebuilt volume, found by the organisers' public model (scrollprize/winding_surface_model_v3).

The code around that model needs Python 3.14 and parts that have to be compiled.  The network itself is plain PyTorch: ten files of the organisers'
repository (ScrollPrize/villa).  Six of them are under its MIT licence, backbone.py, dinov2_eva.py and patch_encode_decode.py under Apache 2.0, and
rope.py under the DINOv3 licence (dinovol/THIRD_PARTY_NOTICES.md there).  They and the weights (1.2 GB) are fetched once, from the organisers' own
places, at a fixed version, and checked before they are used.  Nothing of them is part of this repository."""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import time
import urllib.request

import numpy as np

COMMIT = "ecd2c46e6d4c97efb8f18b3b1e0af4cb5f66e3ce"
CODE = {      # file: (folder in the organisers' repository, sha256)
    "dinovol_2/model/backbone.py": ("dinovol", "687a2f2a896f2197553d5d8d7a3fc02fae0bc478e1686a05671e0351f09a23cf"),
    "dinovol_2/model/dinov2_eva.py": ("dinovol", "a62788058db741a9a3a6500711f3af121263bf915c46c3c9b25b18b7e3a28685"),
    "dinovol_2/model/patch_encode_decode.py": ("dinovol", "ba929f2bc8ed279d03a9c4824a12637e2b580dde65698ab0331de9de13cc673f"),
    "dinovol_2/model/rope.py": ("dinovol", "c76894d9c82f3a0df3f786f7e2f0bf0e68d4f609ca92bc77395ebaa0295d34f2"),
    "dinovol_2/ops/channel_norm.py": ("dinovol", "c051a9fb096d31ff5ff904697eb5812e55299198d5b9cb35c5666d2163f37022"),
    "dinovol_2/ops/point_embeddings.py": ("dinovol", "87dbf39d36e4d8c03a2e307a4228739d6841aacc6c7a488d26454669ce6f2cd6"),
    "dinovol_2/training/checkpoint.py": ("dinovol", "9d24d9068cdce03cd8829d1a3fe46895da74388c0c59f9d63788b4a3ab80f1a8"),
    "vesuvius/neural_tracing/winding_models/triton_kernels.py": ("vesuvius/src", "aa348b41addad5d6ae505dfff3a6fbe24fdb860c584a5b04a2efde677e427fd0"),
    "vesuvius/neural_tracing/winding_models/atlas_surface/model.py": ("vesuvius/src", "ba573346c0f2efec2fe79ea2110859c897aba77b070c52eb706629d7d5971bcd"),
    "vesuvius/neural_tracing/winding_models/atlas_winding/atlas_mini_h.py": ("vesuvius/src", "2c049159e348026ebf927bcaa65b24172629b1388a70d80e70018dd982d82b2c"),
}
WEIGHTS = "https://huggingface.co/scrollprize/winding_surface_model_v3/resolve/c465422ef757649cbe3e4c9e0c98316129453e71/winding_surface_model_v3.pt"
WEIGHTS_SIZE, WEIGHTS_SHA = 1180923329, "f4a8747c12cf499ead3cb25ece58ee812b20f88eb102768046b8b601c720e0d9"

NORMALIZE = '''"""Stands in for the organisers' compiled vc_reader.transforms: the one operation that the network asks for."""
import torch


class Normalize:
    def __init__(self, mode="zscore", nonzero=False, masked=False, eps=1e-6, **_):
        if mode != "zscore" or masked:
            raise NotImplementedError(mode)
        self.nonzero, self.eps = nonzero, eps

    def batch(self, x):
        x = x.float()
        use = (x != 0).float() if self.nonzero else torch.ones_like(x)
        axes = tuple(range(1, x.ndim))
        count = use.sum(axes, keepdim=True).clamp_min(1)
        mean = (x * use).sum(axes, keepdim=True) / count
        spread = (((x - mean) ** 2 * use).sum(axes, keepdim=True) / count).sqrt().clamp_min(self.eps)
        return (x - mean) / spread * use
'''

CUBE, MARGIN = 192, 32              # the model sees cubes of 192 voxels; what lies closer than 32 to a side is taken from the neighbouring cube


def cache_folder() -> str:
    base = os.environ.get("SCROLLREBUILD_CACHE") or os.path.join(os.environ.get("XDG_CACHE_HOME") or os.path.join(os.path.expanduser("~"), ".cache"), "scrollrebuild")
    os.makedirs(base, exist_ok=True)
    return base


def sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(1 << 24):
            h.update(block)
    return h.hexdigest()


def fetch_code(folder: str) -> str:
    """the organisers' ten files and the packages around them -> folder to import from"""
    root = os.path.join(folder, f"villa-{COMMIT[:12]}")
    for name, (place, wanted) in CODE.items():
        file = os.path.join(root, name)
        if not os.path.exists(file) or sha256(file) != wanted:
            os.makedirs(os.path.dirname(file), exist_ok=True)
            with urllib.request.urlopen(f"https://raw.githubusercontent.com/ScrollPrize/villa/{COMMIT}/{place}/{name}", timeout=60) as r, open(file, "wb") as f:
                f.write(r.read())
            if sha256(file) != wanted:
                os.remove(file)
                raise OSError(f"{name} did not arrive as expected (checksum). Please try again.")
        parent = os.path.dirname(name)
        while parent:                       # plain packages: the organisers' own ones import much more than the network needs
            open(os.path.join(root, parent, "__init__.py"), "a").close()
            parent = os.path.dirname(parent)
    os.makedirs(os.path.join(root, "vc_reader"), exist_ok=True)
    open(os.path.join(root, "vc_reader", "__init__.py"), "a").close()
    with open(os.path.join(root, "vc_reader", "transforms.py"), "w") as f:
        f.write(NORMALIZE)
    return root


def fetch_weights(folder: str) -> str:
    """1.2 GB, once; a download that broke off goes on where it stopped"""
    file, part = os.path.join(folder, "winding_surface_model_v3.pt"), os.path.join(folder, "winding_surface_model_v3.part")
    if os.path.exists(file) and os.path.getsize(file) == WEIGHTS_SIZE:
        return file
    have = os.path.getsize(part) if os.path.exists(part) else 0
    if have < WEIGHTS_SIZE:
        print(f"fetching the organisers' model, {WEIGHTS_SIZE / 1e9:.1f} GB, once: {file}", file=sys.stderr)
        request = urllib.request.Request(WEIGHTS, headers={"Range": f"bytes={have}-"} if have else {})
        with urllib.request.urlopen(request, timeout=60) as r, open(part, "ab" if have and r.status == 206 else "wb") as f:
            done, shown = f.tell(), time.time()
            while block := r.read(1 << 22):
                f.write(block)
                done += len(block)
                if time.time() - shown > 5:
                    shown = time.time()
                    print(f"  {done / WEIGHTS_SIZE:4.0%}", file=sys.stderr)
    if sha256(part) != WEIGHTS_SHA:
        os.remove(part)
        raise OSError("The model did not arrive as expected (checksum). Please try again.")
    os.replace(part, file)
    return file


def load(device: str):
    import torch

    folder = cache_folder()
    root, weights = fetch_code(folder), fetch_weights(folder)
    sys.path.insert(0, root)
    from dinovol_2.ops import channel_norm
    from vesuvius.neural_tracing.winding_models.atlas_surface.model import AtlasV9Model

    whole = channel_norm.reference

    def in_layers(x, weight, bias, eps, residual=None, relu=False):      # the same sums, 24 slices at a time: a third of the memory
        if x.ndim != 5 or x.numel() < 2e7 or torch.is_grad_enabled():
            return whole(x, weight, bias, eps, residual, relu)
        out = torch.empty_like(x)
        for a in range(0, x.shape[2], 24):
            s = slice(a, a + 24)
            out[:, :, s] = whole(x[:, :, s], weight, bias, eps, None if residual is None else residual[:, :, s], relu)
        return out

    channel_norm.reference = in_layers
    saved = torch.load(weights, map_location="cpu", weights_only=True, mmap=True)
    c = saved["cfg"]
    net = AtlasV9Model(init_backbone="none", pooled_phasor_grid=int(c["pooled_phasor_grid"]), pooled_phasor_max_turns=float(c["pooled_phasor_max_turns"]),
                       vit_attention_mode=str(c["vit_attention_mode"]), decoder_96_only=bool(c["decoder_96_only"]), ct_norm=str(c["ct_norm"]))
    net.load_state_dict({k.replace("_orig_mod.", "").replace("module.", ""): v for k, v in saved["ema_model"].items()}, strict=True)
    return net.eval().to(device)


class Volume:
    """a block on disk: an OME-Zarr of this tool (or any zarr v2 folder with one-byte voxels), or a .npy file.  ``air``: its grey value, where the file says it"""

    def __init__(self, path: str):
        self.array, self.origin, self.air = None, [0, 0, 0], None
        if path.endswith(".npy"):
            self.array = np.load(path, mmap_mode="r")
            self.shape, kind = self.array.shape, self.array.dtype
        else:
            import numcodecs

            self.folder = path if os.path.exists(os.path.join(path, ".zarray")) else os.path.join(path, "0")
            with open(os.path.join(self.folder, ".zarray")) as f:
                meta = json.load(f)
            self.shape, self.chunks, kind = tuple(meta["shape"]), meta["chunks"], np.dtype(meta["dtype"])
            self.codec, self.dot = numcodecs.get_codec(meta["compressor"]) if meta["compressor"] else None, meta.get("dimension_separator", ".")
            about = os.path.join(path, ".zattrs")
            if os.path.exists(about):
                with open(about) as f:
                    about = json.load(f)
                self.origin = about.get("voxel_origin_zyx", self.origin)
                scale = re.match(r"attenuation \(1/cm\) x [\d.]+ \+ ([\d.]+)", about.get("scrollrebuild", {}).get("value", ""))
                self.air = float(scale[1]) if scale else None
        if len(self.shape) != 3 or kind != np.uint8:
            raise ValueError(f"{path} holds {kind} with shape {self.shape}; a block with three axes and uint8 is needed")

    def box(self, z0: int, z1: int, y0: int, y1: int, x0: int, x1: int) -> np.ndarray:
        """voxels, with 0 where the block ends"""
        out = np.zeros((z1 - z0, y1 - y0, x1 - x0), "u1")
        low, high = np.array([z0, y0, x0]), np.minimum([z1, y1, x1], self.shape)
        if self.array is not None:
            piece = self.array[z0:high[0], y0:high[1], x0:high[2]]
            out[tuple(slice(0, n) for n in piece.shape)] = piece
            return out
        first, last = low // self.chunks, (high - 1) // self.chunks
        for index in np.ndindex(*(last - first + 1)):
            index = np.array(index) + first
            file = os.path.join(self.folder, self.dot.join(map(str, index)))
            if not os.path.exists(file):
                continue
            with open(file, "rb") as f:
                data = f.read()
            chunk = np.frombuffer(self.codec.decode(data) if self.codec else data, "u1").reshape(self.chunks)
            start = index * self.chunks
            a, b = np.maximum(low, start), np.minimum(high, start + self.chunks)
            out[tuple(slice(p, q) for p, q in zip(a - low, b - low))] = chunk[tuple(slice(p, q) for p, q in zip(a - start, b - start))]
        return out


def cubes(n: int) -> tuple[list[int], list[int]]:
    """along one axis of ``n`` voxels: where the cubes begin, and the borders between the parts that each of them gives"""
    if n <= CUBE:
        return [0], [0, n]
    count = -(-(n - 2 * MARGIN) // (CUBE - 2 * MARGIN))
    begin = [round(k * (n - CUBE) / (count - 1)) for k in range(count)]
    return begin, [0, *((a + CUBE + b) // 2 for a, b in zip(begin, begin[1:])), n]


def precision(device: str):
    """the model was made in bfloat16; where a processor or card only imitates that, float32 is quicker"""
    import torch

    if device.startswith("cuda"):
        return torch.bfloat16 if torch.cuda.get_device_capability(device)[0] >= 8 else torch.float32
    return torch.bfloat16 if any(getattr(torch.cpu, f"_is_{name}_supported", bool)() for name in ("amx_tile", "avx512_bf16")) else torch.float32


def sheets(volume: Volume, out: str, device: str, net=None, log=print) -> tuple[int, np.ndarray, np.ndarray]:
    """writes ``out``, 0 to 255 for the chance that a sheet runs through a voxel -> (a middle slice's number, the slice, its sheets)"""
    import torch

    from .rebuild import VOXEL_UM
    from .store import OmeZarr

    net = net or load(device)
    kind = precision(device)
    shape = volume.shape
    store = OmeZarr(out, shape, VOXEL_UM, tuple(volume.origin), about={"model": WEIGHTS, "value": "255 x the chance that a sheet runs through the voxel"})
    (zs, zb), (ys, yb), (xs, xb) = map(cubes, shape)
    total, n, start, shown = len(zs) * len(ys) * len(xs), 0, time.time(), None
    middle = shape[0] // 2
    for i, z in enumerate(zs):
        layer = np.zeros((zb[i + 1] - zb[i], *shape[1:]), "u1")
        for j, y in enumerate(ys):
            for k, x in enumerate(xs):
                cube = volume.box(z, z + CUBE, y, y + CUBE, x, x + CUBE)
                keep = slice(zb[i] - z, zb[i + 1] - z), slice(yb[j] - y, yb[j + 1] - y), slice(xb[k] - x, xb[k + 1] - x)
                n += 1
                if not cube[keep].any():
                    continue
                with torch.inference_mode(), torch.autocast(device.split(":")[0], dtype=kind, enabled=kind != torch.float32):
                    band = net(torch.from_numpy(cube[None, None]).to(device))["band"]
                chance = (band.float().sigmoid()[0, 0] * 255).round().to(torch.uint8).cpu().numpy()[keep]
                layer[:, yb[j]:yb[j + 1], xb[k]:xb[k + 1]] = chance * (cube[keep] > 0)
                each = (time.time() - start) / n
                log(f"  cube {n} of {total}, {each:.0f} s each" + (f", about {each * (total - n) / 60:.0f} minutes left" if n < total else ""))
        for d, image in enumerate(layer):
            store.put(zb[i] + d, image)
        if zb[i] <= middle < zb[i + 1]:
            shown = layer[middle - zb[i]].copy()
    store.finish()
    return middle, volume.box(middle, middle + 1, 0, shape[1], 0, shape[2])[0], shown


def picture(grey: np.ndarray, chance: np.ndarray, gap: int = 12):
    """the slice, and beside it the same slice with its sheets in colour"""
    from PIL import Image

    low, high = np.percentile(grey[grey > 0], (0.5, 99.5)) if grey.any() else (0, 255)
    plain = ((grey.astype("f4") - low) * (255 / max(high - low, 1))).clip(0, 255)
    share = np.clip((chance.astype("f4") - 64) / 128, 0, 1)[..., None] * 0.85
    drawn = plain[..., None] * (1 - share) + np.array([255, 122, 24], "f4") * share
    line = np.full((grey.shape[0], gap, 3), 255, "f4")
    return Image.fromarray(np.hstack([np.repeat(plain[..., None], 3, -1), line, drawn]).astype("u1"))
