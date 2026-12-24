/* page.js: the viewer.  Slices are small pictures; full resolution is computed here, in live.js, from the public raw frames. */
{
const $ = id => document.getElementById(id), S = window.SCROLLS, UM = 7.91, LOW = 60, SPAN = 170, SIZE = 512, still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const FIELD = [-512, 8704], MID = 4096, CASE = 4250;       // voxels that a slice picture shows, in x and y; middle and radius of the round case
const HOSTS = ['vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com', 'vesuvius-challenge-open-data.s3.amazonaws.com', 'vesuvius-challenge-open-data.s3.dualstack.us-east-1.amazonaws.com'].map(h => 'https://' + h + '/');
const text = n => Math.round(n).toLocaleString('en-US'), clamp = (v, a, b) => Math.min(b, Math.max(a, v)), title = c => 'PHerc. ' + c.name.slice(5).replace(/^0+/, ''), mm = z => Math.round(z * UM / 1000), nearest = (c, z) => c.heights.reduce((a, b) => Math.abs(b - z) < Math.abs(a - z) ? b : a);
const look = { rot: 0, mir: 1, bend: 0, bright: 0, contrast: 0, neg: 0 };
let place = { s: 0, z: 0, y: 0, x: 0 }, panes = [], active = 0, linked = true, patches = [], job = null, playing = 0;      // place: the square of the active pane
const same = (a, b) => a.s === b.s && a.z === b.z && a.y === b.y && a.x === b.x;

// ------------------------------------------------------------------ pictures
const pics = new Map();
function pic(name, z, small) {
  const key = name + '/' + z + (small ? 's' : '');
  if (!pics.has(key)) { const im = new Image(); im.decoding = 'async'; const e = { im, ok: false, wait: [] }; im.onload = () => { e.ok = true; e.wait.forEach(f => f()); e.wait = []; }; im.src = 'slices/' + key + '.webp'; pics.set(key, e); if (pics.size > 420) pics.delete(pics.keys().next().value); }
  return pics.get(key);
}

// ------------------------------------------------------------------ one pane: WebGL picture with an overlay
const VERT = `#version 300 es
void main(){vec2 p=vec2((gl_VertexID<<1)&2,gl_VertexID&2);gl_Position=vec4(p*2.-1.,0,1);}`;
const FRAG = `#version 300 es
precision highp float;uniform vec2 res,pos,C;uniform float scale,bend,R0,lo,hi,neg,patchy;uniform mat2 back;uniform vec4 box;uniform sampler2D tex;out vec4 o;
void main(){vec2 b=pos+vec2(gl_FragCoord.x-.5*res.x,.5*res.y-gl_FragCoord.y)*scale,d=b;vec4 none=vec4(.043,.035,.031,1.);
 if(bend>0.){float k=1.-bend,rho=R0/k,Y=b.y-(rho-R0),phi=atan(b.x,-Y)/k,r=R0+length(vec2(b.x,Y))-rho;if(abs(phi)>3.14159265||r<0.){if(patchy>0.)discard;o=none;return;}d=r*vec2(sin(phi),-cos(phi));}
 vec2 t=(C+back*d+.5-box.xy)/(box.zw-box.xy);
 if(t.x<0.||t.y<0.||t.x>1.||t.y>1.){if(patchy>0.)discard;o=none;return;}
 float g=textureLod(tex,t,max(0.,log2(scale*float(textureSize(tex,0).x)/(box.z-box.x)))).r;g=clamp((${LOW}.+g*${SPAN}.-lo)/(hi-lo),0.,1.);o=vec4(vec3(mix(g,1.-g,neg)),1.);}`;
class Pane {
  constructor(i) {
    this.i = i; this.el = document.createElement('div'); this.el.className = 'pane'; this.el.tabIndex = -1;
    this.gl = this.el.appendChild(document.createElement('canvas')).getContext('webgl2', { alpha: false, antialias: false, preserveDrawingBuffer: true });
    this.over = this.el.appendChild(document.createElement('canvas')); this.cap = this.el.appendChild(document.createElement('p')); this.cap.className = 'cap';
    const corner = this.el.appendChild(document.createElement('div')); corner.className = 'corner'; for (const t of ['pointerdown', 'pointerup', 'pointermove']) corner.addEventListener(t, e => e.stopPropagation());
    const button = (label, act) => { const b = corner.appendChild(document.createElement('button')); b.type = 'button'; b.textContent = label; b.onclick = act; return b; };
    this.whole = button('Whole slice', () => fitAll()); this.whole.hidden = true; button('Close', () => closePane(this)).className = 'shut';
    this.place = { ...place }; this.s = 0; this.z = 0; this.pos = [0, 0]; this.scale = 10; this.C = [4096, 4096]; this.fitted = true; this.tex = {}; this.shown = '';
    const gl = this.gl;
    if (gl) {
      const p = gl.createProgram(); for (const [t, src] of [[gl.VERTEX_SHADER, VERT], [gl.FRAGMENT_SHADER, FRAG]]) { const h = gl.createShader(t); gl.shaderSource(h, src); gl.compileShader(h); if (!gl.getShaderParameter(h, gl.COMPILE_STATUS)) console.error(gl.getShaderInfoLog(h)); gl.attachShader(p, h); }
      gl.linkProgram(p); gl.useProgram(p); this.u = {}; for (const n of ['res', 'pos', 'C', 'scale', 'bend', 'R0', 'lo', 'hi', 'neg', 'patchy', 'back', 'box', 'tex']) this.u[n] = gl.getUniformLocation(p, n);
      gl.bindVertexArray(gl.createVertexArray()); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1); this.base = gl.createTexture();
    } else this.cap.textContent = 'This page needs WebGL 2, which this browser does not offer.';
    this.hands();
  }
  upload(tex, src, w, h) {
    const gl = this.gl; if (!gl) return; gl.bindTexture(gl.TEXTURE_2D, tex);
    if (w) gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, w, h, 0, gl.RED, gl.UNSIGNED_BYTE, src); else gl.texImage2D(gl.TEXTURE_2D, 0, gl.R8, gl.RED, gl.UNSIGNED_BYTE, src);
    gl.generateMipmap(gl.TEXTURE_2D); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
  }
  show(s, z) {                                             // the slice picture closest to z
    const c = S[s], near = nearest(c, z), key = c.name + '/' + near; if (s !== this.s) this.fitted = true; this.s = s; this.z = z; this.near = near;
    const use = (e, tag) => { if (this.s === s && this.near === near && this.shown !== key + 'L') { this.upload(this.base, e.im); this.shown = key + tag; draw(); if (tag === 'L' && this === pane()) refresh(); } };
    if (this.shown !== key + 'L') for (const [small, tag] of [[true, 'S'], [false, 'L']]) { const e = pic(c.name, near, small), f = () => use(e, tag); if (e.ok) f(); else e.wait.push(f); }
    this.cap.textContent = `${title(c)}, ${mm(near)} mm along the scroll (z ${text(near)})`; draw();
  }
  centre() { const m = S[this.s].middle, p = this.place; return p.hand || !p.auto && Math.hypot(p.x - m[0], p.y - m[1]) < 1200 ? [p.x, p.y] : m; }       // the point around which the slice turns and opens: the middle of the spiral, or a tapped place
  recentre() { const keep = this.inv(...this.pos); this.C = this.centre(); if (this.fitted) this.fit(); else if (keep) this.pos = this.fwd(...keep); }
  // object space: turned and mirrored about C, then bent
  turnM() { const a = look.rot * Math.PI / 180, c = Math.cos(a), s = Math.sin(a), m = look.mir; return [m * c, -s, m * s, c]; }        // rows of M: d' = M d
  fwd(x, y) { const [a, b, c, d] = this.turnM(), X = x - this.C[0], Y = y - this.C[1], u = a * X + b * Y, v = c * X + d * Y; if (!look.bend) return [u, v]; const k = 1 - bendOf(), rho = R0 / k, f = Math.atan2(u, -v) * k, r = rho + Math.hypot(u, v) - R0; return [r * Math.sin(f), rho - R0 - r * Math.cos(f)]; }
  inv(p, q) { let u = p, v = q; if (look.bend) { const k = 1 - bendOf(), rho = R0 / k, Y = q - (rho - R0), f = Math.atan2(p, -Y) / k, r = R0 + Math.hypot(p, Y) - rho; if (Math.abs(f) > Math.PI || r < 0) return null; u = r * Math.sin(f); v = -r * Math.cos(f); } const [a, b, c, d] = this.turnM(), D = a * d - b * c; return [this.C[0] + (d * u - b * v) / D, this.C[1] + (a * v - c * u) / D]; }
  toScreen(x, y) { const [p, q] = this.fwd(x, y); return [this.w / 2 + (p - this.pos[0]) / this.scale, this.h / 2 + (q - this.pos[1]) / this.scale]; }
  toVoxel(px, py) { return this.inv(this.pos[0] + (px - this.w / 2) * this.scale, this.pos[1] + (py - this.h / 2) * this.scale); }
  size() { const r = this.el.getBoundingClientRect(), d = Math.min(2, devicePixelRatio || 1); this.w = r.width; this.h = r.height; this.d = d; for (const c of [this.gl && this.gl.canvas, this.over]) if (c && (c.width !== Math.round(r.width * d) || c.height !== Math.round(r.height * d))) { c.width = Math.round(r.width * d); c.height = Math.round(r.height * d); } if (this.fitted) this.fit(); }
  fit() {                                                   // everything between the walls of the case in view
    if (!this.w) return; let a = 1e9, b = -1e9, c = 1e9, d = -1e9; const [mx, my] = look.bend ? S[this.s].middle : [MID, MID], R = look.bend ? 3900 : CASE;
    for (let i = 0; i < 96; i++) { const t = i / 96 * 2 * Math.PI, [p, q] = this.fwd(mx + R * Math.cos(t), my + R * Math.sin(t)); a = Math.min(a, p); b = Math.max(b, p); c = Math.min(c, q); d = Math.max(d, q); }
    const [p, q] = this.fwd(mx, my); a = Math.min(a, p); b = Math.max(b, p); c = Math.min(c, q); d = Math.max(d, q);      // the middle of the spiral too, for the fan
    this.scale = Math.max((b - a) / this.w, (d - c) / this.h); this.pos = [(a + b) / 2, (c + d) / 2]; this.fitted = true;
  }
  paint() {
    if (!this.w) return; const gl = this.gl, u = this.u; if (this.whole.hidden !== this.fitted) this.whole.hidden = this.fitted;
    if (gl && this.shown) {
      const [a, b, c, d] = this.turnM(), D = a * d - b * c, w = gl.canvas.width, h = gl.canvas.height, mid = 145 - look.bright, half = 65 * Math.pow(2, -look.contrast / 40);
      gl.viewport(0, 0, w, h); gl.uniform2f(u.res, w, h); gl.uniform2f(u.pos, ...this.pos); gl.uniform2f(u.C, ...this.C); gl.uniform1f(u.scale, this.scale / this.d); gl.uniform1f(u.bend, look.bend ? bendOf() : 0); gl.uniform1f(u.R0, R0);
      gl.uniform1f(u.lo, mid - half); gl.uniform1f(u.hi, mid + half); gl.uniform1f(u.neg, look.neg); gl.uniformMatrix2fv(u.back, false, [d / D, -c / D, -b / D, a / D]);
      gl.uniform1f(u.patchy, 0); gl.uniform4f(u.box, FIELD[0], FIELD[0], FIELD[1], FIELD[1]); gl.bindTexture(gl.TEXTURE_2D, this.base); gl.drawArrays(gl.TRIANGLES, 0, 3);
      gl.uniform1f(u.patchy, 1);
      for (const p of patches) if (p.data && p.s === this.s && p.near === this.near) { let t = this.tex[p.id]; if (!t) t = this.tex[p.id] = { t: gl.createTexture(), v: -1 }; if (t.v !== p.version) { this.upload(t.t, p.data, p.size, p.size); t.v = p.version; } gl.bindTexture(gl.TEXTURE_2D, t.t); gl.uniform4f(u.box, p.x0, p.y0, p.x0 + p.size, p.y0 + p.size); gl.drawArrays(gl.TRIANGLES, 0, 3); }
    }
    const g = this.over.getContext('2d'); g.setTransform(this.d, 0, 0, this.d, 0, 0); g.clearRect(0, 0, this.w, this.h); g.lineJoin = 'round';
    const outline = (x0, y0, n, colour, width) => { g.beginPath(); for (let e = 0; e < 4; e++) for (let i = 0; i < 8; i++) { const f = i / 8, q = [[f, 0], [1, f], [1 - f, 1], [0, 1 - f]][e], [px, py] = this.toScreen(x0 + q[0] * n, y0 + q[1] * n); e || i ? g.lineTo(px, py) : g.moveTo(px, py); } g.closePath(); g.lineWidth = width + 2; g.strokeStyle = 'rgba(0,0,0,.6)'; g.stroke(); g.lineWidth = width; g.strokeStyle = colour; g.stroke(); };
    for (const p of patches) if (p.data && p.s === this.s && p.near === this.near && this.scale > 1.2) outline(p.x0, p.y0, p.size, 'rgba(246,236,219,.55)', 1);
    if (this.place.s === this.s) { const n = SIZE, place = this.place, round = look.bend && Math.hypot(place.x - this.C[0], place.y - this.C[1]) < n; if (!round) outline(place.x - n / 2, place.y - n / 2, n, '#f6ecdb', 2); if (!round && n / this.scale < 14) { const [px, py] = this.toScreen(place.x, place.y); g.beginPath(); g.arc(px, py, 14, 0, 7); g.lineWidth = 2; g.strokeStyle = '#f6ecdb'; g.stroke(); } }
    const mm = [0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50].find(m => m * 1000 / UM / this.scale > 56) || 50, L = mm * 1000 / UM / this.scale;      // scale bar
    g.lineWidth = 5; g.strokeStyle = 'rgba(0,0,0,.6)'; g.beginPath(); g.moveTo(12, this.h - 14); g.lineTo(12 + L, this.h - 14); g.stroke(); g.lineWidth = 3; g.strokeStyle = '#f6ecdb'; g.stroke(); g.font = '700 15px Alegreya, sans-serif'; g.lineWidth = 3; g.strokeStyle = 'rgba(0,0,0,.7)'; g.strokeText(mm + ' mm', 12, this.h - 22); g.fillStyle = '#f6ecdb'; g.fillText(mm + ' mm', 12, this.h - 22);
  }
  zoom(f, px = this.w / 2, py = this.h / 2) { const s = clamp(this.scale / f, 0.12, 60), k = this.scale - s; this.pos = [this.pos[0] + (px - this.w / 2) * k, this.pos[1] + (py - this.h / 2) * k]; this.scale = s; this.fitted = false; follow(this); draw(); settle(this); }
  hands() {                                                 // drag, pinch, twist, tap, double tap, wheel
    const on = new Map(), el = this.el; let start = null, moved = 0, last = 0;
    const at = e => { const r = el.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
    const begin = () => { const p = [...on.values()]; start = { way: '', index: S[this.s].heights.indexOf(this.near), pos: [...this.pos], scale: this.scale, rot: look.rot, mid: p.length > 1 ? [(p[0][0] + p[1][0]) / 2, (p[0][1] + p[1][1]) / 2] : p[0], gap: p.length > 1 ? Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]) : 0, dir: p.length > 1 ? Math.atan2(p[1][1] - p[0][1], p[1][0] - p[0][0]) : 0 }; };
    el.addEventListener('pointerdown', e => { select(this.i); el.setPointerCapture(e.pointerId); on.set(e.pointerId, at(e)); if (on.size === 1) moved = 0; else moved = 99; begin(); });
    el.addEventListener('pointermove', e => {
      if (!on.has(e.pointerId)) return; const q = at(e), o = on.get(e.pointerId); moved += Math.hypot(q[0] - o[0], q[1] - o[1]); on.set(e.pointerId, q); if (moved < 6) return;
      const p = [...on.values()];
      if (p.length === 1 && e.pointerType === 'touch' && this.fitted) {      // a finger on the whole slice: up and down leafs, sideways opens the next scroll
        const dx = p[0][0] - start.mid[0], dy = p[0][1] - start.mid[1], h = S[this.s].heights; start.way = start.way || (Math.abs(dx) > 1.4 * Math.abs(dy) ? 'side' : 'leaf');
        if (start.way === 'side') { if (Math.abs(dx) > 70) { start.way = 'done'; openScroll((this.s + (dx < 0 ? 1 : S.length - 1)) % S.length); } }
        else if (start.way === 'leaf') { const z = h[clamp(start.index + Math.round(dy / 15), 0, h.length - 1)]; if (z !== this.near) { play(false); goTo(this.s, z); } }
        return;
      }
      this.fitted = false;
      if (p.length === 1) this.pos = [start.pos[0] - (p[0][0] - start.mid[0]) * this.scale, start.pos[1] - (p[0][1] - start.mid[1]) * this.scale];
      else { const mid = [(p[0][0] + p[1][0]) / 2, (p[0][1] + p[1][1]) / 2], gap = Math.hypot(p[0][0] - p[1][0], p[0][1] - p[1][1]), s = clamp(start.scale * start.gap / Math.max(20, gap), 0.12, 60); this.scale = s; this.pos = [start.pos[0] + (start.mid[0] - this.w / 2) * start.scale - (mid[0] - this.w / 2) * s, start.pos[1] + (start.mid[1] - this.h / 2) * start.scale - (mid[1] - this.h / 2) * s];
        let t = (Math.atan2(p[1][1] - p[0][1], p[1][0] - p[0][0]) - start.dir) * 180 / Math.PI; t = (t + 540) % 360 - 180; if (Math.abs(t) > 12 || start.twist) { start.twist = true; setTurn(start.rot + t, true); start.pos = this.pos; begin(); start.twist = true; } }
      follow(this); draw();
    });
    const end = e => { if (!on.delete(e.pointerId)) return; if (on.size) return begin(); settle(this); if (moved < 6 && e.type === 'pointerup') { const [px, py] = at(e), now = performance.now(); if (now - last < 320) { this.zoom(2.4, px, py); last = 0; } else { last = now; const v = this.toVoxel(px, py); if (v && !outside(v[1], v[0])) setPlace({ s: this.s, z: this.near, y: Math.round(v[1]), x: Math.round(v[0]), hand: true }, false); else state('There is nothing to rebuild out there. Tap a place inside the slice.'); } } };
    el.addEventListener('pointerup', end); el.addEventListener('pointercancel', end);
    el.addEventListener('wheel', e => { e.preventDefault(); if (e.shiftKey) return leaf(e.deltaY > 0 ? 1 : -1); this.zoom(Math.exp(-clamp(e.deltaY, -120, 120) * (e.ctrlKey ? .01 : .0022)), ...at(e)); }, { passive: false });
  }
}
const R0 = 1500, bendOf = () => 0.985 * Math.pow(look.bend / 100, 0.6);
const fitAll = () => { panes.forEach(p => p.fit()); draw(); note(); };
const follow = p => { if (linked) for (const q of panes) if (q !== p) { q.scale = p.scale; q.pos = [...p.pos]; q.fitted = p.fitted; } };
function settle(p) {                                        // the square follows a zoomed view, so that the buttons, the link and the saved card always mean what is on the screen
  clearTimeout(settle.t); settle.t = setTimeout(() => {
    const q = p.place, v = p.toVoxel(p.w / 2, p.h / 2), [x, y] = p.toScreen(q.x, q.y); note();
    if (p !== pane() || p.fitted || look.bend || !v || outside(v[1], v[0]) || x > 0 && y > 0 && x < p.w && y < p.h || Math.max(Math.abs(v[0] - q.x), Math.abs(v[1] - q.y)) < SIZE / 2) return;
    setPlace({ s: q.s, z: q.z, y: Math.round(v[1]), x: Math.round(v[0]), auto: true }, false);
  }, 250);
}
let due = false; function draw() { if (!due) { due = true; requestAnimationFrame(() => { due = false; for (const p of panes) p.paint(); }); } }

// ------------------------------------------------------------------ what is shown
const pane = () => panes[active];
function select(i) { if (i === active) return; active = i; place = pane().place; panes.forEach((p, k) => p.el.classList.toggle('on', k === i)); marks(); refresh(); }
function marks() {                                          // shelf, X-ray strip and line follow the active pane
  const p = pane(), c = S[p.s]; [...$('shelf').children].forEach((b, i) => b.setAttribute('aria-current', i === p.s));
  if ($('ray').dataset.s !== c.name) { $('ray').src = c.side; $('ray').dataset.s = c.name; }
  const f = p.near / c.tall, h = $('strip').clientHeight; $('line').style.top = clamp(f * h - 1, 0, h - 3) + 'px'; $('tag').textContent = mm(p.near) + ' mm'; $('tag').style.top = clamp(f * h + (f > .9 ? -28 : 8), 2, h - 26) + 'px';
  $('strip').setAttribute('aria-valuemin', mm(c.heights[0])); $('strip').setAttribute('aria-valuemax', mm(c.heights.at(-1))); $('strip').setAttribute('aria-valuenow', mm(p.near));
}
const last = [];                                            // the square in every scroll that was open
function goTo(s, z) {                                       // another height; the square goes along
  const p = pane(), near = nearest(S[s], z); setPlace({ ...p.place, s, z: near });
}
function openScroll(s) {                                    // at the place where one was in it before
  play(false); const now = performance.now(), [z, y, x] = S[s].place; if (pane().near !== undefined && s !== pane().s) { if (now - (openScroll.t || 0) > 1500) mark({}); openScroll.t = now; }
  setPlace({ ...(last[s] || { s, z, y, x }) }); fitAll();
}
function warm(s, z) { const c = S[s], i = c.heights.indexOf(z); clearTimeout(warm.t); warm.t = setTimeout(() => { for (const k of [i - 1, i + 1]) if (c.heights[k] !== undefined) pic(c.name, c.heights[k], false); for (const h of c.heights) pic(c.name, h, true); }, 350); }
function leaf(d) { const p = pane(), h = S[p.s].heights, i = clamp(h.indexOf(p.near) + d, 0, h.length - 1); goTo(p.s, h[i]); return i; }
function setPlace(p, move = true) {                         // moves the square of the active pane, and the picture if the height or the scroll is new
  const q = pane(); place = last[p.s] = q.place = p; if (move) { q.show(p.s, p.z); warm(p.s, q.near); } q.recentre();
  if (linked) for (const o of panes) if (o !== q && o.s === p.s) { o.place = { ...p, z: o.place.z }; o.recentre(); }
  marks(); refresh(); draw();
}
function setTurn(v, quiet) { const keep = panes.map(p => p.inv(...p.pos)); look.rot = ((v + 540) % 360) - 180; panes.forEach((p, i) => { if (keep[i]) p.pos = p.fwd(...keep[i]); if (p.fitted) p.fit(); }); $('turn').value = look.rot; if (!quiet) draw(); }

// ------------------------------------------------------------------ address and back button
const address = () => { const p = pane(), q = p.place; return '#' + [S[q.s].name, q.z, q.y, q.x].join('-') + (p.fitted || look.bend ? '' : `-${+(Math.min(p.w, p.h) * p.scale * UM / 1000).toPrecision(2)}mm`); };      // zoomed in: with the width of the view
function mark(step) { clearTimeout(note.t); try { history.replaceState(history.state, '', address()); if (step) history.pushState(step, '', address()); } catch { /* not allowed in some frames */ } }      // step: the back button leads back to here
function note() { clearTimeout(note.t); note.t = setTimeout(mark, 300); }
let lost = {};                                              // said once, for an address that leads nowhere
function arrive() { const no = fromHash(); if (no !== true && pane().near === undefined) openScroll(0); if (no && no !== true) { lost = { at: place, words: no }; refresh(); } }
function fromHash() {                                       // #PHerc1212, #PHerc1212-13511-4500-4000, or with the width of the view, -8mm.  '' if there is no address, a sentence if it leads nowhere
  const h = location.hash; if (h.length < 2) return ''; if (h === address()) return true;
  const m = /^#(?:PHerc\.?)?(\d+)(?:-(-?\d+)-(-?\d+)-(-?\d+)(?:-([\d.]+)mm)?)?$/i.exec(h), s = m ? S.findIndex(c => +c.name.slice(5) === +m[1]) : -1;
  if (s < 0) return `This address leads nowhere: ${h.slice(0, 40)}. The page has ${S.map(c => title(c).slice(7)).sort((a, b) => a - b).join(', ')}.`;
  if (!m[2]) { openScroll(s); return true; }
  const c = S[s], q = { s, z: clamp(+m[2], c.z0, c.z1), y: clamp(+m[3], 0, 8191), x: clamp(+m[4], 0, 8191) }; setPlace(q); fitAll();
  const p = pane(); if (+m[5] && p.w) { p.scale = clamp(m[5] * 1000 / UM / Math.min(p.w, p.h), .12, 60); p.pos = p.fwd(q.x, q.y); p.fitted = false; follow(p); draw(); } return true;
}

// ------------------------------------------------------------------ the panel below
function state(words, label, act) { const e = $('state'); e.textContent = words; if (label) { const b = document.createElement('button'); b.type = 'button'; b.className = 'inline'; b.textContent = label; b.onclick = act; e.append(' ', b); } }
function refresh(words) {                                   // everything that depends on the square: fields, address, commands, button, text
  const p = place, c = S[p.s], near = pane().near, here = job && same(job.at, p), ready = patches.find(q => q.done && same(q.at, p)), air = !job && !ready && onlyAir(p);
  $('name').textContent = title(c); for (const k of ['z', 'y', 'x']) if (document.activeElement !== $(k) || $(k).value === '') $(k).value = p[k];
  $('note').textContent = Math.abs(p.z - near) > 1 ? `The picture behind the square is from z ${text(near)}.` : '';
  note(); const at = `${p.z} ${p.y} ${p.x}`; $('there').textContent = `${title(c)}, z ${p.z}, y ${p.y}, x ${p.x}. All coordinates are in voxels of 7.91 µm.`; $('c1').textContent = `scrollrebuild look ${c.name} --at ${at}`; $('c2').textContent = `scrollrebuild block ${c.name} --at ${at} --size 256 1024 1024 --out ${c.name}_${p.z}.zarr`;
  const { mb } = cost(); $('bar').hidden = !here; $('go').classList.toggle('stop', !!here); $('go').disabled = !!ready || air;
  $('go').textContent = here ? 'Stop' : ready ? 'Rebuilt' : air ? 'Only air here' : job ? `Rebuild this spot instead (${mb} MB)` : `Rebuild this spot (${mb} MB)`;
  if (words) state(words);
  else if (job) job.say();
  else if (ready) state(ready.said);
  else if (air) state('There is only air in the square. Tap a place on the papyrus, where the fine lines are.');
  else if (lost.at === p) state(lost.words);
  else state(`Every fine line is a layer of papyrus. The button rebuilds the square, 4 mm wide, four times sharper from ${mb} MB of raw X-ray frames. That takes about a minute on a fast connection.`);
}
function backdrop(p, n) {                                   // the square as the slice picture shows it, n x n values, or null while the picture is still on its way
  const e = pics.get(S[p.s].name + '/' + nearest(S[p.s], p.z)); if (!e || !e.ok) return null; const k = e.im.naturalWidth / (FIELD[1] - FIELD[0]), c = backdrop.c || (backdrop.c = document.createElement('canvas')), g = c.getContext('2d', { willReadFrequently: true });
  c.width = c.height = n; g.imageSmoothingQuality = 'high'; g.drawImage(e.im, (p.x - SIZE / 2 - FIELD[0]) * k, (p.y - SIZE / 2 - FIELD[0]) * k, SIZE * k, SIZE * k, 0, 0, n, n); const d = g.getImageData(0, 0, n, n).data, o = new Uint8Array(n * n); for (let i = 0; i < o.length; i++) o[i] = d[4 * i]; return o;
}
const outside = (y, x) => Math.hypot(y - MID, x - MID) > 4400;
function onlyAir(p) { if (outside(p.y, p.x)) return true; const b = backdrop(p, 128); return !!b && b.reduce((n, v) => n + (v > 110), 0) < 160; }      // under 1% of the square is denser than air

// ------------------------------------------------------------------ live rebuild
const core = scrollCore();
function cost() { try { const plan = core.makePlan(S[place.s].geo, place.z, place.y, place.x, SIZE); return { mb: Math.round(core.readingList(plan, every()).reduce((s, i) => s + core.bytes(plan.tiles[i.k]), 0) / 5e7) * 50 || 50 }; } catch { return { mb: 250 }; } }
const every = () => navigator.connection && (navigator.connection.saveData || navigator.connection.type === 'cellular') ? 2 : 1;       // on a metered connection half of the frames
function workerBody() {
  const core = scrollCore(); let plan, list, cals, builder, hosts, stop = false, turn = 0;
  // 'no-store': with its cache on, a browser reads one file with one request at a time, and the frames of a tile are one file
  const get = async (key, a, b) => { for (let n = 0; ; n++) { if (stop) throw Error('stopped'); try { const r = await fetch(hosts[turn++ % hosts.length] + key, { cache: 'no-store', headers: { Range: `bytes=${a}-${b}` } }); if (r.status !== 206) throw Error('HTTP ' + r.status); const d = await r.arrayBuffer(); if (d.byteLength !== b - a + 1) throw Error('short read'); return new Uint16Array(d); } catch (e) { if (n > 4 || stop) throw e; await new Promise(f => setTimeout(f, 250 * 2 ** n)); } } };
  const send = done => { if (done) builder.flush(); postMessage({ t: 'part', done, near: builder.near, far: builder.far, count: builder.count, sum: builder.sum }); };
  onmessage = async ({ data: m }) => {
    try {
      if (m.t === 'stop') { stop = true; return; }
      if (m.t === 'plan') { hosts = m.hosts; turn = m.w; plan = core.makePlan(m.geo, m.z, m.y, m.x, m.size); list = core.readingList(plan, m.every).filter((_, i) => i % m.of === m.w); if (m.w === 0) { const c = await Promise.all(plan.tiles.map(async t => { const all = await Promise.all([...core.DARKS, ...core.FLATS].map(async f => { const d = await get(t.key, ...core.place(t, f)); postMessage({ t: 'read', n: d.byteLength }); return d; })); return core.calibrate(t, all.slice(0, core.DARKS.length), all.slice(core.DARKS.length)); })); postMessage({ t: 'cals', cals: c }); } return; }
      if (m.t === 'cals') {
        cals = m.cals; builder = new core.Builder(plan, cals); let next = 0, seen = performance.now();
        await Promise.all(Array.from({ length: m.lanes }, async () => { while (next < list.length && !stop) { const i = list[next++], t = plan.tiles[i.k], raw = await get(t.key, ...core.place(t, 200 + i.v)); if (stop) return; builder.add(i, raw); postMessage({ t: 'read', n: raw.byteLength, view: 1 }); if (performance.now() - seen > 500) { seen = performance.now(); send(false); } } }));
        send(true);
      }
    } catch (e) { postMessage({ t: 'error', why: String(e && e.message || e) }); }
  };
}
let blob = null;
function startJob() {
  const c = S[place.s], p = { ...place }, ev = every(), plan = core.makePlan(c.geo, p.z, p.y, p.x, SIZE), list = core.readingList(plan, ev), W = clamp((navigator.hardwareConcurrency || 4) - 1, 1, 4), n = SIZE * SIZE, t0 = performance.now(), back = backdrop(p, SIZE);
  if (plan.outside) return state(`The scan does not reach this height. ${title(c)} goes from z ${text(c.z0)} to ${text(c.z1)}.`);
  if (job) job.stop();
  const patch = { id: Math.random(), at: p, s: p.s, near: nearest(c, p.z), x0: plan.x0, y0: plan.y0, size: SIZE, version: 0, data: null, done: false }; patches = patches.filter(q => !same(q.at, p)); patches.push(patch); if (patches.length > 24) patches.shift();
  blob = blob || URL.createObjectURL(new Blob([scrollCore.toString(), '\n(', workerBody.toString(), ')()'], { type: 'text/javascript' }));
  const total = list.length + 35 * 3, filter = core.makeFilter(plan), parts = [], workers = []; let read = 0, got = 0, views = 0, ended = 0, over = false;
  const end = said => { if (over) return; over = true; workers.forEach(w => { w.postMessage({ t: 'stop' }); setTimeout(() => w.terminate(), 50); }); job = null; const here = same(p, place); refresh(here ? said : ''); if (!here && patch.done) state(`${title(c)} at z ${text(p.z)} is ready.`, 'Show it', show); draw(); };
  const drop = () => { patches = patches.filter(q => q !== patch); }, show = () => { setPlace(p); flyTo(pane(), p.x, p.y, SIZE / (Math.min(pane().w, pane().h) * .62)); };
  job = {
    at: p,
    stop() { drop(); end('Stopped. The slice is as it was.'); },
    say() {
      $('bar').firstElementChild.style.width = (got / total * 100).toFixed(1) + '%'; if (!same(p, place)) return state(`Still rebuilding ${title(c)} at z ${text(p.z)}, ${Math.floor(got / total * 100)}% done.`, 'Show it', show);
      const sec = (performance.now() - t0) / 1000, left = got > 60 && sec > 3 ? Math.ceil((total - got) / got * sec / 5) * 5 : 0;
      state(views ? `${text(views)} of ${text(list.length)} raw X-ray frames read, ${(read / 1e6).toFixed(0)} MB. The square gets sharper with every frame.${left ? ` About ${left} seconds left.` : ''}` : 'Reading how the detector looks without a scroll in front of it.');
    },
  };
  const mix = () => {
    const near = [new Float32Array(n), new Float32Array(n)], far = new Float32Array(n), count = [0, 0], sum = [0, 1].map(k => new Float64Array(plan.tiles[k].b - plan.tiles[k].a));
    for (const q of parts) if (q) { for (const k of [0, 1]) { const a = near[k], b = q.near[k]; for (let i = 0; i < n; i++) a[i] += b[i]; count[k] += q.count[k]; for (let i = 0; i < sum[k].length; i++) sum[k][i] += q.sum[k][i]; } for (let i = 0; i < n; i++) far[i] += q.far[i]; }
    if (count[0] + count[1] < 40) return; let im = core.picture(plan, near, far, count, core.ringPicture(plan, sum, count, filter));
    // Few frames give a noisy picture: until about half of them are there it is softened, and mixed with the slice picture that was there before.
    const share = (count[0] + count[1]) / Math.max(1, plan.tiles[0].nearCount + plan.tiles[1].nearCount) * ev, f = clamp((share - .03) / .5, 0, 1), w = back ? f * f * (3 - 2 * f) : 1; im = soften(im, SIZE, share > .95 ? 0 : clamp(0.55 / Math.sqrt(share) - .2, .3, 2.6));
    const out = new Uint8Array(n); for (let i = 0; i < n; i++) { const v = clamp((im[i] - LOW) / SPAN * 255, 0, 255); out[i] = w < 1 ? w * v + (1 - w) * back[i] : v; } patch.data = out; patch.version++; draw();
  };
  for (let w = 0; w < W; w++) {
    const k = new Worker(blob); workers.push(k); k.onerror = e => { drop(); end('The rebuild could not start: ' + e.message); };
    k.onmessage = ({ data: m }) => {
      if (over) return;
      if (m.t === 'read') { read += m.n; got++; if (m.view) views++; const now = performance.now(); if (now - (mix.said || 0) > 200) { mix.said = now; job.say(); } }
      else if (m.t === 'cals') workers.forEach(q => q.postMessage({ t: 'cals', cals: m.cals, lanes: Math.ceil(24 / W) }));
      else if (m.t === 'part') { parts[w] = m; if (m.done) ended++; const now = performance.now(); if (ended === W || now - (mix.t || 0) > 450) { mix(); mix.t = performance.now(); } if (ended === W) { patch.done = true; patch.said = `Rebuilt here from ${text(views)} raw X-ray frames (${(read / 1e6).toFixed(0)} MB) in ${((performance.now() - t0) / 1000).toFixed(0)} seconds. The square is 4 mm wide, 7.91 µm a pixel. The bright bands are layers of papyrus, seen on edge.`; store(); end(patch.said); } }
      else if (m.t === 'error') { drop(); end(/fetch|load|network/i.test(m.why) ? blocked() : 'The rebuild stopped: ' + m.why + '. Try again.'); }
    };
    k.postMessage({ t: 'plan', geo: c.geo, z: p.z, y: p.y, x: p.x, size: SIZE, every: ev, w, of: W, hosts: HOSTS });
  }
  $('bar').firstElementChild.style.width = 0; refresh();
  const q = pane(); if (SIZE / q.scale < q.w * .3) flyTo(q, p.x, p.y, SIZE / (Math.min(q.w, q.h) * .62));
}
function store() {                                          // the last squares survive a reload, until the tab is closed
  const t = patches.filter(p => p.done).slice(-6).map(p => ({ ...p, data: btoa(Array.from({ length: Math.ceil(p.data.length / 8192) }, (_, i) => String.fromCharCode(...p.data.subarray(i * 8192, (i + 1) * 8192))).join('')) }));
  while (t.length) try { return sessionStorage.setItem('squares', JSON.stringify(t)); } catch { t.shift(); }
}
function restore() { try { for (const p of JSON.parse(sessionStorage.getItem('squares') || '[]')) patches.push({ ...p, data: Uint8Array.from(atob(p.data), c => c.charCodeAt(0)) }); } catch { /* not allowed in some frames */ } }
const blocked = () => navigator.onLine === false ? 'You are offline. The slices stay, the rebuild needs the network.' : 'This page is not allowed to read the raw frames from here. Opened from its own address it is.';
function soften(a, n, s) { if (s < .2) return a; const r = Math.ceil(3 * s), g = Array.from({ length: r + 1 }, (_, i) => Math.exp(-i * i / 2 / s / s)), sum = g[0] + 2 * g.slice(1).reduce((p, q) => p + q, 0), t = new Float32Array(n * n), o = new Float32Array(n * n);
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) { let v = g[0] * a[y * n + x]; for (let i = 1; i <= r; i++) v += g[i] * (a[y * n + Math.max(0, x - i)] + a[y * n + Math.min(n - 1, x + i)]); t[y * n + x] = v / sum; }
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) { let v = g[0] * t[y * n + x]; for (let i = 1; i <= r; i++) v += g[i] * (t[Math.max(0, y - i) * n + x] + t[Math.min(n - 1, y + i) * n + x]); o[y * n + x] = v / sum; } return o; }
function flyTo(q, x, y, scale) { const p0 = [...q.pos], s0 = q.scale, p1 = q.fwd(x, y), t0 = performance.now(), T = still ? 1 : 900; q.fitted = false; const step = () => { const f = clamp((performance.now() - t0) / T, 0, 1), e = f * f * (3 - 2 * f); q.scale = s0 * Math.pow(scale / s0, e); const g = s0 === scale ? e : (q.scale - s0) / (scale - s0); q.pos = [p0[0] + (p1[0] - p0[0]) * g, p0[1] + (p1[1] - p0[1]) * g]; follow(q); draw(); if (f < 1) requestAnimationFrame(step); else note(); }; step(); }

// ------------------------------------------------------------------ controls
function layout() { const tall = Math.max(...S.map(c => c.tall)), H = innerWidth < 861 ? 74 : clamp(innerHeight * .155, 76, 180); [...$('shelf').querySelectorAll('img')].forEach((im, i) => im.style.height = H * S[i].tall / tall + 'px'); const both = panes.length > 1; document.body.classList.toggle('two', both); $('two').setAttribute('aria-pressed', both); $('link').hidden = !both; for (const p of panes) p.size(); marks(); draw(); }
function two() {                                           // a second picture beside the first: the same scroll, a little further down
  if (panes.length > 1) return closePane(panes[1 - active]); const p = new Pane(1), a = panes[0], h = S[a.s].heights; panes.push(p); $('panes').append(p.el); Object.assign(p, { scale: a.scale, fitted: a.fitted }); layout();
  const z = h[clamp(h.indexOf(a.near) + 4, 0, h.length - 1)]; p.place = { ...a.place, z }; p.show(a.s, z); p.C = p.centre(); p.fitted = a.fitted; p.pos = [...a.pos]; if (p.fitted) p.fit(); a.el.classList.add('on'); layout();
}
function closePane(p) { if (panes.length < 2) return; p.el.remove(); if (p.gl) p.gl.getExtension('WEBGL_lose_context')?.loseContext(); panes = panes.filter(q => q !== p); panes[0].i = active = 0; place = panes[0].place; layout(); refresh(); }
function play(on) { clearInterval(playing); playing = 0; $('play').textContent = on ? 'Pause' : 'Play'; if (!on) return; let d = 1; const c = S[pane().s]; if (pane().near === c.heights.at(-1)) goTo(pane().s, c.heights[0]); playing = setInterval(() => { const h = S[pane().s].heights, i = leaf(d); if (i === h.length - 1) d = -1; if (i === 0) d = 1; }, 260); }
function savePicture() {                                    // a card to keep or to post: X-ray, slice, where it is and whose data it is
  const N = panes.length, side = N > 1 ? 1000 : 1240, ray = 210, foot = 158, W = ray + N * (side + 6), H = side + foot, c = document.createElement('canvas'), g = c.getContext('2d'), q = pane(), s = S[place.s]; c.width = W; c.height = H;
  g.fillStyle = '#9a2f20'; g.fillRect(0, 0, W, H); g.globalCompositeOperation = 'multiply'; if ($('ray').complete) g.drawImage($('ray'), 0, 0, ray, side); g.globalCompositeOperation = 'source-over';
  const at = q.near / s.tall * side; g.fillStyle = '#f6ecdb'; g.fillRect(0, at - 2, ray, 5); g.beginPath(); g.moveTo(ray, at - 15); g.lineTo(ray, at + 15); g.lineTo(ray - 16, at); g.fill();
  panes.forEach((p, i) => {
    const d = 2, was = { scale: p.scale, pos: p.pos, fitted: p.fitted }, k = Math.min(p.w, p.h) * d / side; for (const v of [p.gl.canvas, p.over]) v.width = v.height = side; p.w = p.h = side / d; p.d = d; if (p.fitted) p.fit(); else p.scale *= k; p.paint();
    const x = ray + 6 + i * (side + 6); g.drawImage(p.gl.canvas, x, 0); g.drawImage(p.over, x, 0); if (N > 1) { g.font = '700 30px Alegreya, sans-serif'; g.lineWidth = 6; g.strokeStyle = '#000'; g.fillStyle = '#f6ecdb'; g.strokeText(p.cap.textContent, x + 18, 40); g.fillText(p.cap.textContent, x + 18, 40); }
    Object.assign(p, was); p.size(); Object.assign(p, was);
  });
  draw(); g.fillStyle = '#5e1a11'; g.fillRect(0, side, W, foot); g.fillStyle = '#f6ecdb'; g.font = '800 54px Alegreya, sans-serif'; g.fillText(title(s), 24, side + 62); const w = g.measureText(title(s)).width;
  g.font = '27px Alegreya, sans-serif'; g.fillText(`${mm(place.z)} mm along the scroll  (z ${place.z}  y ${place.y}  x ${place.x})`, 24 + w + 26, side + 60); g.font = '25px Alegreya, sans-serif'; g.fillText('X-ray data: Vesuvius Challenge, CC BY-NC 4.0. Rebuilt from the raw frames with scrollrebuild.', 24, side + 105);
  g.fillText(location.host + location.pathname, 24, side + 140);
  c.toBlob(b => { const f = new File([b], `${s.name}_z${place.z}_y${place.y}_x${place.x}.png`, { type: 'image/png' }); if (matchMedia('(pointer:coarse)').matches && navigator.canShare && navigator.canShare({ files: [f] })) return navigator.share({ files: [f] }).catch(() => {}); const a = document.createElement('a'); a.href = URL.createObjectURL(b); a.download = f.name; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 5000); });
}
async function copy(value, button) { const was = button.textContent; try { await navigator.clipboard.writeText(value); button.textContent = 'Copied'; } catch { const t = document.createElement('textarea'); t.value = value; (document.querySelector('dialog[open]') || document.body).append(t); t.select(); button.textContent = document.execCommand('copy') ? 'Copied' : 'Not allowed here'; t.remove(); } setTimeout(() => button.textContent = was, 1400); }
function shelf() { for (const [i, c] of S.entries()) { const b = document.createElement('button'), im = new Image(), t = document.createElement('span'); b.type = 'button'; b.title = `${title(c)}, ${mm(c.z1 - c.z0)} mm high`; im.src = c.side; im.alt = 'X-ray of ' + title(c) + ' from the side'; t.textContent = c.name.replace('PHerc', '').replace(/^0/, ''); b.append(im, t); b.onclick = () => openScroll(i); $('shelf').append(b); } }
{
  shelf(); panes.push(new Pane(0)); $('panes').append(panes[0].el);
  const strip = $('strip'); let drag = false; const pull = e => { const r = strip.getBoundingClientRect(), c = S[pane().s], n = nearest(c, (e.clientY - r.top) / r.height * c.tall); if (n !== pane().near) goTo(pane().s, n); };
  strip.addEventListener('pointerdown', e => { drag = true; play(false); strip.setPointerCapture(e.pointerId); pull(e); }); strip.addEventListener('pointermove', e => drag && pull(e)); for (const t of ['pointerup', 'pointercancel']) strip.addEventListener(t, () => drag = false);
  strip.addEventListener('wheel', e => { e.preventDefault(); leaf(e.deltaY > 0 ? 1 : -1); }, { passive: false });
  $('up').onclick = () => { play(false); leaf(-1); }; $('down').onclick = () => { play(false); leaf(1); }; $('play').onclick = () => play(!playing);
  $('turn').oninput = e => setTurn(+e.target.value); $('bend').oninput = e => { const was = look.bend, keep = panes.map(p => p.fitted || !was ? null : p.inv(...p.pos)); look.bend = +e.target.value; panes.forEach((p, i) => { const k = keep[i]; if (!look.bend || !k || Math.hypot(k[0] - p.C[0], k[1] - p.C[1]) < 400) p.fit(); else p.pos = p.fwd(...k); }); draw(); note(); };      // opened and closed as a whole, in between a zoomed view stays where it is
  for (const k of ['bright', 'contrast']) $(k).oninput = e => { look[k] = +e.target.value; draw(); };
  $('mirror').onclick = () => { const keep = panes.map(p => p.inv(...p.pos)); look.mir = -look.mir; panes.forEach((p, i) => { if (keep[i]) p.pos = p.fwd(...keep[i]); if (p.fitted) p.fit(); }); $('mirror').setAttribute('aria-pressed', look.mir < 0); draw(); };
  $('negative').onclick = () => { look.neg = 1 - look.neg; $('negative').setAttribute('aria-pressed', !!look.neg); draw(); };
  $('fit').onclick = fitAll;
  $('reset').onclick = () => { Object.assign(look, { rot: 0, mir: 1, bend: 0, bright: 0, contrast: 0, neg: 0 }); for (const k of ['turn', 'bend', 'bright', 'contrast']) $(k).value = 0; $('mirror').setAttribute('aria-pressed', false); $('negative').setAttribute('aria-pressed', false); fitAll(); };
  $('two').onclick = two; $('link').onclick = () => { linked = !linked; $('link').setAttribute('aria-pressed', linked); if (linked) follow(pane()); draw(); };
  let pressed = 0; $('go').onclick = () => { const now = performance.now(); if (now - pressed < 900) return; pressed = now; if (job && same(job.at, place)) return job.stop(); mark({}); startJob(); };      // a double tap must not start and stop
  $('share').onclick = e => copy(location.href.split('#')[0] + address(), e.target);
  for (const b of document.querySelectorAll('[data-copy]')) b.onclick = () => copy($(b.dataset.copy).textContent, b);
  const adjust = on => { document.body.classList.toggle('adjust', on); layout(); }; $('view').onclick = () => { adjust(true); mark({ open: 'tools' }); }; $('done').onclick = () => { adjust(false); shut('tools'); };
  const narrow = matchMedia('(max-width:860px),(max-height:500px)'), dock = () => { (narrow.matches ? document.body : $('stage')).append($('tools')); adjust(false); shut('tools'); }; narrow.addEventListener('change', dock);
  $('save').onclick = savePicture;
  for (const k of ['z', 'y', 'x']) $(k).onchange = () => { const c = S[place.s], v = (id, a, b) => $(id).value === '' ? place[id] : clamp(Math.round(+$(id).value) || 0, a, b), q = { ...place, z: v('z', c.z0, c.z1), y: v('y', 0, 8191), x: v('x', 0, 8191), hand: true }, cut = +$(k).value !== q[k], w = pane(); $(k).blur(); setPlace(q); if (!w.fitted && !look.bend) flyTo(w, q.x, q.y, w.scale); if (cut) state(`${title(c)} has z from ${text(c.z0)} to ${text(c.z1)}, y and x from 0 to 8,191.`); };
  // the back button closes a text or a panel first, then goes back to the place before, and never drops a rebuilt square without a word
  let own = false; const shut = name => { if (history.state && history.state.open === name) { own = true; history.back(); } }, info = $('info');
  for (const [button, name] of [['about', 'info'], ['cmd', 'commands']]) { const d = $(name); $(button).onclick = () => { play(false); d.showModal(); d.scrollTop = 0; mark({ open: name }); }; d.addEventListener('click', e => { if (e.target === d) d.close(); }); d.addEventListener('close', () => shut(name)); }
  addEventListener('popstate', () => {
    clearTimeout(note.t); const d = document.querySelector('dialog[open]'), tools = document.body.classList.contains('adjust');
    if (own) own = false; else if (d) d.close(); else if (tools) adjust(false); else { if (location.hash === address() && (job || patches.length)) state(`Go back once more to leave this page.${job ? ' The rebuild stops then.' : ''}`); return; } mark();
  });
  addEventListener('beforeunload', e => { if (job) e.preventDefault(); });
  $('repo').href = window.REPO; $('c0').textContent = window.INSTALL; $('trust').textContent = window.TRUST;
  for (const q of window.STARTS) { const li = document.createElement('li'), b = document.createElement('button'), s = S.findIndex(c => c.name === q.at[0]); b.type = 'button'; b.className = 'start'; b.textContent = q.title; b.onclick = () => { try { history.replaceState({}, ''); } catch { /* not allowed in some frames */ } info.close(); play(false); setPlace({ s, z: q.at[1], y: q.at[2], x: q.at[3] }); fitAll(); flyTo(pane(), q.at[3], q.at[2], 2.2); }; li.append(b, ' ' + q.why); $('starts').append(li); }
  addEventListener('keydown', e => { if (/INPUT|TEXTAREA/.test(e.target.tagName) && e.target.type !== 'range' || $('info').open || e.metaKey || e.ctrlKey || e.altKey) return; const k = e.key;
    if (e.target.type === 'range' && /^Arrow/.test(k)) return;
    if (k === 'ArrowUp' || k === 'PageUp') leaf(-1); else if (k === 'ArrowDown' || k === 'PageDown') leaf(1); else if (k === 'ArrowLeft' || k === 'ArrowRight') { const s = (pane().s + (k === 'ArrowRight' ? 1 : S.length - 1)) % S.length; $('shelf').children[s].click(); } else if (k === '+' || k === '=') pane().zoom(1.4); else if (k === '-') pane().zoom(1 / 1.4); else if (k === 'r') setTurn(look.rot + 15); else if (k === 'R') setTurn(look.rot - 15); else if (k === 'm') $('mirror').click(); else if (k === '0') $('fit').click(); else return; e.preventDefault(); });
  addEventListener('hashchange', arrive); new ResizeObserver(() => layout()).observe($('stage'));
  restore(); panes[0].size(); arrive();
  dock(); document.fonts && document.fonts.ready.then(draw);
}
}
