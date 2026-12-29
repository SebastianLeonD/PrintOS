// What the printer really lays down, up to a height, and what an older version has that the newest has not. Both stand in place of the drawn part.
import { box } from '/view.js';

export const COLOURS = [['Walls', '#f6f5ee'], ['Filling', '#e08a3c'], ['Top and bottom', '#cbb9ea'], ['Bridges, over open air', '#3b4a63'], ['Supports, to break off', '#c8327a'], ['Brim, to peel off', '#8d9a95']];
const SAME = '#b9c2be', OLD = '#d9622b', NEW = '#7446c4';
const MANY = 300000; // lines drawn at once. Above it only the upper layers have their inside, so a phone keeps up
const MODELS = 64, LINE = 14; // bytes a line takes
const rgb = (h) => [1, 3, 5].map((i) => parseInt(h.slice(i, i + 2), 16) / 255);

const CAMERA = `uniform vec4 cam;uniform vec4 look;uniform vec3 mid;
vec4 place(vec3 q){vec3 c=q-mid;float ca=cos(cam.x),sa=sin(cam.x),ce=cos(cam.y),se=sin(cam.y),X=ca*c.x+sa*c.y,Y=-sa*c.x+ca*c.y,w=1.+(ce*Y-se*c.z)/look.x;
  return vec4(X*cam.z/cam.w+look.y*w,(ce*c.z+se*Y)*cam.z+look.z*w,1.1429*w-.857,w);} // as in view.js
float light(vec3 n){float ca=cos(cam.x),sa=sin(cam.x),ce=cos(cam.y),se=sin(cam.y),y=-sa*n.x+ca*n.y;vec3 v=vec3(ca*n.x+sa*n.y,ce*n.z+se*y,se*n.z-ce*y);
  return clamp(.16+.74*max(0.,dot(v,normalize(vec3(-.45,.75,.55))))+.28*max(0.,dot(v,normalize(vec3(.7,.1,.5)))),0.,1.);}`;
// Each line is a small beam: its top, and of its sides only the two that face the eye.
const BEAM = `#version 300 es
precision highp float;precision highp int;
${CAMERA}
uniform vec2 shift[${MODELS}];uniform vec3 colours[6];uniform float top;
layout(location=0) in vec4 corner;layout(location=1) in vec4 ends;layout(location=2) in float high;layout(location=3) in vec4 kind;
out vec3 colour;out float across;out float wide;
void main(){vec2 s=shift[int(kind.w)],a=ends.xy*.01+s,b=ends.zw*.01+s,m=(a+b)*.5,d=b-a;float l=length(d),w=kind.x*.01;d=l>0.?d/l:vec2(1.,0.);vec2 n=vec2(-d.y,d.x);
  vec2 eye=mid.xy+look.x*cos(cam.y)*vec2(sin(cam.x),-cos(cam.x))-m;d*=dot(eye,d)<0.?-1.:1.;n*=dot(eye,n)<0.?-1.:1.;
  gl_Position=place(vec3(m+d*corner.x*(l*.5+w*.4)+n*corner.y*w*.5,(high-kind.y*(1.-corner.z))*.01));
  float t=light(corner.w<.5?vec3(0.,0.,1.):corner.w<1.5?vec3(n,0.):vec3(d,0.));
  across=corner.w<.5?corner.y:0.;wide=w;colour=colours[int(kind.z)]*mix(.5,1.,t)*(abs(high-top)<.5?1.:.78);}`;
const INK = `#version 300 es
precision highp float;in vec3 colour;in float across;in float wide;out vec4 o;
void main(){float near=1.-smoothstep(.12,.4,fwidth(across));o=vec4(colour*(1.-.3*near*smoothstep(.55,1.,abs(across))),1.);}`;
const BODY = `#version 300 es
precision highp float;
${CAMERA}
uniform vec3 at;layout(location=0) in vec3 p;layout(location=1) in vec3 n;out float lit;invariant gl_Position;
void main(){lit=light(n);gl_Position=place(p+at);}`;
// What lies nearest to the eye belongs to one version alone if the other begins further away. The neighbours are asked too: at an outline the other one is there, a pixel aside.
const DIFFER = `#version 300 es
precision highp float;precision highp int;
uniform sampler2D other;uniform vec3 same,alone;uniform float alpha,far;uniform bool only;in float lit;out vec4 o;
float deep(float z){return far*.857/(2.1429-2.*z);}
void main(){vec2 slope=vec2(dFdx(gl_FragCoord.z),dFdy(gl_FragCoord.z));ivec2 at=ivec2(gl_FragCoord.xy),most=textureSize(other,0)-1;bool mine=true;
  for(int i=-1;i<=1;i++)for(int j=-1;j<=1;j++){float z=texelFetch(other,clamp(at+ivec2(i,j),ivec2(0),most),0).r;
    float gap=deep(z)-deep(clamp(gl_FragCoord.z+dot(slope,vec2(i,j)),0.,1.));if((i==0&&j==0)?gap<.08:abs(gap)<.08)mine=false;}
  if(only&&!mine)discard;o=vec4((mine?alone:same)*mix(.45,1.,lit),alpha);}`;
const NOTHING = `#version 300 es
precision highp float;void main(){}`;

function join(gl, vertex, fragment) {
  const p = gl.createProgram();
  for (const [type, text] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
    const s = gl.createShader(type); gl.shaderSource(s, text); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s));
    gl.attachShader(p, s);
  }
  gl.linkProgram(p);
  return { p, at: (n) => gl.getUniformLocation(p, n) };
}

export function unpack(data) { // see pack() in lines.py
  const d = new DataView(data), n = d.getUint32(0, true), layers = [], kinds = new Set(); let from = 0;
  for (let i = 0; i < n; i++) { const o = 4 + 16 * i, to = d.getUint32(o + 8, true); layers.push({ z: d.getFloat32(o, true), minutes: d.getFloat32(o + 4, true), from, to, seen: d.getUint32(o + 12, true) }); from = to; }
  const lines = new Uint8Array(data, 4 + 16 * n); let models = 0;
  for (let i = 12; i < lines.length; i += LINE) { kinds.add(lines[i]); models = Math.max(models, lines[i + 1] + 1); }
  return { layers, lines, kinds: [...kinds].sort(), models };
}
export function runs(layers, count, most = MANY) { // which lines to draw for the first `count` layers, as [from, how many]
  const to = layers[count - 1]?.to || 0; let whole = count; const out = [];
  while (whole && to - layers[whole - 1].from <= most) whole--;
  if (count && whole === count) whole--;
  for (const l of layers.slice(0, whole)) out.push([l.from, l.seen]);
  if (count) out.push([layers[whole].from, to - layers[whole].from]);
  return out;
}

const key = ([x, y, z]) => ((Math.round(x * 50) + 40000) * 1e5 + Math.round(y * 50) + 40000) * 1e5 + Math.round(z * 50) + 40000;
export function fit(old, now) { // how far to move the newest so that it lies on the old one: as it was drawn, or edge on edge, whichever makes most corners meet
  const a = box(old), b = box(now), z = a.lo[2] - b.lo[2], corners = new Set(), step = 3 * Math.max(1, Math.floor(now.length / 60000));
  for (let i = 0; i < old.length; i += 3) corners.add(key([old[i], old[i + 1], old[i + 2]]));
  let best = [0, 0, z], most = -1;
  for (const [x, y] of [[0, 0], ...[a.lo, a.hi].flatMap((p, i) => [a.lo, a.hi].map((q, j) => [p[0] - [b.lo, b.hi][i][0], q[1] - [b.lo, b.hi][j][1]])), [0, 1].map((i) => (a.lo[i] + a.hi[i] - b.lo[i] - b.hi[i]) / 2)]) {
    let met = 0; for (let i = 0; i < now.length; i += step) met += corners.has(key([now[i] + x, now[i + 1] + y, now[i + 2] + z]));
    if (met > most) { most = met; best = [x, y, z]; }
  }
  if (!most) best = [0, 1].map((i) => (a.lo[i] + a.hi[i] - b.lo[i] - b.hi[i]) / 2).concat(z);
  return best;
}
const equal = (a, b) => a.length === b.length && a.every((v, i) => v === b[i]);

export function Print(view, note, fetchLines) {
  const { gl } = view, kept = new Map(), corners = [];
  for (const f of [(a, b) => [a, b, 1, 0], (a, b) => [a, 1, (b + 1) / 2, 1], (a, b) => [1, a, (b + 1) / 2, 2]]) for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]]) corners.push(...f(a, b));
  let beam, body, depth, corner, now = null, cut = 1, lines = null, buffer = null, array = null, pair = null, sheets = null, turn = 0;
  const say = (rows, text) => {
    note.hidden = !rows.length && !text;
    note.replaceChildren(...rows.map(([t, c]) => { const p = document.createElement('span'), i = document.createElement('i'); i.style.background = c; p.append(i, t); return p; }), ...(text ? [text] : []));
  };
  function told() {
    if (!now) return say([]);
    if (cut < 1 && now.lines) return lines?.failed ? say([], `${lines.failed} This is the drawn shape, cut open.`) : lines ? say(lines.kinds.map((k) => COLOURS[k])) : say([], 'Reading what the printer will do');
    if (cut < 1 || !now.newest) return say([]);
    if (pair.same) return say([], `The shape is the same as in version ${now.newest.number}.`);
    say([['The same in both', SAME], [`Only in version ${now.number}`, OLD], [`Only in version ${now.newest.number}`, NEW]], pair.missing ? `Not shown: ${pair.missing} model${pair.missing > 1 ? 's' : ''} that only version ${now.newest.number} has.` : 'Turn it and come close: small ones are easy to miss.');
  }
  const forget = () => { if (buffer) gl.deleteBuffer(buffer); if (array) gl.deleteVertexArray(array); buffer = array = lines = null; };
  async function get() {
    if (lines || !now?.lines) return;
    const mine = ++turn, id = `${now.name}/${now.run}`;
    if (!kept.has(id)) { while (kept.size > 3) kept.delete(kept.keys().next().value); kept.set(id, fetchLines(now.name, now.run).then(unpack)); }
    let got; try { got = await kept.get(id); if (got.models > MODELS) throw Error('There are too many models to show line by line.'); } catch (e) { kept.delete(id); got = { failed: e.message.replace(/\.?$/, '.') }; }
    if (mine !== turn) return;
    lines = got; told(); now.heard?.(); view.draw();
  }
  function show(next) {
    const same = now && next && now.name === next.name && now.run === next.run;
    if (!same) { forget(); turn++; }
    now = next; pair = null;
    if (now?.newest) {
      const left = [...now.newest.bodies.entries()], names = now.newest.models, two = now.bodies.map((o, i) => {
        const n = left.findIndex(([j]) => names[j] === now.models[i] || names.length === 1 && now.models.length === 1);
        if (n < 0) return null;
        const [, b] = left.splice(n, 1)[0], by = fit(o.points, b.points), at = [now.mid[0] + o.at[0] + by[0], now.mid[1] + o.at[1] + by[1], o.at[2] + by[2]];
        return { points: b.points, at, same: equal(o.points, b.points) };
      });
      pair = { now: two.filter(Boolean), missing: left.length, same: !left.length && two.every((t) => t?.same) };
    }
    if (cut < 1) get();
    told();
  }
  const height = () => cut * now.high + 1e-3, count = () => { const h = height(); let n = 0; while (n < lines.layers.length && lines.layers[n].z <= h) n++; return n; };

  function camera(q, s) { gl.useProgram(q.p); gl.uniform4f(q.at('cam'), ...s.cam); gl.uniform4f(q.at('look'), ...s.look); gl.uniform3f(q.at('mid'), ...s.mid); }
  function beams(s) {
    beam ||= join(gl, BEAM, INK);
    if (!corner) { corner = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, corner); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(corners), gl.STATIC_DRAW); }
    if (!buffer) {
      buffer = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, buffer); gl.bufferData(gl.ARRAY_BUFFER, lines.lines, gl.STATIC_DRAW); array = gl.createVertexArray();
      gl.bindVertexArray(array); gl.bindBuffer(gl.ARRAY_BUFFER, corner); gl.vertexAttribPointer(0, 4, gl.FLOAT, false, 0, 0);
      for (const i of [0, 1, 2, 3]) gl.enableVertexAttribArray(i);
      for (const i of [1, 2, 3]) gl.vertexAttribDivisor(i, 1);
    }
    camera(beam, s); gl.bindVertexArray(array); gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    const shift = new Float32Array(MODELS * 2); now.bodies.forEach((b, i) => { if (i < MODELS) { b.low ||= box(b.points).lo; shift[i * 2] = now.mid[0] + b.at[0] + b.low[0]; shift[i * 2 + 1] = now.mid[1] + b.at[1] + b.low[1]; } });
    gl.uniform2fv(beam.at('shift'), shift); gl.uniform3fv(beam.at('colours'), COLOURS.flatMap(([, c]) => rgb(c)));
    const n = count(); gl.uniform1f(beam.at('top'), n ? Math.round(lines.layers[n - 1].z * 100) : -1);
    for (const [from, many] of runs(lines.layers, n)) {
      const o = from * LINE; gl.vertexAttribPointer(1, 4, gl.SHORT, false, LINE, o); gl.vertexAttribPointer(2, 1, gl.UNSIGNED_SHORT, false, LINE, o + 8); gl.vertexAttribPointer(3, 4, gl.UNSIGNED_BYTE, false, LINE, o + 10);
      gl.drawArraysInstanced(gl.TRIANGLES, 0, 18, many);
    }
    gl.bindVertexArray(null);
  }
  function differ(s) {
    body ||= join(gl, BODY, DIFFER); depth ||= join(gl, BODY, NOTHING);
    if (sheets?.w !== s.w || sheets.h !== s.h) {
      for (const t of sheets?.all || []) { gl.deleteTexture(t.texture); gl.deleteFramebuffer(t.frame); }
      sheets = { w: s.w, h: s.h, all: [0, 1].map(() => {
        const texture = gl.createTexture(), frame = gl.createFramebuffer();
        gl.bindTexture(gl.TEXTURE_2D, texture); gl.texImage2D(gl.TEXTURE_2D, 0, gl.DEPTH_COMPONENT24, s.w, s.h, 0, gl.DEPTH_COMPONENT, gl.UNSIGNED_INT, null);
        for (const [n, v] of [['MIN_FILTER', gl.NEAREST], ['MAG_FILTER', gl.NEAREST], ['WRAP_S', gl.CLAMP_TO_EDGE], ['WRAP_T', gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, gl[`TEXTURE_${n}`], v);
        gl.bindFramebuffer(gl.FRAMEBUFFER, frame); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.DEPTH_ATTACHMENT, gl.TEXTURE_2D, texture, 0); gl.drawBuffers([gl.NONE]); gl.readBuffer(gl.NONE);
        return { texture, frame };
      }) };
    }
    const old = now.bodies.map((b) => ({ points: b.points, at: [now.mid[0] + b.at[0], now.mid[1] + b.at[1], b.at[2]] }));
    const solids = (q, list) => { for (const b of list) {
      const m = s.load(b.points); gl.uniform3f(q.at('at'), ...b.at);
      gl.bindBuffer(gl.ARRAY_BUFFER, m.p); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, m.n); gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 0, 0); gl.disableVertexAttribArray(2);
      gl.drawArrays(gl.TRIANGLES, 0, m.count);
    } };
    camera(depth, s); gl.bindTexture(gl.TEXTURE_2D, null);
    [old, pair.now].forEach((list, i) => { gl.bindFramebuffer(gl.FRAMEBUFFER, sheets.all[i].frame); gl.clear(gl.DEPTH_BUFFER_BIT); solids(depth, list); });
    gl.bindFramebuffer(gl.FRAMEBUFFER, null);
    camera(body, s); gl.uniform1f(body.at('far'), s.look[0]); gl.uniform3f(body.at('same'), ...rgb(SAME));
    const side = (list, other, colour, alpha, only) => { gl.bindTexture(gl.TEXTURE_2D, sheets.all[other].texture); gl.uniform3f(body.at('alone'), ...rgb(colour)); gl.uniform1f(body.at('alpha'), alpha); gl.uniform1i(body.at('only'), only); solids(body, list); };
    side(old, 1, OLD, 1, 0);
    gl.colorMask(false, false, false, false); side(pair.now, 0, NEW, 1, 1); gl.colorMask(true, true, true, true);
    gl.enable(gl.BLEND); side(pair.now, 0, NEW, .6, 1); gl.disable(gl.BLEND); // see-through, so the old shape stays in sight behind it
  }
  view.instead = (s) => {
    if (!now || view.growing) return false;
    if (cut < 1 && lines?.layers) beams(s); else if (cut === 1 && pair && !pair.same) differ(s); else return false;
    return true;
  };
  return {
    show,
    at(v) { cut = v; if (cut < 1) get(); told(); },
    minutes() { if (!(cut < 1) || !lines?.layers) return null; const n = count(), m = n ? lines.layers[n - 1].minutes : -1; return m < 0 ? null : m; },
  };
}
