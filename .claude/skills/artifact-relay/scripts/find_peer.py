#!/usr/bin/env python3
"""Artifact の公開を頼めそうな、この PC のセッションを並べる(読み取りだけ)。

使い方: python3 find_peer.py [ページの絶対パス] [--json]
パスを渡すと、最後に「送る」か「ユーザーに貼ってもらう」かと、貼る1文を出す。
見るもの: ~/.claude/sessions/*.json の名前・版・状態と、会話記録にある権限モードと Artifact の使用歴。
一番の手がかりは「いま動いているそのプロセスが、起動してから Artifact を使ったか」。起動方法(cli / sdk-cli)では決まらない。
鍵(*.key)と会話の本文は読み出さない。順位は目安で、受け手に Artifact ツールがあるかは受け手の返事で確かめる。
"""
import datetime, glob, json, os, sys, time

HOME = os.path.expanduser("~/.claude")


def alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except PermissionError:
        return True
    except (OSError, TypeError):
        return False


def scan():
    """会話記録ごとに、題名・最後の権限モード・Artifact を使った時刻(秒)。/clear すると記録は変わるので題名でもつなぐ。"""
    out = {}
    for path in glob.glob(f"{HOME}/projects/*/*.jsonl"):
        title = mode = used = None
        with open(path, encoding="utf-8", errors="ignore") as f:
            for line in f:
                if not any(k in line for k in ('"permissionMode"', '"Artifact"', '"customTitle"', '"agentName"')):
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                mode, title = d.get("permissionMode") or mode, d.get("customTitle") or d.get("agentName") or title
                msg = d.get("message")
                content = msg.get("content") if isinstance(msg, dict) else None
                if isinstance(content, list) and any(isinstance(c, dict) and c.get("type") == "tool_use" and c.get("name") == "Artifact" for c in content):
                    used = d.get("timestamp") or used
        sec = datetime.datetime.fromisoformat(used.replace("Z", "+00:00")).timestamp() if used else None
        out[os.path.basename(path)[:-6]] = dict(title=title, mode=mode, used=sec)
    return out


def ancestors():
    """自分のセッションを見つけるための、親プロセスの番号。"""
    out, pid = set(), os.getpid()
    for _ in range(12):
        out.add(pid)
        try:
            pid = int(os.popen(f"ps -o ppid= -p {pid}").read().strip() or 0)
        except ValueError:
            break
        if pid <= 1:
            break
    return out


def decide(rows, page):
    """送ってよいのは、実績があり、権限モードが自分と同じ相手だけ。それ以外は本人に貼ってもらう。"""
    paste = f"`{page}` を、内容を変えずに非公開の Artifact として公開して"
    proven = [r for r in rows if r["artifact_used"]]
    same = [r for r in proven if r["same_mode"]]
    if same:
        return dict(action="send", to=same[0]["name"], paste=paste, why=f"{same[0]['name']} は実績があり、モードも同じ")
    if proven:
        return dict(action="paste", to=proven[0]["name"], paste=paste, why=f"{proven[0]['name']} は実績があるが、モードが違うので送っても承認待ちで止まる")
    return dict(action="paste", to=None, paste=paste, why="Artifact を使った実績のあるセッションが動いていない")


def selftest():
    row = lambda n, used, same: dict(name=n, artifact_used=used, same_mode=same)
    cases = [([row("a", None, True), row("b", "2026-01-01", True)], ("send", "b")), ([row("a", None, True), row("b", "2026-01-01", False)], ("paste", "b")),
             ([row("a", None, True)], ("paste", None)), ([], ("paste", None))]
    bad = [(want, got) for rows, want in cases for got in [decide(rows, "/x.html")] if (got["action"], got["to"]) != want or "/x.html" not in got["paste"]]
    print("selftest:", "PASS" if not bad else f"FAIL {bad}")
    sys.exit(bool(bad))


def main():
    if "--selftest" in sys.argv:
        selftest()
    mine, logs, rows, me = ancestors(), scan(), [], None
    for path in glob.glob(f"{HOME}/sessions/*.json"):
        try:
            with open(path, encoding="utf-8") as f:
                s = json.load(f)
        except (OSError, ValueError):
            continue
        if not alive(s.get("pid")):
            continue
        name, start = s.get("name"), (s.get("startedAt") or 0) / 1000
        uses = [v["used"] for k, v in logs.items() if v["used"] and v["used"] >= start and (k == s.get("sessionId") or (name and v["title"] == name))]
        row = dict(name=name, version=s.get("version"), mode=logs.get(s.get("sessionId"), {}).get("mode"), status=s.get("status"),
                   artifact_used=time.strftime("%Y-%m-%d", time.localtime(max(uses))) if uses else None)
        if s.get("pid") in mine:
            me = row
        else:
            rows.append(row)
    for r in rows:
        r["same_mode"] = bool(me and me["mode"]) and r["mode"] == me["mode"]
        like_me = bool(me) and r["version"] == me["version"] and not r["artifact_used"]
        r["score"] = 8 * bool(r["artifact_used"]) + 2 * r["same_mode"] + (r["status"] == "idle") - 4 * like_me
        r["note"] = ("実績あり" if r["artifact_used"] else "自分と同じ版で実績なし: たぶん無い" if like_me else "実績なし: 分からない") + (
            "" if r["same_mode"] else " / モード違い: 送らない(貼ってもらう)")
    rows.sort(key=lambda r: -r["score"])
    page = next((a for a in sys.argv[1:] if not a.startswith("--")), None)
    if page and not os.path.isfile(page):
        sys.exit(f"ページが無い: {page}")
    how = decide(rows, os.path.abspath(page) if page else "<絶対パス>")
    if "--json" in sys.argv:
        print(json.dumps(dict(me=me, peers=rows, **how), ensure_ascii=False, indent=1))
        return
    print("自分:", me and f"{me['name']} / 版 {me['version']} / {me['mode']}")
    print("名前 | 版 | 権限モード | 状態 | 起動後に Artifact を使った日 | 見立て")
    for r in rows:
        print(" | ".join(str(r[k] or "-") for k in ("name", "version", "mode", "status", "artifact_used", "note")))
    print(f"\n判定: {how['action']} — {how['why']}")
    if how["action"] != "send":
        print(f"貼る所: {how['to'] or 'Artifact を使えるセッション'}\n貼る1文: {how['paste']}")


if __name__ == "__main__":
    main()
