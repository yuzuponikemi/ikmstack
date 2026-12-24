#!/usr/bin/env python3
"""Convert a book written as GitHub Markdown, one file per chapter (e.g. FreeRTOS/FreeRTOS-Kernel-Book),
into HTMLBook chapter files that segment.py reads.
Usage: python -I -X utf8 md2htmlbook.py <repo dir> <out dir> <name>=<file.md> ... [--media media]
  e.g. md2htmlbook.py raw/repo data/src ch01=ch01.md ch02=ch02.md abbr=abbreviations.md
Needs pandoc (pip/uv: pypandoc_binary). What it does, past pandoc's gfm -> html:
- sections -> data-type chapter/sect1/...; the chapter number is dropped from the h1 ("# 4 Task Management")
- <a name=X> link targets -> <a id=X> (segment.py records ids as the next unit's anchors)
- a caption paragraph "***Figure 4.1*** *text*" / Listing / Table joins the image, code block or table
  just before it (tables: also just after) as <figure><figcaption> / <caption>; the *** rules around figures go
- blockquotes (notes in this style of book) -> note boxes; footnotes -> data-type footnote(s)
- image paths <media>/x -> images/x (copy the files to <out dir>/images yourself)
Links like "ch02.md#25-data-types" are kept: map them in book.json "links" {"paths": {"ch02": "ch02.md"}}."""
import re, sys, pypandoc

repo, out = sys.argv[1], sys.argv[2]
args = [a for a in sys.argv[3:] if not a.startswith("--")]
media = "media"
if "--media" in sys.argv:
    media = sys.argv[sys.argv.index("--media") + 1]; args.remove(media)

LAB = r'(?:<strong><em>|<em><strong>)(?:Figure|Listing|Table)\b'
CAP = r'<p>' + LAB + r'.*?</p>'
LEVEL = {1: "chapter", 2: "sect1", 3: "sect2", 4: "sect3", 5: "sect4"}


def convert(md):
    md = re.sub(r'<a name="([^"]+)"[^>]*>\s*</a>', r'<a id="\1"></a>', md)
    md = re.sub(r'</i></h\d>', '', md)                       # stray closing tags in a few captions
    # an anchor line right above a "---" rule would turn into an empty setext heading
    md = re.sub(r'(</a>)[ \t]*\n(?=[ \t]*(?:-{3,}|\*{3,}|\* \* \*)[ \t]*\n)', r'\1\n\n', md)
    md = re.sub(r'(?m)^</?br\s*/?>\s*$', '', md)
    h = pypandoc.convert_text(md, "html", format="gfm", extra_args=["--section-divs", "--wrap=none", "--syntax-highlighting=none"])
    h = re.sub(r'<hr\s*/?>', '', h)
    # sections
    h = re.sub(r'<section id="([^"]*)" class="level(\d)">',
               lambda m: f'<section data-type="{LEVEL.get(int(m.group(2)), "sect4")}" id="{m.group(1)}">', h)
    h = re.sub(r'(<h1[^>]*>)\s*\d+\s+', r'\1', h, count=1)
    # an <a id> alone in a paragraph: keep it bare (no empty <p>)
    h = re.sub(r'<p>\s*((?:<a id="[^"]+"></a>\s*)+)</p>', r'\1', h)
    # captions
    # an image whose caption sits in the same paragraph
    h = re.sub(r'<p>\s*(<img[^>]*>)\s*(?:<br\s*/?>)?\s*(' + LAB + r'.*?)</p>',
               r'<figure>\1<figcaption>\2</figcaption></figure>', h, flags=re.S)
    blk = r'(<pre[^>]*>(?:(?!</pre>).)*</pre>|<p>\s*<img[^>]*>\s*</p>)'   # one block only, not a run of them
    h = re.sub(blk + r'\s*((?:<a id="[^"]+"></a>\s*)*)(' + CAP + ')',
               lambda m: f'{m.group(2)}<figure>{m.group(1)}<figcaption>{m.group(3)[3:-4]}</figcaption></figure>', h, flags=re.S)
    def tcap(t, c):
        return t.replace(">", f"><caption>{c[3:-4]}</caption>", 1)
    h = re.sub(r'(<table[^>]*>.*?</table>)\s*(' + CAP + ')', lambda m: tcap(m.group(1), m.group(2)), h, flags=re.S)
    h = re.sub(r'(' + CAP + r')\s*((?:<a id="[^"]+"></a>\s*)*)(<table[^>]*>.*?</table>)',
               lambda m: m.group(2) + tcap(m.group(3), m.group(1)), h, flags=re.S)
    h = re.sub(r'<p>\s*(<img[^>]*>)\s*</p>', r'<figure>\1</figure>', h)
    # an anchor "fig12.3" put away from its figure (a row of anchors above a row of figures):
    # move it onto the figure / table whose caption carries that label
    KIND = {"fig": "Figure", "list": "Listing", "table": "Table", "tbl": "Table"}
    for aid, kind, num in re.findall(r'<a id="((fig|list|table|tbl)([\d.]+))"></a>', h):
        pat = r'(<figure>|<table[^>]*>)((?:(?!</figure>|</table>).)*?<(?:fig)?caption>' + LAB.replace(
            r'(?:Figure|Listing|Table)\b', KIND[kind] + " " + re.escape(num) + r'\b') + ')'
        m = re.search(pat, h, flags=re.S)
        if not m or h[:m.start()].rstrip().endswith(f'<a id="{aid}"></a>'):
            continue          # already right above its figure
        h = h.replace(f'<a id="{aid}"></a>', "", 1)
        h = re.sub(pat, lambda x: x.group(1)[:-1] + f' id="{aid}">' + x.group(2), h, count=1, flags=re.S)
    h = h.replace(f'src="./{media}/', 'src="images/').replace(f'src="{media}/', 'src="images/')
    # notes
    h = h.replace("<blockquote>", '<div data-type="note">').replace("</blockquote>", "</div>")
    # footnotes
    h = re.sub(r'<a href="#fn(\d+)" class="footnote-ref"[^>]*><sup>\d+</sup></a>',
               r'<a data-type="noteref" href="#fn\1">\1</a>', h)
    def fns(m):
        items = re.findall(r'<li id="fn(\d+)">(.*?)</li>', m.group(0), flags=re.S)
        body = "".join(f'<p data-type="footnote" id="fn{n}"><sup>{n}</sup>'
                       + re.sub(r'</?p>|<a href="#fnref\d+"[^>]*>.*?</a>', "", t).strip() + "</p>"
                       for n, t in items)
        return f'<div data-type="footnotes">{body}</div>'
    h = re.sub(r'<section id="footnotes".*?</section>', fns, h, flags=re.S)
    return f'<!doctype html><html><body>\n{h}\n</body></html>\n'


for a in args:
    name, f = a.split("=", 1)
    html = convert(open(f"{repo}/{f}", encoding="utf-8").read())
    open(f"{out}/{name}.html", "w", encoding="utf-8", newline="\n").write(html)
    print(name, f, html.count("<figcaption>"), "captions", html.count("<caption>"), "table captions",
          html.count('data-type="footnote"'), "footnotes")
