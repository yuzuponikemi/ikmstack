// 解説動画に差し込む3Dの場面の共通部品: 時刻の関数、カメラの通り道、画面の文字(題・注記・名札)。
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const ss = (t, a, b) => { const u = clamp((t - a) / (b - a)); return u * u * (3 - 2 * u); };          // a から b へなめらかに 0→1
export const win = (t, a, b, f = .5) => ss(t, a, a + f) * (1 - ss(t, b - f, b));                               // a〜b の間だけ 1
export const mix = (a, b, k) => a + (b - a) * k;
// カメラの通り道 [時刻, 位置, 注視点, 画角]。端で止まり、間はなめらかにつなぐ
export const path = K => t => { let i = 0; while (i < K.length - 2 && t > K[i + 1][0]) i++; const a = K[i], b = K[i + 1], g = K[i - 1] || a, h = K[i + 2] || b, T = b[0] - a[0], u = clamp((t - a[0]) / T);
  const f = (p0, p1, p2, p3) => { const v1 = .55 * (p2 - p0) / Math.max(.1, b[0] - g[0]) * T, v2 = .55 * (p3 - p1) / Math.max(.1, h[0] - a[0]) * T, u2 = u * u, u3 = u2 * u; return (2 * u3 - 3 * u2 + 1) * p1 + (u3 - 2 * u2 + u) * v1 + (-2 * u3 + 3 * u2) * p2 + (u3 - u2) * v2; };
  const m = k => a[k].map((_, j) => f(g[k][j], a[k][j], b[k][j], h[k][j])); return {p: m(1), g: m(2), fov: f(g[3], a[3], b[3], h[3])}; };
// 名札を置けない所 [左, 上, 幅, 高さ]: 隅に小さくした2人。下の字幕の帯は y=810 から
export const KEEP = [['めたん', 0, 625, 310, 185], ['ずんだもん', 1610, 635, 310, 175]];
const F = (w, s) => `${w} ${s}px "BIZ UDPGothic","Hiragino Maru Gothic ProN","Hiragino Sans",sans-serif`;
// s = {title, note(t), cuts: [場面の切り替わり], labels: [[文字, 補足, 指す所 [x,y,z](動く物なら t => [x,y,z]), 出る時刻, 消える時刻, 引き出し線 [右へ, 下へ]]]}
export function overlay(c, W, t, s, st) {
  c.clearRect(0, 0, W, 1080); const boxes = [];
  const g = c.createLinearGradient(0, 0, 0, 190); g.addColorStop(0, 'rgba(0,0,0,.75)'); g.addColorStop(1, 'rgba(0,0,0,0)'); c.fillStyle = g; c.fillRect(0, 0, W, 190);
  c.textBaseline = 'alphabetic'; c.textAlign = 'left'; c.fillStyle = '#fff'; c.font = F(700, 50); c.fillText(typeof s.title == 'function' ? s.title(t) : s.title, 60, 84); c.font = F(400, 27); const nw = c.measureText(s.note(t)).width; if (nw > 1800) c.font = F(400, Math.floor(27 * 1800 / nw)); c.fillStyle = '#d5dcdf'; c.fillText(s.note(t), 62, 128);   // 長い注記は、画面に収まる大きさにする
  for (const [tx, sub, p, t0, t1, off] of s.labels) { const al = win(t, t0, t1, .3); if (al < .01) continue; const q = st.project(...(typeof p == 'function' ? p(t) : p)); c.globalAlpha = al; c.font = F(700, 42); const w1 = c.measureText(tx).width; c.font = F(400, 30); const w = Math.max(w1, sub ? c.measureText(sub).width : 0) + 44, h = sub ? 118 : 76;
    const x = q.x + off[0], y = q.y + off[1]; let bx = clamp(off[0] >= 0 ? x : x - w, 20, W - w - 20); const by = clamp(off[1] < 0 ? y - h : y, 150, 800 - h);
    for (const [, kx, ky, kw] of KEEP) if (by + h > ky && bx < kx + kw && bx + w > kx) bx = kx ? kx - w - 8 : kw + 8;   // 2人をよける
    c.strokeStyle = '#fff'; c.lineWidth = 3; c.beginPath(); c.moveTo(q.x, q.y); c.lineTo(clamp(x, bx, bx + w), clamp(y, by, by + h)); c.stroke(); c.fillStyle = '#fff'; c.beginPath(); c.arc(q.x, q.y, 7, 0, 7); c.fill();
    c.fillStyle = 'rgba(16,18,24,.88)'; c.beginPath(); c.roundRect(bx, by, w, h, 14); c.fill(); c.fillStyle = '#fff'; c.font = F(700, 42); c.fillText(tx, bx + 22, by + 53); if (sub) { c.font = F(400, 30); c.fillStyle = '#ffe08a'; c.fillText(sub, bx + 22, by + 98); } c.globalAlpha = 1;
    if (al > .5) boxes.push({tx, x: bx, y: by, w, h, px: q.x, py: q.y}); }
  let f = 0; for (const k of s.cuts) f = Math.max(f, 1 - Math.min(1, Math.abs(t - k) / .22)); if (f > 0) { c.fillStyle = `rgba(4,6,7,${f})`; c.fillRect(0, 0, W, 1080); }
  return boxes;
}
