#!/usr/bin/env python3
"""Convert a LaTeX-typeset book PDF into per-chapter HTMLBook-style HTML that segment.py reads.

Written for Lee & Seshia, *Introduction to Embedded Systems* (pdfTeX, Nimbus/CM fonts) and kept
generic where cheap. Needs PyMuPDF (`pip install pymupdf`).

Usage:
  python -I -X utf8 pdf2htmlbook.py book.pdf <W>/data/src --plan plan.json [--only ch02]

plan.json: list of {"id": "ch02", "title": "...", "first": 38, "last": 61, "kind": "chapter"}
(1-based PDF page numbers; kind "chapter" | "preface" | "part" for a part's intro page).
`--toc` prints a starting plan made from the PDF outline.

What it does per page:
- drops the running header (above the rule), the footer and the chapter-opening mini TOC;
- figures: clusters vector drawings, raster images and text in "figure fonts" (Arial, Myriad,
  Times, Helvetica, …) into regions, absorbs body text that lies inside them, and crops each
  region to `images/<id>-gNN.png`; a following "Figure N.M:" / preceding "Table N.M:" line becomes
  its caption;
- display math: centred lines set mostly in math fonts (CM*, MSBM, …), with their equation
  number, become cropped images too (no caption, so segment.py emits an `image` unit);
- tinted boxes (examples, "Probing Further", sidebars) become <div data-type="example"> /
  <aside>, continued across a page break;
- footnotes (below the short rule at the bottom) become a footnotes div with noteref links;
- lines mostly in Courier become <pre> (line numbers dropped);
- paragraphs are rebuilt from line gaps, de-hyphenated, and joined across page breaks and
  captioned floats when the last line runs to the right margin;
- inline: italic → <em>, bold → <strong>, math runs → <code> (sub/superscripts as _x / ^x).
The output is an approximation; check figure crops and paragraph joins on a few chapters.
"""
from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys

import pymupdf

MATH_FONTS = ("CMMI", "CMSY", "CMR", "CMEX", "CMBX", "CMTI", "MSBM", "MSAM", "LASY", "CMSS", "rsfs", "EUFM")
FIG_FONTS = ("Arial", "Myriad", "Times", "Helvetica", "Calibri", "Symbol", "StandardSym", "Courier-", "Verdana", "Cambria")
CODE_FONTS = ("CourierNew", "NimbusMon", "Inconsolata", "CMTT")
BOX_FILLS = [((0.85, 0.92, 1.0), "example"), ((0.92, 0.93, 0.94), "aside")]
IGNORE_FILLS = [(0.85, 0.85, 0.85)]          # chapter-opening band
MSBM = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ", "B": "𝔹", "P": "ℙ", "T": "𝕋"}


def near(c1, c2, tol=0.03):
    return c1 is not None and len(c1) == 3 and all(abs(a - b) <= tol for a, b in zip(c1, c2))


def fkind(font: str) -> str:
    if font.startswith(CODE_FONTS):
        return "code"
    if font.startswith(MATH_FONTS):
        return "math"
    if font.startswith(FIG_FONTS) or font.startswith("URWChancery"):
        return "fig"
    return "text"


def rect_union(a, b):
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def overlap(a, b, pad=0.0):
    return a[0] - pad < b[2] and b[0] - pad < a[2] and a[1] - pad < b[3] and b[1] - pad < a[3]


def inside(inner, outer, frac=0.6):
    ix = max(0, min(inner[2], outer[2]) - max(inner[0], outer[0]))
    iy = max(0, min(inner[3], outer[3]) - max(inner[1], outer[1]))
    area = max(1e-6, (inner[2] - inner[0]) * (inner[3] - inner[1]))
    return ix * iy / area >= frac


class Line:
    def __init__(self, raw):
        self.bbox = tuple(raw["bbox"])
        self.spans = [s for s in raw["spans"] if s["text"] != ""]
        self.text = "".join(s["text"] for s in self.spans)
        chars = {"text": 0, "math": 0, "fig": 0, "code": 0}
        for s in self.spans:
            n = len(s["text"].strip())
            chars[fkind(s["font"])] += n
        self.chars = chars
        tot = sum(chars.values()) or 1
        self.frac = {k: v / tot for k, v in chars.items()}
        sizes = [s["size"] for s in self.spans if s["text"].strip()]
        self.size = max(sizes) if sizes else 0
        self.base = max((s["size"] for s in self.spans), default=0)

    @property
    def x0(self): return self.bbox[0]
    @property
    def x1(self): return self.bbox[2]
    @property
    def y0(self): return self.bbox[1]
    @property
    def y1(self): return self.bbox[3]


# ---------------------------------------------------------------- inline markup
def spans_md(spans, fnmap=None) -> str:
    """Spans of one line -> lightweight markup (*em*, **strong**, `math`, [^N])."""
    out = []
    body_size = max((s["size"] for s in spans if fkind(s["font"]) == "text"), default=10.9)
    baseline = None
    for s in spans:
        if fkind(s["font"]) == "text" and abs(s["size"] - body_size) < 0.5:
            baseline = s["origin"][1]; break
    if baseline is None and spans:
        big = max(s["size"] for s in spans)
        baseline = max((s["origin"][1] for s in spans if abs(s["size"] - big) < 0.5))
        body_size = big
    mode = None                      # current open run: "math" | "code" | None
    buf = []

    def close():
        nonlocal mode
        if mode in ("math", "code") and buf:
            raw = "".join(buf)
            t = raw.strip()
            if t:
                out.append("`" + t.replace("`", "'") + "`" + (" " if raw != raw.rstrip() else ""))
        buf.clear(); mode = None

    for s in spans:
        t, f, k = s["text"], s["font"], fkind(s["font"])
        raised = baseline is not None and s["origin"][1] < baseline - 1.5
        lowered = baseline is not None and s["origin"][1] > baseline + 1.0
        small = s["size"] < body_size - 1.5
        if k == "text" and small and raised and re.fullmatch(r"\s*\d+\s*", t):
            close(); out.append(f"[^{t.strip()}]"); continue
        if k in ("math", "code"):
            if mode != k:
                close(); mode = k
                if out and out[-1] and not out[-1].endswith((" ", "(", "[", "“")) and t.startswith(" "):
                    out.append(" ")
            if f.startswith("MSBM"):
                t = "".join(MSBM.get(c, c) for c in t)
            if k == "math" and small and (raised or lowered) and t.strip():
                t = ("^" if raised else "_") + t.strip()
            buf.append(t)
            continue
        if mode in ("math", "code") and t.strip() == "" :
            buf.append(t); continue
        close()
        st = t
        lead = len(st) - len(st.lstrip()); trail = len(st) - len(st.rstrip())
        core = st.strip()
        if not core:
            out.append(st); continue
        if "Ital" in f or "Slant" in f or f.startswith("CMTI"):
            core = f"*{core}*"
        elif "Medi" in f or "Bold" in f:
            core = f"**{core}**"
        out.append(st[:lead] + core + (st[len(st) - trail:] if trail else ""))
    close()
    s = "".join(out)
    s = re.sub(r"\*\s*\*(?!\*)", "", s)            # *a**b* -> merge adjacent emphasis
    s = re.sub(r"\*\*\s*\*\*", " ", s)
    s = re.sub(r"`\s*`", " ", s)
    return s


LEX: dict = {}


def build_lexicon(doc):
    """Word counts over the whole book, used to decide whether a line-end hyphen is real."""
    from collections import Counter
    c = Counter()
    for page in doc:
        for w in re.findall(r"[A-Za-z]+(?:-[A-Za-z]+)*", page.get_text()):
            c[w.lower()] += 1
    LEX.clear(); LEX.update(c)


def join_lines(texts):
    out = ""
    for t in texts:
        t = t.strip()
        if not t:
            continue
        if not out:
            out = t
        elif re.search(r"[A-Za-z]-$", out) and re.match(r"[a-z]", t):
            a = re.search(r"([A-Za-z]+)-$", out).group(1).lower()
            b = re.match(r"[A-Za-z]+", t).group(0).lower()
            keep = LEX.get(f"{a}-{b}", 0) > LEX.get(a + b, 0)
            out = (out if keep else out[:-1]) + t
        else:
            out += " " + t
    out = re.sub(r"\s+", " ", out)
    out = out.replace("* *", " ").replace("** **", " ")
    return out.strip()


# ---------------------------------------------------------------- page analysis
class Page:
    def __init__(self, page, pid, first_of_chapter):
        self.p = page
        self.W, self.H = page.rect.width, page.rect.height
        raw = page.get_text("dict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)
        self.lines = []
        self.images = []
        rawlines = []
        for b in raw["blocks"]:
            if b["type"] == 1:
                self.images.append(tuple(b["bbox"]))
                continue
            for l in b["lines"]:
                if "".join(sp["text"] for sp in l["spans"]).strip():
                    rawlines.append(l)
        # pymupdf splits one printed line into pieces (math, superscripts); rejoin pieces whose
        # vertical centre falls inside another piece's band and that do not overlap horizontally
        rawlines.sort(key=lambda l: (l["bbox"][1] + l["bbox"][3]) / 2)
        groups = []
        for l in rawlines:
            c = (l["bbox"][1] + l["bbox"][3]) / 2
            h = l["bbox"][3] - l["bbox"][1]
            for g in groups:
                gh = g["y1"] - g["y0"]
                if abs(c - g["c"]) < 0.45 * min(h, gh) + 1 and not any(
                        l["bbox"][0] < o["bbox"][2] - 1 and o["bbox"][0] < l["bbox"][2] - 1 for o in g["ls"]):
                    g["ls"].append(l); g["y0"] = min(g["y0"], l["bbox"][1]); g["y1"] = max(g["y1"], l["bbox"][3])
                    break
            else:
                groups.append({"c": c, "y0": l["bbox"][1], "y1": l["bbox"][3], "ls": [l]})
        for g in groups:
            ls = sorted(g["ls"], key=lambda l: l["bbox"][0])
            spans = [sp for l in ls for sp in l["spans"]]
            bb = (min(l["bbox"][0] for l in ls), min(l["bbox"][1] for l in ls), max(l["bbox"][2] for l in ls), max(l["bbox"][3] for l in ls))
            L = Line({"bbox": bb, "spans": spans})
            if L.text.strip():
                self.lines.append(L)
        self.lines.sort(key=lambda L: (round(L.y0), L.x0))
        for info in page.get_image_info():
            bb = tuple(info["bbox"])
            if (bb[2] - bb[0]) > 4 and (bb[3] - bb[1]) > 4:
                self.images.append(bb)
        self.draw = page.get_drawings()
        self.first = first_of_chapter
        self.pid = pid

    def analyse(self):
        H, W = self.H, self.W
        # header rule / footer
        self.top = 30.0
        for d in self.draw:
            r = d["rect"]
            if r.y1 < 40 and r.width > 300 and r.height < 2:
                self.top = r.y1 + 1
        self.bottom = H - 26
        body = [L for L in self.lines if L.y0 >= self.top - 2 and L.y1 <= self.bottom + 2]
        if not body:
            body = [L for L in self.lines if L.y0 >= self.top - 2]
        # footer line "Lee & Seshia, ..." / page number
        body = [L for L in body if not (L.y0 > H - 40 and (re.fullmatch(r"\s*\d+\s*", L.text) or "Lee & Seshia" in L.text))]
        # footnote rule: short horizontal stroke near the bottom
        self.fn_y = None
        for d in self.draw:
            r = d["rect"]
            if r.height < 1.5 and 80 < r.width < 200 and r.y0 > H * 0.45 and r.x0 < 40:
                below = [L for L in body if L.y0 >= r.y1 - 1 and L.size <= 9.6]
                if below:
                    self.fn_y = r.y1
        # footnote block: small lines right below the rule, until a gap or a larger font (a float
        # placed under the footnotes is not part of them)
        self.footlines = []
        if self.fn_y is not None:
            y = self.fn_y
            for L in sorted((L for L in body if L.y0 >= self.fn_y - 1), key=lambda L: L.y0):
                if L.size > 9.6 or L.y0 - y > 8:
                    break
                self.footlines.append(L); y = L.y1
        body = [L for L in body if L not in self.footlines]
        # boxes
        self.boxes = []
        graphics = []
        for d in self.draw:
            r = tuple(d["rect"])
            w, h = r[2] - r[0], r[3] - r[1]
            if r[3] < self.top or r[1] > self.bottom + 4:
                continue
            fill = d.get("fill")
            if fill and w > 250 and h > 25:
                if any(near(fill, c) for c in IGNORE_FILLS):
                    continue
                kind = next((k for c, k in BOX_FILLS if near(fill, c)), None)
                if kind:
                    self.boxes.append({"r": r, "kind": kind})
                    continue
            if self.fn_y is not None and abs(r[1] - self.fn_y) < 2 and h < 1.5:
                continue
            if r[1] < self.top - 6 or h > 0.75 * H or w > W * 0.98:
                continue          # page-size clip/background rectangles
            if fill and near(fill, (1.0, 1.0, 1.0), 0.01) and not d.get("color") and w * h > 2000:
                continue          # invisible white backgrounds
            graphics.append(r)
        # box borders: drop drawings coinciding with a box outline
        def is_border(r):
            for b in self.boxes:
                br = b["r"]
                if all(abs(a - c) < 3 for a, c in zip(r, br)):
                    return True
                # title bar / edge strip inside box spanning its width
                if abs(r[0] - br[0]) < 3 and abs(r[2] - br[2]) < 3 and (r[3] - r[1]) < 30:
                    return True
            return False
        graphics = [r for r in graphics if not is_border(r)]
        graphics += [r for r in self.images if r[1] >= self.top - 6 and (r[3] - r[1]) < 0.75 * H and r[3] <= self.bottom + 4]
        # chapter opening: drop everything above the first body paragraph except the title
        self.title_lines = []
        if self.first:
            first_body = next((L for L in body if L.size >= 10.5 and L.frac["text"] > 0.6
                               and L.size < 13 and L.x0 < 40 and L.y0 > 150), None)
            cut = first_body.y0 if first_body else self.top
            self.title_lines = [L for L in body if L.y0 < cut and L.size >= 18 and "URWChancery" not in L.spans[0]["font"]]
            body = [L for L in body if L.y0 >= cut - 1]
            graphics = [r for r in graphics if r[1] >= cut - 1]
        # figure-font text lines seed regions
        regions = [list(r) for r in graphics if (r[2] - r[0]) > 0.5 or (r[3] - r[1]) > 0.5]
        figtext = [L for L in body if L.frac["fig"] > 0.5]
        for L in figtext:
            regions.append(list(L.bbox))
        # display math lines
        left = min((L.x0 for L in body if L.frac["text"] > 0.6), default=29)
        right = max((L.x1 for L in body if L.frac["text"] > 0.6), default=W - 29)
        self.left, self.right = left, right
        mathl = []
        for L in body:
            if L in figtext:
                continue
            eqno = re.fullmatch(r"\s*\(\d+\.\d+\)\s*", L.text) and L.x0 > right - 50
            # strip a trailing equation number "(2.5)" at the right margin before judging the rest
            core = [sp for sp in L.spans if not (re.fullmatch(r"\s*\(?\d+\.\d+\)?\s*", sp["text"]) and sp["bbox"][0] > right - 60)
                    and sp["text"] not in ("(", ")")]
            has_no = len(core) < len(L.spans) and re.search(r"\(\d+\.\d+\)\s*$", L.text)
            cm = {"text": 0, "math": 0, "fig": 0, "code": 0}
            for sp in core:
                cm[fkind(sp["font"])] += len(sp["text"].strip())
            ct = sum(cm.values()) or 1
            mfrac, tfrac = cm["math"] / ct, cm["text"] / ct
            cx0 = min((sp["bbox"][0] for sp in core), default=L.x0)
            cx1 = max((sp["bbox"][2] for sp in core), default=L.x1)
            mathy = mfrac >= 0.5 or (mfrac >= 0.25 and cx0 > left + 25)
            shortcentre = cx0 > left + 25 and cx1 < right - 15
            if has_no and core and (mfrac >= 0.3 or cx0 > left + 25):
                eqno = True
            if eqno or (mathy and (shortcentre or tfrac < 0.2)) or (L.size < 9.5 and mfrac > 0.5 and cx0 > left + 25):
                mathl.append(L)
        for L in mathl:
            regions.append(list(L.bbox) + ["eq"])
        # merge regions (proximity), iterate absorbing body lines inside
        def merge(regs, pad):
            regs = [r[:] for r in regs]
            changed = True
            while changed:
                changed = False
                out = []
                while regs:
                    a = regs.pop()
                    i = 0
                    while i < len(regs):
                        b = regs[i]
                        if overlap(a, b, pad):
                            eq = ("eq" in a[4:]) and ("eq" in b[4:])
                            a = list(rect_union(a, b)) + (["eq"] if eq else [])
                            regs.pop(i); changed = True
                        else:
                            i += 1
                    out.append(a)
                regs = out
            return regs
        regions = merge(regions, 6)
        # stack vertically adjacent math/graphics pieces of one display (multi-line equations,
        # fraction bars, integral limits) into one region
        changed = True
        while changed:
            changed = False
            regions.sort(key=lambda r: r[1])
            for a in range(len(regions)):
                for b in range(a + 1, len(regions)):
                    A, B = regions[a], regions[b]
                    hov = min(A[2], B[2]) - max(A[0], B[0]) > -40
                    if hov and 0 <= B[1] - A[3] < 9 and ("eq" in A[4:] or "eq" in B[4:]):
                        eq = "eq" in A[4:] and "eq" in B[4:]
                        regions[a] = list(rect_union(A, B)) + (["eq"] if eq else ["eqfig"])
                        regions.pop(b); changed = True
                        break
                if changed:
                    break
        # drop tiny specks (e.g. underline strokes inside a text line)
        regions = [r for r in regions if (r[2] - r[0]) * (r[3] - r[1]) > 40 or "eq" in r[4:]]
        for _ in range(2):
            absorbed = False
            for L in body:
                if L in figtext or L in mathl:
                    continue
                if re.match(r"\s*(Figure|Table) \d+\.\d+:", L.text):
                    continue
                for r in regions:
                    if "eq" in r[4:]:
                        continue
                    if inside(L.bbox, r, 0.5):
                        figtext.append(L); absorbed = True
                        break
            if not absorbed:
                break
        # a "Figure N.M:" caption owns everything between it and the prose above it (labels set in
        # math fonts, code listings, several drawing clusters) -> one region
        caps = [L for L in body if re.match(r"\s*Figure \d+\.\d+:", L.text)]
        for C in caps:
            def is_prose(L):
                return (L.frac["text"] > 0.6 and (L.x1 - L.x0) > 0.6 * (right - left) and L not in figtext
                        and not re.match(r"\s*(Figure|Table) \d+\.\d+:", L.text) and L.y1 <= C.y0)
            cbox = next((b["r"] for b in self.boxes if inside(C.bbox, b["r"], 0.6)), None)
            above = [L for L in body if is_prose(L) and (cbox is None or inside(L.bbox, cbox, 0.6))
                     and not any(inside(L.bbox, r, 0.5) for r in regions)]
            T = max((L.y1 for L in above), default=(cbox[1] if cbox else self.top))
            if cbox:
                T = max(T, cbox[1])
            for C2 in caps:               # nor across another figure's caption block
                if C2 is not C and C2.y1 <= C.y0:
                    yb = C2.y1
                    for L in body:
                        if L.y0 >= yb - 1 and L.y0 - yb < 4 and L.y1 <= C.y0 and L.size >= 9:
                            yb = max(yb, L.y1)
                    T = max(T, yb)
            for b in self.boxes:          # do not reach back across a box the caption is not in
                if b["r"] != cbox and b["r"][3] <= C.y0 and b["r"][3] > T:
                    T = b["r"][3]
            grab = [r for r in regions if r[1] >= T - 2 and r[3] <= C.y0 + 2]
            lines = [L for L in body if L.y0 >= T - 1 and L.y1 <= C.y0 + 1 and L is not C
                     and (cbox is None or inside(L.bbox, cbox, 0.6))]
            if not grab and not lines:
                continue
            rr = None
            for r in grab:
                rr = tuple(r[:4]) if rr is None else rect_union(rr, r[:4])
            for L in lines:
                rr = L.bbox if rr is None else rect_union(rr, L.bbox)
                if L not in figtext:
                    figtext.append(L)
            regions = [r for r in regions if not any(r is g for g in grab)]
            regions.append(list(rr) + ["fig"])
        # a region made only of strokes that underline / box a body text line is not a figure
        final = []
        for r in regions:
            members = [L for L in body if inside(L.bbox, r, 0.5)]
            if "eq" not in r[4:] and not any(L in figtext for L in members) and (r[3] - r[1]) < 14:
                continue          # underline / link frame / rule next to text, not a figure
            final.append(r)
        self.regions = []
        for r in final:
            members = [L for L in body if inside(L.bbox, r, 0.5)]
            self.regions.append({"r": tuple(r[:4]), "eq": "eq" in r[4:], "members": members})
        member_ids = {id(L) for g in self.regions for L in g["members"]}
        self.body = [L for L in body if id(L) not in member_ids]


# ---------------------------------------------------------------- chapter assembly
class Builder:
    def __init__(self, doc, cid, outdir, zoom=3.2, css_scale=1.6):
        # crops are rendered at 2x the size they are shown (css_scale px per pt), so that
        # PDF text in figures/equations looks about as large as the page's body text
        self.doc, self.cid, self.outdir, self.zoom, self.css_scale = doc, cid, outdir, zoom, css_scale
        self.items = []          # flat stream of events
        self.gn = 0
        self.fn = 0
        self.fnmap = {}          # page-local number -> global

    def crop(self, page, r):
        self.gn += 1
        name = f"{self.cid}-g{self.gn:02d}.png"
        pad = 3
        clip = pymupdf.Rect(max(0, r[0] - pad), max(0, r[1] - pad), min(page.rect.width, r[2] + pad), min(page.rect.height, r[3] + pad))
        pix = page.get_pixmap(matrix=pymupdf.Matrix(self.zoom, self.zoom), clip=clip, alpha=False)
        pix.save(os.path.join(self.outdir, "images", name))
        return f"images/{name}", round(clip.width * self.css_scale)

    def add_page(self, pg: Page):
        pg.analyse()
        for L in pg.title_lines:
            self.items.append({"t": "title", "text": L.text.strip(), "y": L.y0})
        # local footnote numbering -> global
        local = {}
        fns = []
        cur = None
        for L in pg.footlines:
            sp = L.spans
            m = re.match(r"\s*(\d+)\s*$", sp[0]["text"]) if sp else None
            if m and sp[0]["size"] < 8:
                self.fn += 1
                local[m.group(1)] = self.fn
                cur = {"n": self.fn, "lines": [spans_md(sp[1:])]}
                fns.append(cur)
            elif cur:
                cur["lines"].append(spans_md(sp))
        # events in reading order: body lines + regions, sorted by y
        ev = []
        for L in pg.body:
            ev.append((L.y0, L.x0, "line", L))
        for g in pg.regions:
            ev.append((g["r"][1], g["r"][0], "region", g))
        ev.sort(key=lambda e: (e[0], e[1]))
        for y, x, k, obj in ev:
            if k == "line":
                L = obj
                box = next((b for b in pg.boxes if inside(L.bbox, b["r"], 0.6)), None)
                md = spans_md(L.spans)
                md = re.sub(r"\[\^(\d+)\]", lambda m: f"[^{local.get(m.group(1), m.group(1))}]", md)
                self.items.append({"t": "line", "L": L, "md": md, "box": box, "page": pg})
            else:
                g = obj
                box = next((b for b in pg.boxes if inside(g["r"], b["r"], 0.6)), None)
                src, w = self.crop(pg.p, g["r"])
                self.items.append({"t": "region", "src": src, "w": w, "eq": g["eq"], "box": box,
                                   "page": pg, "r": g["r"]})
        for f in fns:
            self.items.append({"t": "footnote", "n": f["n"], "md": join_lines(f["lines"])})
        self.items.append({"t": "pagebreak", "page": pg})

    # ------------------------------------------------------------ to HTML
    def html(self, title, kind):
        out = []
        cid = self.cid
        dt = {"chapter": "chapter", "preface": "preface", "part": "chapter"}[kind]
        out.append(f'<section data-type="{dt}" id="{cid}">')
        titles = [i["text"] for i in self.items if i["t"] == "title"]
        out.append(f"<h1>{html.escape(title or ' '.join(titles))}</h1>")
        sect = []                 # open section levels
        para = None               # {"lines": [...], "x0":..., "last": Line, "box": key, "kind": p|li|code}
        lists = []                # stack of (type, indent)
        box_open = None           # (page, box) identity key
        box_kind = None
        pending_caption = None
        notes = []
        last_region = None
        lastpage_box_bottom = None

        def flush():
            nonlocal para
            if not para:
                return
            if para["kind"] == "code":
                out.append("<pre>" + html.escape("\n".join(para["lines"])) + "</pre>")
            else:
                text = join_lines(para["lines"])
                tag = "li" if para["kind"] == "li" else "p"
                if para["kind"] == "li":
                    out.append(f"<li><p>{md2html(text)}</p></li>")
                elif para["kind"] == "caption":
                    pass
                else:
                    out.append(f"<{tag}>{md2html(text)}</{tag}>")
            para = None

        def close_lists(to=0):
            while len(lists) > to:
                flush()
                t, _ = lists.pop()
                out.append(f"</{t}>")

        def close_box():
            nonlocal box_open, box_kind
            if box_open is not None:
                close_lists(); flush()
                out.append("</aside>" if box_kind == "aside" else "</div>")
                box_open = None; box_kind = None

        def open_box(kind, key):
            nonlocal box_open, box_kind
            close_lists(); flush()
            out.append("<aside>" if kind == "aside" else '<div data-type="example">')
            box_open, box_kind = key, kind

        def heading(level, text):
            nonlocal sect
            close_box(); close_lists(); flush()
            while sect and sect[-1] >= level:
                out.append("</section>"); sect.pop()
            text = re.sub(r"^(\d+(?:\.\d+)*|[A-Z]\.\d+(?:\.\d+)*)(?=[A-Za-z])", r"\1 ", text.strip())
            out.append(f'<section data-type="sect{level}"><h{level + 1}>{md2html(text)}</h{level + 1}>')
            sect.append(level)

        def emit_region(it, caption=None):
            el = '<figure data-type="equation">' if it["eq"] and not caption else "<figure>"
            cap = f"<figcaption>{md2html(caption)}</figcaption>" if caption else ""
            out.append(f'{el}<img src="{it["src"]}" alt="" width="{it["w"]}">{cap}</figure>')

        items = self.items
        i = 0
        cont_ok = False   # previous paragraph may continue after a float/page break
        held_regions = []  # regions waiting for a caption
        while i < len(items):
            it = items[i]
            t = it["t"]
            if t == "title":
                i += 1; continue
            if t == "footnote":
                notes.append(it); i += 1; continue
            if t == "pagebreak":
                i += 1
                continue
            # box transitions
            bx = it.get("box")
            if t in ("line", "region"):
                if bx is None and box_open is not None:
                    close_box()
                elif bx is not None:
                    key = (id(it["page"]), bx["r"])
                    if box_open is None:
                        # continuing box from previous page?
                        open_box(bx["kind"], key)
                    elif box_open != key:
                        prev_pg, prev_r = box_open
                        cont = prev_r[3] > it["page"].H - 60 and bx["r"][1] < 70 and prev_pg != id(it["page"])
                        if cont:
                            box_open = key
                        else:
                            close_box(); open_box(bx["kind"], key)
            if t == "region":
                # caption below (Figure) or the region follows a Table caption already consumed
                cap = None
                j = i + 1
                if j < len(items) and items[j]["t"] == "line" and re.match(r"\s*Figure \d+\.\d+:", items[j]["L"].text) \
                        and items[j]["L"].y0 - it["r"][3] < 40:
                    capl = [items[j]["md"]]; y = items[j]["L"].y1; j += 1
                    while j < len(items) and items[j]["t"] == "line" and items[j]["L"].y0 - y < 4 and items[j]["L"].size >= 9:
                        capl.append(items[j]["md"]); y = items[j]["L"].y1; j += 1
                    cap = join_lines(capl)
                if pending_caption:
                    cap, pending_caption = pending_caption, None
                keep_para = para if (para and para["kind"] in ("p", "li") and cap) else None
                if keep_para:
                    # a captioned float interrupts a paragraph: emit it after the paragraph instead
                    held_regions.append((it, cap))
                else:
                    flush()
                    emit_region(it, cap)
                i = j if cap and j > i + 1 else i + 1
                continue
            L, md = it["L"], it["md"]
            txt = L.text.strip()
            # table caption (above the table)
            if re.match(r"Table \d+\.\d+:", txt):
                capl = [md]; y = L.y1; j = i + 1
                while j < len(items) and items[j]["t"] == "line" and items[j]["L"].y0 - y < 4:
                    capl.append(items[j]["md"]); y = items[j]["L"].y1; j += 1
                pending_caption = join_lines(capl)
                i = j
                continue
            # headings
            sans_bold = L.spans and "SanL-Bold" in L.spans[0]["font"]
            if sans_bold and L.size >= 13.5 and not bx:
                heading(1, re.sub(r"^\d+(\.\d+)*\s+", lambda m: m.group(0), md.replace("**", "")))
                i += 1; continue
            if sans_bold and 11.5 <= L.size < 13.5 and not bx:
                heading(2, md.replace("**", ""))
                i += 1; continue
            if sans_bold and bx:
                flush()
                out.append(f"<h5>{md2html(md.replace('**', ''))}</h5>")
                i += 1; continue
            if sans_bold and L.size < 11.5:
                heading(3, md.replace("**", ""))
                i += 1; continue
            # code
            if L.frac["code"] > 0.6:
                codetxt = re.sub(r"^\s*\d+\s{1,3}", "", "".join(s["text"] for s in L.spans if fkind(s["font"]) == "code" or s["size"] >= 9))
                if para and para["kind"] == "code" and L.y0 - para["last"].y1 < 6:
                    para["lines"].append(codetxt.rstrip()); para["last"] = L
                else:
                    flush(); para = {"kind": "code", "lines": [codetxt.rstrip()], "last": L, "x0": L.x0}
                i += 1; continue
            # list markers
            m = re.match(r"^(•|–|\d+\.|\([a-z]\)|\([ivx]+\))\s+", md)
            gap_ok = para is not None and para["kind"] != "code" and para.get("page") is it["page"]
            gap = (L.y0 - para["last"].y1) if gap_ok else 99
            if m:
                marker = m.group(1)
                lt = "ul" if marker in ("•", "–") else "ol"
                indent = L.x0
                # nesting by indent
                while lists and lists[-1][1] > indent + 4:
                    close_lists(len(lists) - 1)
                if not lists or lists[-1][1] < indent - 4:
                    flush(); out.append(f"<{lt}>"); lists.append((lt, indent))
                flush()
                for reg, cap in held_regions:
                    emit_region(reg, cap)
                held_regions = []
                para = {"kind": "li", "lines": [md[m.end():]], "last": L, "x0": L.x0, "page": it["page"], "box": bx}
                i += 1; continue
            # paragraph continuation?
            same_para = False
            if para and para["kind"] in ("p", "li"):
                if para.get("page") is it["page"] and not para.get("broken"):
                    same_para = gap < 4.5 and abs(L.x0 - para["last"].x0) < 20 + (12 if para["kind"] == "li" else 0)
                    # LaTeX paragraph indent / continuation of list item text
                    if same_para and L.x0 > para["last"].x0 + 8 and para["kind"] == "p":
                        same_para = False
                else:
                    # across a page break or a float: continue only if last line ran to the margin
                    prev = para["last"]
                    pbox = para.get("box")
                    ref_right = (pbox["r"][2] - 7) if pbox else para["page"].right
                    prev_right = prev.x1 > ref_right - 12
                    same_para = prev_right and not re.search(r"[.:!?]['”)]?$", join_lines(para["lines"][-1:])) \
                        and abs(L.x0 - para["x0"]) < 25
            if same_para:
                para["lines"].append(md); para["last"] = L; para["page"] = it["page"]
            else:
                if lists and (para is None or para["kind"] != "li" or L.x0 < lists[-1][1] - 4) and L.x0 <= lists[0][1] - 4:
                    close_lists()
                if lists and para and para["kind"] == "li" and L.x0 > para["x0"] + 4 and gap < 12:
                    # follow-on paragraph inside a list item
                    para["lines"].append(md); para["last"] = L; para["page"] = it["page"]
                    i += 1; continue
                flush()
                for reg, cap in held_regions:
                    emit_region(reg, cap)
                held_regions = []
                para = {"kind": "p", "lines": [md], "last": L, "x0": L.x0, "page": it["page"], "box": bx}
            i += 1
        flush()
        for reg, cap in held_regions:
            emit_region(reg, cap)
        close_box(); close_lists()
        while sect:
            out.append("</section>"); sect.pop()
        if notes:
            out.append('<div data-type="footnotes">')
            for n in notes:
                out.append(f'<p data-type="footnote" id="{cid}fn{n["n"]}"><sup>{n["n"]}</sup>{md2html(n["md"])}</p>')
            out.append("</div>")
        out.append("</section>")
        return "<!doctype html><html><head><meta charset='utf-8'></head><body>\n" + "\n".join(out) + "\n</body></html>\n"


def md2html(s: str) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", lambda m: "<code>" + m.group(1) + "</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*([^*]+)\*(?![\w*])", r"<em>\1</em>", s)
    s = re.sub(r"\[\^(\d+)\]", lambda m: f'<a data-type="noteref" href="#fn{m.group(1)}">{m.group(1)}</a>', s)
    return s


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("pdf")
    ap.add_argument("outdir", nargs="?")
    ap.add_argument("--plan")
    ap.add_argument("--only", nargs="*")
    ap.add_argument("--toc", action="store_true", help="print the PDF outline and exit")
    a = ap.parse_args()
    doc = pymupdf.open(a.pdf)
    build_lexicon(doc)
    if a.toc:
        for lv, t, p in doc.get_toc():
            print(lv, p, t)
        return
    plan = json.load(open(a.plan, encoding="utf-8"))
    os.makedirs(os.path.join(a.outdir, "images"), exist_ok=True)
    for ch in plan:
        if a.only and ch["id"] not in a.only:
            continue
        b = Builder(doc, ch["id"], a.outdir)
        for pno in range(ch["first"], ch["last"] + 1):
            pg = Page(doc[pno - 1], pno, first_of_chapter=(pno == ch["first"] and ch.get("kind") != "part"))
            b.add_page(pg)
        path = os.path.join(a.outdir, f"{ch['id']}.html")
        open(path, "w", encoding="utf-8").write(b.html(ch.get("title"), ch.get("kind", "chapter")))
        print(f"{ch['id']}: pages {ch['first']}-{ch['last']}, {b.gn} images, {b.fn} footnotes -> {path}")


if __name__ == "__main__":
    sys.exit(main())
