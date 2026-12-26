// 例題: device-video の例題(X線管)を、解説動画の1場面にする。ここを自分の場面に書き換える。
// 場面 = (cues, from, until) => {cuts, cam, state, title, note, labels}。時刻は動画の先頭からの秒で、必ず cues から数える(台本を直してもずれない)。
import {ss, path} from './clip.js';
export const SHOTS = {
  tube(q, a, b) {
    return {
      cuts: [],   // 場面の中で切り替える時刻(前後0.2秒だけ暗くなる)
      cam: path([[a, [-14, 9, 40], [0, -1.4, 0], 32], [q.heat, [6, 4, 20], [2, .6, 0], 32], [b + 1, [6, 5, 26], [3, -.9, 0], 32]]),
      state: t => ({scene: 'tube', cut: ss(t, a, a + 1.5), heat: ss(t, q.heat, q.heat + 1), beam: ss(t, q.beam, q.beam + .6), reach: ss(t, q.beam, q.beam + 1.4), spin: (t - a) * 2.4, hot: ss(t, q.beam + 1.2, q.beam + 2.2), xray: ss(t, q.xray, q.xray + .5), xrayR: ss(t, q.xray, q.xray + 1.2)}),
      title: 'X線が生まれる場所', note: () => '説明のための模型。寸法は仮の値',
      labels: [['フィラメント', '熱して電子を出す', [3.2, 2.8, 0], q.heat + .3, q.beam + 1, [190, -120]], ['窓', 'X線が出ていく', [6, -.75, 0], q.xray + .6, b + 1, [110, 150]]],
    };
  },
};
