// ソフトウェアの構成図を立体に置くときの部品。kit.js の上に重ねて使う(どの題材でも同じもの)。
// 形に正解が無いので、軸と色に意味を持たせる。意味の無い軸は、断りの文(note)かページの表に書く。
import {THREE, ss, lerp, std, box, plate} from './kit.js';

/** 台・箱・銘板を作る。layer(名前) のあとに作った物は、その名前でまとめて明るく・暗くできる
 *  A.slab(x, y, z, 幅, 奥行き, 色)              上面が y の台
 *  A.sign(文字, 補足, 幅, 高さ, x, y, z, 下地)    台の前に付ける札
 *  A.block(文字, 幅, 高さ, 奥行き, 色, 下地, x, y, z, 材質の追加, 親)  前の面に文字の入った箱。{g, m} を返す(底が y)
 *  A.shade({層の名前: [光らせる 0..1, 暗くする 0..1]})   毎コマ、全部の層について呼ぶ */
export function makeArch(S) {
  const L = {}; let cur = null;
  const mat = (color, o) => std({color, emissive: color, emissiveIntensity: 0, metalness: .1, roughness: .62, ...o});
  const reg = m => { if (cur) L[cur].all.push([m, m.color.clone()]); return m; };
  return {
    layer(k) { cur = k; if (k) L[k] ??= {all: [], slabs: []}; },
    slab(x, y, z, w, d, color, h = .35) { const m = reg(mat(color)); if (cur) L[cur].slabs.push(m); return box(S, w, h, d, m, x, y - h / 2, z); },
    sign(text, sub, w, h, x, y, z, bg) { const p = plate(S, text, sub, w, h, x, y, z, bg); reg(p.material); return p; },
    block(text, w, h, d, color, bg, x, y, z, o = {}, parent = S) {
      const g = new THREE.Group(); g.position.set(x, y, z); parent.add(g); const m = reg(mat(color, o)); box(g, w, h, d, m, 0, h / 2, 0);
      if (text) { const p = plate(g, text, '', w * .94, h * .72, 0, h / 2, d / 2 + .012, bg); p.material.transparent = true; reg(p.material); }
      return {g, m};
    },
    shade(s) { for (const k in s) { const [hl = 0, dim = 0] = s[k]; for (const m of L[k].slabs) m.emissiveIntensity = .55 * hl; for (const [m, c] of L[k].all) m.color.copy(c).multiplyScalar(1 - .8 * dim); } },
  };
}
/** block を置く。p が無ければ消す */
export const place = (b, p) => { b.g.visible = !!p; if (p) b.g.position.set(...p); };
/** block を 0→1 で出す */
export const grow = (b, u) => { b.g.visible = u > .01; b.g.scale.setScalar(Math.max(.01, u)); };
/** [[着く時刻, 位置], ...] をなめらかにたどる。次の移動までは止まって待つ。dur = 1回の移動の秒数 */
export const path = (K, t, dur = 1.1) => { let p = K[0][1]; for (const [a, q] of K.slice(1)) { const u = ss(t, a - dur, a); p = p.map((v, i) => lerp(v, q[i], u)); } return p; };
/** 関門の色。0 = まだ, ok = 通過, ng = 停止 */
export const gateColor = (m, ok, ng, idle = 0x59626a) => m.color.set(idle).lerp(tmp.set(0x4fd27a), ok).lerp(tmp.set(0xff4a45), ng);
const tmp = new THREE.Color();
