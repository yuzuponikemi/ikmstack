"""Terms, symbols, equations and figure panels explained in the popup at the bottom of a paper's page.
render_html.py uses it when data/<ch>.words.json exists:
  {"words":  [{"k": key, "f": [forms in the translated text], "m": [parts of a TeX formula], "t": title, "en": English,
               "ex": general explanation, "here": what it is in this paper (optional), "at": unit no where the paper covers it}],
   "eqs":    {unit no of a display formula: {"say": the formula in words, "sym": [[symbol, meaning], ...]}},
   "panels": {caption's unit no: [{"p": "(a)", "t": title, "box": [x0, y0, x1, y1] in image pixels, "ax": [[label in the figure, meaning], ...],
               "read": [what to look at, in order], "so": what it shows, "note": from outside the paper (optional)}]}}
- Longer forms win; a term is marked once per section (once per paragraph covered the page with dotted lines). "m" is matched against the TeX with braces, spaces, backslashes, \\mathrm,
  \\left and \\right removed ("T_2^*", "^171Yb"); "=x" wants the whole formula. The first word in the list that fits wins.
- "ex" and "note" come from outside the paper and are marked so on the page; "here", "read" and "so" say only what the paper shows.
Check one paper: words.py data/<ch>.src.jsonl"""
import html, json, os, re, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from guide import OUT
from refs import nums

CSS = """
.w{cursor:help;text-decoration:underline dotted color-mix(in srgb,var(--accent) 50%,transparent) 1.5px;text-underline-offset:.28em}
span.w:has(>math){border-bottom:1.5px dotted color-mix(in srgb,var(--accent) 50%,transparent);text-decoration:none}
.w:hover{background:color-mix(in srgb,var(--accent) 14%,transparent);border-radius:3px}
.w:focus-visible,.w-b:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.no-words main .w{cursor:inherit;text-decoration:none;border-bottom:0;background:none;pointer-events:none}
.w-b{font-family:var(--sans);font-size:.8rem;line-height:1.5;min-height:2rem;padding:.2rem .7rem;border:1px solid var(--rule);border-radius:6px;
  background:var(--paper);color:var(--accent);cursor:pointer;white-space:nowrap}
.w-eq{text-align:right;margin:-.6rem 0 1.2rem}
.w-row{display:flex;flex-wrap:wrap;gap:.4rem;align-items:center;margin:.8rem 0}
.w-row .w-b{white-space:normal;text-align:left}
.w-all{display:flex;flex-wrap:wrap;gap:.4rem;margin-top:.5rem}
.peek .w-t{font-family:var(--sans);font-weight:700;font-size:1rem;line-height:1.5}
.peek .w-t small{font-weight:400;color:var(--muted);margin-left:.6em;font-size:.8rem}
.peek .w-l{font-family:var(--sans);font-size:.72rem;font-weight:700;color:var(--accent);margin:.6rem 0 .05rem}
.peek .w-l .g-out{color:var(--muted);font-weight:400}
.peek .w-e{font-family:var(--sans);font-size:.88rem;line-height:1.75}
.peek .w-e ol{margin:0;padding-left:1.4em}.peek .w-e li{margin:.15rem 0}
.peek .w-e dl{margin:0;display:grid;grid-template-columns:minmax(5rem,max-content) 1fr;gap:.15rem .9rem}
.peek .w-e dt{margin:0;font-weight:700;overflow-wrap:anywhere;max-width:12rem}.peek .w-e dd{margin:0}
.peek sup,.peek sub{font-size:.72em;line-height:0}
.peek:has(.w-p){width:min(68rem,calc(100vw - var(--side) - 24px));max-height:min(84vh,60rem)}
@media (min-width:1000px){
 .w-p.side-by{display:grid;grid-template-columns:max-content minmax(20rem,1fr);column-gap:1.4rem;grid-template-rows:auto auto 1fr}
 .side-by>.w-tabs,.side-by>.w-t{grid-column:1/-1}.side-by>.w-x{margin-top:0}
}
.w-tabs{display:flex;flex-wrap:wrap;gap:.35rem;margin-bottom:.6rem}
.w-tabs [aria-current]{border-color:var(--accent);font-weight:700;background:color-mix(in srgb,var(--accent) 10%,transparent)}
.w-crop{overflow:auto hidden;background:#fff;border-radius:4px;margin:.5rem auto .3rem;max-width:100%}
.w-hint{font-family:var(--sans);font-size:.74rem;color:var(--muted);text-align:center}.w-hint[hidden]{display:none}
.w-crop div{position:relative;overflow:hidden}.w-crop img{position:absolute;max-width:none}
@media (max-width:600px){.peek .w-e dl{display:block}.peek .w-e dd{margin-bottom:.3rem}}
"""
PANEL_ROW = ('<div class="row"><span class="lab">用語と記号の点線</span><div class="seg">'
             '<button type="button" data-wm="1">あり</button><button type="button" data-wm="0">なし</button></div></div>')
JS = r"""
(()=>{const W=JSON.parse(document.getElementById('word-data').textContent),r=document.documentElement;
const set=v=>{r.classList.toggle('no-words',!v);document.querySelectorAll('[data-wm]').forEach(b=>b.setAttribute('aria-pressed',(b.dataset.wm==='1')===v))};
let on=true;try{on=localStorage.getItem('showWords')!=='0'}catch(e){}set(on);
document.querySelectorAll('[data-wm]').forEach(b=>b.addEventListener('click',()=>{on=b.dataset.wm==='1';set(on);try{localStorage.setItem('showWords',on?'1':'0')}catch(e){}}));
const pre=sh.querySelector('.pk-prev'),bodyEl=sh.querySelector('.pk-body');let cur=null,hist=[];
function show(k){const d=W[k];cur=k;peek(d.h,'',d.at||'');sh.querySelector('.pk-go').hidden=!d.at;pre.hidden=!hist.length;fit()}
// the panel's part of the figure: as large as fits, but not so tall that the text is pushed out
function fit(){const c=sh.querySelector('.w-crop');if(!c)return;const [x0,y0,x1,y1,W0]=c.dataset.box.split(' ').map(Number),f=c.firstChild,i=f.firstChild,r=(x1-x0)/(y1-y0);
  const room=bodyEl.clientWidth-36,side=innerWidth>=1000&&r<1.9;c.parentNode.classList.toggle('side-by',side);
  let w=side?Math.min(room*.56,innerHeight*.6*r):Math.min(room,innerHeight*.4*r);c.style.width=w+'px';
  w=Math.max(w,Math.min(110*r,2*room));const s=w/(x1-x0);         // a wide strip on a phone: keep it legible, scroll sideways
  sh.querySelector('.w-hint').hidden=w<=c.clientWidth+1;f.style.width=w+'px';f.style.height=s*(y1-y0)+'px';i.style.width=s*W0+'px';i.style.left=-s*x0+'px';i.style.top=-s*y0+'px'}
addEventListener('resize',fit);
function open(t,e){e.preventDefault();e.stopPropagation();const inside=t.closest('#peek');
  if(!inside){hist=[];lastA=t}else if(!t.closest('.w-tabs'))hist.push(cur);show(t.dataset.w)}
document.addEventListener('click',e=>{const t=e.target.closest('[data-w].w,[data-w].w-b');
  if(t&&!(t.classList.contains('w')&&!on&&!t.closest('#peek')))open(t,e);
  else if(e.target.closest('a.in'))pre.hidden=true},true);
document.addEventListener('keydown',e=>{const t=e.target.closest&&e.target.closest('.w');if(t&&(e.key==='Enter'||e.key===' '))open(t,e)},true);
pre.addEventListener('click',()=>{if(hist.length)show(hist.pop())});
})();
"""
PREV = '<button type="button" class="pk-prev" hidden>← 前の説明</button>'
_UP, _LO = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹ⁿ⁻", "0123456789n−"), str.maketrans("₀₁₂₃₄₅₆₇₈₉ₛ", "0123456789s")


def e(s):   # escape; Unicode super/subscripts become real ones (the Unicode glyphs are too small to read)
    s = re.sub("[⁰¹²³⁴⁵⁶⁷⁸⁹ⁿ⁻]+", lambda m: f"<sup>{m[0].translate(_UP)}</sup>", html.escape(s))
    s = re.sub("[₀₁₂₃₄₅₆₇₈₉ₛ]+", lambda m: f"<sub>{m[0].translate(_LO)}</sub>", s)
    return re.sub(r"((?<![A-Za-z])[A-Za-z]|[Α-ω𝟙])_([A-Za-z]{1,6})(?![A-Za-z_])", r"\1<sub>\2</sub>", s)   # one letter with a subscript, not a name_like_this


def norm(tex):
    return re.sub(r"\\mathrm|\\left(?![a-z])|\\right(?![a-z])|\\text|[{}\s\\~$]", "", tex.replace(r"\times", "×"))


class Words:
    def __init__(self, path, src, tr):
        self.d = json.load(open(path, encoding="utf-8")) if os.path.exists(path) else None
        if not self.d: return
        self.w = {w["k"]: w for w in self.d["words"]}
        self.form = {f: w["k"] for w in self.d["words"] for f in w.get("f", [])}
        alt = "|".join((rf"(?<![A-Za-z]){re.escape(f)}(?![A-Za-z])" if f.isascii() else re.escape(f)) for f in sorted(self.form, key=len, reverse=True))
        self.re = re.compile(alt)
        self.used, self.img, self.seen = {}, {}, set()
        for u in src:
            for c in u.get("ctx") or []:
                if u["kind"] == "caption" and c.get("img"): self.img[u["id"].split("-", 1)[1]] = c["img"]
        errs = self.problems(src)
        if errs: raise SystemExit(f"{path}:\n  " + "\n  ".join(errs))

    def __bool__(self): return bool(self.d)

    def problems(self, src):
        d, errs = self.d, []
        unit = {u["id"].split("-", 1)[1]: u for u in src}
        have = nums(" ".join(re.sub(r"[{}$\\~`]", " ", u["text"]) for u in src))
        if len(self.w) != len(d["words"]): errs.append("two words share a key")
        for w in d["words"]:
            if w.get("at") and w["at"] not in unit: errs.append(f"{w['k']}: no unit {w['at']}")
            elif w.get("at") and unit[w["at"]]["kind"] == "cell": errs.append(f"{w['k']}: {w['at']} is a table cell, not a place to jump to")
            if len(w["ex"]) > 130 or len(w.get("here", "")) > 130: errs.append(f"{w['k']}: too long ({len(w['ex'])}, {len(w.get('here', ''))})")
            odd = [x for x in nums(w.get("here", "")) if x not in have]
            if odd: print(f"  look: {w['k']}: number not in the paper {odd}")
        for k, u in unit.items():
            if u["kind"] == "code" and k not in d["eqs"]: errs.append(f"formula without an explanation: {k}")
        errs += [f"not a formula: {k}" for k in d["eqs"] if unit.get(k, {}).get("kind") != "code"]
        errs += [f"figure without panels: {k}" for k in self.img if k not in d["panels"]]
        errs += [f"not a figure: {k}" for k in d["panels"] if k not in self.img]
        return errs

    def _span(self, k, inner):
        self.used[k] = self.used.get(k, 0) + 1
        return f'<span class="w" role="button" tabindex="0" data-w="{k}">{inner}</span>'

    def text(self, h, seen):
        """mark terms in html made by render_html.inline(), outside links; code/math are still \\0n\\0 there"""
        out, depth = [], 0
        def sub(m):
            k = self.form[m[0]]
            if k in seen: return m[0]
            seen.add(k); return self._span(k, m[0])
        for t in re.split(r"(<[^>]+>)", h):
            if t.startswith("<a "): depth += 1
            elif t == "</a>": depth -= 1
            elif t and t[0] != "<" and not depth: t = self.re.sub(sub, t)
            out.append(t)
        return "".join(out)

    def math(self, tex, mml, seen):
        n = norm(html.unescape(tex))
        for w in self.d["words"]:
            if any(n == p[1:] if p[0] == "=" else p in n for p in w.get("m", [])):
                if w["k"] in seen: return mml
                seen.add(w["k"]); return self._span(w["k"], mml)
        return mml

    def eq(self, uid):
        k = uid.split("-", 1)[1]
        return f'<div class="w-eq"><button type="button" class="w-b" data-w="eq{k}">式の読み方</button></div>' if k in self.d["eqs"] else ""

    def fig(self, uid):
        k = uid.split("-", 1)[1]
        if k not in self.d["panels"]: return ""
        P = self.d["panels"][k]
        b = "".join(f'<button type="button" class="w-b" data-w="p{k}-{i}">{e(p["p"] + " " + p["t"]) if len(P) > 1 else "この図の読み方"}</button>' for i, p in enumerate(P))
        return f'<div class="w-row">{b}</div>'

    def all(self):
        b = "".join(f'<button type="button" class="w-b" data-w="{w["k"]}">{e(w["t"])}</button>' for w in self.d["words"] if w["k"] in self.used)
        return f'<details><summary>この論文の用語と記号({sum(k in self.used for k in self.w)}個)</summary><div class="w-all">{b}</div></details>'

    def data(self, size):
        """key -> popup html and where it leads; size(img) -> (w, h)"""
        lab = lambda t, out=False: f'<div class="w-l">{t}{OUT if out else ""}</div>'
        def rich(s, own=()):                          # terms inside an explanation can be opened as well
            return self.text(e(s), set(own))
        out = {}
        for k, w in self.w.items():
            h = f'<div class="w-t">{e(w["t"])}<small lang="en">{e(w["en"])}</small></div>{lab("意味", True)}<div class="w-e">{rich(w["ex"], [k])}</div>'
            if w.get("here"): h += f'{lab("この論文では")}<div class="w-e">{rich(w["here"], [k])}</div>'
            out[k] = {"h": h, "at": f"#g-{w['at']}" if w.get("at") else ""}
        dl = lambda rows: '<div class="w-e"><dl>' + "".join(f"<dt>{e(a)}</dt><dd>{rich(b)}</dd>" for a, b in rows) + "</dl></div>"
        for k, q in self.d["eqs"].items():
            out["eq" + k] = {"h": f'<div class="w-t">式の読み方{OUT}</div><div class="w-e">{rich(q["say"])}</div>{lab("記号")}{dl(q["sym"])}'}
        for k, P in self.d["panels"].items():
            W, H = size(self.img[k])
            for i, p in enumerate(P):
                x0, y0, x1, y1 = p["box"]; box = [max(0, x0), max(0, y0), min(W, x1), min(H, y1)]
                tabs = "" if len(P) == 1 else '<div class="w-tabs">' + "".join(
                    f'<button type="button" class="w-b" data-w="p{k}-{j}"{" aria-current=true" if i == j else ""}>{e(q["p"])}</button>' for j, q in enumerate(P)) + "</div>"
                h = (f'<div class="w-p">{tabs}<div class="w-t">{e((p["p"] + " ") if len(P) > 1 else "")}{e(p["t"])}</div>'
                     f'<div class="w-crop" data-box="{" ".join(map(str, box + [W]))}"><div><img src="{html.escape(self.img[k])}" alt=""></div></div><div class="w-x"><div class="w-hint" hidden>図は横に動かせます →</div>'
                     f'{lab("図の中の言葉")}{dl(p["ax"])}{lab("見る順番")}<div class="w-e"><ol>{"".join(f"<li>{rich(x)}</li>" for x in p["read"])}</ol></div>'
                     f'{lab("つまり")}<div class="w-e">{rich(p["so"])}</div>')
                if p.get("note"): h += f'{lab("補足", True)}<div class="w-e">{rich(p["note"])}</div>'
                out[f"p{k}-{i}"] = {"h": h + "</div></div>"}
        return out


if __name__ == "__main__":
    src = [json.loads(l) for l in open(sys.argv[1], encoding="utf-8")]
    w = Words(re.sub(r"\.src\.jsonl$", ".words.json", sys.argv[1]), src, {})
    print(len(w.d["words"]), "words;", len(w.d["eqs"]), "formulas;", sum(map(len, w.d["panels"].values())), "panels")
