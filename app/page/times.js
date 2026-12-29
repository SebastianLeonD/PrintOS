// What takes the time in a print, in the "Print" fold. The server shares the slicer's own total out over these, in seconds.
import { COLOURS } from '/print.js';

const line = (i) => COLOURS[i], NONE = 'var(--line)'; // nothing is laid down, so it has no colour among the lines
const SORTS = { outer: ['Outer walls', line(0)[1]], inner: ['Inner walls', line(0)[1]], fill: line(1), face: line(2), bridge: line(3), support: line(4), brim: line(5),
  move: ['Moving without printing', NONE], film: ['Stepping aside for a time-lapse', NONE], start: ['Warming up and measuring', NONE] };
const known = new Map();

export function rows(spent) { // largest first, without what is too small to matter
  const total = Object.values(spent).reduce((a, b) => a + b, 0);
  return Object.entries(spent).filter(([k, s]) => SORTS[k] && s / total >= 0.03).sort((a, b) => b[1] - a[1]).map(([k, s]) => ({ name: SORTS[k][0], colour: SORTS[k][1], minutes: s / 60, share: s / total }));
}
export function tip(spent) { // one at most: the first that stands out
  const total = Object.values(spent).reduce((a, b) => a + b, 0), over = (k, share) => (spent[k] || 0) / total >= share;
  if (over('support', 0.25)) return 'Supports take over a quarter of the time. Another way to lay it down may save them: ask in the chat to try it in several poses.';
  if (over('start', 0.3)) return 'Warming up takes this long for every print, however small. Printing several parts at once shares it.';
  if (over('fill', 0.35)) return 'Filling stands out. Less infill is faster, if the part need not carry much.';
  if (over('film', 0.1)) return 'Bambu counts the time-lapse even when you record none. Without one it should finish sooner.';
  return '';
}
export function times({ el, length, ask }, name, run) { // fetched when the fold is opened: reading a long print takes seconds
  const id = `${name}/${run}`, place = el('div', 'times'); let asked = false;
  const draw = (spent) => {
    const list = el('ul'), most = rows(spent), said = tip(spent);
    for (const r of most) { const bar = el('i'); bar.style.width = `${r.share / most[0].share * 100}%`; bar.style.background = r.colour; list.append(el('li', '', null, el('span', '', r.name), el('b', '', length(Math.max(1, r.minutes))), bar)); }
    place.replaceChildren(el('h3', '', 'What takes the time, roughly'), list, ...(said ? [el('p', '', said)] : []));
  };
  const open = () => {
    if (asked) return; asked = true;
    if (known.has(id)) return draw(known.get(id));
    place.replaceChildren(el('p', 'quiet', 'Reading what takes the time'));
    ask(`/api/times?name=${encodeURIComponent(name)}&run=${run}`).then((s) => { known.set(id, s); draw(s); }).catch((e) => { asked = false; place.replaceChildren(el('p', 'quiet', e.message)); });
  };
  return { place, open };
}
