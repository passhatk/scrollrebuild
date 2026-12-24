"""Where slices go: an OME-Zarr volume (default), or one .npy file."""
from __future__ import annotations

import json
import os
import threading
from concurrent.futures import ThreadPoolExecutor

import numpy as np

CHUNK = 128


def _codec():
    from numcodecs import Blosc

    return Blosc(cname="zstd", clevel=3, shuffle=Blosc.BITSHUFFLE)


class OmeZarr:
    """uint8 OME-Zarr (zarr v2, chunks of 128) with a pyramid.  Slices arrive in rising order; a chunk layer is written when it is complete.
    Chunks without anything above ``floor`` are left out and read back as 0.  ``about`` is kept in .zattrs: how the volume was made."""

    def __init__(self, path: str, shape: tuple[int, int, int], voxel_um: float, origin: tuple[int, int, int], levels: int = 5, floor: int = 0, threads: int = 8, about: dict | None = None):
        self.path, self.shape, self.levels, self.floor = path, shape, levels, floor
        self.shapes = [tuple(-(-s // 2**k) for s in shape) for k in range(levels)]
        self.codec, self.pool = _codec(), ThreadPoolExecutor(threads)
        self._layer: dict[int, np.ndarray] = {}
        self._count: dict[int, int] = {}
        self._lock = threading.Lock()
        os.makedirs(path, exist_ok=True)
        self._json(".zgroup", {"zarr_format": 2})
        axes = [{"name": a, "type": "space", "unit": "micrometer"} for a in "zyx"]
        datasets = []
        for k in range(levels):
            scale = [voxel_um * 2**k] * 3
            shift = [o * voxel_um + (scale[0] - voxel_um) / 2 for o in origin]
            datasets.append({"path": str(k), "coordinateTransformations": [{"type": "scale", "scale": scale}, {"type": "translation", "translation": shift}]})
            meta = dict(zarr_format=2, shape=self.shapes[k], chunks=[CHUNK] * 3, dtype="|u1", order="C", fill_value=0, filters=None, dimension_separator="/", compressor=self.codec.get_config())
            self._json(f"{k}/.zarray", meta)
        name = os.path.basename(os.path.normpath(path)).removesuffix(".zarr")
        self._json("meta.json", dict(type="vol", format="zarr", uuid=name, name=name, width=shape[2], height=shape[1], slices=shape[0], voxelsize=voxel_um, min=0, max=255))      # for VC3D
        self._json(".zattrs", {"multiscales": [{"version": "0.4", "name": os.path.basename(path), "axes": axes, "datasets": datasets}], "voxel_origin_zyx": list(origin), **({"scrollrebuild": about} if about else {})})

    def _json(self, name: str, value) -> None:
        file = os.path.join(self.path, name)
        os.makedirs(os.path.dirname(file), exist_ok=True)
        with open(file, "w") as f:
            json.dump(value, f, indent=1)

    def put(self, z: int, image: np.ndarray) -> None:
        layer = z // CHUNK
        with self._lock:
            if layer not in self._layer:
                self._layer[layer] = np.zeros((min(CHUNK, self.shape[0] - layer * CHUNK), *self.shape[1:]), "u1")
                self._count[layer] = 0
        self._layer[layer][z % CHUNK] = image
        with self._lock:
            self._count[layer] += 1
            full = self._count[layer] == len(self._layer[layer])
            block = self._layer.pop(layer) if full else None
        if full:
            self._write_layer(0, layer, block)

    def _write_layer(self, level: int, layer: int, block: np.ndarray) -> None:
        def one(yx):
            y, x = yx
            piece = block[:, y * CHUNK:(y + 1) * CHUNK, x * CHUNK:(x + 1) * CHUNK]
            if piece.max() <= self.floor:
                return
            full = np.zeros((CHUNK,) * 3, "u1")
            full[tuple(slice(0, n) for n in piece.shape)] = piece
            folder = os.path.join(self.path, str(level), str(layer), str(y))
            os.makedirs(folder, exist_ok=True)
            with open(os.path.join(folder, str(x)), "wb") as f:
                f.write(self.codec.encode(full))

        cells = [(y, x) for y in range(-(-block.shape[1] // CHUNK)) for x in range(-(-block.shape[2] // CHUNK))]
        list(self.pool.map(one, cells))

    def _read_layer(self, level: int, layer: int) -> np.ndarray:
        D, H, W = self.shapes[level]
        out = np.zeros((min(CHUNK, D - layer * CHUNK), H, W), "u1")

        def one(yx):
            y, x = yx
            file = os.path.join(self.path, str(level), str(layer), str(y), str(x))
            if os.path.exists(file):
                with open(file, "rb") as f:
                    c = np.frombuffer(self.codec.decode(f.read()), "u1").reshape((CHUNK,) * 3)
                part = out[:, y * CHUNK:(y + 1) * CHUNK, x * CHUNK:(x + 1) * CHUNK]
                part[:] = c[tuple(slice(0, n) for n in part.shape)]

        list(self.pool.map(one, [(y, x) for y in range(-(-H // CHUNK)) for x in range(-(-W // CHUNK))]))
        return out

    def finish(self) -> None:
        """writes what is left and builds the pyramid by averaging 2 x 2 x 2 voxels"""
        for layer in sorted(self._layer):
            self._write_layer(0, layer, self._layer.pop(layer))
        for level in range(1, self.levels):
            for layer in range(-(-self.shapes[level][0] // CHUNK)):
                parts = [self._read_layer(level - 1, k) for k in (2 * layer, 2 * layer + 1) if k * CHUNK < self.shapes[level - 1][0]]
                fine = np.concatenate(parts)
                fine = np.pad(fine, [(0, n % 2) for n in fine.shape], mode="edge")
                half = fine.reshape(fine.shape[0] // 2, 2, fine.shape[1] // 2, 2, fine.shape[2] // 2, 2)
                self._write_layer(level, layer, half.mean((1, 3, 5), dtype="f4").round().astype("u1"))


class Npy:
    """one plain array on disk"""

    def __init__(self, path: str, shape: tuple[int, int, int], dtype=np.uint8):
        self.array = np.lib.format.open_memmap(path, "r+" if os.path.exists(path) else "w+", dtype, None if os.path.exists(path) else shape)
        if self.array.shape != tuple(shape):
            raise ValueError(f"{path} exists with shape {self.array.shape}, wanted {shape}")

    def put(self, z: int, image: np.ndarray) -> None:
        self.array[z] = image

    def finish(self) -> None:
        self.array.flush()
