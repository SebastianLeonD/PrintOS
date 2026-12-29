// A 3D view without libraries. Millimetres, z up. One canvas and one context, given a new scene when the page changes.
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

const COMMON = 'precision highp float;uniform vec4 cam;uniform vec3 mid,look,at;uniform float shadow;';
const VERTEX = COMMON + `attribute vec3 p,n;varying vec3 vn,vp;
void main(){vec3 q=p+at;if(shadow>.5){q.xy+=vec2(.45,-.35)*q.z;q.z=.02;}vp=q;
  vec3 c=q-mid;float ca=cos(cam.x),sa=sin(cam.x),ce=cos(cam.y),se=sin(cam.y),X=ca*c.x+sa*c.y,Y=-sa*c.x+ca*c.y;
  float up=ce*c.z+se*Y,w=1.+(ce*Y-se*c.z)/look.x,ny=-sa*n.x+ca*n.y;
  vn=vec3(ca*n.x+sa*n.y,ce*n.z+se*ny,-(ce*ny-se*n.z));
  gl_Position=vec4(X*cam.z/look.y,up*cam.z+cam.w*w,1.909*w-1.4545,w);}`; // depth goes with 1/w, or large and small triangles disagree
const FRAGMENT = `precision highp float;varying vec3 vn,vp;uniform float kind,alpha;uniform vec4 box;
float h(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
void main(){vec2 e=min(vp.xy-box.xy,box.zw-vp.xy);
  if(kind>1.5){if(min(e.x,e.y)<0.)discard;gl_FragColor=vec4(.53,.45,.28,1.);return;}
  if(kind>.5){float s=h(floor(vp.xy*2.2))*.6+h(floor(vp.xy*1.1))*.4;vec3 c=mix(vec3(.80,.70,.47),vec3(.50,.41,.22),s*.3);
    if(min(e.x,e.y)<2.2)c=mix(c,vec3(.50,.41,.22),.55);gl_FragColor=vec4(c,1.);return;}
  vec3 n=normalize(vn);float a=max(0.,dot(n,normalize(vec3(-.45,.75,.55)))),b=max(0.,dot(n,normalize(vec3(.7,.1,.5))));
  gl_FragColor=vec4(mix(vec3(.45,.5,.58),vec3(.94,.94,.92),clamp(.18+.72*a+.28*b,0.,1.)),alpha);}`;

export function View(canvas) {
  const gl = canvas.getContext('webgl', { antialias: true, alpha: true, premultipliedAlpha: false });
  if (!gl) return null;
  const program = gl.createProgram();
  for (const [type, text] of [[gl.VERTEX_SHADER, VERTEX], [gl.FRAGMENT_SHADER, FRAGMENT]]) {
    const s = gl.createShader(type); gl.shaderSource(s, text); gl.compileShader(s);
    if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(s));
    gl.attachShader(program, s);
  }
  gl.bindAttribLocation(program, 0, 'p'); gl.bindAttribLocation(program, 1, 'n'); gl.linkProgram(program); gl.useProgram(program);
  const at = Object.fromEntries(['cam', 'mid', 'look', 'at', 'shadow', 'kind', 'alpha', 'box'].map((n) => [n, gl.getUniformLocation(program, n)]));
  const buffer = (a) => { const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, a, gl.STATIC_DRAW); return b; };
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
  let scene = null, W = 1, H = 1, plate = null;
  const cam = { az: 0, el: 0, zoom: 1, moved: 0 };
  const scale = () => cam.zoom * Math.min(1, W / H * .98) / scene.radius * scene.fit;
  function project(p) {
    const c = p.map((v, i) => v - scene.mid[i]), ca = Math.cos(cam.az), sa = Math.sin(cam.az), ce = Math.cos(cam.el), se = Math.sin(cam.el);
    const X = ca * c[0] + sa * c[1], Y = -sa * c[0] + ca * c[1], w = 1 + (ce * Y - se * c[2]) / (3.4 * scene.radius), k = scale();
    return [(X * k / (W / H) / w + 1) / 2 * W, (1 - (ce * c[2] + se * Y) * k / w - scene.rise) / 2 * H];
  }
  function draw() {
    const r = canvas.getBoundingClientRect(), q = Math.min(2, devicePixelRatio || 1);
    W = r.width || 1; H = r.height || 1;
    if (canvas.width !== Math.round(W * q)) canvas.width = Math.round(W * q);
    if (canvas.height !== Math.round(H * q)) canvas.height = Math.round(H * q);
    gl.viewport(0, 0, canvas.width, canvas.height); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.enable(gl.DEPTH_TEST);
    if (!scene) return;
    gl.uniform4f(at.cam, cam.az, cam.el, scale(), scene.rise); gl.uniform3f(at.look, 3.4 * scene.radius, W / H, 0); gl.uniform3f(at.mid, ...scene.mid); gl.uniform4f(at.box, ...scene.plate);
    const go = (m, where, kind, alpha = 1) => {
      gl.bindBuffer(gl.ARRAY_BUFFER, m.p); gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 3, gl.FLOAT, false, 0, 0);
      if (m.n) { gl.bindBuffer(gl.ARRAY_BUFFER, m.n); gl.enableVertexAttribArray(1); gl.vertexAttribPointer(1, 3, gl.FLOAT, false, 0, 0); } else gl.disableVertexAttribArray(1);
      gl.uniform3f(at.at, ...where); gl.uniform1f(at.kind, kind); gl.uniform1f(at.shadow, kind > 1.5 ? 1 : 0); gl.uniform1f(at.alpha, alpha); gl.drawArrays(gl.TRIANGLES, 0, m.count);
    };
    gl.depthMask(false); go(plate, [0, 0, 0], 1);
    for (const b of scene.bodies) if (!b.ghost) go(load(b.points), b.at, 2);
    gl.depthMask(true);
    for (const b of scene.bodies) if (!b.ghost) go(load(b.points), b.at, 0);
    gl.enable(gl.BLEND); gl.blendFuncSeparate(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA, gl.ONE, gl.ONE); gl.depthFunc(gl.LEQUAL);
    for (const b of scene.bodies) if (b.ghost) { // nearest faces only, so the inside does not shine through
      gl.colorMask(false, false, false, false); go(load(b.points), b.at, 0); gl.colorMask(true, true, true, true); go(load(b.points), b.at, 0, .55);
    }
    gl.disable(gl.BLEND);
    scene.onframe?.(project);
  }
  // bodies: [{points, at: [x, y, z], ghost}]; plate: [x0, y0, x1, y1]
  function set(next) {
    const [x0, y0, x1, y1] = next.plate;
    if (plate) gl.deleteBuffer(plate.p);
    plate = { p: buffer(new Float32Array([x0, y0, 0, x1, y0, 0, x1, y1, 0, x0, y0, 0, x1, y1, 0, x0, y1, 0])), count: 6 };
    const used = new Set(next.bodies.map((b) => b.points));
    for (const [p, m] of kept) if (!used.has(p) && kept.size > 30) { gl.deleteBuffer(m.p); gl.deleteBuffer(m.n); kept.delete(p); }
    const again = scene?.id === next.id;
    scene = { fit: 1.04, rise: .06, ...next, mid: [(x0 + x1) / 2, (y0 + y1) / 2, next.high * .35], radius: Math.hypot(x1 - x0, y1 - y0) / 2 };
    if (!again) Object.assign(cam, { az: -.42, el: .8, zoom: 1 });
    draw();
  }
  const fingers = new Map(); let from = null, pinch = 0;
  const zoom = (by) => { cam.zoom = Math.min(8, Math.max(.4, cam.zoom * by)); draw(); };
  const turn = (az, el) => { cam.az = az; cam.el = Math.min(1.55, Math.max(-.3, el)); draw(); };
  canvas.onpointerdown = (e) => { fingers.set(e.pointerId, [e.clientX, e.clientY]); canvas.setPointerCapture(e.pointerId); from = [e.clientX, e.clientY, cam.az, cam.el]; if (fingers.size === 1) cam.moved = 0; };
  canvas.onpointermove = (e) => {
    if (!fingers.has(e.pointerId)) return;
    fingers.set(e.pointerId, [e.clientX, e.clientY]);
    if (fingers.size > 1) { const [a, b] = [...fingers.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]); cam.moved = 99; if (pinch) zoom(d / pinch); pinch = d; return; }
    const dx = e.clientX - from[0], dy = e.clientY - from[1];
    cam.moved = Math.max(cam.moved, Math.abs(dx) + Math.abs(dy)); turn(from[2] - dx * .008, from[3] + dy * .008);
  };
  canvas.onpointerup = canvas.onpointercancel = (e) => { fingers.delete(e.pointerId); pinch = 0; const left = [...fingers.values()][0]; from = left && [...left, cam.az, cam.el]; };
  canvas.addEventListener('wheel', (e) => { e.preventDefault(); zoom(Math.exp(-e.deltaY * .0015)); }, { passive: false });
  canvas.onkeydown = (e) => {
    const step = { ArrowLeft: [.15, 0], ArrowRight: [-.15, 0], ArrowUp: [0, -.12], ArrowDown: [0, .12] }[e.key];
    if (step) { e.preventDefault(); turn(cam.az + step[0], cam.el + step[1]); } else if (e.key === '+' || e.key === '=') zoom(1.15); else if (e.key === '-') zoom(1 / 1.15);
  };
  new ResizeObserver(draw).observe(canvas);
  canvas.addEventListener('webglcontextlost', () => location.reload());
  return { set, project, cam };
}
