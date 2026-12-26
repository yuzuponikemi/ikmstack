// 図鑑イラスト風の見た目。stage.js の先頭で useLook(ink) と書くと、形・材質・線・文字がまとめて変わる。
// 太い輪郭線、2段の影、丸い角、信号でふくらむケーブル、生成り色の説明板と丸ゴシック。
import * as THREE from 'three';
import {RoundedBoxGeometry} from 'three/addons/geometries/RoundedBoxGeometry.js';
import {ShaderPass} from 'three/addons/postprocessing/ShaderPass.js';
const LINE = '#1c1733', CREAM = '#fff8ea', C = x => new THREE.Color(x);

/* ---------- 色 ---------- */
// 暗い画面用に書かれた文字と板の色 → 生成り色の板の上で読める色
const MAP = {'#fff': LINE, '#ffffff': LINE, '#201400': LINE, '#c3cbcf': '#665f80', '#e3e8ea': '#3b3457', '#dfe5e8': '#3b3457', '#aeb8be': '#8a84a0', '#c4ccd2': '#a7a1ba',
  '#7cc4ff': '#0f78c4', '#a8dcff': '#0f78c4', '#3aa6ff': '#35b8ff', '#4fb0ff': '#35b8ff', '#2f86d6': '#7fd4ff', '#9cecff': '#0886a8', '#ffb352': '#d65f00', '#e08a1c': '#ffb340', '#ffd166': '#ffc21f', '#7ee2a8': '#0b8a57', '#cdb0ff': '#7a3ff0',
  '#ff9d8a': '#dd3327', '#ff8a5c': '#ff5a3c', '#ff7a5c': '#ff5a3c', '#c97a6a': '#ff7d63', '#ff9cc9': '#e8489a', '#2a3036': '#ffe7a6', '#262c32': '#ffe7a6', 'rgba(156,236,255,.75)': 'rgba(8,134,168,.7)', 'rgba(255,179,82,.85)': '#ff9a2e', 'rgba(124,196,255,.85)': '#35b8ff', 'rgba(12,15,18,.78)': 'rgba(0,0,0,0)', 'rgba(8,10,11,.9)': '#ffc21f'};
// 塗りつぶす印の色は、文字より明るくする(立体の色とそろえる)
const FILL = {'#7cc4ff': '#5fd8ff', '#ffb352': '#ffa01f', '#7ee2a8': '#4be38d', '#ff9cc9': '#ff6fb0', '#cdb0ff': '#b98cff'};
// 表に無い明るい色は、生成り色の板の上で読める濃さ(コントラスト 4.5 以上)まで暗くする
const deep = s => {
  if (!/^#[0-9a-f]{6}$/i.test(s)) return s; let v = [1, 3, 5].map(i => parseInt(s.slice(i, i + 2), 16));
  const lum = v => v.reduce((a, x, i) => { x /= 255; return a + [.2126, .7152, .0722][i] * (x <= .04045 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4); }, 0);
  while (.99 / (lum(v) + .05) < 4.5) v = v.map(x => x * .94); return '#' + v.map(x => Math.round(x).toString(16).padStart(2, '0')).join('');
};
const col = s => MAP[s] ?? deep(s.replace(/^rgba\(255,255,255,/, 'rgba(28,23,51,')), fill = s => FILL[s] ?? (/^#/.test(s) && !MAP[s] ? s : col(s));
// 立体の色。金属や塗装の色を、はっきりした少ない色へ寄せる
/** 決まった色に塗りたいものは、stage.js から ink.solid[元の色] = 塗る色 で足せる */
const SOLID = {0x0d2478: 0x3558ff, 0x0f5a3a: 0x18b58c, 0x7a3117: 0xf0563c, 0xffc9a0: 0xffd6b5, 0x2b2440: 0x4a3b78, 0xf4f4f4: 0xfffdf8};
function paint(c) {
  const k = SOLID[c.getHex()]; if (k) return C(k); const q = c.getHSL({}, THREE.SRGBColorSpace);
  if (q.l < .27 && q.s < .45) return C(0x3f3763).multiplyScalar(.75 + q.l * 1.6);                      // 黒い樹脂 → 濃い紫
  if (q.s < .16) return C().setHSL(.1, .42, clamp(.62 + q.l * .36, .7, .95), THREE.SRGBColorSpace);       // 銀色 → 生成り
  return C().setHSL(q.h, clamp(q.s * 1.5, .5, .95), clamp(q.l * 1.12, .48, .72), THREE.SRGBColorSpace);   // 色つき → 鮮やかに
}
const clamp = (x, a, b) => Math.min(b, Math.max(a, x));

/* ---------- 形 ---------- */
const VERT = `uniform float t,k,L,h,hk,w,dir,r;varying float p;varying vec3 n;void main(){float u=dir>0.?uv.x:1.-uv.x,f=fract(u*L-t*.8);p=clamp(smoothstep(.70,.82,f)*(1.-smoothstep(.88,1.,f))*k*1.4+exp(-pow((u-h)/w,2.))*hk,0.,1.);n=normalMatrix*normal;gl_Position=projectionMatrix*modelViewMatrix*vec4(position+normal*r*1.25*p,1.);}`;
/** 信号が通る所がふくらむケーブル */
export function cableMaterial(uniforms, r) {
  const b = uniforms.b.value.clone().getHSL({}, THREE.SRGBColorSpace); if (b.s > .6) uniforms.b.value.setHSL(.638, .72, clamp(.52 + (b.l - .4) * .9, .4, .72), THREE.SRGBColorSpace); else uniforms.b.value.set(b.h > .08 && b.h < .17 && b.l > .3 ? 0xe9ae3c : 0x51496f); uniforms.r = {value: r};
  const m = new THREE.ShaderMaterial({uniforms, vertexShader: VERT, fragmentShader: `uniform vec3 c,b;varying float p;varying vec3 n;void main(){float l=dot(normalize(n),normalize(vec3(-.45,.75,.45)))>.05?1.:.7;gl_FragColor=vec4(mix(b,c,smoothstep(.12,.3,p))*l,1.);}`});
  m.userData.line = new THREE.ShaderMaterial({uniforms, vertexShader: VERT, fragmentShader: `varying float p;varying vec3 n;void main(){gl_FragColor=vec4(mix(vec3(.5,.5,1.),normalize(n)*.5+.5,.45),1.);}`}); return m;
}
function person(kit, parent, cm, x, y, z) {
  const {add, std, cyl} = kit, P = new THREE.Group(), coat = std({color: 0xf4f4f4}), leg = std({color: 0x2f55c8}), skin = std({color: 0xffc9a0}), hair = std({color: 0x2b2440}), shoe = std({color: 0xff5a3c}), eye = new THREE.MeshBasicMaterial({color: LINE}), pink = new THREE.MeshBasicMaterial({color: 0xff9c8f});
  for (const s of [-8, 8]) { add(P, new THREE.CapsuleGeometry(6.4, 50, 6, 18), leg, s, 36, 0); add(P, new THREE.SphereGeometry(8, 20, 14), shoe, s, 6, 3).scale.set(.95, .75, 1.35); }
  add(P, cyl(20, 62, 32, 12), coat, 0, 91, 0).scale.z = .72; add(P, new THREE.SphereGeometry(12, 24, 16), coat, 0, 121, 0).scale.set(1, .5, .72);
  for (const s of [-1, 1]) { add(P, new THREE.CapsuleGeometry(4.6, 40, 6, 14), coat, s * 18.5, 98, 0).rotation.z = s * .2; add(P, new THREE.SphereGeometry(5, 16, 12), skin, s * 24, 72, 0); }
  add(P, new THREE.SphereGeometry(18, 36, 26), skin, 0, 148, 0); const h = add(P, new THREE.SphereGeometry(19.4, 36, 22, 0, Math.PI * 2, 0, 1.45), hair, 0, 149.5, -1.6); h.rotation.x = -.42; h.userData.noshadow = 1;
  for (const s of [-1, 1]) { add(P, new THREE.SphereGeometry(1.9, 12, 10), eye, s * 6.2, 146, 16.6); add(P, new THREE.SphereGeometry(2.8, 12, 10), pink, s * 10.4, 140.5, 13.4).scale.z = .4; } add(P, new THREE.TorusGeometry(3, .7, 8, 16, Math.PI), eye, 0, 141.6, 16.9).rotation.z = Math.PI;
  P.position.set(x, y, z); P.scale.setScalar(cm); parent.add(P); return P;
}

/* ---------- 材質と光 ---------- */
const grad = () => { const t = new THREE.DataTexture(new Uint8Array([105, 105, 255, 255]), 4, 1, THREE.RedFormat); t.minFilter = t.magFilter = THREE.NearestFilter; t.needsUpdate = true; return t; };
// 光の粒 → くっきりした丸。光線 → 平らな色の帯(明るい背景では、加算合成の光は見えないため)
const disc = () => { const c = document.createElement('canvas'); c.width = c.height = 64; const g = c.getContext('2d'); g.fillStyle = LINE; g.beginPath(); g.arc(32, 32, 31, 0, 7); g.fill(); g.fillStyle = '#fff'; g.beginPath(); g.arc(32, 32, 21, 0, 7); g.fill(); return new THREE.CanvasTexture(c); };
function dots(m) {
  const n = new THREE.PointsMaterial({size: m.size * .8, map: disc(), vertexColors: true, alphaTest: .5, clippingPlanes: m.clippingPlanes});
  n.onBeforeCompile = s => { s.fragmentShader = s.fragmentShader.replace('#include <color_fragment>', 'float mx = max(vColor.r, max(vColor.g, vColor.b)); if (mx < .06) discard; diffuseColor.rgb = mix(vec3(.012,.008,.033), vColor / mx, step(.5, diffuseColor.r));'); }; return n;
}
const BEAM = `uniform vec3 c;uniform float k,rev,t,w;varying vec3 n,v;varying float s;void main(){if(s>rev||k<.02)discard;float f=abs(dot(normalize(n),normalize(v)));vec3 q=c/max(c.r,max(c.g,c.b));gl_FragColor=vec4(mix(q*.72,q,smoothstep(.3,.36,f)),.5+.32*step(0.,sin(s*w*2.-t*9.)));}`;
/** 場面を塗り替える。o = {bg: 背景の色, size: 影を落とす範囲の半径, soft: 大きいほど、重なりの線を間引く} */
function dress(S, {bg = 0xffc21f, size = 60} = {}, big) {
  const G = grad(), done = new Map(), norm = new Map(), meshes = []; S.background = C(bg); S.fog = null; S.environment = null;
  const conv = m => {
    if (done.has(m)) return done.get(m); let n = m;
    if (m.transparent && m.opacity < .4 && m.isMeshStandardMaterial) n = new THREE.MeshBasicMaterial({color: 0xffffff, transparent: true, opacity: .16, depthWrite: false, side: m.side});   // 透ける玉やガラス
    else if (m.isMeshStandardMaterial) { n = new THREE.MeshToonMaterial({gradientMap: G, map: m.map, transparent: m.transparent, opacity: m.opacity, side: m.side, depthWrite: m.depthWrite, clippingPlanes: m.clippingPlanes, clipShadows: true, emissive: m.emissive}); n.color.copy(m.map ? C(0xffffff) : paint(m.color)); n.emissiveIntensity = m.emissiveIntensity; }
    done.set(m, n); return n;
  };
  S.traverse(o => {
    if (o.isLight) { o.visible = false; return; } if (o.isPoints) { o.material = dots(o.material); return; } if (!o.isMesh) return; const m = o.material;
    if (o.userData.beam) { m.blending = THREE.NormalBlending; m.side = THREE.FrontSide; m.fragmentShader = BEAM; o.userData.noline = 1; return; }
    if (o.geometry.type == 'CircleGeometry' && o.geometry.parameters.radius > size) { o.material = new THREE.ShadowMaterial({color: LINE, opacity: .2}); o.receiveShadow = true; o.userData.floor = 1; return; }
    const n = o.material = conv(m), solid = m.isMeshStandardMaterial;
    if (n != m) { if (n.isMeshToonMaterial) o.onBeforeRender = () => { n.emissiveIntensity = m.emissiveIntensity; n.opacity = m.opacity; }; }
    o.castShadow = !m.transparent && !m.isMeshBasicMaterial && !m.clippingPlanes?.length && !o.userData.noshadow;   // 切って見せる筒は影を落とさない(中が暗くなるため) o.receiveShadow = solid;
    if (!norm.has(n)) norm.set(n, n.userData.line ?? new THREE.MeshNormalMaterial({side: n.side, clippingPlanes: n.clippingPlanes})); meshes.push([o, n, norm.get(n)]);
  });
  S.add(new THREE.AmbientLight(0xf3e6ff, 1.75)); const l = new THREE.DirectionalLight(0xfffaf0, 1.5); l.position.set(-.55, 1, .5).multiplyScalar(size); l.castShadow = true; l.shadow.mapSize.setScalar(big ? 4096 : 2048);
  const c = l.shadow.camera; c.left = c.bottom = -size; c.right = c.top = size; c.near = .1; c.far = size * 3; l.shadow.bias = -.0005; l.shadow.normalBias = size * .0012; S.add(l); return meshes;
}
/* ---------- 輪郭線: 面の向きと奥行きが急に変わる所に引く ---------- */
function linePass(R, cam, width) {
  const rt = new THREE.WebGLRenderTarget(4, 4, {type: THREE.HalfFloatType}); rt.depthTexture = new THREE.DepthTexture(4, 4, THREE.UnsignedIntType);
  const p = new ShaderPass({uniforms: {tDiffuse: {value: null}, n: {value: null}, d: {value: null}, near: {value: 1}, far: {value: 1}, soft: {value: 1}, e: {value: new THREE.Vector2()}, ink: {value: C(LINE)}}, vertexShader: 'varying vec2 v;void main(){v=uv;gl_Position=vec4(position.xy,0.,1.);}', fragmentShader: `uniform sampler2D tDiffuse,n,d;uniform float near,far,soft;uniform vec2 e;uniform vec3 ink;varying vec2 v;
    float iz(vec2 q){float x=texture2D(d,q).r;return (far-x*(far-near))/(near*far);}
    void main(){float c=iz(v),g=0.,h=0.;vec3 N=texture2D(n,v).xyz;for(int i=0;i<4;i++){float a=float(i)*.7854;vec2 o=vec2(cos(a),sin(a))*e;g=max(g,(2.*c-iz(v+o)-iz(v-o))/c);h=max(h,max(distance(texture2D(n,v+o).xyz,N),distance(texture2D(n,v-o).xyz,N)));}
    float k=clamp(smoothstep(.012*soft,.03*soft,g)+smoothstep(.3,.6,h)*.85,0.,1.)*step(1.02/far,c);gl_FragColor=vec4(mix(texture2D(tDiffuse,v).rgb,ink,k),1.);}`});
  p.uniforms.n.value = rt.texture; p.uniforms.d.value = rt.depthTexture; const draw = p.render.bind(p); p.S = null; p.meshes = [];
  p.resize = (w, h, d) => { rt.setSize(w * d, h * d); const u = Math.max(.75, h / 1080) * width; p.uniforms.e.value.set(u / w, u / h); };
  p.render = (...a) => {
    const S = p.S, bg = S.background, hid = []; for (const [o, , n] of p.meshes) { o.material = n; } S.traverse(o => { if (o.visible && (o.isPoints || o.userData.floor || o.userData.noline)) { hid.push(o); o.visible = false; } });
    for (const [o, m] of p.meshes) if (o.visible && m.transparent && (m.opacity < .5)) { hid.push(o); o.visible = false; }
    S.background = null; const old = R.getRenderTarget(), sh = R.shadowMap.autoUpdate; R.shadowMap.autoUpdate = false; R.setRenderTarget(rt); R.setClearColor(0, 1); R.clear(); R.render(S, cam); R.setRenderTarget(old); R.shadowMap.autoUpdate = sh; S.background = bg; for (const [o, m] of p.meshes) o.material = m; hid.forEach(o => o.visible = true);
    p.uniforms.near.value = cam.near; p.uniforms.soft.value = p.soft ?? 1; p.uniforms.far.value = cam.far; draw(...a);
  }; return p;
}

/* ---------- 画面の文字 ---------- */
const card = (P, x, y, w, h, r, fill = CREAM, lw = 4, drop = 6) => { const {c, u} = P, rr = (a, b) => { c.beginPath(); c.roundRect(a * u, b * u, w * u, h * u, r * u); }; if (drop) { c.fillStyle = LINE; rr(x + drop, y + drop); c.fill(); } rr(x, y); c.fillStyle = fill; c.fill(); c.lineWidth = lw * u; c.strokeStyle = LINE; c.stroke(); };
export const ink = {
  name: 'ink', font: '"Zen Maru Gothic","Hiragino Maru Gothic ProN",sans-serif', supersample: 2, near: 1, LINE, CREAM, col, fill, card, person, cableMaterial, dress, linePass,
  solid: SOLID,
  box: (w, h, d) => new RoundedBoxGeometry(w, h, d, 3, Math.min(Math.min(w, h, d) * .24, .5)),
  /** 板の外の文字には、生成り色の縁取りを付ける */
  text(P, s, x, y) { const {c, u} = P; if (!P.boxes.some(b => b.kind == 'panel' && x >= b.x && x <= b.x + b.w && y >= b.y && y <= b.y + b.h + 4) && !P.plain) { c.lineWidth = 10 * u; c.lineJoin = 'round'; c.strokeStyle = CREAM; c.strokeText(s, x * u, y * u); } },
  caption(P, s) { const {c, u} = P; c.font = P.F(40, 700); const W = c.measureText(s).width / u + 72; card(P, 960 - W / 2, 956, W, 78, 39); c.fillStyle = LINE; c.textAlign = 'center'; c.textBaseline = 'alphabetic'; c.fillText(s, 960 * u, 1010 * u); return {x: 960 - W / 2, y: 956, w: W, h: 78}; },
  chapter(P, s) { const {c, u} = P; c.font = P.F(34, 700); const W = c.measureText(s).width / u + 56; card(P, 60, 48, W, 66, 33, '#ff7d63'); c.fillStyle = LINE; c.textAlign = 'left'; c.textBaseline = 'alphabetic'; c.fillText(s, 88 * u, 93 * u); P.boxes.push({kind: 'text', name: s, x: 60, y: 48, w: W, h: 66}); },
  /** 場面の切り替え: 丸く閉じて、丸く開く */
  fade(c, w, h, f) { c.fillStyle = LINE; c.beginPath(); c.rect(0, 0, w, h); const r = Math.hypot(w, h) / 2 * (1 - f) ** 1.3; c.moveTo(w / 2 + r, h / 2); c.arc(w / 2, h / 2, r, 0, Math.PI * 2, true); c.fill(); },
};
