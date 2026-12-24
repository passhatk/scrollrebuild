"""Is this computer ready?  Tries network, libraries and graphics card for real, and says what to do where something is missing."""
from __future__ import annotations

import importlib
import platform
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from importlib import metadata

import numpy as np

CPU_TORCH = "pip install torch --index-url https://download.pytorch.org/whl/cpu"
GPU_EXTRA = 'pip install "scrollrebuild[gpu] @ https://github.com/passhatk/scrollrebuild/archive/main.zip"'


def _say(good: bool | None, text: str) -> None:
    print({True: "  ok    ", False: "  NO    ", None: "  -     "}[good] + text, flush=True)


def libraries() -> bool:
    fine = True
    for name, needed in (("numpy", True), ("scipy", True), ("finufft", True), ("numcodecs", True), ("PIL", True), ("torch", False), ("cufinufft", False)):
        package = {"PIL": "pillow"}.get(name, name)
        try:
            if name == "cufinufft":
                metadata.version(package)        # whether it can be loaded is tried with the card
            else:
                importlib.import_module(name)
            _say(True, f"{package} {metadata.version(package)}")
        except Exception as e:
            fine &= not needed
            _say(False if needed else None, f"{package}: {type(e).__name__}" + ("" if needed else " (only volumes need it)"))
    return fine


def network(seconds: float = 4.0, connections: int = 32) -> float:
    """reads raw rows for a few seconds and gives megabytes per second, without the first second in which the connections are opened"""
    from . import bucket
    from .cli import load
    from .geometry import COLS, FIRST_FRAME, FRAME_STRIDE

    _, scan, _ = load("PHerc1212")
    key, size = scan.rows[4].tiles[0].key, 13 * COLS * 2
    start, got = time.time(), []

    def one(n: int) -> None:
        box = [None]
        for i in range(n, 3800, connections):
            if time.time() - start > seconds:
                return
            piece = bytearray(size)
            bucket.read_range_into(box, key, FIRST_FRAME + i * FRAME_STRIDE + 900 * COLS * 2, memoryview(piece), tries=3)
            got.append(time.time() - start)

    with ThreadPoolExecutor(connections) as pool:
        list(pool.map(one, range(connections)))
    end = max(got, default=0)
    return size * sum(t > 1 for t in got) / 1e6 / (end - 1) if end > 1.5 else size * len(got) / 1e6 / (time.time() - start)


def card() -> str | None:
    """one real transform on the graphics card against the same on the processor -> None if all is well, otherwise the remedy"""
    try:
        import torch
    except ImportError:
        _say(None, "PyTorch is not installed, and volumes need it")
        return f"without a graphics card:  {CPU_TORCH}\n  with an NVIDIA card:      {GPU_EXTRA}"
    if not torch.cuda.is_available():
        _say(None, f"graphics card: PyTorch {torch.__version__} sees none, so the processor computes the volumes: 256 x 1024 x 1024 voxels in three to four minutes on 4 cores and a fast line")
        _say(None, "is there an NVIDIA card in this computer? Then this PyTorch was built without CUDA (choose yours on https://pytorch.org/get-started/locally/), or the driver is too old for it (nvidia-smi shows it)")
        return None
    from . import nufft

    name, memory = torch.cuda.get_device_name(0), torch.cuda.get_device_properties(0).total_memory / 1e9
    why = nufft.cufinufft_trouble()
    rng, n, shape = np.random.default_rng(0), 300_000, (512, 512)
    angle, radius = rng.random(n) * 2 * np.pi, rng.random(n) * np.pi
    points = [torch.tensor(radius * f(angle), dtype=torch.float32) for f in (np.sin, np.cos)]
    values = torch.tensor(rng.normal(size=(2, n)) + 1j * rng.normal(size=(2, n)), dtype=torch.complex64)
    images = []
    for device in ("cpu", "cuda"):
        plan, out = nufft.plan(shape, 2, device), torch.empty((2, *shape), dtype=torch.complex64, device=device)
        plan.setpts(*(p.to(device).contiguous() for p in points))
        plan.execute(values.to(device).contiguous(), out)
        if device == "cuda":
            torch.cuda.synchronize()
        images.append(out.cpu())
    error = float((images[0] - images[1]).abs().norm() / images[0].abs().norm())
    good = error < 0.01
    _say(good, f"{name}, {memory:.0f} GB, PyTorch {torch.__version__}, transform by {'cuFINUFFT' if why is None else 'PyTorch'}, differs from the processor's by {100 * error:.2f}% (under 1% is fine, rounding to 8 bits does more)")
    if why is not None:
        _say(None, f"cuFINUFFT is not in use: {why}")
    if memory < 11:
        _say(None, "less than 11 GB on the card: add --slices-at-once 1 to block, and --batch 64")
    return None if good else "The card gives wrong numbers. Please open an issue with everything that is printed here."


def run(quick: bool = False) -> bool:
    print(f"Python {platform.python_version()}, {platform.system()} {platform.machine()}")
    ready = libraries()
    if not ready:
        print("\nInstall again in a fresh environment:\n  pip install https://github.com/passhatk/scrollrebuild/archive/main.zip")
        return False
    if quick:
        return True
    try:
        speed = network()
        _say(speed > 0.5, f"public bucket: {speed:.0f} MB/s, so a picture takes about {15 + 360 / max(speed, 0.1):.0f} s")
    except OSError as e:
        ready = False
        _say(False, f"public bucket: {e}")
    remedy = card()
    print(f"\npictures (scrollrebuild look):   {'ready' if ready else 'not ready, this computer has to reach https://vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com'}")
    print(f"volumes  (scrollrebuild block):  {'ready' if ready and remedy is None else 'read on'}")
    if remedy:
        print("  " + remedy)
    return ready


if __name__ == "__main__":
    sys.exit(0 if run() else 1)
