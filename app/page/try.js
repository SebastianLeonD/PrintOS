// Push on a part, or heat it, where you tap it. The Mac works out one push and one heat; every weight and temperature follows from that here.
const LB = 4.448, HARD = 54, COOL = 20; // newton in a pound; C where PLA goes soft, and where the colours begin
const WARM = ['cool', '75 °F', '80 °F', '88 °F', '99 °F', 'soft'], NEAR = ['over 10', '5 to 10', '3 to 5', '2 to 3', '1 to 2', 'breaks'];
const lb = (n) => { const v = n / LB; return v >= 10 ? String(Math.floor(v)) : (Math.floor(v * 10) / 10).toFixed(1); }, fahrenheit = (c) => Math.round(c * 1.8 + 32);
const kg = (n) => { const v = n / 9.81; return v >= 10 ? String(Math.round(v)) : v.toFixed(1); };

// The side of a part around a triangle: a flat side as far as it is flat, or all round a hole. By the edges that triangles share.
const maps = new WeakMap();
function mapped(p) {
  if (maps.has(p)) return maps.get(p);
  const count = p.length / 9, normal = new Float32Array(count * 3), area = new Float32Array(count), ids = new Map(), corner = new Uint32Array(count * 3), next = new Int32Array(count * 3).fill(-1), edges = new Map();
  for (let t = 0; t < count; t++) { const i = t * 9, u = [0, 1, 2].map((a) => p[i + 3 + a] - p[i + a]), v = [0, 1, 2].map((a) => p[i + 6 + a] - p[i + a]);
    const n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]], l = Math.hypot(...n); area[t] = l / 2; normal.set(n.map((x) => x / (l || 1)), t * 3);
    for (let k = 0; k < 3; k++) { const key = `${Math.round(p[i + k * 3] * 1e3)},${Math.round(p[i + k * 3 + 1] * 1e3)},${Math.round(p[i + k * 3 + 2] * 1e3)}`; if (!ids.has(key)) ids.set(key, ids.size); corner[t * 3 + k] = ids.get(key); }
    for (let k = 0; k < 3; k++) { const a = corner[t * 3 + k], b = corner[t * 3 + (k + 1) % 3], key = Math.min(a, b) * 4294967 + Math.max(a, b), other = edges.get(key); if (other === undefined) edges.set(key, t * 3 + k); else { next[t * 3 + k] = other / 3 | 0; next[other] = t; } }
  }
  const map = { normal, area, next }; maps.set(p, map); return map;
}
export function side(p, seed) {
  const { normal, area, next } = mapped(p), dot = (a, b) => normal[a * 3] * normal[b * 3] + normal[a * 3 + 1] * normal[b * 3 + 1] + normal[a * 3 + 2] * normal[b * 3 + 2], all = new Set();
  const flat = (from) => { const seen = new Set([from]), rim = new Set(); let size = 0; for (const t of seen) { size += area[t]; for (let k = 0; k < 3; k++) { const o = next[t * 3 + k]; if (o >= 0 && !seen.has(o)) dot(from, o) > .9995 || !area[o] ? seen.add(o) : rim.add(o); } } return { seen, rim, size }; };
  const first = flat(seed), waiting = [[seed, first]]; for (const t of first.seen) all.add(t);
  while (waiting.length) { const [, { seen, rim }] = waiting.pop(); // a strip of a round side has neighbours that lean a little and are about as large
    for (const o of rim) { if (all.has(o)) continue; let lean = -1; for (let k = 0; k < 3; k++) if (seen.has(next[o * 3 + k])) lean = Math.max(lean, dot(o, next[o * 3 + k]));
      if (lean < .8) continue; const strip = flat(o); if (strip.size > first.size * 4 || strip.size < first.size / 4) continue; for (const t of strip.seen) all.add(t); waiting.push([o, strip]); } }
  return all;
}

export function Tries({ view, box, el, button, ask, oops, SAFE, redraw, leave }) {
  const row = (...x) => el('div', 'row', null, ...x);
  return function start(p, kind) {
    const push = kind === 'push', me = { kind, name: p.name, run: p.run, step: 'held', n: 0, turns: 0, sides: [], way: 'push', value: 0, room: 22 };
    let stage = null, overlay = null, data = null, shown = null, slider = null, over = false;
    const next = (step) => { me.step = step; me.turns++; return redraw(); };
    const held = () => [...new Set(me.sides.flatMap((s) => [...s]))];
    function cover() { // the chosen sides, laid a hair over the part
      const src = stage.bodies[me.n].points, { normal } = mapped(src), list = held(), out = new Float32Array(list.length * 9);
      list.forEach((t, i) => { for (let k = 0; k < 9; k++) out[i * 9 + k] = src[t * 9 + k] + normal[t * 3 + k % 3] * .06; });
      overlay = list.length ? { points: out, near: new Float32Array(list.length * 3).fill(push ? -1 : .6) } : null;
    }
    me.scene = (one) => { stage = one; const place = (b) => [b.at[0] + one.mid[0], b.at[1] + one.mid[1], b.at[2]];
      if (me.step === 'result') return [{ id: `try ${data.id} ${me.way}`, points: shown.points, near: shown.near, bends: shown.bends, bend: me.bend, load: me.load, at: place(one.bodies[me.n]), picks: true }];
      return [...one.bodies.map((b, i) => ({ id: `try part ${i}`, points: b.points, at: place(b), picks: true })), ...(overlay ? [{ id: `try side ${me.turns}`, ...overlay, at: place(one.bodies[me.n]) }] : [])]; };
    me.close = (one) => { if (me.step !== 'result') return null; const b = box(shown.points), a = one.bodies[me.n].at; // the camera goes to the piece that was tried
      return { mid: [0, 1, 2].map((i) => (b.lo[i] + b.hi[i]) / 2 + a[i] + (i < 2 ? one.mid[i] : 0)), radius: Math.max(14, Math.hypot(...b.hi.map((v, i) => v - b.lo[i])) / 2 * 1.25) }; };
    me.tap = (x, y) => {
      if (me.step !== 'held' && me.step !== 'spot') return;
      let hit = null; for (const [i, j] of [[0, 0], [7, 0], [-7, 0], [0, 7], [0, -7], [14, 0], [-14, 0], [0, 14], [0, -14]]) if ((hit = view.pick(x + i, y + j))) break; // a finger is wider than a thin edge
      if (!hit) return; const n = +hit.body.id.split(' ').pop();
      if (me.step === 'spot') { if (n !== me.n) return oops(Error('That is another piece. Push on the piece that is held.')); me.spot3 = hit.point; return solve([hit.n, hit.point]); }
      if (n !== me.n) { me.n = n; me.sides = []; }
      const old = me.sides.findIndex((s) => s.has(hit.n)); if (old >= 0) me.sides.splice(old, 1); else me.sides.push(side(stage.bodies[n].points, hit.n));
      cover(); next('held');
    };
    async function solve(spot) {
      const turn = ++me.turns; me.step = 'busy'; redraw();
      try {
        const got = await ask('/api/try', { name: p.name, run: p.run, n: me.n, held: held(), ...(spot && { spot }) }); if (over || turn !== me.turns) return;
        data = got; const flat = (a) => new Float32Array(got.faces.flatMap((f) => f.flatMap((i) => a[i]))); shown = { points: flat(got.points), bends: push ? flat(got.bends) : null };
        if (push) { colours(); me.value = safe(); const b = box(shown.points); me.size = Math.hypot(...b.hi.map((v, i) => v - b.lo[i])); } else { shown.near = new Float32Array(got.faces.flatMap((f) => f.map((i) => got.warm[i]))); me.value = 80; }
        next('result');
      } catch (e) { if (over) return; oops(e); next(push ? 'spot' : 'held'); }
    }
    const answer = () => data.ways[me.way], safe = () => answer().breaks / 3, real = (n) => data.moves * n / data.newton / data.full;
    function colours() { const t = answer().times; shown.near = new Float32Array(data.faces.flatMap((f) => (f.some((i) => t[i] === null) ? [-1, -1, -1] : f.map((i) => 1 / Math.max(t[i], 1e-6))))); shown.points = shown.points.slice(); }
    const larger = () => Math.max(1, me.size * .1 / Math.max(real(answer().breaks), 1e-9)); // drawn so much larger that it can be seen
    me.load = () => (push ? [me.value / data.newton * (data.newton * answer().holds / answer().breaks), 0] : [(me.value - me.room) / (HARD - COOL), (me.room - COOL) / (HARD - COOL)]);
    me.bend = () => (push ? (me.way === 'push' ? 1 : -1) * me.value / data.newton / data.full * larger() : 0);
    me.spot = () => { if (!push || !me.spot3 || me.step !== 'result' && me.step !== 'busy' || !stage) return null; const b = stage.bodies[me.n];
      let q = me.spot3; if (me.step === 'result') { const w = answer().weakest; q = w.place.map((v, i) => v + w.bends[i] * me.bend()); } return q.map((v, i) => v + b.at[i] + (i < 2 ? stage.mid[i] : 0)); };
    me.aims = () => me.step === 'held' || me.step === 'spot';
    me.over = () => { over = true; };

    function said() {
      if (push) { const b = answer().breaks, n = me.value;
        return n >= b ? 'It may give way now, at the ring.' : `Bends ${real(n) < .1 ? 'less than 0.1' : `up to ${real(n).toFixed(1)}`} mm. ${n > b / 3 ? 'More than I would trust it with.' : 'It should hold this.'}`; }
      const soft = data.warm.map((w) => me.room + (me.value - me.room) * w >= HARD), hot = data.points.filter((_, i) => data.warm[i] > .999);
      if (!soft.includes(true)) return `Stays hard. PLA goes soft at ${fahrenheit(HARD)} °F (${HARD} °C).`;
      if (me.room >= HARD || soft.every(Boolean)) return 'All of it goes soft.';
      let far = 0; data.points.forEach((q, i) => { if (soft[i]) { let least = Infinity; for (const h of hot) { const d = (h[0] - q[0]) ** 2 + (h[1] - q[1]) ** 2 + (h[2] - q[2]) ** 2; if (d < least) least = d; } far = Math.max(far, Math.sqrt(least)); } });
      return far < .5 ? 'Goes soft where it is touched.' : `Goes soft where it is touched and up to ${far.toFixed(far < 10 ? 1 : 0)} mm around it.`;
    }
    me.build = () => {
      const back = button('back', 'Back to the part', leave), head = (t) => row(el('b', '', t), back), again = (t, step) => button('other', t, () => { if (step === 'held') { me.sides = []; overlay = null; } next(step); });
      if (me.step === 'held') { const go = button('main', 'Next', () => (push ? next('spot') : solve(null))); go.disabled = !me.sides.length;
        return [head(push ? 'What holds it?' : 'What gets hot?'), el('p', '', push ? 'Tap every side that stays put: its screw holes, or the side on the wall. This changes the answer more than anything else. Tap again to undo.' : 'Tap the side that something hot touches. Tap again to undo.'), el('div', 'acts', null, go)]; }
      if (me.step === 'spot') return [head('Where is it pushed?'), el('p', '', 'Tap the place where the weight sits or the finger pushes. Striped is held.'), el('div', 'acts', null, again('Choose again what holds it', 'held'))];
      if (me.step === 'busy') return [head('Working it out'), el('p', '', 'This takes a few seconds, for a large part up to a minute.')];
      const slide = slider = el('input'), out = el('output'), text = el('p', ''), b = push && answer().breaks; text.setAttribute('aria-live', 'polite');
      Object.assign(slide, { type: 'range', min: push ? 0 : 20, max: push ? b * 1.25 : 150, step: 'any', value: me.value }); slide.setAttribute('aria-label', push ? 'How hard it is pushed' : 'How hot the thing is');
      const set = (v) => { me.value = v; slide.value = v; out.textContent = push ? `${lb(v)} lb (${kg(v)} kg)` : `${fahrenheit(v)} °F (${Math.round(v)} °C)`; slide.setAttribute('aria-valuetext', out.textContent); text.textContent = said(); view.draw(); };
      slide.oninput = () => set(+slide.value); slide.onkeydown = (e) => { const s = { ArrowLeft: -1, ArrowDown: -1, ArrowRight: 1, ArrowUp: 1 }[e.key]; if (s) { e.preventDefault(); set(Math.min(+slide.max, Math.max(+slide.min, me.value + s * (slide.max - slide.min) / 60))); } };
      const pick = (label, on, act) => { const x = button('pick', label, act); x.setAttribute('aria-pressed', on); return x; };
      const key = el('div', 'key', null, ...(push ? NEAR : WARM).map((t, i) => { const c = el('span', '', t); c.style.borderColor = SAFE[i]; return c; }));
      if (push) key.replaceChildren(...[...key.children].reverse());
      set(me.value);
      const parts = [head(push ? `Breaks at ${lb(b)} to ${lb(answer().most)} lb` : 'How far the heat gets'), text, row(el('div', 'track', null, slide), out), key];
      if (push) { const keep = button('other', 'Note it', () => { keep.disabled = true; ask('/api/keep', { name: p.name, id: data.id, way: me.way }).then(() => { keep.textContent = 'Noted'; }).catch((e) => { keep.disabled = false; oops(e); }); });
        parts.push(el('div', 'acts', null, pick('Push', me.way === 'push', () => turn('push')), pick('Pull', me.way === 'pull', () => turn('pull')), again('Elsewhere', 'spot'), keep),
          el('p', 'quiet', `Colours: times stronger than needed. An estimate for PLA, ${Math.round(data.full * 100)}% full, one steady push. PLA slowly sags under a weight that stays. ${larger() < 1.5 ? '' : `The bend is drawn ${Math.round(larger())} times larger. `}Never trust it where someone could get hurt.`)); }
      else parts.push(el('div', 'acts', null, pick('In a room', me.room === 22, () => { me.room = 22; next('result'); }), pick('In a hot car', me.room === 47, () => { me.room = 47; next('result'); }), again('Elsewhere', 'held')),
        el('p', 'quiet', 'An estimate for PLA in still air, once it has been hot for a long time. Under weight it sags sooner.'));
      return parts;
    };
    const turn = (way) => { me.way = way; colours(); me.value = Math.min(me.value, answer().breaks * 1.25); next('result'); };
    return me;
  };
}
