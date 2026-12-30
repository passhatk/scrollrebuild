"""Parallel-beam back-projection with a non-uniform FFT.

By the Fourier slice theorem the FFT of a filtered view lies on a line through the 2D spectrum of the slice.  A type-1 NUFFT adds the lines of
all views straight into the image, so a batch of slices costs one transform instead of 3,600 interpolations per pixel.  Only the
part of each view that can fall on the wanted box is transformed, which keeps small boxes cheap."""
from __future__ import annotations

import numpy as np
import torch

from . import nufft
from .geometry import PAD, U_LEFT, ramp_filter, shadow, smoothstep

_LENGTHS = (1024, 1536, 2048, 2560, 3072, 4096, 5120, 6400, 7168, 8192)


class BackProjector:
    """Back-projection onto one box (y0:y1, x0:x1) of the output frame, or with ``step`` > 1 onto every step-th pixel of it (for quick pictures)."""

    def __init__(self, box: tuple[int, int, int, int], centre: tuple[float, float], sigma: float, device: str, step: int = 1):
        y0, y1, x0, x1 = box
        self.device, self.cuda, self.step = device, device.startswith("cuda"), step
        self.ny, self.nx = (y1 - y0) // step, (x1 - x0) // step
        cy, cx = centre
        half_step = (step - 1) / 2                    # a coarse pixel stands for step x step fine ones
        self.middle = x0 + self.nx // 2 * step + half_step - cx, -(y0 + self.ny // 2 * step + half_step - cy)      # middle of the box, seen from the axis
        diagonal = np.hypot(x1 - x0, y1 - y0)
        self.length = next((n for n in _LENGTHS if diagonal + 64 < n), _LENGTHS[-1])
        self.radius = diagonal / 2
        self.half = min(int(np.ceil(self.radius)) + 24, self.length // 2)
        # frequencies beyond which the Gaussian has removed everything are left out
        cut = np.sqrt(np.log(2000) / (2 * np.pi**2 * max(sigma, 1e-6) ** 2))
        self.frequencies = min(self.length // (2 * step), int(cut * self.length) + 1)
        self.place((0.0, 0.0))
        edge = np.arange(2 * self.half)
        window = smoothstep((edge + 0.5) / 16) * smoothstep((2 * self.half - edge - 0.5) / 16)
        self.window = torch.tensor(window, dtype=torch.float32, device=device)
        self.ramp = torch.tensor(ramp_filter(sigma), dtype=torch.float32, device=device)
        self._plans: dict[int, object] = {}

    def place(self, stand: tuple[float, float]) -> None:
        """The scroll stands ``stand`` pixels (x, y) away from its place in the output frame: look for the box there."""
        self.stand = stand
        self.offset_x, self.offset_y = self.middle[0] + stand[0], self.middle[1] + stand[1]
        reach = self.half + np.hypot(self.offset_x, self.offset_y) + 16
        self.tail = int(min(reach, PAD - 5000 - 64 - U_LEFT))   # how far filtered views are needed beyond the axis

    def shadow(self, angles: np.ndarray, first: float, last: float) -> np.ndarray:
        """In every view, the distance u in the middle of what the columns first..last see of the box."""
        return shadow(self.offset_x, self.offset_y, self.radius, angles, first, last)

    def filtered(self, views: torch.Tensor, keep: int) -> torch.Tensor:
        """Ramp-filter views (.., columns).  Returned columns: ``tail`` of them before the first, then ``keep`` from the first on."""
        g = torch.fft.irfft(torch.fft.rfft(views, PAD, dim=-1) * self.ramp, PAD, dim=-1)
        return torch.cat([g[..., PAD - self.tail:], g[..., :keep]], -1)

    def adjoint(self, views: list[torch.Tensor], first: list[int], masks: list[np.ndarray], angles: list[np.ndarray], stands: list[tuple] | None = None) -> torch.Tensor:
        """views[k]: (slices, frames, columns) filtered, first[k] = distance u of column 0, masks[k] weights the columns, angles[k] in tenths of a
        degree, stands[k]: where the scroll stood, if not where ``place`` says -> sum over all k and frames at the pixels of the box, (slices, ny, nx)."""
        dev, L = self.device, self.length
        count = views[0].shape[0]
        k = torch.arange(self.frequencies, device=dev, dtype=torch.float32) / L
        kx, ky, values = [], [], []
        for q, u0, mask, angle, (x, y) in zip(views, first, masks, angles, stands or [self.stand] * len(views)):
            theta = np.deg2rad(np.asarray(angle, float) * 0.1)
            cos, sin = np.cos(theta), np.sin(theta)
            centre = cos * (self.middle[0] + x) + sin * (self.middle[1] + y)       # shadow of the box's middle
            start = np.round(centre).astype(np.int64) - self.half
            lo, hi = np.where(mask > 0)[0][[0, -1]]
            use = np.where((start + 2 * self.half > u0 + lo) & (start <= u0 + hi))[0]
            if len(use) == 0:
                continue
            columns = q.shape[2]
            index = torch.as_tensor(start[use], device=dev)[:, None] + torch.arange(2 * self.half, device=dev)[None] - u0
            inside = (index >= 0) & (index < columns)
            index = index.clamp(0, columns - 1)
            w = torch.as_tensor(mask.astype("f4"), device=dev)[index] * inside * self.window[None]
            g = torch.gather(q[:, torch.as_tensor(use, device=dev)], 2, index[None].expand(count, -1, -1)) * w[None]
            spectrum = torch.fft.rfft(g, L, dim=2)[:, :, : self.frequencies]
            del g
            shift = torch.as_tensor(2 * np.pi * (centre - start)[use], device=dev, dtype=torch.float64)[:, None]
            phase = torch.remainder(shift * (torch.arange(self.frequencies, device=dev, dtype=torch.float64) / L)[None], 2 * np.pi).float()
            spectrum = spectrum * torch.complex(torch.cos(phase), torch.sin(phase))[None]
            spectrum[:, :, 0] *= 0.5                                  # only half of the spectrum is used, its real part doubled
            values.append(spectrum.reshape(count, -1))
            kx.append((2 * np.pi * k[None] * torch.as_tensor(cos[use], device=dev, dtype=torch.float32)[:, None]).reshape(-1))
            ky.append((-2 * np.pi * k[None] * torch.as_tensor(sin[use], device=dev, dtype=torch.float32)[:, None]).reshape(-1))
        if not values:
            return torch.zeros((count, self.ny, self.nx), device=dev)
        KX, KY, Y = torch.cat(kx) * self.step, torch.cat(ky) * self.step, torch.cat(values, 1).contiguous()
        if count not in self._plans:
            self._plans[count] = nufft.plan((self.ny, self.nx), count, self.device)
        plan, single = self._plans[count], count == 1
        plan.setpts(KY, KX)
        out = torch.empty((count, self.ny, self.nx), dtype=torch.complex64, device=dev)
        plan.execute(Y[0] if single else Y, out[0] if single else out)
        if self.cuda:
            torch.cuda.synchronize()
        return out.real * (2 / L)
