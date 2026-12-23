#!/usr/bin/env python3
"""sync_status.py — warn at session start when this checkout drifts from origin.

Why: one PC kept its notebook records uncommitted for weeks while other machines
pushed. The checkout diverged (1 ahead / 10 behind), held ~500 modified files and
8 experiments that never reached origin, and two experiment IDs collided (E070,
E079). Nobody noticed because nothing said so when a session started.

Checks (notebook = the cwd; harness = where tools/ resolves to, if different):
  - ahead / behind / diverged vs the upstream (or origin/main); when only behind,
    fast-forward if that is safe (see "Auto fast-forward" below)
  - uncommitted tracked changes and untracked files (counts)
  - experiment dirs that exist here but not on origin (never pushed)
  - experiment-ID collisions between this checkout and origin (tools/exp_id.py)

Auto fast-forward (2026-12-22): a warning alone left the harness 12 commits behind,
so the hook now runs `git merge --ff-only` itself — but only when nothing can be lost
or disturbed. All of these must hold, otherwise it reports why and leaves the repo:
  - the session is new (hook `source` is startup or clear; resume/compact is mid-work)
  - fetch succeeded, HEAD is on main/master, only behind (not ahead / diverged)
  - no merge/rebase/cherry-pick in progress and no index.lock
  - no incoming path is a modified or untracked file here (uncommitted work is the
    user's to review — never stash it; stash is shared by every session on the PC)
  - the fetch left enough of the hook's time budget (a kill mid-merge leaves a lock)
Never rebase, merge with a commit, stash or autostash. Opt out per notebook with
`"auto_pull": false` in .lab-config.json (PC-local) or .lab-config.shared.json.

Usage (from the notebook root):
  python3 tools/sync_status.py           # human report, always prints, never pulls
  python3 tools/sync_status.py --pull    # same, and fast-forward when safe
  python3 tools/sync_status.py --hook    # SessionStart hook: silent when all is well
  --no-fetch                             # skip git fetch (uses last-fetched refs; no pull)
  --selftest                             # check the fast-forward rules on scratch repos

Exit code is always 0 (a hook must not block a session).
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exp_id  # noqa: E402  (sibling tool)

FETCH_TIMEOUT_S = 8      # session start must stay snappy
DIRTY_WARN = 20          # warn when this many paths are uncommitted
PULL_BUDGET_S = 20       # PCs set up before 2026-12-22 kill the hook at 30 s; never start a merge late
PULL_SOURCES = {"startup", "clear"}   # resume / compact = a session already mid-work
IN_PROGRESS = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply",
               "index.lock")


def git(repo: Path, *args: str, timeout: float | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def upstream(repo: Path) -> str | None:
    r = git(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{u}")
    if r.returncode == 0 and r.stdout.strip():
        return r.stdout.strip()
    for cand in ("origin/main", "origin/master"):
        if git(repo, "rev-parse", "--verify", "--quiet", cand).returncode == 0:
            return cand
    return None


def dirty_paths(repo: Path) -> set[str]:
    """Modified, staged and untracked paths (both sides of a rename)."""
    r = git(repo, "status", "--porcelain=v1", "-z", "--untracked-files=all")
    parts = r.stdout.split("\0") if r.returncode == 0 else []
    out: set[str] = set()
    i = 0
    while i < len(parts):
        e = parts[i]
        i += 1
        if len(e) < 4:
            continue
        out.add(e[3:])
        if e[0] in "RC" and i < len(parts):   # -z puts the rename source in the next field
            out.add(parts[i])
            i += 1
    return out


def _names(repo: Path, *args: str) -> list[str] | None:
    r = git(repo, "diff", "--name-only", "-z", "--no-renames", *args)
    return [x for x in r.stdout.split("\0") if x] if r.returncode == 0 else None


def try_fast_forward(repo: Path, up: str, behind: int, fetched: bool, t0: float) -> tuple[bool, str]:
    """Fast-forward to `up` when it cannot lose or disturb anything. Returns (done, message)."""
    if not fetched:
        return False, "fetch did not succeed"
    br = git(repo, "symbolic-ref", "--quiet", "--short", "HEAD").stdout.strip()
    if br not in ("main", "master"):
        return False, f"HEAD is on {br or 'a detached commit'}, not main"
    for name in IN_PROGRESS:
        p = git(repo, "rev-parse", "--git-path", name).stdout.strip()
        if p and (repo / p).exists():
            return False, f"a git operation is in progress ({name})"
    incoming = _names(repo, f"HEAD..{up}")
    if incoming is None:
        return False, "could not list the incoming changes"
    clash = sorted(set(incoming) & dirty_paths(repo))
    if clash:
        more = f" and {len(clash) - 5} more" if len(clash) > 5 else ""
        return False, (f"incoming commits touch uncommitted file(s) here: {', '.join(clash[:5])}{more}. "
                       "Ask the user to review them (commit or discard); do not stash them")
    if time.monotonic() - t0 > PULL_BUDGET_S:
        return False, "fetch used up the session-start time budget"
    old = git(repo, "rev-parse", "--short", "HEAD").stdout.strip()
    r = git(repo, "merge", "--ff-only", "--quiet", up)
    if r.returncode != 0:
        err = (r.stderr.strip().splitlines() or ["no message"])[0]
        return False, f"git merge --ff-only refused ({err})"
    new = git(repo, "rev-parse", "--short", "HEAD").stdout.strip()
    msg = f"fast-forwarded {behind} commit(s) from {up} ({old}..{new}, {len(incoming)} file(s))"
    added = set(_names(repo, "--diff-filter=A", f"{old}..{new}") or [])
    if any(p == "setup" or p.startswith((".claude/agents/", ".claude/settings.json.template"))
           or (p.startswith(".claude/skills/") and p.endswith("/SKILL.md") and p in added)
           for p in incoming):
        msg += "; setup / skills / agents changed: ask the user to re-run ./setup"
    return True, msg


def repo_report(repo: Path, label: str, fetch: bool, dirty_warn: int = DIRTY_WARN,
                pull: bool = False, t0: float = 0.0) -> tuple[list[str], list[str]]:
    """(issues, notes): issues need attention; notes report what was done."""
    out: list[str] = []
    notes: list[str] = []
    if git(repo, "rev-parse", "--git-dir").returncode != 0:
        return out, notes
    fetched = False
    if fetch:
        try:
            r = git(repo, "fetch", "--quiet", "origin", timeout=FETCH_TIMEOUT_S)
            fetched = r.returncode == 0
            if not fetched:
                out.append(f"{label}: git fetch failed — the numbers below use the last-fetched origin")
        except subprocess.TimeoutExpired:
            out.append(f"{label}: git fetch timed out — the numbers below use the last-fetched origin")
    up = upstream(repo)
    if up:
        r = git(repo, "rev-list", "--left-right", "--count", f"HEAD...{up}")
        if r.returncode == 0:
            ahead, behind = (int(x) for x in r.stdout.split())
            if ahead and behind:
                out.append(f"{label}: DIVERGED from {up} ({ahead} local / {behind} remote commits)")
            elif behind and pull:
                done, msg = try_fast_forward(repo, up, behind, fetched, t0)
                if done:
                    notes.append(f"{label}: {msg}")
                else:
                    out.append(f"{label}: {behind} commit(s) behind {up}, not pulled automatically — {msg}")
            elif behind:
                out.append(f"{label}: {behind} commit(s) behind {up} — pull before starting work "
                           f"(`git -C {repo.as_posix()} pull --ff-only`)")
            elif ahead:
                out.append(f"{label}: {ahead} local commit(s) not pushed to {up}")
    st = git(repo, "status", "--porcelain", "--untracked-files=normal")
    lines = st.stdout.splitlines() if st.returncode == 0 else []
    mod = sum(1 for x in lines if not x.startswith("??"))
    unt = sum(1 for x in lines if x.startswith("??"))
    if mod + unt >= dirty_warn and (dirty_warn > 1 or mod):
        out.append(f"{label}: {mod} modified + {unt} untracked path(s) uncommitted "
                   f"(other machines cannot see them)")
    return out, notes


def notebook_extras(root: Path) -> list[str]:
    out: list[str] = []
    if not (root / "experiments").is_dir():
        return out
    pfx = exp_id.prefix(root)
    loc = exp_id.local_ids(root, pfx)
    ref = exp_id.remote_ref()
    rem = exp_id.remote_ids(ref, pfx)
    if ref:
        rem_names = {n for v in rem.values() for n in v}
        missing = sorted(n for v in loc.values() for n in v if n not in rem_names)
        if missing:
            out.append(f"notebook: {len(missing)} experiment(s) not on {ref}: " + ", ".join(missing))
    col = exp_id.collisions(loc, rem)
    if col:
        out.append("notebook: experiment-ID collision(s): " + "; ".join(
            f"{exp_id.fmt(pfx, k)} = {', '.join(sorted(v))}" for k, v in col.items()))
    return out


def auto_pull_enabled(cwd: Path) -> bool:
    """`auto_pull` from .lab-config.json (PC-local, wins) or .lab-config.shared.json; default on."""
    for d in [cwd, *cwd.parents]:
        local, shared = d / ".lab-config.json", d / ".lab-config.shared.json"
        if not (local.is_file() or shared.is_file()):
            continue
        for cfg in (local, shared):
            if cfg.is_file():
                data = json.loads(cfg.read_text(encoding="utf-8"))  # broken config raises; caller reports
                if "auto_pull" in data:
                    return bool(data["auto_pull"])
        return True
    return True


def hook_source() -> str:
    """SessionStart's `source` (startup / resume / clear / compact) from the hook's stdin."""
    try:
        return str(json.loads(sys.stdin.read() or "{}").get("source", ""))
    except (ValueError, AttributeError, OSError):
        return ""


def main(argv=None) -> int:
    t0 = time.monotonic()
    for stream in (sys.stdin, sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--hook", action="store_true", help="silent unless something needs attention")
    ap.add_argument("--pull", action="store_true",
                    help="fast-forward when safe (the hook does this on startup/clear)")
    ap.add_argument("--no-fetch", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    ap.add_argument("--harness-dir", help=argparse.SUPPRESS)   # selftest: keep the real harness out
    a = ap.parse_args(argv)
    if a.selftest:
        from sync_status_selftest import run_selftest
        return run_selftest(Path(__file__).resolve())

    root = Path.cwd()
    issues: list[str] = []
    notes: list[str] = []
    try:
        pull = a.pull
        if a.hook and not pull and hook_source() in PULL_SOURCES:
            try:
                pull = auto_pull_enabled(root)
            except Exception as e:  # unreadable config: say so and do not pull
                issues.append(f"auto-pull skipped: cannot read .lab-config: {type(e).__name__}: {e}")
        fetch = not a.no_fetch
        i, n = repo_report(root, "notebook", fetch, pull=pull, t0=t0)
        issues, notes = issues + i, notes + n
        issues += notebook_extras(root)
        harness = Path(a.harness_dir) if a.harness_dir else Path(__file__).resolve().parent.parent
        if harness.resolve() != root.resolve():
            # ハーネスは全セッションが読むので、追跡中ファイルの未コミット変更は1件でも知らせる
            # (santai の ikmstack に別セッションの変更が17件溜まり、閾値20で黙っていた)。
            i, n = repo_report(harness, f"harness ({harness.name})", fetch, dirty_warn=1,
                               pull=pull, t0=t0)
            issues, notes = issues + i, notes + n
    except Exception as e:  # a status check must never break session start
        issues.append(f"sync_status error: {type(e).__name__}: {e}")

    if notes:
        print("sync_status — pulled from origin (fast-forward only):")
        for n in notes:
            print(f"  - {n}")
        print("  Mention this to the user in one line.")
    if not issues:
        if not a.hook and not notes:
            print("sync_status: in sync with origin, nothing uncommitted beyond the threshold")
        return 0
    print("⚠ sync_status — this checkout has drifted from origin:")
    for i in issues:
        print(f"  - {i}")
    print("  Tell the user before doing other work. Integrate origin (fetch + rebase/merge) "
          "before committing; commit only the files your task touched; never sweep other "
          "sessions' uncommitted work into your commit. Renumber colliding experiments with "
          "`python3 tools/exp_id.py next`.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
