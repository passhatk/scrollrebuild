"""The phase filter of the organisers' newest volume, for rebuilds that look like it to the eye and to a model.

X-rays bend a little at every edge between papyrus and air, and half a metre behind the scroll that draws a bright and a dark rim along the edge.
Paganin's filter takes the rims back, and most of the noise with them.  The published volume 20261206143101 of PHerc0172 was made with it
(delta/beta 80, 53 keV, 0.5 m); this is the same formula, written after vc_tomography (ScrollPrize/villa, src/core/filters.cpp)."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor

import numpy as np

DELTA_BETA = 80.0
KEV, DISTANCE_M, PIXEL_UM = 53.0, 0.5, 7.91


def strength(delta_beta: float) -> float:
    """p in the response 1 / (1 + p (2 - cos a - cos b)), a and b in radians per pixel"""
    wavelength_um = 1.23984199e-3 / KEV
    length = np.sqrt(wavelength_um * DISTANCE_M * 1e6 * delta_beta * np.pi) / PIXEL_UM
    return 2 * (length / (2 * np.pi)) ** 2


class PhaseFilter:
    """Paganin's filter on views: a row of the detector needs ``rows`` more on both sides."""

    def __init__(self, delta_beta: float = DELTA_BETA):
        self.p = strength(delta_beta)
        self.rows = 1                                               # up to where the kernel is above a thousandth of its middle
        middle = np.fft.irfft(self._along_rows(512), axis=1)[:, 0]
        while self.rows < 200 and abs(middle[self.rows]) > middle[0] / 1000:
            self.rows += 1
        self._kernels: dict[tuple[int, str], torch.Tensor] = {}

    def _along_rows(self, length: int) -> np.ndarray:
        """(distance in rows, frequency along the columns)"""
        a, b = 2 * np.pi * np.fft.fftfreq(512), 2 * np.pi * np.fft.rfftfreq(length)
        return np.fft.ifft(1 / (1 + self.p * (2 - np.cos(a)[:, None] - np.cos(b)[None])), axis=0).real

    def kernel(self, length: int, device: str) -> torch.Tensor:
        import torch

        if (length, device) not in self._kernels:
            k = self._along_rows(length)[: self.rows + 1]
            k /= k[0, 0] + 2 * k[1:, 0].sum()                       # what is even stays as it is
            self._kernels[length, device] = torch.tensor(k, dtype=torch.float32, device=device)
        return self._kernels[length, device]

    def __call__(self, views: torch.Tensor) -> torch.Tensor:
        """views: (heights + 2 rows, frames, columns) line integrals -> the first ``heights`` of them, overwritten with the result; the others stay"""
        return self._on_processor(views) if views.device.type == "cpu" else self._on_card(views)

    def _on_card(self, views: torch.Tensor, frames_at_once: int = 128) -> torch.Tensor:
        import torch

        r, columns = self.rows, views.shape[2]
        heights, length = views.shape[0] - 2 * r, fft_length(columns + 2 * r)
        kernel = self.kernel(length, str(views.device))
        for i in range(0, views.shape[1], frames_at_once):
            light = torch.exp(-views[:, i:i + frames_at_once])                             # the filter belongs to the light, not to its logarithm
            light = torch.nn.functional.pad(light, (r, r), mode="replicate")
            spectrum = torch.fft.rfft(light, length, dim=2)
            mixed = spectrum[r:r + heights] * kernel[0]
            for d in range(1, r + 1):
                mixed += (spectrum[r - d:r - d + heights] + spectrum[r + d:r + d + heights]) * kernel[d]
            light = torch.fft.irfft(mixed, length, dim=2)[:, :, r:r + columns]
            views[:heights, i:i + frames_at_once] = -torch.log(light.clamp_min(1e-3))
        return views[:heights]

    def _on_processor(self, views: torch.Tensor, frames_at_once: int = 4) -> torch.Tensor:
        """The same with a few frames at a time on every core.  They stay in its cache, which makes this five times faster."""
        import torch
        from scipy import fft

        r, out = self.rows, views.numpy()
        heights, columns = out.shape[0] - 2 * r, out.shape[2]
        length = fft_length(columns + 2 * r)
        kernel = self.kernel(length, "cpu").numpy().repeat(2, axis=1)                       # real and imaginary parts lie side by side

        def part(i: int) -> None:
            light = np.pad(np.exp(-out[:, i:i + frames_at_once]), ((0, 0), (0, 0), (r, r)), mode="edge")
            spectrum = fft.rfft(light, length, axis=2, overwrite_x=True)
            rows = spectrum.view(light.dtype)
            mixed = rows[r:r + heights] * kernel[0]
            both = np.empty_like(mixed)
            for d in range(1, r + 1):
                np.add(rows[r - d:r - d + heights], rows[r + d:r + d + heights], out=both)
                both *= kernel[d]
                mixed += both
            light = fft.irfft(mixed.view(spectrum.dtype), length, axis=2, overwrite_x=True)[:, :, r:r + columns]
            out[:heights, i:i + frames_at_once] = -np.log(np.maximum(light, 1e-3))

        with ThreadPoolExecutor(torch.get_num_threads()) as pool:
            list(pool.map(part, range(0, out.shape[1], frames_at_once)))
        return views[:heights]


def fft_length(n: int) -> int:
    """the next even number without prime factors above 5, which an FFT likes"""
    while True:
        m = n
        for q in (2, 3, 5):
            while m % q == 0:
                m //= q
        if m == 1 and n % 2 == 0:
            return n
        n += 1
