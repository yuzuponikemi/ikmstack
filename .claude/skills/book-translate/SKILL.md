---
name: book-translate
description: Translate a whole English technical book into readable Japanese for the requester's own reading, and build a book-like reading site (figures, tables, notes, footnotes, original-text toggle, display settings, docs-style sidebar with every chapter's headings). Pipeline from E091 — segment chapter HTML into units with stable ids → per-chapter prep (summary, style, term candidates) → one book glossary → ~4,500-word assignments → draft (Sonnet) → one revision (Opus, keeping hedges/modality/comparisons) → diff-aware source check (Opus) → mechanical integration (first mentions, checks) → site. Use when "この本を和訳して", "技術書を全文翻訳", "英語の本を日本語で読みたい", "書籍翻訳パイプライン", "translate this book into Japanese", "book translation".
---

# book-translate — 英語の技術書を全文和訳して読む用ページにする

E091(SWE book 全28ページ、約20万語)で作った手順。2冊目は PDF しか無い教科書(Lee & Seshia、約14万語)で、PDF 変換を足した。**訳文は依頼者の自分専用**で、git・共有 Drive・公開の場に置かない。

設計の根拠: 一度に訳しすぎると訳抜けが増える → 約4,500語ずつに割る。推敲は読みやすさを上げるが、意味の誤りを入れることがある → 推敲は1回にし、推敲前後の差分を原文と照らす役を別に置く。並列に訳すと章の中の初出を各担当が判断できない → 統合段でスクリプトが揃える。
(根拠の記録: ikmnote `experiments/E091_book-translation-pipeline/` の R001〜R004)

## 0. 始める前に(依頼者と決める)

1. **ライセンスを確かめる。** 自分専用の翻案が許されるか(例: CC BY-NC-ND は私的な翻案は可、共有・公開は不可)。
   公式の日本語版があれば伝える(買う方が早いことがある)。
2. **作業ディレクトリ `<W>`** を決める。訳文が入るので、git 管理外の場所にする(実験の `data/` など、.gitignore 済みの場所)。
3. **入力の形**を確かめる。`segment.py` は HTMLBook(`data-type="chapter"`・`sect1`… の O'Reilly Web 版)を読む。
   - **LaTeX で組んだ PDF しか無い**(大学の教科書の無料公開版など)なら `scripts/pdf2htmlbook.py`(要 `pip install pymupdf`)で
     章ごとの HTML と画像にする。`--toc` で PDF のしおりを見て、章のページ範囲 `plan.json` を書いてから
     `python -I -X utf8 $S/pdf2htmlbook.py book.pdf data/src --plan plan.json`。
     図と別行立ての数式は**切り抜き画像**(訳さない。本文の文字と同じ大きさで表示)、本文中の数式は `` `…` ``(そのまま残す)になる。
     変換後に、PDF の「Figure N.M:」の数と `<figcaption>` の数を章ごとに突き合わせ、数章を英語のまま描画して目視する(下の §4 と同じ関門)。
     フォント名(本文・数式・図中の文字)と囲みの塗り色は本ごとに違うので、冒頭の定数を本に合わせる。
   - **章ごとの Markdown**(GitHub で書かれた本。例: FreeRTOS/FreeRTOS-Kernel-Book)なら `scripts/md2htmlbook.py`(要 pandoc: `pypandoc_binary`)で
     `python -I -X utf8 $S/md2htmlbook.py <repo> data/src ch01=ch01.md ch02=ch02.md …`。図・コード・表の直後の
     「***Figure N.M*** *説明*」を説明文として付け、引用を注記の囲みに、脚注を HTMLBook の形にする。画像は `data/src/images/` に手で写す。
     変換後に、原文の「Figure/Listing/Table N.M」と説明文の数を章ごとに突き合わせる。
     章をまたぐリンク(`ch02.md#25-…`)は `book.json` の `links.paths` に `{"ch02": "ch02.md"}` と書けばページ内に向く。
   - **LaTeX の原稿**(章ごとの `\input` ファイル。例: KastnerRG/pp4fpgas)なら `scripts/latex2htmlbook.py`(要 pandoc と `pymupdf`。TeX は不要)で
     `python -I -X utf8 $S/latex2htmlbook.py <repo> data/src --chapters pr01=preface ch01=intro … --unnumbered pr01 --bib all.bib --glossary glossary.tex --macros macros.json`。
     LaTeX の代わりに、節・図・表・式の番号を振り、`\ref` を番号のリンクにする。コードは `\lstinputlisting` のファイルから入れる。
     数式は TeX のまま残し(文中は `` `$…$` ``、別行立ては `$$…$$` の単位)、ページでは `texmath.py` が MathML にする(要 `pip install latex2mathml`。読めない式はコードのまま)。
     本独自のマクロ(`\VHLS` など)は `macros.json` に書く。変換後に、原稿の `\caption` と説明文の数、囲み(aside・exercise)の数を章ごとに突き合わせる。
     付録(`\appendix` の後の章)は `--appendix appa appb …` で A・B… の番号になる。
     TeX で組める原稿なら、`tectonic`(1ファイルの実行ファイル)で本全体を組み、`book.aux` のラベルの番号と `data/src/labels.json` を突き合わせる。
     `\import{…}{x.pdf_tex}`(PDF に LaTeX の文字を重ねる図)や TikZ の図は、図だけを `standalone` で組んで PNG にしてから渡す(例: E091 の `scripts/robots/prep.py`)。
     pandoc が読むテキストは `data/src/_tex/` に残る(変換が落ちたときに見る)。
   - **論文**(arXiv の LaTeX 原稿。REVTeX で確認)なら、何本かを1冊にまとめられる(1本=1章、補足資料は `sm02` のような別ページ)。
     原稿は `https://arxiv.org/e-print/<id>`、版とライセンスは abs のページで確かめる(標準の nonexclusive-distrib は著者の著作権のまま。自分専用に限る)。
     `papers.json` に `[{"page","tex","bbl"(原稿の外にあるとき。`.bib` も可),"source"}]` を書いて
     `python -I -X utf8 $S/paper2chapter.py papers.json raw/tex` →
     `python -I -X utf8 $S/latex2htmlbook.py raw/tex data/src --paper --supplement sm02=ch02 --chapters ch01 ch02 sm02 … --unnumbered sm02`。
     題・著者・要旨、siunitx/physics/braket の命令、`thebibliography` を処理し、節 I/A・付録 A・式 (A1)/(S1) の番号を付ける。文献番号は小窓で開き、文献の一覧は訳さない。
     `book.style.json` に、番号・文献リンク・数値と不確かさを変えない規則と、確度の言い方を保つ規則を足す(例: E091 の R009)。
     変換後に、原稿の4文字以上の単語の数を分割後の単位と突き合わせ(本文の抜け)、リンクの行き先が同じ論文の中かを確かめる(ラベル名は論文どうしで重なる)。
     図は説明文の数だけでなく、**画像の枚数**も原稿の `\includegraphics` と突き合わせる(1つの図に2枚あることがある)。
     SVG の図がある原稿は、変換後に `python -X utf8 $S/svg_fit.py data/src/images --pdf <原稿の図の PDF>` を回す(用紙からはみ出た図の端がブラウザで切れるため)。変換し直したら、もう一度回す。
     **図の文字を本文の大きさに揃える**: 図の PDF があるなら `python -X utf8 $S/fig_scale.py <図の PDF のフォルダ>` を回す(`data/fig_em.json`)。
     図の幅が、行の幅でなく本文の文字サイズで決まるようになる。`LOOK` と出た図(文字が線や画像)は、図の幅÷文字の大きさを目で測って
     `data/fig_em.manual.json` に書き、もう一度回す。値の無い図は今までどおり本文の幅いっぱいになる。SVG の図は未対応。
   - ほかの形式なら、同じ JSONL(下記)を出す変換を先に書く。
   - **どの形式でも、分割の後・訳す前に `check_units.py` を回す**(§1)。
4. 費用の目安を伝える。約19万語で サブエージェント168体・約1,300万トークン・約27分(E091)。

以下 `S=<このスキル>/scripts`、`BR=<このスキル>/briefs`。Python は `python -I -X utf8`(-I は PYTHONIOENCODING を無視するので -X utf8 が要る)。

## 1. 原文を取得して分割する

- 各章の HTML を `<W>/data/src/<ch>.html`、図を `<W>/data/src/images/` に置く(`<ch>` は `foreword`・`pr01`・`ch01`… のような ID)。
- 分割: `python -I -X utf8 $S/segment.py data/src/<ch>.html data/<ch>.src.jsonl --prefix <ch>`
  - 1行1単位 `{"id","kind","level","text","translate","ctx"}`。`ctx` は構造(箇条書き・表・注記・図など)で、ページの組み直しに使う。
    説明文の無い図(PDF から切り抜いた数式など)は `kind: "image"`(訳さない単位)になる。
  - 分割をやり直すときは `--keep-ids data/<ch>.src.old.jsonl` で既存の単位 ID を保つ(訳文の対応が崩れない)。
- **関門: 変換の残りが無いか。** `python -I -X utf8 $S/check_units.py`(引数なしで `data/*.src.jsonl` の全部。`ch03 ch04` のように章も選べる)
  - 章ごとに、中身が記号だけの単位(`symbol`。例: `[`)と、文に残った TeX(`tex`。`&` の区切り・`\begin` などの命令・`c|l` のような列の指定)を数え、単位の ID を出す。
    終了コードは 0 = 無し、1 = 見つかった、2 = 調べる対象が無い。
  - 見つかったら、変換スクリプトか原稿を直して分割し直す。文中のコード・数式・URL・普通の文の `&`・表のセルの「-」は数えない。
    `&` が1つだけで、ほかに表の跡が無い行(`a & b`)は普通の文と区別できないので出ない。
- 節ごとの束: `python -I -X utf8 $S/tx.py batch data/<ch>.src.jsonl data/<ch>.batches.json`
- 担当: `python -I -X utf8 $S/make_assign.py <ch> --target 4500` → `data/<ch>.assign_<k>.json`(`ids` が担当範囲の正本)
- 本全体の初期値: `data/book.glossary.json` に `[]`、`data/book.style.json` に `assets/style_base.json` をコピー(本に合わせて足す)、
  `data/book.json` を `assets/book.example.json` にならって書く(章の順・部の名前・ライセンス表記)。
  付録の番号を目次に出すときは、`labels` に `{"appa": "付録A"}`、`labeled` に `["appa"]` と書く。

## 2. 訳す(ワークフロー1本)

依頼者がワークフローの実行を承諾したら、`assets/workflow.js` を Workflow ツールに渡す。

- args: `python -I $S/make_args.py <BR>` の出力(`{"work","briefs","chapters","assign"}`)をそのまま渡す。
  **担当の一覧は手で書かない**(E091 の Lee & Seshia では手書きの一覧が1担当を落とし、無い担当を1つ入れた)。
  一部だけ再実行するときは `--only <ch> ...`、準備と用語集を飛ばすときは `--skip-prep`。
- 流れ: 章ごとの準備(並列)→ 用語集の統合(1体)→ 担当ごとに 一次訳(Sonnet)→ 推敲 → 差分照合(担当ごとに流れ、章の完了を待たない)。
- 各段の指示は `briefs/`(`COMMON.md` が全段共通)。出力は `data/A/<ch>_part_<k>.jsonl`、`data/B/<ch>_{rev,issues,fix}_<k>.jsonl`。
- 結果の JSON はラッパー(`{summary, logs, result}`)付き。`result` を読む。`ok=false` や欠けた担当は個別に再実行する。
- **エージェントが「本文を長く再現する」ことを懸念して止まったら**、ライセンスと私的な翻案であることを説明して再実行する(`COMMON.md` に書いてあるが、それでも起きる)。
- 一部の章だけ足すときは `"skipPrep": true` で準備と用語集を飛ばせる(新しい章の用語は先に準備を回す)。

## 3. 統合する

```
python -I -X utf8 $S/integrate.py <ch> [<ch> ...]
```

章ごとに A / B1 / B2 を組み、照合の修正を重ね、初出併記を揃え(`fix_mentions.py`)、機械チェック(`tx.py check`)を回す。
- **訳抜け(missing)が0でない章は、その単位を追訳してから先へ進む。**
- 用語集の旗は誤検出が多い(文脈で訳語を変えた箇所、語形の幅が広い語)。用語は `chapters` に出た章だけに効く。章限定の訳語が全章に効いていないか見る。
- 照合の指摘(`data/B/*_issues_*.jsonl`)の `severity: major` は全件読む。

## 4. 読む用ページを作る

```
python -I -X utf8 $S/build_site.py <site dir> [index template]
```

- 全ページと表紙(`assets/index_template.html`)、`data/book.toc.json` を作る。各ページに、表示の設定、原文の表示切替、本全体の目次のサイドバー(見出しの検索・読んでいる節の強調)が付く。
- **本の中のリンク**: 脚注と、ほかのページの短い段落(参考文献など)は、飛ばずに下からの小窓で開く(原文も切り替えられる)。章・節・図表へのリンクは移動し、「← 戻る」で元の段落に戻る。
  原文サイトの URL(`/sre-book/embracing-risk#…` など)をページに向けるには、`data/book.json` に
  `"links": {"base": "https://原文サイト", "paths": {"ch03": "/sre-book/embracing-risk", …}}` を書く。
  節や図の ID は `segment.py` が単位の `anchors` に記録する(古い分割には無い。分割し直すか、新しい分割から位置で写す)。
- **関門: 構造が保たれているか。** 図・表・注記・例題の題・箇条書きが原文と同じ数だけページにあるかを、数章で目視する(E091 では表と注記が分割で落ちていた)。
- 依頼者が読むときは、非公開の Artifact にする(Artifact ツール、`files` に全ページと `images/`)。ページにライセンスと「共有しない」旨を出す(`book.json` の license)。
  - Artifact は1版あたり512ファイルまで。図が多い本(PDF から作ると数百枚)は `python -I $S/inline_images.py <site dir> <out dir>` で図をページに埋め込み、ページだけを送る。

### 読解ガイド(論文向け、任意)

`data/<ch>.guide.json` を置くと、`build_site.py` がガイド付きのページを作る(形式は `scripts/guide.py` の冒頭)。段落ごとの要点(太字の1行 `one` と、詳しい説明 `pt` の2段。`pt` は `one` の言い直しにしない。広い画面では右の列、狭い画面では段落の上)、図の見どころ、冒頭の「論文の地図」が出る。画面上部の「ガイド」で消せる。
- 要点(`pt`)と図(`figs`)には論文と図から言えることだけを書く。一般知識や読み方の注意は `sup`・`primer` に分ける(ページで「AI補足」の札が付く)。
- 論文1本につき、書く担当1体(`briefs/guide.md`。完成済みの `guide.json` を手本に渡す)→ 照合して直す担当1体(`briefs/guide_check.md`)。抜けた段落や行き先の無いリンクは `python -I -X utf8 $S/guide.py data/<ch>.src.jsonl` が止める。
  照合の担当が足した推測(論文の誤りをほのめかすものなど)は、最後に読んで外す。6本の実績: 照合で74か所を修正(E091)。
- **書いた後、別のエージェントに原文と図の画像を渡して照合させる。** 1本目(E091)では、数値とリンクの誤りは0だったが、図の読み違い・落ちた限定語・因果の取り違えが12件見つかった。
- 訳語はページの訳文に合わせる(用語集を見る)。

### 引用文献の要旨(論文向け、任意)

引用番号を押したときの小窓と、参考文献一覧の「要旨」ボタンに、引用先の論文の題名と要旨の和訳を出す(`scripts/refs.py`、形式は冒頭)。

1. `refs.py fetch`: 参考文献の DOI・arXiv 番号から英文の要旨を取る(公開 API だけ)。番号が無いものは書誌検索で補い、著者・年・巻・ページが合うものだけ採る。
   見つからない理由が一覧で出るので、手で見つけた番号は `data/refs.manual.json` に足して回し直す。**要旨を記憶や推測で書かない**(無いものは「見つかりませんでした」と出る)。
   英文の抜け(`[Formula: see text]`・`controlled- gate`)や、要旨の代わりに入っている雑誌の紹介文は、arXiv 版に置き換える。置き換え先が無いときは紹介文と表示する。
   **訳す前に、全件の題名(文献の記載と並べて)と要旨の書き出し・末尾を読む**: データベースの題名が別物、Science の編集部の紹介文が要旨の前に付く、
   末尾にプログラムの説明が続く、などは機械の照合を通る(E091 の博士論文で160件中10件ほど)。
   範囲でまとめた引用(`[20]–[27]`)は、小窓の上に間の番号も並ぶ。引用された文献だけを訳すときは、**間の番号も数に入れる**。
   博士論文・本は `refs.src.json` に手で足せる(公開ページで読んだ文だけ。形式は `scripts/refs.py` の冒頭)。
2. `refs.py split N` → 訳す担当N体(Sonnet、`briefs/refs.md` の「訳す」、1体6,000語前後)→ 別の担当N体が「照らす」→ `refs.py merge`(訳されていないもの・数値の抜け・長さを一覧にする)→ `build_site.py`

### 用語・記号・数式・図の読み方(論文向け、任意)

用語や記号(点線)、「式の読み方」、図の (a)(b)(c) ボタンを押すと、下の小窓に説明を出す。図は、そのパネルの切り抜きと読み方を並べる。
`data/<ch>.words.json` があるページにだけ付く(形式・決まり・点検は `scripts/words.py` の冒頭)。

1. 書く担当が、原文・訳文・図の画像を全部見て `words.json` を書く。`ex`・`note` は一般知識(「AI補足」と出る)、`here`・`read`・`so` は論文と図から言えることだけ。
   本文と図が合わない所は、合わないと書く。`box` は画像のピクセルで、切り抜きに隣のパネルの字が入らないようにする。
2. 別の担当が原文と図に照らして直し、`<ch>.words_fixes.json` に残す。**記号の部分一致で違う説明が付いていないか**も見る(E091 の1本目では27件の直しのうち6件が照合の決まりと順番)。
3. `words.py data/<ch>.src.jsonl` → `build_site.py`。点線は節ごとに1回(段落ごとだと画面が線だらけになった)。

## 5. 記録する

実験として回したときは、段ごとの数(単位・語数・担当・照合の指摘の件数と由来・訳抜け)を一次記録に残す。
**数はワークフローの返り値でなくファイルから数える**(E091 では返り値の集計が再実行分を落としていた)。
訳文そのものは記録に入れない。

## 残っている課題

- 訳の質の評価は、第1・2章の伏せた比較(Sonnet の誤り注釈と依頼者の読み比べ)だけ。全体を測る仕組みは無い。
- 読みながら見つけた誤訳を拾う仕組みが無い。
