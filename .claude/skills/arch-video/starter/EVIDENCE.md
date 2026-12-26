# 根拠の表 — 語りと画面の主張 ↔ コード(ARTIQ)

対象: M-Labs/artiq `1001a35d4`(2026-06-29、開発中の版)。`rtio.rst` などは `doc/manual/`。独立したエージェントが照合し、誤り0件、条件の言い落とし2件(c1・i2)を音声づくりの前に直した。

| 台詞 | 主張 | 根拠 | 成り立つ条件 |
|---|---|---|---|
| a1 | pulse = オン、位置を進める、オフ | `artiq/coredevice/ttl.py:81-88` | |
| a2 | 1ナノ秒の単位 | `rtio.rst:56`、`artiq/gateware/rtio/phy/ttl_serdes_generic.py:18-43` | 125MHz × 8倍の標準設定、SERDES を使う出力 |
| b1–b2 | 三つの場所、コアデバイス | `rtio.rst:12-18` | DRTIO では回路が別の装置にもある |
| c1 | 順番決めと、1回の実行に1プロセス | `artiq/master/scheduler.py:63`、`artiq/master/worker.py:89-93` | マスターを使うとき。`artiq_run` は使わない |
| c2 | @kernel の部分をパソコンで翻訳 | `artiq/coredevice/core.py:275-279` | |
| d1 | 通信用とカーネル用のCPU | `artiq/firmware/runtime/session.rs:384-396`、`kernel.rs:9-31`、`artiq/gateware/amp/kernel_cpu.py` | Kasli 系で確認。Zynq 系は未確認 |
| e1 | CPUは予約を渡すだけ | `rtio.rst:18`、`artiq/firmware/ksupport/rtio.rs:80-90` | |
| f1–f3 | 時間の軸、7000 と 9000、待たない | `rtio.rst:33-58`、`core.py:350-351` | 2000 = 2マイクロ秒は、1単位 = 1ナノ秒のとき |
| g1 | 時刻が一致すると出る | `artiq/gateware/rtio/sed/gates.py:38` | |
| g2 | CPUの速さによらない | `rtio.rst:58`、`getting_started_core.rst:102-106` | 間に合っているかぎり |
| h1–h2 | 遅れた予約は捨てて例外 | `artiq/gateware/rtio/sed/lane_distributor.py:132-143`、`ksupport/rtio.rs:68-71` | 実際は少し手前(粗い時計で約12)でも間に合わない |
| i1 | 問い合わせの間も時計は進む | `artiq/firmware/ksupport/lib.rs:174-182`、`getting_started_core.rst:73` | 返事を待つ呼び出し |
| i2 | 進め直す一行を書く | `core.py:393-401`(break_realtime) | 余裕が残っていれば不要 |
| j1 | 分担が芯 | `getting_started_core.rst:104-106` をもとにした作り手のまとめ | |

模式・例: 形、大きさ、時計の進む速さ、「CPUが速い・遅い」の書いた時刻、待つ場面の時刻。
