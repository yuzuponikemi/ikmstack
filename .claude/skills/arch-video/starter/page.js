// 操作ページの中身。場面の一覧と、根拠の表。
/** from〜to 秒の動きを繰り返す。view = [カメラの位置, 注視点, 画角]。labels = [文字, 補足, 3Dの位置, 引き出し線のずれ] */
const R = 'https://git.m-labs.hk/M-Labs/artiq/src/commit/1001a35d415d4b622dffd44704d6d58f48dca1d0/';
import {X, YU, ZL, LANE, QX} from './stage.js';
const top = YU + 3.2, zc = -ZL + 3.5;
export const scenes = ({s0, e0, D, T}) => [
  {name: '全体', text: '左がパソコン、中央がCPU、右が信号を出す回路です。中央と右は、コアデバイスという一つの装置に入っています。', from: s0('j1') + 2.6, to: e0('j1'), view: [[0, 15, 40], [.3, 0, 0], 32], labels: [['パソコン', '', [-13, .1, 3], [-10, 60]], ['CPU', '', [0, .1, 3], [-10, 60]], ['回路', '', [12, .1, 3], [-10, 60]]]},
  {name: '翻訳する', text: '実験のうち、@kernel の付いた部分だけが、パソコンの上で機械語になります。', from: s0('c2') + .6, to: e0('c2') + .3, view: [[-8.6, 6, 18], [-9.8, 1.4, .6], 32], labels: [['@kernel の部分', '', [-10.6, 1.2, 1.9], [60, -120]]]},
  {name: '予約を渡す', text: 'CPUは信号を直接には出さず、時刻と、することの組を、回路の待ち行列に書き込みます。待ち行列は標準の設定で8本あり、すべての出力が共同で使います。', from: T.c1 - .3, to: e0('e1') + .3, view: [[9, 11, 21], [8, 0, 0], 32], labels: [['待ち行列', '', [QX - 1.6, .15, LANE(1)], [-40, -120]]]},
  {name: '時間の軸に並べる', text: '左右は時刻です。オンを7000に予約し、書き込む位置を2000進めて、オフを9000に予約します。CPUは待っていません。', from: s0('f2') + .3, to: e0('f3'), view: [[1, 9.4, 31], [.6, 1.4, 0], 32], labels: [['現在', '', [X(2700), 6.4, 0], [40, -20]]]},
  {name: '時刻どおりに出す', text: '現在の時刻が予約の時刻に届くと、回路が信号を変えます。間に合っているかぎり、書いた時刻が早くても遅くても、出る信号は同じです。', from: s0('g1') + 1.5, to: e0('g2'), view: [[2, 7.2, 32], [1, 1.4, 0], 32], labels: [['7000', '', [X(7000), -1, .6], [-60, -60]], ['9000', '', [X(9000), -1, .6], [50, -60]]]},
  {name: '間に合わないとき', text: 'もしもの例です。予約したい時刻が過ぎていると、その予約は捨てられ、RTIOUnderflow というエラーになります。', from: s0('h1') + .3, to: e0('h2'), view: [[2, 8.6, 32], [1.4, 1.7, 0], 32], labels: [['書き込む位置', '', [X(7000), top, zc], [-60, -30]]]},
];
/** [項目, 根拠または推定の説明, [[資料名, URL], ...]] */
export const sources = [
  ['時刻と予約の考え方', '公式の説明書のとおり。7000 と 9000 も、説明書の例の値。画面の「現在」は rtio_counter_mu、「書き込む位置」は now_mu、「余裕」は slack のこと。', [['rtio.rst', R + 'doc/manual/rtio.rst']]],
  ['パルスの一行', 'pulse は、オンの予約、位置を進める、オフの予約、の3つ。', [['ttl.py', R + 'artiq/coredevice/ttl.py']]],
  ['マスターと専用のプロセス', 'マスターを使う場合。artiq_run で直接動かすときは、どちらも使わない。', [['worker.py', R + 'artiq/master/worker.py'], ['artiq_run.py', R + 'artiq/frontend/artiq_run.py']]],
  ['二つのCPU', 'Kasli などの、このリポジトリのファームウェアで確認。Zynq を使う機種(Kasli-SoC など)は別のリポジトリなので、確かめていない。', [['kernel_cpu.py', R + 'artiq/gateware/amp/kernel_cpu.py'], ['session.rs', R + 'artiq/firmware/runtime/session.rs']]],
  ['1ナノ秒の単位', '標準の設定(125MHz の時計と、8倍の速さの出力回路)の場合。基板の LED のように、この回路を使わない出力もある。', [['ttl_serdes_generic.py', R + 'artiq/gateware/rtio/phy/ttl_serdes_generic.py']]],
  ['待ち行列と、時刻の照合', '標準は8本で、すべての出力が共同で使う。予約の時刻と時計が一致した瞬間に取り出す。', [['lane_distributor.py', R + 'artiq/gateware/rtio/sed/lane_distributor.py'], ['gates.py', R + 'artiq/gateware/rtio/sed/gates.py']]],
  ['間に合わない予約', '回路が予約を捨て、CPU の側で RTIOUnderflow になる。実際は、過ぎる少し手前でも間に合わない扱いになる。プログラムが受け止めなければ、実験はそこで止まる。', [['core.py(回路)', R + 'artiq/gateware/rtio/core.py'], ['rtio.rs', R + 'artiq/firmware/ksupport/rtio.rs']]],
  ['待ったあとの進め直し', 'break_realtime は、書き込む位置を「現在 + 125,000」まで進める。すでにそれより先なら、何もしない。', [['core.py', R + 'artiq/coredevice/core.py']]],
  ['省いたもの', '入力、DMA、複数の装置をつなぐ DRTIO。DRTIO では、信号を出す回路が別の装置にあることもある。', []],
  ['形・大きさ・速さ', '模式。時計の進む速さは、見やすく変えてある。「CPUが速い・遅い」の図の書いた時刻と、待つ場面の時刻は、例。', []],
];
