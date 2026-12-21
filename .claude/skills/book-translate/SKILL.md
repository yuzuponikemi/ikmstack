---
name: book-translate
description: Translate a whole English technical book into readable Japanese for the requester's own reading, and build a book-like reading site (figures, tables, notes, footnotes, original-text toggle, display settings, docs-style sidebar with every chapter's headings). Pipeline from E091 — segment chapter HTML into units with stable ids → per-chapter prep (summary, style, term candidates) → one book glossary → ~4,500-word assignments → draft (Sonnet) → one revision (Opus, keeping hedges/modality/comparisons) → diff-aware source check (Opus) → mechanical integration (first mentions, checks) → site. Use when "この本を和訳して", "技術書を全文翻訳", "英語の本を日本語で読みたい", "書籍翻訳パイプライン", "translate this book into Japanese", "book translation".
---

# book-translate — 英語の技術書を全文和訳して読む用ページにする

E091(SWE book 全28ページ、約20万語)で作った手順。**訳文は依頼者の自分専用**で、git・共有 Drive・公開の場に置かない。

設計の根拠: 一度に訳しすぎると訳抜けが増える → 約4,500語ずつに割る。推敲は読みやすさを上げるが、意味の誤りを入れることがある → 推敲は1回にし、推敲前後の差分を原文と照らす役を別に置く。並列に訳すと章の中の初出を各担当が判断できない → 統合段でスクリプトが揃える。
(根拠の記録: ikmnote `experiments/E091_book-translation-pipeline/` の R001〜R004)

## 0. 始める前に(依頼者と決める)

1. **ライセンスを確かめる。** 自分専用の翻案が許されるか(例: CC BY-NC-ND は私的な翻案は可、共有・公開は不可)。
   公式の日本語版があれば伝える(買う方が早いことがある)。
2. **作業ディレクトリ `<W>`** を決める。訳文が入るので、git 管理外の場所にする(実験の `data/` など、.gitignore 済みの場所)。
3. **入力の形**を確かめる。`segment.py` は HTMLBook(`data-type="chapter"`・`sect1`… の O'Reilly Web 版)を読む。
   ほかの形式なら、同じ JSONL(下記)を出す変換を先に書く。
4. 費用の目安を伝える。約19万語で サブエージェント168体・約1,300万トークン・約27分(E091)。

以下 `S=<このスキル>/scripts`、`BR=<このスキル>/briefs`。Python は `python -I -X utf8`(-I は PYTHONIOENCODING を無視するので -X utf8 が要る)。

## 1. 原文を取得して分割する

- 各章の HTML を `<W>/data/src/<ch>.html`、図を `<W>/data/src/images/` に置く(`<ch>` は `foreword`・`pr01`・`ch01`… のような ID)。
- 分割: `python -I -X utf8 $S/segment.py data/src/<ch>.html data/<ch>.src.jsonl --prefix <ch>`
  - 1行1単位 `{"id","kind","level","text","translate","ctx"}`。`ctx` は構造(箇条書き・表・注記・図など)で、ページの組み直しに使う。
  - 分割をやり直すときは `--keep-ids data/<ch>.src.old.jsonl` で既存の単位 ID を保つ(訳文の対応が崩れない)。
- 節ごとの束: `python -I -X utf8 $S/tx.py batch data/<ch>.src.jsonl data/<ch>.batches.json`
- 担当: `python -I -X utf8 $S/make_assign.py <ch> --target 4500` → `data/<ch>.assign_<k>.json`(`ids` が担当範囲の正本)
- 本全体の初期値: `data/book.glossary.json` に `[]`、`data/book.style.json` に `assets/style_base.json` をコピー(本に合わせて足す)、
  `data/book.json` を `assets/book.example.json` にならって書く(章の順・部の名前・ライセンス表記)。

## 2. 訳す(ワークフロー1本)

依頼者がワークフローの実行を承諾したら、`assets/workflow.js` を Workflow ツールに渡す。

- args: `{"work": "<W>/", "briefs": "<BR>/", "chapters": [...], "assign": [{"ch": "ch01", "k": 0}, ...]}`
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
- **関門: 構造が保たれているか。** 図・表・注記・例題の題・箇条書きが原文と同じ数だけページにあるかを、数章で目視する(E091 では表と注記が分割で落ちていた)。
- 依頼者が読むときは、非公開の Artifact にする(Artifact ツール、`files` に全ページと `images/`)。ページにライセンスと「共有しない」旨を出す(`book.json` の license)。

## 5. 記録する

実験として回したときは、段ごとの数(単位・語数・担当・照合の指摘の件数と由来・訳抜け)を一次記録に残す。
**数はワークフローの返り値でなくファイルから数える**(E091 では返り値の集計が再実行分を落としていた)。
訳文そのものは記録に入れない。

## 残っている課題

- 訳の質の評価は、第1・2章の伏せた比較(Sonnet の誤り注釈と依頼者の読み比べ)だけ。全体を測る仕組みは無い。
- 読みながら見つけた誤訳を拾う仕組みが無い。
