# 用語集の統合

まず COMMON.md を読む。各章の準備役が出した候補 `data/*.terms.json` を、本全体の用語集 `data/book.glossary.json` に統合する。

1. 開始前に `data/book.glossary.json` を `data/book.glossary.before_merge.json` にコピーする(既にあれば上書きしない)。
2. 候補を全部読み、en(大文字小文字・単複を無視)で束ねる。同じ語に違う訳が出ていたら、1つに決める
   (日本のソフトウェアエンジニアに自然か、本全体で使い分けが矛盾しないか。関連語との一貫性: 例 test double とその種類)。
3. 既存の項目の ja は変えない。conflict_with_existing の提案は、明らかな誤りの場合だけ採り、log に理由を書く。
4. 追加する項目は {"en","en_forms","ja","pos","first_mention","note","chapters":[出た章]} の形。en_forms は各候補の和集合。
   既存項目に章の候補が重なったら、その項目の chapters に章を足し、en_forms に新しい語形を足す(ja は変えない)。
5. 1項目1語を守る。似すぎて機械照合で誤検出しそうな語(一方が他方の部分文字列)は note に明記する。
6. 書き出したら JSON として読めること、en の重複が無いことをスクリプトで確かめる。
7. `data/glossary_merge.log.json` に {"added": 件数, "merged_into_existing": 件数, "decisions": [{en, chosen_ja, alternatives, reason}](訳を選んだ箇所だけ)} を書く。
8. 返答: 統合前後の件数と、訳を選んだ箇所の数。
