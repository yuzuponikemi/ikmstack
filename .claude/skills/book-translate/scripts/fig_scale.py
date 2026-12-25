#!/usr/bin/env python3
"""Measure how large the lettering inside each figure is, so that pages can show every figure with labels near the
body text size (render_html.py reads the result; the figure's width then follows the font size, not the line width).
Usage (from the work dir): python -X utf8 fig_scale.py <dir with the figure PDFs> [--images data/src/images]
Writes data/fig_em.json: {image file: figure width / median label size}. Figures whose lettering is outlines or pixels
cannot be measured: they are listed as LOOK. Put their value, read off the picture, in data/fig_em.manual.json (it wins).
A figure without a value keeps the old behavior (as wide as the text column)."""
import argparse, collections, json, os
import pymupdf

ap = argparse.ArgumentParser(); ap.add_argument("pdf"); ap.add_argument("--images", default="data/src/images")
A = ap.parse_args()
MIN = 20      # fewer characters than this are only the panel letters (a), (b)
man = json.load(open("data/fig_em.manual.json", encoding="utf-8")) if os.path.exists("data/fig_em.manual.json") else {}
out = {}
for f in sorted(os.listdir(A.images)):
    if f in man:
        out[f] = man[f]; continue
    pdf = os.path.join(A.pdf, os.path.splitext(f)[0] + ".pdf"); sizes = collections.Counter(); w = 0
    if os.path.exists(pdf):
        pg = pymupdf.open(pdf)[0]; w = pg.rect.width
        for b in pg.get_text("dict")["blocks"]:
            for l in b.get("lines", []):
                for s in l["spans"]: sizes[s["size"]] += len(s["text"].strip())
    n = sum(sizes.values())
    if n < MIN:
        print(f"LOOK {f}: {n} characters of text"); continue
    acc = 0
    for size in sorted(sizes):       # median over characters
        acc += sizes[size]
        if acc >= n / 2: break
    out[f] = round(w / size, 1)
json.dump(out, open("data/fig_em.json", "w", encoding="utf-8"), indent=1)
print(f"{len(out)} figures with a scale ({len(man)} by hand) -> data/fig_em.json")
