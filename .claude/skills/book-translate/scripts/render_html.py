#!/usr/bin/env python3
"""Render a translated chapter as a book-like reading page, rebuilding the source's structure
(heading levels, bulleted lists, definition lists, sidebars, epigraph/blockquotes, figures,
code) from the `ctx` that segment.py records, with footnotes collected at the end.

Usage: python -I render_html.py <src.jsonl> <tr.jsonl> <out.html> --title T [--chapter-no N]
       [--back URL] [--prev URL --next URL]

- Each translated block can reveal its original (tap the block, or the 原文 switch for all).
- Figures reference images/<file> relative to the page (copy data/src/images/ next to it).
The page is a full HTML document (usable standalone or as a file inside an Artifact).
"""
from __future__ import annotations

import argparse
import html
import json
import re

import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # python -I leaves the script dir off the path
import guide as guide_mod
import refs as refs_mod
import words as words_mod
from texmath import display_math, inline_math   # TeX math from LaTeX books -> MathML

CSS = r"""
:root{
  --paper:#fbfaf6; --ink:#22252a; --muted:#6a6f77; --rule:#dedad0; --accent:#245f8f; --box:#f1efe8; --code:#f3f2ee;
  --serif:"Shippori Mincho","Hiragino Mincho ProN","Yu Mincho",serif;
  --sans:"Zen Kaku Gothic New","Hiragino Sans","Yu Gothic",system-ui,sans-serif;
  --en:"Source Serif 4",Georgia,serif; --mono:ui-monospace,Consolas,monospace;
}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--paper:#17191c;--ink:#e4e2dc;--muted:#9da3ab;--rule:#34373c;--accent:#86b6dc;--box:#202328;--code:#1d2024;color-scheme:dark}}
:root[data-theme="dark"]{--paper:#17191c;--ink:#e4e2dc;--muted:#9da3ab;--rule:#34373c;--accent:#86b6dc;--box:#202328;--code:#1d2024;color-scheme:dark}
*{box-sizing:border-box}
html{-webkit-text-size-adjust:100%}
:root{--fs:17.5px;--figk:.85;--side:0px;--gut:0px;--lh:1.95;--measure:38rem;--bodyfont:var(--serif)}
body{margin:0;background:var(--paper);color:var(--ink);font-family:var(--bodyfont);font-size:var(--fs);line-height:var(--lh);
  font-feature-settings:"palt" 0;text-rendering:optimizeLegibility}
.bar{position:sticky;top:env(safe-area-inset-top,0px);z-index:5;background:var(--paper);border-bottom:1px solid var(--rule);
  font-family:var(--sans);font-size:.8rem;padding-block:.45rem;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
body::before{content:"";position:fixed;inset:0 0 auto;height:env(safe-area-inset-top,0px);z-index:10;background:var(--paper)}
.bar .in{max-width:var(--measure);position:relative;margin:0 auto;display:flex;gap:1rem;align-items:center;flex-wrap:wrap}
.bar a{color:var(--accent);text-decoration:none}.bar .sp{flex:1}
.bar label{display:flex;gap:.35rem;align-items:center;cursor:pointer;color:var(--muted)}
main{max-width:var(--measure);margin:0 auto;padding-block:2rem 5rem;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
.lic,.chno{text-indent:0}
.lic{font-family:var(--sans);font-size:.75rem;color:var(--muted);margin:0 0 2.2rem}
h1,h2,h3,h4,.aside-t{font-family:var(--sans);font-weight:700;line-height:1.45;text-wrap:balance;letter-spacing:.01em}
h1{font-size:1.85rem;margin:0 0 .4rem}
.chno{font-family:var(--sans);font-size:.85rem;letter-spacing:.2em;color:var(--muted);margin:0}
h2{font-size:1.35rem;margin:3.2rem 0 1rem;padding-top:1rem;border-top:2px solid var(--ink)}
h3{font-size:1.12rem;margin:2.4rem 0 .8rem}
h4{font-size:1rem;margin:2rem 0 .6rem;color:var(--muted)}
p{margin:0 0 .9em;text-indent:1em}
.byline{font-family:var(--sans);font-size:.85rem;color:var(--muted);text-indent:0;margin:0}
.byline+.blk:not(.byline){margin-top:1.6rem}
.epigraph{margin:2rem 0 2.4rem 2.5em;font-size:.95rem}
.epigraph p{text-indent:0;margin:0}.epigraph .attr{text-align:right;color:var(--muted);font-size:.85rem;margin-top:.3rem}
blockquote{margin:1.4rem 0;padding:.2rem 0 .2rem 1.1rem;border-left:3px solid var(--rule)}
blockquote p{text-indent:0}
ul,main ol{margin:.4rem 0 1.2rem;padding-left:1.6em}
li{margin:.35rem 0}li p{text-indent:0;margin:0 0 .4em}
dl{margin:1rem 0 1.4rem}
dt{font-family:var(--sans);font-weight:700;margin-top:.9rem}
dd{margin:.2rem 0 0 1.4em}dd p{text-indent:0}
aside{margin:2rem 0;padding:1rem 1.2rem;background:var(--box);border-radius:6px;font-size:.95rem}
aside .aside-t{font-size:1rem;margin:0 0 .6rem}
.note{margin:1.6rem 0;padding:.7rem 1rem;border-left:3px solid var(--accent);background:var(--box);border-radius:0 6px 6px 0;font-size:.95rem}
.note.exercise{border-left-color:var(--muted);background:transparent;border:1px solid var(--rule);border-left:3px solid var(--muted)}
.note-t{font-family:var(--sans);font-size:.75rem;font-weight:700;letter-spacing:.1em;color:var(--accent);margin-bottom:.2rem}
.note p{text-indent:0}
.example{margin:1.6rem 0}.example pre{margin-top:.3rem}
.ex-t{font-family:var(--sans);font-size:.82rem;font-weight:700;color:var(--muted);text-indent:0;margin:0}
figure{margin:2rem 0}
.tbl{overflow-x:auto;margin:1.8rem 0}
.tbl table{border-collapse:collapse;font-family:var(--sans);font-size:.84rem;line-height:1.65;min-width:32rem}
.tbl th,.tbl td{border:1px solid var(--rule);padding:.45rem .6rem;vertical-align:top;text-align:left}
.tbl th{background:var(--box);font-weight:700}
.tbl caption{caption-side:top;text-align:left;font-size:.85rem;color:var(--muted);padding-bottom:.5rem}
.tbl .en{font-size:.8rem}
figure img{display:block;width:100%;height:auto;border-radius:4px;background:#fff}
figure img[width]{width:auto;max-width:100%;margin:0 auto}
/* --n = figure width / label size (fig_scale.py): labels come out at --figk of the body size, whatever the line width.
   Wide figures may stick out of the column, up to the window */
figure img.fs{--w:min(calc(var(--fs)*var(--figk)*var(--n)),max(100%,calc(100vw - var(--side) - 4rem)));width:var(--w);max-width:none;
  margin-left:calc(50% - var(--w)/2 + max(0px,var(--w) - max(100%,100vw - var(--side) - var(--gut) - 4rem))/2)}   /* --gut: the guide's column; wide figures use it too */
figure img.cut{cursor:zoom-in}
.zoomhint{display:none;font-family:var(--sans);font-size:.75rem;color:var(--muted);text-align:center;margin-top:.3rem}
img.cut+.zoomhint{display:block}
#zoom{border:0;padding:0;margin:auto;max-width:100vw;max-height:100dvh;width:fit-content;overflow:auto;background:#fff}
#zoom::backdrop{background:rgba(0,0,0,.7)}
#zoom img{display:block;max-width:none;cursor:zoom-out}
figcaption{font-family:var(--sans);font-size:.85rem;color:var(--muted);margin-top:.5rem;text-indent:0}
pre{background:var(--code);padding:1rem;border-radius:6px;overflow-x:auto;font-family:var(--mono);font-size:.82rem;line-height:1.6;margin:1.2rem 0}
.math{display:flex;align-items:center;gap:1rem;margin:1.2rem 0;overflow-x:auto}.math math{flex:1;font-size:1.1em}
.math .eqno{color:var(--muted);font-family:var(--sans);font-size:.9rem;white-space:nowrap}
math{font-family:"Cambria Math","STIX Two Math","Latin Modern Math",math}
code{font-family:var(--mono);font-size:.88em}:not(pre)>code{overflow-wrap:anywhere}
sup a{font-family:var(--sans);font-size:.72em;color:var(--accent);text-decoration:none;padding:0 .1em}
a{color:var(--accent);text-underline-offset:3px;overflow-wrap:anywhere}
a:focus-visible,.blk:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.blk{cursor:pointer;border-radius:3px}
.blk:hover{background:color-mix(in srgb,var(--box) 70%,transparent)}
.en{display:none;font-family:var(--en);font-size:.9rem;line-height:1.65;color:var(--muted);text-indent:0;
  border-left:2px solid var(--accent);padding:.25rem 0 .25rem .8rem;margin:.1rem 0 1rem}
.show .en,.blk.open+.en,.blk.open>.en{display:block}
.notes{margin-top:4rem;border-top:1px solid var(--rule);padding-top:1rem;font-size:.88rem;line-height:1.75}
.notes h2{border:0;margin:0 0 1rem;padding:0;font-size:1rem}
.notes ol{padding-left:1.8em}.notes li{margin:.5rem 0}.notes p{text-indent:0;margin:0}
.notes .back{font-family:var(--sans);font-size:.75rem;margin-left:.4rem}
.pager{display:flex;justify-content:space-between;gap:1rem;margin-top:3rem;font-family:var(--sans);font-size:.9rem}
@media (max-width:480px){:root{--fs:16.5px}h1{font-size:1.55rem}.epigraph{margin-left:1em}}
.disp summary{cursor:pointer;color:var(--accent);list-style:none;user-select:none}
.disp summary::-webkit-details-marker{display:none}
.disp .panel{position:absolute;right:0;top:calc(100% + .5rem);z-index:6;width:min(20rem,calc(100vw - 32px));background:var(--paper);
  border:1px solid var(--rule);border-radius:8px;box-shadow:0 6px 24px rgb(0 0 0/.12);padding:.8rem 1rem;display:grid;gap:.7rem;color:var(--ink)}
.disp .row{display:grid;gap:.3rem}.disp .lab{color:var(--muted);font-size:.75rem}
.disp .seg{display:flex;gap:.3rem;flex-wrap:wrap;align-items:center}
.disp button{font:inherit;font-size:.8rem;min-height:2rem;padding:.2rem .6rem;border:1px solid var(--rule);border-radius:5px;background:var(--paper);color:var(--ink);cursor:pointer}
.disp button[aria-pressed="true"]{border-color:var(--accent);color:var(--accent);font-weight:700}
.disp button:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.disp .val{min-width:3.2rem;text-align:center;font-variant-numeric:tabular-nums}
.disp .reset{justify-self:start;border:0;padding:0;min-height:auto;color:var(--muted);text-decoration:underline;background:none}
.anc{display:block;height:0;scroll-margin-top:4rem}
h1,h2,h3,h4,li[id]{scroll-margin-top:4rem}
.flash{animation:flash 1.6s ease-out}
@keyframes flash{0%,40%{background:color-mix(in srgb,var(--accent) 22%,transparent)}100%{background:transparent}}
.backbtn{position:fixed;left:calc(var(--side) + max(16px,env(safe-area-inset-left,0px)));bottom:max(16px,env(safe-area-inset-bottom,0px));z-index:8;
  font-family:var(--sans);font-size:.9rem;min-height:2.6rem;padding:.4rem 1rem;border:1px solid var(--rule);border-radius:999px;
  background:var(--paper);color:var(--accent);box-shadow:0 4px 16px rgb(0 0 0/.14);cursor:pointer}
.backbtn[hidden],.peek[hidden]{display:none}
.peek{position:fixed;left:calc(50% + var(--side)/2);transform:translateX(-50%);bottom:max(12px,env(safe-area-inset-bottom,0px));z-index:9;
  width:min(36rem,calc(100vw - var(--side) - 24px));max-height:45vh;display:flex;flex-direction:column;background:var(--paper);
  border:1px solid var(--rule);border-radius:10px;box-shadow:0 8px 32px rgb(0 0 0/.2);font-size:.92rem;line-height:1.75}
.peek .pk-body{overflow:auto;padding:1rem 1.1rem .4rem}
.peek .pk-bar{display:flex;gap:.5rem;justify-content:flex-end;padding:.5rem .8rem .7rem;border-top:1px solid var(--rule)}
.peek button{font-family:var(--sans);font-size:.82rem;min-height:2.2rem;padding:.2rem .8rem;border:1px solid var(--rule);border-radius:6px;
  background:var(--paper);color:var(--ink);cursor:pointer}
.peek .pk-go{color:var(--accent)}
.peek .pk-bar .sp{flex:1}
.peek .pk-en[aria-pressed="true"]{border-color:var(--accent);color:var(--accent);font-weight:700}
.peek .pk-orig{display:none;font-family:var(--en);font-size:.88rem;line-height:1.65;color:var(--muted);
  border-left:2px solid var(--accent);padding:.2rem 0 .2rem .8rem;margin:.6rem 0 .2rem}
.peek.en-on .pk-orig{display:block}
@media (prefers-reduced-motion:reduce){*{scroll-behavior:auto!important}.flash{animation:none}}
"""

FIG_EM = json.load(open("data/fig_em.json", encoding="utf-8")) if os.path.exists("data/fig_em.json") else {}   # fig_scale.py

PANEL = (
    '<details class="disp"><summary>表示 ▾</summary><div class="panel">'
    '<div class="row"><span class="lab">文字の大きさ</span><div class="seg">'
    '<button type="button" data-fs="-1" aria-label="文字を小さく">A−</button><span class="val" id="fsv"></span>'
    '<button type="button" data-fs="1" aria-label="文字を大きく">A＋</button></div></div>'
    '<div class="row"><span class="lab">図の大きさ</span><div class="seg">'
    '<button type="button" data-fk="0.7">小さめ</button><button type="button" data-fk="0.85">標準</button>'
    '<button type="button" data-fk="1">大きめ</button></div></div>'
    '<div class="row"><span class="lab">1行の幅</span><div class="seg">'
    '<button type="button" data-w="30rem">狭い</button><button type="button" data-w="38rem">標準</button>'
    '<button type="button" data-w="50rem">広い</button><button type="button" data-w="none">画面いっぱい</button></div></div>'
    '<div class="row"><span class="lab">行間</span><div class="seg">'
    '<button type="button" data-lh="1.7">詰める</button><button type="button" data-lh="1.95">標準</button>'
    '<button type="button" data-lh="2.2">ゆったり</button></div></div>'
    '<div class="row"><span class="lab">書体</span><div class="seg">'
    '<button type="button" data-ff="serif">明朝</button><button type="button" data-ff="sans">ゴシック</button></div></div>'
    '<button type="button" class="reset" id="rs">元に戻す</button>'
    '</div></details>')

FONTS = ('<link rel="preconnect" href="https://fonts.googleapis.com">'
         '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Shippori+Mincho:wght@400;600&'
         'family=Zen+Kaku+Gothic+New:wght@400;700&family=Source+Serif+4:ital,wght@0,400;1,400&display=swap">')


# Link resolution (set up in main from --links): the source's own URLs for its chapters
# (e.g. /sre-book/embracing-risk#anchor) become pages of this site; anchors become unit ids.
LINKS: dict = {}
PEEKS: dict = {}      # unit id -> translated html, for targets on other pages shown in a popup


def resolve(href: str):
    """-> (href, internal, peek id or None)"""
    h = href.strip().replace(" ", "")
    base = LINKS.get("base", "")
    if base and h.startswith(base + "/"):
        h = h[len(base):]            # absolute link to the source site: may still be a page of this book
    if not LINKS or re.match(r"(https?:|mailto:)", h):
        return h, False, None
    h = re.sub(r"^(\.\./)+", "/", h)
    path, _, frag = h.partition("#")
    cur = LINKS["cur"]
    page = cur if path == "" else LINKS["pages"].get(path.rstrip("/"))
    if page is None:
        return (LINKS.get("base", "") + h if h.startswith("/") else h), False, None
    tgt = LINKS["anchors"].get(page, {}).get(frag) if frag else None
    uid = tgt["id"] if tgt else None
    if page == cur and not uid:
        return None, True, None       # anchor missing on this very page: plain text, not a jump to the top
    url =(f"{page}.html" if page != cur else "") + (f"#{uid}" if uid else "")
    peek = None
    # a short paragraph (a reference entry, a footnote-like note) opens in the popup, on this page too
    # (pp4fpgas keeps its reference list at the end of each chapter)
    if tgt and tgt.get("ja") is not None:
        PEEKS[uid] = (tgt["ja"], tgt.get("en", "")); peek = uid
    return url or f"{page}.html", True, peek


def cite_ranges(page):
    """[20]–[27]: only the two ends are links in the text. Give both the list of the works between them
    (data-range), so that the popup can offer them all."""
    A = r'<a href="([^"#]*)#[^"]*" class="in" data-peek="([^"]+)">(\d+)</a>'
    def one(m):
        p1, _, n1, sep, p2, _, n2 = m.groups(); n1, n2 = int(n1), int(n2)
        name = p1[:-5] if p1 else LINKS["cur"]
        byno = {}
        for an, t in LINKS["anchors"].get(name, {}).items():
            k = re.match(r"\[(\d+)\]", t.get("ja") or "") if an.startswith("ref-") else None
            if k: byno[int(k[1])] = t
        if p1 != p2 or not 1 < n2 - n1 < 40 or any(i not in byno for i in range(n1, n2 + 1)): return m[0]
        for i in range(n1, n2 + 1): PEEKS.setdefault(byno[i]["id"], (byno[i]["ja"], byno[i].get("en", "")))
        r = f' data-range="{p1} ' + " ".join(f"{i}={byno[i]['id']}" for i in range(n1, n2 + 1)) + '"'
        a1, a2 = m[0][:m.start(4) - m.start()], m[0][m.end(4) - m.start():]
        return a1.replace(' class="in"', ' class="in"' + r, 1) + sep + a2.replace(' class="in"', ' class="in"' + r, 1)
    return re.sub(A + r"(\]?\s*[–—-]\s*\[?)" + A, one, page) if LINKS else page


def _link(m):
    text, (url, internal, peek) = m.group(1), resolve(m.group(2))
    if url is None:
        return text
    if not internal:
        return f'<a href="{url}" target="_blank" rel="noopener">{text}</a>'
    return f'<a href="{url}" class="in"' + (f' data-peek="{peek}"' if peek else "") + f">{text}</a>"


def png_size(path):
    b = open(os.path.join("data/src", path), "rb").read(24)
    if b[:8] != b"\x89PNG\r\n\x1a\n": raise SystemExit(f"{path}: figure panels need a PNG")
    return int.from_bytes(b[16:20], "big"), int.from_bytes(b[20:24], "big")


def inline(s: str, fn_prefix="fn", words=None) -> str:
    """words: a words.Words, to make the terms and symbols of this block open their explanation"""
    s = html.escape(s, quote=False)
    codes = []                       # keep code spans away from the emphasis / link rules
    s = re.sub(r"`([^`]+)`", lambda m: codes.append(m.group(1)) or f"\x00{len(codes) - 1}\x00", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
    s = re.sub(r"\[\^(\d+)\]", lambda m: f'<sup id="r{m.group(1)}"><a href="#{fn_prefix}{m.group(1)}" class="in fn">{m.group(1)}</a></sup>', s)
    # inner brackets may be text, but not a link: "[[37](#ref)](Fig. …" is a bracketed citation, then a parenthesis
    s = re.sub(r"\[((?:[^\[\]]|\[[^\[\]]*\](?!\())+)\]\(([^)]+)\)", _link, s)
    seen = words.seen if words else None
    if words: s = words.text(s, seen)
    def code(m):
        c = codes[int(m.group(1))]; mml = inline_math(c)
        return (words.math(c, mml, seen) if words else mml) if mml else f"<code>{c}</code>"
    return re.sub(r"\x00(\d+)\x00", code, s)


def en_inline(s: str) -> str:
    s = re.sub(r"\[\^(\d+)\]", r"[\1]", s)
    return inline(s)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src"); ap.add_argument("tr"); ap.add_argument("out")
    ap.add_argument("--title", required=True); ap.add_argument("--chapter-no")
    ap.add_argument("--back", default="./"); ap.add_argument("--prev"); ap.add_argument("--next")
    ap.add_argument("--toc", help="book TOC JSON (see sidebar.py) -> docs-style sidebar")
    ap.add_argument("--book-title", default="自分用和訳"); ap.add_argument("--license", default="原文のライセンスに従い、共有・公開しない")
    ap.add_argument("--links", help="link index JSON from build_site.py (source URLs -> pages, anchors -> unit ids)")
    a = ap.parse_args()
    if a.links:
        import os
        LINKS.update(json.load(open(a.links, encoding="utf-8")))
        LINKS["cur"] = os.path.splitext(os.path.basename(a.out))[0]
    src = [json.loads(l) for l in open(a.src, encoding="utf-8") if l.strip()]
    tr = {r["id"]: r["ja"] for l in open(a.tr, encoding="utf-8") if l.strip() for r in [json.loads(l)]}

    body, notes = [], []
    open_stack: list[tuple[str, int]] = []   # (container type, container id) currently open in output

    def close_to(depth):
        while len(open_stack) > depth:
            t, _ = open_stack.pop()
            body.append({"div": "</div>", "table": "</table></div>", "tr": "</tr>", "ul": "</ul>", "ol": "</ol>", "li": "</li>", "dl": "</dl>", "aside": "</aside>",
                         "blockquote": "</blockquote>", "figure": "</figure>", "epigraph": "</div>"}[t])

    def tag_open(t, c):
        if t == "div" and c.get("dt") == "example":
            return t, '<div class="example">'
        if t == "div" and c.get("dt") == "abstract":
            return t, '<div class="note abstract"><div class="note-t">要旨</div>'
        if t == "div" and c.get("dt") == "exercise":
            return t, '<div class="note exercise"><div class="note-t">演習</div>'
        if t == "div":
            return t, '<div class="note"><div class="note-t">注記</div>'
        if t == "blockquote" and c.get("dt") == "epigraph":
            return "epigraph", '<div class="epigraph">'
        return t, {"table": '<div class="tbl"><table>', "tr": "<tr>", "ul": "<ul>", "ol": "<ol>", "li": "<li>", "dl": "<dl>", "aside": "<aside>", "blockquote": "<blockquote>",
                   "figure": "<figure>"}[t]

    guide = guide_mod.Guide(re.sub(r"\.src\.jsonl$", ".guide.json", a.src), src)
    words = words_mod.Words(re.sub(r"\.src\.jsonl$", ".words.json", a.src), src, tr)
    cites = refs_mod.popups()        # abstracts of the cited papers (refs.py), {} for a book without them
    map_at = None
    first_heading = True
    for u in src:
        k = u["kind"]
        if map_at is None and k == "para": map_at = len(body)
        ja = tr.get(u["id"], u["text"]) if u["translate"] else u["text"]
        if k == "footnote":
            notes.append((u.get("footnote"), ja, u["text"]))
            continue
        if u["text"].startswith("[CC BY-NC-ND"):
            continue
        ctx = [c for c in u.get("ctx", []) if c["t"] in ("div", "ul", "ol", "li", "dl", "aside", "blockquote", "figure", "table", "tr")]
        # align open containers with this unit's context
        keep = 0
        for (t, cid), c in zip(open_stack, ctx):
            if cid != c["id"]:
                break
            keep += 1
        close_to(keep)
        for c in ctx[keep:]:
            t, opener = tag_open(c["t"], c)
            body.append(opener); open_stack.append((c["t"] if t != "epigraph" else "epigraph", c["id"]))
            if c["t"] == "figure" and c.get("img"):
                w = f' width="{int(c["w"])}"' if str(c.get("w") or "").isdigit() else ""
                n = FIG_EM.get(c["img"].split("/")[-1])
                if n: w = f' class="fs" style="--n:{n}"'
                body.append(f'<img src="{html.escape(c["img"])}" alt="{html.escape(c.get("alt") or "")}"{w} loading="lazy">'
                            + ('<div class="zoomhint">図を押すと拡大します</div>' if n else ""))
        en = f'<div class="en" lang="en">{en_inline(u["text"])}</div>'
        if not u["translate"]:
            en = ""
        if u.get("anchors") and k != "heading":
            body.append(f'<span id="{u["id"]}" class="anc"></span>')     # link target
        if k == "heading":
            if words: words.seen.clear()      # terms are marked once per section
            in_aside = any(c["t"] == "aside" for c in ctx)
            if any(c["t"] == "div" and c.get("dt") == "example" for c in ctx):
                body.append(f'<p class="ex-t blk" tabindex="0">{inline(ja)}</p>{en}')
            elif in_aside:
                body.append(f'<div class="aside-t blk" tabindex="0">{inline(ja)}</div>{en}')
            else:
                lv = max(1, min(4, u["level"] or 2))
                if lv == 1 and first_heading:
                    if a.chapter_no:
                        body.append(f'<p class="chno">第{a.chapter_no}章</p>')
                    first_heading = False
                body.append(f'<h{lv} id="{u["id"]}" class="blk" tabindex="0">{inline(ja)}</h{lv}>{en}')
        elif k == "code":
            mml, no = display_math(u["text"])
            if mml:
                body.append(f'<div class="math">{mml}' + (f'<span class="eqno">({no})</span>' if no else "") + "</div>" + (words.eq(u["id"]) if words else ""))
            else:
                body.append(f"<pre>{html.escape(u['text'])}</pre>")
        elif k == "image":
            pass          # the <img> was written when its figure opened
        elif k == "cell":
            tg = "th" if u.get("th") else "td"
            body.append(f'<{tg}><div class="blk" tabindex="0">{inline(ja, words=words)}</div>{en}</{tg}>' if u["text"] else f"<{tg}></{tg}>")
        elif k == "caption" and any(c["t"] == "table" for c in ctx):
            body.append(f'<caption><span class="blk" tabindex="0">{inline(ja)}</span>{en}</caption>')
        elif k == "caption":
            body.append(f'<figcaption class="blk" tabindex="0">{inline(ja, words=words)}</figcaption>{en}'
                        + (words.fig(u["id"]) if words else "") + (guide.fig(u["id"]) if guide else ""))
        elif k == "term":
            body.append(f'<dt class="blk" tabindex="0">{inline(ja)}</dt><dd class="en" lang="en">{en_inline(u["text"])}</dd>')
        elif k == "byline":
            body.append(f'<p class="byline blk" tabindex="0">{inline(ja)}</p>{en}')
        elif k == "attribution":
            body.append(f'<p class="attr blk" tabindex="0">— {inline(ja)}</p>{en}')
        else:
            wrap_dd = any(c["t"] == "dl" for c in ctx)
            p = f'<p class="blk" tabindex="0">{inline(ja, words=None if u["id"] in cites else words)}</p>{en}'
            if guide and k == "para": p = guide.para(u["id"], p)
            if (cites.get(u["id"]) or {}).get("ja"):      # open the abstract from the reference list too
                PEEKS.setdefault(u["id"], (ja, u["text"]))
                p = p.replace("</p>", f' <a href="#{u["id"]}" class="in abs-b" data-peek="{u["id"]}">要旨</a></p>', 1)
            body.append(f"<dd>{p}</dd>" if wrap_dd else p)
    close_to(0)
    if guide: body.insert(map_at, guide.head(words.all() if words else ""))

    note_html = ""
    if notes:
        items = "".join(f'<li id="fn{n}"><p class="blk" tabindex="0">{inline(ja)}<a class="back" href="#r{n}">↩︎ 本文へ</a></p>'
                        f'<div class="en" lang="en">{en_inline(en)}</div></li>' for n, ja, en in notes)
        note_html = f'<section class="notes"><h2>注</h2><ol>{items}</ol></section>'
    pager = ""
    if a.prev or a.next:
        pager = ('<nav class="pager">' + (f'<a href="{a.prev}">← 前の章</a>' if a.prev else "<span></span>")
                 + (f'<a href="{a.next}">次の章 →</a>' if a.next else "<span></span>") + "</nav>")
    js = """<script>
const root=document.querySelector('main');
const sw=document.getElementById('sw');
try{if(localStorage.getItem('showEn')==='1'){sw.checked=true;root.classList.add('show')}}catch(e){}
sw.addEventListener('change',()=>{root.classList.toggle('show',sw.checked);try{localStorage.setItem('showEn',sw.checked?'1':'0')}catch(e){}});
function tog(e){const b=e.target.closest('.blk');if(!b||e.target.closest('a'))return;b.classList.toggle('open')}
root.addEventListener('click',tog);
root.addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.classList.contains('blk')){e.preventDefault();e.target.classList.toggle('open')}});
// reading settings (font size / measure / line height / typeface), kept across chapters
const de=document.documentElement, KEY='readPrefs';
const baseFs=()=>parseFloat(getComputedStyle(de).getPropertyValue('--fs'))||17.5;
let pr={};try{pr=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){}
function apply(){
  de.style.removeProperty('--fs');const fs=pr.fs||baseFs();
  if(pr.fs)de.style.setProperty('--fs',pr.fs+'px');
  pr.w?de.style.setProperty('--measure',pr.w==='none'?'100%':pr.w):de.style.removeProperty('--measure');
  pr.fk?de.style.setProperty('--figk',pr.fk):de.style.removeProperty('--figk');
  pr.lh?de.style.setProperty('--lh',pr.lh):de.style.removeProperty('--lh');
  de.style.setProperty('--bodyfont',pr.ff==='sans'?'var(--sans)':'var(--serif)');
  document.getElementById('fsv').textContent=Math.round(fs*10)/10+'px';
  document.querySelectorAll('.disp [data-fk]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.fk===(pr.fk||'0.85')));
  const cur={w:pr.w||'38rem',lh:pr.lh||'1.95',ff:pr.ff||'serif'};
  document.querySelectorAll('.disp [data-w]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.w===cur.w));
  document.querySelectorAll('.disp [data-lh]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.lh===cur.lh));
  document.querySelectorAll('.disp [data-ff]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.ff===cur.ff));
  try{localStorage.setItem(KEY,JSON.stringify(pr))}catch(e){}
  marks();
}
// figures the window is too narrow for: mark them, and open them at their intended size on tap
const figs=[...document.querySelectorAll('img.fs')];
const want=i=>{const c=getComputedStyle(de);return parseFloat(c.getPropertyValue('--fs'))*parseFloat(c.getPropertyValue('--figk'))*parseFloat(i.style.getPropertyValue('--n'))};
function marks(){figs.forEach(i=>{const cut=i.offsetWidth<want(i)*.93;i.classList.toggle('cut',cut);
  if(cut){i.tabIndex=0;i.setAttribute('role','button')}else{i.removeAttribute('tabindex');i.removeAttribute('role')}})}
function zoom(i){let d=document.getElementById('zoom');
  if(!d){d=document.createElement('dialog');d.id='zoom';d.setAttribute('aria-label','拡大した図');d.addEventListener('click',()=>d.close());document.body.append(d)}
  const m=new Image();m.src=i.src;m.alt=i.alt;m.style.width=want(i)+'px';d.replaceChildren(m);d.showModal();d.scrollTo(0,0)}
figs.forEach(i=>{i.addEventListener('click',()=>{if(i.classList.contains('cut'))zoom(i)});
  i.addEventListener('keydown',e=>{if(i.classList.contains('cut')&&(e.key==='Enter'||e.key===' ')){e.preventDefault();zoom(i)}})});
addEventListener('resize',marks);
document.querySelector('.disp .panel').addEventListener('click',e=>{
  const b=e.target.closest('button');if(!b)return;
  if(b.dataset.fs){const v=(pr.fs||baseFs())+Number(b.dataset.fs);pr.fs=Math.min(28,Math.max(13,v))}
  else if(b.dataset.w)pr.w=b.dataset.w;else if(b.dataset.fk)pr.fk=b.dataset.fk;else if(b.dataset.lh)pr.lh=b.dataset.lh;else if(b.dataset.ff)pr.ff=b.dataset.ff;
  else if(b.id==='rs')pr={};
  apply();
});
document.addEventListener('click',e=>{const d=document.querySelector('.disp');if(d.open&&!d.contains(e.target))d.open=false});
apply();
// links inside the book: footnotes and short targets on other pages open in a sheet (no jump);
// any other jump leaves a "back" button that returns to where the reader was
const PEEK=JSON.parse(document.getElementById('peek-data').textContent||'{}');
const here=location.pathname.split('/').pop()||'index.html';
const SK='backStack';let mem=[];
const getS=()=>{try{return JSON.parse(sessionStorage.getItem(SK)||'[]')}catch(e){return mem}};
const setS=s=>{mem=s;try{sessionStorage.setItem(SK,JSON.stringify(s))}catch(e){}};
const bb=document.getElementById('backbtn'),sh=document.getElementById('peek');
function showBack(){bb.hidden=!getS().length}
function flash(el){if(!el)return;const t=el.classList.contains('anc')?el.nextElementSibling||el:el;t.classList.add('flash');setTimeout(()=>t.classList.remove('flash'),1600)}
// a position is "block i of the page at offset off from the viewport top": images that load later
// shift pixel offsets, but not which paragraph the reader was on
const blks=()=>document.querySelectorAll('main .blk,main .anc');
function here_pos(from){const L=[...blks()];let i=from?L.indexOf(from.closest('.blk')):-1;
  if(i<0){i=0;for(;i<L.length;i++){if(L[i].getBoundingClientRect().bottom>0)break}}
  return {u:here,i,off:L[i]?L[i].getBoundingClientRect().top:0,y:scrollY}}
let lastA=null;
function restore(p){const fix=()=>{const el=blks()[p.i];if(el)scrollTo({top:el.getBoundingClientRect().top+scrollY-p.off});else scrollTo({top:p.y})};
  fix();[150,500,1200,2500].forEach(t=>setTimeout(fix,t));addEventListener('load',fix,{once:true})}
function push(){const s=getS();s.push(here_pos(lastA));setS(s.slice(-20));showBack()}
function go(href){
  const [p,h]=href.split('#');push();
  if(!p||p===here){const el=h&&document.getElementById(h);if(el){el.scrollIntoView({block:'center'});flash(el)}}
  else location.href=href;
}
function closePeek(){sh.hidden=true}
const pkEn=sh.querySelector('.pk-en');
function peek(ja,en,href){sh.querySelector('.pk-ja').innerHTML=ja;sh.querySelector('.pk-orig').innerHTML=en||'';
  pkEn.hidden=!en;sh.classList.toggle('en-on',!!en&&root.classList.contains('show'));
  pkEn.setAttribute('aria-pressed',sh.classList.contains('en-on'));
  const g=sh.querySelector('.pk-go');g.dataset.href=href;g.hidden=!!(lastA&&lastA.classList.contains('abs-b'));sh.hidden=false;sh.querySelector('.pk-body').scrollTop=0}
pkEn.addEventListener('click',()=>{sh.classList.toggle('en-on');pkEn.setAttribute('aria-pressed',sh.classList.contains('en-on'))});
document.addEventListener('click',e=>{
  const a=e.target.closest('a.in');if(!a||a.closest('#peek .pk-orig'))return;e.preventDefault();e.stopPropagation();
  const href=a.getAttribute('href');lastA=a.closest('#peek')?lastA:a;
  if(a.classList.contains('fn')){const n=document.getElementById(href.slice(1));
    if(n){const c=n.querySelector('.blk').cloneNode(true);c.querySelectorAll('.back').forEach(x=>x.remove());
      const en=n.querySelector('.en');peek(c.innerHTML,en?en.innerHTML:'',href);return}}
  if(a.dataset.peek&&PEEK[a.dataset.peek]){const d=PEEK[a.dataset.peek],rg=a.dataset.range;peek(d.ja,d.en,href);
    if(rg){const [pg,...L]=rg.split(' '),q=document.createElement('div');q.className='pk-rg';q.append('まとめて引用');   // pg is '' on this very page
      for(const x of L){const [n,u]=x.split('='),b=document.createElement('a');b.className='in';b.href=pg+'#'+u;b.dataset.peek=u;b.dataset.range=rg;b.textContent=n;
        if(u===a.dataset.peek)b.setAttribute('aria-current','true');q.append(b)}
      sh.querySelector('.pk-ja').prepend(q)}
    return}
  closePeek();go(href);
},true);
sh.querySelector('.pk-x').addEventListener('click',closePeek);
sh.querySelector('.pk-go').addEventListener('click',e=>{closePeek();go(e.currentTarget.dataset.href)});
addEventListener('keydown',e=>{if(e.key==='Escape')closePeek()});
bb.addEventListener('click',()=>{const s=getS(),t=s.pop();setS(s);showBack();if(!t)return;
  if(t.u===here)restore(t);else{try{sessionStorage.setItem('backTo',JSON.stringify(t))}catch(e){}location.href=t.u}});
try{const y=sessionStorage.getItem('backTo');if(y!==null){sessionStorage.removeItem('backTo');restore(JSON.parse(y))}
  else if(location.hash)flash(document.getElementById(location.hash.slice(1)))}catch(e){}
showBack();
</script>"""
    side_html, side_css, side_btn = "", "", ""
    if a.toc:
        import importlib.util, os
        spec = importlib.util.spec_from_file_location("sidebar", os.path.join(os.path.dirname(os.path.abspath(__file__)), "sidebar.py"))
        sb = importlib.util.module_from_spec(spec); spec.loader.exec_module(sb)
        cur = os.path.splitext(os.path.basename(a.out))[0]
        side_html = sb.build(json.load(open(a.toc, encoding="utf-8")), cur, book_title=a.book_title, home=a.back if a.back != "./" else "index.html")
        side_css, side_btn = sb.CSS, '<button type="button" class="side-btn" aria-label="目次を開く">☰ 目次</button>'
        js = js.replace("</script>", sb.JS + "</script>")
    if cites: side_css += refs_mod.CSS
    body = [cite_ranges(b) for b in body]
    side_css += (".peek .pk-rg{font-family:var(--sans);font-size:.76rem;color:var(--muted);display:flex;flex-wrap:wrap;gap:.3rem;align-items:center;margin-bottom:.6rem}"
                 ".peek .pk-rg a{border:1px solid var(--rule);border-radius:5px;padding:.15rem .5rem;text-decoration:none}"
                 ".peek .pk-rg a[aria-current]{background:var(--rule);font-weight:700}")
    if words: side_css += words_mod.CSS
    if guide: side_css += guide_mod.CSS; js = js.replace("</script>", guide_mod.JS + "</script>")
    if words: js = js.replace("</script>", words_mod.JS + "</script>")
    panel = PANEL.replace('<button type="button" class="reset"', words_mod.PANEL_ROW + '<button type="button" class="reset"') if words else PANEL
    doc = (f'<!doctype html><html lang="ja"><head><meta charset="utf-8">'
           f'<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
           f'<meta name="claude:viewport-fit-sides" content="cover">'
           f"<title>{html.escape(a.title)}</title>{FONTS}<style>{CSS}{side_css}</style></head><body>{side_html}"
           f'<div class="bar"><div class="in">{side_btn}<a href="{a.back}">← 表紙</a><span class="sp"></span>'
           f'<label><input type="checkbox" id="sw"> <span>原文<span class="opt">も表示</span></span></label>{guide_mod.SWITCH if guide else ""}{panel}</div></div>'
           f'<main><p class="lic">自分専用の訳({html.escape(a.license)})。段落をタップするとその段落の原文が出ます。</p>'
           + "\n".join(body) + note_html + pager + "</main>"
           + '<button type="button" id="backbtn" class="backbtn" hidden>← 戻る</button>'
           + '<div id="peek" class="peek" role="dialog" aria-label="リンク先" hidden><div class="pk-body">'
             '<div class="pk-ja"></div><div class="pk-orig" lang="en"></div></div>'
             '<div class="pk-bar"><button type="button" class="pk-en" aria-pressed="false">原文</button>' + (words_mod.PREV if words else "") + '<span class="sp"></span>'
             '<button type="button" class="pk-go">そこへ移動</button><button type="button" class="pk-x">閉じる</button></div></div>'
           + ('<script type="application/json" id="word-data">' + json.dumps(words.data(png_size), ensure_ascii=False).replace("</", "<\\/") + "</script>" if words else "")
           + '<script type="application/json" id="peek-data">'
           + json.dumps({k: refs_mod.popup_html(cites[k], ja, inline) if k in cites else {"ja": inline(ja), "en": en_inline(en)}
                         for k, (ja, en) in list(PEEKS.items())},
                        ensure_ascii=False).replace("</", "<\\/") + "</script>"
           + js + "</body></html>")
    open(a.out, "w", encoding="utf-8").write(doc)
    print(a.out)


if __name__ == "__main__":
    main()
