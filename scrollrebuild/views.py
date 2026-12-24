"""From raw detector rows to merged, corrected views, and from those to slices.

Three tiles lie side by side.  The two inner ones hold the scroll and are read in full.  The outermost one shows only case and air: one frame in 8,
averaged over 12 rows, gives its share, which is one smooth image per batch of slices.  Where two rows of tiles saw the same slices, the views of both go
into one back-projection, each with its own angles and weighted by the light it had."""
from __future__ import annotations

import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field

import numpy as np
import torch

from .backproject import BackProjector
from .geometry import COLS, DARKS, FIRST_FRAME, FLATS, FRAME_STRIDE, PIXEL_CM, PROJECTIONS, ROWS, U_LEFT, Row, Scan, blend_weights, damaged_pixels, smoothstep
from .phase import PhaseFilter
from .reader import Job

OUTER_STEP = 8
SPARE = 12         # extra raw rows on both sides, so that damaged pixels at the edge of a batch still find good neighbours


@dataclass
class TileRead:
    key: str
    row0: int              # raw rows row0:row1 are read
    row1: int
    u_from: int            # columns of the merged view that this tile feeds
    u_to: int
    axis: float = 0.0
    dz: float = 0.0        # height of the tile above the row's first tile
    columns: np.ndarray | None = None      # outer tile only: nearest raw column
    frames: np.ndarray | None = None
    offset: int = 0        # place in the buffer


@dataclass
class Batch:
    """slices as one row of tiles saw them"""

    heights: np.ndarray
    share: np.ndarray      # how much this row of tiles counts at every height, see geometry.Scan.seen
    u: np.ndarray
    weights: np.ndarray
    inner: int             # number of columns that the two inner tiles feed
    axes: list[float]
    row: Row
    tiles: list[TileRead] = field(default_factory=list)


class Views:
    def __init__(self, scan: Scan, projector: BackProjector, frames: np.ndarray, slices_at_once: int = 4, phase: PhaseFilter | None = None):
        self.scan, self.projector, self.frames, self.at_once = scan, projector, frames, slices_at_once
        self.phase, self.beyond = phase, phase.rows if phase else 0          # rows that a batch needs on both sides of its heights
        self.device = projector.device
        self.seconds = {"warp": 0.0, "back-projection": 0.0}
        self.ring = 0.0

    # ------------------------------------------------------------ reading plan
    def plan(self, row: Row, heights: np.ndarray, share: np.ndarray | None = None) -> Batch:
        axes = [t.axis for t in row.tiles]
        u = np.arange(-U_LEFT, int(2540 - axes[-1])).astype(float)
        weights = blend_weights(axes, u) * smoothstep((u + U_LEFT - 10) / (2 * U_LEFT - 20.0))
        batch = Batch(heights, np.ones(len(heights)) if share is None else share, u, weights, int(np.where(weights[1] > 0)[0][-1]) + 1, axes, row)
        for k, tile in enumerate(row.tiles):
            lit = np.where(weights[k] > 0)[0]
            a, b = int(lit[0]), int(lit[-1]) + 1
            if k < 2:
                dz = tile.z0 - row.height
                _, v = self.scan.map.raw_position(tile.axis, np.array([heights.min() - self.beyond, heights.max() + self.beyond]) - dz, u[a:b])
                batch.tiles.append(TileRead(tile.key, max(int(np.floor(v.min())) - 4 - SPARE, 0), min(int(np.floor(v.max())) + 6 + SPARE, ROWS), a, b, tile.axis, dz))
            else:
                c, v = self.scan.map.raw_position(tile.axis, np.array([heights.mean()]), u[a:b])
                middle = int(np.clip(np.round(v.mean()), 260, 1890))
                batch.tiles.append(TileRead(tile.key, middle - 6, middle + 6, a, b, columns=np.clip(np.round(c[0]).astype(int), 0, COLS - 1)))
        return batch

    def jobs(self, sights: list[Batch]) -> tuple[list[Job], int]:
        """what to read into one buffer, and its size; ``sights``: the rows of tiles that saw the slices"""
        jobs, offset = [], 0
        for k, tile in (found for batch in sights for found in enumerate(batch.tiles)):
            projections = self.frames if k < 2 else np.arange(0, PROJECTIONS, OUTER_STEP)
            tile.frames, tile.offset = np.r_[DARKS, FLATS, 200 + projections], offset
            size = (tile.row1 - tile.row0) * COLS * 2
            for i in tile.frames:
                jobs.append(Job(tile.key, FIRST_FRAME + int(i) * FRAME_STRIDE + tile.row0 * COLS * 2, size, offset))
                offset += size
        return jobs, offset

    # ------------------------------------------------------------ one batch
    def _open(self, buffer, tile: TileRead):
        shape = (len(tile.frames), tile.row1 - tile.row0, COLS)
        raw = np.frombuffer(buffer, "<u2", count=int(np.prod(shape)), offset=tile.offset).reshape(shape)
        nd, nf = len(DARKS), len(FLATS)
        return raw[nd + nf:], raw[:nd].mean(0, dtype="f4"), raw[nd:nd + nf].mean(0, dtype="f4")

    def _outer(self, buffer, tile: TileRead, batch: Batch) -> torch.Tensor:
        """share of the outer tile: one image for the whole batch"""
        raw, dark, flat = self._open(buffer, tile)
        mean = raw.mean(1, dtype="f4")
        absorbed = -np.log(np.maximum((mean - dark.mean(0)) / np.maximum((flat - dark).mean(0), 50), 1e-3))
        view = np.zeros((len(mean), len(batch.u)), "f4")
        view[:, tile.u_from:tile.u_to] = absorbed[:, tile.columns] * batch.weights[2, tile.u_from:tile.u_to]
        p = self.projector
        filtered = p.filtered(torch.as_tensor(view, device=self.device), len(batch.u))
        angles = self.scan.angle(batch.row, batch.row.tiles[2], np.arange(0, PROJECTIONS, OUTER_STEP), (ROWS - 1) / 2, (COLS - 1) / 2)
        return p.adjoint([filtered[None]], [-U_LEFT - p.tail], [np.ones(filtered.shape[1])], [angles])[0] * (2 * np.pi / len(angles))

    def _warp(self, total: torch.Tensor, h: np.ndarray, tile: TileRead, data, weight: np.ndarray, u: np.ndarray, frames_at_once: int = 100) -> None:
        """adds one inner tile to the views ``total`` (heights, frames, columns): line integrals, resampled once with a Lanczos-3 kernel"""
        dev = self.device
        raw, dark, inverse, (bad_r, bad_c, near_r, near_c) = data
        a, b = tile.u_from, tile.u_to
        column, row = self.scan.map.raw_position(tile.axis, h - tile.dz, u[a:b])
        fc, fr = np.floor(column), np.floor(row)
        ra = max(int(fr.min()) - 2 - SPARE - tile.row0, 0)
        rb = min(int(fr.max()) + 4 + SPARE - tile.row0, tile.row1 - tile.row0)
        ic = torch.as_tensor(fc.astype(np.int64) - 2, device=dev).clamp(0, COLS - 6)
        ir = torch.as_tensor(fr.astype(np.int64) - 2 - tile.row0 - ra, device=dev).clamp(0, rb - ra - 6)
        taps = torch.arange(-2, 4, device=dev, dtype=torch.float32)

        def lanczos(fraction: np.ndarray) -> torch.Tensor:
            d = torch.as_tensor(fraction, device=dev, dtype=torch.float32)[..., None] - taps
            w = torch.sinc(d) * torch.sinc(d / 3)
            return (w / w.sum(-1, keepdim=True)).permute(2, 0, 1)[:, None]

        wc, wr = lanczos(column - fc), lanczos(row - fr)
        w = torch.as_tensor(weight[a:b].astype("f4"), device=dev)
        near_ok = (bad_r >= ra) & (bad_r < rb) & (near_r.min(1).values >= ra) & (near_r.max(1).values < rb)
        br, bc, nr, nc = bad_r[near_ok] - ra, bad_c[near_ok], near_r[near_ok] - ra, near_c[near_ok]
        if dev == "cpu":
            return self._warp_on_processor(total[:, :, a:b], raw[:, ra:rb], dark[ra:rb], inverse[ra:rb], (br, bc, nr, nc), ir * COLS + ic, wr, wc * w)
        for i in range(0, total.shape[1], frames_at_once):
            image = torch.from_numpy(raw[i:i + frames_at_once, ra:rb].astype("i4")).to(dev).float()
            image = -torch.log(((image - dark[ra:rb]) * inverse[ra:rb]).clamp_min(1e-3))
            if len(br):
                image[:, br, bc] = image[:, nr, nc].mean(-1)
            flat = image.reshape(image.shape[0], -1)
            value = 0
            for p in range(6):
                line = 0
                for r in range(6):
                    line = line + wc[r] * flat[:, (ir + p) * COLS + ic + r]
                value = value + wr[p] * line
            total[:, i:i + frames_at_once, a:b] += (value * w).permute(1, 0, 2)

    @staticmethod
    def _warp_on_processor(total: torch.Tensor, raw: np.ndarray, dark, inverse, damaged, corner: torch.Tensor, wr: torch.Tensor, wc: torch.Tensor, frames_at_once: int = 64) -> None:
        """The same sum for a computer without a graphics card.  Every frame is resampled at the same places, so it is one sparse matrix times many
        frames, several times faster than picking the 36 neighbours one after the other."""
        from scipy.sparse import csr_matrix

        heights, columns = corner.shape
        dark, inverse, corner, wr, wc = (x.numpy() for x in (dark, inverse, corner, wr, wc))
        br, bc, nr, nc = (x.numpy() for x in damaged)
        steps = np.arange(6)[:, None] * COLS + np.arange(6)                                     # the 36 neighbours of a corner, row by row
        where = (corner[:, :, None] + steps.ravel()).astype("i4").ravel()
        weights = (wr[:, None] * wc[None]).reshape(36, -1).T.ravel()                             # wr, wc: (6 taps, heights, columns)
        matrix = csr_matrix((weights, where, np.arange(0, len(where) + 1, 36, dtype="i4")), shape=(heights * columns, raw.shape[1] * COLS))
        out = total.numpy()

        def part(i: int) -> None:
            image = raw[i:i + frames_at_once].reshape(-1, raw.shape[1] * COLS).T.astype("f4")    # pixels, frames
            image -= dark.ravel()[:, None]
            image *= inverse.ravel()[:, None]
            np.maximum(image, 1e-3, out=image)
            np.log(image, out=image)
            image[br * COLS + bc] = image[nr * COLS + nc].mean(1)
            out[:, i:i + frames_at_once] -= (matrix @ image).reshape(heights, columns, -1).transpose(0, 2, 1)

        with ThreadPoolExecutor(torch.get_num_threads()) as pool:
            list(pool.map(part, range(0, total.shape[1], frames_at_once)))

    def _remove_rings(self, views: torch.Tensor) -> None:
        """what stays at one column through all angles, and is not smooth across columns, is the detector and not the scroll"""
        from scipy.ndimage import gaussian_filter1d, median_filter

        mean = views[:, ::4].mean(1).cpu().numpy()
        ring = mean - gaussian_filter1d(median_filter(mean, (1, 15), mode="nearest"), 2, axis=1)
        ring[:, :8] = 0
        views -= torch.as_tensor(ring.astype("f4"), device=self.device)[:, None]
        self.ring = float(ring.std())

    def slices(self, buffer, sights: list[Batch]):
        """yields (index of the height in the batch, attenuation image in 1/cm)"""
        p, count = self.projector, len(sights[0].heights)
        group = (16 if self.device == "cpu" else 32) // len(sights)         # merged views of 16 heights take 1.1 GB
        p.place(sights[0].row.shift)                                        # the scroll did not move between these rows of tiles
        self.seconds = dict.fromkeys(self.seconds, 0.0)
        opened = [_Opened(self, buffer, batch, group) for batch in sights]
        for a in range(0, count, group):
            end = min(a + group, count)
            t0 = time.time()
            merged = [o.merged(a, end) for o in opened]
            t1 = time.time()
            self.seconds["warp"] += t1 - t0
            for i in range(a, end, self.at_once):
                j = min(i + self.at_once, end)
                spokes = [spoke for o, views in zip(opened, merged) for spoke in o.spokes(views[i - a:j - a], i, j)]
                image = p.adjoint(*map(list, zip(*spokes))) * (2 * np.pi / len(self.frames))
                for k in range(i, j):
                    yield k, (image[k - i] + sum(o.base * float(o.batch.share[k]) for o in opened)) / PIXEL_CM
            self.seconds["back-projection"] += time.time() - t1


class _Opened:
    """One row of tiles while its batch is computed: raw frames in, merged and corrected views out, ``group`` heights at a time."""

    def __init__(self, views: Views, buffer, batch: Batch, group: int):
        self.views, self.batch, self.group = views, batch, group
        on = lambda x: torch.as_tensor(x, device=views.device)
        self.data = []
        for tile in batch.tiles[:2]:
            raw, dark, flat = views._open(buffer, tile)
            rows, cols, near = damaged_pixels(flat)
            self.data.append((raw, on(dark), 1 / on(np.maximum(flat - dark, 50)), (on(rows), on(cols), on(near[:, :, 0]), on(near[:, :, 1]))))
        self.base = views._outer(buffer, batch.tiles[2], batch)
        inner, u = batch.inner, batch.u
        share = batch.weights[:2, :inner] / np.maximum(batch.weights[:2, :inner].sum(0), 1e-6)
        self.lit = [u[:inner][share[k] > 0.5][[0, -1]] for k in (0, 1)]                       # what each tile sees, first and last column
        share[0, :14], share[1, :14] = 1, 0
        self.masks = np.pad(share, ((0, 0), (views.projector.tail, 64)), mode="edge")   # the filter's long tail beyond the axis belongs to the first tile
        beyond, heights = views.beyond, batch.heights
        self.more = 2 * beyond
        self.rows = np.r_[heights[0] + np.arange(beyond, 0, -1), heights, heights[-1] - np.arange(1, beyond + 1)]      # heights fall while z rises
        self.room = torch.zeros((min(group, len(heights)) + self.more, len(views.frames), inner), device=views.device)

    def merged(self, a: int, end: int) -> torch.Tensor:
        """views at the heights a..end, which follow the ones asked for before"""
        known = self.more if a else 0           # rows that the group before has resampled already
        if known:
            self.room[:known] = self.room[self.group:self.group + known].clone()
        views = self.room[:end - a + self.more]
        views[known:] = 0
        for k in (0, 1):
            self.views._warp(views[known:], self.rows[a + known:a + len(views)], self.batch.tiles[k], self.data[k], self.batch.weights[k], self.batch.u)
        self.views._remove_rings(views[known:])
        return self.views.phase(views) if self.views.phase else views

    def spokes(self, views: torch.Tensor, i: int, j: int) -> list[tuple]:
        """what the back-projection needs of both inner tiles at the heights i..j: filtered views, their first column, mask, angles"""
        v, batch = self.views, self.batch
        filtered = torch.stack([v.projector.filtered(view, batch.inner + 64) for view in views])
        if (batch.share[i:j] != 1).any():
            filtered *= torch.as_tensor(batch.share[i:j], device=v.device, dtype=torch.float32)[:, None, None]
        spokes, line = [], float(batch.heights[i:j].mean())
        for k, tile in enumerate(batch.row.tiles[:2]):
            column = v.projector.shadow(v.frames + batch.row.turn, *self.lit[k]) + tile.axis      # the beam opens a little: the rays that meet the box count
            spokes.append((filtered, -U_LEFT - v.projector.tail, self.masks[k], v.scan.angle(batch.row, tile, v.frames, line, column)))
        return spokes
