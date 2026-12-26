---
name: device-video
description: Build a 3D explainer for a machine, instrument or mechanism — a Three.js model you can cut open, a narrated 1-5 minute video in the style of a corporate explainer (single narrator via local VOICEVOX, subtitles, callouts, camera moves), and a private web page where the same model can be rotated scene by scene, with a table of what comes from sources and what is guessed. Copies a tested starter (shared kit, renderer, checks, worked example) so only the shape, the direction and the script are written per device. Use when someone wants to SEE how a device works ("この装置を3Dモデルにして", "3Dの解説動画を作って", "企業の解説動画みたいにして", "装置のイメージがつかない", "しくみを動画で見たい", "回して見られるようにして", "3D explainer of this machine"). NOT for turning a book chapter or paper into a two-character dialogue video (that is book-video), NOT for a study course (course-build).
---

# device-video — 装置の3D解説(動画と、回して見られるページ)

同じ3Dモデルから、ナレーション付きの動画と、場面を選んで回せるページを作る。
見た目をすべて時刻 t の関数にしてあるので、動画は1コマずつ描いて書き出せ、ページも同じ絵になる。

`K=<このスキル>/starter`(そのまま動く例題:X線管)、`<V>`=作る場所。

## 0. 始める前に

1. **置き場所**: 記録層に実験があれば `experiments/<ID>/viz3d/`。無ければ依頼者の作業フォルダ。スキルの中では作らない。
2. **必要なもの**: Chrome、node 18+、uv、ffmpeg、VOICEVOX(アプリ付属のエンジンを自分で起動してよい。終わったら自分が起動した分だけ止める)。Three.js と書体はネットから読む。
3. `cp -R $K <V> && cd <V> && npm i`。`viz.json` の `name`(動画のファイル名)と声を決める。
4. 声の利用規約を確かめ、表記(`VOICEVOX:<名前>`)を最後の画面とページの下に入れる。

## 1. 手順

| 段 | すること | 確かめること |
|---|---|---|
| 1 資料 | 装置の寸法・並び・動き・数字を集め、**資料どおり / ほかの装置の例 / 推定**に分けた表を先に作る | 数字の1つずつに出典があるか。計算できるものは計算し直す |
| 2 台本 | `narration.json`。1文=1行 `[番号, 字幕, 読み(字幕と違うときだけ)]`。番号の頭文字が章 | 段1の表に無いことを言っていないか |
| 3 音声 | `uv run make_audio.py --kana` で読みを確かめ、誤読は `viz.json` の `fix` で直す → `uv run make_audio.py` | 社名・人名・単位・漢数字の仮名を全部読む |
| 4 形 | `stage.js`。部品は `kit.js` のものを使う。見た目は標準(暗い背景・写実寄り)か図鑑イラスト風(`ink.js`)を選ぶ | `render.mjs shots` を大きいまま見る |
| 5 演出 | `director.js`。場面・カメラ・状態・名札・説明板・出典 | `render.mjs check` が通る |
| 6 目視 | `render.mjs sheet 3` の一覧を**全部**見る(§3) | 直したら check と sheet をやり直す |
| 7 書き出し | `render.mjs video 30` → `render.mjs web` | 長さ・音量・画質。`web` は28MBに収まるまで圧縮を強める(Artifact とチャットの上限のため)。直したあとの版を見直す |
| 8 ページ | `index.html` の見出しと説明、`page.js` の場面と出典の表、`poster.jpg` | `check_page.mjs` と、出てきた画像を全部見る |
| 9 渡す | Artifact にする(§4) | |

音声を先に作るのは、映像を声の長さに合わせるため。`director.js` の時刻は秒で直接書かず、`s0('b1') + 2` のように台詞から数える。台本を直しても映像がずれない。

3分の動画で、台本は25文ほど、章は8〜10。書き出しは M3 Max で3分の動画に約2分〜2分半。

## 2. 中身の決まり

- **再現でないものを、再現に見せない。** 実機の図面が無ければ、もとにした装置の名前を台本の前半で言い、画面の右上に場面ごとの断り(`note`)を出し続け、最後の画面とページの表でも書く。
- 目に見えないもの(電子、電波、光、磁場)は色を付けて描き、色の意味を画面で言う。速さや大きさを変えたら「変えてある」と書く。
- ほかの装置の値や構成は「例」と書く。公表されていないことは「公表されていない」と書き、推測で埋めない。
- 非公開の資料(求人票、社内資料、契約書など)の内容は、台本にもモデルにも入れない。
- 実在の会社の宣伝物に見えるもの(ロゴ、その会社を名乗る語り)は作らない。説明する側の言葉で書く。
- 台本は話し言葉で、1文に1つのこと。大きさは身近なものと比べる。最初の10秒で、何のための装置かを言う。
- 見せ場は依頼者の関心に合わせる(制御の仕事に関心があるなら、制御と保護に章を割く)。

## 3. 目視で見ること

`check` が見るのは、文字の重なり・はみ出し、名札の指す場所が画面の外にあること、描き直すと絵が変わることだけ。次は目で見る。

- 装置の全体が一度は画面に収まり、人や手など大きさの比較があるか
- 名札の線が、指すべき部品に本当に当たっているか(3Dの奥行きのずれは一覧では気づきにくい)
- 光が白く飛んでいないか。逆に、主役(電波・ビーム)が弱くて見えないところはないか
- 説明板・字幕が、見せたい部品を隠していないか
- 語りより先に、結果の表示が出ていないか(起きる前に「検知」と出るなど)
- 切り替えの直前直後に、前の場面の物や人が映り込んでいないか
- スマホの幅(390)で、名札どうしが重なっていないか(ページの名札は `check` の対象外)

よくあるつまずきと直し方は `references/craft.md`。形を作り始める前に読む。

## 4. 渡す

- Artifact の guide(`pages`)を読んでから、`index.html` `kit.js` `ink.js`(使ったとき) `stage.js` `director.js` `page.js` `timing.json` `poster.jpg` と、`_generated/<name>_web.mp4` を **`video.mp4` の名前で**送る。作った直後は本人だけが見られる。
- 動画はチャットにも送る。1080p が送れる大きさを超えたら720p を送り、1080p の場所を伝える。
- 報告には、リンク、どこまでが資料でどこからが推定か、出典、**音は聴いていない(仮名で確かめただけ)**ことを書く。
- 記録層に置いたら、`_generated/` と `node_modules/` 以外をコミットし、`README.md`(もとにした資料、推定の範囲、作り直しのコマンド)を付ける。動画は git に入れない。

## 対談の解説動画に差し込むとき

2人の対談の解説動画の中で3Dを見せるなら、語りと字幕は `/book-video` に任せ、ここでは形(`stage.js`)だけを作る。場面の演出と書き出しは book-video の `clips3d/` を使う(同じ `kit.js` で動く)。

## 続けて良くする

- 装置をまたいで使える部品ができたら、`starter/kit.js` に足す。1つの装置でしか使わないものは入れない。
- `kit.js` や `render.*` を直したら、例題を写して `check` → `sheet` → `video` → `web` → `check_page.mjs` を、標準とイラスト風の両方で通す。`check` を直したら、わざと壊した例題が落ちることも確かめる。
