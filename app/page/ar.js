// The part standing on the owner's desk, through the camera. Only Safari on an iPhone or iPad can, and it says so itself.
const can = document.createElement('a').relList?.supports?.('ar');
export function Ar({ el, ask, oops }) { // given, not imported: app.js waits for this file
  let made = null, busy = ''; // the last one stays, so that a second look is at once
  const link = () => document.getElementById('ar');
  function dress(a) {
    const id = a.dataset.of, wait = busy === id;
    a.lastChild.textContent = wait ? 'Getting it ready' : 'See it on your desk'; a.setAttribute('aria-disabled', wait);
    a.href = made?.id === id ? made.url : '#';
  }
  async function get(p, run, id) {
    busy = id; dress(link());
    try {
      const data = await ask(`/api/ar?name=${encodeURIComponent(p.name)}&run=${run}`);
      if (busy !== id) return; // another part was asked for since
      if (made) URL.revokeObjectURL(made.url);
      made = { id, url: `${URL.createObjectURL(new Blob([data], { type: 'model/vnd.usdz+zip' }))}#allowsContentScaling=0` }; // its true size can't be pinched away
      busy = '';
    } catch (e) { if (busy === id) busy = ''; oops(e); }
    const a = link(); if (!a) return; // the sheet may have been drawn anew meanwhile
    dress(a); if (made?.id === id && a.dataset.of === id) a.click(); // should Safari want a finger for this, the next tap opens it
  }
  return (p, run, shape, most) => { // most: triangles, or nothing from an older server
    if (!can || !most || !run) return [];
    const id = `${p.name}/${run}`, a = el('a', 'other', null, el('img'), document.createTextNode('')), note = el('p', 'quiet', 'Through the camera, at its true size.');
    a.id = 'ar'; a.rel = 'ar'; a.dataset.of = id; a.download = `${p.title}.usdz`; a.firstChild.alt = ''; dress(a); // Safari wants a picture in it, even an empty one
    a.onclick = (e) => { if (made?.id === id) return; e.preventDefault(); if (busy !== id) get(p, run, id); };
    shape().then((s) => { if (s.bodies.reduce((n, b) => n + b.points.length / 9, 0) > most) note.textContent += ' Its finest details are left out there.'; }).catch(() => {});
    return [el('div', 'beside', null, note, a)];
  };
}
