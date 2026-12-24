#!/usr/bin/env python3
"""Integration step (orchestrator): make chapter-level first mentions consistent after
parallel translation. For each glossary term with first_mention == "併記", the first
occurrence in the chapter (source order) gets 訳語(English); later occurrences that carry
the parenthesised English (outside headings) get it removed.

Usage: python -I fix_mentions.py <src.jsonl> <tr.jsonl> <book.glossary.json> <out.jsonl>
Prints every edit; units where the Japanese rendering is not found are reported, not edited.
"""
import json, re, sys

src_p, tr_p, g_p, out_p = sys.argv[1:5]
load = lambda p: [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
src = load(src_p)
tr = {r["id"]: r["ja"] for r in load(tr_p)}
gloss = json.load(open(g_p, encoding="utf-8"))
sys.stdout.reconfigure(encoding="utf-8")
edits, skipped = 0, []
ch = src[0]["id"].rsplit("-", 1)[0]
for g in gloss:
    if g.get("first_mention") != "併記":
        continue
    if g.get("chapters") and ch not in g["chapters"]:
        continue   # a term is glossed only in the chapters that introduced it (book-wide words keep their plain sense elsewhere)
    en = g["en"].split(" (")[0]
    forms = g.get("en_forms") or [g["en"]]
    hits = [u for u in src if u["translate"] and u["id"] in tr
            and any(re.search(r"\b" + re.escape(f) + r"\b", u["text"], re.I) for f in forms)]
    if not hits:
        continue
    paren = re.compile(r"[(（]\s*" + re.escape(en) + r"\s*[)）]", re.I)
    # headings stay clean: drop the gloss there and put it at the first body occurrence instead
    for u in hits:
        if u["kind"] == "heading" and paren.search(tr[u["id"]]):
            tr[u["id"]] = paren.sub("", tr[u["id"]], count=1)
            print(f"remove {u['id']}: ({en}) [heading]"); edits += 1
    hits = [u for u in hits if u["kind"] != "heading"]
    if not hits:
        continue
    first = hits[0]["id"]
    # already glossed, perhaps with another form of the term ("fault-tolerant quantum computing" / "… computation")
    glossed = any(re.search(re.escape(g["ja"]) + r"\s*[(（]\s*" + re.escape(f), tr[first], re.I) for f in forms)
    if not glossed and not re.search(re.escape(en), tr[first], re.I):
        if g["ja"] in tr[first]:
            tr[first] = tr[first].replace(g["ja"], f"{g['ja']}({en})", 1)
            print(f"add    {first}: {g['ja']}({en})"); edits += 1
        else:
            skipped.append((first, g["en"], "rendering not found"))
    for u in hits[1:]:
        if paren.search(tr[u["id"]]):
            tr[u["id"]] = paren.sub("", tr[u["id"]], count=1)
            print(f"remove {u['id']}: ({en})"); edits += 1
with open(out_p, "w", encoding="utf-8", newline="\n") as f:
    for u in src:
        if u["id"] in tr:
            f.write(json.dumps({"id": u["id"], "ja": tr[u["id"]]}, ensure_ascii=False) + "\n")
print(f"{edits} edits; skipped: {skipped}")
