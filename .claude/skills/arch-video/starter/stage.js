// ARTIQ で ttl0.pulse(2*us) が信号になるまで。場面は2つ。
//   map : x = 命令が進む場所(左 パソコン / 中 CPU / 右 信号を出す回路)。上下と奥行きに意味は無い。
//   time: x = 時刻(1 = 400 mu)。上の台 = 予約の待ち行列、下の台 = 出口の信号。
// 色の役割: オレンジ=命令と予約、水色=現在の時刻、青=パソコンとのやり取り、緑=出た信号、赤=間に合わなかった予約。
import {THREE, TAU, clamp, std, add, cyl, box, plate, cable, makeStage} from './kit.js';
import {makeArch, place, grow} from './arch.js';
export const COL = {cmd: 0xff9a2e, now: 0x58e0e6, net: 0x3d9bff, out: 0x4fd27a, ng: 0xff4a45};
const BG = {pc: '#4a3f73', cpu: '#1f5a63', io: '#5a4a22', cmd: '#9a5410', bin: '#7a6412', bad: '#a32622', off: '#3a4046', axis: '#14181b'};
/* map の場所 */
export const WK = [-10.6, .12, 1.3], COM = [-2.4, 0, 0], KER = [2.2, 0, 0], OUT = [15.6, 0, 0], LANE = i => -2.1 + i * .6, QX = 9.4;
/* time の座標 */
export const X = mu => (mu - 6000) / 400, YU = 3, YD = -2, ZL = 1.75;

function light(S) {
  const key = new THREE.DirectionalLight(0xfff4e6, 1.5); key.position.set(-10, 24, 26); S.add(key);
  const rim = new THREE.DirectionalLight(0xbfd6ff, .7); rim.position.set(18, 10, -16); S.add(rim);
}
function buildMap() {
  const S = new THREE.Scene(); S.background = new THREE.Color(0x0d1013); const A = makeArch(S); light(S);
  A.layer('pc'); A.slab(-13, 0, 0, 12, 8, 0x6a5aa8); A.sign('パソコン', 'ふつうの Python', 4.6, 1.15, -16.6, -.95, 4.02, BG.pc);
  A.block('マスター', 2.8, 1.5, 1.8, 0x8c7bd0, BG.pc, -16.9, 0, -1.6);
  const wait = [0, 1].map(i => A.block('実験', 1.35, .95, 1.2, 0x8c7bd0, BG.pc, -18 + i * 1.6, 0, 1.6));
  const worker = A.block('', 4.6, 3, 3.6, 0xb9a9ff, BG.pc, WK[0], 0, WK[2], {transparent: true, opacity: .2, depthWrite: false});
  A.layer(null); const wkName = plate(S, '専用のプロセス', '', 3.2, .62, WK[0], 3.4, WK[2], BG.pc);
  A.layer('core'); A.slab(6.4, -.36, 0, 24.4, 9.2, 0x39424a); A.sign('コアデバイス', 'FPGA の載った装置', 4.8, 1.05, 5.2, -2.35, 4.62, '#2a3138');
  A.layer('cpu'); A.slab(0, 0, 0, 9.4, 8, 0x2c7f8a); A.sign('CPU', '計算する', 3.2, 1.05, -2.6, -1.25, 4.62, BG.cpu);
  const com = A.block('通信用', 2.3, 1.5, 2, 0x3fa3ae, BG.cpu, ...COM), ker = A.block('カーネル用', 2.7, 1.5, 2, 0x3fa3ae, BG.cpu, ...KER);
  A.layer('io'); A.slab(12, 0, 0, 12, 8, 0x8a7434); A.sign('信号を出す回路', '時刻を守る', 4.8, 1.05, 12, -1.25, 4.62, BG.io);
  for (let i = 0; i < 8; i++) A.block('', 4.6, .12, .34, 0xd0b65c, BG.io, QX, 0, LANE(i));
  A.block('出口', 1.7, 1.4, 1.8, 0xd0b65c, BG.io, ...OUT); A.layer(null);
  // 時計
  const dial = new THREE.Group(); dial.position.set(13, 3.1, -2.6); S.add(dial);
  const face = add(dial, cyl(1.35, .25, 60), std({color: 0x20272b, roughness: .5, emissive: COL.now, emissiveIntensity: .05})); face.rotation.x = Math.PI / 2;
  add(dial, new THREE.TorusGeometry(1.35, .09, 12, 70), new THREE.MeshBasicMaterial({color: COL.now}));
  const hand = new THREE.Group(); dial.add(hand); box(hand, .1, 1.05, .08, new THREE.MeshBasicMaterial({color: COL.now}), 0, .5, .2); box(S, .16, 1.8, .16, std({color: 0x59626a}), 13, .9, -2.6);
  const N = {
    net: cable(S, [[-8.4, 1.3, .6], [-6, 2.7, .2], [-3.6, 1.2, 0]], .11, COL.net, {base: 0x1c2c40, per: 1.4, width: .1}),
    amp: cable(S, [[-1.2, .8, 0], [0, 1.05, 0], [.8, .8, 0]], .09, COL.cmd, {base: 0x33251a, per: 1.2, width: .2}),
    bus: cable(S, [[3.6, .8, 0], [5.2, 1.1, 0], [7, .35, 0]], .09, COL.cmd, {base: 0x33251a, per: 1.2, width: .16}),
    sed: cable(S, [[11.8, .3, 0], [13.2, .6, 0], [14.7, .7, 0]], .09, COL.cmd, {base: 0x33251a, per: 1.2, width: .16}),
    out: cable(S, [[16.5, .7, 0], [18.6, .8, 0], [21.5, .8, 0]], .11, COL.out, {base: 0x18301f, per: 2, width: .12}),
  };
  const code = A.block('Python', 1.8, 1, 1.3, COL.cmd, BG.cmd, 0, 0, 0), bin = A.block('機械語', 1.8, 1, 1.3, 0xffd257, BG.bin, 0, 0, 0);
  const chips = ['オン', 'オフ'].map(n => A.block(n, 1.05, .62, .5, COL.cmd, BG.cmd, 0, 0, 0));
  const ask = add(S, new THREE.SphereGeometry(.3, 28, 20), new THREE.MeshBasicMaterial({color: new THREE.Color(COL.net).multiplyScalar(1.7)}));
  return {S, env: .55, bloom: .32, update(s, t) {
    A.shade(s.shade); wkName.visible = worker.g.visible = s.worker > .01; worker.g.scale.y = Math.max(.01, s.worker);
    com.m.emissiveIntensity = .9 * s.on.com; ker.m.emissiveIntensity = .9 * s.on.ker; wait.forEach(w => w.m.emissiveIntensity = .5 * s.on.master);
    hand.rotation.z = -t * TAU / 4; face.material.emissiveIntensity = .05 + .5 * s.on.clock;
    for (const k in N) N[k].set({...s.net[k], t});
    place(code, s.code); if (s.code) code.g.scale.setScalar(Math.max(.01, s.codeK)); place(bin, s.bin); if (s.bin) bin.g.scale.setScalar(Math.max(.01, s.binK));
    chips.forEach((c, i) => place(c, s.chips[i])); ask.visible = !!s.ask; if (s.ask) ask.position.set(...s.ask);
  }};
}

function buildTime() {
  const S = new THREE.Scene(); S.background = new THREE.Color(0x0d1013); const A = makeArch(S); light(S);
  const x0 = X(500), x1 = X(11800), cx = (x0 + x1) / 2, w = x1 - x0;
  A.layer('q'); A.slab(cx, YU, 0, w, 5.4, 0x6b5a28); A.sign('予約の待ち行列', '', 4.4, .95, x0 + 2.3, YU - .85, 2.72, BG.io);
  for (let i = 0; i < 8; i++) A.block('', w - .4, .07, .3, 0xd0b65c, BG.io, cx, YU, -ZL + i * .5);
  A.layer('o'); A.slab(cx, YD, 0, w, 3, 0x33483a); A.sign('出口の信号', '', 3.8, .95, x0 + 2, YD - .85, 1.52, '#234a30');
  A.layer(null); for (let m = 3000; m <= 11000; m += 1000) { plate(S, `${m}`, '', 2.1, .92, X(m), YU - .84, 2.74, BG.axis); for (const [y, d] of [[YU, 5.4], [YD, 3]]) box(S, .05, .04, d, std({color: 0xaab2b7}), X(m), y + .03, 0); }
  // 現在の時刻の板
  const now = new THREE.Group(); S.add(now); const film = add(now, new THREE.PlaneGeometry(5.8, 9.6), new THREE.MeshBasicMaterial({color: COL.now, transparent: true, opacity: .24, side: THREE.DoubleSide, depthWrite: false}), 0, 1.7, 0); film.rotation.y = Math.PI / 2;
  const edge = new THREE.MeshBasicMaterial({color: COL.now}); for (const z of [-2.9, 2.9]) box(now, .09, 9.6, .09, edge, 0, 1.7, z); for (const y of [-3.1, 6.5]) box(now, .09, .09, 5.8, edge, 0, y, 0);
  // 書き込む位置
  const cur = new THREE.Group(); S.add(cur); const cm = std({color: COL.cmd, emissive: COL.cmd, emissiveIntensity: .7}); add(cur, new THREE.ConeGeometry(.42, .9, 30), cm, 0, .45, 0).rotation.x = Math.PI; add(cur, cyl(.12, 1.1), cm, 0, 1.4, 0);
  const ev = [['オン', BG.cmd, COL.cmd], ['オフ', BG.cmd, COL.cmd]].map(([n, b, c]) => A.block(n, 1.35, .95, .9, c, b, 0, 0, 0)), late = A.block('オン', 1.35, .95, .9, COL.ng, BG.bad, 0, 0, 0);
  // 信号の線: 低い / 上がる / 高い / 下がる / 低い
  const wm = std({color: COL.out, emissive: COL.out, emissiveIntensity: .75}), seg = [0, 1, 2, 3, 4].map(() => box(S, 1, 1, 1, wm, 0, 0, 0)), lo = YD + .3, hi = YD + 1.7;
  const h = (o, a, b, y) => { o.visible = b - a > .01; o.scale.set(Math.max(.01, b - a), .16, .16); o.position.set((a + b) / 2, y, .6); }, v = (o, x, on) => { o.visible = on; o.scale.set(.16, hi - lo + .16, .16); o.position.set(x, (hi + lo) / 2, .6); };
  return {S, env: .55, bloom: .32, update(s) {
    A.shade({q: s.q ?? [0, 0], o: s.o ?? [0, 0]}); const n = s.now, xn = X(n), a = X(7000), b = X(9000); now.position.x = xn;
    cur.position.set(X(s.cur), YU + 1.35, -ZL + 3.5); cur.visible = s.curOn; ev.forEach((e, i) => place(e, s.ev[i])); place(late, s.late); if (s.late) { late.g.rotation.x = s.lateR; grow(late, s.lateK); }
    const p = s.pulse; h(seg[0], x0, p ? clamp(xn, x0, a) : xn, lo); v(seg[1], a, p && n >= 7000); h(seg[2], a, p ? clamp(xn, a, b) : a, hi); v(seg[3], b, p && n >= 9000); h(seg[4], b, p ? Math.max(b, xn) : b, lo);
  }};
}
export const createStage = (canvas, opt) => makeStage(canvas, {map: buildMap(), time: buildTime()}, opt);
