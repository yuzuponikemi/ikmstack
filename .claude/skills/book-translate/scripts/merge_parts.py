#!/usr/bin/env python3
"""Merge part files (JSONL {"id","ja",...}) into one translation file, in source order.
First occurrence wins (glob order is reported); optional overlay files replace units.
Usage: python -I merge_parts.py <src.jsonl> <out.jsonl> <glob> [--overlay <glob>]"""
import argparse, glob, json
ap = argparse.ArgumentParser(); ap.add_argument("src"); ap.add_argument("out"); ap.add_argument("pattern")
ap.add_argument("--overlay"); a = ap.parse_args()
order = [json.loads(l)["id"] for l in open(a.src, encoding="utf-8") if l.strip()]
got, dup = {}, []
for p in sorted(glob.glob(a.pattern)):
    for l in open(p, encoding="utf-8"):
        if not l.strip(): continue
        r = json.loads(l)
        if r["id"] in got: dup.append(r["id"]); continue
        got[r["id"]] = r["ja"]
over = 0
if a.overlay:
    for p in sorted(glob.glob(a.overlay)):
        for l in open(p, encoding="utf-8"):
            if l.strip():
                r = json.loads(l); got[r["id"]] = r["ja"]; over += 1
with open(a.out, "w", encoding="utf-8", newline="\n") as f:
    for i in order:
        if i in got: f.write(json.dumps({"id": i, "ja": got[i]}, ensure_ascii=False) + "\n")
print(f"{len(got)} units -> {a.out}; duplicates ignored: {sorted(set(dup))}; overlaid: {over}")
