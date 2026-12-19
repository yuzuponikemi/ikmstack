---
name: dr-synth
description: Turn the filled research ledgers into a reasoned report — generate the skeleton from questions/sources/claims, write the argument in the order conclusion→grounds→confidence→counter-evidence→open questions, with grounds split per sub-question into facts (F, qualifiers kept, counter-evidence alongside) → inferences (R, citing fact numbers, strength and independent-source count) → opinions (O), then clear both gates (coverage first, then source verification). This is the write-up half of deep research, not a memo dump. Use when the collection is done and the investigation must become a coherent report ("調査をレポートにまとめて", "論証を組み立てて", "調査結果を整理して", "確度と反証も入れて書いて").
---

# dr-synth — 台帳から論証を組み、散文にする

`/dr-collect` で埋まった3台帳を、**理路の通ったレポート**にする。
メモの寄せ集めと分けるのは、**主張の順序**(結論を先に、根拠を後に)と
**確度・反証・未決着を必ず持つこと**の2点。

## Step 0: 作業ディレクトリとツールを解決(必須)

```bash
cd "$(python3 "$(cat ~/.ikmstack/install-path)/tools/sidecar.py" notebook)"
DR="$(cat ~/.ikmstack/install-path)/tools/dr"
```

詳細は [記録のルーティング規約](../../../docs/conventions/record-routing.md)。
以下 `<exp>` は実験ディレクトリ。

## 手順

### 1. 骨組みを台帳から生成する(手で組み立てない)

```bash
python3 "$DR/dr_outline.py" <exp>/reports/questions.jsonl
```

下位問いごとに「答え・確度・支持/反証の内訳・独立ソース・探したが採らなかったもの」が出る。
**これが散文の素材**で、ここに無いことは書かない(台帳に無い主張を散文で生やさない)。
骨組みは生成物なのでファイルに残さなくてよい(残すなら `_generated/` 配下)。

### 2. 論証の順序を決める

節の順序は固定する。読み手が「結論 → なぜそう言えるか → どれだけ確かか」の順で読めるようにする:

1. **問いと結論** — 主問いを再掲し、答えを先に書く。下位問いごとの答えを1行ずつ。
2. **根拠** — 下位問いごとに **事実 → 推論 → 意見** の3段で書く(下の「書く」の1点目)。
   事実の各行に `(claim:cNNN)` マーカを打つ。
3. **確度** — `confidence` を根拠つきで書く。`low`/`medium` を `high` に化粧しない。
4. **反証・留保** — `stance: refutes` / `neutral` の主張をここで扱う。
   **反証を脚注に追いやらない** — 独立した節に置く。
5. **未決着(open question)** — `open` / `abandoned` の下位問いを **ID つきで**書く。
   打ち切りは「決着」と書かず、打ち切った理由(`note`)を書く。
6. **探索範囲** — 何を探して採らなかったか(骨組みの「探したが採らなかったもの」)。
   これが「調べていない」と「調べたが無かった」を読み手に区別させる唯一の材料。

### 3. 書く(house style は既存規約に従う)

- **根拠は事実・推論・意見に分ける。** 下位問いごとに次の型で書く:
  ```
  事実
  - F1. <限定つきの事実。モデル・条件・何件中何件・誰の研究か> (claim:cNNN)
  - F2. [反] <反証も同じ欄に並べる> (claim:cNNN)
  推論
  - R1. <結論>と見てよい。〔支 F1・F3／反 F2 → 出発点 high、格下げ 不一致1 → 確度 moderate〕
  - R2. <推論どうしの論理で言う結論>〔論理〕
  意見
  - O1. <書き手の判断>
  ```
  事実の欄は**限定を落とさず**、出典の言い回しに近く書く(言い換えで範囲が広がる)。
  推論は〔〕に引く事実の番号・強さ・独立した出典の本数を書き、**この推論にとっての役割(支／反)を付ける**
  (事実の `[反]` は問い単位の印で、推論によっては支えになる)。**並べた反証は、どれかの推論で扱う。**
  書いたら形式を検査する: `python3 "$DR/fro_check.py" <レポート> --claims <claims.jsonl> --sources <sources.jsonl>`
  正本: ../../../docs/conventions/research.md「根拠は事実・推論・意見に分けて書く」
  <!-- policy:fact-inference-opinion-split@46299331 -->
- **推論の確度は理由を書いて下げる(GRADE 型)。** 出発点(介入・再現研究か、文書の記述そのものなら high、無ければ low)から、
  間接性(範囲が広い)・不一致(反証)・不精確(出典2本未満・分母違い)・偏り(自社評価・循環・LLM 判定のみ)で
  1〜2段下げる。下げない判断は `理由0(理由)` と書く。確度 = 出発点 − 格下げ。
  **推論の文の末尾の述語は確度で決まる**: high「と言える」／moderate「と見てよい」／low「という読みと整合する」／
  very_low「可能性がある」。強さの語を自分で選ばない。
  **範囲を〔〕に書く**(`→ 範囲 models=A,B; tasks=C →`)。支える事実の `scope` を越えれば間接性が要求される。
  結論の文に「限られる」「すべて」「原因」などを使うなら **型を宣言する**(`型 限定`／`型 一般化`／`型 因果`)。
  fro_check の G1〜G6 が検査する。
  正本: ../../../docs/conventions/research.md「推論の確度は理由を書いて下げる」
  <!-- policy:grade-style-certainty@622c1de2 -->
- **証拠の件数を数えてから述語を選ぶ。** 1件なら「1件確認されている」、2〜3件なら
  「この読みと整合する」。「実証されている」「交換されている」「〜に限る」「〜が原因」は
  それぞれ 一般化 / 同一主体内の遷移 / 網羅 / 因果 の主張なので、件数が足りなければ使わない。
  併せて**消去法で残った説を結論にしない**、**仮説を書いた直後に自分の台帳の反例を引く**、
  **「実例が無い」を「できない」に強めない**。
  正本: ../../../docs/conventions/research.md「推論の射程を証拠に合わせる」
  <!-- policy:inference-scope-discipline@72d2e63a -->
- **事実と仮説を混ぜない。** 語頭ラベル(「**確定:**」「**仮説:**」「**要確認:**」)で切り分ける。
  正本: [reporting.md](../../../docs/conventions/reporting.md)「事実と仮説を分ける」
- **判断駆動の数値には `(claim:cNNN)` を執筆時に打つ。** 台帳が先にあるのでコストはほぼゼロ。
  <!-- policy:dr-gate-opt-in@fd4434e1 -->
- **1本で自走的に読めるように書く。** 略語は初出でフルスペル、前提の再共有は「重複」ではない。
  長さの上限は無い。量が増えたら話題ごとに1レポートへ分ける。
- ファイル名は `<exp>/reports/E###-R###_<YYYYMMDD>_<topic>_調査.md`。
  R 番号は `reports/INDEX.md` の最大 R+1。**リビング文書(`REPORT.md` 等)には R を振らない。**
  <!-- policy:report-naming-numbering@eb565f44 -->
- 書式・フロントマターの詳細は `/exp-report` の作法に従う。

### 4. 2つのゲートを順に通す(順序を守る)

```bash
# ⓪ 形式 — 根拠が事実→推論→意見に分かれ、本数と役割が台帳と合うか
python3 "$DR/fro_check.py" <exp>/reports/<レポート>.md --claims <exp>/reports/claims.jsonl --sources <exp>/reports/sources.jsonl

# ① 網羅ゲート — 書かなかったことの穴(先にこちら)
python3 "$DR/dr_coverage.py" <exp>/reports/questions.jsonl --prose <exp>/reports/<レポート>.md

# ② 受入ゲート — 書いた数値の正しさ
python3 "$DR/dr_gate.py" <exp>/reports/claims.jsonl
```

**網羅ゲートを先に通す。** 穴だらけの調査の数値を出典照合しても、
「正しく引用された不完全な結論」になるだけで、費用の掛けどころを間違える。
<!-- policy:dr-coverage-gate@111ff218 -->

K5 が FAIL したら、未決着の問いを **ID つきで**散文に書く(手順2の節5)。
② が FAIL したら、出典の再取得を含むフル検証は `/dr-audit` を回す。

**散文↔台帳の食い違い(`ledger_to_prose_check.py` の ERROR)を直しきれないまま終えるときは、
必ず本文に明記してから commit・push する**(コミットできない記録を作らない):

```bash
python3 "$DR/ledger_to_prose_check.py" <exp>/reports/<レポート>.md <exp>/reports/claims.jsonl --disclose
```

散文の末尾に「未照合の食い違い(自動生成・dr-audit 前)」節が入り、明記済みの ERROR は
pre-commit の dr ゲートを通る(明記の無い ERROR だけ止まる)。`/dr-audit` で直したら同じ
コマンドを再実行すれば節が更新され、0件で消える。**なぜ**: 2026-12 に食い違いで止まった
調査4本が1台の PC から出られず、origin の INDEX を壊した。

### 5. REPORT.md と INDEX を最新化する

- `REPORT.md`(現状サマリ = 最初に読む唯一の権威)に結論と open question を反映する。
  詳細な根拠は一次記録側に置き、`REPORT.md` は1本に保つ。
- フロントマターを書いて INDEX を再生成する:
  ```bash
  python3 tools/report_meta.py
  ```
  <!-- policy:report-meta-regen@a43c35f7 -->

### 6. 事実の選び方の偏りを見る(任意だが推奨)

同じ台帳だけを独立のエージェントに渡し(元の根拠と `questions.jsonl` の answer は見せない)、F/R/O 形式で根拠を
書かせて `python3 "$DR/selection_diff.py" <元> <独立> --claims <claims.jsonl>` で比べる。片方だけが引いた反証、
どちらも引かなかった判断駆動の反証、確度の差を読み、必要なら根拠を直す。
正本: ../../../docs/conventions/research.md「事実の選び方の偏りを独立の書き手で見る」

### 7. 自走性をレビューする(任意だが推奨)

`/readability-review` を回す。調査レポートは外部の固有名詞・専門用語が多く、
自走性が落ちやすい。

## 完了条件

- `dr_coverage.py`(`--prose` つき)が PASS
- `dr_gate.py` が PASS(または判断駆動の未検証が `/dr-audit` 待ちだと明記されている)
- 散文に確度・反証・未決着・探索範囲の節がある
- `REPORT.md` と `reports/INDEX.md` が最新
- pre-commit の dr ゲートが通る状態で commit・push 済み(食い違いが残るなら `--disclose` で明記済み)
