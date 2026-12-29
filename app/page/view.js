// The plate on its cutting mat, in 3D and at true scale. No libraries. Millimetres, z up, the plate's front left corner is 0, 0.
export const PLATE = 256;
// 10 times stronger than needed, 5, 3, 2, 1, breaks. Each step is darker than the last, so it also reads without seeing colour.
export const SAFE = ['#fffaea', '#fee9a8', '#f8ad50', '#d85f2a', '#962019', '#2a0a1c'];
export function points(stl) { // the corners of a binary STL, three to a triangle
  const d = new DataView(stl), n = d.getUint32(80, true), p = new Float32Array(n * 9);
  for (let i = 0; i < n; i++) for (let k = 0; k < 9; k++) p[i * 9 + k] = d.getFloat32(84 + 50 * i + 12 + 4 * k, true);
  return p;
}
export function box(p) {
  const lo = [Infinity, Infinity, Infinity], hi = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < p.length; i++) { const v = p[i], j = i % 3; if (v < lo[j]) lo[j] = v; if (v > hi[j]) hi[j] = v; }
  return { lo, hi };
}

const VERTEX = `#version 300 es
precision highp float;
uniform vec4 cam;uniform vec4 look;uniform vec3 mid,at;uniform int kind;uniform mat4 pose;uniform float bend;uniform vec2 load;
layout(location=0) in vec3 p;layout(location=1) in vec3 n0;layout(location=2) in vec2 t;layout(location=3) in float u;layout(location=4) in vec3 d;out vec3 vn,vp;out vec2 vt;out float vu;
void main(){vec3 q=(pose*vec4(p+d*bend,1.)).xyz+at,n=mat3(pose)*n0;vt=t;vu=u<0.?u:u*load.x+load.y;if(kind==3){q.xy+=vec2(.45,-.35)*q.z;q.z=.04;}vp=q;
  vec3 c=q-mid;float ca=cos(cam.x),sa=sin(cam.x),ce=cos(cam.y),se=sin(cam.y),X=ca*c.x+sa*c.y,Y=-sa*c.x+ca*c.y;
  float up=ce*c.z+se*Y,w=1.+(ce*Y-se*c.z)/look.x,ny=-sa*n.x+ca*n.y;
  vn=vec3(ca*n.x+sa*n.y,ce*n.z+se*ny,-(ce*ny-se*n.z));
  gl_Position=vec4(X*cam.z/cam.w+look.y*w,up*cam.z+look.z*w,1.1429*w-.857,w);}`;
const FRAGMENT = `#version 300 es
precision highp float;precision highp int;
in vec3 vn,vp;in vec2 vt;in float vu;uniform vec3 tint;uniform int kind;uniform float alpha,cut;uniform vec4 knife;uniform sampler2D ink;out vec4 o;
float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float block(vec2 p,vec2 a,vec2 b,float r){vec2 c=(a+b)*.5,s=(b-a)*.5-r,d=abs(p-c)-s;return length(max(d,0.))+min(max(d.x,d.y),0.)-r;}
float sheet(vec2 p){return min(block(p,vec2(0.),vec2(256.),7.),min(block(p,vec2(34.,-13.),vec2(84.,20.),6.),block(p,vec2(172.,-13.),vec2(222.,20.),6.)));} // with the two grips in front
float line(vec2 p,float every,float wide){vec2 g=abs(fract(p/every-.5)-.5)*every,f=fwidth(p);vec2 l=1.-smoothstep(vec2(wide),vec2(wide)+f*1.2,g);return max(l.x,l.y)*(1.-smoothstep(.12,.4,max(f.x,f.y)/every));}
const vec3 MAT=vec3(.169,.380,.322);
const vec3 SAFE[6]=vec3[6](${SAFE.map((c) => `vec3(${[1, 3, 5].map((i) => (parseInt(c.slice(i, i + 2), 16) / 255).toFixed(3))})`)});
void main(){
  if(kind==1){float far=1.-smoothstep(150.,420.,length(vp.xy-128.)),l=max(line(vp.xy,10.,.12)*.35,line(vp.xy,50.,.3)*.75);
    vec3 c=mix(MAT,vec3(.44,.65,.57),l*far);float s=smoothstep(7.,-3.,sheet(vp.xy-vec2(4.,-5.)));o=vec4(c*(1.-.38*s),1.);return;}
  if(kind==2){float d=sheet(vp.xy);if(d>0.)discard;float s=h(floor(vp.xy*2.2))*.6+h(floor(vp.xy*1.1))*.4;
    vec3 c=mix(vec3(.82,.71,.47),vec3(.60,.49,.27),s*.34);c+=.05*(vp.y/256.-.5);if(d>-1.4)c*=.80;o=vec4(c,1.);return;}
  if(kind==3){if(vp.z>cut+99.)discard;o=vec4(.05,.12,.08,.34*alpha);return;}
  if(kind==4){o=texture(ink,vt)*alpha;return;}
  if(vp.z>cut||dot(knife.xyz,vp)>knife.w)discard;
  if(kind==7){float a=.90+.10*max(0.,dot(normalize(vn),normalize(vec3(-.45,.75,.55)))); // flat colours, so they match the key
    vec3 c=vu<0.?vec3(.66)-.10*step(.5,fract((gl_FragCoord.x+gl_FragCoord.y)/9.)):vu<.1?SAFE[0]:vu<.2?SAFE[1]:vu<1./3.?SAFE[2]:vu<.5?SAFE[3]:vu<1.?SAFE[4]:SAFE[5];o=vec4(c*a,alpha);return;}
  if(!gl_FrontFacing){o=vec4(.86,.63,.36,alpha);return;} // where it is cut open you look at the inside, as at a half finished print
  vec3 n=normalize(vn);float a=max(0.,dot(n,normalize(vec3(-.45,.75,.55)))),b=max(0.,dot(n,normalize(vec3(.7,.1,.5))));
  float f=fwidth(vp.z)/.2,layer=(1.-smoothstep(.2,.55,f))*(.5+.5*cos(vp.z*31.4159))*step(.02,f); // real 0.2 mm layers, seen when you come close
  o=vec4(mix(vec3(.42,.53,.51),vec3(.965,.96,.935),clamp(.16+.74*a+.28*b,0.,1.))*(1.-.09*layer)*tint,alpha);}`;

export function View(canvas) {
  const gl = canvas.getContext('webgl2', { antialias: true, alpha: false, stencil: true });
  if (!gl) return null;
  const program = gl.createProgram();
  for (const [type, text] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
    const s = gl.createShader(type); gl.shaderSource(s, text); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s));
    gl.attachShader(program, s);
  }
  gl.linkProgram(program); gl.useProgram(program);
  const at = Object.fromEntries(['cam', 'look', 'mid', 'at', 'kind', 'alpha', 'cut', 'pose', 'bend', 'load', 'tint', 'knife'].map((n) => [n, gl.getUniformLocation(program, n)]));
  const sharp = gl.getExtension('EXT_texture_filter_anisotropic');
  const buffer = (a) => { const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, a, gl.STATIC_DRAW); return b; };
  const flat = (x0, y0, x1, y1, z) => buffer(new Float32Array([x0, y0, z, x1, y0, z, x1, y1, z, x0, y0, z, x1, y1, z, x0, y1, z]));
  const mat = { p: flat(-1600, -1600, 1900, 1900, -2), count: 6 }, sheet = { p: flat(-1, -14, PLATE + 1, PLATE + 1, 0), count: 6 };
  const corners = buffer(new Float32Array([0, 1, 1, 1, 1, 0, 0, 1, 1, 0, 0, 0]));
  const kept = new Map(); // points -> buffers, so turning back to a page costs nothing
  function load(p) {
    if (kept.has(p)) return kept.get(p);
    const n = new Float32Array(p.length);
    for (let i = 0; i < p.length; i += 9) {
      const a = p[i + 3] - p[i], b = p[i + 4] - p[i + 1], c = p[i + 5] - p[i + 2], d = p[i + 6] - p[i], e = p[i + 7] - p[i + 1], f = p[i + 8] - p[i + 2];
      const x = b * f - c * e, y = c * d - a * f, z = a * e - b * d, l = Math.hypot(x, y, z) || 1;
      for (let k = 0; k < 9; k += 3) { n[i + k] = x / l; n[i + k + 1] = y / l; n[i + k + 2] = z / l; }
    }
    kept.set(p, { p: buffer(p), n: buffer(n), count: p.length / 3 });
    return kept.get(p);
  }
  function dressed(b) { // a body may bring, for each corner, how near it is to giving way and how far it bends
    const m = load(b.points);
    if (b.near && !m.u) { m.u = buffer(b.near); if (b.bends) m.d = buffer(b.bends); }
    return m;
  }
  const STILL = [1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1];

  const cam = { az: -.38, el: .86, zoom: 1, moved: 0, mid: [128, 122, 0], radius: 168 }, out = { cam, cut: 1, growing: false, inset: { bottom: 0, more: 0 } };
  const calm = matchMedia('(prefers-reduced-motion:reduce)');
  let scene = { bodies: [], decals: [], high: 1 }, W = 1, H = 1, k = 1, oy = 0, move = null, asked = 0;
  const see = (b) => b.seen ?? 0;
  function project(p) {
    const c = p.map((v, i) => v - cam.mid[i]), ca = Math.cos(cam.az), sa = Math.sin(cam.az), ce = Math.cos(cam.el), se = Math.sin(cam.el);
    const X = ca * c[0] + sa * c[1], Y = -sa * c[0] + ca * c[1], w = 1 + (ce * Y - se * c[2]) / (3.4 * cam.radius);
    return [(X * k / (W / H) / w + 1) / 2 * W, (1 - (ce * c[2] + se * Y) * k / w - oy) / 2 * H];
  }
  function pick(x, y) { // the triangle seen at this place on the screen: { body, n, point }, the point in the body's own coordinates
    const ca = Math.cos(cam.az), sa = Math.sin(cam.az), ce = Math.cos(cam.el), se = Math.sin(cam.el), far = 3.4 * cam.radius, q = new Float64Array(9); let best = null, least = Infinity;
    const u = (2 * x / W - 1) * (W / H) / k, v = (1 - 2 * y / H - oy) / k; // what lies there is u w to the right and v w up, with w its distance
    for (const b of scene.bodies) if (b.show && b.picks) for (let p = b.points, i = 0; i < p.length; i += 9) {
      for (let j = 0; j < 9; j += 3) { const c = p[i + j] + b.at[0] - cam.mid[0], d = p[i + j + 1] + b.at[1] - cam.mid[1], e = p[i + j + 2] + b.at[2] - cam.mid[2], Y = -sa * c + ca * d, w = 1 + (ce * Y - se * e) / far;
        q[j] = (ca * c + sa * d) / w - u; q[j + 1] = (ce * e + se * Y) / w - v; q[j + 2] = w; }
      const s = [q[3] * q[7] - q[6] * q[4], q[6] * q[1] - q[0] * q[7], q[0] * q[4] - q[3] * q[1]], all = s[0] + s[1] + s[2];
      if (!all || s.some((a) => a / all < 0)) continue;
      const f = s.map((a, j) => a / q[j * 3 + 2]), sum = f[0] + f[1] + f[2], w = all / sum; // seen in perspective, a far corner counts for less
      if (w < least) { least = w; best = { body: b, n: i / 9, point: [0, 1, 2].map((a) => (p[i + a] * f[0] + p[i + 3 + a] * f[1] + p[i + 6 + a] * f[2]) / sum) }; }
    }
    return best;
  }
  function near(x, y) { for (const [i, j] of [[0, 0], [7, 0], [-7, 0], [0, 7], [0, -7], [14, 0], [-14, 0], [0, 14], [0, -14]]) { const hit = pick(x + i, y + j); if (hit) return hit; } return null; } // a finger is wider than a thin edge
  const draw = () => { asked ||= requestAnimationFrame(paint); };
  function paint(now) {
    asked = 0;
    if (move) {
      const t = calm.matches ? 1 : Math.min(1, (now - (move.began ??= now)) / 520), e = 1 - (1 - t) ** 3, mix = (a, b) => a + (b - a) * e;
      cam.mid = move.from.mid.map((v, i) => mix(v, move.to.mid[i])); cam.radius = Math.exp(mix(Math.log(move.from.radius), Math.log(move.to.radius)));
      for (const n of ['az', 'el', 'zoom']) if (n in move.to) cam[n] = mix(move.from[n], move.to[n]);
      for (const b of move.fade) b.seen = mix(b.was, b.show);
      if (t === 1) { move = null; scene.bodies = scene.bodies.filter((b) => b.show); scene.decals = scene.decals.filter((d) => d.show); } else draw();
    }
    const grow = out.growing && !calm.matches ? now / 3200 % 1 : out.cut;
    if (out.growing && !calm.matches) draw();
    const r = canvas.getBoundingClientRect(), q = Math.min(2, devicePixelRatio || 1);
    W = r.width || 1; H = r.height || 1;
    if (canvas.width !== Math.round(W * q)) canvas.width = Math.round(W * q);
    if (canvas.height !== Math.round(H * q)) canvas.height = Math.round(H * q);
    const low = out.inset.bottom + out.inset.more, free = Math.max(80, H - low);
    k = cam.zoom * Math.min(free * 1.12, W * .96) / H / cam.radius; oy = low / H;
    gl.viewport(0, 0, canvas.width, canvas.height); gl.clearColor(.169, .380, .322, 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT | gl.STENCIL_BUFFER_BIT);
    gl.uniform4f(at.cam, cam.az, cam.el, k, W / H); gl.uniform4f(at.look, 3.4 * cam.radius, 0, oy, 0); gl.uniform3f(at.mid, ...cam.mid);
    const go = (m, where, kind, alpha = 1, cut = 1e6, b = {}) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, m.p); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
      if (m.n) { gl.bindBuffer(gl.ARRAY_BUFFER, m.n); gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 0, 0); } else gl.disableVertexAttribArray(1);
      if (m.t) { gl.bindBuffer(gl.ARRAY_BUFFER, corners); gl.enableVertexAttribArray(2); gl.vertexAttribPointer(2, 2, gl.FLOAT, false, 0, 0); } else gl.disableVertexAttribArray(2);
      for (const [i, a, n] of [[3, m.u, 1], [4, m.d, 3]]) if (a) { gl.bindBuffer(gl.ARRAY_BUFFER, a); gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, 0, 0); } else gl.disableVertexAttribArray(i);
      gl.uniformMatrix4fv(at.pose, false, b.pose?.() ?? STILL); gl.uniform1f(at.bend, b.bend?.() ?? 0); gl.uniform2f(at.load, ...(b.load?.() ?? [1, 0])); gl.uniform3f(at.tint, ...(b.tint ?? [1, 1, 1])); gl.uniform4f(at.knife, ...(b.knife?.() ?? [0, 0, 0, 1]));
      gl.uniform3f(at.at, ...where); gl.uniform1i(at.kind, kind); gl.uniform1f(at.alpha, alpha); gl.uniform1f(at.cut, cut); gl.drawArrays(gl.TRIANGLES, 0, m.count);
    };
    gl.disable(gl.DEPTH_TEST); go(mat, [0, 0, 0], 1); go(sheet, [0, 0, 0], 2);
    gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
    for (const d of scene.decals) { gl.bindTexture(gl.TEXTURE_2D, d.texture); go(d, [0, 0, 0], 4, see(d)); }
    gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.enable(gl.STENCIL_TEST); gl.stencilFunc(gl.EQUAL, 0, 255); gl.stencilOp(gl.KEEP, gl.KEEP, gl.INCR); // each spot is darkened once
    for (const b of scene.bodies) if (see(b) > .02) go(dressed(b), b.at, 3, see(b) * (b.ghost ? .45 : 1) * grow, 1e6, b);
    gl.disable(gl.STENCIL_TEST); gl.disable(gl.BLEND); gl.enable(gl.DEPTH_TEST); gl.depthFunc(gl.LEQUAL);
    const instead = out.instead?.({ cam: [cam.az, cam.el, k, W / H], look: [3.4 * cam.radius, 0, oy, 0], mid: cam.mid, w: canvas.width, h: canvas.height, load }); // print.js draws the open part itself
    gl.useProgram(program);
    for (const b of scene.bodies) {
      if (instead && b.cuts && b.show) continue;
      const alpha = see(b) * (b.ghost ? .5 : 1), m = dressed(b), kind = b.near ? 7 : 0, cut = grow < 1 && b.cuts ? grow * scene.high : 1e6;
      if (alpha < .02) continue;
      if (alpha > .98) { go(m, b.at, kind, 1, cut, b); continue; }
      gl.colorMask(false, false, false, false); go(m, b.at, 0, 1, cut, b); gl.colorMask(true, true, true, true); // nearest faces only, so the inside does not shine through
      gl.enable(gl.BLEND); go(m, b.at, kind, alpha, cut, b); gl.disable(gl.BLEND);
    }
    scene.onframe?.(project);
  }
  // bodies: [{id, points, at, ghost, cuts}], and if wanted pose() a matrix, tint, near and bends for each corner, bend() how much of it is shown, load() a factor and a start for near, knife() a plane that cuts off what lies beyond it, picks where it can be tapped; decals: [{id, picture (a canvas), x, y, w, h}] flat on the plate, x and y the lower left corner
  function set(next) {
    const old = new Map([...scene.bodies, ...scene.decals].map((b) => [b.id, b])), fade = [];
    const keep = (b) => { const was = old.get(b.id); old.delete(b.id); const it = { ...b, was: was ? see(was) : 0, seen: was ? see(was) : 0, show: 1 }; fade.push(it); return it; };
    const bodies = next.bodies.map(keep), decals = next.decals.map((d) => {
      const it = keep(d), texture = it.texture = gl.createTexture();
      gl.bindTexture(gl.TEXTURE_2D, texture); gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, d.picture); gl.generateMipmap(gl.TEXTURE_2D);
      gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
      if (sharp) gl.texParameterf(gl.TEXTURE_2D, sharp.TEXTURE_MAX_ANISOTROPY_EXT, 8);
      return Object.assign(it, { p: flat(d.x, d.y, d.x + d.w, d.y + d.h, .02), t: true, count: 6 });
    });
    for (const d of scene.decals) if (!old.has(d.id)) { gl.deleteTexture(d.texture); gl.deleteBuffer(d.p); }
    for (const b of old.values()) { b.was = see(b); b.show = 0; fade.push(b); (b.texture ? decals : bodies).push(b); }
    const used = new Set(bodies.map((b) => b.points));
    for (const [p, m] of kept) if (!used.has(p) && kept.size > 30) { gl.deleteBuffer(m.p); gl.deleteBuffer(m.n); gl.deleteBuffer(m.u ?? null); gl.deleteBuffer(m.d ?? null); kept.delete(p); }
    const same = scene.id === next.id, first = !scene.id;
    scene = { ...next, bodies, decals };
    const to = { mid: next.mid, radius: next.radius, ...(same ? {} : { az: next.az ?? -.38, el: next.el ?? .86, zoom: 1 }) };
    move = { from: { ...cam }, to, fade };
    if (first) for (const n in to) { move.from[n] = to[n]; }
    draw();
  }
  const fingers = new Map(); let from = null, pinch = 0;
  const free = () => { if (move) for (const n of ['az', 'el', 'zoom']) delete move.to[n]; };
  const zoom = (by) => { free(); cam.zoom = Math.min(10, Math.max(.4, cam.zoom * by)); draw(); };
  const turn = (az, el) => { free(); cam.az = az; cam.el = Math.min(1.55, Math.max(.05, el)); draw(); };
  canvas.onpointerdown = (e) => { fingers.set(e.pointerId, [e.clientX, e.clientY]); canvas.setPointerCapture(e.pointerId); from = [e.clientX, e.clientY, cam.az, cam.el]; if (fingers.size === 1) cam.moved = 0; };
  canvas.onpointermove = (e) => {
    if (!fingers.has(e.pointerId)) return;
    fingers.set(e.pointerId, [e.clientX, e.clientY]);
    if (fingers.size > 1) { const [a, b] = [...fingers.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]); cam.moved = 99; if (pinch) zoom(d / pinch); pinch = d; return; }
    const dx = e.clientX - from[0], dy = e.clientY - from[1];
    cam.moved = Math.max(cam.moved, Math.abs(dx) + Math.abs(dy)); if (cam.moved > 4) turn(from[2] - dx * .008, from[3] + dy * .008);
  };
  canvas.onpointerup = canvas.onpointercancel = (e) => { fingers.delete(e.pointerId); pinch = 0; const left = [...fingers.values()][0]; from = left && [...left, cam.az, cam.el]; };
  canvas.addEventListener('wheel', (e) => { e.preventDefault(); zoom(Math.exp(-e.deltaY * .0015)); }, { passive: false });
  canvas.onkeydown = (e) => {
    const step = { ArrowLeft: [.15, 0], ArrowRight: [-.15, 0], ArrowUp: [0, -.12], ArrowDown: [0, .12] }[e.key];
    if (step) { e.preventDefault(); turn(cam.az + step[0], cam.el + step[1]); } else if (e.key === '+' || e.key === '=') zoom(1.15); else if (e.key === '-') zoom(1 / 1.15);
  };
  new ResizeObserver(draw).observe(canvas);
  canvas.addEventListener('webglcontextlost', () => location.reload());
  return Object.assign(out, { gl, set, project, near, draw });
}
