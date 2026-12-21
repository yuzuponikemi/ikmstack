#!/usr/bin/env python3
"""Print the Workflow args for assets/workflow.js, built from the files on disk so the
assignment list cannot drift from data/<ch>.assign_<k>.json (E091: a hand-written list left
one assignment out and named one that did not exist).
Chapters come from data/book.json "order" (part headings skipped); assignments are every
data/<ch>.assign_<k>.json, sorted by chapter order then k.
Usage (from the work dir): python -I make_args.py <briefs dir> [--only ch03 ch06 ...] [--skip-prep]"""
import argparse, glob, json, os, re
ap = argparse.ArgumentParser()
ap.add_argument("briefs"); ap.add_argument("--only", nargs="*"); ap.add_argument("--skip-prep", action="store_true")
a = ap.parse_args()
order = json.load(open("data/book.json", encoding="utf-8"))["order"]
chapters = [c for c in order if os.path.exists(f"data/{c}.src.jsonl")]
if a.only:
    chapters = [c for c in chapters if c in a.only]
assign = []
for c in chapters:
    ks = sorted(int(re.search(r"assign_(\d+)\.json$", f).group(1)) for f in glob.glob(f"data/{c}.assign_*.json"))
    if not ks:
        raise SystemExit(f"no data/{c}.assign_*.json — run make_assign.py {c} first")
    assign += [{"ch": c, "k": k} for k in ks]
out = {"work": os.path.abspath(".") + "/", "briefs": os.path.abspath(a.briefs) + "/", "chapters": chapters, "assign": assign}
if a.skip_prep:
    out["skipPrep"] = True
print(json.dumps(out, ensure_ascii=False))
