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
:root{--fs:17.5px;--lh:1.95;--measure:38rem;--bodyfont:var(--serif)}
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
figcaption{font-family:var(--sans);font-size:.85rem;color:var(--muted);margin-top:.5rem;text-indent:0}
pre{background:var(--code);padding:1rem;border-radius:6px;overflow-x:auto;font-family:var(--mono);font-size:.82rem;line-height:1.6;margin:1.2rem 0}
code{font-family:var(--mono);font-size:.88em}
sup a{font-family:var(--sans);font-size:.72em;color:var(--accent);text-decoration:none;padding:0 .1em}
a{color:var(--accent);text-underline-offset:3px}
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
@media (prefers-reduced-motion:reduce){*{scroll-behavior:auto!important}}
"""

PANEL = (
    '<details class="disp"><summary>表示 ▾</summary><div class="panel">'
    '<div class="row"><span class="lab">文字の大きさ</span><div class="seg">'
    '<button type="button" data-fs="-1" aria-label="文字を小さく">A−</button><span class="val" id="fsv"></span>'
    '<button type="button" data-fs="1" aria-label="文字を大きく">A＋</button></div></div>'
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


def inline(s: str, fn_prefix="fn") -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
    s = re.sub(r"\[\^(\d+)\]", lambda m: f'<sup id="r{m.group(1)}"><a href="#{fn_prefix}{m.group(1)}">{m.group(1)}</a></sup>', s)
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2" target="_blank" rel="noopener">\1</a>', s)
    return s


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
    a = ap.parse_args()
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
        if t == "div":
            return t, '<div class="note"><div class="note-t">注記</div>'
        if t == "blockquote" and c.get("dt") == "epigraph":
            return "epigraph", '<div class="epigraph">'
        return t, {"table": '<div class="tbl"><table>', "tr": "<tr>", "ul": "<ul>", "ol": "<ol>", "li": "<li>", "dl": "<dl>", "aside": "<aside>", "blockquote": "<blockquote>",
                   "figure": "<figure>"}[t]

    first_heading = True
    for u in src:
        k = u["kind"]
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
                body.append(f'<img src="{html.escape(c["img"])}" alt="{html.escape(c.get("alt") or "")}"{w} loading="lazy">')
        en = f'<div class="en" lang="en">{en_inline(u["text"])}</div>'
        if k == "heading":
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
            body.append(f"<pre>{html.escape(u['text'])}</pre>")
        elif k == "image":
            pass          # the <img> was written when its figure opened
        elif k == "cell":
            tg = "th" if u.get("th") else "td"
            body.append(f'<{tg}><div class="blk" tabindex="0">{inline(ja)}</div>{en}</{tg}>' if u["text"] else f"<{tg}></{tg}>")
        elif k == "caption" and any(c["t"] == "table" for c in ctx):
            body.append(f'<caption><span class="blk" tabindex="0">{inline(ja)}</span>{en}</caption>')
        elif k == "caption":
            body.append(f'<figcaption class="blk" tabindex="0">{inline(ja)}</figcaption>{en}')
        elif k == "term":
            body.append(f'<dt class="blk" tabindex="0">{inline(ja)}</dt><dd class="en" lang="en">{en_inline(u["text"])}</dd>')
        elif k == "byline":
            body.append(f'<p class="byline blk" tabindex="0">{inline(ja)}</p>{en}')
        elif k == "attribution":
            body.append(f'<p class="attr blk" tabindex="0">— {inline(ja)}</p>{en}')
        else:
            wrap_dd = any(c["t"] == "dl" for c in ctx)
            p = f'<p class="blk" tabindex="0">{inline(ja)}</p>{en}'
            body.append(f"<dd>{p}</dd>" if wrap_dd else p)
    close_to(0)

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
  pr.lh?de.style.setProperty('--lh',pr.lh):de.style.removeProperty('--lh');
  de.style.setProperty('--bodyfont',pr.ff==='sans'?'var(--sans)':'var(--serif)');
  document.getElementById('fsv').textContent=Math.round(fs*10)/10+'px';
  const cur={w:pr.w||'38rem',lh:pr.lh||'1.95',ff:pr.ff||'serif'};
  document.querySelectorAll('.disp [data-w]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.w===cur.w));
  document.querySelectorAll('.disp [data-lh]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.lh===cur.lh));
  document.querySelectorAll('.disp [data-ff]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.ff===cur.ff));
  try{localStorage.setItem(KEY,JSON.stringify(pr))}catch(e){}
}
document.querySelector('.disp .panel').addEventListener('click',e=>{
  const b=e.target.closest('button');if(!b)return;
  if(b.dataset.fs){const v=(pr.fs||baseFs())+Number(b.dataset.fs);pr.fs=Math.min(28,Math.max(13,v))}
  else if(b.dataset.w)pr.w=b.dataset.w;else if(b.dataset.lh)pr.lh=b.dataset.lh;else if(b.dataset.ff)pr.ff=b.dataset.ff;
  else if(b.id==='rs')pr={};
  apply();
});
document.addEventListener('click',e=>{const d=document.querySelector('.disp');if(d.open&&!d.contains(e.target))d.open=false});
apply();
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
    doc = (f'<!doctype html><html lang="ja"><head><meta charset="utf-8">'
           f'<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
           f'<meta name="claude:viewport-fit-sides" content="cover">'
           f"<title>{html.escape(a.title)}</title>{FONTS}<style>{CSS}{side_css}</style></head><body>{side_html}"
           f'<div class="bar"><div class="in">{side_btn}<a href="{a.back}">← 表紙</a><span class="sp"></span>'
           f'<label><input type="checkbox" id="sw"> 原文も表示</label>{PANEL}</div></div>'
           f'<main><p class="lic">自分専用の訳({html.escape(a.license)})。段落をタップするとその段落の原文が出ます。</p>'
           + "\n".join(body) + note_html + pager + "</main>" + js + "</body></html>")
    open(a.out, "w", encoding="utf-8").write(doc)
    print(a.out)


if __name__ == "__main__":
    main()
