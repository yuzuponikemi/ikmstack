#!/usr/bin/env python3
"""Check a segmentation (segment.py output) for conversion leftovers, before translating.

Usage (from the work dir):
  python -I -X utf8 <skill>/scripts/check_units.py                 # every data/*.src.jsonl
  python -I -X utf8 <skill>/scripts/check_units.py ch03 ch04       # data/<ch>.src.jsonl
  python -I -X utf8 <skill>/scripts/check_units.py path/x.src.jsonl

Per chapter it counts, and lists by unit id:
  symbol  units with no letter or digit at all (a marker-only line that became "[")
  tex     TeX left in running text: commands (\\begin, \\hline, \\textbf{...}), column
          specifications (c|l, {lcr}, p{3cm}), table cell separators (&) and row ends (\\\\)

Not findings: code and image units, inline code and formulas (kept as TeX on purpose, shown as
MathML by texmath.py), URLs, a symbol alone in a table cell ("-", "?"), and "&" in prose
("R&D", "Smith & Sons"). A lone "a & b" with no other trace of a table looks like prose and is
not reported.

Exit code: 0 no findings, 1 findings, 2 nothing to check (missing or empty input).
"""
import glob
import json
import os
import re
import sys

# Parts of a unit that may legitimately hold TeX. They are replaced by a letter, so that a unit
# made only of a formula still counts as having content.
KEEP = re.compile(
    r"(?P<tick>`+)(?!`).+?(?<!`)(?P=tick)(?!`)"   # inline code, including `$formula$`
    r"|\$\$.+?\$\$"                               # display formula
    r"|<math\b.*?</math>", re.S)
LINK_TARGET = re.compile(r"\]\([^)\s]*\)")
URL = re.compile(r"https?://\S+")

# Commands that take no argument; the look-behind keeps Windows paths (C:\item) out.
BARE = ("hline|toprule|midrule|bottomrule|centering|raggedright|raggedleft|noindent|item|newline|"
        "linebreak|pagebreak|newpage|clearpage|textwidth|linewidth|columnwidth|footnotesize|"
        "scriptsize|small|quad|qquad|hfill|vfill|par")
SEP = r"(?<![&\\])&(?!&)"          # one cell separator
APART = r"(?:(?<![\w&\\])&(?!&)|(?<![&\\])&(?![\w&]))"   # the same, but not inside a word ("R&D")
CELL = r"[^&.,;:]{0,40}"           # a short cell without sentence punctuation
TEX = [
    ("command", re.compile(r"\\[A-Za-z]+\*?[{\[]")),
    ("command", re.compile(rf"(?<![A-Za-z_:.])\\(?:{BARE})(?![A-Za-z])")),
    ("escape", re.compile(r"\\[&%$#_{}]")),
    ("row end", re.compile(r"\\\\(?=\s|$|\[|\\)")),
    ("column spec", re.compile(r"(?<!\S)\|{0,2}[lcrX](?:\|{1,2}[lcrX])+\|{0,2}(?!\S)")),
    ("column spec", re.compile(r"\{\s*(?=[^}]*[lcrX|][^}]*[lcrX|])\|*[lcrX](?:[|\s]*[lcrX])*\|*\s*\}")),
    ("column spec", re.compile(r"\b[pmb]\{\s*[\d.]+\s*(?:cm|mm|in|pt|em|ex)\s*\}|@\{")),
    ("separator", re.compile(r"&\s+&|^\s*&\s|\s&\s*$")),                    # an empty cell
    ("separator", re.compile(rf"{SEP}\s*[-+]?\d[\d.]*\s*(?:&|\\\\|$)")),    # a numeric cell
    ("separator", re.compile(rf"{APART}{CELL}{APART}{CELL}{APART}")),       # four short cells or more
    ("separator", re.compile(r"(?<!\S)[^\s&=?]+(?:&[^\s&=?]+){3,}")),      # the same without spaces
]


def symbol_only(unit):
    text = unit["text"]
    if unit["kind"] in ("code", "image") or not text.strip():
        return None
    rest = LINK_TARGET.sub("]", KEEP.sub("x", text))
    if re.search(r"[^\W_]", rest):
        return None
    if unit["kind"] == "cell" and not re.fullmatch(r"[\[\s]+", rest):
        return None                # "-", "?", "+/-" are real cell contents; "[" is not
    return rest.strip()[:20]


def tex_left(unit):
    if unit["kind"] in ("code", "image"):
        return None
    rest = URL.sub("x", LINK_TARGET.sub("]", KEEP.sub("x", unit["text"])))
    hits = {}
    for name, rx in TEX:
        m = rx.search(rest)
        if m:
            hits.setdefault(name, m.group(0).strip()[:20])
    return ", ".join(f"{k} {v!r}" for k, v in hits.items()) or None


def check(units):
    """[(rule, unit id, detail)] for one chapter's units."""
    out = []
    for u in units:
        for rule, fn in (("symbol", symbol_only), ("tex", tex_left)):
            d = fn(u)
            if d:
                out.append((rule, u["id"], d))
    return out


def main(argv):
    paths = [a if a.endswith(".jsonl") else f"data/{a}.src.jsonl" for a in argv] or sorted(glob.glob("data/*.src.jsonl"))
    if not paths:
        print("error: no data/*.src.jsonl here (run from the work dir)", file=sys.stderr)
        return 2
    total = {"symbol": 0, "tex": 0}
    n_units, bad_input = 0, False
    for p in paths:
        if not os.path.isfile(p):
            print(f"error: {p}: not found", file=sys.stderr)
            bad_input = True
            continue
        with open(p, encoding="utf-8") as f:
            units = [json.loads(line) for line in f if line.strip()]
        if not units:
            print(f"error: {p}: no units", file=sys.stderr)
            bad_input = True
            continue
        n_units += len(units)
        found = check(units)
        n = {r: sum(1 for x in found if x[0] == r) for r in total}
        for r in total:
            total[r] += n[r]
        name = os.path.basename(p).split(".")[0]
        print(f"{name}: {len(units)} units, symbol {n['symbol']}, tex {n['tex']}")
        for rule, uid, detail in found:
            print(f"  {rule:<6} {uid}  {ascii(detail) if rule == 'symbol' else detail}")
    print(f"total: {n_units} units, symbol {total['symbol']}, tex {total['tex']}")
    if bad_input:
        return 2
    return 1 if any(total.values()) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
