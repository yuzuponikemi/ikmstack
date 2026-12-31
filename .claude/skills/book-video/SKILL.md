---
name: book-video
description: Turn a chapter of a (translated) technical book into a ~20-minute Japanese explainer video in the "Zundamon x Shikoku Metan" style — two-character dialogue voiced by local VOICEVOX, lip-synced character art, subtitles, a board whose diagrams appear on cue, expressions, sound effects and music, rendered with Remotion. Pipeline from E093 — chapter units → dialogue script (Opus) → fact check → reading check (kana) → voice → board diagrams + direction (Opus) → fact check → one-command render → visual inspection of every diagram. Takes book-translate output directly. Also makes all-3D 8-10 minute videos for the chapters of a course-build course and puts them on the chapter pages with scene buttons. For the requester's own viewing unless the source licence allows more. Use when "この章を動画にして", "ずんだもんの解説動画にして", "本を耳で/動画で消化したい", "第N章の動画を作って", "ポッドキャストにして", "turn this book chapter into a video", "Zundamon explainer", "コースの各章に動画を付けて", "add a video to each course chapter".
---

# book-video — 本の章を、ずんだもん×四国めたんの解説動画にする

E093(SWE book)で作った手順。書く担当と照合する担当を分け、機械で見られることは機械で検査する。
**照合は省かない**: 形式の検査を通った図にも、本の主張に ✕ を付けて逆の意味に読めるものがあった。

`S=<このスキル>/scripts`、`BR=<このスキル>/briefs`、`<W>`=作業フォルダ(git 管理外。訳文と動画が入る)。

## 0. 始める前に

1. **ライセンス**: 原著が改変物の共有を許さない(CC BY-NC-ND、通常の市販書)なら、動画は依頼者が自分で見るだけ。公開・共有フォルダに置かない。
   音声は公開時に `VOICEVOX:ずんだもん` `VOICEVOX:四国めたん` の表記が要る(動画の右上に入る)。キャラクターは[公式ガイドライン](https://zunko.jp/guideline.html)に従う。
2. **必要なもの**: VOICEVOX(起動しておく)、node 18+、uv、ffmpeg。立ち絵の PSD は依頼者に取ってもらう(配布ページに同意ボタンがあるので代わりに押さない):
   坂本アヒル氏の[ずんだもん](https://tachie.net/w/42HbZ2d4sf)・[四国めたん](https://tachie.net/w/4R0KurbGBy)。無くても仮の絵で作れる。
3. `<W>/book.json` を書く(例 `assets/book.example.json`)。`python3 $S/chapter.py setup --work <W>` で動画の土台・効果音・BGM・立ち絵ができる。
4. **費用を伝える**: 1章(約20分の動画)で約50〜60万トークン(エージェント5体)、機械の処理が約10分(M3 Max)、動画は約180MB。原図のある論文は、図を1枚ずつ見て直すので約85万トークン。

## 1. 章ごとの手順(`<ch>` は `ch09` など。データは `<W>/chapters/<ch>/`)

| 段 | 担当 | すること |
|---|---|---|
| 1 準備 | 機械 | `chapter.py prep <ch>` → `units.txt` `glossary.json` |
| 2 台本 | エージェント(Opus) | `BR/script.md` → `script.json` |
| 3 台本の照合 | 別のエージェント(Opus) | `BR/check_script.md` → `check_script.jsonl` → `apply_fixes.py script` |
| 4 読み | 機械 → エージェント | `chapter.py script <ch>` → `BR/check_readings.md` → `apply_fixes.py yomi` |
| 5 音声 | 機械 | `chapter.py voice <ch>`(約3分) |
| 6 図と演出 | エージェント(Opus) | `BR/board.md` → `visuals.json` `direction.json` |
| 7 図の照合 | 別のエージェント(Opus) | `BR/check_board.md` → `check_visuals.jsonl` → `apply_fixes.py visuals` |
| (3D) | 自分 | 3Dの場面があれば §1「3Dの場面を入れるとき」 |
| 8 書き出し | 機械 | `chapter.py build <ch>`(約7分。バックグラウンドで) |
| 9 目視 | 自分 | `sheet_*.jpg` を全部見る(§2) |

エージェントへの依頼文には、指示書のパス、入力と出力の絶対パス、検査のコマンド、「自分用の私的な翻案で、公開しない」を書く。検査のコマンド:

- 台本: `python3 $S/chapter.py script <ch> --work <W>`(形式の検査と、読みの書き出し)
- 読みの登録: 本全体で効かせたい語は `<W>/readings.json`(手で書く)、章の担当が挙げた語は章の `spoken_add.json`。`chapter.py` が両方を合わせて章の `readings.json` を作る。
- 読み: `apply_fixes.py yomi` を写しに当ててから、`python3 $S/readings.py <写し> <出力> --readings <章>/readings.json`
- 図: `python3 $S/check_board.py timing.json visuals.json direction.json`

指摘を当てる: `python3 $S/apply_fixes.py {script|yomi|visuals} <対象の JSON> <指摘の JSONL>`。**当てる前に指摘を読み**、原文と合わないものは外す。図の照合で台詞の誤りが見つかったら、台本を直し、その行の読みを確かめて音声から作り直す(行が増減しなければ、図と演出はそのまま使える。行を足したら `python3 $S/shift_lines.py 前の台本 新しい台本 visuals.json direction.json` で番号をずらし、足した行の図だけ作る)。
台本を直したら、もう一度 `chapter.py script` を通す(行がずれるので、読みの点検は台本の直しがすべて済んでから)。

複数の章を続けて作るときは、段2〜4と段6〜7を章どうしで並行し、**音声と書き出しは、章をまたいでも1つずつ回す**(重ねると、それぞれ2〜3倍かかり、メモリが足りなくなると全部止められる)。
書き出しは `chapter.py all <ch> <ch> …` をバックグラウンドで1本だけ動かす。古い所だけを章ごとに clips → build → web と進め、止まっても同じ命令で続きから回る。
同じ PC で別の書き出しが動いていれば始まらない。止められた後に子プロセス(node・ffmpeg)が残っていれば、番号を出して止まる。**中身を確かめ、自分のものだけを止める**(ほかのセッションの書き出しかもしれない)。
書き出しの途中で、その道具や場面のファイルを直さない。メモリの少ない PC では `book.json` に `"concurrency": 4` を書く。

### 図のある材料(論文など)

- `book.json` の `source` に `<章>.src.jsonl` が無く、読むページ `<章>.html` と `images/` があれば、`prep` はページから本文と原図を取り出す(公開した読むページを Artifact の read で取り寄せて置けばよい。`g-n` などの読解ガイドも、区別を付けて入る)。
- 補足資料が別のページなら、`book.json` の `"append": {"ch02": ["sm02"]}` で同じ章の材料に足す(ID は `s-p001`、図は `sfig1`)。
- 台本・図・照合のどの依頼文にも、指示書として `BR/figures.md` を足す。原図は部品 `figure` で出し、`chapter.py figs <ch>` の静止画で囲みと札の位置を確かめてから書き出す。
- **土台編**(分野のしくみそのものを教える回): 無料で翻案できる教材(CC BY など。題名だけで決めず、手に入れた版の利用条件を読む)を `units.txt` に要旨で入れ、教材に無い所は `(general)`、自分で計算した数字は `(calc)` と種類を分ける。照合の依頼文には「一般知識が正しいかを専門家として確かめる」と書く(E093 では、台本と3Dのそれぞれで、もっともらしい誤りが4〜5件ずつ見つかった)。例え・絵・約束(矢印の向きなど)は1つに決めて最後まで使う。計算機実験で「増やすほど悪くなる」などの傾向を言うときは、**数え方(1回あたりか、全体か)と条件を変えても向きが変わらないか**を先に計算する(E093 では、誤り率1%の例が、くり返しの回数をそろえると逆の傾向になった)。続きの回を作るときは、前の回の `lines.txt` を照合の担当に渡し、約束と食い違わないかも見せる。
- **予習編**: 同じ分野の論文を何本も扱うときは、前提(しくみ・用語・各者の違い)を別の1本にまとめ、論文の動画にはその論文の問いに要る話だけを入れる。調べた事実を `[r001] (fact) …(出典)` の形で `units.txt` に書けば、同じ手順で作れる(字数は `book.json` の `chars_by` で章ごとに変える)。
- **自作のシミュレーション**は、記録を章の `sims/` に置いて動かす。原子の動きは部品 `sim`(時刻つきの出来事の JSON)、グラフは部品 `plot`(線の座標の JSON。形は `types.ts` の `PlotData`)。論文にある曲線を計算し直すときは、先に論文の図と山の高さを突き合わせる。模型の数字は、測定のように言わない。
- 論文の図は著者・出版社のもの。arXiv の既定のライセンスは転載を許さないので、動画は自分用にとどめる。

### 3Dの場面を入れるとき

装置や動きが要点の章では、板書の一部を全画面の3D(部品 `clip3d`)に替える。決まりは `BR/clips3d.md`。3Dの形そのものは `/device-video` の部品(`kit.js`)で作る。

1. **先に「3Dで見せられるもの」の一覧を作る**(形・できる動き・もとの資料・推定の範囲)。既にある3Dモデル(過去の `/device-video` など)を探し、写して使う。無ければ、台本の前に大まかな形を作る。
2. `book.json` に `"viz3d": "<3Dのフォルダ>"`(記録層に実験があれば `experiments/<ID>/viz3d`)を書き、`chapter.py clips <ch> --shots`。フォルダが無ければ雛形(X線管の例題)を置く。
3. 段2の依頼文に、一覧と `BR/clips3d.md` を足す。前の版の動画があるなら、3Dにする所だけ台本を直し、`shift_lines.py` で図の番号をずらす。
4. 音声ができたら `visuals.json` に `clip3d` を書き、`stage.js`(形)と `director.js`(場面)を作る。`chapter.py clips <ch> --shots [--only 場面]` で1.2秒おきの静止画 `clips_check/<場面>.jpg` と、名札の検査(重なり・2人との重なり・画面の外)、照合用の `clips.txt` ができる。**全部の一覧を見る**。名札の指す相手が合っているかは検査では分からない。
5. 別のエージェントに照合させ(`BR/clips3d.md`「照合」)、直してから `chapter.py clips <ch>` で書き出す(12場面・約4分30秒ぶんで、M3 Max で約2分半)。そのあと段8(3Dを含む23分の動画で約13分)。台詞や音声を直したら3Dも書き出し直す(時刻がずれたままだと `build` が止まる)。

### 学習コースの章の動画

`/course-build` の章を、全編3Dの 8〜10分の動画にして、章のページの先頭に載せる(量子計算のコースの10章で作った手順)。板書は使わない。

1. 作業フォルダは、コースの `video/`。`book.json` に `"viz3d": "viz3d"`、`"chars": "2700-3500"`、`"crf": 20`、`"web": {"dir": "../media", "mb": 15}`、`title` にコースの名前。`setup` の後、`assets/course_example/` を1章分の `chapters/ex01/`(と `viz3d/ch/ex01.js`)に写して、最後まで通るかを先に見る。
2. **1章だけ先に作り、依頼者に見てもらう。** そのあと残りの章を、章ごとの担当で並行して書く。依頼文には `BR/course.md`、全章共通の約束(記号・向き・色)、手本の章を書く。
3. 段2〜4: `script.txt`・`units.txt`・`scenes.md` → `chapter.py script <章>` → 別の担当が照合。直すのは `script.json` でなく `script.txt`(照合の指摘も手で当てる。`apply_fixes.py` は使わない)。
4. `chapter.py voice <章>` → `cues.py` と `viz3d/ch/<章>.js` → `chapter.py clips <章> --shots` → 別の担当が画面と台詞を照合。字が2人に隠れそうなら `check_corners.py … --over` で重ねて見る。
5. `chapter.py all <章> …`(8〜10分の1章で、RTX 3070 の PC では 40〜45分)→ `sheet_01.jpg` を見る。
6. `<章>/page.json`(場面ごとの言葉と、本文の見出しの id。例は `assets/course_example/`)を書き、`chapter.py page <章>`。ページを開き、ボタンを全部押して確かめてから公開する。

費やす手間の目安: 10章のコースで、画面の照合の「必ず直す」が1章あたり2〜10件あった。照合を省かない。
公開ページに載せる動画は、1本を分けずに1ファイルにする(分けると、再生バーに1本分の長さしか出ず、短い動画に見える)。

## 2. 目視の点検(段9)

`sheet_*.jpg` は、各図が出そろった最後のコマ(1枚に12個、番号順)。次を見る:

- 文字のはみ出し、最後の1〜2字だけの折り返し、小さすぎる字
- 原図の囲みと日本語の札が、目当ての所に合っているか(`figs_check/` か `shots/` を大きいまま見る)
- 印(○✕△)と文の組み合わせが、逆の意味に読めないか
- 図の間で話がつながり、音なしで追えるか

人物・字幕・テロップは `shots/*.jpg` を数枚見る。3Dの場面は `shots/` の大きい画像で、2人・字幕と名札の重なりと、前後の板書への切り替わりを見る。直したら `chapter.py build` をやり直す。
**音は聴けない**ので、読みは段4の仮名で確かめ、聴き心地は依頼者に尋ねる。

## 3. 渡す

`book.json` の `deliver` に動画が置かれる。リンクと、省いた主な論点(段2の報告)、照合で直した件数を伝える。

## 続けて良くする

- 依頼文の最後に「指示書で分かりにくかった点・矛盾していた点を挙げる」と必ず書く。挙がった点は、**その章のうちに**指示書か検査へ入れる(E093 では、この報告と目視で見つけた穴を直しながら3章を作り、台本の照合の指摘が 11 → 9 → 3 件に減った)。
- 指示書だけにある決まりは守られたか分からない。機械で見られるものは検査に入れ、数字は指示書と揃える。検査を変えたら `tests/` を回す(例題が新しい検査に通るかも見る)。
- 目で確かめながら図を直すときは、全体を書き出さず `chapter.py figs <ch> --only 番号` を使う(1枚約3秒)。
- 章の要点を描く部品が無いと報告されたら、代用で済ませず部品を足す。

## 部品を足すとき

図の種類は `video/src/Visuals.tsx` と `types.ts`、検査の `check_board.py`(`KEYS` `LIMIT`)、`BR/board.md` の表の4か所を揃える。表情は `export_chars.py` の `CONF`、`check_board.py` の `FACES`、`BR/board.md`。
