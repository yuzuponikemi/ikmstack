#!/usr/bin/env python3
"""exp_id.py — experiment-ID numbering that sees origin, not just this checkout.

Why: numbering from `ls -d experiments/E*` alone collided twice (E070, E079) when
one PC kept experiments uncommitted while other machines pushed new ones. The
truth is the union of this checkout's directories and origin's tree.

Run from the notebook root (tools/ is a symlink to the harness):

  python3 tools/exp_id.py next              # git fetch, then print the next free ID (e.g. E082)
  python3 tools/exp_id.py check             # git fetch, list numbers used by >1 slug (exit 1 if any)
  python3 tools/exp_id.py check --staged    # pre-commit: block a staged NEW experiment whose
                                            # number origin already uses for another slug (no fetch)
  --offline                                 # skip the fetch (use the last-fetched origin ref)

Exit codes: 0 = OK / 1 = collision found / 2 = usage or git error.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

FETCH_TIMEOUT_S = 20


def _git(*args: str, timeout: float | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=timeout,
    )


def prefix(root: Path) -> str:
    cfg = root / ".lab-config.json"
    if cfg.exists():
        try:
            return json.loads(cfg.read_text(encoding="utf-8")).get("experiment_id_prefix", "E")
        except (OSError, ValueError):
            pass
    return "E"


def fetch(remote: str = "origin") -> str | None:
    """Best-effort fetch. Returns a warning string on failure (never raises)."""
    try:
        r = _git("fetch", "--quiet", remote, timeout=FETCH_TIMEOUT_S)
    except subprocess.TimeoutExpired:
        return f"git fetch {remote} timed out after {FETCH_TIMEOUT_S}s; using the last-fetched ref"
    if r.returncode != 0:
        return f"git fetch {remote} failed ({r.stderr.strip()[:200]}); using the last-fetched ref"
    return None


def remote_ref(remote: str = "origin") -> str | None:
    r = _git("symbolic-ref", "--quiet", "--short", f"refs/remotes/{remote}/HEAD")
    if r.returncode == 0 and r.stdout.strip():
        return r.stdout.strip()
    for cand in (f"{remote}/main", f"{remote}/master"):
        if _git("rev-parse", "--verify", "--quiet", cand).returncode == 0:
            return cand
    return None


def parse(names, pfx: str) -> dict[int, set[str]]:
    """{number: {dir names}} for names like E070_some-slug."""
    pat = re.compile(rf"^{re.escape(pfx)}(\d+)_[^/]+$")
    out: dict[int, set[str]] = {}
    for n in names:
        m = pat.match(n)
        if m:
            out.setdefault(int(m.group(1)), set()).add(n)
    return out


def local_ids(root: Path, pfx: str) -> dict[int, set[str]]:
    exp = root / "experiments"
    names = [p.name for p in exp.iterdir() if p.is_dir()] if exp.is_dir() else []
    return parse(names, pfx)


def remote_ids(ref: str | None, pfx: str) -> dict[int, set[str]]:
    if not ref:
        return {}
    r = _git("ls-tree", "--name-only", ref, "experiments/")
    if r.returncode != 0:
        return {}
    return parse([line.split("/", 1)[-1] for line in r.stdout.splitlines()], pfx)


def collisions(*maps: dict[int, set[str]]) -> dict[int, set[str]]:
    merged: dict[int, set[str]] = {}
    for m in maps:
        for k, v in m.items():
            merged.setdefault(k, set()).update(v)
    return {k: v for k, v in sorted(merged.items()) if len(v) > 1}


def fmt(pfx: str, n: int) -> str:
    return f"{pfx}{n:03d}"


def staged_new_dirs(pfx: str) -> set[str]:
    r = _git("diff", "--cached", "--name-only", "--diff-filter=A")
    pat = re.compile(rf"^experiments/({re.escape(pfx)}\d+_[^/]+)/")
    return {m.group(1) for line in r.stdout.splitlines() if (m := pat.match(line))}


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):  # Windows consoles default to cp1252/cp932
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("cmd", choices=["next", "check"])
    ap.add_argument("--offline", action="store_true", help="do not git fetch")
    ap.add_argument("--staged", action="store_true",
                    help="check only newly staged experiment dirs against origin (implies --offline)")
    ap.add_argument("--remote", default="origin")
    a = ap.parse_args(argv)

    root = Path.cwd()
    if _git("rev-parse", "--git-dir").returncode != 0:
        print("exp_id: not inside a git repository", file=sys.stderr)
        return 2
    pfx = prefix(root)

    if not (a.offline or a.staged):
        warn = fetch(a.remote)
        if warn:
            print(f"⚠ exp_id: {warn}", file=sys.stderr)
    ref = remote_ref(a.remote)
    if ref is None:
        print(f"⚠ exp_id: no {a.remote}/HEAD|main ref; numbering from this checkout only",
              file=sys.stderr)
    loc, rem = local_ids(root, pfx), remote_ids(ref, pfx)

    if a.cmd == "next":
        used = set(loc) | set(rem)
        nxt = (max(used) + 1) if used else 1
        print(fmt(pfx, nxt))
        col = collisions(loc, rem)
        if col:
            print(f"⚠ exp_id: existing collisions: "
                  + "; ".join(f"{fmt(pfx, k)}: {', '.join(sorted(v))}" for k, v in col.items()),
                  file=sys.stderr)
        return 0

    if a.staged:
        bad = []
        for d in sorted(staged_new_dirs(pfx)):
            n = int(re.match(rf"{re.escape(pfx)}(\d+)_", d).group(1))
            others = rem.get(n, set()) - {d}
            if others:
                bad.append(f"{d} (on {ref}: {', '.join(sorted(others))})")
        if bad:
            print("✗ exp_id: a new experiment reuses a number origin already has:", file=sys.stderr)
            for b in bad:
                print(f"    {b}", file=sys.stderr)
            print("  Renumber it to `python3 tools/exp_id.py next` before committing.",
                  file=sys.stderr)
            return 1
        return 0

    col = collisions(loc, rem)
    if not col:
        print(f"exp_id: no collisions (local {len(loc)} / {ref or 'no remote'} {len(rem)} numbers)")
        return 0
    print(f"✗ exp_id: {len(col)} number(s) used by more than one experiment:")
    for k, v in col.items():
        where = []
        for name in sorted(v):
            tags = [t for t, m in (("local", loc), (ref or "remote", rem)) if name in m.get(k, ())]
            where.append(f"{name} [{'+'.join(tags)}]")
        print(f"    {fmt(pfx, k)}: " + ", ".join(where))
    return 1


if __name__ == "__main__":
    sys.exit(main())
