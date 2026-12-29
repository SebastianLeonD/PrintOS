// Changing a design by hand. Each function gives the pieces that go into the job sheet, or none.
export function change(p, { el, button, fold, oops, again, ask, load }) {
  const all = p.hand?.fields || [];
  if (!all.length) return [];
  if (p.job?.busy || p.chat) return [fold('Change a size', 'wait', el('p', '', p.job?.busy ? 'It is being sliced. You can change it again after that.' : 'Claude is working on this part. You can change it once it has answered.'))];
  const form = el('form', 'sizes'), typed = {}, make = el('button', 'other', 'Make it'), leave = button('other', 'Leave it', () => { delete form.dataset.typed; load(); again(); });
  const line = (f) => {
    const id = `size ${f.id}`, box = el('input'), ties = el('div', 'ties'), hint = el('span', 'quiet', f.hint), name = el('label', '', f.label);
    Object.assign(box, { id, type: 'text', inputMode: f.whole ? 'numeric' : 'decimal', value: f.value, autocomplete: 'off' });
    name.htmlFor = id; if (f.hint) { hint.id = `${id} hint`; box.setAttribute('aria-describedby', hint.id); }
    for (const a of f.asked) { // the check compares with what was asked for, so that may have to change too
      const tick = el('input'); tick.type = 'checkbox'; tick.checked = a.near; tick.value = JSON.stringify([f.id, a.i]);
      ties.append(el('label', '', null, tick, el('span', '', `You asked for “${a.what}” ${a.mm} mm. Change that too`)));
    }
    ties.hidden = true;
    box.oninput = () => {
      if (box.value.trim().replace(',', '.') === String(f.value)) delete typed[f.id]; else typed[f.id] = box.value;
      ties.hidden = !(f.id in typed); const some = Object.keys(typed).length > 0;
      make.disabled = !some; leave.hidden = !some; if (some) form.dataset.typed = 1; else delete form.dataset.typed;
    };
    box.onfocus = () => box.select();
    return el('div', 'size', null, el('div', '', null, name, hint), box, el('span', 'unit', f.unit), ties);
  };
  const first = all.filter((f) => f.first), rest = all.filter((f) => !f.first);
  form.append(...first.map(line)); if (rest.length) form.append(fold('More sizes', rest.length, ...rest.map(line)));
  make.disabled = true; leave.hidden = true;
  form.append(el('p', 'quiet', 'It is then built, sliced and checked as a new version.'), el('div', 'acts', null, make, leave));
  form.onsubmit = (e) => {
    e.preventDefault(); if (make.disabled) return; make.disabled = true;
    const asked = [...form.querySelectorAll('.ties:not([hidden]) input:checked')].map((t) => JSON.parse(t.value));
    ask({ do: 'sizes', sizes: typed, asked }).then(() => { delete form.dataset.typed; return load(); }).catch((x) => { make.disabled = false; oops(x); });
  };
  return [fold('Change a size', `${all.length}`, form)];
}
const press = (b, body, { ask, load, oops }) => { b.disabled = true; ask(body).then(load).catch((e) => { b.disabled = false; oops(e); }); };

export function back(p, v, tools) {
  if (!p.hand?.back.includes(v.run) || p.job?.busy || p.chat) return [];
  const b = tools.button('other', 'Go back to this version', () => press(b, { do: 'version', run: v.run }, tools));
  b.setAttribute('aria-label', `Go back to version ${+v.run.slice(4)}`);
  return [tools.el('span', 'acts', null, b)];
}

export function undo(p, tools) {
  const u = p.hand?.undo, { el, button } = tools;
  if (!u || p.chat) return [];
  const put = button('main', 'Put it back', () => press(put, { do: 'undo' }, tools)), acts = el('div', 'acts', null, put);
  const out = [el('p', '', null, el('b', '', `Your change: ${u.why}. `), u.sizes.length ? 'Now these sizes differ from what was asked for. Is that what you want?' : /^The design script failed/.test(p.why[0]) ? 'The design can\'t be made that way, so nothing was sliced. What it said:' : 'It did not pass:')];
  if (u.sizes.length) {
    out.push(el('ul', 'differs', null, ...u.sizes.map((s) => el('li', '', `${s.what}: ${s.asked} mm becomes ${s.got} mm`))));
    const yes = button('other', 'Yes, I want these sizes', () => press(yes, { do: 'asked' }, tools)); acts.append(yes);
  }
  return u.sizes.length ? [...out, acts] : [acts, ...out];
}
