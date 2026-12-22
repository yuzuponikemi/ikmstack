---
name: exp-blog
description: Turn a finished experiment (REPORT.md + reports/) into one public blog post on the user's site (homupe / SoryuNews, MkDocs) and publish it by pushing to homupe main — decide whether it may be public at all (job-hunting, employer, family, personal data are out), check the site for duplicates, draft in the site's house style with lab-internal IDs/paths stripped, clear the pre-share gate by matching every number in the post to the source (recounting from the ledgers), build with mkdocs --strict, push, confirm CI, and write the post path back to the experiment. NOT a private share link (that is exp-artifact), NOT slides (exp-deck). Use when an experiment should go on the homepage ("ホムペに載せて", "ブログ記事にして", "homupe に公開", "記事にして公開", "サイトに出して", "ホムペ更新したい").
---

# exp-blog — 実験を公開ブログ（homupe）の記事にする

homupe は「自分の実験の公開窓口」（2026-12-18 決定。ikmnote `decisions/homupe-as-experiment-showcase.md`）。
ノートは作業場（失敗も途中も全部残す・非公開）、homupe は展示（公開してよい確定物を読み物にする）。
このスキルはその橋で、**実験1本（または同じ問いの数本）→ 記事1本**を作って `main` に公開する。

## 隣のスキルとの切り分け

| したいこと | 使うもの |
|---|---|
| 特定の相手に非公開リンクで読ませる | `/exp-artifact` |
| 編集可能なスライドで配る | `/exp-deck` |
| **誰でも読める公開サイトに載せる** | **本スキル** |

## Step 0: 場所を解決する

```bash
cd "$(python3 "$(cat ~/.ikmstack/install-path)/tools/sidecar.py" notebook)"   # ノート根
ls ../homupe/mkdocs.yml   # サイトは隣の repo。無ければ利用者に場所を聞く
```

homupe 側の規約は先に読む: `../homupe/docs/AGENTS.md`・`docs/howto.md`・`mkdocs.yml` の
`categories_allowed`（許可外カテゴリはビルドエラー）。実験記事のカテゴリは既定 `開発記`。

## Step 1: 公開してよいかを決める（書く前に）

次に当たる実験は**記事にしない**（または該当部分を完全に外す）。迷ったら書く前に利用者に聞く。

- 転職活動・求人・企業の評価（会社別の装置調査や比較が転職先選びのためのもの）
- 現在・過去の勤務先についての分析
- 家族・住所・健康・家計など私生活の情報、他人を特定できる情報

業界全体の展望のように「目的は転職だが中身は一般的」なものは、会社別の評価と求人の話を
外して業界の地図だけにする。

## Step 2: 重複を確かめる

```bash
cd ../homupe
grep -rliE "<主題の固有語>|<ツール名>" docs/blog docs/lab docs/projects | head
ls docs/data | grep -i "<実験ID小文字>"     # 図を置いた跡があれば公開済みの疑い
```

公開済みなら新規に書かず、利用者に「更新するか・見送るか」を聞く。

## Step 3: 下書きする

- 置き場: `docs/blog/posts/YYYY/MM/YYYY-MM-DD-<英語slug>.md`。フロントマター（date・categories・tags 3〜5）
  → `# タイトル` → リード2〜3文 → `<!-- more -->`（必須）→ `##` 見出しの本文 → `## まとめ`。
- 文体は同カテゴリの既存記事に合わせる（一人称・結論先出し・実測の表・最後にまとめ）。
- **研究の結果／自分の測定／自分の推論を分けて書く。** 標本数と「1台・1人・1設定」の限界を書く。
- 撤回・訂正された主張は訂正後の版を使う（フロントマターの `corrects:` と `claims.retracted.jsonl`）。
- **内部の語を消す**: 実験・レポート・主張の ID（E###・R###・c###）、ノート／ハーネス／スキル／
  内部ファイルの名前、ローカルの絶対パス。「主張の台帳」「独立した検証役」のように一般語で言う。
- 図は git に無い。表・コードブロック・mermaid で代える（画像を足すなら `docs/data/` に置く）。
- 外部 URL は元の出典一覧にあるものだけ。作らない。
- 複数本を並行で書くときは1本1エージェントに分け、上の規則を指示に全部入れる。
  検証（Step 4）は書いた本人ではなく取りまとめ役がやる。

## Step 4: 共有前ゲート — 記事の数値を元の記録と突き合わせる

```bash
cd <ノート根>/experiments/<ID>
for k in "<記事の数値1>" "<数値2>" ...; do printf "%-16s %s\n" "$k" "$(grep -rl -- "$k" . | wc -l)"; done
```

公開は外に出すことなので、記事に載る数値だけを公開の前に1件ずつ潰す（台帳全体の FAIL は止める理由にならない）。
正本: `docs/conventions/reporting.md`「いつ検証するか — 共有前ゲート」 <!-- policy:verify-before-sharing@38a1a7de -->

- 0件の数値は元に無い → 消すか出典を確かめる。
- 内訳・合計の数字は**台帳（`*.jsonl`）から数え直す**（散文の内訳は合わないことがある。実例:
  「自分で15件」の内訳が散文では 7+8+2=17 だった）。
- 元のレポートどうしで食い違う数値は、合う側に寄せるか載せない。食い違いは実験側に書き戻す（Step 7）。
- 書き手が補ったコード・ファイル名など元に無い具体物は、確かめるか「例」と明示して仮置きにする。

## Step 5: 機械チェックとビルド

```bash
cd ../homupe
grep -nE "/Users|/home/|ikmnote|ikmstack|\bE[0-9]{3}\b|\bR[0-9]{3}\b" docs/blog/posts/YYYY/MM/<記事>.md   # 0件であること
uv run mkdocs build --strict
```

ビルドで `docs/devlogs.md` などの一覧ページが自動更新される。それも一緒に commit する。

## Step 6: main に公開して CI を確かめる

homupe は `main` への直接 push で公開する（利用者の許可済みの運用。PR は作らない）。

```bash
git add docs/blog/posts/YYYY/MM/<記事>.md docs/devlogs.md
git commit -m "blog: <記事の要旨>"
git push origin main
gh api "repos/<owner>/homupe/actions/runs?branch=main&per_page=1" \
  --jq '.workflow_runs[] | "\(.head_sha[0:7]) \(.status) \(.conclusion)"'   # success を確認
```

Cloudflare が 1〜2 分で本番に反映する。

## Step 7: 実験側に書き戻す

- `REPORT.md` 冒頭のリンク行に `公開記事: homupe docs/blog/posts/...md（<commit>）` を足す。
  書き戻さないと次のセッションが同じ記事を作り直す。
- Step 4 で見つけた元レポートの食い違いを、その実験の `PLAN.md`（次の計画）に残す。
- `report_meta.py` で INDEX を再生成して commit（ノートは作業ブランチ → PR）。

## アンチパターン

- 公開してから数値を確かめる → 共有前ゲートは push の前。
- 下書きした本人に検証させる → 取りまとめ役が元の記録と突き合わせる。
- 転職・勤務先・家族の調査を「一般論だから」と載せる → Step 1 で外す。迷ったら聞く。
- 内部 ID を残したまま公開する → 外の読者には意味が無く、ノートの構造を漏らす。
