// どの装置でも使う部品。装置ごとの中身は stage.js(形)と director.js(演出)に書く。
// 決まり: 見た目はすべて時刻 t の関数にする。前のコマの結果や Math.random() を使わない
// (動画の書き出しと操作ページが同じ絵になり、どのコマからでも描き直せる)。
import * as THREE from 'three';
import {RoomEnvironment} from 'three/addons/environments/RoomEnvironment.js';
import {EffectComposer} from 'three/addons/postprocessing/EffectComposer.js';
import {RenderPass} from 'three/addons/postprocessing/RenderPass.js';
import {UnrealBloomPass} from 'three/addons/postprocessing/UnrealBloomPass.js';
import {OutputPass} from 'three/addons/postprocessing/OutputPass.js';
import {mergeGeometries} from 'three/addons/utils/BufferGeometryUtils.js';
export {THREE};
/** 見た目の差し替え。stage.js の先頭で useLook(ink) のように呼ぶ。呼ばなければ標準の見た目 */
export let LOOK = null, FONT = '"Zen Kaku Gothic New","Hiragino Sans",sans-serif';
export const useLook = l => { LOOK = l; FONT = l.font ?? FONT; };

/* ---------- 計算 ---------- */
export const V = (x, y, z) => new THREE.Vector3(x, y, z);
export const UP = V(0, 1, 0), TAU = Math.PI * 2;
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const lerp = (a, b, u) => a + (b - a) * u;
/** a から b にかけて 0→1 へなめらかに変わる */
export const ss = (t, a, b) => { const u = clamp((t - a) / (b - a)); return u * u * (3 - 2 * u); };
/** a から b の間だけ 1(f 秒で出て、f 秒で消える) */
export const win = (t, a, b, f = .5) => ss(t, a, a + f) * (1 - ss(t, b - f, b));
/** 種つきの乱数。粒の初期位置などに使う */
export const rng = s => () => { s |= 0; s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };

/* ---------- 形 ---------- */
export const std = o => new THREE.MeshStandardMaterial(o);
export const steel = o => std({color: 0xa9aeb3, metalness: 1, roughness: .38, envMapIntensity: .85, ...o});
export const add = (parent, geo, mat, x = 0, y = 0, z = 0) => { const o = new THREE.Mesh(geo, mat); o.position.set(x, y, z); parent.add(o); return o; };
export const cyl = (r, h, seg = 40, rTop = r) => new THREE.CylinderGeometry(rTop, r, h, seg);
export const box = (parent, w, h, d, mat, x, y, z) => add(parent, LOOK?.box?.(w, h, d) ?? new THREE.BoxGeometry(w, h, d), mat, x, y, z);
/** 肉厚のある筒の輪郭 [半径, 高さ] */
export const pipe = (ri, ro, y0, y1) => [[ri, y0], [ro, y0], [ro, y1], [ri, y1]];
/** 輪郭 [[半径, 高さ], ...] を y 軸のまわりに回した形。角はくっきり出る(丸い形は smooth = true) */
export const lathe = (profile, seg = 80, smooth = false) => {
  const pts = profile.map(p => new THREE.Vector2(...p)); if (smooth) return new THREE.LatheGeometry(pts, seg);
  return mergeGeometries(pts.slice(1).map((p, i) => new THREE.LatheGeometry([pts[i], p], seg)));
};
/** 点の列を通る管 */
export const tube = (parent, pts, r, mat, seg = 90) => add(parent, new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts.map(p => V(...p)), false, 'catmullrom', .3), seg, r, 10), mat);
/** 円周に並ぶボルト */
export function bolts(parent, r, y, n, mat, h = .34, s = .07) {
  const b = new THREE.InstancedMesh(new THREE.CylinderGeometry(s, s, h, 6), mat, n), q = new THREE.Matrix4();
  for (let i = 0; i < n; i++) { const a = (i + .5) / n * TAU; b.setMatrixAt(i, q.makeTranslation(Math.cos(a) * r, y, Math.sin(a) * r)); }
  parent.add(b); return b;
}
/** 手前半分(z>0)を切り取る断面。mat() で切れる材質を作り、revolve() で回転体と切り口を作り、set(0..1) で切る */
export function makeCutter(depth) {
  const plane = new THREE.Plane(V(0, 0, -1), depth), caps = [], capMat = {};
  const cap = m => capMat[m.uuid] ??= std({color: m.color.clone().lerp(new THREE.Color(0x8a9096), .18).multiplyScalar(.62), metalness: .25, roughness: .7, side: THREE.DoubleSide});
  return {
    plane,
    mat: m => { m.clippingPlanes = [plane]; m.side = THREE.DoubleSide; return m; },
    revolve(parent, profile, mat, seg = 80, smooth = false) {
      const o = add(parent, lathe([...profile, profile[0]], seg, smooth), mat);
      for (const s of [1, -1]) caps.push(add(parent, new THREE.ShapeGeometry(new THREE.Shape(profile.map(([r, y]) => new THREE.Vector2(r * s, y)))), cap(mat), 0, 0, -.003));
      return o;
    },
    set(u) { plane.constant = lerp(depth, 0, u); caps.forEach(c => c.visible = u > .985); },
  };
}
/** 文字の入った板(盤の銘板など) */
export function plate(parent, text, sub, w, h, x, y, z, bg = '#2a3035') {
  const c = document.createElement('canvas'); c.width = 512; c.height = Math.round(512 * h / w);
  const g = c.getContext('2d'); g.fillStyle = bg; g.fillRect(0, 0, c.width, c.height); g.fillStyle = '#fff'; g.textBaseline = 'middle';
  let px = c.height * (sub ? .4 : .46); do { g.font = `700 ${px}px ${FONT}`; px *= .94; } while (g.measureText(text).width > 468);
  g.fillText(text, 24, c.height * (sub ? .35 : .52));
  if (sub) { g.font = `500 ${c.height * .23}px ${FONT}`; g.globalAlpha = .82; g.fillText(sub, 24, c.height * .75); }
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8;
  return add(parent, new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({map: t}), x, y, z);
}
/** 大きさ比べの人(身長 170cm)。cm = 1cm が何単位か。足元が (x, y, z) */
export function person(parent, cm, x, y, z) {
  if (LOOK?.person) return LOOK.person({add, std, cyl}, parent, cm, x, y, z);
  const P = new THREE.Group(), body = std({color: 0x3c6f8f, roughness: .8}), leg = std({color: 0x2b3036, roughness: .8});
  for (const s of [-8.5, 8.5]) add(P, new THREE.CapsuleGeometry(6.2, 64, 6, 16), leg, s, 40, 0);
  add(P, new THREE.CapsuleGeometry(13.5, 36, 8, 20), body, 0, 112, 0).scale.z = .7;
  for (const s of [-18.5, 18.5]) add(P, new THREE.CapsuleGeometry(4.2, 50, 6, 14), body, s, 105, 0).rotation.z = s * .006;
  const skin = std({color: 0xb8bec2, roughness: .7}); add(P, new THREE.SphereGeometry(10.5, 28, 20), skin, 0, 159, 0); add(P, cyl(4.5, 18), skin, 0, 143, 0);
  P.position.set(x, y, z); P.scale.setScalar(cm); parent.add(P); return P;
}
/** タイルの床 */
export function floor(parent, y, r = 160, tiles = 26) {
  const c = document.createElement('canvas'); c.width = c.height = 256; const g = c.getContext('2d');
  g.fillStyle = '#4b5055'; g.fillRect(0, 0, 256, 256); g.strokeStyle = '#33373b'; g.lineWidth = 3; g.strokeRect(0, 0, 256, 256);
  const t = new THREE.CanvasTexture(c); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(tiles, tiles); t.anisotropy = 16; t.colorSpace = THREE.SRGBColorSpace;
  const o = add(parent, new THREE.CircleGeometry(r, 64), std({map: t, metalness: .15, roughness: .7, color: 0x74797d}), 0, y, 0); o.rotation.x = -Math.PI / 2; return o;
}

/* ---------- 光るもの(加算合成) ---------- */
export function dotTexture() {
  const d = document.createElement('canvas'); d.width = d.height = 64; const c = d.getContext('2d'), g = c.createRadialGradient(32, 32, 0, 32, 32, 32);
  g.addColorStop(0, '#fff'); g.addColorStop(.35, 'rgba(255,255,255,.6)'); g.addColorStop(1, 'rgba(255,255,255,0)'); c.fillStyle = g; c.fillRect(0, 0, 64, 64); return new THREE.CanvasTexture(d);
}
/** 粒の群れ。毎コマ set(i, x, y, z, r, g, b) を全粒ぶん呼び、最後に done() */
export function particles(parent, n, size) {
  const geo = new THREE.BufferGeometry(); for (const k of ['position', 'color']) geo.setAttribute(k, new THREE.BufferAttribute(new Float32Array(n * 3), 3));
  const o = new THREE.Points(geo, new THREE.PointsMaterial({size, map: dotTexture(), vertexColors: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending}));
  o.frustumCulled = false; o.renderOrder = 6; parent.add(o); const p = geo.attributes.position, c = geo.attributes.color;
  return {o, n, set(i, x, y, z, r, g, b) { p.setXYZ(i, x, y, z); c.setXYZ(i, r, g, b); }, done() { p.needsUpdate = c.needsUpdate = true; }};
}
/** 光線・電波・電子ビームの筒。set(明るさ, 先端の位置 0..1, t) */
export function beam(parent, p0, p1, r0, r1, color, k = 1) {
  const a = V(...p0), d = V(...p1).sub(a), L = d.length();
  const m = new THREE.Mesh(new THREE.CylinderGeometry(r1, r0, L, 28, 1, true), new THREE.ShaderMaterial({transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    uniforms: {c: {value: new THREE.Color(color)}, k: {value: k}, rev: {value: 1}, t: {value: 0}, w: {value: Math.max(2, L * 2)}},
    vertexShader: `varying vec3 n,v;varying float s;void main(){vec4 p=modelViewMatrix*vec4(position,1.);n=normalMatrix*normal;v=-p.xyz;s=uv.y;gl_Position=projectionMatrix*p;}`,
    fragmentShader: `uniform vec3 c;uniform float k,rev,t,w;varying vec3 n,v;varying float s;void main(){if(s>rev)discard;float f=abs(dot(normalize(n),normalize(v)));float a=f*f*(.8+.2*sin(s*w*4.-t*9.));gl_FragColor=vec4(c*a*k,a);}`}));
  m.position.copy(a).addScaledVector(d, .5); m.quaternion.setFromUnitVectors(UP, d.normalize()); m.renderOrder = 5; m.userData.beam = 1; parent.add(m);
  return {o: m, set(on, rev = 1, t = 0) { m.visible = on > .003; const u = m.material.uniforms; u.k.value = k * on; u.rev.value = rev; u.t.value = t; }};
}

/** 信号の流れるケーブル。set({flow: 流れ続ける粒の明るさ, head: 1発のパルスの位置 0..1, k: その明るさ, dir: -1 で逆向き, t})
 *  mat に別のケーブルの .mat を渡すと、同じ動きを共有する */
export function cable(parent, pts, r, color, {base = 0x14171a, seg = 90, width = .05, per = 14, mat} = {}) {
  const cu = new THREE.CatmullRomCurve3(pts.map(p => V(...p)), false, 'catmullrom', .3), c = x => ({value: new THREE.Color(x)});
  const uniforms = {c: c(color), b: c(base), t: {value: 0}, k: {value: 0}, L: {value: cu.getLength() / per}, h: {value: 0}, hk: {value: 0}, w: {value: width}, dir: {value: 1}};
  const m = mat ?? LOOK?.cableMaterial?.(uniforms, r) ?? new THREE.ShaderMaterial({uniforms,
    vertexShader: `varying float s;varying vec3 n;void main(){s=uv.x;n=normalMatrix*normal;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}`,
    fragmentShader: `uniform vec3 c,b;uniform float t,k,L,h,hk,w,dir;varying float s;varying vec3 n;void main(){float u=dir>0.?s:1.-s;float p=pow(smoothstep(.72,1.,fract(u*L-t*.8)),2.)*k+exp(-pow((u-h)/w,2.))*hk;float l=.35+.65*max(0.,normalize(n).y*.6+normalize(n).z*.4);gl_FragColor=vec4(b*l+c*p*2.2,1.);}`});
  const o = add(parent, new THREE.TubeGeometry(cu, seg, r, 8), m);
  return {o, mat: m, curve: cu, set({flow = 0, head = 0, k = 0, dir = 1, t = 0}) { const u = m.uniforms; u.k.value = flow; u.h.value = head; u.hk.value = k; u.dir.value = dir; u.t.value = t; }};
}

/* ---------- 描画 ---------- */
/** scenes: {名前: {S: THREE.Scene, update(state, t), env?: 周りの明るさ, bloom?: にじみ, look?: 見た目ごとの設定}} */
export function makeStage(canvas, scenes, {capture = false, exposure = 1.05} = {}) {
  const R = new THREE.WebGLRenderer({canvas, antialias: false, preserveDrawingBuffer: capture, powerPreference: 'high-performance'});
  R.localClippingEnabled = true; R.toneMapping = LOOK?.dress ? THREE.NoToneMapping : THREE.ACESFilmicToneMapping; R.toneMappingExposure = exposure;
  const env = new THREE.PMREMGenerator(R).fromScene(new RoomEnvironment(), .04).texture;
  for (const k in scenes) { scenes[k].S.environment = env; scenes[k].S.environmentIntensity = scenes[k].env ?? .6; }
  if (LOOK?.dress) { R.shadowMap.enabled = true; R.shadowMap.type = THREE.PCFShadowMap; for (const k in scenes) scenes[k].meshes = LOOK.dress(scenes[k].S, scenes[k].look, capture); }
  const cam = new THREE.PerspectiveCamera(32, 16 / 9, LOOK?.near ?? .05, 400), cp = new EffectComposer(R, new THREE.WebGLRenderTarget(4, 4, {type: THREE.HalfFloatType, samples: 4}));
  const rp = new RenderPass(Object.values(scenes)[0].S, cam), bl = new UnrealBloomPass(new THREE.Vector2(4, 4), .4, .55, .95);
  const ln = LOOK?.linePass?.(R, cam, LOOK.line ?? 1.5); cp.addPass(rp); cp.addPass(ln ?? bl); cp.addPass(new OutputPass()); let W = 0, H = 0;
  return {
    R, cam, get w() { return W; }, get h() { return H; },
    size(w, h, d = 1) { W = w; H = h; R.setPixelRatio(d); R.setSize(w, h, false); cp.setPixelRatio(d); cp.setSize(w, h); ln?.resize(w, h, d); cam.aspect = w / h; cam.updateProjectionMatrix(); },
    look(k) { cam.position.set(...k.p); cam.fov = k.fov; cam.updateProjectionMatrix(); cam.lookAt(...k.g); cam.updateMatrixWorld(); },
    draw(s, t) { const a = scenes[s.scene]; rp.scene = a.S; a.update(s, t); if (ln) { ln.S = a.S; ln.meshes = a.meshes; ln.soft = a.look?.soft; } bl.strength = a.bloom ?? .35; cp.render(); },
    project(x, y, z) { const v = V(x, y, z).project(cam); return {x: (v.x * .5 + .5) * W, y: (-v.y * .5 + .5) * H, ok: v.z < 1}; },
  };
}

/* ---------- 時間 ---------- */
/** timing.json から章・場面・カメラを引けるようにする。
 *  chapters: [[台詞番号の頭文字, 章の名前], ...]
 *  cuts:     L => [[時刻, 場面名], ...]        場面が切り替わる時刻(先頭は 0)
 *  cameras:  L => [[[時刻, 位置, 注視点, 画角], ...], ...]   cuts と同じ数だけ */
export function makeTimeline(TM, {chapters, cuts, cameras}) {
  const lines = TM.lines, D = TM.duration, s0 = k => lines[k][0], e0 = k => lines[k][1];
  const chT = Object.fromEntries(chapters.map(([c], i) => [c, i ? s0(c + '1') - .75 : 0]));
  const T = {lines, D, s0, e0, chT, chapters}, C = cuts(T), K = cameras({...T, C});
  if (K.length != C.length) throw Error(`cameras は ${C.length} 組必要(今は ${K.length} 組)`);
  const seg = t => { let i = 0; while (i < C.length - 1 && t >= C[i + 1][0]) i++; return i; };
  // なめらかにつなぐ(両隣の点から速さを決める3次曲線)
  const run = (K, t) => {
    if (K.length == 1) return {p: K[0][1], g: K[0][2], fov: K[0][3]};
    let i = 0; while (i < K.length - 2 && t > K[i + 1][0]) i++;
    const a = K[i], b = K[i + 1], g = K[i - 1] || a, h = K[i + 2] || b, L = b[0] - a[0], u = clamp((t - a[0]) / L), u2 = u * u, u3 = u2 * u;
    const f = (p0, p1, p2, p3) => (2 * u3 - 3 * u2 + 1) * p1 + (u3 - 2 * u2 + u) * .55 * (p2 - p0) / Math.max(.1, b[0] - g[0]) * L + (-2 * u3 + 3 * u2) * p2 + (u3 - u2) * .55 * (p3 - p1) / Math.max(.1, h[0] - a[0]) * L;
    const mix = k => a[k].map((_, j) => f(g[k][j], a[k][j], b[k][j], h[k][j]));
    return {p: mix(1), g: mix(2), fov: f(g[3], a[3], b[3], h[3])};
  };
  return {
    ...T, C, seg, sceneAt: t => C[seg(t)][1], camera: t => run(K[seg(t)], t),
    chapterAt: t => chapters.reduce((m, [k], i) => t >= chT[k] ? i : m, 0),
    fade: t => { let a = 1 - ss(t, 0, 1.2); for (const [c] of C.slice(1)) a = Math.max(a, 1 - Math.min(1, Math.abs(t - c) / .36)); return Math.max(a, ss(t, D - 1.2, D - .1)); },
  };
}

/* ---------- 画面の文字 ---------- */
export const SUB = '#c3cbcf', INK = '#201400';
/** 座標は 1920×1080 で書く。boxes に置いた物の範囲が残り、render.mjs check が重なりを調べる */
export function painter(c, w, h) {
  const u = w / 1920, F = (s, weight = 500) => `${weight} ${s * u}px ${FONT}`, boxes = [];
  const P = {
    c, u, w, h, F, boxes, col: LOOK?.col ?? (x => x),
    /** a が 0 より大きいときだけ fn を描く(a = 濃さ) */
    group(a, fn) { if (a > .005) { c.save(); c.globalAlpha *= a; P.alpha = a; fn(); c.restore(); P.alpha = 1; } }, alpha: 1,
    text(s, x, y, size, weight = 500, color = '#fff', align = 'left') {
      c.shadowColor = 'rgba(0,0,0,.9)'; c.shadowBlur = LOOK || color == INK ? 0 : 9 * u; c.font = F(size, weight); c.textAlign = align; c.textBaseline = 'alphabetic'; LOOK?.text?.(P, s, x, y); c.fillStyle = LOOK && P.plain ? P.col('#fff') : P.col(color); c.fillText(s, x * u, y * u); c.shadowBlur = 0;
      const W = c.measureText(s).width / u, X = align == 'left' ? x : align == 'right' ? x - W : x - W / 2; if (P.alpha > .5) boxes.push({kind: 'text', name: s, x: X, y: y - size * .85, w: W, h: size});
    },
    rect(x, y, W, H, color) { c.fillStyle = (LOOK?.fill ?? P.col)(color); c.fillRect(x * u, y * u, W * u, H * u); },
    panel(x, y, W, H) { if (LOOK?.card) LOOK.card(P, x, y, W, H, 22); else P.rect(x, y, W, H, 'rgba(14,16,18,.88)'); boxes.push({kind: 'panel', faint: P.alpha <= .5, name: `説明板 ${x},${y}`, x, y, w: W, h: H}); },
  };
  return P;
}
/** 部品の名札。list: [[文字, 補足, 3Dの位置, 濃さ, 引き出し線のずれ(px)], ...] */
export function callouts(P, st, list) {
  const {c, u, w: cw, h: ch, F} = P;
  for (const [tx, sub, p, al, off] of list) {
    if (al < .01) continue; const q = st.project(...p); if (!q.ok) continue;
    const x = q.x + off[0] * u, y = q.y + off[1] * u; c.globalAlpha = al; c.strokeStyle = LOOK?.LINE ?? '#fff'; c.lineWidth = (LOOK?.LINE ? 3.4 : 1.6) * u;
    c.font = F(27, 700); const w1 = c.measureText(tx).width; c.font = F(20); const W = Math.max(w1, sub ? c.measureText(sub).width : 0) + 28 * u, H = (sub ? 74 : 48) * u;
    const bx = clamp(off[0] >= 0 ? x : x - W, 4, cw - W - 4), by = clamp(off[1] < 0 ? y - H : y, 4, ch - H - 4);
    c.beginPath(); c.moveTo(q.x, q.y); c.lineTo(x, y); c.stroke(); c.fillStyle = LOOK?.LINE ?? '#fff'; c.beginPath(); c.arc(q.x, q.y, (LOOK?.LINE ? 7 : 4.5) * u, 0, 7); c.fill();
    if (LOOK?.card) LOOK.card(P, bx / u, by / u, W / u, H / u, 14, undefined, 3.4, 4); else { c.fillStyle = 'rgba(14,16,18,.82)'; c.fillRect(bx, by, W, H); } c.fillStyle = P.col('#fff'); c.textAlign = 'left'; c.textBaseline = 'alphabetic';
    c.font = F(27, 700); c.fillText(tx, bx + 14 * u, by + 33 * u); if (sub) { c.font = F(20); c.fillStyle = P.col(SUB); c.fillText(sub, bx + 14 * u, by + 60 * u); } c.globalAlpha = 1;
    if (al > .5) P.boxes.push({kind: 'label', name: tx, x: bx / u, y: by / u, w: W / u, h: H / u, off: q.x < 0 || q.x > cw || q.y < 0 || q.y > ch});
  }
}
/** 1文を、読点で 36 字以内の行に分ける。話す速さに合わせて順に出す */
export const LINE_MAX = 36;
export function splitCaption(tx) {
  const out = [];
  for (const z of tx.match(/[^。]+。?/g)) {
    const g = []; if (z.length <= LINE_MAX) g.push(z); else {
      const ps = z.match(/[^、。]+[、。]?/g), N = Math.ceil(z.length / LINE_MAX); let best = null;
      const go = (i, cur) => {
        if (i == ps.length) { const m = Math.max(...cur.map(a => a.length)); if (!best || m < best.m) best = {m, cur: [...cur]}; return; }
        if (cur.length) go(i + 1, [...cur.slice(0, -1), cur.at(-1) + ps[i]]); if (cur.length < N) go(i + 1, [...cur, ps[i]]);
      };
      go(0, []); g.push(...best.cur);
    }
    if (out.length && g.length == 1 && out.at(-1).endsWith('。') && (out.at(-1) + g[0]).length <= 30) out[out.length - 1] += g[0]; else out.push(...g);
  }
  return out;
}
/** 毎コマの共通部分(上下の影・名札・章の名前・注記・字幕・暗転・出典)。panels(P, t) が装置ごとの説明板 */
export function drawOverlay(c, w, h, t, tl, st, {labels = [], note = () => '', panels = () => {}, credits}) {
  const P = painter(c, w, h), {u} = P, D = tl.D; c.clearRect(0, 0, w, h);
  if (!LOOK?.caption) for (const [y0, y1, a, b] of [[0, .15, .72, 0], [.8, 1, 0, .72]]) { const g = c.createLinearGradient(0, h * y0, 0, h * y1); g.addColorStop(0, `rgba(0,0,0,${a})`); g.addColorStop(1, `rgba(0,0,0,${b})`); c.fillStyle = g; c.fillRect(0, h * y0, w, h * (y1 - y0)); }
  callouts(P, st, labels.map(l => [l[0], l[1], l[2], win(t, l[3], l[4], .35), l[5]]));
  panels(P, t);
  P.group(t > 1 && t < D - 7 ? 1 : 0, () => P.text(note(tl.sceneAt(t)), 1790, 86, 22, 500, '#dfe5e8', 'right'));
  const c2 = tl.chapters[1]; if (c2) P.group(ss(t, tl.chT[c2[0]], tl.chT[c2[0]] + .6) * (1 - ss(t, D - 7.4, D - 6.8)), () => { const s = tl.chapters[tl.chapterAt(t)][1]; LOOK?.chapter ? LOOK.chapter(P, s) : P.text(s, 130, 96, 38, 700); });
  for (const k in tl.lines) {
    const [s, e, tx] = tl.lines[k]; if (t < s - .1 || t > e + .25) continue;
    const chunks = splitCaption(tx), f = clamp((t - s) / (e - s), 0, .9999) * tx.length; let acc = 0, cur = chunks[0]; for (const q of chunks) { if (f >= acc) cur = q; acc += q.length; } cur = cur.replace(/、$/, '');
    if (LOOK?.caption) { P.boxes.push({kind: 'caption', name: cur, ...LOOK.caption(P, cur)}); continue; }
    c.font = P.F(42, 700); c.textAlign = 'center'; c.textBaseline = 'alphabetic'; c.lineWidth = 9 * u; c.lineJoin = 'round'; c.strokeStyle = 'rgba(0,0,0,.75)'; c.strokeText(cur, w / 2, h - 72 * u); c.fillStyle = '#fff'; c.fillText(cur, w / 2, h - 72 * u);
    const W = c.measureText(cur).width / u; P.boxes.push({kind: 'caption', name: cur, x: 960 - W / 2, y: 972, w: W, h: 48});
  }
  const f = tl.fade(t); if (f > 0) { if (LOOK?.fade) LOOK.fade(c, w, h, f); else { c.fillStyle = `rgba(4,6,7,${f})`; c.fillRect(0, 0, w, h); } }
  P.group(ss(t, D - 6.6, D - 5.8), () => {
    c.fillStyle = P.col('rgba(8,10,11,.9)'); c.fillRect(0, 0, w, h); P.boxes.length = 0; P.plain = true; P.text('この映像のもとにした資料', 240, 280, 44, 700); let y = 370;
    for (const [a, b] of credits.sources) { P.text(a, 240, y, 28, 500, SUB); P.text(b, 700, y, 28, 700); y += 62; }
    y += 62; for (const s of credits.notes) { P.text(s, 240, y, 26, 500, '#e3e8ea'); y += 40; } P.text(credits.voice, 240, y + 30, 26, 500, SUB);
  });
  return P.boxes;
}
