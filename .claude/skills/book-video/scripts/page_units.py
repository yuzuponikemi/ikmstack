#!/usr/bin/env python3
"""book-translate の読むページ(HTML)から、units.txt と図の画像を取り出す(元の jsonl が手元に無いとき・図のある材料のとき)。

使い方: uv run --with pillow python -I page_units.py <章>.html <章フォルダ>
  units.txt        [ID] (種類) 本文。段落 p001…、図の説明 fig1…、表 tab1…、読解ガイド g-007…(guide=人が読むための要点、guide-ai=論文に無い一般知識の補足)
  figs/fig1.png    原図(背景は白)
  figs/grid/*.jpg  0〜1 の目盛りを重ねた原図(図の中の場所を書くときに見る)
"""
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

VOID = {"meta", "link", "img", "br", "hr", "input", "wbr", "col", "source"}
SUP = str.maketrans("0123456789+-−n", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻ⁿ")
SUB = str.maketrans("0123456789+-−", "₀₁₂₃₄₅₆₇₈₉₊₋₋")


class Node:
    def __init__(self, tag, attrs=()):
        self.tag, self.at, self.kids = tag, dict(attrs), []
        self.cls = set((self.at.get("class") or "").split())


class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = [Node("root")]

    def handle_starttag(self, tag, attrs):
        n = Node(tag, attrs)
        self.stack[-1].kids.append(n)
        if tag not in VOID:
            self.stack.append(n)

    def handle_startendtag(self, tag, attrs):
        self.stack[-1].kids.append(Node(tag, attrs))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        self.stack[-1].kids.append(data)


def shift(s, table, mark):
    s = s.strip()
    return s.translate(table) if s and all(ord(c) in table for c in s) else f"{mark}{s}" if len(s) < 2 else f"{mark}({s})"


def text(n, skip=lambda k: False):
    if isinstance(n, str):
        return n
    if n.tag in ("script", "style") or "en" in n.cls or skip(n):
        return ""
    k = [text(x, skip) for x in n.kids if not (isinstance(x, str) and n.tag in ("mrow", "msup", "msub", "msubsup", "mfrac", "mover", "math") and not x.strip())]
    if n.tag in ("msup", "sup"):
        return k[0] + shift(k[1], SUP, "^") if n.tag == "msup" else shift("".join(k), SUP, "^")
    if n.tag in ("msub", "sub"):
        return k[0] + shift(k[1], SUB, "_") if n.tag == "msub" else shift("".join(k), SUB, "_")
    if n.tag == "msubsup":
        return k[0] + shift(k[1], SUB, "_") + shift(k[2], SUP, "^")
    if n.tag == "mfrac":
        return f"({k[0]})/({k[1]})"
    if n.tag == "msqrt":
        return f"√({''.join(k)})"
    if n.tag == "mspace":
        return " "
    if n.tag == "br":
        return "\n"
    return "".join(k)


def clean(s):
    s = re.sub(r"\s*\[\s*\d+(?:\s*[,、–-]\s*\d+)*\s*\]", "", s)   # 文献の番号
    return re.sub(r"\s+", " ", s).strip()


def walk(n, f):
    for k in n.kids:
        if isinstance(k, Node) and f(k) is not False:
            walk(k, f)


def find(n, test):
    out = []
    walk(n, lambda k: out.append(k) if test(k) else None)
    return out


def main(page, out):
    t = Tree()
    t.feed(page.read_text())
    units, count = [], {"p": 0, "fig": 0, "tab": 0, "map": 0}
    (out / "figs/grid").mkdir(parents=True, exist_ok=True)

    def new(k):
        count[k] += 1
        return f"{k}{count[k]:03d}" if k in ("p", "map") else f"{k}{count[k]}"

    def add(i, kind, s):
        s = clean(s)
        if s:
            units.append(f"[{i}] ({kind}) {s}")

    def guide(n, i):
        is_ai = lambda k: k.tag == "details"
        add(i, "guide", " ".join(text(k, is_ai) for k in n.kids))
        for j, d in enumerate(find(n, is_ai)):
            add(f"{i}-ai{j + 1}", "guide-ai", " ".join(text(k, lambda x: "g-out" in x.cls) for k in d.kids))

    def visit(n):
        if n.tag in ("nav", "script", "style", "button", "header") or n.cls & {"en", "side", "bar", "peek", "pager", "zoomhint", "scrim", "lic"}:
            return False
        if "g-map" in n.cls:
            for dl in find(n, lambda k: k.tag == "dl"):
                ks = [k for k in dl.kids if isinstance(k, Node)]
                ai = any(find(x, lambda k: k is dl) for x in find(n, lambda k: k.tag == "details"))
                for a, b in zip(ks[::2], ks[1::2]):
                    add(new("map"), "guide-ai" if ai else "guide", text(a) + ": " + text(b, lambda k: k.tag == "a"))
            return False
        if "g-n" in n.cls:
            guide(n, find_id[-1])
            return False
        if "g-fig" in n.cls:
            guide(n, n.at.get("id", "g"))
            return False
        if "g" in n.cls:
            find_id.append(n.at.get("id", "g"))
        if n.tag == "figure":
            i = new("fig")
            for img in find(n, lambda k: k.tag == "img"):
                src = page.parent / img.at["src"]
                if page.parent.resolve() in src.resolve().parents:
                    im = figure(src, out / "figs", i)
                    if m := re.search(r"--n:\s*([\d.]+)", img.at.get("style") or ""):   # 図の幅が字の何文字分か
                        fonts[i] = round(im.width / float(m[1]), 1)
                break
            for c in find(n, lambda k: k.tag == "figcaption"):
                add(i, "figure", text(c))
            for g in find(n, lambda k: "g-fig" in k.cls):
                guide(g, g.at.get("id", "g"))
            return False
        if "tbl" in n.cls:
            i = new("tab")
            cap = " ".join(text(c) for c in find(n, lambda k: k.tag == "caption"))
            rows = [" | ".join(clean(text(c)) for c in r.kids if isinstance(c, Node) and c.tag in ("td", "th")) for r in find(n, lambda k: k.tag == "tr")]
            add(i, "table", cap + " ／ " + " ／ ".join(rows))
            return False
        if n.cls & {"math"}:
            add(new("p"), "equation", text(n))
            return False
        if "blk" in n.cls:
            if n.tag == "li" or n.tag == "span" and "no" in n.cls:
                return False
            if n.tag == "h2" and re.search("参考文献|^References", text(n)):
                raise StopIteration
            add(new("p"), {"h1": "title", "h2": "heading1", "h3": "heading2", "h4": "heading3"}.get(n.tag, "para"), text(n))
            return False

    find_id, fonts = ["g"], {}
    try:
        walk(t.stack[0], visit)
    except StopIteration:   # 参考文献から後ろは要らない
        pass
    (out / "figs/fonts.json").write_text(json.dumps(fonts))
    (out / "units.txt").write_text("\n\n".join(units) + "\n")
    kinds = [re.match(r"\[[^\]]+\] \(([\w-]+)", u)[1] for u in units]
    print(len(units), "単元", {k: kinds.count(k) for k in dict.fromkeys(kinds)}, sum(map(len, units)), "字")


def figure(src, out, name):
    im = Image.open(src).convert("RGBA")
    bg = Image.new("RGB", im.size, "white")
    bg.paste(im, mask=im.split()[3])
    bg.save(out / f"{name}.png")
    k = 1500 / max(bg.size)
    g = bg.resize((round(bg.width * k), round(bg.height * k)))
    d = ImageDraw.Draw(g)
    font = ImageFont.load_default(size=17)
    for i in range(1, 20):
        x, y, c, w = g.width * i / 20, g.height * i / 20, (230, 60, 200) if i % 2 == 0 else (250, 190, 235), 2 if i % 10 == 0 else 1
        d.line([(x, 0), (x, g.height)], fill=c, width=w)
        d.line([(0, y), (g.width, y)], fill=c, width=w)
        if i % 2 == 0:
            for xy in ((x + 2, 1), (x + 2, g.height / 2), (2, y + 1), (g.width / 2 + 2, y + 1)):
                d.text(xy, f"{i / 20:.1f}", fill=(200, 0, 160), font=font, stroke_width=2, stroke_fill="white")
    g.save(out / "grid" / f"{name}.jpg", quality=88)
    return bg


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
