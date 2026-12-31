// 例題の章: 二分探索。置き場所は <3Dのフォルダ>/ch/ex01.js(ファイル名 = 章のフォルダ名)。場面の名前は <章>_<場面>。
// 動きは、必ず計算した状態から描く。ここでは search() が返す「何回目に、どこを見て、何枚残ったか」だけを使う。
import {path, ss, mix} from '../clip.js';
import {COL, plainStage, bar, tag, arrow3} from '../parts.js';

export function search(n, goal) { const S = []; let lo = 1, hi = n; while (lo <= hi) { const m = (lo + hi) >> 1; S.push({m, lo, hi}); if (m == goal) break; if (goal > m) lo = m + 1; else hi = m - 1; } return S; }
const N = 16, GOAL = 11, STEP = search(N, GOAL), X = i => (i - (N + 1) / 2) * .92;

export const createStage = plainStage(S => {
  const card = Array.from({length: N}, () => bar(S, .7, .2, COL.a)), num = card.map(() => tag(S, .5)), eye = arrow3(S, COL.ok, .07), big = tag(S, 1.1), small = tag(S, .6);
  return s => {
    card.forEach((o, i) => { const v = i + 1, k = s.keep?.(v) ?? 0, hit = s.look && s.look.m == v; o.set([X(v), .2 - (1 - k) * .5, 0], 1.5, (s.cards ?? 0) * mix(.16, 1, k), hit ? COL.ok : COL.a); num[i].set(String(v), [X(v), .95 - (1 - k) * .5, .3], (s.cards ?? 0) * mix(.3, 1, k), k < .5 ? COL.ink : v == GOAL && s.goal ? '#b02a00' : '#0c1a28'); });   // 明るいカードの上は、暗い字
    eye.set([X(s.look?.m ?? 1), 3.1, 0], [X(s.look?.m ?? 1), 1.95, 0], s.look ? 1 : 0); big.set(s.big, [0, 1.6, 0], s.bigA ?? 0); small.set(s.small, [0, -1.05, 0], s.smallA ?? 0, COL.b);
  };
});

const cam = (a, b) => path([[a, [-.8, 2.2, 15], [0, .9, 0], 32], [b + 1, [.8, 2.2, 15], [0, .9, 0], 32]]);
const left = (n, k) => { let v = n; for (let i = 0; i < k; i++) v /= 2; return v; };   // 半分を k 回
export const SHOTS = {
  ex01_intro: (q, a, b) => ({cuts: [], cam: cam(a, b), title: '辞書から1語を探す', note: () => '1000語の例', labels: [],
    state: t => ({scene: 'main', big: t < q.ten ? '1000語' : '10回', bigA: t < q.ten ? ss(t, a + .2, a + .8) * (1 - ss(t, q.ten - .3, q.ten)) : ss(t, q.ten, q.ten + .4)})}),
  ex01_halve: (q, a, b) => {
    const look = [q.m1, q.m2, q.m3, q.m4], cut = [q.c1, q.c2, q.c3];
    return {cuts: [], cam: cam(a, b), title: t => t < q.m4 ? '11 はどこ?' : '4回で見つかった', note: () => '1〜16 を小さい順に並べた例。緑 = いま見ているカード', labels: [],
      state: t => { let i = look.findLastIndex(x => t >= x); const keep = v => cut.reduce((k, c, j) => { const n = STEP[j + 1]; return v < n.lo || v > n.hi ? Math.min(k, 1 - ss(t, c, c + .7)) : k; }, 1), n = Math.round(Array.from({length: N}, (_, j) => keep(j + 1)).reduce((x, y) => x + y, 0));
        return {scene: 'main', cards: ss(t, a, a + .8), keep, goal: t >= q.goal, look: STEP[i], small: `残り ${n}枚`, smallA: ss(t, q.m1, q.m1 + .4)}; }};
  },
  ex01_outro: (q, a, b) => ({cuts: [], cam: cam(a, b), title: '1回で半分になる', note: () => '1000を半分にしていく計算。実際の残りは、見た1枚のぶん、これより少ない', labels: [],
    state: t => { const k = Math.min(10, Math.floor(Math.max(0, t - q.half - .8) / .42)), v = left(1000, k); return {scene: 'main', big: v >= 10 ? String(Math.floor(v)) : v.toFixed(2), bigA: ss(t, a + .2, a + .7), small: `${k}回`, smallA: ss(t, q.half + .6, q.half + 1)}; }}),
};
