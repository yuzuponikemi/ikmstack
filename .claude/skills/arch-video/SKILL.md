---
name: arch-video
description: Build a 3D explainer of a software architecture — follow ONE command, request or line of code from its entrance to its effect through the layers, machines, queues and gates of a real codebase, as a narrated 2-3 minute video plus a private web page where the same model can be rotated scene by scene, with every claim tied to file:line at a fixed commit. Reuses the device-video starter (renderer, voice, checks) and adds parts for layers, blocks, gates and moving tokens, a worked example (ARTIQ), and a source-code fact-check before the voice is recorded. Use when someone wants to SEE how a program, system or repo works ("このソフトのアーキテクチャを動画で解説して", "コードの流れを動画にして", "この repo のしくみを3Dで見たい", "処理の流れを動画で見たい", "アーキテクチャ解説動画", "explain this codebase as a video"). NOT for physical machines (device-video), NOT for a book chapter or paper (book-video), NOT for a study course (course-build).
---

# arch-video — ソフトウェアの構成を、動画と回せる3Dで解説する

土台は `/device-video`。書き出し・音声・検査・ページ・渡し方はそちらの SKILL.md のとおり。ここに書くのは、ソフトウェアで変わるところだけ。**先に device-video の SKILL.md と `references/craft.md` を読む。**

## 0. 始める

```bash
S=<スキルの置き場所>; cp -R $S/device-video/starter <V> && cp -R $S/arch-video/starter/. <V>/ && cd <V> && npm i
```

重ねると、例題が ARTIQ(`ttl0.pulse(2*us)` が信号になるまで)に変わる。そのまま `check` が通る。
`arch.js` は共通の部品。題材ごとに書くのは `narration.json` `viz.json` `stage.js` `director.js` `page.js` `EVIDENCE.md` と、`index.html` の見出し。

## 1. 筋書き

- **主役は1つ。** 1つの命令・要求・行を、入口から結果まで追う。全部の部品は紹介しない。省いたものはページの表に書く。
- **問いから始める。** 「なぜ、こんなに〜なのか」「裏で何が起きているのか」。最後の1文で答える(その設計の芯)。
- **失敗する場面を1つ入れる。** 正常な流れだけでは、関門や待ち行列がある理由が伝わらない。起きていない失敗には、画面に「もしもの例」と出す。
- 長さは2分〜2分半、18〜20文、8〜10章。

## 2. 見せ方

装置と違い、形に正解が無い。**軸と色に意味を持たせる**と、立体にする理由ができる。

- 場面ごとに、左右・上下・奥行きが何を表すかを決め、`stage.js` の先頭に書く。意味の無い軸は、画面右上の断り(`note`)かページの表でそう言う。
  - 場所の場面: 左右=機械や、命令が進む場所。上下=層。
  - 時間の場面: 左右=時刻。順番・待ち・締め切り・競合が要点なら、これを1つ作る。「現在」を動く板にすると、間に合う/間に合わないが一目で分かる。
- 色の役割は5つまで(命令、通信、通過、停止、時刻など)。
- 語っている層だけ明るくし、ほかは `A.shade` で暗くする。
- 命令は、文字の入った箱を動かす。翻訳や変換で中身が変わるときは、箱の名前と色を変える。
- 変わる数字(時刻、番号、余裕)は、説明板で動かして見せる。

## 3. 手順(device-video の段と違うところ)

| 段 | すること |
|---|---|
| 1 資料 | 対象の commit を固定し、**コードを読んで**台詞の1つずつに `ファイル:行` を付ける(`EVIDENCE.md`)。README や二次資料だけで書かない |
| 2 台本 | `EVIDENCE.md` に**成り立つ条件**の列を作り、条件つきの文は台詞かページの表に条件を入れる |
| 2.5 照合 | **音声を作る前に**、独立したエージェント1つに、台本と画面の文をコードと突き合わせてもらう(§4) |
| 3 音声 | この PC に VOICEVOX が無ければ、`node draft_timing.mjs` の仮の時刻で段4〜6を先に進め、音声はある PC のセッションに頼む。届いた `timing.json` に替えたら check と一覧をやり直す |
| 4〜9 | device-video と同じ。ページの表の見出しは「それぞれの根拠」。リンクは固定した commit へ張る |

## 4. 照合

これまでの2作で、はっきりした誤りは0件、直しが要ったのは**ほぼすべて「どこで・いつ成り立つか」の言い落とし**だった。照合役には次を渡す。

- 台本の場所、対象のコードの場所と commit。自分の `EVIDENCE.md` は渡さない(根拠は自分で探してもらう)。
- 分類: (1) 誤り (2) 条件の言い落とし (3) 問題なし。(1)(2) には直した文案を付けてもらう。
- とくに見るもの: 別の使い方や別の機種でも成り立つか / 自動か、人が書く・実行する必要があるか / 何を止めて、何は止めないか / 数や既定値は設定で変わるか。

直した文は、説明板と名札にも同じ直しが要るかを見る。

## 5. 目視で足すこと

- 台の前の札や説明板が、動く箱・待ち行列・目盛りを隠していないか(`check` は3Dの物どうしの重なりを見ない)
- 目盛りの数字が、720p とスマホの幅で読めるか
- 引きの場面で、横長の構成が小さくなりすぎていないか(札を台の下に出し、上から見下ろすと大きく取れる)
- もしもの例から通常の流れに戻ったとき、前の場面の状態が残っていないか

## 6. 渡すとき

- 他者のソフトを扱ったら、公式のものではないことを最後の画面とページに書く。ロゴは使わない。
- 非公開のコードは、台本・画面・リンクに入れてよいかを依頼者に確かめてから公開の操作をする。
- 報告には、根拠の commit、照合で直した件数、模式や例にした部分、音を聴いていないことを書く。

## 部品を足すとき

2つ以上の題材で使った部品だけを `arch.js` に入れる。例題を差し替えたら、`check` → `sheet` → `check_page.mjs` を通す。
