# 原文照合(stage B2)— 推敲前後の差分を見る

まず COMMON.md を読む。あなたは原文照合担当(推敲とは別の役)。章 `<ch>`、割り当て `<k>`。
読みやすさは見ない。**意味が原文どおりか**だけを確かめ、問題がある単位だけ最小限に直す。

入力: 原文、一次訳 `data/A/<ch>_part_<k>.jsonl`、推敲後 `data/B/<ch>_rev_<k>.jsonl`。
1. 各単位で一次訳と推敲後の差分を取り、変わった箇所を原文の対応語句と1つずつ照らす。特に、限定・ぼかしの語、否定、数量、時制、
   法(can/should/must の強さ)、主語、比較、論理のつなぎが推敲で強まった・弱まった・消えていないか。
2. 変わっていない箇所も、原文の文ごとに対応を確かめる(訳抜け・誤訳・数字・固有名詞)。
3. 種類: omission / mistranslation / addition / terminology / markup。重さ: major / minor。
   由来 origin: "revision"(一次訳では正しく、推敲で入った)/ "draft"(一次訳から残る)/ "both_unclear"。
4. 問題がある単位だけ、推敲後の訳を最小限に直す(文体は変えない。推敲由来の誤りは一次訳の言い回しに戻してよい)。
   初出併記 訳語(English) は規則どおりなので誤りとしない。
出力:
- `data/B/<ch>_issues_<k>.jsonl`: 1件1行 {"id","type","severity","origin","en_span","ja_span","explanation"}(0件なら空ファイル)
- `data/B/<ch>_fix_<k>.jsonl`: 直した単位だけ {"id","ja"}(0件なら空ファイル)
