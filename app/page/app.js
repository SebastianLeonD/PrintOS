import { PLATE, SAFE, View, box, points } from '/view.js';
import { Moves } from '/moves.js';
import * as byHand from '/sizes.js';
import { JOBS, front, heed, rows, sent, steps, tray, waiting } from '/chat.js';
export { $, ask, button, el, oops };
const { Print } = await import('/print.js').catch(() => ({})); // an app that was started before this file existed does not serve it
const { times } = await import('/times.js').catch(() => ({})); // the same
const { Tries, side: sideOf, laid } = await import('/try.js').catch(() => ({}));
const { Look } = await import('/look.js').catch(() => ({}));
const { Add } = await import('/add.js').catch(() => ({}));
const { Ar } = await import('/ar.js').catch(() => ({}));

const $ = (s) => document.querySelector(s);
function el(tag, cls, text, ...more) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; e.append(...more); return e; }
const button = (cls, text, act) => { const b = el('button', cls, text); b.type = 'button'; b.onclick = act; return b; };

// The key comes in the address, once. It is kept for this tab only, and taken out of the address so it is not copied along.
const given = /^#([\w-]{40,})$/.exec(location.hash);
if (given) { sessionStorage.setItem('printos', given[1]); history.replaceState(null, '', '/'); }
async function ask(path, body, signal) {
  let r;
  try { r = await fetch(path, { signal, headers: { 'X-Key': sessionStorage.getItem('printos') || '' }, ...(body && { method: 'POST', body: body instanceof Blob ? body : JSON.stringify(body) }) }); }
  catch (e) { if (e.name === 'AbortError') throw e; throw Object.assign(Error('PrintOS does not answer. Is it open on the Mac? Trying again.'), { lost: true }); }
  if ($('#oops')?.dataset.lost) $('#oops').remove();
  if (r.ok) return /^\/api\/(model|picture|lines|ar|file)\b/.test(path) ? r.arrayBuffer() : r.json();
  throw Object.assign(Error((await r.json().catch(() => ({}))).error || 'That did not work.'), { gone: r.status === 403 });
}
function oops(e) {
  if (e.name === 'AbortError') return;
  $('#oops')?.remove();
  const p = el('p', '', e.message); p.id = 'oops'; p.role = 'alert'; if (e.lost) p.dataset.lost = 1; document.body.append(p);
  if (!e.gone && !e.lost) setTimeout(() => p.remove(), 7000);
}
const act = (path, body) => ask(path, body).then(load).catch(oops);

// Bambu Studio opens on the Mac you sit at. A phone has none, so for that it opens on the Mac the designs are on.
const far = location.hostname !== '127.0.0.1', mac = /Macintosh/.test(navigator.userAgent) && navigator.maxTouchPoints < 2, OPEN = far && !mac ? 'Open on your Mac' : 'Open in Bambu Studio';
async function openIt(p) {
  if (!far || !mac) return ask('/api/open', { name: p.name, run: p.run });
  const file = new Blob([await ask(`/api/file?name=${encodeURIComponent(p.name)}&run=${p.run}`)], { type: 'model/3mf' }), own = window.webkit?.messageHandlers?.bambu;
  if (own) return own.postMessage({ name: p.file, data: await new Promise((r) => { const f = new FileReader(); f.onload = () => r(f.result.split(',')[1]); f.readAsDataURL(file); }) }).catch((e) => { throw Error(e.message || e); });
  const a = el('a'); a.href = URL.createObjectURL(file); a.download = p.file; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); // a browser may only download it
}

// On a phone: the sliced file goes to the phone's own list of apps. The phone alone knows which of them take it.
const sliced = (p, data) => new File(data, p.file.replace(/\.3mf$/i, '.gcode.3mf'), { type: 'model/3mf' });
const shares = (p) => far && !mac && navigator.canShare?.({ files: [sliced(p, ['x'])] });
let handed = null; // fetched already, for when the phone wants a fresh tap
async function shareIt(p) {
  const id = `${p.name}/${p.run}`;
  if (handed?.id !== id) handed = { id, file: sliced(p, [await ask(`/api/file?name=${encodeURIComponent(p.name)}&run=${p.run}`)]) };
  try { await navigator.share({ files: [handed.file] }); } catch (e) { if (e.name === 'NotAllowedError') throw Error('The file is here now. Tap once more.'); if (e.name !== 'AbortError') throw e; } // Abort: the list was closed again
}

const WORD = { printed: 'Printed', ready: 'Ready to print', checked: 'Checks passed', blocked: 'Not ready', empty: 'Nothing sliced yet', broken: 'Can\'t be read' };
const date = (d) => { const t = new Date(d.replace(' ', 'T')); return isNaN(t) ? d : t.toLocaleDateString('en-GB', { day: 'numeric', month: 'long' }); };
const length = (m) => m >= 60 ? `${Math.floor(m / 60)} h ${Math.round(m % 60)} min` : `${Math.round(m)} min`;
const view = View($('#stage canvas'));
const print = view && Print ? Print(view, $('#key'), (name, run) => ask(`/api/lines?name=${encodeURIComponent(name)}&run=${run}`)) : { show() {}, at() {}, minutes: () => null };
let known = false, adds = 0, fine = 0, parts = [], gaps = [], reach = {}, open = '', look = '', plate = 0, away = false, drawing = 0;
const part = () => parts.find((p) => p.name === open);
const number = (run) => +run.slice(4);
const older = (p) => look && look !== p?.shape ? p?.versions.find((v) => v.run === look && v.models?.length) : null; // the earlier version that is being looked at

// ---- the models
const shapes = new Map();
async function shape(p) { // the models of a part side by side, as one body standing around the middle
  const id = `${p.name}/${p.shape}`;
  if (!shapes.has(id)) shapes.set(id, (async () => {
    const all = await Promise.all(p.models.map(async (_, n) => points(await ask(`/api/model?name=${encodeURIComponent(p.name)}&run=${p.shape}&n=${n}`))));
    let x = 0; const bodies = [];
    for (const q of all) { const b = box(q); bodies.push({ points: q, at: [x - b.lo[0], -(b.lo[1] + b.hi[1]) / 2, -b.lo[2]], size: b.hi.map((v, i) => v - b.lo[i]) }); x += b.hi[0] - b.lo[0] + 8; }
    const wide = x - 8; for (const b of bodies) b.at[0] -= wide / 2;
    return { bodies, size: [wide, Math.max(...bodies.map((b) => b.size[1])), Math.max(...bodies.map((b) => b.size[2]))] };
  })().catch((e) => { shapes.delete(id); throw e; }));
  return shapes.get(id);
}
// Largest first, each at the first free place from the back left. The strip in front of a part is for its name.
const STRIP = 26;
function arrange(items) {
  const plates = [];
  for (const it of [...items].sort((a, b) => b.size[1] - a.size[1] || a.p.name.localeCompare(b.p.name))) {
    const w = Math.max(it.size[0], 58) + 10, d = it.size[1] + STRIP;
    const spot = (on) => { for (let y = PLATE - 5 - d; y >= 2; y -= 4) for (let x = 6; x + w <= PLATE - 2; x += 4) if (on.every((o) => x >= o.x + o.w || x + w <= o.x || y >= o.y + o.d || y + d <= o.y)) return { x, y }; };
    let n = plates.findIndex((on) => !on.whole && spot(on));
    if (n < 0) { n = plates.length; plates.push([]); }
    const at = spot(plates[n]) || { x: (PLATE - w) / 2, y: (PLATE - d) / 2 };
    if (w > PLATE - 8 || d > PLATE - 7) plates[n].whole = true; // larger than fits with its name: it gets a plate to itself
    plates[n].push({ ...it, ...at, w, d, mid: [at.x + w / 2, at.y + STRIP + it.size[1] / 2] });
  }
  return plates;
}
const solid = (p) => p.state === 'printed';
const wants = (p) => p.chat === 'asks' || p.state !== 'printed' && !p.job?.busy && !p.chat; // blue tape: it waits for the owner

// ---- what is painted on the plate
function paint(w, h, draw) { const c = document.createElement('canvas'), q = 8; c.width = Math.ceil(w * q); c.height = Math.ceil(h * q); const g = c.getContext('2d'); g.scale(q, q); draw(g); return c; }
const DRAWN = '"DIN Alternate","Avenir Next Condensed",sans-serif';
const ruler = document.createElement('canvas').getContext('2d');
const wide = (t, size) => { ruler.font = `700 ${size * 10}px ${DRAWN}`; return ruler.measureText(t).width / 10; };
function name(o) { // on a small screen the letters are painted larger, or nobody could read them
  const small = innerWidth <= 820, big = small ? 10.5 : 8, low = small ? 7.5 : 5.6, state = o.p.chat === 'asks' ? 'Claude has a question' : o.p.chat ? 'Claude is working' : o.p.job?.busy ? 'Slicing' : WORD[o.p.state];
  const tape = wants(o.p), pad = tape ? 4 : 1; let size = big, title = o.p.title;
  const most = PLATE - 20; while (wide(title, size) > most && size > 5) size -= .5;
  const w = Math.max(wide(title, size), wide(state, low)) + pad * 2, h = big + low + 5;
  const x = Math.min(PLATE - w - 3, Math.max(3, o.mid[0] - w / 2)), y = o.y + STRIP - 4 - h;
  const picture = paint(w, h, (g) => {
    if (tape) { g.fillStyle = '#2560a8'; g.beginPath(); g.moveTo(0, 0); for (let i = 0; i <= 12; i++) g.lineTo(w - (i % 2 ? .9 : 0), i * h / 12); for (let i = 12; i >= 0; i--) g.lineTo(i % 2 ? .9 : 0, i * h / 12); g.fill(); }
    g.fillStyle = tape ? '#fff' : '#2c2410'; g.textAlign = 'center'; g.textBaseline = 'alphabetic';
    g.font = `700 ${size}px ${DRAWN}`; g.fillText(title, w / 2, big + .2); g.font = `700 ${low}px ${DRAWN}`; g.fillText(state, w / 2, big + low + 1.6);
  });
  return { id: `name ${o.p.name}`, picture, x, y, w, h };
}
function measure(o) { // how wide and deep it really is, drawn beside it as on a drawing
  const [w, d] = o.size, r = Math.max(w, d, 24), t = Math.max(2.2, r * .062), gap = t * .7, [x0, y0] = [o.mid[0] - w / 2, o.mid[1] - d / 2], out = [];
  const one = (id, long, x, y, up) => {
    const a = up ? t * 3.4 : long, b = up ? long : t * 1.5, text = `${+long.toFixed(1)}`;
    out.push({ id, x, y, w: a, h: b, picture: paint(a, b, (g) => {
      g.strokeStyle = g.fillStyle = '#2c2410'; g.lineWidth = t * .07; g.font = `700 ${t}px ${DRAWN}`; g.textAlign = 'center'; g.textBaseline = 'middle';
      const room = wide(text, t) + t * .6, m = t * .5, line = (...p) => { g.beginPath(); p.forEach(([u, v], i) => (i ? g.lineTo(u, v) : g.moveTo(u, v))); g.stroke(); };
      if (up) { line([m, 0], [m, b]); line([0, g.lineWidth], [m * 2, g.lineWidth]); line([0, b - g.lineWidth], [m * 2, b - g.lineWidth]); g.textAlign = 'left'; g.fillText(text, m * 1.7, b / 2); } else {
        const fits = room < a * .8; line([0, m], fits ? [(a - room) / 2, m] : [a, m]); if (fits) line([(a + room) / 2, m], [a, m]);
        line([g.lineWidth, 0], [g.lineWidth, m * 2]); line([a - g.lineWidth, 0], [a - g.lineWidth, m * 2]); if (fits) g.fillText(text, a / 2, m); }
    }) });
    if (!up && wide(text, t) + t * .6 >= long * .8) { const q = wide(text, t) + 1; out.push({ id: `${id} text`, x: o.mid[0] - q / 2, y: y - t * .9, w: q, h: t * 1.2, picture: paint(q, t * 1.2, (g) => { g.fillStyle = '#2c2410'; g.font = `700 ${t}px ${DRAWN}`; g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillText(text, q / 2, t * .6); }) }); }
  };
  one('wide', w, x0, y0 - gap - t * 1.5, false); one('deep', d, x0 + w + gap, y0, true);
  return out;
}

const moves = view && Moves({ view, box, el, button, ask, oops, SAFE, Tries, Look, laid, side: sideOf, tell: (name, text, picture) => { if (name !== open) return; put(open, text, []); if (can() && picture) tray.add([new File([picture], 'place.png', { type: 'image/png' })]); if (phone.matches && !level) { level = 1; room(); } typing.focus(); }, stage: () => stage(), clear: (on) => { level = on ? 0 : 1; room(); } });
async function stage() {
  const turn = ++drawing, tags = $('#tags');
  if (!view) { $('#wait').textContent = 'This browser can\'t show 3D.'; return; }
  const p = part(), shown = p?.away ? [p] : parts.filter((x) => !x.away);
  const wait = setTimeout(() => { if (turn === drawing) $('#wait').textContent = 'Fetching your parts'; }, 500);
  const items = await Promise.all(shown.map(async (x) => {
    const v = x === p && older(p);
    if (x.shape) try { return { p: x, run: v ? v.run : x.shape, ...await shape(v ? { ...x, shape: v.run, models: v.models } : x) }; } catch (e) { oops(e); }
    return { p: x, bodies: [], size: [58, 30, 0] };
  }));
  const before = older(p); let newest = null;
  if (before) try { newest = { ...await shape(p), models: p.models, number: number(p.shape) }; } catch (e) { oops(e); }
  clearTimeout(wait);
  if (turn !== drawing) return;
  $('#wait').textContent = ''; $('#plates').replaceChildren(); tags.replaceChildren();
  const plates = arrange(items), on = p ? plates.findIndex((l) => l.some((o) => o.p === p)) : -1;
  plate = on >= 0 ? on : Math.min(plate, Math.max(0, plates.length - 1));
  if (!p && plates.length > 1) plates.forEach((_, n) => { const b = button('', `Plate ${n + 1}`, () => { plate = n; stage(); }); b.setAttribute('aria-pressed', n === plate); $('#plates').append(b); });
  const here = (plates[plate] || []).filter((o) => !p || o.p === p), one = p && here[0];
  const names = p ? [] : here.map((o) => ({ ...name(o), o }));
  for (const n of names) { n.b = button(`tag ${n.o.p.state}`, n.o.p.title, () => go(n.o.p.name)); n.b.append(el('small', '', WORD[n.o.p.state])); tags.append(n.b); }
  const spots = p ? [] : here.filter((o) => !o.bodies.length).map((o) => ({ id: `spot ${o.p.name}`, x: o.mid[0] - 27, y: o.mid[1] - 13, w: 54, h: 26, picture: paint(54, 26, (g) => { g.strokeStyle = '#2c2410'; g.lineWidth = .7; g.setLineDash([3, 2]); g.strokeRect(1, 1, 52, 24); }) }));
  const cm = [5, 10, 15, 20, 25].flatMap((n) => [[n * 10 - 5, -26], [-15, n * 10 - 4]].map(([x, y], i) => ({ id: `cm ${n} ${i}`, x, y, w: 10, h: 8, picture: paint(10, 8, (g) => { g.fillStyle = '#8fbcab'; g.font = `700 6px ${DRAWN}`; g.textAlign = 'center'; g.fillText(n, 5, 6); }) })));
  const high = one ? one.size[2] : 0;
  view.growing = !!p?.job?.busy; if (view.of !== `${open} ${look}`) { view.of = `${open} ${look}`; view.cut = 1; print.at(1); $('#height input').value = 1000; }
  view.set(moves.dress(p, before ? null : one, {
    id: p ? `part ${p.name}` : `plate ${plate}`, high,
    mid: one ? [one.mid[0] + one.size[0] * .03, one.mid[1] - 2, high * .4] : [128, 120, 0], radius: one ? Math.max(18, Math.hypot(...one.size) / 2 * 1.32) : 174,
    bodies: here.flatMap((o) => o.bodies.map((b, i) => ({ id: `${o.p.name}/${o.run}/${i}`, points: b.points, at: [b.at[0] + o.mid[0], b.at[1] + o.mid[1], b.at[2]], ghost: !solid(o.p), cuts: o === one }))),
    decals: [...cm, ...spots, ...names, ...(one?.bodies.length ? measure(one) : [])],
    onframe: (at) => { for (const n of names) {
      const c = [[n.x, n.y], [n.x + n.w, n.y], [n.x, n.y + n.h], [n.x + n.w, n.y + n.h]].map((q) => at([...q, 0])), xs = c.map((q) => q[0]), ys = c.map((q) => q[1]), [l, r, t, b] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
      n.b.style.cssText = `left:${(l + r) / 2}px;top:${(t + b) / 2}px;width:${r - l}px;height:${Math.max(28, b - t)}px`;
    } },
  }));
  $('#height').hidden = !one?.bodies.length || view.growing || moves.on;
  print.show(one?.bodies.length && !view.growing && !moves.on ? { name: p.name, run: one.run, number: number(one.run), lines: p.versions.find((v) => v.run === one.run)?.lines, bodies: one.bodies, models: before ? before.models : p.models, mid: one.mid, high, newest, heard: () => tall(high) } : null); tall(high);
  if (p && !one?.bodies.length) $('#wait').textContent = 'Nothing drawn yet';
  $('#stage canvas').onclick = (e) => {
    if (view.cam.moved > 5) return;
    const r = e.target.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; if (open) return moves.tap(x, y); let best, least = Infinity;
    for (const o of here) {
      const c = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => view.project([o.mid[0] + (i & 1 ? .5 : -.5) * o.size[0], o.mid[1] + (i & 2 ? .5 : -.5) * o.size[1], i & 4 ? o.size[2] : 0]));
      const [l, t, rr, bb] = [Math.min(...c.map((q) => q[0])), Math.min(...c.map((q) => q[1])), Math.max(...c.map((q) => q[0])), Math.max(...c.map((q) => q[1]))];
      if (x >= l && x <= rr && y >= t && y <= bb && (rr - l) * (bb - t) < least) { least = (rr - l) * (bb - t); best = o.p.name; }
    }
    if (best) go(best);
  };
}
function tall(high) { const s = $('#height input'), show = () => { const m = print.minutes(), t = m == null ? '' : `after ${length(m)}`, h = `${(s.value / 1000 * high).toFixed(1)} mm`; $('#height output').replaceChildren(h, el('small', '', t)); s.setAttribute('aria-valuetext', `${h} ${t}`); }; s.oninput = () => { view.cut = +s.value / 1000; print.at(view.cut); show(); view.draw(); }; show(); }

// ---- the job sheet: what it is, what to do next, the facts, then the talk
const fold = (name, sum, ...inside) => { const d = el('details'); d.append(el('summary', '', name, el('span', '', sum)), el('div', '', null, ...inside)); d.dataset.name = name; return d; };
function printing(sum, p, run, ...facts) { // the fold about the print of one version
  const t = times?.({ el, length, ask }, p.name, run), d = fold('Print', sum, ...facts, ...(t ? [t.place] : []));
  d.ontoggle = () => { if (d.open) t?.open(); }; return d;
}
const pairs = (rows) => { const d = el('dl'); for (const [a, b] of rows) if (b != null && b !== '') d.append(el('dt', '', a), el('dd', '', String(b))); return d; };
const row = (title, text, act, cls = '') => { const b = button(`item ${cls}`, '', act); b.append(el('b', '', title), el('span', 'quiet', text)); return b; };
const NEXT = { ready: 'Print it, then say how it came out.', checked: 'Passed. Get it ready, or put it away.', blocked: 'Something has to be fixed first.', empty: 'Say in its chat what is missing.', broken: 'Its records can\'t be read.' };
const tools = (p) => ({ el, button, fold, oops, again: () => side(), ask: (body) => ask('/api/change', { name: p.name, seen: p.hand.seen, ...body }), load: () => load() }); // of the design as this sheet shows it, not as it is by now
const TESTS = { strength: 'strength', motion: 'moving parts' };

function versionRow(p, v) { // one version in the fold. What can be done with it goes under its line
  const about = `${v.state === 'done' ? v.problems ? 'Problems found' : 'Passed' : `${v.state[0].toUpperCase()}${v.state.slice(1)}`}: ${v.why}`, title = `Version ${number(v.run)}, ${date(v.date)}`;
  if (!v.models?.length) return el('div', 'version', null, el('div', 'item', null, el('b', '', title), el('span', 'quiet', `${about}${v.models ? '. It has no shape' : ''}`)));
  const b = row(title, about, () => see(v.run)); b.setAttribute('aria-pressed', v.run === (older(p)?.run || p.shape));
  return el('div', 'version', null, b, ...byHand.back(p, v, tools(p)));
}
function see(run) {
  if ($('#facts textarea')?.value || $('#facts [data-typed]')) return oops(Error('Keep or cancel what you are changing first.')); // side() would leave the old sheet standing
  look = run; side(); stage();
}

function side() {
  const s = $('#facts'), p = part(), v = older(p), was = new Set([...s.querySelectorAll('details[open]')].map((d) => d.dataset.name));
  if ((s.querySelector('textarea')?.value || s.querySelector('[data-typed]')) && s.dataset.of === open) return; // never wipe what is being typed
  $('#head').replaceChildren(); s.replaceChildren(); s.dataset.of = open;
  $('#say').hidden = !!v; // what is written there is about the newest version
  if (!p) home($('#head'), s); else if (v) past($('#head'), s, p, v); else about($('#head'), s, p);
  for (const d of s.querySelectorAll('details')) if (was.has(d.dataset.name)) d.open = true;
  room();
}
function home(h, s) {
  if (!known) { h.append(el('h1', '', 'Opening')); h.append(el('p', 'verdict quiet', 'Reading your parts. The first time takes a few seconds.')); return; }
  const here = parts.filter((p) => !p.away), gone = parts.filter((p) => p.away), needs = here.filter(wants), works = here.filter((p) => p.chat === 'works' || p.job?.busy);
  h.append(el('h1', '', needs.length ? `${needs.length} part${needs.length > 1 ? 's need' : ' needs'} you` : here.length ? 'All printed' : 'An empty plate'));
  h.append(el('p', 'verdict quiet', here.length ? 'White is printed. See-through is still to print.' : 'Describe something you want, and it will stand here.'));
  for (const p of needs) s.append(row(p.title, p.chat === 'asks' ? 'Claude has a question for you.' : NEXT[p.state], () => go(p.name), 'tape'));
  for (const p of works) s.append(row(p.title, p.job?.busy ? 'Being sliced now.' : 'Claude is working on it.', () => go(p.name)));
  s.append(...(adding?.offer() || []));
  const f = el('div'); f.id = 'folds'; s.append(f);
  if (here.length) f.append(fold('All parts', here.length, ...here.map((p) => row(p.title, WORD[p.state], () => go(p.name)))));
  if (gone.length) f.append(fold('Put away', gone.length, ...gone.map((p) => row(p.title, WORD[p.state], () => go(p.name)))));
  if (reach.can) f.append(fold('On your phone', reach.url ? 'on' : 'off',
    el('p', '', reach.url ? 'Open this address on a phone or computer that is signed in to your Tailscale:' : 'Lets your own devices on Tailscale open PrintOS, and nobody else. It works while PrintOS is open on this Mac.'),
    ...(reach.url ? [el('p', '', null, el('b', '', reach.url))] : []), el('div', 'acts', null, button('other', reach.url ? 'Turn off' : 'Turn on', () => act('/api/phone', { on: !reach.url })))));
  if (gaps.length) f.append(fold('What your printer does', 'measured', ...gaps.map((g) => el('p', '', g))));
}
function past(h, s, p, v) { // nothing here can act on the newest version
  h.append(button('back', 'All parts', () => go('')), el('h1', '', p.title), el('p', 'verdict', `You are looking at version ${number(v.run)} of ${number(p.versions[0].run)}`),
    el('div', 'acts', null, button('main', `Back to version ${number(p.shape)}${p.shape === p.versions[0].run ? ', the newest' : ''}`, () => see(''))));
  s.append(...onDesk(p, v.run, v.models));
  const f = el('div'); f.id = 'folds'; s.append(f); f.append(versions(p)); f.firstChild.open = true; if (times && v.lines) f.append(printing('', p, v.run));
}
const onDesk = (p, run, models) => models?.length ? desk?.(p, run, () => shape({ ...p, shape: run, models }), fine) || [] : [];
const versions = (p) => fold('Versions', p.versions.length, ...p.versions.map((v) => versionRow(p, v)));
function about(h, s, p) {
  const busy = p.job?.busy, a = el('div', 'acts'), job = (cls, name, text) => { const b = button(cls, name, () => { b.disabled = true; send(text); }); b.disabled = busy || !!p.chat; return b; };
  h.append(button('back', 'All parts', () => go('')), el('h1', '', p.title), el('p', `verdict ${wants(p) ? 'needs' : ''}`, busy ? 'Slicing now. This can take minutes.' : p.state === 'printed' ? 'Printed' : `${WORD[p.state]}${p.minutes && p.state !== 'blocked' ? `, ${length(p.minutes)} and ${p.grams} g` : ''}`)); (phone.matches ? s : h).append(a);
  const came = p.versions?.length < 2 && p.log.find((l) => l.kind === 'added'); if (came) s.append(el('p', 'quiet', came.text));
  if (p.file && !busy && ['ready', 'printed'].includes(p.state)) { const phones = shares(p);
    if (phones) { const s = button(p.state === 'ready' ? 'main' : 'other', 'Open in an app', () => { s.disabled = true; shareIt(p).catch(oops).finally(() => { s.disabled = false; }); }); a.append(s); }
    const b = button(p.state === 'ready' && !phones ? 'main' : 'other', OPEN, () => { b.disabled = true; b.textContent = 'Opening Bambu Studio'; const again = () => { b.disabled = false; b.textContent = OPEN; };
    openIt(p).then(() => setTimeout(again, 5000), (e) => { again(); oops(e); }); }); a.append(b); } // its window needs some seconds
  if (p.state === 'checked' && !busy) a.append(job('main', 'Get it ready to print', JOBS.ready));
  const stale = p.why?.length && p.why.every((w) => w.startsWith('The design or settings changed after')); // nothing to fix, only to slice
  if (p.state === 'blocked' && !stale && !busy) a.append(job(p.hand?.undo ? 'other' : 'main', 'Fix it', JOBS.fix(p)));
  if (p.state === 'blocked' && !busy) a.append(button(stale && !p.hand?.undo ? 'main' : 'other', 'Slice again', () => act('/api/slice', { name: p.name })));
  if (['ready', 'checked', 'printed'].includes(p.state) && !busy) a.append(job('other', 'Second opinion', JOBS.review));
  if (!a.children.length) a.remove();
  if (!busy) {
    if (p.job?.text && !p.why.length) s.append(el('p', 'why', p.job.text)); s.append(...byHand.undo(p, tools(p))); if (!p.hand?.undo?.sizes.length) for (const w of p.why) s.append(el('p', 'why', w));
    if (p.result) s.append(el('p', 'said', p.result.text)); else if (p.older) s.append(el('p', 'quiet said', `An earlier version, ${date(p.older.date)}: ${p.older.text}`));
    if (p.state === 'empty' && p.log[0]) s.append(el('p', 'said', p.log[0].text));
    if (p.run && p.shape && p.shape !== p.run) s.append(el('p', 'quiet', `You still see version ${+p.shape.slice(4)}: version ${+p.run.slice(4)} stopped before it had a shape.`));
    if (['ready', 'checked', 'blocked'].includes(p.state) && p.unsure?.length) s.append(el('div', 'beside', null, el('p', 'quiet', `Nobody measured: ${p.unsure.map((z) => `${z.what} (${z.mm} mm, ${z.how})`).join('; ')}. If it has to fit, measure it before you print.`),
      button('other', 'I measured it', () => { put(open, `I measured ${p.unsure.length === 1 ? `${p.unsure[0].what}: ` : 'the real thing: '}`, []); typing.focus(); grow(); })));
    const missing = Object.entries(p.tests || {}).filter(([, v]) => !v).map(([k]) => TESTS[k]);
    if (['ready', 'checked'].includes(p.state) && missing.length) s.append(el('div', 'beside', null, el('p', 'quiet', `Never tested: ${missing.join(' and ')}. Fine if nothing carries weight or moves.`), job('other', 'Test it', JOBS.test(missing))));
  }
  if (p.state === 'ready' && !busy) {
    const say = (text) => { const box = el('textarea'); box.value = text; box.setAttribute('aria-label', 'How it came out'); const keep = button('main', 'Keep this', () => { const text = box.value; box.value = ''; ask('/api/result', { name: p.name, run: p.run, text }).then(load).catch((e) => { box.value = text; oops(e); }); }); q.replaceWith(box, el('div', 'acts', null, keep, button('other', 'Cancel', () => { box.value = ''; side(); }))); box.focus(); };
    const q = el('div', 'acts', null, button('other', 'It works', () => say('Printed, and it works. ')), button('other', 'Something is wrong', () => { typing.value = 'I printed it, but '; tray.invite(); typing.focus(); grow(); }));
    s.append(el('h2', '', 'Did you print it?'), q);
  }
  s.append(...onDesk(p, p.shape, p.models));
  const f = el('div'); f.id = 'folds'; s.append(f);
  f.append(fold('Asked for', '', el('p', '', p.ask)), ...byHand.change(p, tools(p)));
  if (p.sizes?.length || p.other?.length) {
    const t = el('table'); t.append(el('tr', '', null, el('th', '', 'mm'), el('th', '', 'Asked'), el('th', '', 'Measured')));
    for (const z of p.sizes) t.append(el('tr', '', null, el('td', '', z.more ? `${z.what} (${z.more})` : z.what), el('td', '', z.asked.toFixed(2)), el('td', '', z.got.toFixed(2))));
    f.append(fold('Sizes', p.state === 'blocked' ? 'see above' : `${p.sizes.length} measured`, t, ...p.other.map((o) => el('p', '', o))));
  } else if (p.run && p.state !== 'blocked') f.append(fold('Sizes', 'none written down', el('p', '', 'Nobody wrote down a size for this part, so none was compared with what you asked for.')));
  if (p.tests && p.run) f.append(fold('Tests', `${Object.values(p.tests).filter(Boolean).length} of 2 done`, pairs([['Strength', p.tests.strength || 'Never run on this version'], ['Moving parts', p.tests.motion || 'Never run on this version']]),
    ...(p.shows?.again || []).map((k) => el('p', 'quiet', k === 'motion' ? 'Run the moving parts test again to see it move here.' : 'Run the strength test again to see its weak spots here.'))));
  if (p.minutes) f.append(printing(`${length(p.minutes)}, ${p.grams} g`, p, p.run, pairs([['File', p.file], ['Supports', p.support ? `${p.support} g` : 'none'], ['Walls', p.settings.wall_loops], ['Infill', p.settings.sparse_infill_density], ['Bambu warns', p.warnings.join(' ')]])));
  if (p.versions.length) f.append(versions(p));
  if (p.log.length) f.append(fold('Notes', p.log.length, ...p.log.map((l) => el('p', '', `${date(l.date)}${l.run ? `, version ${+l.run.slice(4)}` : ''}: ${l.text}`))));
  if (p.state !== 'broken') s.append(el('div', 'acts', null, button('other', p.away ? 'Take out again' : 'Put away', () => act('/api/away', { name: p.name, away: !p.away }).then(() => go('')))));
}

// ---- on a phone the sheet is pulled up over the plate, and the plate moves up to stay in sight
const phone = matchMedia('(max-width:820px)'); let level = 1, held = null;
const levels = () => { const all = visualViewport?.height || innerHeight, low = 26 + $('#head').offsetHeight + $('#say').offsetHeight + 24; return [low, Math.max(low, all * .52), all * .92]; };
function room(high) {
  if (!phone.matches) { $('#sheet').style.removeProperty('--sheet-high'); if (view) { view.inset.bottom = 0; view.draw(); } return; }
  const l = levels(), now = high ?? l[level];
  $('#sheet').style.setProperty('--sheet-high', `${now}px`); $('#sheet').style.bottom = `${Math.max(0, innerHeight - (visualViewport?.height || innerHeight) - (visualViewport?.offsetTop || 0))}px`;
  if (view) { view.inset.bottom = Math.min(now, l[1]); view.draw(); }
}
for (const e of [$('#grab'), $('#head')]) {
  e.onpointerdown = (x) => { if (!phone.matches || x.target.closest('button:not(#grab)')) return; held = { y: x.clientY, high: $('#sheet').offsetHeight, moved: 0 }; e.setPointerCapture(x.pointerId); $('#sheet').classList.add('held'); };
  e.onpointermove = (x) => { if (!held) return; held.moved = Math.max(held.moved, Math.abs(x.clientY - held.y)); held.now = Math.min(levels()[2], Math.max(levels()[0], held.high + held.y - x.clientY)); room(held.now); };
  e.onpointerup = e.onpointercancel = () => { if (!held) return; const l = levels(), { now, moved, high } = held; held = null; $('#sheet').classList.remove('held');
    if (moved > 6) { const way = now - high; level = l.reduce((b, v, i) => Math.abs(v - now - Math.sign(way) * 70) < Math.abs(l[b] - now - Math.sign(way) * 70) ? i : b, 0); } else level = (level + 1) % 3; room(); };
}
$('#grab').onkeydown = (e) => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); level = (level + 1) % 3; room(); } };
visualViewport?.addEventListener('resize', () => room()); addEventListener('resize', () => { room(); if (parts.length) stage(); });

// ---- the chat
let talk = null, chat = null, drafts = {};
function write(text) { // Claude's Markdown, as far as it is used in a chat. Only text nodes, so nothing in it can act.
  const out = el('div'); let list = null, code = null;
  const line = (e, t) => { for (const x of t.split(/(\*\*[^*]+\*\*|`[^`]+`)/)) e.append(/^\*\*./.test(x) ? el('b', '', x.slice(2, -2)) : /^`./.test(x) ? el('code', '', x.slice(1, -1)) : x); return e; };
  for (const t of text.split('\n')) {
    if (t.startsWith('```')) { if (code) code = null; else { code = el('pre'); out.append(code); } list = null; continue; }
    if (code) { code.append(t + '\n'); continue; }
    const item = /^\s*([-*]|\d+[.)])\s+(.*)/.exec(t);
    if (item) { const kind = /\d/.test(item[1]) ? 'OL' : 'UL'; if (list?.tagName !== kind) { list = el(kind); out.append(list); } list.append(line(el('li'), item[2])); continue; }
    list = null; if (t.trim()) out.append(line(el('p'), t.replace(/^#+\s+/, '')));
  }
  return out;
}
function message(e) {
  const m = el('div', `msg ${e.who}`);
  if (e.who === 'ai') m.append(write(e.text));
  else if (e.who === 'steps') m.append(steps(e, message));
  else if (e.pictures) m.append(e.text, sent(open, e));
  else if (e.who === 'did' && e.detail) m.append(el('details', '', null, el('summary', '', e.text), el('pre', '', e.detail)));
  else if (e.who === 'ask') {
    const exact = e.detail && el('details', '', null, el('summary', '', 'Exactly what'), el('pre', '', e.detail));
    if (e.answer) { m.classList.add('done'); m.append(el('b', '', `${e.text}. ${{ yes: 'You allowed it.', design: 'You let it design until it answered.', no: 'You said no.', gone: 'No answer reached Claude.' }[e.answer]}`)); return m; }
    m.append(el('b', '', e.text)); if (e.note) m.append(el('p', 'quiet', e.note)); if (e.warn) m.append(el('p', '', e.warn));
    if (e.change) m.append(el('pre', '', e.change)); if (exact) m.append(exact);
    const say = (answer) => { m.querySelectorAll('button').forEach((b) => { b.disabled = true; }); ask('/api/answer', { name: open, id: e.id, answer }).catch((x) => { m.querySelectorAll('button').forEach((b) => { b.disabled = false; }); oops(x); }); };
    m.append(el('div', 'acts', null, button('main', 'Allow', () => say('yes')), button('other', 'Not now', () => say('no'))));
    if (e.design) m.append(el('div', 'trust', null, button('', 'Let it design', () => say('design')), el('p', 'quiet', 'It then changes designs, slices and checks without asking, until it answers. Its design scripts are code that runs on this Mac.')));
  } else m.append(e.text);
  return m;
}
const seen = []; // what each line of the log was made of
function paper() {
  const log = $('#log'), body = $('#body'), low = body.scrollHeight - body.scrollTop - body.clientHeight < 80, list = rows(chat.events), all = list.map((e) => JSON.stringify(e)), talks = all.length || chat.busy || chat.next;
  if (!talks) { log.replaceChildren(); seen.length = 0; paper.last = 0; } else {
    if (!log.children.length) log.append(el('div', 'bar', null, el('b', '', 'The talk'), forget()));
    while (log.children.length > seen.length + 1) log.lastChild.remove();
    while (seen.length > all.length) { seen.pop(); log.lastChild.remove(); }
    all.forEach((t, i) => { if (seen[i] === t) return; const m = message(list[i]), was = log.children[i + 1]; if (was?.matches('.steps') && was.querySelector('details').open && m.matches('.steps')) m.querySelector('details').open = true; if (was) was.replaceWith(m); else log.append(m); seen[i] = t; });
    if (chat.live) log.append(message({ who: 'ai', text: chat.live }));
    if (chat.busy) log.append(message({ who: 'note', text: chat.events.some((e) => e.who === 'ask' && !e.answer) ? 'Waiting for your answer' : `${chat.doing}, ${length2(Date.now() / 1000 - chat.began)}` }));
    if (chat.next) log.append(waiting(open, chat.next, back, () => ask('/api/again', { name: open }).catch(oops), chat.busy));
    log.querySelector('.bar button').hidden = chat.busy;
  }
  keys();
  if (talks && (low || all.length > (paper.last ?? 0))) body.scrollTop = 1e7;
  paper.last = all.length;
}
function forget() { // it can't be brought back, so it takes two presses
  const b = button('', 'Start over', () => { if (b.dataset.sure) { ask('/api/forget', { name: open }).catch(oops); return; } b.dataset.sure = 1; b.textContent = 'Really forget it?'; setTimeout(() => { b.textContent = 'Start over'; delete b.dataset.sure; }, 4000); });
  return b;
}
const length2 = (s) => s < 60 ? `${Math.max(0, Math.round(s))} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`;
setInterval(() => { if (chat?.busy) paper(); if (parts.some((p) => p.job?.busy || p.chat)) load(); }, 2000);

async function listen() { // one question to the server stays open until there is news
  talk?.abort(); const mine = talk = new AbortController(), name = open; let at = 0, busy = false;
  chat = null; seen.length = 0; paper.last = 0; $('#log').replaceChildren(); $('#body').scrollTop = 0; keys();
  while (!mine.signal.aborted) {
    try {
      const c = await ask(`/api/chat?name=${encodeURIComponent(name)}&seen=${at}`, null, mine.signal);
      if (mine.signal.aborted) return;
      const ended = busy && !c.busy; at = c.seen; busy = c.busy; chat = c; paper(); heed(name, part()?.title || 'something new', c.events.some((e) => e.who === 'ask' && !e.answer) ? 'asks' : busy || c.next && !c.next.back ? 'works' : null);
      if (ended) await load();
      if (ended && c.moved && !open) return go(c.moved);
      await new Promise((r) => setTimeout(r, 120));
    } catch (e) { if (mine.signal.aborted) return; if (e.lost) { oops(e); at = 0; busy = true; } else oops(e); if (e.gone) return; await new Promise((r) => setTimeout(r, 2000)); }
  }
}
const typing = $('#say textarea');
const grow = () => { typing.style.height = '44px'; typing.style.height = `${Math.min(180, typing.scrollHeight)}px`; };
typing.oninput = () => { grow(); keys(); };
typing.onkeydown = (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('#say').requestSubmit(); } };
const can = () => !!chat && 'next' in chat; // an older server takes no pictures and keeps no second message
function keys() { sessionStorage.setItem(`draft ${open}`, typing.value); // the page can be loaded again at any time
  // while Claude works there is Stop, and Send as soon as there is something to send after it
  const more = !!typing.value.trim() || tray.any(); $('#stop').hidden = !chat?.busy; $('#send').hidden = !!chat?.busy && !(more && can()); $('#add').hidden = !can();
  $('#stop').classList.toggle('small', !$('#send').hidden);
}
function put(name, text, pics) { // back into the box it came from, before what was typed there since
  const join = (now) => [text.trim(), now].filter(Boolean).join('\n');
  if (name === open) { typing.value = join(typing.value); grow(); } else drafts[name] = join(drafts[name] || '');
  tray.put(name, pics); keys();
}
const send = (text, pics = []) => { const name = open; if (phone.matches && !level) { level = 1; room(); }
  return ask(pics.length ? '/api/pictures' : '/api/send', { name, text, later: true, ...(pics.length && { pictures: pics.map((p) => p.data) }) }).catch((x) => { put(name, text, pics); oops(x); }); };
let taking = false;
async function back() { if (taking) return; taking = true; const name = open; try { const m = await ask('/api/back', { name }); put(name, m.text, m.pictures.map(tray.made)); if (m.id) await ask('/api/back', { name, got: m.id }); } catch (e) { oops(e); } taking = false; }
$('#say').onsubmit = async (e) => { e.preventDefault(); const name = open; await tray.settled(); const text = typing.value; if (name !== open || !text.trim() && !tray.any() || chat?.busy && !can()) return; typing.value = ''; const pics = tray.empty(); grow(); keys(); send(text, pics); };
const desk = Ar?.({ el, ask, oops });
const adding = Add?.({ $, ask, button, el, oops, go, load });
tray.start(typing, can, () => { keys(); room(); }, adding);
$('#stop').onclick = () => ask('/api/stop', { name: open }).catch(oops);
typing.onfocus = () => { if (phone.matches && !level) { level = 1; room(); } };

// ---- where we are
async function load() {
  try { ({ parts, gaps, adds, ar: fine, phone: reach } = await ask('/api/parts')); known = true; adding?.can(adds); } catch (e) { return oops(e); }
  if (open && !part()) return go('');
  for (const p of parts) if (p.name !== open) heed(p.name, p.title, p.chat);
  side(); await stage();
}
function go(name, back) {
  drafts[open] = typing.value; open = name; look = ''; typing.value = drafts[open] ?? sessionStorage.getItem(`draft ${open}`) ?? ''; grow(); tray.show(open);
  typing.placeholder = name ? 'Ask, or say what to change' : 'Describe something to make';
  if (!back) history.pushState({ name }, '');
  side(); load(); listen();
}
onpopstate = (e) => go(e.state?.name || '', true);
$('#home').onclick = () => go('');
onfocus = () => { load(); if (chat) paper(); };
go('', true);
