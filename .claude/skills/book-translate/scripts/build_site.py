#!/usr/bin/env python3
"""Build the self-only reading site: one page per translated chapter (render_html.py) plus the
table of contents in index.html, grouped by the book's parts. Pages chain prev/next in reading order.
Usage (from the work dir): python -I -X utf8 <skill>/scripts/build_site.py <site dir> [index template]
The template's <ol class="toc">…</ol> block is replaced; everything else in it is kept.
Book layout comes from data/book.json:
  {"title": "...", "license": "...", "order": ["foreword", "pr01", "part1", "ch01", ...],
   "parts": {"part1": "第I部 …"}, "labels": {"foreword": "序文"}, "unnumbered": ["ch26"],
   "labeled": ["appa"]}
Pages named chNN get chapter number NN unless listed in "unnumbered". Pages listed in "labeled" show
their "labels" text (e.g. "付録A") in the number column of both tables of contents (cover and sidebar).
A part (partN) is a heading in the TOC; when its source has text beyond the title (the SRE book's
part intros run up to ~1,200 words and a figure), it also gets a page, listed right under it."""
import html, json, os, re, shutil, subprocess, sys
S = os.path.dirname(os.path.abspath(__file__))

site = sys.argv[1]
tmpl = sys.argv[2] if len(sys.argv) > 2 else os.path.join(S, "..", "assets", "index_template.html")
CFG = json.load(open("data/book.json", encoding="utf-8"))
ORDER, PARTS, LABEL = CFG["order"], CFG.get("parts", {}), CFG.get("labels", {})
UNNUM = set(CFG.get("unnumbered", []))
LABELED = set(CFG.get("labeled", []))
if LABELED - LABEL.keys():
    sys.exit(f'book.json: "labeled" pages without a "labels" entry: {sorted(LABELED - LABEL.keys())}')
BOOK = ["--book-title", CFG.get("title", "自分用和訳")] + (["--license", CFG["license"]] if CFG.get("license") else [])
load = lambda p: [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
def has_body(c):   # a part page with more than its title
    return any(u["kind"] != "heading" and u["translate"] for u in load(f"data/{c}.src.jsonl"))
pages = [c for c in ORDER if os.path.exists(f"data/{c}.B.jsonl") and (not c.startswith("part") or has_body(c))]
os.makedirs(f"{site}/images", exist_ok=True)
for f in os.listdir("data/src/images"):
    shutil.copy(f"data/src/images/{f}", f"{site}/images/{f}")
toc = []
def toc_no(c):   # what the number column shows: chapter number, label, or nothing
    if c in LABELED: return LABEL[c]
    return str(int(c[2:])) if c.startswith("ch") and c not in UNNUM else None
def title_of(c):
    src = load(f"data/{c}.src.jsonl"); tr = {r["id"]: r["ja"] for r in load(f"data/{c}.B.jsonl")}
    h = next(u for u in src if u["kind"] == "heading")
    words = sum(len(u["text"].split()) for u in src if u["translate"])
    return tr.get(h["id"], h["text"]), words
def plain(s):   # heading text for the sidebar: drop inline markdown and footnote refs
    s = re.sub(r"\[\^\d+\]", "", s); s = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
    return re.sub(r"[*`]", "", s).strip()
def heads_of(c):
    src = load(f"data/{c}.src.jsonl"); tr = {r["id"]: r["ja"] for r in load(f"data/{c}.B.jsonl")}
    return [{"id": u["id"], "lv": u["level"], "t": plain(tr.get(u["id"], u["text"]))} for u in src
            if u["kind"] == "heading" and u["level"] in (2, 3)
            and not any(x["t"] in ("aside", "div") for x in u.get("ctx", []))]
book = []   # sidebar TOC (sidebar.py format)
for c in ORDER:
    if c.startswith("part"):
        book.append({"type": "part", "title": PARTS[c]})
        if c in pages:
            book.append({"type": "ch", "c": c, "href": f"{c}.html", "no": None, "title": "この部について", "heads": heads_of(c)})
    elif c in pages:
        book.append({"type": "ch", "c": c, "href": f"{c}.html", "no": toc_no(c), "title": plain(title_of(c)[0]), "heads": heads_of(c)})
toc_path = "data/book.toc.json"
json.dump(book, open(toc_path, "w", encoding="utf-8"), ensure_ascii=False)
# Links between pages: book.json "links": {"base": "https://site", "paths": {"ch03": "/book/embracing-risk"}}
# maps the source's URLs to pages; each unit's "anchors" (element ids, from segment.py) map to the
# unit's id. Short targets (paragraphs, list items, footnotes) carry their translation for the popup.
LK = CFG.get("links")
link_args = []
if LK:
    anchors = {}
    for c in pages:
        tr = {r["id"]: r["ja"] for r in load(f"data/{c}.B.jsonl")}
        m = anchors.setdefault(c, {})
        for u in load(f"data/{c}.src.jsonl"):
            ja = tr.get(u["id"], u["text"])
            tid = f"fn{u['footnote']}" if u["kind"] == "footnote" and u.get("footnote") else u["id"]
            short = u["kind"] in ("para", "item", "footnote") and (len(ja) < 800 or any(x.startswith("ref-") for x in u.get("anchors") or []))
            for an in u.get("anchors", []):
                m.setdefault(an, {"id": tid, "ja": ja if short else None, "en": u["text"] if short else None})
    lk = {"base": LK.get("base", ""), "pages": {p.rstrip("/"): c for c, p in LK.get("paths", {}).items()}, "anchors": anchors}
    json.dump(lk, open("data/book.links.json", "w", encoding="utf-8"), ensure_ascii=False)
    link_args = ["--links", "data/book.links.json"]
for i, c in enumerate(pages):
    t, words = title_of(c)
    no = str(int(c[2:])) if c.startswith("ch") and c not in UNNUM else None
    full = (f"第{no}章 " if no else "") + t
    cmd = [sys.executable, "-I", "-X", "utf8", f"{S}/render_html.py", f"data/{c}.src.jsonl", f"data/{c}.B.jsonl",
           f"{site}/{c}.html", "--title", full, "--toc", toc_path] + BOOK + link_args
    if no: cmd += ["--chapter-no", no]
    if i > 0: cmd += ["--prev", f"{pages[i-1]}.html"]
    if i < len(pages) - 1: cmd += ["--next", f"{pages[i+1]}.html"]
    subprocess.run(cmd, check=True, capture_output=True)
    sub = f"約{round(words, -1):,}語"
    toc.append((c, toc_no(c), t, sub))
have = {c for c, *_ in toc}
items = []
for c in ORDER:
    if c.startswith("part"):
        items.append(f'<li class="part"><span class="no"></span><div class="pt">{PARTS[c]}</div></li>')
        row = next((r for r in toc if r[0] == c), None)
        if row:
            items.append(f'<li><span class="no"></span><div><a class="t" href="{c}.html">この部について</a>'
                         f'<div class="sub">{row[3]}</div></div></li>')
        continue
    row = next((r for r in toc if r[0] == c), None)
    if row:
        _, no, t, sub = row
        style = ' style="white-space:nowrap"' if c in LABELED else ""   # a label is wider than a number
        items.append(f'<li><span class="no"{style}>{html.escape(no or "")}</span><div><a class="t" href="{c}.html">{html.escape(t)}</a>'
                     f'<div class="sub">{sub}</div></div></li>')
    else:
        items.append(f'<li class="later"><span class="no"></span><div><span class="t">{c}</span><div class="sub">未訳</div></div></li>')
doc = open(tmpl, encoding="utf-8").read().replace("{{TITLE}}", html.escape(CFG.get("title", "自分用和訳"))).replace("{{LICENSE}}", html.escape(CFG.get("license", "")))
doc = re.sub(r'<ol class="toc">.*?</ol>', '<ol class="toc">\n    ' + "\n    ".join(items) + "\n  </ol>", doc, flags=re.S)
if ".toc li.part" not in doc:
    doc = doc.replace("</style>", ".toc li.part{border-bottom:0;padding:1.4rem 0 .2rem}.toc .pt{font-family:var(--display);font-weight:700;color:var(--muted);letter-spacing:.08em}\n</style>")
open(f"{site}/index.html", "w", encoding="utf-8").write(doc)
print(f"{len(pages)} pages -> {site}")
