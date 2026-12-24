"""Non-uniform FFT of type 1 in two dimensions: many waves, each at its own frequency, added into an image.

Three ways to the same numbers.  On an NVIDIA card cuFINUFFT is the fastest.  Where it can't be loaded (it needs CUDA 12 libraries beside those of
PyTorch, and there is none for AMD cards), ``TorchPlan`` below does the same with PyTorch alone.  On the processor FINUFFT does it."""
from __future__ import annotations

import ctypes
import glob
import os
import sys

import numpy as np
import torch

EPS = 1e-3


def plan(shape: tuple[int, int], count: int, device: str):
    """an object with setpts(ky, kx) and execute(values, out); ``count`` images share the frequencies"""
    if not device.startswith("cuda"):
        return _Finufft(shape, count)
    why = cufinufft_trouble()
    if why is None:
        import cufinufft

        return cufinufft.Plan(1, shape, count, eps=EPS, isign=1, dtype="complex64")
    if not getattr(plan, "told", False):
        plan.told = True
        print(f"cuFINUFFT is not in use ({why}), PyTorch does the transform instead. The volume is the same, it only takes longer.", file=sys.stderr)
    return TorchPlan(shape, count, device)


def cufinufft_trouble() -> str | None:
    """None if cuFINUFFT can be used, otherwise the reason why not"""
    if os.environ.get("SCROLLREBUILD_NUFFT") == "torch":
        return "SCROLLREBUILD_NUFFT=torch"
    try:
        _load_cuda_libraries()
        import cufinufft  # noqa: F401
    except Exception as e:      # ImportError, OSError or RuntimeError, depending on what is missing
        return f"{type(e).__name__}: {str(e).strip().splitlines()[0] if str(e).strip() else 'no message'}"
    return None


def _load_cuda_libraries() -> None:
    """cuFINUFFT looks for CUDA 12's runtime and FFT libraries; those that pip installed (nvidia-cuda-runtime-cu12, nvidia-cufft-cu12) are loaded here."""
    try:
        import nvidia
    except ImportError:
        return
    for name in ("cuda_runtime/lib/libcudart.so.12", "cufft/lib/libcufft.so.11", "cuda_runtime/bin/cudart64_12.dll", "cufft/bin/cufft64_11.dll"):
        for root in nvidia.__path__:
            for path in glob.glob(os.path.join(root, name)):
                ctypes.CDLL(path, mode=ctypes.RTLD_GLOBAL)


class _Finufft:
    def __init__(self, shape: tuple[int, int], count: int):
        import finufft

        self.shape, self.count = shape, count
        self.inner = finufft.Plan(1, shape, count, EPS, 1, dtype="complex64", upsampfac=1.25, nthreads=0)

    def setpts(self, ky: torch.Tensor, kx: torch.Tensor) -> None:
        self.inner.setpts(ky.numpy(), kx.numpy())

    def execute(self, values: torch.Tensor, out: torch.Tensor) -> None:
        out.copy_(torch.from_numpy(np.asarray(self.inner.execute(values.numpy())).reshape(out.shape)))


class TorchPlan:
    """The same with PyTorch: every wave is spread over 5 x 5 cells of a grid that is twice as fine as needed ("exponential of semicircle" kernel of
    Barnett, Magland and af Klinteberg 2019), then follow a normal FFT and a division by the kernel's own transform."""

    WIDTH, BETA = 5, 2.30 * 5

    def __init__(self, shape: tuple[int, int], count: int, device: str, waves_at_once: int = 4_000_000):
        self.shape, self.count, self.device, self.at_once = shape, count, device, waves_at_once
        self.fine = tuple(_good_length(2 * n) for n in shape)
        self.keep = [torch.as_tensor(np.arange(-(n // 2), n - n // 2) % f, device=device) for n, f in zip(shape, self.fine)]
        self.undo = [torch.as_tensor(1 / self._transform(np.arange(-(n // 2), n - n // 2) / f), device=device, dtype=torch.float32) for n, f in zip(shape, self.fine)]

    def _transform(self, frequency: np.ndarray) -> np.ndarray:
        x, w = np.polynomial.legendre.leggauss(64)
        kernel = np.exp(self.BETA * (np.sqrt(1 - x**2) - 1))
        return self.WIDTH / 2 * (w * kernel * np.cos(np.pi * self.WIDTH * frequency[:, None] * x)).sum(1)

    def setpts(self, ky: torch.Tensor, kx: torch.Tensor) -> None:
        self.points = ky, kx

    def _cells(self, k: torch.Tensor, n: int) -> tuple[torch.Tensor, torch.Tensor]:
        x = torch.remainder(k * (n / (2 * np.pi)), n)
        first = torch.ceil(x - self.WIDTH / 2)
        d = (first[:, None] + torch.arange(self.WIDTH, device=k.device) - x[:, None]) * (2 / self.WIDTH)
        weight = torch.exp(self.BETA * (torch.sqrt((1 - d * d).clamp_min(0)) - 1))
        return torch.remainder(first.long()[:, None] + torch.arange(self.WIDTH, device=k.device), n), weight

    def execute(self, values: torch.Tensor, out: torch.Tensor) -> None:
        values, target = values.reshape(self.count, -1), out.reshape(self.count, *self.shape)
        (fy, fx), (ky, kx) = self.fine, self.points
        grid = torch.zeros((fy * fx, 2 * self.count), device=self.device)
        for a in range(0, len(ky), self.at_once):
            row, wy = self._cells(ky[a:a + self.at_once], fy)
            column, wx = self._cells(kx[a:a + self.at_once], fx)
            v = torch.view_as_real(values[:, a:a + self.at_once].T.contiguous()).reshape(-1, 2 * self.count)
            for i in range(self.WIDTH):
                part = v * wy[:, i:i + 1]
                for j in range(self.WIDTH):
                    grid.index_add_(0, row[:, i] * fx + column[:, j], part * wx[:, j:j + 1])
        for n in range(self.count):
            image = torch.fft.ifft2(torch.complex(grid[:, 2 * n], grid[:, 2 * n + 1]).reshape(fy, fx), norm="forward")
            target[n] = image[self.keep[0]][:, self.keep[1]] * self.undo[0][:, None] * self.undo[1]


def _good_length(n: int) -> int:
    """smallest length from n on that has no prime factor above 5"""
    while True:
        m = n
        for p in (2, 3, 5):
            while m % p == 0:
                m //= p
        if m == 1:
            return n
        n += 1
