#!/usr/bin/env python3
"""Helpers for the book-translate skill (stdlib only).

  batch    <src.jsonl> <out.json> [--max-words 1500]
           group units into translation batches, breaking at level<=2 headings,
           and attach each footnote to the batch that references it.
  check    <src.jsonl> <tr.jsonl> <prep.json> [--json out.json]
           mechanical checks: missing units, markup preservation, glossary
           compliance, length-ratio outliers, sentence-count mismatch.
  render   <src.jsonl> <tr.jsonl> <out.md>
           canonical form (rust-lang-ja style): each source unit kept as an HTML
           comment directly above its Japanese translation.
  html     <src.jsonl> <tr.jsonl> <out.html> [--title T]
           reading view: Japanese only, click a paragraph to toggle the original.
  compare  <src.jsonl> <a.jsonl> <b.jsonl> <out.html> <key.json> [--n 12 --seed 7]
           blind pairwise sheet: N excerpts, versions shuffled as X/Y; the
           answer key (which is A/B) goes to key.json, not into the HTML.

Translation files are JSONL {"id","ja"}.
"""
from __future__ import annotations

import argparse
import html
import json
import random
import re
import statistics
import sys


def load_jsonl(p):
    return [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]


def tr_map(p):
    return {r["id"]: r["ja"] for r in load_jsonl(p)}


# ---------------------------------------------------------------- batch
def cmd_batch(a):
    src = load_jsonl(a.src)
    fn_of = {u["footnote"]: u["id"] for u in src if u["kind"] == "footnote" and u.get("footnote")}
    body = [u for u in src if u["kind"] != "footnote"]
    batches, cur, words = [], [], 0
    for u in body:
        brk = u["kind"] == "heading" and (u["level"] or 9) <= 2 and cur
        if brk or (words > a.max_words and u["kind"] == "heading"):
            batches.append(cur); cur, words = [], 0
        cur.append(u["id"]); words += len(u["text"].split())
    if cur:
        batches.append(cur)
    # merge tiny batches into the previous one
    merged = []
    for b in batches:
        w = sum(len(next(x for x in src if x["id"] == i)["text"].split()) for i in b)
        if merged and w < 150:
            merged[-1].extend(b)
        else:
            merged.append(b)
    by_id = {u["id"]: u for u in src}
    for b in merged:
        refs = set()
        for i in b:
            refs |= {int(n) for n in re.findall(r"\[\^(\d+)\]", by_id[i]["text"])}
        b.extend(fn_of[n] for n in sorted(refs) if n in fn_of)
    json.dump(merged, open(a.out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    for k, b in enumerate(merged):
        w = sum(len(by_id[i]["text"].split()) for i in b)
        print(f"batch {k}: {len(b)} units, {w} words, {b[0]}..{b[-1]}")


# ---------------------------------------------------------------- check
EN_SENT = re.compile(r"[.!?](?=[\s\"”’)]|$)")
JA_SENT = re.compile(r"[。！？]")


def _strip_md(s):
    return re.sub(r"\]\([^)]*\)", "]", s)


def cmd_check(a):
    src = {u["id"]: u for u in load_jsonl(a.src)}
    tr = tr_map(a.tr)
    prep = json.load(open(a.prep, encoding="utf-8"))
    if isinstance(prep, list):   # book glossary: only the entries this chapter introduced or shares
        ch = next(iter(src)).rsplit("-", 1)[0]
        prep = [g for g in prep if not g.get("chapters") or ch in g["chapters"]]
    res = {"missing": [], "markup": [], "glossary": [], "length_outliers": [], "sentence_mismatch": [],
           "kept_verbatim": []}
    ratios = {}
    for i, u in src.items():
        if not u["translate"]:
            continue
        ja = tr.get(i)
        if not ja:
            res["missing"].append(i); continue
        en = u["text"]
        for pat, name in ((r"\[\^\d+\]", "footnote"), (r"`[^`]+`", "code"), (r"\]\([^)]+\)", "link")):
            if sorted(re.findall(pat, en)) != sorted(re.findall(pat, ja)):
                res["markup"].append({"id": i, "kind": name})
        if _strip_md(ja).strip() == _strip_md(en).strip():
            res["kept_verbatim"].append(i)   # e.g. bibliographic footnotes left in English
            continue
        if isinstance(prep, list):   # v2 book glossary: one term per entry with en_forms
            for g in prep:
                forms = g.get("en_forms") or [g["en"]]
                if any(re.search(r"\b" + re.escape(f) + r"\b", en, re.I) for f in forms) and g["ja"] not in ja:
                    res["glossary"].append({"id": i, "en": g["en"], "ja": g["ja"]})
            el, jl = len(_strip_md(en)), len(_strip_md(ja))
            if el >= 80:
                ratios[i] = jl / el
            ne, nj = len(EN_SENT.findall(en)), len(JA_SENT.findall(ja))
            if u["kind"] in ("para", "footnote") and ne >= 2 and nj < ne * 0.6:
                res["sentence_mismatch"].append({"id": i, "en_sent": ne, "ja_sent": nj})
            continue
        for g in prep["glossary"]:
            alts = [x.strip() for x in re.split(r"[/／]", g["ja"]) if x.strip()]
            en_alts = [x.strip() for x in g["en"].split("/") if x.strip()]
            for k, en_t in enumerate(en_alts):
                # paired lists ("A / B" -> "a / b"): accept the paired rendering or any alternative
                want = [alts[k]] if len(alts) == len(en_alts) else alts
                if re.search(r"\b" + re.escape(en_t) + r"\b", en, re.I) and not any(x in ja for x in want + alts):
                    res["glossary"].append({"id": i, "en": en_t, "ja": g["ja"]})
        el, jl = len(_strip_md(en)), len(_strip_md(ja))
        if el >= 80:
            ratios[i] = jl / el
        ne, nj = len(EN_SENT.findall(en)), len(JA_SENT.findall(ja))
        if u["kind"] in ("para", "footnote") and ne >= 2 and nj < ne * 0.6:
            res["sentence_mismatch"].append({"id": i, "en_sent": ne, "ja_sent": nj})
    if isinstance(prep, list):
        # integration check: for "併記" terms, the FIRST occurrence in the chapter (source order)
        # must carry the English (e.g. 天才神話(Genius Myth)); later ones should not repeat it.
        res["first_mention_missing"], res["first_mention_repeated"] = [], []
        for g in prep:
            if g.get("first_mention") != "併記":
                continue
            forms = g.get("en_forms") or [g["en"]]
            hits = [i for i, u in src.items() if u["translate"] and i in tr and u["kind"] != "heading"
                    and any(re.search(r"\b" + re.escape(f) + r"\b", u["text"], re.I) for f in forms)]
            if not hits:
                continue
            has_en = lambda i: re.search(re.escape(g["en"].split(" (")[0]), tr[i], re.I) is not None
            if not has_en(hits[0]):
                res["first_mention_missing"].append({"id": hits[0], "en": g["en"], "ja": g["ja"]})
            for i in hits[1:]:
                if has_en(i) and src[i]["kind"] != "heading":
                    res["first_mention_repeated"].append({"id": i, "en": g["en"]})
    if len(ratios) > 5:
        mu, sd = statistics.mean(ratios.values()), statistics.pstdev(ratios.values())
        for i, r in ratios.items():
            if sd and abs(r - mu) / sd > 2.5:
                res["length_outliers"].append({"id": i, "ratio": round(r, 3)})
        res["length_ratio_mean"] = round(mu, 3)
    summary = {k: len(v) for k, v in res.items() if isinstance(v, list)}
    print(json.dumps(summary, ensure_ascii=False))
    if a.json:
        json.dump(res, open(a.json, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


# ---------------------------------------------------------------- render
def cmd_render(a):
    src, tr = load_jsonl(a.src), tr_map(a.tr)
    out = []
    for u in src:
        ja = tr.get(u["id"], "⟦未訳⟧") if u["translate"] else u["text"]
        en = u["text"].replace("--", "- -")
        out.append(f"<!-- {u['id']} EN: {en} -->")
        if u["kind"] == "heading":
            out.append("#" * (u["level"] or 2) + " " + ja)
        elif u["kind"] == "code":
            out.append("```\n" + u["text"] + "\n```")
        elif u["kind"] == "image":
            continue
        elif u["kind"] == "footnote":
            out.append(f"[^{u.get('footnote')}]: {ja}")
        elif u["kind"] in ("quote", "attribution"):
            out.append("> " + ja)
        else:
            out.append(ja)
        out.append("")
    open(a.out, "w", encoding="utf-8", newline="\n").write("\n".join(out))
    print(a.out)


# ---------------------------------------------------------------- html
CSS = """
:root{color-scheme:light dark;--bg:#fbfaf7;--fg:#1d1d1f;--mut:#6b6b70;--acc:#2f5d8a;--card:#f1efe9}
@media (prefers-color-scheme:dark){:root{--bg:#18181a;--fg:#e8e6e1;--mut:#9a9aa0;--acc:#8db4dd;--card:#232326}}
body{background:var(--bg);color:var(--fg);font-family:"Hiragino Mincho ProN","Yu Mincho",serif;line-height:1.95;
max-width:42rem;margin:2rem auto;padding:0 1.2rem;font-size:17px}
h1,h2,h3,h4{font-family:"Hiragino Sans","Yu Gothic",sans-serif;line-height:1.4}
.u{cursor:pointer;border-radius:4px}.u:hover{background:var(--card)}
.en{display:none;font-family:Georgia,serif;color:var(--mut);font-size:.92em;border-left:3px solid var(--acc);
padding:.3rem .8rem;margin:.2rem 0 1rem}.u.open+.en{display:block}
pre{background:var(--card);padding:1rem;overflow:auto;font-size:.85em}
.fn{font-size:.9em;color:var(--mut)}blockquote{border-left:3px solid var(--mut);margin-left:0;padding-left:1rem}
.note{font-family:sans-serif;font-size:.8rem;color:var(--mut)}
"""


def md_inline(s):
    s = html.escape(s, quote=False)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
    s = re.sub(r"\[\^(\d+)\]", r'<sup><a href="#fn\1">\1</a></sup>', s)
    s = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', s)
    return s


def cmd_html(a):
    src, tr = load_jsonl(a.src), tr_map(a.tr)
    parts = [f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
             f"<title>{html.escape(a.title)}</title><style>{CSS}</style>"
             f"<p class=note>自分専用の訳(CC BY-NC-ND 4.0 の原文の翻案。共有・公開しない)。段落をクリックすると原文を表示。</p>"]
    for u in src:
        ja = tr.get(u["id"], "⟦未訳⟧") if u["translate"] else u["text"]
        en = md_inline(u["text"])
        k = u["kind"]
        if k == "heading":
            lv = min(4, (u["level"] or 2))
            body = f"<h{lv} class=u>{md_inline(ja)}</h{lv}>"
        elif k == "code":
            parts.append(f"<pre>{html.escape(u['text'])}</pre>"); continue
        elif k == "image":
            continue
        elif k == "footnote":
            n = u.get("footnote")
            body = f"<p class='u fn' id='fn{n}'>{n}. {md_inline(ja)}</p>"
        elif k in ("quote", "attribution"):
            body = f"<blockquote class=u>{md_inline(ja)}</blockquote>"
        else:
            body = f"<p class=u>{md_inline(ja)}</p>"
        parts.append(body + f"<div class=en>{en}</div>")
    parts.append("<script>document.querySelectorAll('.u').forEach(e=>e.onclick=()=>e.classList.toggle('open'))</script>")
    open(a.out, "w", encoding="utf-8").write("\n".join(parts))
    print(a.out)


# ---------------------------------------------------------------- compare
def cmd_compare(a):
    src = [u for u in load_jsonl(a.src) if u["translate"] and u["kind"] == "para" and len(u["text"].split()) >= 50]
    A, B = tr_map(a.a), tr_map(a.b)
    rnd = random.Random(a.seed)
    pick = sorted(rnd.sample(src, min(a.n, len(src))), key=lambda u: u["id"])
    key, items = {}, []
    for k, u in enumerate(pick, 1):
        flip = rnd.random() < 0.5
        x, y = (B, A) if flip else (A, B)
        key[str(k)] = {"id": u["id"], "X": "B" if flip else "A", "Y": "A" if flip else "B"}
        items.append(f"""<section><h3>{k}. <span class=note>{u['id']}</span></h3>
<details><summary class=note>原文</summary><p class=en style='display:block'>{md_inline(u['text'])}</p></details>
<div class=pair><div><b>X</b><p>{md_inline(x.get(u['id'],''))}</p></div><div><b>Y</b><p>{md_inline(y.get(u['id'],''))}</p></div></div>
<p class=note>読みやすいのは: <label><input type=radio name=q{k} value=X> X</label> <label><input type=radio name=q{k} value=Y> Y</label>
<label><input type=radio name=q{k} value=same> 同程度</label> ｜ 誤訳・訳抜けに気づいたら: <input name=c{k} size=30></p></section>""")
    extra = ".pair{display:grid;grid-template-columns:1fr 1fr;gap:1rem}@media(max-width:700px){.pair{grid-template-columns:1fr}}" \
            ".pair>div{background:var(--card);padding:.6rem .9rem;border-radius:6px}body{max-width:64rem}"
    js = """<p><button onclick="const r={};document.querySelectorAll('input').forEach(i=>{if(i.type!=='radio'||i.checked)r[i.name]=i.value});
navigator.clipboard.writeText(JSON.stringify(r));this.textContent='コピーしました(チャットに貼ってください)'">回答をコピー</button></p>"""
    doc = (f"<!doctype html><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>"
           f"<title>読み比べ</title><style>{CSS}{extra}</style><h1>読み比べ(どちらが A/B かは伏せてある)</h1>"
           f"<p class=note>各抜粋で X と Y の読みやすさを比べ、気づいた誤訳があれば書く。最後に「回答をコピー」。</p>"
           + "\n".join(items) + js)
    open(a.out, "w", encoding="utf-8").write(doc)
    json.dump(key, open(a.key, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(a.out, len(items), "items")


def main():
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("batch"); p.add_argument("src"); p.add_argument("out"); p.add_argument("--max-words", type=int, default=1500)
    p = sp.add_parser("check"); p.add_argument("src"); p.add_argument("tr"); p.add_argument("prep"); p.add_argument("--json")
    p = sp.add_parser("render"); p.add_argument("src"); p.add_argument("tr"); p.add_argument("out")
    p = sp.add_parser("html"); p.add_argument("src"); p.add_argument("tr"); p.add_argument("out"); p.add_argument("--title", default="訳")
    p = sp.add_parser("compare"); p.add_argument("src"); p.add_argument("a"); p.add_argument("b"); p.add_argument("out"); p.add_argument("key")
    p.add_argument("--n", type=int, default=12); p.add_argument("--seed", type=int, default=7)
    a = ap.parse_args()
    {"batch": cmd_batch, "check": cmd_check, "render": cmd_render, "html": cmd_html, "compare": cmd_compare}[a.cmd](a)


if __name__ == "__main__":
    main()
