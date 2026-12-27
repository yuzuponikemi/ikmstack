#!/usr/bin/env python3
"""Abstracts of the cited papers, shown in Japanese in the reference popup.
Usage (from the work dir, python -I -X utf8):
  refs.py fetch            reference units (anchors "ref-…") -> data/refs.src.json. Rerun = retry the missing ones
  refs.py split N          the abstracts not translated yet -> data/refs.part_<k>.json, N parts of similar length
  refs.py merge            data/refs.ja_<k>.jsonl ({"key","title_ja","ja"}) -> data/refs.ja.json, with checks

refs.src.json: {key: {"units": [unit ids], "entry", "doi", "arxiv", "title", "abstract", "source", "why"}}
key = "doi:…" / "arxiv:…" / "unit:…" (nothing found). An entry without a DOI is looked up in Crossref and
accepted only when the first author, the year and the volume or page all agree with the entry.
data/refs.manual.json {unit id: "doi:…" or "arxiv:…"} adds ids found by hand; they pass the same match test.
Abstracts come from Semantic Scholar, OpenAlex, arXiv, Crossref, PubMed, in that order; none is ever written by hand
or from memory. An entry whose record does not match its text (first author / title) is dropped with a reason.
A work without a DOI or arXiv id (thesis, book) can be filled in refs.src.json by hand from a page that was read:
"title", "abstract", "source", "url" (and no "why"). "blurb" may be a label ("本の紹介文") instead of true;
"note" replaces the "not found" sentence of the popup (e.g. a textbook has no abstract).
Only bibliographic data is sent out. refs.* stay in data/ (abstracts are under the publishers' copyright)."""
import collections, glob, html, json, os, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

SRC, JA = "data/refs.src.json", "data/refs.ja.json"
load = lambda p, d=None: json.load(open(p, encoding="utf-8")) if os.path.exists(p) else d
def save(p, x): json.dump(x, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def get(url, body=None, tries=5):
    for i in range(tries):
        try:
            rq = urllib.request.Request(url, data=json.dumps(body).encode() if body else None,
                                        headers={"User-Agent": "refs-abstracts/1.0", "Content-Type": "application/json"})
            return urllib.request.urlopen(rq, timeout=60).read()
        except urllib.error.HTTPError as e:
            if e.code in (400, 404): return None
            time.sleep(3 * 2 ** i)
        except (OSError, TimeoutError):
            time.sleep(4 * 2 ** i)
    print("  gave up:", url[:110]); return None


def clean(s):
    s = re.sub(r"<(jats:)?title>.*?</(jats:)?title>", "", s or "", flags=re.S)
    s = html.unescape(html.unescape(re.sub(r"<[^>]+>", "", s)))
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"\s*(Published by the American Physical Society|©|\.AE$).{0,60}$", "", s)
    return re.sub(r"^(Abstract|ABSTRACT)[.:\s]+", "", s)


def fold(s):
    s = unicodedata.normalize("NFKD", s.replace("ł", "l").replace("ø", "o").replace("Ł", "L"))
    return re.sub(r"[^a-z0-9 ]", " ", "".join(c for c in s if not unicodedata.combining(c)).lower())


def entry_facts(t):
    p = re.sub(r"\[([^\]]*(?:\[[^\]]*\][^\]]*)*)\]\([^)]*\)", r"\1", re.sub(r"^\[\d+\]\s*", "", t))
    first = re.split(r",| and | \*et al", p)[0].strip()
    vol = re.search(r"\*\*([\w.]+)\*\*(?:,\s*([\w–-]+))?", p)
    yr = re.findall(r"\b(19[5-9]\d|20[0-3]\d)[a-z]?\)", p)
    return {"last": fold(first).split()[-1] if fold(first).split() else "", "vol": vol[1] if vol else None,
            "page": re.split("[–-]", vol[2])[0] if vol and vol[2] else None, "year": int(yr[-1]) if yr else None,
            "plain": re.sub(r"[*`]", "", p)}


def words(s): return {w for w in fold(s).split() if len(w) > 3}


def crossref_find(f):
    q = urllib.parse.urlencode({"query.bibliographic": f["plain"][:400], "rows": 8})
    raw = get("https://api.crossref.org/works?" + q)
    for it in (json.loads(raw)["message"]["items"] if raw else []):
        au = fold((it.get("author") or [{}])[0].get("family", "")).split()
        yr = {(it.get(k) or {}).get("date-parts", [[None]])[0][0] for k in ("issued", "published-print", "published-online")}
        pg = {it.get("article-number"), (it.get("page") or "").split("-")[0]}
        num = (f["vol"] and it.get("volume") == f["vol"]) or (f["page"] and f["page"] in pg)
        title = words((it.get("title") or [""])[0])
        in_text = len(title) >= 3 and len(title & words(f["plain"])) >= .8 * len(title)
        exact = f["page"] and f["page"] in pg and it.get("volume") == f["vol"]
        if au and au[-1] == f["last"] and f["year"] in yr and (exact or (in_text and (num or not f["page"]))):
            return it["DOI"].lower()
    return None


# records that lost their formulas or characters ("fidelity of [Formula: see text]", "controlled- gate", "()")
HOLES = re.compile(r"\[Formula|\ufffd|\(\s*\)|\w- (?:gate|not|phase|,)|\b(?:of|to|below|at|by|than) (?:[,.;)]|by\b)|\+- 0\d{2}")


def teaser(r, a=None):
    """APS records often hold the journal's one-sentence teaser (even that of a commentary on the paper) in
    place of the abstract. A real one, however short, speaks as its authors."""
    a = a or r["abstract"]
    return (r["doi"] or "").startswith("10.1103/") and len(a.split()) < 80 and not re.search(r"\b([Ww]e|I|[Oo]ur|authors)\b", a)


def fetch():
    out = {k: r for k, r in load(SRC, {}).items() if not k.startswith("unit:")}
    manual = load("data/refs.manual.json", {})
    have = {u: k for k, r in out.items() for u in r["units"]}
    for p in sorted(glob.glob("data/*.src.jsonl")):
        for l in open(p, encoding="utf-8"):
            u = json.loads(l)
            if u["id"] in have or not any(a.startswith("ref-") for a in u.get("anchors") or []): continue
            t = u["text"]
            d = re.search(r"doi\.org/(?:https?://(?:dx\.)?doi\.org/)?((?:[^()\s]|\([^()\s]*\))+)", t)
            a = re.search(r"arXiv:\s*(\d{4}\.\d{4,5}|[a-z-]+/\d{7})", t) or re.search(r"arxiv\.org/abs/([^)\sv]+)", t)
            doi = d[1].lower() if d else None
            m = manual.get(u["id"], "")
            if m.startswith("doi:"): doi = m[4:].lower()
            if m.startswith("arxiv:"): a = [m, m[6:]]
            if not doi and not a:
                doi = crossref_find(entry_facts(t)); time.sleep(.3)
            key = f"doi:{doi}" if doi else f"arxiv:{a[1]}" if a else f"unit:{u['id']}"
            r = out.setdefault(key, {"units": [], "entry": t, "doi": doi, "arxiv": a[1] if a else None, "found": bool(doi and not d)})
            r["units"].append(u["id"])
    todo = [k for k, r in out.items() if (not r.get("abstract") or r.get("blurb")) and not k.startswith("unit:")]
    for k in todo:
        for x in ("abstract", "source", "blurb", "short"): out[k].pop(x, None)
    def take(r, a, name):                            # teasers and very short texts only if nothing better turns up
        a = clean(a); n = len(a.split())
        if n >= 50 and not teaser(r, a) and not HOLES.search(a) and not r.get("abstract"): r["abstract"], r["source"] = a, name
        elif n >= 25: r.setdefault("short", [a, name])
    s2id = lambda r: "DOI:" + r["doi"] if r["doi"] else "ARXIV:" + r["arxiv"]
    F = "?fields=title,abstract,year,authors,externalIds"
    S2 = "https://api.semanticscholar.org/graph/v1/paper/"
    for i in range(0, len(todo), 100):
        ks = todo[i:i + 100]
        raw = get(S2 + "batch" + F, {"ids": [s2id(out[k]) for k in ks]}, tries=2)
        if raw: got = json.loads(raw)
        else:                                        # the batch call is throttled hard without a key
            got = []
            for k in ks:
                raw = get(S2 + urllib.parse.quote(s2id(out[k]), safe=":/") + F, tries=3); time.sleep(1.2)
                got.append(json.loads(raw) if raw else None)
        for k, x in zip(ks, got):
            if not x: continue
            r = out[k]; r["title"] = clean(x["title"]); r["first"] = (x["authors"] or [{}])[0].get("name")
            r["arxiv"] = r["arxiv"] or (x.get("externalIds") or {}).get("ArXiv")
            take(r, x.get("abstract"), "Semantic Scholar")
        save(SRC, out)
    for k in todo:                                   # titles as published (markup kept in words), missing abstracts
        r = out[k]
        if r.get("abstract") and r.get("title"): continue
        doi = r["doi"] or f"10.48550/arxiv.{r['arxiv']}"
        raw = get("https://api.openalex.org/works/doi:" + urllib.parse.quote(doi, safe="/"))
        if raw:
            x = json.loads(raw)
            if not r.get("title"):
                r["title"] = clean(x.get("title")); r["first"] = ((x.get("authorships") or [{}])[0].get("author") or {}).get("display_name")
            ix = x.get("abstract_inverted_index")
            w = {i: a for a, pos in (ix or {}).items() for i in pos}
            take(r, " ".join(w[i] for i in sorted(w)), "OpenAlex")
        time.sleep(.15)
    for k in todo:                                   # arXiv, through DataCite (arXiv's own API throttles hard)
        r = out[k]
        if not r.get("arxiv") or r.get("abstract"): continue
        raw = get("https://api.datacite.org/dois/10.48550/arXiv." + r["arxiv"]); time.sleep(.3)
        x = json.loads(raw)["data"]["attributes"] if raw else None
        if x:
            r.update(title=clean(x["titles"][0]["title"]), first=re.sub(r"^(.*?), (.*)$", r"@2 @1".replace("@", chr(92)), x["creators"][0]["name"]))
            take(r, next((d["description"] for d in x["descriptions"] if d["descriptionType"] == "Abstract"), ""), "arXiv")
    for k in todo:
        r = out[k]
        if r.get("abstract") or not r["doi"]: continue
        raw = get("https://api.crossref.org/works/" + urllib.parse.quote(r["doi"], safe="/")); time.sleep(.2)
        x = json.loads(raw)["message"] if raw else {}
        if not r.get("title"): r["title"] = clean((x.get("title") or [""])[0])
        if not r.get("first"): r["first"] = (x.get("author") or [{}])[0].get("family")
        take(r, x.get("abstract"), "Crossref")
    for k in todo:                                   # PubMed: Nature journals give their abstracts to it, not to the others
        r = out[k]
        if r.get("abstract") or not r["doi"]: continue
        E = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
        raw = get(E + "esearch.fcgi?db=pubmed&retmode=json&term=" + urllib.parse.quote(f'"{r["doi"]}"[doi]')); time.sleep(.5)
        ids = json.loads(raw)["esearchresult"].get("idlist", []) if raw else []
        if len(ids) != 1: continue
        raw = get(E + f"efetch.fcgi?db=pubmed&retmode=xml&id={ids[0]}"); time.sleep(.5)
        x = ET.fromstring(raw) if raw else None
        if x is None or r["doi"] not in [(e.text or "").lower() for e in x.iter("ArticleId")]: continue
        a = clean(" ".join("".join(e.itertext()) for e in x.iter("AbstractText")))
        take(r, a, "PubMed")
    for k, r in out.items():                         # does the record belong to the entry?
        r.pop("why", None)
        if not r.get("abstract") and r.get("short"):
            r["abstract"], r["source"] = r["short"]; r["blurb"] = teaser(r)
        if k.startswith("unit:"): r["why"] = "no DOI or arXiv id found"; continue
        f, t = entry_facts(r["entry"]), words(r.get("title") or "")
        same_au = f["last"] in fold(r.get("first") or "").split()
        same_ti = bool(t) and len(t & words(f["plain"])) >= .6 * len(t)
        if not (same_au or same_ti): r["why"] = f"record does not match the entry (first author {r.get('first')!r}, title {r.get('title')!r})"
        elif not r.get("abstract"): r["why"] = "no abstract in any source"
    save(SRC, out)
    c = collections.Counter(r.get("source") for r in out.values() if not r.get("why"))
    print(len(out), "works,", sum(len(r["units"]) for r in out.values()), "entries; abstracts:", dict(c))
    for k, r in out.items():
        if r.get("why"): print(" -", ",".join(r["units"]), k, "|", r["why"])


def split(n):
    src, ja = load(SRC), load(JA, {})
    ks = sorted((k for k, r in src.items() if not r.get("why") and k not in ja), key=lambda k: -len(src[k]["abstract"]))
    parts = [[] for _ in range(n)]; size = [0] * n
    for k in ks:
        i = size.index(min(size)); parts[i].append(k); size[i] += len(src[k]["abstract"].split())
    for i, p in enumerate(parts):
        save(f"data/refs.part_{i}.json", [{"key": k, "title": src[k]["title"], "abstract": src[k]["abstract"], **({"blurb": True} if src[k].get("blurb") else {})} for k in p])
        print(f"part {i}: {len(p)} abstracts, {size[i]} words")


# numbers of the abstract that must survive in the translation (spelled-out ones cannot be checked)
_SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹₀₁₂₃₄₅₆₇₈₉", "0123456789" * 2)
def nums(s):
    s = re.sub(r"\\rule\{[^}]*\}\{[^}]*\}", "", s)
    s = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹₀-₉]+", lambda m: " " + m[0].translate(_SUP) + " ", s)        # 10⁴ is 10 and 4, not 104
    s = re.sub(r"(\d+(?:\.\d+)?)万", lambda m: str(round(float(m[1]) * 10000)), s)
    s = re.sub(r"(?<=\d)(?:,|\\,|\\?[ \u2009\u202f])(?=\d{3}(?!\d))", "", unicodedata.normalize("NFKC", s))
    # citation marks of Nature abstracts stick to words: "methods1", "errors3–6"
    s = re.sub(r"(?<=[a-z]{3})[.,)]?\d{1,2}(?:[,–-]\d{1,2})*(?=[\s.,;:)]|$)", " ", s)
    return {str(float(x)) for x in re.findall(r"\d+(?:\.\d+)?", s)}


def problems(k, r, t):
    e, a, j = [], r["abstract"], t.get("ja", "")
    if not j or not t.get("title_ja"): return [f"{k}: empty field"]
    miss = [x for x in nums(r["title"] + a) if x not in nums(t["title_ja"] + j)]
    if miss: e.append(f"{k}: numbers missing {miss}")
    if not .9 < len(j) / len(a.split()) < 4.5: e.append(f"{k}: length {len(j)} chars for {len(a.split())} words")
    if re.search(r"\$|\\[a-zA-Z]|\*\*|\^\{|_\{|</?\w+>", j + t["title_ja"]): e.append(f"{k}: stray markup")
    return e


def merge():
    src, ja, errs = load(SRC), load(JA, {}), []
    for p in sorted(glob.glob("data/refs.ja_*.jsonl")):
        for l in open(p, encoding="utf-8"):
            if not l.strip(): continue
            t = json.loads(l)                        # the cited paper's own reference numbers mean nothing here
            ja[t["key"]] = {"title_ja": t["title_ja"], "ja": re.sub(r"\s*[((](?:参考)?文献\s*[\d,、–\-−~〜 ]+[))]", "", t["ja"])}
    for k in list(ja):
        if k not in src or src[k].get("why"): errs.append(f"{k}: no such abstract"); del ja[k]
        else: errs += problems(k, src[k], ja[k])
    errs += [f"{k}: not translated" for k, r in src.items() if not r.get("why") and k not in ja]
    save(JA, ja); print(len(ja), "translated;", len(errs), "to look at"); print("\n".join(errs))


def popups():
    """unit id -> {title_ja, ja, en, source, url}, or {none: true} when no abstract was found (render side)"""
    src, ja, out = load(SRC, {}), load(JA, {}), {}
    for k, r in src.items():
        t = ja.get(k)
        for u in r["units"]:
            out[u] = {"none": r.get("note") or True} if not t else {
                "title_ja": t["title_ja"], "ja": t["ja"], "title": r["title"], "en": r["abstract"], "source": r["source"], "blurb": r.get("blurb") or False,
                "url": r.get("url") or (f"https://doi.org/{r['doi']}" if r["doi"] else f"https://arxiv.org/abs/{r['arxiv']}")}
    return out


CSS = """
.peek .rf-e{font-size:.8rem;line-height:1.6;color:var(--muted);margin-bottom:.55rem}
.peek .rf-t{font-weight:700;line-height:1.55;margin-bottom:.35rem}
.peek .rf-s{font-family:var(--sans);font-size:.74rem;color:var(--muted);margin-top:.55rem}
.peek .rf-t+.rf-b{line-height:1.8}
a.abs-b{font-family:var(--sans);font-size:.74rem;white-space:nowrap;border:1px solid var(--rule);border-radius:5px;padding:.12rem .5rem;margin-left:.3rem;text-decoration:none}
.peek button[hidden]{display:none}
.peek:has(.rf-b){max-height:62vh}
"""


def short_authors(entry):
    """a collaboration's hundred names fill the whole popup: keep three (the reference list keeps them all)"""
    m = re.match(r"(\[\d+\] )(.{300,}?)( \[[^\]]{8,}\]\()", entry)
    if not m: return entry
    names = [x for x in re.split(r",\s*(?:and )?|\s+and\s+", m[2].rstrip(".")) if x]
    return f"{m[1]}{', '.join(names[:3])}, …(著者 {len(names)}名).{entry[m.start(3):]}" if len(names) > 12 else entry


def popup_html(c, entry, inline):
    e, esc = f'<div class="rf-e">{inline(short_authors(entry))}</div>', html.escape
    if c.get("none"):
        why = c["none"] if isinstance(c["none"], str) else "この文献の要旨は見つかりませんでした。"
        return {"ja": e + f'<div class="rf-s">{esc(why)}</div>', "en": ""}
    what = esc(c["blurb"]) if isinstance(c["blurb"], str) else "掲載誌の短い紹介文(要旨は見つからず)" if c["blurb"] else "要旨"
    def tidy(s):                                     # APS TeX: spacing rules and mode switches
        s = re.sub(r"\\phantom\{\\rule\{[^}]*\}\{[^}]*\}\}", r"\\ ", s)
        s = re.sub(r"\\ifmmode\s*(.*?)\\else.*?\\fi(?:\{\})?", r"\1 ", s)
        return re.sub(r"\\ensuremath\{((?:[^{}]|\{[^{}]*\})*)\}", r"\1", s)
    # the sources keep TeX in the English text: show it as math where it can be read
    en = lambda s: inline(re.sub(r"\$+([^$]+)\$+", lambda m: "`$" + m[1].strip() + "$`", tidy(s).replace("`", "'").replace("*", "∗")))
    return {"ja": f'{e}<div class="rf-t">{esc(c["title_ja"])}</div><div class="rf-b">{esc(c["ja"])}</div>'
                  f'<div class="rf-s">{what}の全訳。英文は {esc(c["source"])} から。<a href="{esc(c["url"])}" target="_blank" rel="noopener">論文のページ</a></div>',
            "en": f'<strong>{en(c["title"])}</strong><br>{en(c["en"])}'}


if __name__ == "__main__":
    {"fetch": fetch, "merge": merge, "split": lambda: split(int(sys.argv[2]))}[sys.argv[1]]()
