#!/usr/bin/env python3
"""peer_gate.py — 常駐セッション(他 PC の作業窓口)が見えるまで作業を始めさせない関門

複数 PC 運用では、各 PC に ikmnote の常駐セッション(例: mac-local / santai-local)を
Remote Control つきで開いておき、別 PC の作業(その PC にしか無いファイル・GPU・push 漏れ)は
そこへ SendMessage で頼む。その前提が崩れていると気づかずに作業を進めないよう、
**ListAgents で全常駐セッションが見えるまで、他のツールを使わせない**。

なぜ hook でなく ListAgents を使うか: シェルから見えるのはこの PC のセッションだけ
(`claude agents --json`)で、別 PC の Remote Control セッションは Claude の
ListAgents ツールにしか出てこない。そこで PostToolUse(ListAgents) が結果を読んで
セッションごとの通過記録を書き、PreToolUse(*) がそれを確かめる。

設定(記録層。どちらにも無ければ関門は無効):

  .lab-config.shared.json(git 管理。全 PC に pull で届く)  ← 通常はこちら
  .lab-config.json       (git 管理外。PC 固有の上書きが要るときだけ)

  "resident_sessions": ["mac-local", "santai-local"]

落ちたら止める(fail-closed): pre の判定中に例外が出たら deny し、理由にエラーを載せる。
hook のコマンドは `; exit 0` で終わるので、落ちたまま素通しにすると関門が無いのと同じになる
(santai の cp1252 で実際に起きた)。直せないときは本人が `waive` で外す。

使い方(hook からの呼び出しは .claude/settings.json.template を参照):

  python3 tools/peer_gate.py pre        # PreToolUse  — 未確認なら deny
  python3 tools/peer_gate.py post       # PostToolUse(ListAgents) — 全員見えたら通過記録
  python3 tools/peer_gate.py waive [時間] # 本人が一時的に関門を外す(既定 2 時間)。`! ` で打つ
  python3 tools/peer_gate.py status     # 設定と免除状態を表示
  python3 tools/peer_gate.py --selftest

関門が開かない例外(誤って作業を止めないため):
  * `resident_sessions` が未設定 / .lab-config.json が無い
  * サブエージェントの呼び出し(hook 入力に agent_id がある)— 親が確認済みのはず
  * 非対話実行(`claude -p` 等。CLAUDE_CODE_ENTRYPOINT が sdk-*)— ベンチ・スクリプト用
  * 本人の免除中(waive)
  * ListAgents / ToolSearch / AskUserQuestion / ReadNotifications — 確認と相談に要る
"""
from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path

STATE_DIR = Path(os.environ.get("IKM_PEER_GATE_DIR", Path.home() / ".cache" / "ikmstack" / "peer-gate"))
ALWAYS_ALLOWED = {"ListAgents", "ToolSearch", "AskUserQuestion", "ReadNotifications"}
WAIVE_FILE = "waive-until"


def load_required(cwd: Path) -> list[str]:
    """resident_sessions を読む。PC 固有の .lab-config.json に鍵があればそれを優先し、
    無ければ git 管理の .lab-config.shared.json を使う。"""
    for d in [cwd, *cwd.parents]:
        local, shared = d / ".lab-config.json", d / ".lab-config.shared.json"
        if not (local.is_file() or shared.is_file()):
            continue
        for cfg in (local, shared):
            if not cfg.is_file():
                continue
            data = json.loads(cfg.read_text(encoding="utf-8"))  # 壊れた設定は例外のまま上げる
            if "resident_sessions" in data:
                return [str(n) for n in (data["resident_sessions"] or []) if str(n).strip()]
        return []
    return []


def waived() -> float | None:
    """免除の期限(epoch 秒)。免除中でなければ None。"""
    try:
        until = float((STATE_DIR / WAIVE_FILE).read_text().strip())
    except (OSError, ValueError):
        return None
    return until if until > time.time() else None


def marker(session_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "_", session_id or "unknown")
    return STATE_DIR / safe


def visible_names(listing: str) -> set[str]:
    """ListAgents の出力から、見えているセッション名(自分自身を含む)を取り出す。"""
    names = set()
    m = re.search(r"This session is (.+?) \[[0-9a-f]+\]", listing)
    if m:
        names.add(m.group(1).strip())
    for line in listing.splitlines():
        m = re.match(r"\s*(.+?) \[[0-9a-f]+\]\s+·", line)
        if m:
            names.add(m.group(1).strip())
    return names


def _response_text(resp) -> str:
    if isinstance(resp, str):
        return resp
    if isinstance(resp, list):
        return "\n".join(_response_text(x) for x in resp)
    if isinstance(resp, dict):
        # 実物の ListAgents は {"listing": "..."}(2026-12-19 に hook 入力で確認)。
        # キー名が変わっても拾えるよう、値をすべて連結して読む。
        return "\n".join(_response_text(v) for v in resp.values())
    return str(resp)


def _exempt(data: dict) -> bool:
    if data.get("agent_id"):
        return True
    if os.environ.get("CLAUDE_CODE_ENTRYPOINT", "").startswith("sdk"):
        return True
    return waived() is not None


def decide_pre(data: dict, required: list[str]) -> str | None:
    """deny の理由を返す。通すなら None。"""
    if not required or data.get("tool_name") in ALWAYS_ALLOWED or _exempt(data):
        return None
    if marker(data.get("session_id", "")).exists():
        return None
    names = " / ".join(required)
    return (
        f"作業を始める前に、常駐セッション({names})が見えるかを確認してください。"
        "ListAgents を呼ぶと自動で確認され、全員見えればこの関門は開きます。"
        "見えないセッションがあれば、ユーザーにその PC での起動(Remote Control つき・bypass モード)を頼むこと。"
        "ユーザーが今回は不要と判断した場合は、本人に `! python3 tools/peer_gate.py waive` を実行してもらう"
        "(Claude が代わりに免除しない)。正本: ikmstack docs/conventions/multi-pc.md"
    )


def handle_post(data: dict, required: list[str]) -> str | None:
    """通過記録を書く。不足があれば Claude に渡す追記文を返す。"""
    if not required:
        return None
    seen = visible_names(_response_text(data.get("tool_response", "")))
    missing = [n for n in required if n not in seen]
    if missing:
        return (
            f"常駐セッションのうち {', '.join(missing)} が見えません。作業の関門は閉じたままです。"
            "ユーザーにその PC で ikmnote のセッションを Remote Control つき・bypass モードで起動し、"
            f"名前を {', '.join(missing)} にするよう頼んでください。起動後にもう一度 ListAgents を呼ぶ。"
            "今回は不要とユーザーが判断したら、本人に `! python3 tools/peer_gate.py waive` を打ってもらう。"
        )
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    marker(data.get("session_id", "")).write_text(time.strftime("%Y-%m-%dT%H:%M:%S") + "\n")
    return None


def _read_stdin() -> dict:
    try:
        return json.loads(sys.stdin.read() or "{}")
    except ValueError:
        return {}


def _selftest() -> int:
    failures: list[str] = []
    # 自己検査は「対話セッションで関門が働くか」を見る。SDK 実行(CLAUDE_CODE_ENTRYPOINT=sdk-*)の
    # 中から走らせると免除が効いて「未確認なのに通った」と誤って落ちるので、検査の間だけ外す。
    saved_entry = os.environ.pop("CLAUDE_CODE_ENTRYPOINT", None)
    try:
        return _selftest_body(failures)
    finally:
        if saved_entry is not None:
            os.environ["CLAUDE_CODE_ENTRYPOINT"] = saved_entry


def _selftest_body(failures: list[str]) -> int:
    import tempfile

    global STATE_DIR
    listing = (
        "This session is mac-1 [5b55d6] — the name other sessions use\n\n"
        "Peer sessions (3):\n"
        "  mac-local [37af6b]  ·  interactive  ·  idle  ·  started 44s ago\n"
        "  santai-local [1018e2]  ·  Remote Control  ·  idle\n"
        "  わたしの mbti は? [aff1e8]  ·  Remote Control  ·  idle\n"
    )
    req = ["mac-local", "santai-local"]
    with tempfile.TemporaryDirectory() as tmp:
        STATE_DIR = Path(tmp)
        base = {"session_id": "s1", "tool_name": "Bash"}
        if decide_pre(base, req) is None:
            failures.append("未確認なのに Bash が通った")
        if decide_pre({**base, "tool_name": "ListAgents"}, req) is not None:
            failures.append("ListAgents が止められた")
        if decide_pre({**base, "agent_id": "a1"}, req) is not None:
            failures.append("サブエージェントが止められた")
        if decide_pre(base, []) is not None:
            failures.append("設定が無いのに止められた")
        miss = handle_post({"session_id": "s1", "tool_response": listing.replace("santai-local", "x")}, req)
        if not miss or "santai-local" not in miss or decide_pre(base, req) is None:
            failures.append("santai-local 不在を検出できなかった / 関門が開いた")
        if handle_post({"session_id": "s1", "tool_response": [{"type": "text", "text": listing}]}, req):
            failures.append("全員見えているのに不足と判定した(list 形)")
        if handle_post({"session_id": "s5", "tool_response": {"listing": listing}}, req):
            failures.append("全員見えているのに不足と判定した(実物の {listing} 形)")
        if decide_pre(base, req) is not None:
            failures.append("確認後も止められた")
        if decide_pre({**base, "session_id": "s2"}, req) is None:
            failures.append("別セッションに通過記録が漏れた")
        (Path(tmp) / WAIVE_FILE).write_text(str(time.time() + 60))
        if decide_pre({**base, "session_id": "s3"}, req) is not None:
            failures.append("免除中なのに止められた")
        self_listing = "This session is santai-local [1018e2] — x\n  mac-local [37af6b]  ·  interactive  ·  idle\n"
        if handle_post({"session_id": "s4", "tool_response": self_listing}, req):
            failures.append("自分自身が常駐セッションのとき不足と判定した")
        (Path(tmp) / WAIVE_FILE).unlink()
        os.environ["CLAUDE_CODE_ENTRYPOINT"] = "sdk-cli"
        if decide_pre({**base, "session_id": "s6"}, req) is not None:
            failures.append("SDK 実行(sdk-*)なのに止められた")
        del os.environ["CLAUDE_CODE_ENTRYPOINT"]
    failures += _selftest_cp1252()
    for f in failures:
        print(f"FAIL: {f}", file=sys.stderr)
    if failures:
        return 1
    print("--selftest: peer_gate の検査すべて期待どおり(cp1252 の入出力を含む)")
    return 0


def _force_utf8() -> None:
    """hook の入出力を UTF-8 に固定する。

    Windows の Python は stdin/stdout が cp1252 になり、ListAgents の「·」が化けて名前を
    拾えず、deny の JSON を書く print も UnicodeEncodeError で落ちる。hook のコマンドは
    `; exit 0` で終わるので落ちても気づけず、**関門が開いたままになる**(santai で再現、2026-12-19)。
    """
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")  # type: ignore[attr-defined]
        except (AttributeError, ValueError):
            pass


def _selftest_cp1252() -> list[str]:
    """cp1252 の入出力でも pre が deny を出し、post が通過記録を書くかを別プロセスで確かめる。"""
    import subprocess
    import tempfile

    failures = []
    listing = "This session is mac-1 [5b55d6] — x\n  mac-local [37af6b]  ·  interactive\n  santai-local [1018e2]  ·  Remote Control\n"
    with tempfile.TemporaryDirectory() as tmp:
        nb = Path(tmp) / "nb"
        nb.mkdir()
        (nb / ".lab-config.json").write_text('{"resident_sessions": ["mac-local", "santai-local"]}', encoding="utf-8")
        env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0",
               "CLAUDE_PROJECT_DIR": str(nb), "IKM_PEER_GATE_DIR": str(Path(tmp) / "state")}
        env.pop("CLAUDE_CODE_ENTRYPOINT", None)

        def run(mode: str, payload: dict) -> subprocess.CompletedProcess:
            return subprocess.run([sys.executable, __file__, mode],
                                  input=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                  capture_output=True, env=env)

        r = run("pre", {"session_id": "w", "tool_name": "Bash"})
        if r.returncode != 0 or b'"deny"' not in r.stdout:
            failures.append(f"cp1252: pre が deny を出せなかった (rc={r.returncode}) {r.stderr[-200:]!r}")
        r = run("post", {"session_id": "w", "tool_name": "ListAgents", "tool_response": {"listing": listing}})
        if r.returncode != 0 or not (Path(tmp) / "state" / "w").exists():
            failures.append(f"cp1252: post が通過記録を書けなかった (rc={r.returncode}) {r.stderr[-200:]!r}")
        r = run("pre", {"session_id": "w", "tool_name": "Bash"})
        if r.returncode != 0 or r.stdout.strip():
            failures.append("cp1252: 通過記録の後も pre が止めた")
        # 設定の読み分け: shared だけ / local が上書き / 壊れた設定は止める側
        (nb / ".lab-config.json").unlink()
        (nb / ".lab-config.shared.json").write_text('{"resident_sessions": ["a-local"]}', encoding="utf-8")
        if load_required(nb) != ["a-local"]:
            failures.append(f"shared の resident_sessions を読めなかった: {load_required(nb)}")
        (nb / ".lab-config.json").write_text('{"resident_sessions": []}', encoding="utf-8")
        if load_required(nb) != []:
            failures.append("local の上書き(空=無効)が効かなかった")
        (nb / ".lab-config.json").write_text('{"resident_sessions": [', encoding="utf-8")
        r = run("pre", {"session_id": "z", "tool_name": "Bash"})
        if b'"deny"' not in r.stdout or "落ちました".encode() not in r.stdout:
            failures.append(f"壊れた設定で fail-closed にならなかった: {r.stdout[:200]!r}")
        r = run("pre", {"session_id": "z", "tool_name": "ListAgents"})
        if r.stdout.strip():
            failures.append("壊れた設定で ListAgents まで止めた")
    return failures


def main(argv: list[str]) -> int:
    _force_utf8()
    cmd = argv[0] if argv else "status"
    if cmd == "--selftest":
        return _selftest()
    cwd = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd())

    if cmd == "pre":
        try:
            data = _read_stdin()
            if data.get("tool_name") in ALWAYS_ALLOWED:
                return 0
            reason = decide_pre(data, load_required(cwd))
        except Exception as e:  # fail-closed: 判定できないなら止める
            if waived() is not None:
                return 0
            reason = (f"peer_gate.py が判定中に落ちました({type(e).__name__}: {e})。"
                      "関門は止める側に倒しています。ユーザーに伝え、直すまでの間は本人に "
                      "`! python3 tools/peer_gate.py waive` を打ってもらってください。")
        if reason:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "deny",
                "permissionDecisionReason": reason,
            }}, ensure_ascii=False))
        return 0
    if cmd == "post":
        try:
            note = handle_post(_read_stdin(), load_required(cwd))
        except Exception as e:
            note = f"peer_gate.py post が落ちました({type(e).__name__}: {e})。通過記録は書けていません。ユーザーに伝えてください。"
        if note:
            print(json.dumps({"hookSpecificOutput": {
                "hookEventName": "PostToolUse",
                "additionalContext": note,
            }}, ensure_ascii=False))
        return 0
    if cmd == "waive":
        hours = float(argv[1]) if len(argv) > 1 else 2.0
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        until = time.time() + hours * 3600
        (STATE_DIR / WAIVE_FILE).write_text(str(until))
        print(f"peer gate: {time.strftime('%H:%M', time.localtime(until))} まで免除(この PC の全セッション)")
        return 0
    if cmd == "status":
        required = load_required(cwd)
        w = waived()
        print(f"resident_sessions: {required or '(未設定 → 関門は無効)'}")
        print(f"waive: {time.strftime('%Y-%m-%d %H:%M', time.localtime(w)) + ' まで' if w else 'なし'}")
        print(f"state dir: {STATE_DIR}")
        return 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
