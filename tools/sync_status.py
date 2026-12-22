#!/usr/bin/env python3
"""sync_status.py — warn at session start when this checkout drifts from origin.

Why: one PC kept its notebook records uncommitted for weeks while other machines
pushed. The checkout diverged (1 ahead / 10 behind), held ~500 modified files and
8 experiments that never reached origin, and two experiment IDs collided (E070,
E079). Nobody noticed because nothing said so when a session started.

Checks (notebook = the cwd; harness = where tools/ resolves to, if different):
  - ahead / behind / diverged vs the upstream (or origin/main)
  - uncommitted tracked changes and untracked files (counts)
  - experiment dirs that exist here but not on origin (never pushed)
  - experiment-ID collisions between this checkout and origin (tools/exp_id.py)

Usage (from the notebook root):
  python3 tools/sync_status.py           # human report, always prints
  python3 tools/sync_status.py --hook    # SessionStart hook: silent when all is well
  --no-fetch                             # skip git fetch (faster, uses last-fetched refs)

Never modifies anything. Exit code is always 0 (a hook must not block a session).
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import exp_id  # noqa: E402  (sibling tool)

FETCH_TIMEOUT_S = 8      # session start must stay snappy
DIRTY_WARN = 20          # warn when this many paths are uncommitted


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


def repo_report(repo: Path, label: str, fetch: bool, dirty_warn: int = DIRTY_WARN) -> list[str]:
    out: list[str] = []
    if git(repo, "rev-parse", "--git-dir").returncode != 0:
        return out
    if fetch:
        try:
            r = git(repo, "fetch", "--quiet", "origin", timeout=FETCH_TIMEOUT_S)
            if r.returncode != 0:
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
            elif behind:
                out.append(f"{label}: {behind} commit(s) behind {up} — pull before starting work")
            elif ahead:
                out.append(f"{label}: {ahead} local commit(s) not pushed to {up}")
    st = git(repo, "status", "--porcelain", "--untracked-files=normal")
    lines = st.stdout.splitlines() if st.returncode == 0 else []
    mod = sum(1 for x in lines if not x.startswith("??"))
    unt = sum(1 for x in lines if x.startswith("??"))
    if mod + unt >= dirty_warn and (dirty_warn > 1 or mod):
        out.append(f"{label}: {mod} modified + {unt} untracked path(s) uncommitted "
                   f"(other machines cannot see them)")
    return out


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


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--hook", action="store_true", help="silent unless something needs attention")
    ap.add_argument("--no-fetch", action="store_true")
    a = ap.parse_args(argv)

    root = Path.cwd()
    issues: list[str] = []
    try:
        issues += repo_report(root, "notebook", not a.no_fetch)
        issues += notebook_extras(root)
        harness = Path(__file__).resolve().parent.parent
        if harness.resolve() != root.resolve():
            # ハーネスは全セッションが読むので、追跡中ファイルの未コミット変更は1件でも知らせる
            # (santai の ikmstack に別セッションの変更が17件溜まり、閾値20で黙っていた)。
            issues += repo_report(harness, f"harness ({harness.name})", not a.no_fetch, dirty_warn=1)
    except Exception as e:  # a status check must never break session start
        issues.append(f"sync_status error: {type(e).__name__}: {e}")

    if not issues:
        if not a.hook:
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
