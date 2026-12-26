// 演出: 時刻 t から、状態・カメラ・名札・説明板を決める。時刻は台詞から数える。
import {ss, win, lerp, SUB, makeTimeline, drawOverlay} from './kit.js';
import {path} from './arch.js';
import {X, YU, YD, ZL, WK, COM, KER, OUT, QX, LANE} from './stage.js';
const OR = '#ffb057', RED = '#ff7d78', GRN = '#74e09a', NOW = '#7be8ec', BLU = '#7dbbff';
const num = n => Math.round(n).toLocaleString('en-US');

export function createDirector(TM) {
  const tl = makeTimeline(TM, {
    chapters: [['a', '一行の命令'], ['b', '三つの場所'], ['c', 'パソコンの仕事'], ['d', '機械語を送る'], ['e', '予約を渡す'], ['f', '時間の軸'], ['g', '時刻どおりに出す'], ['h', '間に合わないとき'], ['i', '待ったあとは'], ['j', '役割の分担']],
    cuts: ({s0}) => [[0, 'map'], [s0('f1') - .55, 'time'], [s0('h1') - .55, 'time'], [s0('i1') - .55, 'map'], [s0('i2') - .25, 'time'], [s0('j1') - .55, 'map']],
    cameras: ({s0, e0, D}) => [[
      [0, [-13, 9, 19], [-11.6, 1.2, 0], 32], [e0('a1'), [-12, 8.4, 20], [-11, 1.2, 0], 32], [e0('a2'), [0, 16, 41], [.3, -.2, 0], 32],
      [s0('b1') + 2.2, [-14, 10, 23], [-11, .2, 0], 32], [e0('b1'), [-13, 10, 23], [-10.6, .2, 0], 32], [s0('b2') + 2.6, [4, 12, 25], [6.2, -.2, 0], 32], [e0('b2'), [7, 12, 25], [6.8, -.2, 0], 32],
      [s0('c1') + 2.4, [-18, 7.5, 21], [-13.4, 1, 0], 32], [e0('c1'), [-15.5, 7.5, 21], [-12.6, 1, 0], 32], [s0('c2') + 2.4, [-9.6, 6, 18], [-10, 1.4, .6], 32], [e0('c2'), [-8.6, 6, 18], [-9.8, 1.4, .6], 32],
      [s0('d1') + 2.6, [-3, 8, 24], [-4, .9, 0], 32], [e0('d1'), [-1, 7.6, 23], [-2, .9, 0], 32], [s0('e1') + 2.6, [7.4, 11.5, 20.5], [7.4, -.6, 0], 32], [s0('f1') - .4, [9, 11.5, 20.5], [7.8, -.6, 0], 32],
    ], [
      [s0('f1') - .55, [-3, 9.5, 32], [.2, 1.2, 0], 32], [e0('f1'), [-1, 9.4, 31], [.2, 1.2, 0], 32], [s0('f2') + 2, [1, 9.4, 30], [1, 1.6, 0], 32], [e0('f3'), [2, 9, 30], [1, 1.6, 0], 32],
      [s0('g1') + 1.2, [1, 7.6, 31], [1, 1.6, 0], 32], [e0('g2'), [2, 7.2, 32], [1, 2.3, 0], 32], [s0('h1') - .55, [2, 7.2, 32], [1, 2.3, 0], 32],
    ], [
      [s0('h1') - .55, [0, 9, 32], [1, 1.8, 0], 32], [e0('h1'), [1.4, 8.6, 30], [1.2, 1.9, 0], 32], [s0('i1') - .55, [2.4, 8, 29], [1.4, 1.6, 0], 32],
    ], [[s0('i1') - .55, [-4, 9, 29], [-4.4, .8, 0], 32], [s0('i2') - .25, [-2, 9, 29], [-3, .8, 0], 32]],
    [[s0('i2') - .25, [0, 9, 33], [1, 2, 0], 32], [s0('j1') - .55, [2, 8.6, 33], [1.2, 2, 0], 32]],
    [[s0('j1') - .55, [-1, 16, 40], [.3, .9, 0], 32], [D, [3, 16, 41], [.3, .9, 0], 32]]],
  });
  const {s0, e0, D} = tl, at = (k, f) => lerp(s0(k), e0(k), f);
  const T = {
    sub: at('c1', .3), wk: at('c1', .62), comp: at('c2', .66), send: at('d1', .04), com: at('d1', .42), ker: at('d1', .8), c1: at('e1', .56), c2: at('e1', .8),
    on: at('f2', .2), move: at('f2', .62), off: at('f2', .84), fire: at('g1', .72), fall: e0('g1') + .9, cross: at('h1', .62), late: at('h2', .1), drop: at('h2', .5), ask: at('i1', .18), ret: at('i1', .92), jump: at('i2', .4),
  };
  // 現在の時刻(mu)。見せるために進む速さを変えている
  const nowAt = t => t < s0('h1') - .55 ? (t < s0('g1') ? lerp(2600, 3200, ss(t, s0('f2'), e0('f3'))) : t < T.fire ? lerp(3200, 7000, (t - s0('g1')) / (T.fire - s0('g1'))) : t < T.fall ? lerp(7000, 9000, (t - T.fire) / (T.fall - T.fire)) : Math.min(11000, lerp(9000, 10000, (t - T.fall) / 3)))
    : t < s0('i1') ? (t < T.cross ? lerp(6000, 7000, (t - s0('h1') + .55) / (T.cross - s0('h1') + .55)) : lerp(7000, 7800, ss(t, T.cross, s0('i1')))) : lerp(8200, 8700, (t - s0('i2')) / (e0('i2') - s0('i2') + 1));
  const zc = -ZL + 3.5, codeP = [[0, [-14.4, 0, 1.6]], [T.wk + .5, WK]], binP = [[0, WK], [T.send + 1.6, [-6, 2.9, .3]], [T.com, [COM[0], 1.55, 0]], [T.ker, [KER[0], 1.55, 0]]];
  const askP = [[0, [KER[0], 1.9, 0]], [lerp(T.ask, T.ret, .22), [COM[0], 1.9, 0]], [lerp(T.ask, T.ret, .5), [WK[0] + 1.4, 1.9, .8]], [lerp(T.ask, T.ret, .78), [COM[0], 1.9, 0]], [T.ret, [KER[0], 1.9, 0]]];
  const chip = (t, a, x) => t < a ? null : path([[0, [KER[0] + 1.4, 1.1, .2]], [a + .7, [5.4, 1.5, .1]], [a + 1.6, [x, .14, LANE(7)]]], t, .8);
  const evP = (t, a, mu, fire) => t < a || t > fire + .32 ? null : [X(mu), lerp(YU + 2.4 * (1 - ss(t, a, a + .5)), YD + 1, ss(t, fire - .02, fire + .32) ** 2), zc];
  const state = t => {
    const wide = t >= s0('j1') - .55, sc = tl.sceneAt(t), h = t >= s0('h1') - .55, i2 = t >= s0('i2') - .25;
    if (sc == 'time') return {
      scene: 'time', now: nowAt(t), pulse: !h, curOn: t > at('f2', .02) && (h || t < e0('g1')),
      cur: i2 ? lerp(7000, 11500, ss(t, T.jump, T.jump + 1)) : h ? 7000 : lerp(7000, 9000, ss(t, T.move - .5, T.move + .5)),
      ev: h ? [null, null] : [evP(t, T.on, 7000, T.fire), evP(t, T.off, 9000, T.fall)],
      late: h && !i2 && t > T.late ? [X(7000), YU + 2.4 * (1 - ss(t, T.late, T.late + .5)) - 7 * ss(t, T.drop, T.drop + 1.2) ** 2, zc + 2.6 * ss(t, T.drop - .2, T.drop + .5)] : null, lateR: 1.4 * ss(t, T.drop, T.drop + 1), lateK: 1 - ss(t, T.drop + .8, T.drop + 1.3),
      q: [.5 * win(t, s0('f1') + .4, e0('f1')), 0], o: [0, h || t < s0('g1') ? .55 : 0],
    };
    const f = (a, b, dir = 1) => ({flow: win(t, a, b, .3), dir}), i1 = !wide && t >= s0('i1') - .55, b = k => win(t, s0(k), e0(k) + .2);
    return {
      scene: 'map', worker: ss(t, T.wk - .8, T.wk),
      shade: {pc: [.6 * b('b1') , wide ? 0 : .75 * Math.max(b('b2'), b('e1'))], core: [0, .75 * Math.max(b('b1'), b('c1'), b('c2'))], cpu: [.6 * win(t, s0('b2'), at('b2', .3)) + (wide ? .8 * win(t, s0('j1'), at('j1', .28)) : 0), .75 * Math.max(b('b1'), b('c1'), b('c2'))], io: [.6 * win(t, at('b2', .24), at('b2', .55)) + (wide ? .8 * win(t, at('j1', .32), at('j1', .62)) : 0), .75 * Math.max(b('b1'), b('c1'), b('c2'), b('d1'))]},
      on: {master: win(t, s0('c1') + .4, T.wk), com: win(t, T.com - .3, T.ker - .4) + (i1 ? .8 : 0) * win(t, s0('i1'), e0('i1')), ker: win(t, T.ker, e0('e1')), clock: (i1 ? 1 : 0) + (wide ? ss(t, at('j1', .32), at('j1', .4)) : 0)},
      code: t < T.comp && !i1 && !wide ? path(codeP, t, 1.3) : null, codeK: 1 - ss(t, T.comp - .35, T.comp), bin: t >= T.comp - .1 && !i1 && !wide ? path(binP, t, 1.3) : null, binK: ss(t, T.comp - .1, T.comp + .35),
      chips: i1 || wide ? [null, null] : [chip(t, T.c1, QX + .9), chip(t, T.c2, QX - .7)],
      ask: i1 && t > T.ask ? path(askP, t, (T.ret - T.ask) * .2) : null,
      net: {net: i1 ? {flow: win(t, T.ask, e0('i1')), dir: t < lerp(T.ask, T.ret, .52) ? -1 : 1} : f(T.send, T.com), amp: f(T.com, T.ker), bus: wide ? f(s0('j1'), D) : f(T.c1 - .2, T.c2 + 1.4), sed: wide ? f(at('j1', .3), D) : {}, out: wide ? f(at('j1', .3), D) : {}},
    };
  };
  const L = (n, s, p, a, b, o) => [n, s, p, a, b, o];
  const labels = [
    L('専用のプロセス', '1回の実行に、1つ', [WK[0] + 2.3, 2.6, 2], T.wk + .1, e0('c1') + .2, [70, -120]),
    L('マスター', '順番を決める', [-16.9, 1.5, -.7], T.sub, T.wk + .2, [60, -110]),
    L('翻訳', '@kernel の付いた部分だけ', [WK[0], 1.2, 1.9], at('c2', .3), e0('c2') + .2, [190, -190]),
    L('ネットワーク', 'TCP', [-6, 2.7, .2], T.send + .3, T.com, [70, -130]),
    L('受け取る', '通信用のCPU', [COM[0], 1.5, .6], T.com - .1, T.ker - .2, [-110, -190]),
    L('実行する', 'カーネル用のCPU', [KER[0], 1.5, .6], T.ker - .1, e0('d1') + .2, [120, -190]),
    L('予約', '時刻と、すること', [QX + .9, .7, LANE(7)], T.c1 + 1.6, e0('e1') + .3, [-60, 200]),
    L('待ち行列', '標準の設定では8本', [QX - 1.6, .15, LANE(1)], T.c2 + 1.2, e0('e1') + .3, [-90, -220]),
    L('現在', 'rtio_counter_mu', [X(2600), 6.4, 0], s0('f1') + .8, e0('f1') + .2, [70, -30]),
    L('書き込む位置', 'now_mu', [X(7000), YU + 3.2, zc], T.on - .5, T.move - .6, [-90, -70]),
    L('書き込む位置', '2000 進んだ', [X(9000), YU + 3.2, zc], T.move + .5, e0('f3') + .2, [90, -70]),
    L('信号が上がる', '7000', [X(7000), YD + 1, .6], T.fire + .1, e0('g2'), [-170, 80]),
    L('信号が下がる', '9000', [X(9000), YD + 1, .6], T.fall + .1, e0('g2'), [120, 90]),
    L('現在', 'もう過ぎている', [X(7560), 6.4, 0], T.cross + 1.1, e0('h1') + .3, [110, -10]),
    L('書き込む位置', '7000 のまま', [X(7000), YU + 3.2, zc], s0('h1') + .5, T.late, [-150, -60]),
    L('問い合わせ', 'RPC', [-6, 2.7, .2], T.ask + .3, e0('i1') + .1, [60, -140]),
    L('待っている', 'カーネル用のCPU', [KER[0], 1.5, .6], T.ask + .6, e0('i1') + .1, [-60, 150]),
    L('進め直す', 'break_realtime()', [X(11500), YU + 3.2, zc], T.jump + 1, e0('i2') + .2, [-110, -80]),
  ];
  return {...tl, D, T, state, labels, nowAt};
}

export function overlay(c, w, h, t, dr, st) {
  const {s0, e0, D, T, nowAt} = dr, at = (k, f) => lerp(s0(k), e0(k), f);
  return drawOverlay(c, w, h, t, dr, st, {
    labels: dr.labels,
    note: sc => t > s0('h1') - .4 && t < s0('j1') - .5 ? 'もしもの例 — 予約が間に合わない場合' : sc == 'time' ? '左右は時刻 — 進む速さは、見やすく変えてあります' : '構成の模式図 — 左右は、命令が進む場所',
    panels(P, t) {
      P.group(win(t, .8, e0('a1') + .3, .4), () => { P.text('一行のパルス', 110, 250, 92, 900); P.text('ARTIQ のしくみ', 116, 314, 34, 500, '#e3e8ea'); });
      P.group(win(t, .9, e0('a2') + .2, .35), () => {
        const x = 1180, y = 180; P.panel(x, y, 610, 208); P.text('@kernel', x + 36, y + 60, 32, 700, BLU); P.text('def run(self):', x + 36, y + 108, 32, 500, '#e3e8ea'); P.text('self.ttl0.pulse(2*us)', x + 84, y + 164, 38, 700, OR);
      });
      const meter = (y, cur, now, x = 94) => { const s = cur - now; P.panel(x, y, 500, 250); P.text('書き込む位置', x + 30, y + 58, 28, 500, SUB); P.text(cur > 20000 ? '現在 + 125,000' : num(cur), x + 470, y + 58, cur > 20000 ? 32 : 38, 700, OR, 'right'); P.text('現在', x + 30, y + 116, 28, 500, SUB); P.text(num(now), x + 470, y + 116, 38, 700, NOW, 'right'); P.rect(x + 30, y + 142, 440, 2, '#5b646b'); P.text('余裕', x + 30, y + 206, 28, 500, SUB); P.text(cur > 20000 ? '+125,000' : (s < 0 ? '−' : '+') + num(Math.abs(s)), x + 470, y + 212, 54, 900, s < 0 ? RED : GRN, 'right'); };
      P.group(win(t, T.on, e0('f3') + .3, .35), () => meter(640, t < T.move ? 7000 : 9000, nowAt(t), 1330));
      P.group(win(t, at('g1', .4), e0('g1') + .4, .35), () => { P.panel(94, 190, 480, 240); P.text('時計は、8ナノ秒ごと', 124, 248, 30, 700, NOW); P.text('残りは、TTL出力の回路が', 124, 304, 28, 500, '#e3e8ea'); P.text('1ナノ秒の単位で合わせる', 124, 344, 28, 500, '#e3e8ea'); P.text('標準の設定の場合', 124, 398, 22, 500, SUB); });
      P.group(win(t, s0('g2') + .3, e0('g2') + .3, .35), () => {
        const x = 94, y = 150, bar = (yy, name, a, b, k) => { P.text(name, x + 30, yy + 28, 28, 700); for (const [m, u] of [[a, 0], [b, 1]]) P.group(ss(t, at('g2', .25) + u * .3 * k, at('g2', .32) + u * .3 * k), () => P.rect(x + 210 + (m - 2000) * .055, yy, 14, 34, OR)); P.rect(x + 210 + 5000 * .055, yy, 110, 34, GRN); };
        P.panel(x, y, 670, 296); P.text('予約を書いた時刻', x + 210, y + 52, 24, 500, OR); P.text('出た信号', x + 210 + 275, y + 52, 24, 500, GRN); bar(y + 82, 'CPUが速い', 2400, 2900, 1); bar(y + 142, 'CPUが遅い', 3600, 5900, 3); P.text('2マイクロ秒', x + 540, y + 226, 26, 700, GRN, 'center'); P.text('書いた時刻は例', x + 30, y + 264, 22, 500, SUB);
      });
      P.group(win(t, s0('h1') + .3, T.drop, .35), () => meter(190, 7000, nowAt(t)));
      P.group(win(t, T.drop + .1, e0('h2') + .3, .35), () => { P.panel(94, 190, 620, 190); P.text('RTIOUnderflow', 128, 256, 46, 900, RED); P.text('遅れた予約は捨てる。回路は動き続ける', 128, 316, 28, 500, '#e3e8ea'); P.text('プログラムの側で受け止めて、続けることもできる', 128, 354, 22, 500, SUB); });
      P.group(win(t, T.ask, e0('i1') + .2, .35), () => { P.panel(1330, 190, 460, 170); P.text('現在', 1362, 246, 28, 500, SUB); P.text(num(lerp(4000, 8200, ss(t, T.ask, T.ret))), 1758, 250, 46, 900, NOW, 'right'); P.text('待つ間も、進む', 1362, 316, 28, 500, '#e3e8ea'); });
      P.group(win(t, s0('i2') + .3, e0('i2') + .3, .35), () => meter(130, t < T.jump + .5 ? 7000 : nowAt(t) + 125000, nowAt(t)));
      P.group(win(t, at('i2', .62), e0('i2') + .3, .3), () => { P.panel(94, 386, 500, 56); P.text('ずっと先なので、図の目盛りには収まらない', 118, 422, 22, 500, SUB); });
      P.group(win(t, s0('j1') + .3, D - 6.8, .4), () => { P.text('考える', 900, 250, 64, 900, NOW, 'center'); P.group(ss(t, at('j1', .32), at('j1', .4)), () => P.text('時刻を守る', 1370, 250, 64, 900, OR, 'center')); });
    },
    credits: {sources: [['時刻と予約の考え方', 'ARTIQ manual「ARTIQ Real-Time I/O concepts」'], ['コード', 'M-Labs/artiq(コミット 1001a35、開発中の版)'], ['予約と回路', 'coredevice/ttl.py、gateware/rtio/sed/'], ['パソコン側', 'master/worker.py、coredevice/core.py']], notes: ['ARTIQ の公式の映像ではありません。公開のコードと説明書を読んで作りました。', '箱の形・大きさ・動く速さは、見やすさのために決めたものです。7000 と 9000 は説明書の例の値です。'], voice: '音声  VOICEVOX:No.7'},
  });
}
