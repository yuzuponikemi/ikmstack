#!/usr/bin/env python3
"""Group a chapter's section batches (from `tx.py batch`) into assignment files for parallel
agents: data/<ch>.assign_<k>.json = {"chapter","batches","ids"}, each about --target words.
Usage: python -I make_assign.py <ch> [--target 4500]   (run from the experiment dir)"""
import argparse, json
ap = argparse.ArgumentParser(); ap.add_argument("ch"); ap.add_argument("--target", type=int, default=4500)
a = ap.parse_args()
src = {u["id"]: u for u in map(json.loads, open(f"data/{a.ch}.src.jsonl", encoding="utf-8"))}
batches = json.load(open(f"data/{a.ch}.batches.json", encoding="utf-8"))
w = lambda b: sum(len(src[i]["text"].split()) for i in b if src[i]["translate"])
total = sum(w(b) for b in batches)
n = max(1, round(total / a.target))
goal = total / n
groups, cur, cw = [], [], 0
for b in batches:
    if cur and cw + w(b) / 2 > goal and len(groups) < n - 1:
        groups.append(cur); cur, cw = [], 0
    cur.append(b); cw += w(b)
groups.append(cur)
# units no batch covers (e.g. a footnote referenced only from a code block) go to the last group
seen = {i for b in batches for i in b}
rest = [i for i in src if src[i]["translate"] and i not in seen]
if rest:
    groups[-1].append(rest)
for k, g in enumerate(groups):
    ids = [i for b in g for i in b]
    json.dump({"chapter": a.ch, "batches": g, "ids": ids}, open(f"data/{a.ch}.assign_{k}.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    print(f"{a.ch}.assign_{k}: {len(ids)} units, {sum(w(b) for b in g)} words")
