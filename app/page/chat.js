// What belongs to the talk with Claude: the one-press jobs, pictures, the folded steps and the notice in the title.
import { $, ask, button, el, oops } from '/app.js';

// ---- the jobs, as Claude gets them. It works by AGENTS.md; these say what the owner wants from it.
export const JOBS = {
  ready: 'Get this ready to print: hand it over to the folder I print from, numbered after what is there.',
  fix: (p) => `This part is not ready to print. What stands in the way:\n${p.why.map((w) => `- ${w}`).join('\n')}\n\nFind the cause and fix it in the design or the settings, then slice it again. If it only says that something changed since the last slice, slice first and see. If it still does not pass, go on from what the new check says. After three tries without success, stop and tell me what you learned.\nKeep what I asked for and the sizes I gave. If it can only pass by changing one of those, ask me first. Never argue around a check, override it, or change a wanted size to match the model.\nDo not hand it over yet. End with a few plain sentences: what was wrong, what you changed, and whether it passes now.`,
  review: 'Give me an independent second opinion on this part. Follow skills/review/SKILL.md, and change nothing: no edits, no new slice, no notes, no handover.\nStart from what I asked for and look at the files yourself. Do not lean on what was said earlier in this chat, also not by you.\nAnswer in plain words, the worst problem first: what could go wrong with the real print, how sure you are, and the smallest test that would settle it. Then say what you did not check. If you find nothing serious, say that plainly and do not look for something to fill the list.',
  test: (missing) => `Never tested on this version: ${missing.join(' and ')}. First judge from what this part is for: does it carry weight or force, and does anything on it turn or slide? Tell me in a sentence or two.\nThen run only the test that fits: skills/strength/SKILL.md for weight or force, skills/motion/SKILL.md for moving parts. If neither fits, say so and run nothing. If the answer depends on something only I know, such as how heavy the load is, ask me before you test instead of guessing.\nDo not change the shape. If a test shows a weak spot, tell me what you would change and wait for my yes. If the test needs a new slice and this part was already handed over for printing, say at the end that it has to be handed over again.\nEnd with the result in plain words, and how far it can be trusted.`,
};

// ---- pictures: made small here, which also turns an iPhone's HEIC into JPEG and leaves out where it was taken
const LONG = 1600, MOST = 6, LARGEST = 2e6;
const trays = {}; let at = '', changed = () => {}, asked = false, adding = Promise.resolve();
const mine = () => (trays[at] ||= []);
async function shrink(file) {
  const url = URL.createObjectURL(file), img = new Image();
  try {
    img.src = url; await img.decode();
    const k = Math.min(1, LONG / Math.max(img.naturalWidth, img.naturalHeight)), c = document.createElement('canvas'), g = c.getContext('2d');
    c.width = Math.max(1, Math.round(img.naturalWidth * k)); c.height = Math.max(1, Math.round(img.naturalHeight * k));
    g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.drawImage(img, 0, 0, c.width, c.height);
    for (const q of [.85, .6, .35]) { const data = c.toDataURL('image/jpeg', q).split(',')[1]; if (data.length * .75 <= LARGEST) return tray.made(data); }
  } catch { /* said below */ } finally { URL.revokeObjectURL(url); }
  throw Error(`${file.name || 'That'} can't be read as a picture.`);
}
const blob = (bytes, type) => URL.createObjectURL(new Blob([bytes], { type }));
export const tray = {
  any: () => mine().length > 0,
  settled: () => adding,
  made: (data) => ({ data, url: blob(Uint8Array.from(atob(data), (c) => c.charCodeAt(0)), data.startsWith('iVBOR') ? 'image/png' : 'image/jpeg') }),
  empty() { const all = mine(); trays[at] = []; asked = false; draw(); return all; },
  put(name, pics) { trays[name] = [...pics, ...(trays[name] || [])]; draw(); },
  show(name) { at = name; asked = false; draw(); },
  invite() { asked = true; draw(); },
  add(files) { // one after the other: a phone has little memory for several large photos at once
    const name = at; adding = adding.then(async () => { for (const f of files) {
      if ((trays[name] ||= []).length >= MOST) { oops(Error(`At most ${MOST} pictures in one message.`)); break; }
      try { trays[name].push(await shrink(f)); draw(); } catch (e) { oops(e); }
    } });
  },
  can: () => false,
  start(typing, can, tell, models) {
    changed = tell; tray.can = can; const files = $('#files'), box = $('#say'), pictures = (d) => [...(d?.files || [])].filter((f) => f.type.startsWith('image/') || /\.hei[cf]$/i.test(f.name));
    $('#add').onclick = () => files.click();
    files.onchange = () => { tray.add([...files.files]); files.value = ''; };
    typing.addEventListener('paste', (e) => { const all = pictures(e.clipboardData); if (!all.length || !can() || e.clipboardData.getData('text/plain')) return; e.preventDefault(); tray.add(all); });
    const holds = (e) => e.dataTransfer?.types.includes('Files');
    addEventListener('dragover', (e) => { if (!holds(e)) return; e.preventDefault(); const only = [...e.dataTransfer.items].every((i) => i.type.startsWith('image/')); box.classList.toggle('over', only && can()); models?.over(!only); }); // anywhere: a miss would open the file instead of the page
    addEventListener('dragleave', (e) => { if (!e.relatedTarget) { box.classList.remove('over'); models?.over(false); } });
    addEventListener('drop', (e) => { if (!holds(e)) return; e.preventDefault(); box.classList.remove('over'); models?.over(false); const all = pictures(e.dataTransfer), rest = [...e.dataTransfer.files].filter((f) => !all.includes(f)); if (all.length && can()) tray.add(all); if (rest.length) { if (models) models.add(rest); else oops(Error('Only pictures can be added here.')); } });
  },
};
function draw() {
  const t = $('#tray'), all = mine();
  t.replaceChildren(...all.map((p, i) => { const img = el('img'); img.src = p.url; img.alt = `Picture ${i + 1}, not sent yet`;
    const out = button('', null, () => { all.splice(all.indexOf(p), 1); URL.revokeObjectURL(p.url); draw(); $('#say textarea').focus(); }); out.setAttribute('aria-label', `Take out picture ${i + 1}`); return el('span', '', null, img, out); }));
  if (asked && !all.length && tray.can()) t.append(el('p', 'quiet', 'A photo says a lot. Put a ruler beside it if a size is off.'), button('other', 'Add a photo', () => $('#files').click()));
  t.hidden = !t.children.length; changed();
}

const kept = new Map(); // pictures of the log, fetched once
function fetched(name, id) {
  if (!kept.has(id)) kept.set(id, ask(`/api/picture?name=${encodeURIComponent(name)}&id=${encodeURIComponent(id)}`).then((b) => blob(b, id.endsWith('png') ? 'image/png' : 'image/jpeg')).catch((e) => { kept.delete(id); throw e; }));
  return kept.get(id);
}
export function sent(name, e) {
  return el('div', `pics ${e.text ? 'under' : ''}`, null, ...e.pictures.map((id, i) => {
    const img = el('img'), about = `Picture ${i + 1} of ${e.pictures.length} you sent${e.text ? `: ${e.text.slice(0, 80)}` : ''}`; img.alt = about;
    fetched(name, id).then((url) => { img.src = url; }).catch(() => { img.alt = 'This picture is not there any more'; });
    const b = button('', null, () => { const d = $('#large'), big = d.querySelector('img'); big.src = img.src; big.alt = about; d.onclick = () => d.close(); d.showModal(); }); b.append(img); return b;
  }));
}
export function waiting(name, next, back, again, busy) {
  const m = el('div', 'msg me next', next.text); if (next.pictures.length) m.append(sent(name, next));
  if (next.back) m.append(el('p', 'quiet', 'This was not sent.'), ...(busy ? [] : [button('', 'Send it', again), ' '])); else m.append(el('p', 'quiet', 'Goes when Claude is done.'));
  m.append(button('', next.back ? 'Put it in the box' : 'Take it back', back)); return m;
}

// ---- what Claude did in a row is one line, which opens
const LOOKS = /^(Look|Search) /;
export function rows(events) {
  const out = [];
  for (const e of events) { const last = out.at(-1);
    if (e.who !== 'did' || !last || !['did', 'steps'].includes(last.who)) out.push(e);
    else if (last.who === 'steps') last.list.push(e); else out[out.length - 1] = { who: 'steps', list: [last, e] }; }
  return out;
}
export function steps({ list }, message) {
  const did = [...new Set(list.map((e) => e.text).filter((t) => !LOOKS.test(t)))], looks = list.filter((e) => LOOKS.test(e.text)).length, things = `ooked at ${looks} thing${looks === 1 ? '' : 's'}`;
  return el('details', '', null, el('summary', '', did.length ? `${did.slice(0, 3).join('; ')}${did.length > 3 ? ' and more' : ''}${looks ? ` (l${things})` : ''}` : `L${things}`), ...list.map(message));
}

// ---- the title says what happened while the page was not in front
const was = {};
export const front = () => !document.hidden && document.hasFocus();
export function heed(name, title, now) { // now: asks, works or nothing
  const before = was[name]; was[name] = now || '';
  if (front() || before === undefined || before === was[name]) return;
  if (now === 'asks') document.title = `● Claude asks: ${title}`;
  else if (!now) document.title = `● Claude is done: ${title}`;
  else if (before === 'asks') document.title = 'PrintOS';
}
const seen = () => { if (front()) document.title = 'PrintOS'; };
addEventListener('focus', seen); document.addEventListener('visibilitychange', seen);
