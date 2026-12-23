# AGENTS.md

AI コーディングエージェント向けのリポジトリ規約。
対応: Claude Code, Cursor, GitHub Copilot, Gemini CLI ほか AGENTS.md 互換ツール。

## このリポジトリは何か

検証・開発ログのハブ。複数リポジトリにまたがる実験・検証・データ解析の
「計画 → スクリプト → 結果まとめ」を一元管理する。

ナレッジベース（KB）とは役割が異なる:

| リポジトリ | 役割 | ライフサイクル |
|---|---|---|
| 本リポジトリ | 検証ログ・実験記録・解析スクリプト | 追記中心、雑多でよい |
| 共有ナレッジベース (KB) | 蒸留された恒久知識 | 推敲して安定させる |
| Google Drive | 生データ・大容量の解析結果 | git には入れない |

## 3層運用（ハーネス / 記録 / プロダクト）

開発環境は役割の異なる3層に分ける。**どこを編集するか**の最上位の判断軸。

| 層 | 役割 | 実体 | 編集する場所 |
|---|---|---|---|
| ① 仕組み（ハーネス） | 再利用できる skill・tool・規約 | **ikmstack**（このリポジトリ = 正典） | **ikmstack** で編集し、`setup` で各マシンに install / 更新する |
| ② 記録（ラボノート） | 実験・ログ・tips・決定の版管理された記録 | **ikmnote**（記録層。ハイブリッド：ノート＋サイドカー） | **ikmnote のみ**。ハーネスは持ち込まない（ikmstack の install を consume する） |
| ③ プロダクトコード | 出荷するソース | 各プロダクトリポジトリ | クリーンに保つ（ハーネスも記録も入れない） |

**リトマス**：「再利用できる仕組みか」→① ikmstack /「知見・記録か」→② ikmnote /「出荷ソースか」→③ プロダクト。

- ハーネス改善は必ず ① ikmstack で行い、`setup` の再実行で各マシン・各記録層に反映する。実体で直して急ぐ場合も、汎用部分は後で ikmstack へ backport する（cherry-pick。実体固有のコンテンツ・ブランドは混ぜない）。
- **記録の書き先は起動場所に依らず自動で決まる**（skill が `tools/sidecar.py` で解決する）。
  実験一式は**常にノート根**（cross-repo なので `sidecar/` に閉じ込めない。関与 repo は
  `MANIFEST.md` に書く）、日次ログだけは起動元 repo に紐づけて
  `sidecar/<slug>/logs/` に集約する。**③ プロダクトには絶対に書かない**。
  規約は [docs/conventions/record-routing.md](docs/conventions/record-routing.md)。
- 背景の詳細は ikmnote の `tips/method-harness-record-product-architecture.md` を参照。

## 三大原則

1. **git はテキスト + 生成スクリプトだけ**。図やデータ(CSV・画像・動画・バイナリ)は
   git に入れず、**生成スクリプトでローカル再現できる**状態にする。
   - **生データ・大容量・完成形の図付きレポート** → Google Drive(正本)、`MANIFEST.md` からリンク。
   - **図(プロット)** → git に置かない。各実験の **`regenerate.sh`** を 1 回流せば、
     生データから決定論的に再生成され、レポートを図付きでローカルプレビューできる
     (出力先は `.gitignore` 済 = `_generated/` などの出力ディレクトリ)。
   - 目安: 1 ファイル 1 MB 超・再現不能・手編集物は Drive へ。
   - **再現性の鍵は「生データ(Drive)+ スクリプト(git)+ commit SHA(MANIFEST)」**。
     図そのものを git で運ぶのではなく、図を作る手順を git で運ぶ。
   - `regenerate.sh` と図リンクが満たすべき3条件(R1〜R3、`tools/check_report_figures.py` で検査)は
   <!-- policy:figures-not-in-git@97b4297f -->
     **[docs/conventions/figures-regen.md](docs/conventions/figures-regen.md)** に従う。

2. **実験は 1 ディレクトリに閉じる**。`experiments/_template/` をコピーして始める。

3. **ベース資料を常に最新・整然に保つ(エントロピー最小が最優先)**。
   `MANIFEST.md` / `PLAN.md` / `REPORT.md` は実験の「現在の正」を映す資料。
   状況が変わったら**その場で更新**し、古びた記述・前提で読み手を混乱させない。
   情報を整理してエントロピーを下げ、整然と保つことが、他のどの体裁よりも優先する。
   - **確定した事実と、意見・仮説・暫定値を混ぜない**(見出し・語頭ラベルで切り分ける)。
   - **詰め込みで不親切にしない**(語を補い節を分ける)。レポートの長さに上限は設けない —
     **整然さが最優先**で、量が増えたら**話題ごとに 1 個別レポートに分ける**(`reports/` に
     1 トピック 1 ファイルで足す)。**個別レポート(`reports/E###-R###`)は
     <!-- policy:report-naming-numbering@eb565f44 -->
     1 本で自走的に読める**よう前提・用語・手法を再共有してよい(読みやすさ > 重複回避)。
     逆に `REPORT.md` は現状サマリ 1 本に保つ。詳細 → reporting.md / exp-report。
   - 運用の詳細(1機能=1権威の文書分け・事実/仮説の分離・鮮度維持)は
   <!-- policy:living-vs-primary@134848f4 -->
     **[docs/conventions/reporting.md](docs/conventions/reporting.md)** に分離。

## 実験 ID と 命名規約

- **実験 ID** = `E###_<topic-slug>`(ディレクトリ名。日付は付けない — 着手日は
  `PLAN.md` の日付・`MANIFEST.md` の記録日・`REPORT.md` の期間で追える)。デフォルトの Experiment ID プレフィックスは `E`（E001, E002, …）。
  - **番号は「この checkout と origin の両方」で採番済みの最大 + 1**。ID を決める前に
    `python3 tools/exp_id.py next` を回す(`git fetch` してから、手元の `experiments/` と
    origin の tree の和集合で最大 + 1 を出す。**テンプレをコピーする前に**。コピーしてからでは
    改番のやり直しになる)。
    「直前に見た実験の次」や手元の `ls` だけで決めない — **並行セッションや別マシンが先に
    採番していることがある**(実際に E010 を二重に採番し E011 へ改番した。2026-12 には
    1台の PC が実験を push しないまま採番を続け、E070・E079 が origin の別の実験と衝突した)。
    `experiments/INDEX.md` は commit 済みの `REPORT.md` から生成されるので採番直後の実験は
    載らない。**手元のディレクトリと origin の tree の和集合が採番済みの真実**。
    衝突の一覧は `python3 tools/exp_id.py check`。新しい実験を commit するとき、
    origin が同じ番号を別の実験に使っていれば pre-commit(`exp_id.py check --staged`)が止める。
- **レポート ID** = `E###-R###`。`E###` は実験ID、`R###` は
  **その実験内で 1 から振る通し連番**(R001, R002, …)。改訂版は新 R 番号にせず
  `<元名>_rev.md` とし、原本を残す(exp-report 参照)。欠番・採番済みは
  `reports/INDEX.md` が真実。次番号は INDEX の最大 R+1。
  - **R 番号は「日付つき一次記録」だけに振る**(書き換えない追記型)。`PLAN.md` /
    `REPORT.md` / `DECISIONS.md` のような**書き換えて最新を保つリビング文書には R を振らない**
    (単数正規名のまま)。追記型(R番号)とリビング型(正規名)を命名で区別する。
- **3 ファイル全てに実験 ID を書く**:
  - `PLAN.md` 冒頭: `**実験ID**: E###_<topic>`
  - `MANIFEST.md` 冒頭: `実験ID: E###_<topic>`
  - `REPORT.md` 冒頭の **YAML フロントマター**: `experiment_id: E###_<topic>` ほか
  <!-- policy:frontmatter-schema@6e2e1a63 -->
    (書式は exp-report スキル参照)
- **横断レジストリ** `experiments/INDEX.md` の一覧表は、各 `REPORT.md` のフロントマターから
  `python3 tools/report_meta.py` が生成する(手編集しない。マーカ間のみ書き換わる)。
  状態・要約を変えたいときは REPORT.md のフロントマターを直してスクリプトを回す。
- **ファイル名規約**: 実験直下の単数リビング文書(`PLAN.md` / `MANIFEST.md` / `REPORT.md` /
  任意の `DECISIONS.md`)は **ID を付けず正規名のまま**にする。一方 `reports/` 配下の
  **1実験に多数ある一次記録は `E###-R###` で一意名**にする。

## 詳細規約(段階的開示・`docs/conventions/`)

頻繁には要らない機械的詳細はここに分離。**該当作業のときに開く**:

| 文書 | いつ読む |
|---|---|
| [docs/conventions/repository-rules.md](docs/conventions/repository-rules.md) | ディレクトリ構成・Notebook 規約・Google Drive 規約・ログの書式を確認するとき |
| [docs/conventions/figures-regen.md](docs/conventions/figures-regen.md) | 図・`regenerate.sh`・図リンクを書く/直すとき(R1〜R3、三大原則#1の詳細) |
| [docs/conventions/reporting.md](docs/conventions/reporting.md) | レポート/plan を書くとき(1機能=1権威・命名/R番号・事実/仮説の分離・撤回の記録・検証ゲート・鮮度維持) |
| [docs/conventions/research.md](docs/conventions/research.md) | **調査(ディープリサーチ)**をするとき(下位問いと決着条件・出典の格付けと独立性・反証探索の記録・網羅ゲート。実験=自分で測る、との違い) |
| [docs/conventions/record-routing.md](docs/conventions/record-routing.md) | 記録がどの層に着地するか迷ったとき(ノート根 / sidecar の振り分け正本) |
| [docs/conventions/policy-map.md](docs/conventions/policy-map.md) | 規約そのものを直すとき(1ルール=1正本の対応表。改訂手順は harness-edit スキル) |
| [docs/harness-map.md](docs/harness-map.md) | ハーネスの全体像を思い出したいとき・部品(スキル/ゲート/ツール)を足すとき(棚卸しは `python3 tools/harness_map.py` が生成・pre-commit が鮮度を検査) |

## レポートの構成(要点。詳細 → [docs/conventions/reporting.md](docs/conventions/reporting.md))

**1機能=1権威**。同じ役割の文書を2つ作らない。
- **リビング文書(R番号なし・正規名。常に最新化)**: `REPORT.md` (現状サマリ・最初に読む唯一の権威) / `PLAN.md` (計画) / `DECISIONS.md` (決定履歴)。
- **一次記録 `reports/E###-R###_*.md` (R番号あり・追記型)**: 各セッション/検証ごとの詳細な根拠・数値・図リンク。

## 実験のワークフロー

1. `experiments/_template/` を `experiments/E###_<topic>/` にコピーする(`/exp-new`)。
   テンプレはハーネスへの symlink なので **`cp -RL experiments/_template/. <dst>/`** と書く
   (`cp -R` だと symlink 自体が複製され、書き込みがテンプレを壊す)
2. `PLAN.md` に 実験ID / 目的・仮説・成功基準・関与リポジトリを書く
3. 着手時に `MANIFEST.md` へ 実験ID と関与リポジトリの commit SHA を記録する
   (`git -C ../<repo> rev-parse --short HEAD`)。再現性はこれで担保する
   (サブモジュールは使わない)
4. データは Drive の対応フォルダに置き、`MANIFEST.md` にパス・サイズ・取得日を記録する
5. `REPORT.md` にフロントマターを書き、`python3 tools/report_meta.py` で `experiments/INDEX.md` を生成する
6. **各セッション/検証の結末は一次記録 `reports/E###-R###_<YYYYMMDD>_<topic>.md`(フロントマター付き)に書き、`python3 tools/report_meta.py` で `reports/INDEX.md` を再生成する**
   (整合確認のみなら `python3 tools/report_meta.py --check`。pre-commit も同じ検査を回す)
   INDEX に載る記録(`REPORT.md`・`reports/*.md`)は**同じコミットで `git add` する**。INDEX はディスクから
   生成されるので、未追加の実験を抱えた PC で INDEX だけコミットすると行だけが他の PC に届く。`--check` はこれを止める
7. 区切りで **`REPORT.md`(現状サマリ)を最新の結論に更新**する(覆った結論を残さない。`/exp-checkpoint`)。
   `MANIFEST.md` / `PLAN.md`(長期なら `DECISIONS.md` も)が現実とずれていないか確認する。
   確定した恒久知識は KB へ昇格する(`/kb-promote`。任意)
8. **記録は区切りで commit して push する**。1台の PC にだけある記録は、ほかのマシンの
   セッションから見えない(未 push のまま採番が進み、E070・E079 が衝突した)。
   commit の前に origin を取り込み、**自分の作業で触ったファイルだけ**を commit する
   (ほかのセッションの未 commit の作業を巻き込まない)。
   セッション開始時に `tools/sync_status.py` が、origin との分岐・未 commit の量・origin に無い
   実験・番号の衝突を知らせる(`.claude/settings.json` の SessionStart フック。`./setup` が
   無いときだけ生成する。手で見るなら `python3 tools/sync_status.py`)。
   遅れているだけで安全なときは、同じフックが `git merge --ff-only` で**自動で取り込む**
   (新規起動と `/clear` のときだけ。条件と採らなかった案は
   [docs/conventions/multi-pc.md](docs/conventions/multi-pc.md)「origin の自動取り込み」)
9. **複数 PC では各 PC に常駐セッションを置き、全員が `ListAgents` に見えてから作業を始める**
   (`tools/peer_gate.py` が PreToolUse で強制。設定は `.lab-config.json` の `resident_sessions`)。
   正本: [docs/conventions/multi-pc.md](docs/conventions/multi-pc.md)

## 知見の昇格(tips → KB)

- **`tips/`** は現場知見の前段。挙動・不具合の発生機序(`mechanism-*.md`)と、
  再利用できる調査・解析のやり方(`method-*.md`)を、雑でよいので早く書く。
- **KB**(共有ナレッジベース)は蒸留された恒久知識。実験の結論が固まったら
  `/kb-promote` で昇格させ、昇格先を元レポートから逆リンクする。
- 昇格の基準は「**他の実験・他の人が前提として使えるまで確定したか**」。
  確定していない知見は tips とレポートに留め、KB に上げない。

## スクリプト規約(実行コード)

**実行環境は macOS を前提にする。** シェルスクリプトは `#!/bin/sh`(POSIX)で書き、
Python は `python3` で呼ぶ(macOS は `python` を提供しない)。PowerShell には依存しない
— 実験の再生成ランナーは `regenerate.sh`、ハーネスの道具は `tools/*.py` に揃える。

**スクリプトの中身は英語で書く**(コメント・出力メッセージとも)。日本語は
レポート / ログ / ドキュメント側に書き、実行コードには入れない。理由は 2 つ:

- 実行コードは環境をまたいで動く。ロケール・コンソールの文字コードに依存しない方が事故が少ない。
- 図のラベルやレポート本文と違い、**実行コードの読み手は開発者だけ**なので、
  日本語である利得が小さい。

例外は、図のラベル・レポートに埋める文字列など**成果物として人が読む文字列**。
これは日本語でよい(むしろ日本語が正しい)。

> この規約は「機械で強制しない」。以前は日本語 Windows の PowerShell 5.1 が
> BOM なし非ASCII を読めずクラッシュするのを pre-commit で弾いていたが、
> **実行環境を macOS に一本化したので撤去した**(2026-08-15)。
> 規律としては残すが、守らせるのはレビューであってゲートではない。

## 複数リポジトリにまたがる作業

- 横断検証のセッションは ② 記録層(ノート)で起動するのが基本。③ プロダクト repo から
  起動した場合も、記録は `tools/sidecar.py` がノート側へ振り分ける(③ は無変更のまま)。
- 隣接リポジトリの地図は親フォルダの `CLAUDE.md`(ワークスペース地図)を参照する。
- 横断作業で隣のリポジトリが必要になったら `/add-dir ../<repo>` を提案してよい。

