// Point at a place on a part: what it is, how large, how far to the next, or tell Claude about it. And cut the part open to look inside.
const mm = (v) => `${+v.toFixed(v < 10 ? 2 : 1)} mm`, inch = (v) => `${mm(v)} (${(v / 25.4).toFixed(v < 25.4 ? 3 : 2)} in)`;
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], less = (a, b) => a.map((v, i) => v - b[i]), cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], unit = (a) => { const l = Math.hypot(...a) || 1; return a.map((v) => v / l); };

// What the chosen triangles of a side make together. All in the part's own millimetres.
export function known(p, set) {
  const tri = [...set].map((t) => [0, 3, 6].map((k) => [p[t * 9 + k], p[t * 9 + k + 1], p[t * 9 + k + 2]])), faces = tri.map(([a, b, c]) => { const n = cross(less(b, a), less(c, a)); return { n: unit(n), size: Math.hypot(...n), mid: a.map((v, i) => (v + b[i] + c[i]) / 3) }; }).filter((f) => f.size > 1e-9);
  if (!faces.length) return { kind: 'curved', text: 'A curved side' };
  const first = faces.reduce((a, b) => (b.size > a.size ? b : a)), all = tri.flat();
  if (faces.every((f) => dot(f.n, first.n) > .999)) { // the smallest box around it, laid along one of its own edges
    let best = null; const step = Math.ceil(tri.length / 300);
    for (let i = 0; i < tri.length; i += step) for (let k = 0; k < 3; k++) { const e = less(tri[i][(k + 1) % 3], tri[i][k]); if (Math.hypot(...e) < 1e-6) continue;
      const u = unit(e), v = cross(first.n, u); let a = Infinity, b = -Infinity, c = Infinity, d = -Infinity; for (const q of all) { const x = dot(q, u), y = dot(q, v); if (x < a) a = x; if (x > b) b = x; if (y < c) c = y; if (y > d) d = y; }
      if (!best || (b - a) * (d - c) < best[0] * best[1] - 1e-9) best = [b - a, d - c]; }
    return { kind: 'flat', n: first.n, at: first.mid, text: `A flat side, ${best.sort((a, b) => b - a).map((v) => +v.toFixed(2)).join(' x ')} mm` };
  }
  const other = faces.reduce((a, b) => (Math.abs(dot(b.n, first.n)) < Math.abs(dot(a.n, first.n)) ? b : a)), axis = unit(cross(first.n, other.n));
  if (faces.every((f) => Math.abs(dot(f.n, axis)) < .02)) { // round about one axis: the circle through its corners, by least squares
    const u = first.n, v = cross(axis, u), flat = all.map((q) => [dot(q, u), dot(q, v)]), m = [0, 1].map((i) => flat.reduce((s, q) => s + q[i], 0) / flat.length);
    let a = 0, b = 0, c = 0, d = 0, e = 0; for (const q of flat) { const x = q[0] - m[0], y = q[1] - m[1], z = x * x + y * y; a += x * x; b += x * y; c += y * y; d += x * z; e += y * z; }
    const det = 2 * (a * c - b * b), x = (d * c - e * b) / det, y = (e * a - d * b) / det, far = flat.map((q) => Math.hypot(q[0] - m[0] - x, q[1] - m[1] - y)), r = far.reduce((s, w) => s + w, 0) / far.length;
    if (det > 1e-9 && far.every((w) => Math.abs(w - r) < .02 + r * .01)) {
      const mid = [0, 1, 2].map((i) => (m[0] + x) * u[i] + (m[1] + y) * v[i]), turns = flat.map((q) => Math.atan2(q[1] - m[1] - y, q[0] - m[0] - x)).sort((s, t) => s - t), gap = Math.max(turns[0] + 2 * Math.PI - turns.at(-1), ...turns.slice(1).map((t, i) => t - turns[i]));
      const hole = dot(first.n, less(first.mid, mid)) < 0, whole = gap < 1.6;
      return { kind: 'round', axis, at: mid, text: whole ? `${hole ? 'A round hole' : 'A round side'}, ${inch(2 * r)} across` : `A rounded ${hole ? 'inside' : 'outside'} edge, radius ${mm(r)}` };
    }
  }
  return { kind: 'curved', text: 'A curved side' };
}

// From one place to another: across, if the two sides face each other; from the middle of what is round; or else straight.
export function apart(a, b) {
  const way = less(b.at, a.at), off = (axis) => Math.hypot(...less(way, axis.map((v) => v * dot(way, axis))));
  if (a.kind === 'flat' && b.kind === 'flat' && Math.abs(dot(a.n, b.n)) > .9995) { const d = Math.abs(dot(way, a.n)); if (d > .005) return `${inch(d)} between these two sides`; }
  if (a.kind === 'round' && b.kind === 'round' && Math.abs(dot(a.axis, b.axis)) > .999) { const d = off(a.axis); return d > .005 ? `${inch(d)} from centre to centre` : 'They have the same centre'; }
  const [r, f] = a.kind === 'round' ? [a, b] : [b, a];
  if (r.kind === 'round' && f.kind === 'flat' && Math.abs(dot(r.axis, f.n)) < .02) return `${inch(Math.abs(dot(way, f.n)))} from the centre to that side`;
  return `About ${inch(Math.hypot(...less(b.point, a.point)))} apart, where you tapped`;
}

const FROM = [['From the front', [0, -1, 0]], ['Side', [-1, 0, 0]], ['Top', [0, 0, 1]]];
export function Look({ view, box, el, button, side, laid, redraw, leave, tell }) {
  const head = (t) => el('div', 'row', null, el('b', '', t), button('back', 'Back to the part', leave));
  const place = (b, one) => [b.at[0] + one.mid[0], b.at[1] + one.mid[1], b.at[2]];
  function point(p) {
    const me = { kind: 'point', name: p.name, run: p.run, turns: 0, found: [] }; let stage = null, snap = null;
    const next = () => { me.turns++; return redraw(); };
    me.scene = (one) => { stage = one; return [...one.bodies.map((b, i) => ({ id: `point part ${i}`, points: b.points, at: place(b, one), picks: true })), ...me.found.map((f) => ({ id: `point side ${f.turn}`, ...f.over, at: place(one.bodies[f.n], one) }))]; };
    me.aims = () => true;
    me.tap = (x, y) => { const hit = view.near(x, y); if (!hit) return; const n = +hit.body.id.split(' ').pop(), src = stage.bodies[n].points, set = side(src, hit.n), what = known(src, set), at = stage.bodies[n].at;
      if (me.found.length === 2) me.found = [];
      me.found.push({ ...what, n, here: hit.point, point: hit.point.map((v, i) => v + at[i]), at: what.at?.map((v, i) => v + at[i]), over: laid(src, [...set], -1), turn: me.turns }); next(); };
    me.spot = () => { const f = me.found.at(-1); return f && stage ? f.here.map((v, i) => v + place(stage.bodies[f.n], stage)[i]) : null; };
    me.framed = (canvas, [x, y]) => { if (!snap) return; const done = snap; snap = null; // read while it is still there: a WebGL picture is gone after its frame
      const c = document.createElement('canvas'), g = c.getContext('2d'), q = canvas.width / canvas.clientWidth, h = canvas.height - (view.inset.bottom + view.inset.more) * q; c.width = canvas.width; c.height = Math.max(200, h); g.drawImage(canvas, 0, 0);
      g.lineWidth = 6 * q; g.strokeStyle = '#14302a'; g.beginPath(); g.arc(x * q, y * q, 16 * q, 0, 7); g.stroke(); g.lineWidth = 3 * q; g.strokeStyle = '#fff'; g.stroke(); c.toBlob(done, 'image/png'); };
    me.build = () => { const [a, b] = me.found;
      if (!a) return [head('Point at it'), el('p', '', 'Tap a place on the part to see what it is and how large. Tap a second place for the distance.')];
      const here = b || a, go = button('main', 'Tell Claude about this place', async () => { go.disabled = true; const picture = await new Promise((r) => { snap = r; view.draw(); });
        tell(`This place${p.models.length > 1 ? ` on ${p.models[here.n]}` : ''}: ${here.text[0].toLowerCase()}${here.text.slice(1)}, at x ${here.here.map((v) => v.toFixed(1)).join(', ').replace(/, /, ', y ').replace(/, (?=[^y]*$)/, ', z ')} mm as it lies on the plate.\n`, picture); leave(); });
      return [head(b ? apart(a, b) : a.text), el('p', '', b ? `${a.text}. Then: ${b.text[0].toLowerCase()}${b.text.slice(1)}.` : 'Tap a second place for the distance.'), el('div', 'acts', null, go, button('other', 'Start again', () => { me.found = []; next(); }))]; };
    return me;
  }
  function inside(p) {
    const me = { kind: 'inside', name: p.name, run: p.run, turns: 0, way: 0, value: .5 }; let low = null, high = null;
    const depth = () => { const n = FROM[me.way][1], k = n.findIndex((v) => v); return { k, n, long: high[k] - low[k], at: n[k] < 0 ? low[k] + me.value * (high[k] - low[k]) : high[k] - me.value * (high[k] - low[k]) }; };
    me.scene = (one) => { const all = one.bodies.map((b) => { const q = box(b.points), at = place(b, one); return [q.lo.map((v, i) => v + at[i]), q.hi.map((v, i) => v + at[i])]; }); low = [0, 1, 2].map((i) => Math.min(...all.map((q) => q[0][i]))); high = [0, 1, 2].map((i) => Math.max(...all.map((q) => q[1][i])));
      return one.bodies.map((b, i) => ({ id: `inside ${i}`, points: b.points, at: place(b, one), knife: () => { const d = depth(); return [...d.n, d.n[d.k] * d.at]; } })); };
    me.spot = () => null;
    me.build = () => { const slide = el('input'), out = el('output');
      Object.assign(slide, { type: 'range', min: 0, max: 1, step: 'any', value: me.value }); slide.setAttribute('aria-label', 'How deep it is cut');
      const set = (v) => { me.value = v; slide.value = v; out.textContent = low ? mm(v * depth().long) : ''; slide.setAttribute('aria-valuetext', out.textContent); view.draw(); };
      slide.oninput = () => set(+slide.value); slide.onkeydown = (e) => { const s = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1 }[e.key]; if (s) { e.preventDefault(); set(Math.min(1, Math.max(0, me.value + s / 60))); } };
      queueMicrotask(() => set(me.value)); // the scene, with its size, comes right after the panel
      return [head('Look inside'), el('div', 'row', null, el('div', 'track', null, slide), out), el('div', 'acts', null, ...FROM.map(([text], i) => { const b = button('pick', text, () => { me.way = i; me.turns++; redraw(); }); b.setAttribute('aria-pressed', i === me.way); return b; })), el('p', 'quiet', 'Orange is where the drawing is solid. The printer fills that with a pattern: see it with “See it print”.')]; };
    return me;
  }
  return (p, kind) => (kind === 'point' ? point(p) : inside(p));
}
