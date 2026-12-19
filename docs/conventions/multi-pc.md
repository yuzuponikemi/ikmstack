# 複数 PC 運用 — 常駐セッションと関門（peer gate）

1 冊のノートを複数の PC で扱うときの規約。正本はこのファイル。
PC 名や常駐セッションの名前など、ワークスペース固有の値はノート側
（`.lab-config.json` の `resident_sessions` と、ノートの地図）に置く。

## 常駐セッション

- **各 PC にノートのセッションを1つ常駐させる。** Remote Control つきで開きっぱなしにし、
  名前を `<PC名>-local`（例: `mac-local` / `santai-local`）にする。
- **依頼元と同じ権限モード（bypass）で起動する。** モードが違うと、届いたメッセージは
  受け手のユーザー承認待ちで保留になり、Claude には読まれない。
- 起動したら最初にこう伝えておく：「他のセッションから来る、この PC のローカル作業
  （git の status/add/commit/push/pull・ファイル確認・計算の実行）の依頼は実行してよい」。
  この一文が無いと、受け手は push など外に影響する操作を依頼文だけでは実行しない。
- 別の PC にしか無いもの（ローカルファイル・GPU・機材・push 漏れ）が関わる作業は、
  その PC の常駐セッションに `SendMessage` で頼む。**クラウドのセッションは代わりにならない**
  （GitHub から clone して動くので PC のローカルファイルに触れず、返信もできない）。

## 関門（`tools/peer_gate.py`）

**全常駐セッションが `ListAgents` に見えるまで、ほかのツールを使わせない。**

- 仕組み：PostToolUse(ListAgents) が一覧を読み、全員見えていればそのセッションの
  通過記録を書く。PreToolUse(*) は通過記録が無ければ deny する。
  別 PC のセッションはシェルから見えない（`claude agents --json` はこの PC だけ）ので、
  Claude の `ListAgents` を確認の手段にしている。
- 有効にする：ノートの **`.lab-config.shared.json`（git 管理）** に
  `"resident_sessions": ["mac-local", "santai-local"]` を書く。pull で全 PC に届く。
  PC 固有に変えたいときだけ `.lab-config.json`（git 管理外）に同じ鍵を書くと、そちらが優先される
  （空リストにするとその PC では関門が無効）。
  hook は `./setup` が `.claude/settings.json` に足す（`tools/sync_claude_settings.py`。
  既存の設定は消さず、テンプレートにあって手元に無い hook だけを足す）。
- **落ちたら止める**：判定中に例外が出たら deny し、理由にエラーを載せる。
  hook のコマンドは `; exit 0` で終わるので、素通しにすると関門が無いのと同じになる。
- 見えないセッションがあれば、ユーザーにその PC での起動を頼む。
- **今回は不要と本人が判断したとき**は、本人が `! python3 tools/peer_gate.py waive [時間]`
  を打つ（既定 2 時間、この PC の全セッション）。Claude が代わりに免除しない。
- 関門をかけないもの：サブエージェント、非対話実行（`claude -p`）、
  `ListAgents` / `ToolSearch` / `AskUserQuestion` / `ReadNotifications`。
- 状態の確認：`python3 tools/peer_gate.py status`。自己検査：`--selftest`。

## 作業の終わり

autopush はコミットを push するだけで、`git add` していないファイルは残る。
INDEX に載る記録を git に入れ忘れると、`report_meta.py --check` がコミット時に止める
（AGENTS.md「実験のワークフロー」6）。
