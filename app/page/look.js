// Point at a place on a part: what it is, how large, how far to the next, or tell Claude about it. And cut the part open to look inside.
const mm = (v) => `${+v.toFixed(v < 10 ? 2 : 1)} mm`, inch = (v) => `${mm(v)} (${(v / 25.4).toFixed(v < 25.4 ? 3 : 2)} in)`;
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2], less = (a, b) => a.map((v, i) => v - b[i]), cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]], unit = (a) => { const l = Math.hypot(...a) || 1; return a.map((v) => v / l); };

const across = (a, b) => Math.hypot(...cross(a, b)); // of two directions: 0 if they are the same or opposite
const SAME = 1e-3; // about 0.06 degrees. Sides that lean more have no one distance

// The circle through these places by least squares, or nothing if one is more than 0.03 mm off it: [x, y, radius, the widest gap in it]
function circle(flat) {
  let mx = 0, my = 0; for (const q of flat) { mx += q[0] / flat.length; my += q[1] / flat.length; }
  let a = 0, b = 0, c = 0, d = 0, e = 0, r = 0; for (const q of flat) { const x = q[0] - mx, y = q[1] - my, z = x * x + y * y; a += x * x; b += x * y; c += y * y; d += x * z; e += y * z; }
  const det = 2 * (a * c - b * b), x = mx + (d * c - e * b) / det, y = my + (e * a - d * b) / det; if (!(det > 1e-9)) return null;
  for (const q of flat) r += Math.hypot(q[0] - x, q[1] - y) / flat.length;
  if (flat.some((q) => Math.abs(Math.hypot(q[0] - x, q[1] - y) - r) > .03)) return null;
  const turns = flat.map((q) => Math.atan2(q[1] - y, q[0] - x)).sort((s, t) => s - t); let gap = turns[0] + 2 * Math.PI - turns.at(-1); for (let i = 1; i < turns.length; i++) gap = Math.max(gap, turns[i] - turns[i - 1]);
  return [x, y, r, gap];
}

// What the chosen triangles of a side make together, all in the part's own millimetres, and which of them that is. seed: the one that was tapped.
export function known(p, set, seed) {
  const list = [...set], tri = list.map((t) => [0, 3, 6].map((k) => [p[t * 9 + k], p[t * 9 + k + 1], p[t * 9 + k + 2]]));
  // A sliver has no direction worth asking for
  const faces = tri.map(([a, b, c], i) => { const n = cross(less(b, a), less(c, a)), size = Math.hypot(...n); return { t: list[i], n: unit(n), size, thin: size / Math.max(Math.hypot(...less(b, a)), Math.hypot(...less(c, b)), Math.hypot(...less(a, c))), mid: a.map((v, k) => (v + b[k] + c[k]) / 3) }; }).filter((f) => f.thin > .02);
  if (!faces.length) return { kind: 'curved', text: 'A curved side', set };
  const first = faces.reduce((a, b) => (b.size > a.size ? b : a)), ways = [];
  for (const f of faces) if (ways.length < 4 && ways.every((n) => dot(n, f.n) < .99995)) ways.push(f.n);
  if (faces.every((f) => dot(f.n, first.n) > 0 && across(f.n, first.n) < SAME)) return flatly(tri, first, set);
  if (ways.length < 4) { // a few flat sides at an angle, not a round one: only the one that was tapped
    const from = faces.find((f) => f.t === seed) || first, some = list.filter((t, i) => { const [a, b, c] = tri[i]; return dot(unit(cross(less(b, a), less(c, a))), from.n) > .9999; });
    if (some.length < list.length) return known(p, new Set(some), seed);
    return { kind: 'curved', text: 'A curved side', set };
  }
  const other = faces.reduce((a, b) => (Math.abs(dot(b.n, first.n)) < Math.abs(dot(a.n, first.n)) ? b : a)), axis = unit(cross(first.n, other.n));
  if (faces.every((f) => Math.abs(dot(f.n, axis)) < SAME * 2)) {
    const u = first.n, v = cross(axis, u), all = tri.flat(), c = circle(all.map((q) => [dot(q, u), dot(q, v)]));
    if (c) { let low = Infinity, high = -Infinity; for (const q of all) { const w = dot(q, axis); low = Math.min(low, w); high = Math.max(high, w); }
      const mid = [0, 1, 2].map((i) => c[0] * u[i] + c[1] * v[i] + (low + high) / 2 * axis[i]), hole = dot(first.n, less(first.mid, mid)) < 0;
      return { kind: 'round', axis, at: mid, set, text: c[3] < 1.6 ? `${hole ? 'A round hole' : 'A round side'}, ${inch(2 * c[2])} across` : `A rounded ${hole ? 'inside' : 'outside'} edge, radius ${mm(c[2])}` }; }
  }
  return { kind: 'curved', text: 'A curved side', set };
}
function flatly(tri, first, set) {
  const what = { kind: 'flat', n: first.n, at: first.mid, set }, all = tri.flat(), long = tri.flatMap((t) => [0, 1, 2].map((k) => less(t[(k + 1) % 3], t[k]))).filter((e) => Math.hypot(...e) > 1e-6), step = Math.ceil(long.length / 900);
  let best = null, u, v; // the smallest box around it, laid along one of its own edges
  for (let i = 0; i < long.length; i += step) { const s = unit(long[i]), t = cross(first.n, s); let a = Infinity, b = -Infinity, c = Infinity, d = -Infinity; for (const q of all) { const x = dot(q, s), y = dot(q, t); if (x < a) a = x; if (x > b) b = x; if (y < c) c = y; if (y > d) d = y; }
    if (!best || (b - a) * (d - c) < best[0] * best[1] - 1e-9) { best = [b - a, d - c, (a + b) / 2, (c + d) / 2]; u = s; v = t; } }
  const flat = all.map((q) => [dot(q, u) - best[2], dot(q, v) - best[3]]); let far = 0; for (const q of flat) far = Math.max(far, Math.hypot(...q));
  const rim = circle(flat.filter((q) => Math.hypot(...q) > far * .9)); // its box is a little small if it is a round one drawn with few corners
  return { ...what, text: rim && rim[3] < .7 ? `A round flat side, ${inch(2 * rim[2])} across` : `A flat side, ${[best[0], best[1]].sort((a, b) => b - a).map((w) => +w.toFixed(2)).join(' x ')} mm` };
}

// From one place to another: across, if the two sides face each other; from the middle of what is round; or else straight.
export function apart(a, b) {
  if (a.body !== b.body) return 'On two models. They only lie side by side here, so there is no distance';
  const way = a.at && b.at ? less(b.at, a.at) : null, off = (axis) => Math.hypot(...less(way, axis.map((v) => v * dot(way, axis))));
  if (a.kind === 'flat' && b.kind === 'flat' && across(a.n, b.n) < SAME) { const d = Math.abs(dot(way, a.n)); if (d > .005) return `${inch(d)} between these two sides`; }
  if (a.kind === 'round' && b.kind === 'round' && across(a.axis, b.axis) < SAME * 2) { const d = off(a.axis); return d > .005 ? `${inch(d)} from centre to centre` : 'They have the same centre'; }
  const [r, f] = a.kind === 'round' ? [a, b] : [b, a];
  if (r.kind === 'round' && f.kind === 'flat' && Math.abs(dot(r.axis, f.n)) < SAME) return `${inch(Math.abs(dot(way, f.n)))} from the centre to that side`;
  return `About ${inch(Math.hypot(...less(b.point, a.point)))} apart, where you tapped`;
}

const FROM = [['From the front', [0, -1, 0]], ['Side', [-1, 0, 0]], ['Top', [0, 0, 1]]];
export function Look({ view, box, el, button, side, laid, redraw, leave, tell }) {
  const head = (t) => el('div', 'row', null, el('b', '', t), button('back', 'Back to the part', leave));
  const place = (b, one) => [b.at[0] + one.mid[0], b.at[1] + one.mid[1], b.at[2]];
  function point(p) {
    const me = { kind: 'point', name: p.name, run: p.run, turns: 0, found: [] }; let stage = null, snap = null;
    const next = () => { me.turns++; return redraw(); };
    me.scene = (one) => { stage = one; return [...one.bodies.map((b, i) => ({ id: `point part ${i}`, points: b.points, at: place(b, one), picks: true })), ...me.found.map((f) => ({ id: `point side ${f.turn}`, ...f.over, at: place(one.bodies[f.body], one) }))]; };
    me.aims = () => true;
    me.tap = (x, y) => { const hit = view.near(x, y); if (!hit) return; const body = +hit.body.id.split(' ').pop(), { points: src, at } = stage.bodies[body], what = known(src, side(src, hit.n), hit.n);
      if (me.found.length === 2) me.found = [];
      me.found.push({ ...what, body, here: hit.point, point: hit.point.map((v, i) => v + at[i]), at: what.at?.map((v, i) => v + at[i]), over: laid(src, [...what.set], -1), turn: me.turns }); next(); };
    me.spot = () => { const f = me.found.at(-1); return f && stage ? f.here.map((v, i) => v + place(stage.bodies[f.body], stage)[i]) : null; };
    me.framed = (canvas, [x, y]) => { if (!snap) return; const done = snap; snap = null; // read while it is still there: a WebGL picture is gone after its frame
      const c = document.createElement('canvas'), g = c.getContext('2d'), q = canvas.width / canvas.clientWidth, h = canvas.height - (view.inset.bottom + view.inset.more) * q; c.width = canvas.width; c.height = Math.max(200, h); g.drawImage(canvas, 0, 0);
      g.lineWidth = 6 * q; g.strokeStyle = '#14302a'; g.beginPath(); g.arc(x * q, y * q, 16 * q, 0, 7); g.stroke(); g.lineWidth = 3 * q; g.strokeStyle = '#fff'; g.stroke(); c.toBlob(done, 'image/png'); };
    me.build = () => { const [a, b] = me.found;
      if (!a) return [head('Point at it'), el('p', '', 'Tap a place on the part to see what it is and how large. Tap a second place for the distance.')];
      const here = b || a, go = button('main', 'Tell Claude about this place', async () => { go.disabled = true; const picture = await new Promise((r) => { snap = r; view.draw(); });
        await leave(); // it moves the cursor, so first
        tell(p.name, `This place on version ${+p.run.slice(4)}${p.models.length > 1 ? `, model ${p.models[here.body]}` : ''}: ${here.text[0].toLowerCase()}${here.text.slice(1)}, at x ${here.here.map((v) => v.toFixed(1)).join(', ').replace(/, /, ', y ').replace(/, (?=[^y]*$)/, ', z ')} mm as it lies on the plate.\n`, picture); });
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
