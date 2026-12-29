import { View, box, points } from '/view.js';

const $ = (s) => document.querySelector(s);
function el(tag, cls, text, ...more) { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; e.append(...more); return e; }
const button = (cls, text, act) => { const b = el('button', cls, text); b.type = 'button'; b.onclick = act; return b; };

// The key comes in the address, once. It is kept for this tab only, and taken out of the address so it is not copied along.
const given = /^#([\w-]{40,})$/.exec(location.hash);
if (given) { sessionStorage.key = given[1]; history.replaceState(null, '', '/'); }
async function ask(path, body, signal) {
  let r;
  try { r = await fetch(path, { signal, headers: { 'X-Key': sessionStorage.key || '' }, ...(body && { method: 'POST', body: JSON.stringify(body) }) }); }
  catch (e) { if (e.name === 'AbortError') throw e; throw Object.assign(Error('PrintOS is not running any more. Open it again.'), { gone: true }); }
  if (r.ok) return path.startsWith('/api/model') ? r.arrayBuffer() : r.json();
  throw Object.assign(Error((await r.json().catch(() => ({}))).error || 'That did not work.'), { gone: r.status === 403 });
}
function oops(e) {
  if (e.name === 'AbortError') return;
  $('#oops')?.remove();
  const p = el('p', '', e.message); p.id = 'oops'; p.role = 'alert'; document.body.append(p);
  if (!e.gone) setTimeout(() => p.remove(), 7000);
}
const act = (path, body) => ask(path, body).then(load).catch(oops);

const WORD = { printed: 'Printed', ready: 'Ready to print', checked: 'Checks passed', blocked: 'Not ready', empty: 'Nothing sliced yet', broken: 'Can\'t be read' };
const PLATE = 256; // the A1's plate, in mm
const date = (d) => { const t = new Date(d.replace(' ', 'T')); return isNaN(t) ? d : t.toLocaleDateString('en-GB', { day: 'numeric', month: 'long' }); };
const length = (m) => m >= 60 ? `${Math.floor(m / 60)} h ${Math.round(m % 60)} min` : `${Math.round(m)} min`;
const view = View($('#stage canvas'));
let parts = [], gaps = [], open = '', plate = 0, away = false, drawing = 0;
const part = () => parts.find((p) => p.name === open);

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
function arrange(items) {
  const plates = [];
  for (const it of [...items].sort((a, b) => b.size[1] - a.size[1] || a.p.name.localeCompare(b.p.name))) {
    const w = it.size[0] + 10, d = it.size[1] + 24;
    const spot = (on) => { for (let y = PLATE - 4 - d; y >= 0; y -= 4) for (let x = 6; x + w <= PLATE - 2; x += 4) if (on.every((o) => x >= o.x + o.w || x + w <= o.x || y >= o.y + o.d || y + d <= o.y)) return { x, y }; };
    let n = plates.findIndex((on) => !on.whole && spot(on));
    if (n < 0) { n = plates.length; plates.push([]); }
    const at = spot(plates[n]) || { x: (PLATE - w) / 2, y: (PLATE - d) / 2 };
    if (w > PLATE - 8 || d > PLATE - 4) plates[n].whole = true; // larger than fits with its name: it gets a plate to itself
    plates[n].push({ ...it, ...at, w, d });
  }
  return plates;
}
const solid = (p) => p.state === 'printed';

async function stage() {
  const turn = ++drawing, p = part(), tags = $('#tags');
  $('#wait').textContent = view ? '' : 'This browser can\'t show 3D.';
  if (!view) return;
  const shown = p ? [p] : parts.filter((x) => !x.away);
  const wait = setTimeout(() => { if (turn === drawing) $('#wait').textContent = 'Loading the models'; }, 400);
  const items = await Promise.all(shown.map(async (x) => {
    if (x.shape) try { return { p: x, ...await shape(x) }; } catch (e) { oops(e); }
    return { p: x, bodies: [], size: [64, 34, 0] };
  }));
  clearTimeout(wait);
  if (turn !== drawing) return;
  tags.replaceChildren(); $('#plates').replaceChildren(); $('#wait').textContent = '';
  if (p) {
    const { bodies, size } = items[0], m = Math.max(size[0], size[1], 40) / 2 + 20;
    view.set({ id: p.name, bodies: bodies.map((b) => ({ ...b, ghost: !solid(p) })), plate: [-m, -m, m, m], high: size[2], fit: 1.1 });
    $('#wait').textContent = bodies.length ? '' : 'Nothing drawn yet';
    return;
  }
  const plates = arrange(items); plate = Math.min(plate, Math.max(0, plates.length - 1));
  if (plates.length > 1) plates.forEach((_, n) => { const b = button('', `Plate ${n + 1}`, () => { plate = n; stage(); }); b.setAttribute('aria-pressed', n === plate); $('#plates').append(b); });
  const here = (plates[plate] || []).map((o) => {
    const mid = [o.x + o.w / 2, o.y + 24 + o.size[1] / 2], b = button(`tag ${o.p.state}`, o.p.title, () => go(o.p.name));
    b.append(el('small', '', o.p.job?.busy ? 'Slicing' : WORD[o.p.state])); tags.append(b);
    return { ...o, mid, b, bare: !o.bodies.length };
  });
  view.set({ id: `plate ${plate}`, plate: [0, 0, PLATE, PLATE], high: 40,
    bodies: here.flatMap((o) => o.bodies.map((b) => ({ points: b.points, at: [b.at[0] + o.mid[0], b.at[1] + o.mid[1], b.at[2]], ghost: !solid(o.p) }))),
    onframe: (at) => { for (const o of here) { const [x, y] = at(o.bare ? [...o.mid, 0] : [o.mid[0], o.y + 22, 0]); o.b.style.left = `${x}px`; o.b.style.top = `${y}px`; o.b.classList.toggle('empty', o.bare); } } });
  $('#stage canvas').onclick = (e) => {
    if (open || view.cam.moved > 5) return;
    const r = e.target.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; let best, least = Infinity;
    for (const o of here) {
      const c = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => view.project([o.mid[0] + (i & 1 ? .5 : -.5) * o.size[0], o.mid[1] + (i & 2 ? .5 : -.5) * o.size[1], i & 4 ? o.size[2] : 0]));
      const [l, t, rr, bb] = [Math.min(...c.map((q) => q[0])), Math.min(...c.map((q) => q[1])), Math.max(...c.map((q) => q[0])), Math.max(...c.map((q) => q[1]))];
      if (x >= l && x <= rr && y >= t && y <= bb && (rr - l) * (bb - t) < least) { least = (rr - l) * (bb - t); best = o.p.name; }
    }
    if (best) go(best);
  };
}

// ---- the panel
const fold = (name, sum, ...inside) => { const d = el('details'); d.append(el('summary', '', name, el('span', '', sum)), el('div', '', null, ...inside)); d.dataset.name = name; return d; };
const pairs = (rows) => { const d = el('dl'); for (const [a, b] of rows) if (b != null && b !== '') d.append(el('dt', '', a), el('dd', '', String(b))); return d; };
const row = (title, text, act) => { const b = button('item', '', act); b.append(el('b', '', title), el('span', 'quiet', text)); return b; };
const NEXT = { ready: 'Print it, then say how it came out.', checked: 'It passed. Get it ready to print, or put it away.', blocked: 'Not ready to print.', empty: 'Nothing sliced yet.', broken: 'Its records can\'t be read.' };

function side() {
  const s = $('#side'), p = part(), was = new Set([...s.querySelectorAll('details[open]')].map((d) => d.dataset.name));
  if (s.querySelector('textarea')?.value && s.dataset.of === open) return; // never wipe what is being typed
  const top = s.dataset.of === open ? s.scrollTop : 0;
  s.replaceChildren(); s.dataset.of = open;
  if (!p) home(s); else about(s, p);
  for (const d of s.querySelectorAll('details')) if (was.has(d.dataset.name)) d.open = true;
  s.scrollTop = top;
}
function home(s) {
  const here = parts.filter((p) => !p.away), gone = parts.filter((p) => p.away), needs = here.filter((p) => p.state !== 'printed' || p.chat);
  s.append(el('h1', '', 'Your parts'), el('p', 'quiet', here.length ? 'At their real size, on a plate like yours. White is printed, see-through is not yet.' : 'Nothing here yet. Describe below what you want to make.'));
  if (needs.length) { s.append(el('h2', '', 'Needs you')); for (const p of needs) s.append(row(p.title, p.chat === 'asks' ? 'Claude has a question for you.' : p.chat ? 'Claude is working on it.' : p.job?.busy ? 'Being sliced now.' : NEXT[p.state], () => go(p.name))); }
  const f = el('div'); f.id = 'facts'; s.append(f);
  f.append(fold('All parts', here.length, ...here.map((p) => row(p.title, WORD[p.state], () => go(p.name)))));
  if (gone.length) f.append(fold('Put away', gone.length, ...gone.map((p) => row(p.title, WORD[p.state], () => go(p.name)))));
  if (gaps.length) f.append(fold('What this printer does', 'measured', ...gaps.map((g) => el('p', '', g))));
}
function about(s, p) {
  const busy = p.job?.busy;
  s.append(el('h1', '', p.title), el('p', 'quiet', p.ask), el('p', `state ${busy ? 'ready' : p.state}`, busy ? 'Slicing now. This can take minutes' : WORD[p.state]));
  if (!busy) {
    if (p.job?.text && !p.why.length) s.append(el('p', 'why', p.job.text)); for (const w of p.why) s.append(el('p', 'why', w));
    if (p.result) s.append(el('p', 'said', p.result.text)); else if (p.older) s.append(el('p', 'quiet said', `An earlier version, ${date(p.older.date)}: ${p.older.text}`));
    if (p.state === 'empty' && p.log[0]) s.append(el('p', 'said', p.log[0].text));
    if (p.run && p.shape && p.shape !== p.run) s.append(el('p', 'quiet', `The picture is still ${p.shape.replace('run-', 'version ')}: ${p.run.replace('run-', '')} stopped before it had a shape.`));
    const missing = Object.entries(p.tests || {}).filter(([, v]) => !v).map(([k]) => ({ strength: 'strength', motion: 'moving parts' })[k]);
    if (['ready', 'checked'].includes(p.state) && missing.length) s.append(el('p', 'quiet', `Never tested on this version: ${missing.join(' and ')}. Fine if nothing carries weight or moves.`));
  }
  const a = el('div', 'acts'); s.append(a);
  if (p.file && !busy && ['ready', 'printed'].includes(p.state)) a.append(button(p.state === 'ready' ? 'main' : 'other', 'Open in Bambu Studio', () => act('/api/open', { name: p.name, run: p.run })));
  if (p.state === 'checked' && !busy) a.append(button('main', 'Get it ready to print', () => send('Get this ready to print: hand it over to the folder I print from, numbered after what is there.')));
  if (['blocked', 'checked'].includes(p.state)) { const b = button(p.state === 'blocked' ? 'main' : 'other', 'Slice again', () => act('/api/slice', { name: p.name })); b.disabled = busy; a.append(b); }
  if (p.state === 'ready' && !busy) {
    s.append(el('h2', '', 'Did you print it?'));
    const say = (text) => { const box = el('textarea'); box.value = text; box.setAttribute('aria-label', 'How it came out'); const keep = button('main', 'Keep this', () => { const text = box.value; box.value = ''; ask('/api/result', { name: p.name, run: p.run, text }).then(load).catch((e) => { box.value = text; oops(e); }); }); q.replaceWith(box, el('div', 'acts', null, keep, button('other', 'Cancel', () => { box.value = ''; side(); }))); box.focus(); };
    const q = el('div', 'acts', null, button('other', 'It works', () => say('Printed, and it works. ')), button('other', 'Something is wrong', () => { const t = $('#say textarea'); t.value = 'I printed it, but '; t.focus(); }));
    s.append(q);
  }
  const f = el('div'); f.id = 'facts'; s.append(f);
  if (p.sizes?.length || p.other?.length) {
    const t = el('table'); t.append(el('tr', '', null, el('th', '', 'mm'), el('th', '', 'Asked'), el('th', '', 'Measured')));
    for (const z of p.sizes) t.append(el('tr', '', null, el('td', '', z.more ? `${z.what} (${z.more})` : z.what), el('td', '', z.asked.toFixed(2)), el('td', '', z.got.toFixed(2))));
    f.append(fold('Sizes', p.state === 'blocked' ? 'see above' : `${p.sizes.length} measured`, t, ...p.other.map((o) => el('p', '', o))));
  } else if (p.run) f.append(fold('Sizes', 'none written down', el('p', '', 'Nobody wrote down a size for this part, so none was compared with what you asked for.')));
  if (p.tests && p.run) f.append(fold('Tests', `${Object.values(p.tests).filter(Boolean).length} of 2 done`, pairs([['Strength', p.tests.strength || 'Never run on this version'], ['Moving parts', p.tests.motion || 'Never run on this version']])));
  if (p.minutes) f.append(fold('Print', `${length(p.minutes)}, ${p.grams} g`, pairs([['File', p.file], ['Supports', p.support ? `${p.support} g` : 'none'], ['Walls', p.settings.wall_loops], ['Infill', p.settings.sparse_infill_density], ['Bambu warns', p.warnings.join(' ')]])));
  if (p.versions.length) f.append(fold('Versions', p.versions.length, ...p.versions.map((v) => el('p', '', `${+v.run.slice(4)}, ${date(v.date)}, ${v.state === 'done' ? v.problems ? 'problems found' : 'passed' : v.state}: ${v.why}`))));
  if (p.log.length) f.append(fold('Notes', p.log.length, ...p.log.map((l) => el('p', '', `${date(l.date)}${l.run ? `, version ${+l.run.slice(4)}` : ''}: ${l.text}`))));
  if (p.state !== 'broken') s.append(el('div', 'acts', null, button('other', p.away ? 'Take out again' : 'Put away', () => act('/api/away', { name: p.name, away: !p.away }).then(() => go('')))));
}

// ---- the chat
let talk = null, chat = null, drafts = {}, hidden = false;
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
  else if (e.who === 'did' && e.detail) m.append(el('details', '', null, el('summary', '', e.text), el('pre', '', e.detail)));
  else if (e.who === 'ask') {
    m.append(el('b', '', e.answer ? e.text : `May Claude do this? ${e.text}`)); if (e.warn) m.append(el('p', '', e.warn)); if (e.detail) m.append(el('pre', '', e.detail));
    if (e.answer) m.append(el('p', 'quiet', { yes: 'You allowed it', design: 'You let it design until it answered', no: 'You said no', gone: 'Not answered in time' }[e.answer]));
    else {
      const say = (answer) => { m.querySelectorAll('button').forEach((b) => { b.disabled = true; }); ask('/api/answer', { name: open, id: e.id, answer }).catch(oops); };
      m.append(el('div', 'acts', null, button('main', 'Allow', () => say('yes')), button('other', 'Not now', () => say('no')), ...(e.design ? [button('other', 'Let it design', () => say('design'))] : [])));
      if (e.design) m.append(el('p', 'quiet', 'Let it design: change this folder\'s designs, slice and check without asking, until it answers. Its design scripts are code that runs on this Mac.'));
    }
  } else m.append(e.text);
  return m;
}
const seen = []; // what each line of the log was made of
function paper() {
  const log = $('#log'), low = log.scrollHeight - log.scrollTop - log.clientHeight < 60, all = chat.events.map((e) => JSON.stringify(e));
  const extra = chat.busy ? { who: 'note', text: chat.events.some((e) => e.who === 'ask' && !e.answer) ? 'Waiting for your answer' : `${chat.doing}, ${length2(Date.now() / 1000 - chat.began)}` } : null;
  while (log.children.length > seen.length) log.lastChild.remove();
  while (seen.length > all.length) { seen.pop(); log.lastChild.remove(); }
  all.forEach((t, i) => { if (seen[i] === t) return; const m = message(chat.events[i]); if (log.children[i]) log.children[i].replaceWith(m); else log.append(m); seen[i] = t; });
  if (chat.live) log.append(message({ who: 'ai', text: chat.live }));
  if (extra) log.append(message(extra));
  $('#paper').hidden = hidden || !(chat.events.length || chat.busy);
  $('#who').textContent = part()?.title || 'Something new'; $('#stop').hidden = !chat.busy; $('#send').hidden = chat.busy; $('#fresh').hidden = chat.busy;
  if (low || all.length !== paper.last) log.scrollTop = 1e7;
  paper.last = all.length;
}
const length2 = (s) => s < 60 ? `${Math.max(0, Math.round(s))} s` : `${Math.floor(s / 60)} min ${Math.round(s % 60)} s`;
setInterval(() => { if (chat?.busy) paper(); if (parts.some((p) => p.job?.busy || p.chat)) load(); }, 2000);

async function listen() { // one question to the server stays open until there is news
  talk?.abort(); const mine = talk = new AbortController(), name = open; let at = 0, busy = false;
  chat = null; seen.length = 0; $('#log').replaceChildren(); $('#paper').hidden = true; $('#stop').hidden = true; $('#send').hidden = false;
  while (!mine.signal.aborted) {
    try {
      const c = await ask(`/api/chat?name=${encodeURIComponent(name)}&seen=${at}`, null, mine.signal);
      if (mine.signal.aborted) return;
      const ended = busy && !c.busy; at = c.seen; busy = c.busy; chat = c; paper();
      if (ended) await load();
      if (ended && c.moved && !open) return go(c.moved);
      await new Promise((r) => setTimeout(r, 120));
    } catch (e) { if (mine.signal.aborted) return; oops(e); if (e.gone) return; await new Promise((r) => setTimeout(r, 2000)); }
  }
}
const typing = $('#say textarea');
const grow = () => { typing.style.height = '44px'; typing.style.height = `${Math.min(180, typing.scrollHeight)}px`; };
typing.oninput = grow;
typing.onkeydown = (e) => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); $('#say').requestSubmit(); } };
const send = (text) => { hidden = false; return ask('/api/send', { name: open, text }).catch((x) => { typing.value ||= text; grow(); oops(x); }); };
$('#say').onsubmit = (e) => { e.preventDefault(); const text = typing.value; if (!text.trim() || chat?.busy) return; typing.value = ''; grow(); send(text); };
$('#stop').onclick = () => ask('/api/stop', { name: open }).catch(oops);
$('#fold').onclick = () => { hidden = true; paper(); };
typing.onfocus = () => { if (hidden && chat) { hidden = false; paper(); } };
$('#fresh').onclick = (e) => { // it can't be brought back, so it takes two presses
  const b = e.target; if (b.dataset.sure) { ask('/api/forget', { name: open }).catch(oops); b.textContent = 'Start over'; delete b.dataset.sure; return; }
  b.dataset.sure = 1; b.textContent = 'Really forget this chat?'; setTimeout(() => { b.textContent = 'Start over'; delete b.dataset.sure; }, 4000);
};

// ---- where we are
async function load() {
  try { ({ parts, gaps } = await ask('/api/parts')); } catch (e) { return oops(e); }
  if (open && !part()) return go('');
  side(); await stage();
}
function go(name, back) {
  drafts[open] = typing.value; open = name; typing.value = drafts[open] || ''; grow(); hidden = false;
  typing.placeholder = name ? 'Ask, or say what to change' : 'Describe something to make';
  if (!back) history.pushState({ name }, '');
  $('#all').hidden = !name; side(); load(); listen();
}
onpopstate = (e) => go(e.state?.name || '', true);
$('#home').onclick = $('#all').onclick = () => go('');
onfocus = () => load();
$('#wait').textContent = 'Reading your parts';
go('', true);
