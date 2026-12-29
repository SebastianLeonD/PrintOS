
// Other ways to look at a part: its joints moving, and how near each place is to giving way. One at a time, or neither.
const KEY = ['over 10', '5 to 10', '3 to 5', '2 to 3', '1 to 2', 'breaks'];
const UNIT = { deg: ' degrees', mm: ' mm', units: '' };
const short = (v) => String(+(+v).toFixed(1) || 0);
const down = (v) => (Math.floor(v * 10 + 1e-9) / 10).toFixed(1); // 2.96 must not read as 3

// Where a part stands after that much of its joint: first from as drawn to the start, then turned about a line and slid along it. By columns, as WebGL wants it.
export function placed({ first, along: [x, y, z], point, turn, slide }, amount) {
  const s = Math.sin(turn * amount), c = Math.cos(turn * amount), k = 1 - c, p = point;
  const r = [[c + x * x * k, x * y * k - z * s, x * z * k + y * s], [y * x * k + z * s, c + y * y * k, y * z * k - x * s], [z * x * k - y * s, z * y * k + x * s, c + z * z * k]];
  const shift = r.map((w, i) => p[i] - w[0] * p[0] - w[1] * p[1] - w[2] * p[2] + slide * amount * [x, y, z][i]);
  const all = r.map((w, i) => [0, 1, 2, 3].map((j) => w[0] * first[0][j] + w[1] * first[1][j] + w[2] * first[2][j] + (j === 3 ? shift[i] : 0)));
  return [0, 1, 2, 3].flatMap((j) => [all[0][j], all[1][j], all[2][j], j === 3 ? 1 : 0]);
}
// The spot is known at two dozen values. In between it glides, but not across the part: there the contact really went elsewhere.
export function followed(marks, v) {
  const after = marks.find((m) => m[0] >= v) || marks.at(-1), before = marks.findLast((m) => m[0] <= v) || marks[0], k = after[0] > before[0] ? (v - before[0]) / (after[0] - before[0]) : 0;
  const [a, b] = [before.slice(1), after.slice(1)];
  return Math.hypot(...a.map((x, i) => x - b[i])) < 8 ? a.map((x, i) => x + (b[i] - x) * k) : k < .5 ? a : b;
}
export function verdict(joint, limit) {
  const u = UNIT[joint.unit] ?? ` ${joint.unit}`, pairs = [...joint.pairs].sort((a, b) => a.gap - b.gap || b.shared - a.shared), bad = pairs.filter((q) => q.hits.length || q.close.length);
  const where = ([[a, b]]) => short(a) === short(b) ? `at ${short(a)}${u}` : `from ${short(a)} to ${short(b)}${u}`;
  if (!bad.length) return `Moves freely. Smallest gap ${pairs[0].gap.toFixed(2)} mm at ${short(pairs[0].at)}${u}.`;
  return bad.slice(0, 2).map((q) => q.hits.length ? `Hits ${where(q.hits)}: ${q.parts.join(' and ')}.` : `Too close at ${short(q.at)}${u}: ${q.gap.toFixed(2)} mm between ${q.parts.join(' and ')}, ${limit.toFixed(2)} wanted.`).join(' ') + (bad.length > 2 ? ` And ${bad.length - 2} more.` : '');
}
export function strength({ holds, where }) {
  const first = `gives way first ${where === 'between layers' ? 'between its layers' : 'in the plastic itself'}, at the ring.`;
  return holds < 1 ? `Breaks: it holds only ${down(holds)} times this load. It ${first}` : `Holds ${holds >= 99 ? 'over 99' : down(holds)} times this load${holds < 3 ? ', aim for 3' : ''}. It ${first}`;
}

export function Moves({ view, box, el, button, ask, oops, stage, clear, SAFE, Tries, Look, side, laid, tell }) {
  const panel = document.querySelector('#shows'), mark = document.querySelector('#mark'), calm = matchMedia('(prefers-reduced-motion:reduce)');
  let mode = null, playing = 0, shown = '';
  const stop = () => { cancelAnimationFrame(playing); playing = 0; const b = panel.querySelector('.play'); if (b) b.textContent = 'Play'; };
  const leave = () => { const was = mode?.kind; stop(); mode?.over?.(); mode = null; clear(false); return stage().then(() => panel.querySelector(`[data-kind=${was}]`)?.focus()); };

  const looking = Look?.({ view, box, el, button, side, laid, tell, leave, redraw: () => stage() }), start = Tries?.({ view, box, el, button, ask, oops, SAFE, leave, redraw: () => stage() });
  // Without a mouse: Shift and the arrow keys move the ring, Enter taps there.
  let aim = null; const canvas = view.gl.canvas;
  canvas.addEventListener('keydown', (e) => { if (!mode?.aims?.()) return; const go = e.shiftKey && { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key]; if (!go && e.key !== 'Enter') return;
    e.preventDefault(); e.stopImmediatePropagation(); if (!aim) { aim = view.project(view.cam.mid).slice(0, 2); view.draw(); return; }
    if (go) aim = aim.map((v, i) => Math.min(Math.max(v + go[i] * 10, 0), i ? canvas.clientHeight : canvas.clientWidth)); else mode.tap(...aim); view.draw(); }, true);
  canvas.addEventListener('blur', () => { aim = null; view.draw(); });
  const attempt = (p, kind) => { stop(); mode = (kind === 'point' || kind === 'inside' ? looking : start)(p, kind); clear(true); stage(); };

  async function enter(p, kind, study) {
    try {
      const data = await ask(`/api/shows?name=${encodeURIComponent(p.name)}&run=${p.run}${study == null ? '' : `&study=${encodeURIComponent(study)}`}`);
      if (!panel.isConnected || panel.dataset.name !== p.name) return; // gone elsewhere meanwhile
      stop(); mode = kind === 'move' ? moving(data, 0) : strained(data, study);
      Object.assign(mode, { name: p.name, run: p.run, kind }); clear(true); await stage(); panel.querySelector('input:not(:disabled),select,button')?.focus();
    } catch (e) { oops(e); }
  }
  function moving(data, n) {
    data.meshes ??= data.drawn.map((d) => new Float32Array(d.mesh));
    const joint = data.movements[n], poses = (v) => joint.motions.map((m) => placed(m, v - joint.start));
    // All it sweeps over, so that nothing leaves the picture or dips into the plate on the way.
    const swept = []; for (let i = 0; i <= 12; i++) poses(joint.start + (joint.stop - joint.start) * i / 12).forEach((m, k) => {
      const p = data.meshes[k], q = new Float32Array(p.length); for (let j = 0; j < p.length; j += 3) for (let a = 0; a < 3; a++) q[j + a] = m[a] * p[j] + m[4 + a] * p[j + 1] + m[8 + a] * p[j + 2] + m[12 + a];
      const b = box(q); swept.push(...b.lo, ...b.hi);
    });
    const me = { data, n, joint, value: joint.start, from: joint.start, to: joint.stop, around: box(swept) };
    me.bodies = data.meshes.map((points, i) => ({ id: `move ${n} ${i}`, points, pose: () => placed(joint.motions[i], me.value - joint.start), tint: joint.moves.includes(data.drawn[i].name) ? [1, 1, 1] : [.70, .74, .73] }));
    me.spot = () => { const v = me.value, near = joint.pairs.filter((q) => q.close.some(([a, b]) => v >= a - 1e-6 && v <= b + 1e-6)).sort((a, b) => a.gap - b.gap)[0]?.marks;
      return near?.length ? followed(near, v) : null; };
    me.says = () => { const v = me.value, inside = (kind) => joint.pairs.some((q) => q[kind].some(([a, b]) => v >= a - 1e-6 && v <= b + 1e-6)); return [`${short(v)}${UNIT[joint.unit] ?? ` ${joint.unit}`}`, inside('hits') ? ', hits' : inside('close') ? ', too close' : '']; };
    return me;
  }
  function strained(data, study) {
    const flat = (a) => new Float32Array(data.faces.flatMap((f) => f.flatMap((i) => a[i]))), points = flat(data.points), bends = flat(data.bends), near = new Float32Array(data.faces.length * 3);
    data.faces.forEach((f, i) => { const t = f.map((k) => data.times[k]); near.set(t.includes(null) ? [-1, -1, -1] : t.map((x) => 1 / x), i * 3); });
    const most = Math.max(...data.bends.map((b) => Math.hypot(...b))), still = box(points), size = Math.hypot(...still.hi.map((v, i) => v - still.lo[i])), much = most < .005 ? 0 : Math.max(1, size * .15 / most);
    const all = box([...still.lo, ...still.hi, ...(() => { const b = box(points.map((v, i) => v + bends[i] * much)); return [...b.lo, ...b.hi]; })()]);
    const me = { data, study, most, value: 0, from: 0, to: much, around: all };
    me.bodies = [{ id: `strain ${study}`, points, near, bends, bend: () => me.value }];
    me.spot = () => data.weakest.place.map((v, i) => v + data.weakest.bends[i] * me.value);
    me.says = () => [me.value < .05 ? 'not bent' : `${short(me.value)} times`, '']; return me;
  }

  function controls(p) { // built once for each way of looking, so that a finger on the slider is never let go
    const now = JSON.stringify([p.name, p.run, mode && [mode.kind, mode.n, mode.study, mode.turns], !mode && [p.shows, p.tries, !!looking]]);
    if (now === shown) return;
    shown = now; stop(); panel.dataset.name = p.name; panel.className = mode ? 'on' : ''; mark.className = mode?.kind ?? '';
    if (!mode) { panel.replaceChildren(...[[looking, 'Point at it', 'point'], [looking, 'Look inside', 'inside'], [p.shows?.moving, 'See it move', 'move'], [p.shows?.strain.length, 'See its weak spots', 'strain'], [p.tries, 'Push on it', 'push'], [p.tries, 'Heat it', 'heat']].filter(([has]) => has).map(([, text, kind]) => {
      const b = button('', text, () => (kind === 'move' || kind === 'strain' ? enter(p, kind, kind === 'strain' ? p.shows.strain[0] : undefined) : attempt(p, kind))); b.dataset.kind = kind; return b; })); return; }
    if (mode.build) { const was = panel.contains(document.activeElement) && document.activeElement.textContent; aim = null; panel.replaceChildren(...mode.build());
      if (was !== false) ([...panel.querySelectorAll('button:not(:disabled)')].find((b) => was && b.textContent === was) || panel.querySelector('input,.main:not(:disabled),.acts button:not(:disabled),button'))?.focus(); return; }
    const me = mode, move = me.kind === 'move', plain = (t) => { const s = t.replace(/[-_]+/g, ' '); return s[0].toUpperCase() + s.slice(1); };
    const names = move ? me.data.movements.map((m) => m.name) : p.shows.strain, at = move ? me.n : names.indexOf(me.study);
    let title = el('b', '', plain(names[at]));
    if (names.length > 1) { title = el('select'); title.setAttribute('aria-label', move ? 'Which joint' : 'Which load'); names.forEach((n, i) => { const o = el('option', '', plain(n)); o.value = i; title.append(o); }); title.value = at;
      title.onchange = () => { if (move) { mode = Object.assign(moving(me.data, +title.value), { name: me.name, run: me.run, kind: 'move' }); stage().then(() => panel.querySelector('select')?.focus()); } else enter(p, 'strain', names[title.value]); }; }
    const slide = el('input'), out = el('output'), track = el('div', 'track', null, slide);
    Object.assign(slide, { type: 'range', min: me.from, max: me.to, step: 'any', value: me.value }); slide.setAttribute('aria-label', move ? 'How far it has moved' : 'How large the bend is shown');
    slide.onkeydown = (e) => { const s = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1 }[e.key]; if (s) { e.preventDefault(); stop(); set(Math.min(me.to, Math.max(me.from, me.value + s * (me.to - me.from) / 60))); } }; // step "any" has no keys of its own in every browser
    const set = (v) => { me.value = v; slide.value = v; const [text, more] = me.says(); out.textContent = text; slide.setAttribute('aria-valuetext', text + more); view.draw(); };
    slide.oninput = () => { stop(); set(+slide.value); };
    if (move) for (const kind of ['hits', 'close']) for (const q of me.joint.pairs) for (const [a, b] of q[kind]) {
      const s = el('span', kind), f = (v) => (v - me.from) / (me.to - me.from); s.style.left = `calc(11px + (100% - 22px) * ${f(a)})`; s.style.width = `max(5px, calc((100% - 22px) * ${f(b) - f(a)}))`; track.prepend(s);
    }
    const play = button('play', 'Play', () => { if (playing) return stop(); let began; play.textContent = 'Stop';
      const step = (t) => { const part = Math.min(1, (t - (began ??= t)) / 5000); set(me.from + (me.to - me.from) * (1 - Math.cos(part * 2 * Math.PI)) / 2); if (part < 1) playing = requestAnimationFrame(step); else stop(); }; playing = requestAnimationFrame(step); });
    play.hidden = calm.matches; // the slider does the same without moving by itself
    const row = el('div', 'row', null, play, track, out), lines = move ? [el('p', '', verdict(me.joint, me.data.limit)), ...(me.joint.pairs.some((q) => q.close.length) ? [el('p', 'quiet', 'The ring marks the spot. Parts made to rub or click show up here too.')] : [])]
      : [el('p', '', strength(me.data)), el('div', 'key', null, ...KEY.map((t, i) => { const c = el('span', '', t); c.style.borderColor = SAFE[i]; return c; }).reverse()), el('p', 'quiet', 'Times stronger than this load needs, as solid plastic. Striped grey is beside where it is held: this can\'t tell there.')];
    if (!move) lines.push(el('p', 'quiet', me.to ? `It really bends ${me.most.toFixed(2)} mm. The slider shows that larger:` : 'It bends less than 0.01 mm.'));
    panel.replaceChildren(el('div', 'row', null, title, button('back', 'Back to the part', leave)), ...lines); if (me.to > me.from) panel.append(row);
    set(me.value);
  }

  return {
    get on() { return !!mode; },
    tap(x, y) { mode?.tap?.(x, y); },
    // The scene of one part goes through here. Without anything to show it comes back as it was.
    dress(p, one, scene) {
      if (mode && (!one || mode.name !== p.name || mode.run !== p.run || p.job?.busy)) { stop(); mode.over?.(); mode = null; }
      const has = one?.bodies.length && p.shape === p.run && !p.job?.busy && (p.shows?.moving || p.shows?.strain?.length || p.tries || looking);
      panel.hidden = !has; mark.hidden = !mode;
      if (!has) { stop(); mode = null; shown = ''; delete panel.dataset.name; view.inset.more = 0; return scene; }
      controls(p);
      const me = mode, before = scene.onframe, sit = () => { panel.style.bottom = `${view.inset.bottom + 14}px`; };
      view.inset.more = me ? panel.offsetHeight + 14 : 0; sit();
      if (!me) return { ...scene, onframe: (at) => { before?.(at); sit(); } };
      if (me.scene) return { ...scene, ...me.close?.(one), bodies: me.scene(one), decals: scene.decals.filter((d) => d.id.startsWith('cm')),
        onframe: (to) => { before?.(to); sit(); const s = mode === me && me.spot(), seen = s && to(s), here = aim || seen; mark.hidden = !here; if (here) { const [x, y] = here; mark.style.transform = `translate(${x}px,${y}px)`; me.framed?.(canvas, seen || here); } } };
      const { lo, hi } = me.around, size = hi.map((v, i) => v - lo[i]), at = [one.mid[0] - (lo[0] + hi[0]) / 2, one.mid[1] - (lo[1] + hi[1]) / 2, -lo[2]];
      return { ...scene, high: size[2], mid: [one.mid[0], one.mid[1], size[2] * .45], radius: Math.max(14, Math.hypot(...size) / 2 * 1.2), bodies: me.bodies.map((b) => ({ ...b, at })), decals: scene.decals.filter((d) => d.id.startsWith('cm')),
        onframe: (to) => { before?.(to); sit(); const s = mode === me && me.spot(); mark.hidden = !s; if (s) { const [x, y] = to(s.map((v, i) => v + at[i])); mark.style.transform = `translate(${x}px,${y}px)`; } } };
    },
  };
}
