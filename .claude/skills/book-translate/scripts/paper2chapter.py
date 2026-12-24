#!/usr/bin/env python3
"""Turn papers written in REVTeX (arXiv e-print sources) into chapter .tex files for latex2htmlbook.py --paper,
so several papers become one "book" (one paper = one chapter, supplements get their own page).
Usage: python -I -X utf8 paper2chapter.py <papers.json> <out dir>
  papers.json: [{"page": "ch01", "tex": "raw/2406.12247/main.tex", "bbl": "raw/…/Main.bbl" (optional: the
                 bibliography when it is not inside the .tex), "source": "arXiv:2406.12247v2"}, …]
Writes <out dir>/<page>.tex with the figures copied to <out dir>/<page>-<name>.<ext>. What it does:
- title / authors / affiliations / abstract -> \\chapter, a by-line, an "abstract" box; acknowledgments -> a section
- \\newcommand macros of the preamble are expanded; siunitx (\\qty \\SI \\si \\num) becomes "399 nm" in text and
  "399\\,\\mathrm{nm}" in math; braket / physics (\\ket \\bra \\qty(…) \\ab(…)) become \\left…\\right
- \\cite{a,b} -> "[1, 2]" with links; the .bbl entries become a References section (BIBENTRY paragraphs, which
  segment.py leaves untranslated); author lists over 10 names are cut to "first author et al."
Text it cannot expand is reported, not dropped."""
import json, os, re, shutil, sys

SUP = str.maketrans("0123456789+-", "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻")
SUB = str.maketrans("0123456789+-", "₀₁₂₃₄₅₆₇₈₉₊₋")
MATH_ENV = r"(?:equation|align|gather|eqnarray|multline)\*?"


def arg(t, i, o="{", c="}"):
    """balanced group starting at t[i] == o -> (content, index after)"""
    d, j = 0, i
    while j < len(t):
        if t[j] == "\\":
            j += 2; continue
        if t[j] == o: d += 1
        elif t[j] == c:
            d -= 1
            if d == 0: return t[i + 1:j], j + 1
        j += 1
    raise ValueError("unbalanced: " + t[i:i + 80])


def cmd(t, name, fn, nargs=1, opt=False):
    """replace \\name[opt]{a}{b} by fn(args, opt); a use without its braces is left alone"""
    out, i = [], 0
    pat = re.compile(r"\\" + name + r"(?![A-Za-z@])")
    while True:
        m = pat.search(t, i)
        if not m:
            return "".join(out) + t[i:]
        j, o, args = m.end(), None, []
        ws = lambda j: j + len(re.match(r"\s*", t[j:]).group(0))
        if opt and t[ws(j):ws(j) + 1] == "[":
            o, j = arg(t, ws(j), "[", "]")
        for _ in range(nargs):
            k = ws(j)
            if t[k:k + 1] != "{": break
            a, j = arg(t, k); args.append(a)
        if len(args) < nargs:
            out.append(t[i:m.end()]); i = m.end(); continue
        out.append(t[i:m.start()] + fn(args, o)); i = j


def drop_comments(t):
    t = re.sub(r"(?m)^[ \t]*%.*\n", "", t)
    return re.sub(r"(?<!\\)%.*", "", t)


# ---------- math / text split
def split_math(t):
    """-> [(is_math, piece)]; math pieces keep their delimiters"""
    pat = re.compile(r"(?<!\\)\$\$.*?(?<!\\)\$\$|(?<!\\)\$.*?(?<!\\)\$|\\\(.*?\\\)|\\\[.*?\\\]|\\begin\{(" + MATH_ENV + r")\}.*?\\end\{\1\}", re.S)
    out, i = [], 0
    for m in pat.finditer(t):
        out += [(False, t[i:m.start()]), (True, m.group(0))]; i = m.end()
    return out + [(False, t[i:])]


def unit_text(u):
    u = re.sub(r"\\micro\s*|\\mu\s*", "μ", u)
    u = re.sub(r"\^\{?(-?\d+)\}?", lambda m: m.group(1).translate(SUP), u)
    u = re.sub(r"\\([A-Za-z]+)", r"\1", u)          # \kHz -> kHz
    return u.strip()


def unit_math(u):
    if u.strip() == r"\%": return r"\%"
    u = re.sub(r"\\micro\s*", r"\\mu ", u); u = re.sub(r"\\(?!mu\b)([A-Za-z]+)", r"\1", u)
    return re.sub(r"[A-Za-z]+", lambda m: m.group(0) if u[max(0, m.start() - 1)] == "\\" else "\\mathrm{" + m.group(0) + "}", u)


def units(t, math, siunitx_qty):
    def q(a, o):
        if math: return a[0] + ("" if a[1].strip() == r"\%" else r"\,") + unit_math(a[1])
        return a[0] + (r"\%" if a[1].strip() == r"\%" else "~" + unit_text(a[1]))
    t = cmd(t, "SI", q, 2, opt=True)
    if siunitx_qty: t = cmd(t, "qty", q, 2, opt=True)
    t = cmd(t, "si", lambda a, o: unit_math(a[0]) if math else (r"\%" if a[0].strip() == r"\%" else unit_text(a[0])))
    return cmd(t, "num", lambda a, o: a[0])


def delims(t):
    """physics: \\qty(…) \\ab(…) [ ] { } | | -> \\left … \\right"""
    out, i = [], 0
    pat = re.compile(r"\\(?:qty|ab)\s*([(\[{|])")
    while True:
        m = pat.search(t, i)
        if not m: return "".join(out) + t[i:]
        o = m.group(1); c = {"(": ")", "[": "]", "{": "}", "|": "|"}[o]
        if o == "|": k = t.index("|", m.end()); body, j = t[m.end():k], k + 1
        else: body, j = arg(t, m.end() - 1, o, c)
        L, R = (r"\{", r"\}") if o == "{" else (o, c)
        out.append(t[i:m.start()] + rf"\left{L}" + delims(body) + rf"\right{R}"); i = j


def math_fix(t):
    t = cmd(t, "ket", lambda a, o: rf"\left|{a[0]}\right\rangle ")
    t = cmd(t, "bra", lambda a, o: rf"\left\langle {a[0]}\right|")
    t = re.sub(r"\\mathbbm\{1\}", r"\\mathbb{1}", t)
    return re.sub(r"\\(?:begin|end)\{split\}", "", delims(t))


def math_and_units(t, siunitx_qty):
    # "$\SI{556}{nm}$": a formula that is only a quantity reads better as text
    t = re.sub(r"\$\s*(\\(?:SI|qty|num)\{[^{}]*\}(?:\{(?:[^{}]|\{[^{}]*\})*\})?)\s*\$",
               lambda m: m.group(1) if siunitx_qty or not m.group(1).startswith("\\qty") else m.group(0), t)
    return "".join(math_fix(units(p, True, siunitx_qty)) if is_m else units(p, False, siunitx_qty) for is_m, p in split_math(t))


# ---------- bibliography
def bib_entries(b):
    """REVTeX .bbl -> [(key, plain LaTeX)]"""
    b = b[b.find("</preamble>"):] if "</preamble>" in b else b
    b = b.split("\\end{thebibliography}")[0]
    b = re.sub(r"(?<!\\)%[ \t]*\n\s*", "", b)
    b = re.sub(r"\s*\n\s*", " ", b)
    res = []
    for part in re.split(r"(?=\\bibitem(?![A-Za-z]))", b)[1:]:
        j = len(r"\bibitem"); j += len(re.match(r"\s*", part[j:]).group(0))
        if part[j] == "[": _, j = arg(part, j, "[", "]")
        key, j = arg(part, part.index("{", j)); s = part[j:]
        s = re.sub(r"\\BibitemOpen\b", "", s); s = cmd(s, "BibitemShut", lambda a, o: "")
        s = re.sub(r"\\ifmmode.*?\\else\s*(.*?)\\fi\b\s*", r"\1", s)
        # the author field: over 10 names -> first author et al.
        def field(a, o):
            if a[0].strip() == "author" and len(re.findall(r"\\bibinfo\s*\{author\}", a[1])) > 10:
                k = re.search(r"\\bibinfo\s*\{author\}\s*", a[1]).end()
                return arg(a[1], k)[0] + r"\ \emph{et~al.},\ "
            return a[1]
        s = cmd(s, "bibfield", field, 2); s = cmd(s, "bibfield", field, 2)      # nested inside \href
        for _ in range(3): s = cmd(s, "bibinfo", lambda a, o: a[1], 2)
        for n in ("bibnamefont", "bibfnamefont", "citenamefont", "natexlab"): s = cmd(s, n, lambda a, o: a[0])
        s = cmd(s, "href@noop", lambda a, o: a[1], 2)
        s = cmd(s, "Eprint", lambda a, o: rf"\href{{{a[0]}}}{{{a[1]}}}", 2)
        s = cmd(s, "href", lambda a, o: rf"\href{{{a[0].strip()}}}{{{a[1]}}}", 2)
        s = cmd(s, "phantom", lambda a, o: ""); s = cmd(s, "rule", lambda a, o: "", 2, opt=True)
        s = cmd(s, "ensuremath", lambda a, o: f"${a[0]}$")
        res.append((key.strip(), re.sub(r"\s+", " ", s).strip().rstrip(".") + "."))
    return res


# ---------- one paper
def convert(P, out):
    src = os.path.dirname(P["tex"])
    raw = open(P["tex"], encoding="utf-8").read()
    bbl = open(P["bbl"], encoding="utf-8").read() if P.get("bbl") else raw[raw.find("\\begin{thebibliography}"):]
    bib = bib_entries(bbl); no = {k: i + 1 for i, (k, _) in enumerate(bib)}
    t = drop_comments(re.sub(r"\\begin\{thebibliography\}.*?\\end\{thebibliography\}", "", raw, flags=re.S))
    pre, body = t.split("\\begin{document}", 1); body = body.split("\\end{document}")[0]
    siunitx_qty = not re.search(r"\\usepackage(?:\[[^\]]*\])?\{physics\}", pre)     # physics redefines \qty
    macros = [(m.group(1), arg(pre, m.end() - 1)[0]) for m in re.finditer(r"\\newcommand\{?\\([A-Za-z]+)\}?\s*\{", pre)]
    for k, v in macros:
        body = re.sub(r"\\" + k + r"(?![A-Za-z])\s?", lambda m, v=v: v + (" " if m.group(0)[-1:].isspace() else ""), body)
    front, body = body.split("\\maketitle", 1)
    grab = lambda n: [arg(front, m.end() - 1)[0] for m in re.finditer(r"\\" + n + r"\s*\{", front)]
    title = re.sub(r"\s*\\\\\s*", " ", grab("title")[0])
    aff = list(dict.fromkeys(grab("affiliation")))
    ab = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", front + body, flags=re.S)
    body = re.sub(r"\\begin\{abstract\}.*?\\end\{abstract\}", "", body, flags=re.S)
    # layout-only commands
    body = re.sub(r"\\vskip\s*\\baselineskip|\\(?:clearpage|newpage|onecolumngrid|twocolumngrid|toprule|midrule|bottomrule)\b", "", body)
    body = re.sub(r"\\bibliography(?:style)?\{[^}]*\}", "", body)
    body = re.sub(r"\{\s*\\bf\s*\\textemdash\s*\}", "—", body)
    body = re.sub(r"\\begin\{acknowledgments\}", r"\\section*{Acknowledgments}", body).replace("\\end{acknowledgments}", "")
    # headings: a \label inside the title moves behind it; super/subscripts become Unicode
    def heading(m):
        ti, _ = arg(m.group(0), m.group(0).index("{"))
        labs = re.findall(r"\\label\{[^}]*\}", ti); ti = re.sub(r"\\label\{[^}]*\}", "", ti)
        ti = cmd(ti, "lowercase", lambda a, o: a[0])
        ti = cmd(ti, "textsuperscript", lambda a, o: a[0].translate(SUP)); ti = cmd(ti, "textsubscript", lambda a, o: a[0].translate(SUB))
        return m.group(1) + "{" + ti.strip() + "}" + "".join(labs)
    body = re.sub(r"(\\(?:sub){0,2}section\*?)\{(?:[^{}]|\{(?:[^{}]|\{[^{}]*\})*\})*\}", heading, body)
    # tables: a table inside a cell becomes "a b; c d"; a \label or \par inside the grid goes
    def flat(m):
        rows = [re.sub(r"\s*&\s*", " ", r).strip() for r in m.group(1).split("\\\\")]
        return "; ".join(r for r in rows if r)
    def table(m):
        s = m.group(0)
        k = s.find("\\begin{tabular}") + 1
        s = s[:k] + re.sub(r"\\begin\{tabular\}\{[^}]*\}((?:(?!\\begin\{tabular\}).)*?)\\end\{tabular\}", flat, s[k:], flags=re.S) \
            if s.count("\\begin{tabular}") > 1 else s
        labs = re.findall(r"\\label\{[^}]*\}", s); s = re.sub(r"\\label\{[^}]*\}", "", s).replace("\\par", " ")
        return s.replace("\\end{table", "".join(labs) + "\n\\end{table")
    body = re.sub(r"\\begin\{table\*?\}.*?\\end\{table\*?\}", table, body, flags=re.S)
    # enumerate with \Alph labels -> paragraphs "A) …" (the list may continue an earlier one)
    def alph(m):
        s = m.group(1)
        if "\\Alph" not in s: return m.group(0)
        n = re.search(r"\\setcounter\{enumi\}\{(\d+)\}", s); n = int(n.group(1)) if n else 0
        items = re.split(r"\\item\b", s)[1:]
        return "\n\n" + "\n\n".join(f"{chr(65 + n + i)}) {x.strip()}" for i, x in enumerate(items)) + "\n\n"
    body = re.sub(r"\\begin\{enumerate\}(.*?)\\end\{enumerate\}", alph, body, flags=re.S)
    body = re.sub(r"(\\item\s*\{\\bf[^\n]*?\})\s*\\\\[ \t]*\n", r"\1\n\n", body)
    def cite(a, o):
        ks = [k.strip() for k in a[0].split(",") if k.strip()]
        for k in ks:
            if k not in no: print(f"  {P['page']}: cited but not in the bibliography: {k}")
        ns = sorted((no.get(k, 0), k) for k in ks)
        return "{[}" + ", ".join(rf"\href{{\#ref-{k}}}{{{n}}}" for n, k in ns) + "{]}"
    def fig(a, o):
        f = a[0].strip(); f = f if os.path.splitext(f)[1] else f + ".pdf"
        dst = f"{P['page']}-{os.path.basename(f)}"
        shutil.copy(f"{src}/{f}", f"{out}/{dst}")
        return f"\\includegraphics{{{dst}}}"
    body = cmd(body, "includegraphics", fig, opt=True)
    parts = [f"\\chapter{{{title}}}\n"]
    by = ", ".join(re.sub(r"\s+", " ", a).strip() for a in grab("author"))
    line = " / ".join(x for x in (by, "; ".join(aff), P.get("source", "")) if x)
    parts.append("BYLINE " + line + "\n")
    if ab: parts.append("BOXOPENabstract\n\n" + ab.group(1).strip() + "\n\nBOXCLOSE\n")
    parts.append(body.strip() + "\n")
    parts.append("\\section*{References}\n")
    parts += [rf"\hypertarget{{ref-{k}}}{{}}BIBENTRY {{[}}{no[k]}{{]}} {s}" + "\n" for k, s in bib]
    tex = "\n".join(parts)
    # papers reuse label names (fig:overview): make them unique in the book
    for n in ("label", "ref", "eqref"): tex = cmd(tex, n, lambda a, o, n=n: f"\\{n}{{{P['page']}:{a[0].strip()}}}")
    tex = re.sub(r"\\hyperref\s*\[([^\]]*)\]", lambda m: f"\\hyperref[{P['page']}:{m.group(1).strip()}]", tex)
    tex = cmd(tex, "cite", cite)
    tex = math_and_units(tex, siunitx_qty)
    left = sorted(set(re.findall(r"\\(?:qty|SI|si|num|ket|bra|ab|cite|bib[a-z]+|text(?:super|sub)script|usepackage|newcommand)(?![A-Za-z])", tex)))
    if left: print(f"  {P['page']}: commands left in the text: {left}")
    open(f"{out}/{P['page']}.tex", "w", encoding="utf-8", newline="\n").write(tex)
    print(P["page"], "refs", len(bib), "uncited", len([k for k in no if f"ref-{k}}}{{{no[k]}}}" not in tex]), "words", len(body.split()))


if __name__ == "__main__":
    papers, out = json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2]
    os.makedirs(out, exist_ok=True)
    for P in papers: convert(P, out)
