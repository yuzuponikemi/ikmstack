#!/usr/bin/env python3
"""Integration step for the parallel run: per chapter, merge part files into A / B1 / B2,
apply the source-check fixes, settle chapter-level first mentions (fix_mentions.py) and run the
mechanical checks. Prints one summary line per chapter.
Usage (from the work dir): python -I -X utf8 <skill>/scripts/integrate.py ch03 ch04 ..."""
import json, os, subprocess, sys
S = os.path.dirname(os.path.abspath(__file__))

PY = [sys.executable, "-I", "-X", "utf8"]
run = lambda *a: subprocess.run(PY + list(a), capture_output=True, text=True, encoding="utf-8")
G = "data/book.glossary.json"
for ch in sys.argv[1:]:
    src = f"data/{ch}.src.jsonl"
    steps = [
        (f"{S}/merge_parts.py", src, f"data/{ch}.A.jsonl", f"data/A/{ch}_part_*.jsonl"),
        (f"{S}/merge_parts.py", src, f"data/{ch}.B1.jsonl", f"data/B/{ch}_rev_*.jsonl"),
        (f"{S}/merge_parts.py", src, f"data/{ch}.B2.jsonl", f"data/B/{ch}_rev_*.jsonl", "--overlay", f"data/B/{ch}_fix_*.jsonl"),
        (f"{S}/fix_mentions.py", src, f"data/{ch}.B2.jsonl", G, f"data/{ch}.B.jsonl"),
        (f"{S}/tx.py", "check", src, f"data/{ch}.B.jsonl", G, "--json", f"data/{ch}.B.check.json"),
    ]
    log = []
    for s in steps:
        r = run(*s)
        if r.returncode:
            print(f"{ch}: FAILED at {s[0]}: {r.stderr.strip()[-300:]}"); break
        log.append(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "")
    else:
        c = json.load(open(f"data/{ch}.B.check.json", encoding="utf-8"))
        nz = {k: len(v) for k, v in c.items() if isinstance(v, list) and v}
        issues = 0
        import glob
        for p in glob.glob(f"data/B/{ch}_issues_*.jsonl"):
            issues += sum(1 for l in open(p, encoding="utf-8") if l.strip())
        print(f"{ch}: check issues={issues}; mentions: {log[3]}; mechanical: {nz or 'all 0'}")
