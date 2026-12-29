// A model file from elsewhere becomes a part of its own: dropped anywhere on the page, or picked with the button.
const MODEL = /\.(stl|3mf)$/i;
export function Add({ $, ask, button, el, oops, go, load }) { // given, not imported: app.js waits for this file, so this one can't wait for app.js
  let most = 0, queue = Promise.resolve(); // most: bytes the server takes, 0 if it is an older one
  const pick = el('input'); pick.type = 'file'; pick.hidden = true; document.body.append(pick); // no `accept`: iPhones grey out kinds they don't know, such as 3MF
  pick.onchange = () => { add([...pick.files]); pick.value = ''; };
  function add(files) { // one after the other: each may be large
    if (!most) return oops(Error('Only pictures can be added here.'));
    const models = files.filter((f) => MODEL.test(f.name)); let last;
    if (models.length < files.length) oops(Error('Only pictures, or models as STL or 3MF, can be added here.'));
    for (const f of models) queue = queue.then(async () => {
      if (f.size > most) return oops(Error(`${f.name} is too large. ${most / 1e6} MB is the most.`));
      const p = el('p', '', `Adding ${f.name}`); p.id = 'adding'; p.role = 'status'; document.body.append(p);
      try { last = (await ask(`/api/add?file=${encodeURIComponent(f.name)}`, f)).name; } catch (e) { oops(e); } finally { p.remove(); }
    });
    if (models.length) queue = queue.then(() => { if (last && models.length === 1) go(last); else if (last) load(); });
  }
  return { add, can: (limit) => { most = limit || 0; }, over: (on) => $('#stage').classList.toggle('over', on && !!most),
    offer: () => most ? [el('div', 'beside', null, el('p', 'quiet', 'Have an STL or 3MF?'), button('other', 'Add a file', () => pick.click()))] : [] };
}
