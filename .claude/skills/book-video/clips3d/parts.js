// 全編3Dの動画で使う汎用の部品: 文字、矢印、棒、柱、粒。どれも毎コマ状態から置き直す(前のコマを覚えない)ので、どの時刻からでも描ける。
// 使い方: 章のファイル ch/<章>.js で export const createStage = plainStage(S => { 部品を作る; return (s, t) => { state から動かす }; }); 例は assets/course_example/ex01.js
import {THREE, V, std, add, cyl, makeStage} from './kit.js';
export const COL = {a: '#5fb0ff', b: '#ffb547', ok: '#5fd08a', sig: '#b79bff', err: '#ff6b6b', ink: '#f3f4f5', sub: '#b9c1c7'};   // 役ごとに1色。動画の最後まで変えない
export const FONT = '"BIZ UDPGothic","Hiragino Maru Gothic ProN","Yu Gothic UI",sans-serif';
export const glow = (color, k = 1) => new THREE.MeshBasicMaterial({color: new THREE.Color(color).multiplyScalar(k), transparent: true, toneMapped: false});
/** 長さ1の筒 o を、a から b へ渡す */
export function pointTo(o, a, b) { const d = V(...b).sub(V(...a)), L = d.length(); o.position.set(...a).addScaledVector(d, .5); o.scale.y = L; o.quaternion.setFromUnitVectors(V(0, 1, 0), d.normalize()); }
/** いつもこちらを向く文字。set(文字, [x, y, z], 濃さ, 色)。size = 文字の高さ(世界の単位)。約7字を超えると縮むので、長い言葉は名札(labels)に出す */
export function tag(S, size = .4) {
  const c = document.createElement('canvas'), g = c.getContext('2d'), t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; c.width = 768; c.height = 128;
  const o = new THREE.Sprite(new THREE.SpriteMaterial({map: t, transparent: true, depthWrite: false, depthTest: false, toneMapped: false})); o.scale.set(size * 7.2, size * 1.2, 1); o.renderOrder = 8; S.add(o); let was;
  return {o, set(s, p, a = 1, color = COL.ink) { o.visible = a > .02 && !!s; if (!o.visible) return; o.position.set(...p); o.material.opacity = a; if (was === s + color) return; was = s + color; g.clearRect(0, 0, 768, 128); g.textAlign = 'center'; g.textBaseline = 'middle'; g.fillStyle = color; let px = 100; do { g.font = `700 ${px}px ${FONT}`; px -= 4; } while (g.measureText(s).width > 760); g.fillText(s, 384, 68); t.needsUpdate = true; }};
}
/** 矢印。set(始点, 終点, 濃さ, 色) */
export function arrow3(S, color = COL.ink, r = .05) {
  const m = glow(color), a = add(S, cyl(r, 1, 18), m), h = add(S, new THREE.ConeGeometry(r * 2.8, r * 6.4, 24), m);
  return {set(p, q, al = 1, col = color) { const d = V(...q).sub(V(...p)), L = d.length(), hl = Math.min(r * 6.4, L * .5); a.visible = h.visible = al > .02 && L > .02; if (!a.visible) return; m.opacity = al; m.color.set(col); d.normalize();
    pointTo(a, p, [q[0] - d.x * hl, q[1] - d.y * hl, q[2] - d.z * hl]); h.scale.setScalar(hl / (r * 6.4)); h.position.set(q[0] - d.x * hl / 2, q[1] - d.y * hl / 2, q[2] - d.z * hl / 2); h.quaternion.setFromUnitVectors(V(0, 1, 0), d); }};
}
/** 2点をつなぐ棒。set(始点, 終点, 濃さ, 色) */
export function rod(S, color = COL.sub, r = .03) { const m = glow(color), a = add(S, cyl(r, 1, 14), m); return {set(p, q, al = 1, col = color) { a.visible = al > .02 && V(...p).distanceTo(V(...q)) > 1e-4; if (!a.visible) return; m.opacity = al; m.color.set(col); pointTo(a, p, q); }}; }
/** y0 に立つ柱。set([x, y0, z], 高さ, 濃さ, 色)。高さが負なら下へ伸びる。大きく並べると白く飛びやすいので、明るさを静止画で見る */
export function bar(S, w = .6, d = .6, color = COL.b) { const m = std({color, roughness: .45, metalness: .1, transparent: true, emissive: color, emissiveIntensity: .35}), o = add(S, new THREE.BoxGeometry(w, 1, d), m); return {o, set(p, h, al = 1, col = color) { o.visible = al > .02; if (!o.visible) return; h = Math.abs(h) < .012 ? .012 : h; o.position.set(p[0], p[1] + h / 2, p[2]); o.scale.y = Math.abs(h); m.opacity = al; m.color.set(col); m.emissive.set(col); }}; }
/** たくさんの同じ粒(n 個まで)。set([[x, y, z], …]) */
export function dots(S, n, r, color = COL.a) { const o = new THREE.InstancedMesh(new THREE.SphereGeometry(r, 10, 8), glow(color), n), m = new THREE.Matrix4(); o.frustumCulled = false; S.add(o); return {o, set(list) { o.count = Math.min(n, list.length); list.slice(0, n).forEach((p, i) => o.setMatrixAt(i, m.makeTranslation(...p))); o.instanceMatrix.needsUpdate = true; }}; }
/** 何も無い暗い舞台。build(S) が部品を作り、毎コマの更新 (state, t) を返す。state には scene: 'main' を入れる */
export const plainStage = build => (canvas, opt) => {
  const S = new THREE.Scene(); S.background = new THREE.Color(0x1c2632);
  const key = new THREE.DirectionalLight(0xfff4e6, 2.6); key.position.set(6, 12, 12); S.add(key); const rim = new THREE.DirectionalLight(0x9fc4ff, 1.6); rim.position.set(-10, 6, -10); S.add(rim);
  return makeStage(canvas, {main: {S, env: .5, bloom: .3, update: build(S)}}, opt);
};
