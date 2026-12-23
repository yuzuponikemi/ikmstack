"""Selftest for sync_status.py's auto fast-forward (run: python3 tools/sync_status.py --selftest).

Each case builds a scratch origin + two clones, pushes two commits from the second
clone (edit shared.txt, add new.txt), then runs sync_status.py --hook in the first
clone as a separate process — the way Claude Code runs it: SessionStart JSON on
stdin and cp1252 stdio (a same-process call would not catch encoding failures).
The user's global/system git config is isolated so their hooks and settings stay out.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path


def run_selftest(script: Path) -> int:
    fails: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)
        (td / "gitconfig").write_text("", encoding="utf-8")
        env = {**os.environ, "PYTHONIOENCODING": "cp1252", "GIT_CONFIG_GLOBAL": str(td / "gitconfig"),
               "GIT_CONFIG_NOSYSTEM": "1", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.invalid",
               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.invalid"}

        def g(repo: Path, *args: str) -> str:
            r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                               encoding="utf-8", env=env)
            if r.returncode != 0:
                raise RuntimeError(f"git {' '.join(args)}: {r.stderr.strip()}")
            return r.stdout

        def commit(repo: Path, path: str, text: str) -> None:
            (repo / path).write_text(text, encoding="utf-8")
            g(repo, "add", "-A")
            g(repo, "commit", "--no-verify", "-qm", f"edit {path}")

        def fixture(name: str) -> Path:
            base = td / name
            base.mkdir()
            origin, a, b = base / "origin.git", base / "a", base / "b"
            g(base, "init", "-q", "--bare", "-b", "main", str(origin))
            g(base, "clone", "-q", str(origin), str(a))
            g(a, "symbolic-ref", "HEAD", "refs/heads/main")
            commit(a, "shared.txt", "v1\n")
            commit(a, "keep.txt", "k\n")
            g(a, "push", "-q", "-u", "origin", "main")
            g(base, "clone", "-q", str(origin), str(b))
            commit(b, "shared.txt", "v2\n")
            commit(b, "new.txt", "n\n")
            g(b, "push", "-q")
            return a

        def run(a: Path, source: str = "startup") -> tuple[str, int]:
            stdin = json.dumps({"session_id": "x", "hook_event_name": "SessionStart",
                                "source": source, "cwd": str(a)})
            r = subprocess.run([sys.executable, str(script), "--hook", "--harness-dir", str(a)],
                               cwd=a, input=stdin, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", env=env)
            out = r.stdout + r.stderr
            if r.returncode != 0 or "Traceback" in out or "sync_status error" in out:
                fails.append(f"crashed: {out.strip()[:300]}")
            return out, int(g(a, "rev-list", "--count", "HEAD..origin/main").strip())

        def expect(case: str, pulled: bool, out: str, behind: int, needle: str) -> None:
            ok = (behind == 0) == pulled and needle in out
            if not ok:
                fails.append(f"{case}: pulled={behind == 0} (want {pulled}), "
                             f"'{needle}' in output={needle in out}\n    {out.strip()}")

        a = fixture("clean")
        out, behind = run(a)
        expect("clean checkout", True, out, behind, "fast-forwarded 2 commit(s)")

        a = fixture("clear")
        out, behind = run(a, "clear")
        expect("source=clear", True, out, behind, "fast-forwarded")

        a = fixture("unrelated")
        (a / "keep.txt").write_text("local edit\n", encoding="utf-8")
        out, behind = run(a)
        expect("unrelated uncommitted edit", True, out, behind, "fast-forwarded")
        if (a / "keep.txt").read_text(encoding="utf-8") != "local edit\n":
            fails.append("unrelated uncommitted edit was not kept")

        a = fixture("overlap")
        (a / "shared.txt").write_text("local edit\n", encoding="utf-8")
        out, behind = run(a)
        expect("uncommitted edit on an incoming file", False, out, behind, "shared.txt")
        if (a / "shared.txt").read_text(encoding="utf-8") != "local edit\n":
            fails.append("uncommitted edit on an incoming file was touched")
        if g(a, "stash", "list").strip():
            fails.append("something was stashed")

        a = fixture("untracked")
        (a / "new.txt").write_text("mine\n", encoding="utf-8")
        out, behind = run(a)
        expect("untracked file that an incoming commit adds", False, out, behind, "new.txt")

        a = fixture("resume")
        out, behind = run(a, "resume")
        expect("source=resume", False, out, behind, "pull before starting work")

        a = fixture("diverged")
        commit(a, "local.txt", "l\n")
        out, behind = run(a)
        expect("diverged", False, out, behind, "DIVERGED")

        a = fixture("branch")
        g(a, "checkout", "-q", "-b", "feature")   # no upstream: falls back to origin/main
        out, behind = run(a)
        expect("not on main", False, out, behind, "not main")

        a = fixture("lock")
        (a / ".git" / "index.lock").write_text("", encoding="utf-8")
        out, behind = run(a)
        expect("index.lock present", False, out, behind, "index.lock")

        a = fixture("optout")
        (a / ".lab-config.json").write_text('{"auto_pull": false}', encoding="utf-8")
        out, behind = run(a)
        expect("auto_pull: false", False, out, behind, "pull before starting work")

    for f in fails:
        print(f"FAIL: {f}", file=sys.stderr)
    if fails:
        return 1
    print("--selftest: sync_status auto fast-forward — all 10 cases as expected")
    return 0
