// 例題: 回転する陽極をもつX線管。ここを自分の装置に書き換える。
// 単位: 1 = 1cm。y が管の軸。寸法は説明のための仮の値。
import {THREE, V, TAU, ss, rng, std, steel, add, cyl, pipe, lathe, bolts, makeCutter, particles, beam, makeStage} from './kit.js';
// 図鑑イラスト風にするなら、上の import に useLook を足し、次の2行を生かす(references/craft.md「見た目」)
// import {ink} from './ink.js';
// useLook(ink);
export const COL = {e: 0x3db4ff, x: 0xffd23f, hot: 0xff5a2a};
export const SPOT = [3.2, -.75, 0];   // 電子が当たる場所

function buildTube() {
  const S = new THREE.Scene(); S.background = new THREE.Color(0x0e0f11);
  const cut = makeCutter(8), M = {shell: cut.mat(steel({color: 0x8f979e, roughness: .45})), copper: cut.mat(steel({color: 0xd07a45, roughness: .35})), lead: cut.mat(std({color: 0x3a4048, metalness: .4, roughness: .6})), dark: std({color: 0x24282c, metalness: .6, roughness: .5}), bolt: cut.mat(steel({color: 0x82888d}))};
  // 真空の容器(窓の高さで切れ目を入れる)
  cut.revolve(S, pipe(5.6, 6, -9, -1.9), M.shell); cut.revolve(S, pipe(5.6, 6, .4, 6), M.shell);
  cut.revolve(S, [[0, 6], [6, 6], [6, 6.4], [0, 6.4]], M.shell); cut.revolve(S, [[0, -9.4], [6, -9.4], [6, -9], [0, -9]], M.shell);
  for (const y of [6.5, -9.5]) bolts(S, 5.4, y, 24, M.bolt);
  // 窓の高さの壁。右(+x)だけ開ける
  const wall = add(S, new THREE.CylinderGeometry(5.95, 5.95, 2.3, 80, 1, true, Math.PI / 2 + .22, TAU - .44), M.lead, 0, -.75, 0); wall.material.side = THREE.DoubleSide;
  // 陽極: ふちが斜めの円盤。回っているのが分かるよう、溝を入れる
  const rotor = new THREE.Group(); S.add(rotor);
  add(rotor, lathe([[0, -.55], [2.7, -.55], [3.8, -1.05], [3.8, -1.5], [0, -1.7]], 96), steel({color: 0x9b9489, roughness: .35, side: THREE.DoubleSide}));
  for (let i = 0; i < 6; i++) { const a = i / 6 * TAU, o = add(rotor, new THREE.BoxGeometry(1.5, .06, .1), M.dark, Math.cos(a) * 1.7, -.53, Math.sin(a) * 1.7); o.rotation.y = -a; }
  add(rotor, cyl(.45, 3), steel(), 0, -3.1, 0); add(rotor, cyl(1.5, 3.6), steel({color: 0xb87a4e}), 0, -6.2, 0);
  const track = add(rotor, new THREE.TorusGeometry(3.2, .16, 8, 120), new THREE.MeshBasicMaterial({color: 0x000000, transparent: true, blending: THREE.AdditiveBlending, depthWrite: false}), 0, -.77, 0); track.rotation.x = Math.PI / 2;
  // 陰極: 腕の先のフィラメント
  add(S, cyl(.5, 2.2), M.dark, 0, 4.9, 0); const arm = add(S, cyl(.32, 3.4), M.dark, 1.6, 3.9, 0); arm.rotation.z = Math.PI / 2;
  add(S, cyl(.75, 1.3), steel({color: 0x9c978c}), 3.2, 3.6, 0);
  const coil = []; for (let i = 0; i <= 120; i++) coil.push(V(3.2 + Math.cos(i * .5) * .12, 2.82 + Math.sin(i * .5) * .12, (i / 120 - .5) * 1)); const fil = add(S, new THREE.TubeGeometry(new THREE.CatmullRomCurve3(coil), 360, .028, 6), new THREE.MeshBasicMaterial({color: 0x222222}));
  // 目に見えないもの: 電子は青い粒、X線は黄色の筒
  const N = 500, el = particles(S, N, .16), r = rng(5), seed = Array.from({length: N}, () => [r(), (r() - .5) * .3, (r() - .5) * .9]);
  const xr = beam(S, SPOT, [11, -.75, 0], .12, .95, COL.x, 1.1), glow = new THREE.PointLight(COL.hot, 0, 6); glow.position.set(3.4, .2, .6); S.add(glow);
  const key = new THREE.DirectionalLight(0xfff4e6, 1.6); key.position.set(8, 14, 16); S.add(key); const rim = new THREE.DirectionalLight(0xbfd6ff, .8); rim.position.set(-14, 8, -12); S.add(rim);
  return {S, env: .6, bloom: .4, look: {bg: 0x7fd6c6}, update(s, t) {
    cut.set(s.cut); rotor.rotation.y = s.spin; fil.material.color.setRGB(.13 + 2.8 * s.heat, .13 + 1.1 * s.heat, .13 + .3 * s.heat);
    track.material.color.setRGB(1.5 * s.hot, .45 * s.hot, .1 * s.hot); glow.intensity = 14 * s.hot;
    seed.forEach(([a, x, z], i) => { const u = (a + t * .7) % 1, k = s.beam * ss(u, 0, .06) * (u < s.reach ? 1 : 0); el.set(i, 3.2 + x * (1 - .5 * u), 2.75 - 3.45 * u, z * (1 - .6 * u), .4 * k, .85 * k, 1.4 * k); }); el.done();
    xr.set(s.xray, s.xrayR, t);
  }};
}
export const createStage = (canvas, opt) => makeStage(canvas, {tube: buildTube()}, opt);
