/* live.js: rebuilds one window of one slice from the raw X-ray frames, in the browser.  No dependencies.

   The raw scan is three detector tiles side by side, 3,600 views over one full turn, every frame one uncompressed block in a public file.
   For one slice about 10 detector rows of every frame are enough.  A view whose shadow of the window falls on a tile is read in full number,
   all others only touch the window through the smooth tail of the filter, and one in sixteen is enough for that.
   The same geometry files, lens map, blending and filter as in the Python tool (views.py, geometry.py) are used. */
function scrollCore() {
  const ROWS = 2160, COLS = 2560, FIRST = 2097152, STRIDE = 11534336, VIEWS = 3600, PIXEL_CM = 7.91e-4, LEFT = 230, FAR = 16, OUTER = 48, GAIN = 212, AIR = 100;
  const smooth = x => (x = Math.min(1, Math.max(0, x)), x * x * (3 - 2 * x));

  // ---------------------------------------------------------------- geometry
  function displacement(m, c, r) {
    const x = (Math.min(COLS + 31, Math.max(-32, c)) - m.c0) / m.cs, y = (Math.min(ROWS - 1, Math.max(0, r)) - m.v0) / m.vs;
    let du = 0, dv = 0;
    for (let k = 0; k < m.i.length; k++) { const t = x ** m.i[k] * y ** m.j[k]; du += m.eu[k] * t; dv += m.ev[k] * t; }
    return [du, dv];
  }
  function rawPosition(m, axis, h, u) {          // raw (column, row) that shows the point (h, u) of the ideal detector
    const y = h - (m.row_roll ?? m.roll) * u, x = axis + u + m.roll * (y - (ROWS - 1) / 2);     // the rows of the picture and the axis are not quite square, see geometry.py
    let c = x, r = y;
    for (let k = 0; k < 6; k++) { const [du, dv] = displacement(m, c, r); c = x - du; r = y - dv; }
    return [c, r];
  }
  function weightsAt(axes, u) {                  // cross-fade between the tiles, and across the axis
    const w = axes.map((axis, k) => {
      const c = u + axis;
      if (c <= 14 || c >= 2545) return 0;
      const rise = k > 0 ? smooth((c - 24) / 190) : smooth((c - 14) / 20);
      return rise * (k < axes.length - 1 ? smooth((2535 - c) / 190) : smooth((2535 - c) / 60));
    });
    const sum = w.reduce((a, b) => a + b, 0), half = smooth((u + LEFT - 10) / (2 * LEFT - 20));
    return w.map(v => sum > 1e-3 ? v / sum * half : 0);
  }

  // how much light the beam gives a detector row, from 0 to 1: the table LIGHT in geometry.py
  const LIGHT = [[270, 0], [310, 0.72], [420, 0.80], [540, 0.89], [720, 0.98], [900, 1], [1080, 0.94], [1260, 0.83], [1440, 0.69], [1620, 0.52], [1800, 0.35], [1835, 0.32], [1875, 0]];
  function light(v) {
    for (let i = 1; i < LIGHT.length; i++) { const [a, p] = LIGHT[i - 1], [b, q] = LIGHT[i]; if (v >= a && v <= b) return p + (q - p) * (v - a) / (b - a); }
    return 0;
  }

  // the stage swings around its even turn: what it recorded beyond a tenth of a degree per view, in tenths of a degree
  function beyondEven(scan, v) { const p = scan.recorded; if (!p) return 0; const x = v * p.length / VIEWS, i = Math.floor(x); return p[i] + (x - i) * (p[Math.min(p.length - 1, i + 1)] - p[i]); }

  /* Everything that depends only on the place: which rows and frames to read, and how to turn them into the window.
     x, y, z: middle of the window in voxels of the volume; size: pixels; step: voxels per pixel */
  function makePlan(scan, z, y, x, size, step = 1, sigma = 1.2) {
    const x0 = Math.round(x - size * step / 2), y0 = Math.round(y - size * step / 2);      // first voxel of the window
    x = x0 + (size * step - 1) / 2; y = y0 + (size * step - 1) / 2;
    const H = scan.frame.cz - z, middle = (ROWS - 1) / 2;
    const rank = r => light(H - r.height) - 1e-6 * Math.abs(H - r.height - 932);           // the row of tiles that saw this slice in the best light, or the nearest one
    let row = scan.rows[0];
    for (const r of scan.rows) if (rank(r) > rank(row)) row = r;
    const lean = row.lean || [0, 0];                       // the upper part of a scroll leaned a little against the lower one, see geometry.py
    const h = H - row.height + lean[0] * (x - scan.frame.cx) - lean[1] * (y - scan.frame.cy), shift = [0, 1].map(k => (row.shift || [0, 0])[k] + (row.drift || [0, 0])[k]), axes = row.tiles.map(t => t.axis);
    const plan = { z, y, x, x0, y0, size, step, sigma, h, tiles: [], outside: h < 0 || h > ROWS - 1 };
    const X = x - scan.frame.cx + shift[0], Y = -(y - scan.frame.cy) + shift[1];           // seen from the axis of this row of tiles
    plan.X = X; plan.Y = Y; plan.reach = step * size / 2 * Math.SQRT2 + 3 + 3 * sigma;
    const delay = scan.row_time * Math.abs(h - middle), last = Math.floor(2540 - axes[2]), radius = step * size / 2 * Math.SQRT2;
    for (let k = 0; k < 3; k++) {
      let a = null, b = 0, p = null, q = 0;                // the tile gives the columns a..b, and it sees most of p..q
      for (let u = -LEFT; u < last; u++) { const w = weightsAt(axes, u); if (w[k] > 0) { if (a === null) a = u; b = u + 1; if (w[k] > (w[0] + w[1]) / 2) { if (p === null) p = u; q = u; } } }
      const n = b - a, dz = k < 2 ? row.tiles[k].z0 - row.height : 0, t = { k, key: row.tiles[k].key, a, b, sigma };
      const col = new Float32Array(n), weight = new Float32Array(n);
      let low = 1e9, high = -1e9; const rows = new Float32Array(n);
      for (let i = 0; i < n; i++) {
        const [c, r] = rawPosition(scan.map, axes[k], h - dz, a + i);
        col[i] = Math.min(COLS - 3, Math.max(1, c)); rows[i] = r; weight[i] = weightsAt(axes, a + i)[k]; low = Math.min(low, r); high = Math.max(high, r);
      }
      if (k < 2) { t.row0 = Math.max(0, Math.floor(low) - 3); t.row1 = Math.min(ROWS, Math.floor(high) + 5); }
      else { const m = Math.min(1890, Math.max(260, Math.round((low + high) / 2))); t.row0 = m - 2; t.row1 = m + 2; }
      // detector row that belongs to every raw column
      const at = new Float32Array(COLS); let i = 0;
      for (let c = 0; c < COLS; c++) { while (i < n - 2 && col[i + 1] < c) i++; const f = Math.min(1, Math.max(0, (c - col[i]) / Math.max(1e-6, col[i + 1] - col[i]))); at[c] = rows[i] + f * (rows[i + 1] - rows[i]); }
      t.col = col; t.weight = weight; t.at = at;
      // direction of the rays that meet the window: the recorded angle, the moment at which the camera read this line, and the opening of the beam
      const turn = row.turn || 0; t.direction = new Float64Array(VIEWS);
      for (let v = 0; v < VIEWS; v++) {
        let angle = v + beyondEven(scan, v) + turn + (row.tiles[k].turn || 0);
        if (k < 2) {
          const th = (v + turn) * Math.PI / 1800, mid = X * Math.cos(th) + Y * Math.sin(th), column = Math.min(q, Math.max(p, (Math.max(mid - radius, p) + Math.min(mid + radius, q)) / 2)) + axes[k];
          angle += delay + scan.fan * (column - (COLS - 1) / 2);
        }
        t.direction[v] = angle * Math.PI / 1800;
      }
      plan.tiles.push(t);
    }
    // which views to read for each tile
    for (const t of plan.tiles) {
      const near = new Uint8Array(VIEWS), stride = t.k < 2 ? FAR : OUTER;
      if (t.k < 2) for (let v = 0; v < VIEWS; v++) {
        const th = t.direction[v], c = X * Math.cos(th) + Y * Math.sin(th);
        near[v] = c + plan.reach > t.a - 48 && c - plan.reach < t.b + 48 ? 1 : 0;
      }
      const far = new Map();
      for (let v = 0; v < VIEWS; v++) if (!near[v]) {      // every view that is not read is given to the closest one that is
        const c = Math.round(v / stride) * stride, d = c <= v ? stride : -stride;
        for (const e of [c, c + d]) { const w = (e + VIEWS) % VIEWS; if (w % stride === 0 && !near[w]) { far.set(w, (far.get(w) || 0) + 1); break; } }
      }
      t.isNear = near; t.far = far; t.nearCount = near.reduce((p, q) => p + q, 0);
    }
    return plan;
  }
  const bytes = t => (t.row1 - t.row0) * COLS * 2;

  /* The reading list in the order that sharpens the picture evenly: first every 16th view (and the far ones), then the 8th, 4th, 2nd, all.
     every = 1 reads all views, 2 half of them, 4 a quarter */
  function readingList(plan, every = 2) {
    const list = [], golden = 0.6180339887498949;
    for (const t of plan.tiles) for (const [v] of t.far) list.push({ k: t.k, v, far: true, order: 0.2 + 0.8 * ((v / 16 * golden) % 1) });
    for (let level = 0, stride = 16; stride >= every; level++, stride /= 2) for (let v = level ? stride : 0; v < VIEWS; v += level ? 2 * stride : stride)
      for (const t of plan.tiles) if (t.isNear[v]) list.push({ k: t.k, v, far: false, order: level + ((v / stride * golden) % 1) });
    list.sort((p, q) => p.order - q.order);
    return list;
  }

  // ---------------------------------------------------------------- detector: darks, flats, damaged pixels
  function calibrate(t, darks, flats) {          // lists of Uint16Array(rows * COLS)
    const n = t.row1 - t.row0, size = n * COLS, dark = new Float32Array(size), flat = new Float32Array(size), bad = new Uint8Array(size);
    for (const d of darks) for (let i = 0; i < size; i++) dark[i] += d[i] / darks.length;
    for (const f of flats) for (let i = 0; i < size; i++) flat[i] += f[i] / flats.length;
    const box = [];
    for (let r = 0; r < n; r++) for (let c = 0; c < COLS; c++) {
      box.length = 0;
      for (let q = Math.max(0, r - 4); q <= Math.min(n - 1, r + 4); q += 2) for (let d = Math.max(0, c - 4); d <= Math.min(COLS - 1, c + 4); d += 2) box.push(flat[q * COLS + d]);
      box.sort((p, q) => p - q);
      const m = box[box.length >> 1], v = flat[r * COLS + c];
      if (v > 64000 || v > 1.6 * m + 200 || v < 0.55 * m - 20) for (let q = Math.max(0, r - 1); q <= Math.min(n - 1, r + 1); q++) for (let d = Math.max(0, c - 1); d <= Math.min(COLS - 1, c + 1); d++) bad[q * COLS + d] = 1;
    }
    // one weight per raw pixel: Gaussian across the slice, flat field, damaged pixels left out
    const gain = new Float32Array(size), offset = new Float32Array(COLS), dead = new Uint8Array(COLS), s = t.sigma;
    for (let c = 0; c < COLS; c++) {
      let sum = 0;
      for (let r = 0; r < n; r++) { const i = r * COLS + c, d = t.k < 2 ? (t.row0 + r - t.at[c]) / s : 0, g = bad[i] ? 0 : Math.exp(-d * d / 2); gain[i] = g; sum += g; }
      if (sum < 0.25) { dead[c] = 1; for (let r = 0; r < n; r++) gain[r * COLS + c] = 0; continue; }
      for (let r = 0; r < n; r++) { const i = r * COLS + c; gain[i] /= sum * Math.max(50, flat[i] - dark[i]); offset[c] += gain[i] * dark[i]; }
    }
    return { gain, offset, dead };
  }

  // one frame -> line integrals of the merged view, only the part that this tile gives
  function lineOf(t, cal, raw, tmp) {
    const n = t.row1 - t.row0, { gain, offset, dead } = cal, line = new Float32Array(t.b - t.a);
    tmp.fill(0);
    for (let r = 0; r < n; r++) { const o = r * COLS; for (let c = 0; c < COLS; c++) tmp[c] += gain[o + c] * raw[o + c]; }
    let good = 1;
    for (let c = 0; c < COLS; c++) { if (!dead[c]) good = tmp[c] = -Math.log(Math.max(1e-3, tmp[c] - offset[c])); else tmp[c] = NaN; }
    for (let c = 0; c < COLS; c++) if (dead[c]) {          // a column without one good pixel: from its neighbours
      let l = c - 1, r = c + 1; while (l >= 0 && dead[l]) l--; while (r < COLS && dead[r]) r++;
      tmp[c] = l < 0 ? (r < COLS ? tmp[r] : good) : r >= COLS ? tmp[l] : tmp[l] + (tmp[r] - tmp[l]) * (c - l) / (r - l);
    }
    for (let i = 0; i < line.length; i++) {                // cubic interpolation along the row
      const c = t.col[i], k = Math.floor(c), f = c - k, a = tmp[k - 1], b = tmp[k], d = tmp[k + 1], e = tmp[k + 2];
      line[i] = t.weight[i] * (b + 0.5 * f * (d - a + f * (2 * a - 5 * b + 4 * d - e + f * (3 * (b - d) + e - a))));
    }
    return line;
  }

  // ---------------------------------------------------------------- filter
  function makeFFT(N) {
    const cos = new Float64Array(N / 2), sin = new Float64Array(N / 2), rev = new Uint32Array(N), bits = Math.log2(N);
    for (let i = 0; i < N / 2; i++) { cos[i] = Math.cos(2 * Math.PI * i / N); sin[i] = Math.sin(2 * Math.PI * i / N); }
    for (let i = 0; i < N; i++) { let r = 0; for (let b = 0; b < bits; b++) r |= (i >> b & 1) << (bits - 1 - b); rev[i] = r; }
    return function (re, im) {
      for (let i = 0; i < N; i++) { const j = rev[i]; if (j > i) { let t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; } }
      for (let len = 2; len <= N; len <<= 1) {
        const half = len >> 1, jump = N / len;
        for (let i = 0; i < N; i += len) for (let j = 0, k = 0; j < half; j++, k += jump) {
          const a = i + j, b = a + half, wr = cos[k], wi = -sin[k], xr = re[b] * wr - im[b] * wi, xi = re[b] * wi + im[b] * wr;
          re[b] = re[a] - xr; im[b] = im[a] - xi; re[a] += xr; im[a] += xi;
        }
      }
    };
  }
  function makeFilter(plan) {
    const widest = Math.max(plan.tiles[0].b - plan.tiles[0].a, plan.tiles[1].b - plan.tiles[1].a);
    let N = 4096; while (N < 2 * (widest + 2 * plan.reach + 60)) N *= 2;
    const fft = makeFFT(N), re = new Float64Array(N), im = new Float64Array(N), response = new Float64Array(N);
    re[0] = 0.25; for (let i = 1; i < N / 2; i += 2) re[i] = re[N - i] = -1 / (Math.PI * i) ** 2;       // band-limited ramp (Kak and Slaney)
    fft(re, im);
    for (let i = 0; i < N; i++) {
      const f = Math.min(i, N - i) / N, s = f ? Math.sin(Math.PI * f) / (Math.PI * f) : 1;
      response[i] = re[i] * Math.exp(-2 * Math.PI ** 2 * plan.sigma ** 2 * f * f) / (s * s) / N;          // 1/sinc^2: makes up for the linear interpolation later
    }
    /* two real lines at once; the result is read at index (t - a) mod N */
    return { N, pair(p, q) {
      re.fill(0); im.fill(0); re.set(p); if (q) im.set(q);
      fft(re, im);
      for (let i = 0; i < N; i++) { re[i] *= response[i]; im[i] *= -response[i]; }
      fft(re, im);                                         // inverse transform = conjugate of the forward transform of the conjugate
      if (q) for (let i = 0; i < N; i++) im[i] = -im[i];
      return [re, im];
    } };
  }

  // ---------------------------------------------------------------- back-projection
  function smear(image, plan, q, first, N, cos, sin) {    // adds the filtered line q (index (t - first) mod N) to the image
    const n = plan.size, s = plan.step, half = (n - 1) / 2 * s, len = Math.ceil(2 * plan.reach) + 4;
    const mid = plan.X * cos + plan.Y * sin, start = Math.floor(mid - plan.reach) - 1, cut = smear.cut && smear.cut.length >= len ? smear.cut : (smear.cut = new Float32Array(len));
    for (let i = 0, k = ((start - first) % N + N) % N; i < len; i++, k = k + 1 === N ? 0 : k + 1) cut[i] = q[k];
    const dt = s * cos, dv = -s * sin; let o = 0, line = mid - half * cos + half * sin - start;
    for (let j = 0; j < n; j++, line += dv) { let t = line; for (let i = 0; i < n; i++, t += dt) { const k = t | 0, a = cut[k]; image[o++] += a + (t - k) * (cut[k + 1] - a); } }
  }
  function smearFar(image, plan, p, first, weight, cos, sin) {     // the smooth tail far from the tile: 33 points across the window are plenty
    const M = 33, n = plan.size, s = plan.step, half = (n - 1) / 2 * s, mid = plan.X * cos + plan.Y * sin, d = 2 * plan.reach / (M - 1), g = new Float32Array(M + 1), B = 12;
    for (let u = 0; u < p.length; u += B) { let v = 0, m = 0; for (let i = u; i < Math.min(p.length, u + B); i++) { v += p[i]; m++; } const c = first + u + (m - 1) / 2; for (let i = 0; i < M; i++) { const x = mid - plan.reach + i * d - c; g[i] -= v / (2 * Math.PI ** 2 * Math.max(400, x * x)); } }
    for (let i = 0; i <= M; i++) g[i] *= weight; g[M] = g[M - 1];
    const dt = s * cos / d, dv = -s * sin / d; let o = 0, line = (plan.reach - half * cos + half * sin) / d;
    for (let j = 0; j < n; j++, line += dv) { let t = line; for (let i = 0; i < n; i++, t += dt) { const k = t | 0; image[o++] += g[k] + (t - k) * (g[k + 1] - g[k]); } }
  }

  /* Takes frames in any order, keeps the running picture. */
  class Builder {
    constructor(plan, cals) {
      const n = plan.size ** 2; this.plan = plan; this.cals = cals; this.filter = makeFilter(plan); this.tmp = new Float32Array(COLS); this.wait = [null, null];
      this.near = [new Float32Array(n), new Float32Array(n)]; this.far = new Float32Array(n); this.count = [0, 0]; this.sum = plan.tiles.slice(0, 2).map(t => new Float64Array(t.b - t.a));
    }
    add(item, raw) {
      const t = this.plan.tiles[item.k], line = lineOf(t, this.cals[item.k], raw, this.tmp), th = t.direction[item.v], cos = Math.cos(th), sin = Math.sin(th);
      if (item.far) return smearFar(this.far, this.plan, line, t.a, t.far.get(item.v), cos, sin);
      const sum = this.sum[item.k]; for (let i = 0; i < line.length; i++) sum[i] += line[i];
      this.count[item.k]++;
      const w = this.wait[item.k];
      if (!w) { this.wait[item.k] = { line, cos, sin }; return; }
      this.wait[item.k] = null; this.pair(item.k, w, { line, cos, sin });
    }
    pair(k, p, q) {
      const [re, im] = this.filter.pair(p.line, q && q.line), N = this.filter.N, a = this.plan.tiles[k].a;
      smear(this.near[k], this.plan, re, a, N, p.cos, p.sin); if (q) smear(this.near[k], this.plan, im, a, N, q.cos, q.sin);
    }
    flush() { for (const k of [0, 1]) if (this.wait[k]) { this.pair(k, this.wait[k], null); this.wait[k] = null; } }
  }

  // ---------------------------------------------------------------- rings, scale
  function ringPicture(plan, sums, counts, filter) {      // what stays at one column through all views is the detector: its picture is round, so one radius is enough
    const n = plan.size, out = new Float32Array(n * n), s = plan.step, half = (n - 1) / 2 * s;
    let far = 0, close = 1e9; for (let j of [0, n - 1]) for (let i of [0, n - 1]) far = Math.max(far, Math.hypot(plan.X - half + i * s, plan.Y + half - j * s));
    close = Math.max(0, Math.hypot(plan.X, plan.Y) - half * Math.SQRT2 - 2);
    const r0 = Math.floor(close), profile = new Float32Array(Math.ceil(far) - r0 + 3);
    for (const k of [0, 1]) if (counts[k] > 40) {
      const t = plan.tiles[k], m = sums[k].map(v => v / counts[k]), len = m.length, med = new Float64Array(len), ring = new Float64Array(len), w = [];
      for (let i = 0; i < len; i++) { w.length = 0; for (let d = -7; d <= 7; d++) w.push(m[Math.min(len - 1, Math.max(0, i + d))]); w.sort((p, q) => p - q); med[i] = w[7]; }
      for (let i = 0; i < len; i++) { let v = 0, g = 0; for (let d = -8; d <= 8; d++) { const e = Math.exp(-d * d / 8); v += e * med[Math.min(len - 1, Math.max(0, i + d))]; g += e; } ring[i] = m[i] - v / g; }
      if (k === 0) for (let i = 0; i < 8; i++) ring[i] = 0;
      const [re] = filter.pair(ring, null), N = filter.N, first = t.a, A = 3600;
      for (let a = 0; a < A; a++) { const c = Math.cos(2 * Math.PI * a / A); for (let r = 0; r < profile.length; r++) { const u = (r + r0) * c - first; if (u < -400 || u > len + 400) continue; const i = Math.floor(u), f = u - i, p = (i % N + N) % N; profile[r] += (re[p] * (1 - f) + re[(p + 1) % N] * f) * VIEWS / A; } }
    }
    for (let j = 0, o = 0; j < n; j++) for (let i = 0; i < n; i++, o++) { const r = Math.hypot(plan.X - half + i * s, plan.Y + half - j * s) - r0, k = Math.max(0, r | 0), f = r - k; out[o] = profile[k] * (1 - f) + profile[k + 1] * f; }
    return out;
  }
  function picture(plan, near, far, counts, rings) {      // -> values as in the volumes: attenuation (1/cm) x 212 + 100
    const n = plan.size ** 2, out = new Float32Array(n), f = 2 * Math.PI / VIEWS / PIXEL_CM * GAIN, a = counts[0] ? plan.tiles[0].nearCount / counts[0] : 0, b = counts[1] ? plan.tiles[1].nearCount / counts[1] : 0;
    for (let i = 0; i < n; i++) out[i] = AIR + f * (near[0][i] * a + near[1][i] * b + far[i] - (rings ? rings[i] : 0));
    return out;
  }
  const DARKS = [5, 15, 25, 35, 45, 55, 65, 75, 85, 95], FLATS = Array.from({ length: 25 }, (_, i) => 101 + 4 * i);
  const place = (t, frame) => { const start = FIRST + frame * STRIDE + t.row0 * COLS * 2; return [start, start + bytes(t) - 1]; };
  return { makePlan, readingList, calibrate, Builder, ringPicture, picture, makeFilter, place, bytes, DARKS, FLATS, ROWS, COLS, VIEWS, AIR, GAIN };
}
if (typeof module !== 'undefined') module.exports = scrollCore;
