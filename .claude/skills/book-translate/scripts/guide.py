"""Reading guide for a paper: a note beside each paragraph, what to look at in each figure, and a map at the top.
render_html.py uses it when data/<ch>.guide.json exists:
  {"map":    [[label, text, [unit no, ...]], ...],      the paper in one screen, linked to its paragraphs
   "path":   [[unit no, what it tells], ...],            paragraphs/figures for a short read
   "primer": [[term, explanation], ...],                what the authors assume the reader knows
   "notes":  {unit no: {"tag": role, "one": the point in one line, "pt": the details, "sup": [[question, answer], ...]}},
   "figs":   {caption's unit no: [where to look, what it shows]}}
Unit no is the part of the unit id after "<ch>-". "one", "pt" and "figs" say only what the paper says; anything from outside
the paper goes in "sup"/"primer", which the page marks as such."""
import html, json, os, re

GUTTER = "20rem"
CSS = """
.g-map{font-family:var(--sans);font-size:.9rem;line-height:1.75;margin:1.6rem 0 2.2rem;border:1px solid var(--rule);border-radius:8px;padding:1rem 1.2rem}
.g-h{font-weight:700;margin-bottom:.4rem}
.g-map dl{display:grid;grid-template-columns:max-content 1fr;gap:.45rem 1rem;margin:0}
.g-map dt{margin:0;color:var(--accent)}.g-map dd{margin:0}
.g-path{margin-top:.8rem;padding-top:.7rem;border-top:1px solid var(--rule)}
.g-path ol{margin:.2rem 0 0}.g-path li{margin:.1rem 0}
.g-map details{margin-top:.8rem;padding-top:.7rem;border-top:1px solid var(--rule)}
.g-map details dl{display:block;margin-top:.4rem}.g-map details dt{color:var(--ink);margin-top:.5rem}
.g-n{font-family:var(--sans);font-size:.82rem;line-height:1.7;border-left:2px solid var(--accent);padding:.1rem 0 .1rem .8rem;margin:1.4rem 0 .5rem}
.g-tag{display:inline-block;font-size:.72rem;font-weight:700;letter-spacing:.05em;color:var(--accent);margin-right:.6em}
.g-one{font-size:.92rem;font-weight:700;line-height:1.6;margin:.1rem 0 .25rem}
.g-n.key{background:color-mix(in srgb,var(--accent) 9%,transparent);padding-block:.5rem;padding-right:.7rem;border-radius:0 6px 6px 0}
.g-map summary,.g-n summary{cursor:pointer;color:var(--muted)}
.g-n details{margin-top:.3rem;border-top:1px dashed var(--rule);padding-top:.2rem}
.g-n details div{color:var(--muted);padding:.1rem 0 .3rem}
.g-map summary:focus-visible,.g-n summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.g-out{font-size:.68rem;border:1px dashed var(--muted);border-radius:4px;padding:0 .35em;margin-left:.5em;white-space:nowrap}
.g-fig{font-family:var(--sans);font-size:.85rem;line-height:1.7;background:var(--box);border-radius:6px;padding:.6rem .9rem;margin:.8rem 0}
.g-fig b{color:var(--accent);margin-right:.5em}
.g-map sup,.g-n sup,.g-fig sup{font-size:.72em;line-height:0}
.g-src{color:var(--muted);font-size:.82rem;margin-top:.8rem}
.g{scroll-margin-top:4rem}
.no-guide .g-n,.no-guide .g-map,.no-guide .g-fig{display:none}
@media (max-width:600px){.g-map dl{display:block}.g-map dt{margin-top:.5rem}.bar .opt{display:none}}
/* wide window: notes go in a column on the right; each paragraph and its note share a grid row, so nothing overlaps */
@media (min-width:1240px){
 html:not(.no-guide){--gut:GUTTER}
 html:not(.no-guide) body{padding-right:var(--gut)}
 html:not(.no-guide) .bar{margin-right:calc(0px - var(--gut));padding-right:calc(var(--gut) + 16px)}
 html:not(.no-guide) .g{display:grid;grid-template-columns:minmax(0,1fr) calc(var(--gut) - 2.5rem);column-gap:1.5rem;margin-right:calc(1rem - var(--gut))}
 .g-n{grid-column:2;grid-row:1;align-self:start;position:sticky;top:3.6rem;margin:.35rem 0 1rem}
 .g-b{grid-column:1;grid-row:1;min-width:0}
}
""".replace("GUTTER", GUTTER)
SWITCH = '<label><input type="checkbox" id="gsw" checked> ガイド</label>'
JS = """
(()=>{const s=document.getElementById('gsw'),r=document.documentElement;
const set=v=>{r.classList.toggle('no-guide',!v);s.checked=v};
try{set(localStorage.getItem('showGuide')!=='0')}catch(e){}
s.addEventListener('change',()=>{const p=here_pos();set(s.checked);marks();
  const el=blks()[p.i];if(el)scrollBy(0,el.getBoundingClientRect().top-p.off);       // keep the paragraph being read in place
  try{localStorage.setItem('showGuide',s.checked?'1':'0')}catch(e){}})})();
"""
BACK = re.compile(r"(?i)(?:[IVX]+\.\s*)?(?:references|acknowledge?ments?|author contributions|conflict of interest|data (?:and code )?availability)")
OUT = '<span class="g-out">AI補足</span>'

SUP = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹", "0123456789")


def e(s):   # escape; mass numbers and powers become real superscripts (the Unicode ones are too small to read)
    return re.sub("[⁰¹²³⁴⁵⁶⁷⁸⁹]+", lambda m: f"<sup>{m.group(0).translate(SUP)}</sup>", html.escape(s))


class Guide:
    def __init__(self, path, src):
        self.d = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else None
        if not self.d: return
        self.kind = {u["id"].split("-", 1)[1]: u["kind"] for u in src}
        errs = self.problems(src)
        if errs: raise SystemExit(f"{path}:\n  " + "\n  ".join(errs))
        print(f"guide: {len(self.d['notes'])} notes, {sum(len(n.get('sup', [])) for n in self.d['notes'].values())} supplements, {len(self.d['figs'])} figures")

    def problems(self, src):
        d, errs, skip, paras, self.figno = self.d, [], False, [], {}
        for u in src:
            k = u["id"].split("-", 1)[1]
            if u["kind"] == "heading": skip = bool(BACK.match(u["text"]))
            elif u["kind"] == "para" and not skip and len(u["text"].split()) >= 12: paras.append(k)   # shorter ones only join equations
            elif u["kind"] == "caption" and any(c["t"] == "figure" for c in u.get("ctx") or []):
                m = re.search(r"(?i)fig(?:ure|\.)?\s*([A-Z]?\d+)", u["text"][:20])
                self.figno[k] = m.group(1) if m else str(len(self.figno) + 1)
        errs += [f"paragraph without a note: {k}" for k in paras if k not in d["notes"]]
        errs += [f"figure without a guide: {k}" for k in self.figno if k not in d["figs"]]
        errs += [f"not a figure caption: {k}" for k in d["figs"] if k not in self.figno]
        errs += [f"not a paragraph: {k}" for k in d["notes"] if self.kind.get(k) != "para"]
        links = {i for m in d["map"] for i in m[2]} | {p[0] for p in d["path"]}
        errs += [f"map/path points to nothing: {k}" for k in sorted(links) if k not in d["notes"] and k not in d["figs"]]
        for k, n in d["notes"].items():
            if not (n.get("tag") and n.get("one") and n.get("pt")): errs.append(f"{k}: tag/one/pt missing")
            elif len(n["one"]) > 45 or len(n["pt"]) > 190: errs.append(f"{k}: too long (one {len(n['one'])}, pt {len(n['pt'])})")
        errs += [f"TeX/Markdown would show as is: {m}" for m in re.findall(r".{0,12}(?:[`$]|\*\*|\\\\).{0,12}", json.dumps(d, ensure_ascii=False))]
        return errs

    def __bool__(self): return bool(self.d)

    def para(self, uid, body):
        k = uid.split("-", 1)[1]; n = self.d["notes"].get(k)
        if not n: return body
        sup = "".join(f"<details><summary>{e(q)}{OUT}</summary><div>{e(a)}</div></details>" for q, a in n.get("sup", []))
        one = f'<div class="g-one">{e(n["one"])}</div>' if n.get("one") else ""
        key = " key" if n["tag"] in ("提案", "主結果") else ""
        return (f'<div class="g" id="g-{k}"><div class="g-n{key}" role="note"><span class="g-tag">{e(n["tag"])}</span>{one}{e(n["pt"])}{sup}</div>'
                f'<div class="g-b">{body}</div></div>')

    def fig(self, uid):
        k = uid.split("-", 1)[1]; f = self.d["figs"].get(k)
        return (f'<div class="g-fig" id="g-{k}"><div><b>見る所</b>{e(f[0])}</div>'
                f'<div><b>分かること</b>{e(f[1])}</div></div>') if f else ""

    def head(self, more=""):
        link = lambda k, t: f'<a class="in" href="#g-{k}">{e(t)}</a>'
        name = lambda k: f"図{self.figno[k]}" if k in self.figno else self.d["notes"][k]["tag"]
        rows = "".join(f'<dt>{e(a)}</dt><dd>{e(b)} {" ".join(link(k, "→ " + name(k)) for k in ids)}</dd>' for a, b, ids in self.d["map"])
        path = "".join(f'<li>{link(k, name(k))}: {e(t)}</li>' for k, t in self.d["path"])
        prim = "".join(f"<dt>{e(a)}</dt><dd>{e(b)}</dd>" for a, b in self.d["primer"])
        return (f'<section class="g-map"><div class="g-h">論文の地図</div><dl>{rows}</dl>'
                f'<div class="g-path"><div class="g-h">短く読むなら、この順で</div><ol>{path}</ol></div>'
                f'<details><summary>先に知っておくと楽な言葉{OUT}</summary><dl>{prim}</dl></details>{more}'
                f'<div class="g-src">要点と図の説明は、論文の本文と図をもとにまとめたもの。{OUT} の付いた説明は、論文にない一般知識や読み方の注意で、誤りがあるかもしれない。</div></section>')


if __name__ == "__main__":   # check one paper's guide: guide.py data/<ch>.src.jsonl
    import sys
    Guide(re.sub(r"\.src\.jsonl$", ".guide.json", sys.argv[1]), [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")])
