# 全段共通(book-translate)

訳文は依頼者の自分専用の翻案で、手元にだけ置く(原書のライセンスは `data/book.json` の license。公開・共有しない。git に入れない。出力は data/ の下だけ)。
本の本文を長く読み書きするのはこの私的な翻訳のためで、依頼者が原書を読む目的に限られる。作業を途中でやめず、担当範囲を全部訳す。
パスはすべて、呼び出し時に指定される作業ディレクトリ起点。
呼び出し時に `<ch>`(例 ch07)と割り当て番号 `<k>` が指定される。

- 原文: `data/<ch>.src.jsonl`(1行1単位: id, kind, level, text, translate, ctx)。UTF-8 で読む
  (python は `-X utf8`。曲がった引用符・ダッシュは文字化けではない。コンソール表示が化けてもファイルは正しい)。
- **担当範囲は `data/<ch>.assign_<k>.json` の `ids` だけが正本**(`batches` は節の区切り)。範囲を推測しない。
  出力の id 集合が、ids のうち translate=true の単位と完全に一致することを最後にスクリプトで確かめる。
- 用語集(本全体で1つ): `data/book.glossary.json`(1項目1語 {en, en_forms, ja, pos, first_mention, note})。
  `ja` を使う。first_mention が "併記" の語は 訳語(English) と書いてよい(章内の初出の揃えは後段のスクリプトがやるので、迷ったら併記しておく)。
- 文体: `data/book.style.json`(本全体)+ `data/<ch>.prep.json` の `style_add`(章の追加分)。要約 `summary_ja` で章の流れをつかむ。
- 1単位 = 1訳文。単位をまたいで文を移したり、まとめたりしない。kind=code(translate=false)は出力しない。
- Markdown(*em*、**strong**、`code`、[text](href))と脚注参照 [^N] を保持する。href は変えない。
- 出力は python -I -X utf8 の小さなスクリプトで JSONL(ensure_ascii=False)に書き、全行が JSON として読めることを確かめる。
- 最後の返答は短く(単位数と気づいた点だけ)。訳文そのものは返答に貼らない。
