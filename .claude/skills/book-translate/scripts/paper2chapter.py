#!/usr/bin/env python3
"""Turn papers written in REVTeX (arXiv e-print sources) into chapter .tex files for latex2htmlbook.py --paper,
so several papers become one "book" (one paper = one chapter, supplements get their own page).
Usage: python -I -X utf8 paper2chapter.py <papers.json> <out dir>
  papers.json: [{"page": "ch01", "tex": "raw/2406.12247/main.tex", "bbl": "raw/…/Main.bbl" (optional: the
                 bibliography when it is not inside the .tex; a .bib works too), "source": "arXiv:2406.12247v2"}, …]
Writes <out dir>/<page>.tex with the figures copied to <out dir>/<page>-<name>.<ext>. What it does:
- title / authors / affiliations / abstract -> \\chapter, a by-line, an "abstract" box; acknowledgments -> a section
- \\newcommand macros (with or without arguments) are expanded; siunitx (\\qty \\SI \\si \\num, ranges, spelled-out
  units such as \\giga\\hertz) becomes "399 nm" in text and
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


PREFIX = {"giga": "G", "mega": "M", "kilo": "k", "milli": "m", "micro": "μ", "nano": "n", "pico": "p", "femto": "f", "centi": "c", "tera": "T"}
UNIT = {"hertz": "Hz", "second": "s", "kelvin": "K", "watt": "W", "volt": "V", "ampere": "A", "meter": "m", "metre": "m", "gram": "g",
        "tesla": "T", "ohm": "Ω", "farad": "F", "henry": "H", "joule": "J", "decibel": "dB", "radian": "rad", "hour": "h", "minute": "min",
        "day": "d", "degree": "°", "celsius": "°C", "degreeCelsius": "°C", "percent": r"\%", "bit": "bit", "byte": "B", "pascal": "Pa", "bar": "bar"}


def unit_words(u):
    """\\giga\\hertz -> GHz; \\per\\second -> /s. Units written as symbols (\\kHz, nm) are left to the callers"""
    u = re.sub(r"\\(" + "|".join(PREFIX) + r")\s*(?=\\(?:" + "|".join(UNIT) + r")(?![A-Za-z]))", lambda m: PREFIX[m.group(1)], u)
    u = re.sub(r"\\per(?![A-Za-z])\s*", "/", u)
    return re.sub(r"\\(" + "|".join(sorted(UNIT, key=len, reverse=True)) + r")(?![A-Za-z])\s*", lambda m: UNIT[m.group(1)], u)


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
        u = unit_words(a[1]).strip()
        if math:
            if u == "°": return a[0] + r"^\circ "
            return a[0] + ("" if u == r"\%" else r"\,") + unit_math(u.replace("μ", r"\mu ").replace("Ω", r"\Omega "))
        n = a[0].strip()
        if u in (r"\%", "°"): return n + u
        return n + ("-" if o and "quantity-product" in o and "-" in o.split("quantity-product")[1] else "~") + unit_text(u)
    def rng(a, o):
        u = unit_words(a[2]).strip()
        return f"{a[0]}{u} to {a[1]}{u}" if u in (r"\%", "°") else f"{a[0]} to {q([a[1], a[2]], None)}"
    def si(a, o):
        u = unit_words(a[0]).strip()
        return unit_math(u.replace("μ", r"\mu ")) if math else (u if u == r"\%" else unit_text(u))
    for n in ("SIrange", "qtyrange"): t = cmd(t, n, rng, 3, opt=True)
    t = cmd(t, "SI", q, 2, opt=True)
    if siunitx_qty: t = cmd(t, "qty", q, 2, opt=True)
    t = cmd(t, "si", si)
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
    t = re.sub(r"\\\(\s*(\\(?:SI|qty|num)\{[^{}]*\}(?:\{[^{}]*\})?)\s*\\\)", r"$\1$", t)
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
        s = re.sub(r"\\href\{([^{}]*)\}\{\s*\}\s*", r"\\href{\1}{\1}, ", s)      # a link without text shows its URL
        s = cmd(s, "phantom", lambda a, o: ""); s = cmd(s, "rule", lambda a, o: "", 2, opt=True)
        s = cmd(s, "ensuremath", lambda a, o: f"${a[0]}$")
        res.append((key.strip(), re.sub(r"\s+", " ", s).strip().rstrip(".") + "."))
    return res


def bib_database(b, cited):
    """a .bib file -> [(key, plain LaTeX)] for the cited keys, in citation order (REVTeX's unsorted style, plus the title)"""
    E = {}
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s{}]+)\s*,", b):
        if m.group(2) in E or m.group(2) not in cited: continue
        body, _ = arg(b, b.index("{", m.start())); body = body.split(",", 1)[1]
        f, i = {}, 0
        while True:
            k = re.compile(r"\s*,?\s*([A-Za-z_-]+)\s*=\s*").match(body, i)
            if not k: break
            i = k.end()
            if body[i:i + 1] == "{": v, i = arg(body, i)
            elif body[i:i + 1] == '"': j = body.index('"', i + 1); v, i = body[i + 1:j], j + 1
            else: v = re.match(r"[^,}\s]*", body[i:]).group(0); i += len(v)
            f[k.group(1).lower()] = re.sub(r"\s+", " ", v).strip()
        E[m.group(2)] = f
    def names(a):
        out = []
        for n in re.split(r"\s+and\s+", a):
            if n == "others": out.append(None); continue
            if n.startswith("{") and n.endswith("}"): out.append(n[1:-1]); continue
            last, _, first = n.partition(",") if "," in n else (n.rpartition(" ")[2], ",", n.rpartition(" ")[0])
            ini = [w if w.endswith(".") else " ".join(c + "." for c in w) if len(w) <= 3 and w.isalpha() and w.isupper()
                   else "-".join(x[0] + "." for x in w.split("-") if x) for w in re.split(r"[\s~]+", first.strip()) if w]
            out.append(" ".join([" ".join(ini), last.strip()]).strip())
        if None in out or len(out) > 10: return out[0] + r" \emph{et al.}"
        return out[0] if len(out) == 1 else (" and ".join(out) if len(out) == 2 else ", ".join(out[:-1]) + ", and " + out[-1])
    res = []
    for k in cited:
        if k not in E: continue
        f = E[k]; p = [names(f["author"])] if f.get("author") else []
        if f.get("title"): p.append(f["title"])
        j = f.get("journal") or f.get("booktitle") or f.get("howpublished") or f.get("publisher") or ""
        if f.get("booktitle"): j = "in \\emph{" + j + "}"
        if f.get("volume"): j += r" \textbf{" + f["volume"] + "}"
        pg = f.get("pages") or ""
        s = ", ".join(x for x in p + [", ".join(x for x in (j, pg) if x)] if x) + (f" ({f['year']})" if f.get("year") else "") + "."
        url = f"https://doi.org/{f['doi']}" if f.get("doi") else (f.get("url") or "")
        if not url and (m := re.search(r"arXiv:(\d{4}\.\d{4,5})", j)): url = "https://arxiv.org/abs/" + m.group(1)
        if url: s = s[:-1] + rf", \href{{{url}}}{{{url.split('doi.org/')[-1]}}}."
        s = re.sub(r"\\ifmmode.*?\\else\s*(.*?)\\fi\s*(?:\{\})?", r"\1", s)
        s = cmd(s, "url", lambda a, o: rf"\href{{{a[0]}}}{{{a[0]}}}")
        res.append((k, s))
    return res


def macros_of(t):
    """\\newcommand definitions -> [(name, number of arguments, body)]"""
    res = []
    for m in re.finditer(r"\\newcommand\*?\s*\{?\\([A-Za-z]+)\}?\s*(?:\[(\d)\])?\s*(?=\{)", t):
        res.append((m.group(1), int(m.group(2) or 0), arg(t, m.end())[0]))
    return res


def drop_macro_defs(t):
    pat = re.compile(r"\\newcommand\*?\s*\{?\\[A-Za-z]+\}?\s*(?:\[\d\])?\s*(?=\{)")
    while (m := pat.search(t)): t = t[:m.start()] + t[arg(t, m.end())[1]:]
    return t


def expand(t, macros):
    for _ in range(3):                      # macros may use each other
        for k, n, v in macros:
            if n: t = cmd(t, k, lambda a, o, v=v: re.sub(r"#(\d)", lambda m: a[int(m.group(1)) - 1], v), n)
            else: t = re.sub(r"\\" + k + r"(?![A-Za-z])\s?", lambda m, v=v: v + (" " if m.group(0)[-1:].isspace() else ""), t)
    return t


# ---------- one paper
def convert(P, out):
    src = os.path.dirname(P["tex"])
    raw = open(P["tex"], encoding="utf-8").read()
    bbl = open(P["bbl"], encoding="utf-8").read() if P.get("bbl") else raw[raw.find("\\begin{thebibliography}"):]
    if (P.get("bbl") or "").endswith(".bib"):
        cited = [k.strip() for m in re.finditer(r"\\cite\s*\{([^}]*)\}", drop_comments(raw)) for k in m.group(1).split(",")]
        bib = bib_database(bbl, list(dict.fromkeys(cited)))
    else: bib = bib_entries(bbl)
    no = {k: i + 1 for i, (k, _) in enumerate(bib)}
    t = drop_comments(re.sub(r"\\begin\{thebibliography\}.*?\\end\{thebibliography\}", "", raw, flags=re.S))
    pre, body = t.split("\\begin{document}", 1); body = body.split("\\end{document}")[0]
    siunitx_qty = not re.search(r"\\usepackage(?:\[[^\]]*\])?\{physics\}", pre)     # physics redefines \qty
    macros = macros_of(pre) + macros_of(body)
    body = expand(drop_macro_defs(body), macros)
    front, body = body.split("\\maketitle", 1)
    front = cmd(front, "texorpdfstring", lambda a, o: a[1], 2)
    grab = lambda n: [re.sub(r"\s+", " ", arg(front, m.end() - 1)[0]).strip() for m in re.finditer(r"\\" + n + r"\s*(?:\[[^\]]*\]\s*)?\{", front)]
    title = re.sub(r"\s*\\\\\s*", " ", grab("title")[0])
    aff = list(dict.fromkeys(grab("affiliation")))
    ab = re.search(r"\\begin\{abstract\}(.*?)\\end\{abstract\}", front + body, flags=re.S)
    body = re.sub(r"\\begin\{abstract\}.*?\\end\{abstract\}", "", body, flags=re.S)
    # layout-only commands
    body = re.sub(r"\\vskip\s*\\baselineskip|\\(?:clearpage|newpage|onecolumngrid|twocolumngrid|toprule|midrule|bottomrule)\b", "", body)
    body = re.sub(r"\\begin\{minipage\}(?:\[[^\]]*\])?\{[^}]*\}|\\end\{minipage\}|\\(?:sffamily|raggedright|selectfont)\b|\\fontsize\{[^}]*\}\{[^}]*\}|\\vspace\*?\{[^}]*\}|\\(?:begin|end)\{ruledtabular\}", "", body)
    body = body.replace("\\textcelsius{}", "°C").replace("\\textcelsius", "°C")
    body = re.sub(r"\\colrule\b", r"\\hline", body)
    # \paragraph{Title:} -> a bold run-in title
    body = cmd(body, "paragraph", lambda a, o: rf"\textbf{{{a[0]}}}")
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
    # \caption{\label{x} text} -> \caption{text}\label{x}
    def caption(a, o):
        labs = re.findall(r"\\label\{[^}]*\}", a[0])
        return "\\caption{" + (re.sub(r"\s*\\label\{[^}]*\}\s*", " ", a[0]).strip() if labs else a[0]) + "}" + "".join(labs)
    body = cmd(body, "caption", caption)
    # tables: a table inside a cell becomes "a b; c d"; a \label or \par inside the grid goes
    def flat(m):
        rows = [re.sub(r"\s*&\s*", " ", r).strip() for r in m.group(1).split("\\\\")]
        return "; ".join(r for r in rows if r)
    def spec(s):
        m = re.search(r"\\begin\{tabular(\*?)\}", s)
        if not m: return s
        j = m.end()
        if m.group(1): _, j = arg(s, j)
        sp, j = arg(s, j)
        c = cmd(re.sub(r"@\s*(?=\{)", r"\\ATCOL", sp), "ATCOL", lambda a, o: "+" if a[0] == r"\," else "")
        c = re.sub(r"\[[^\]]*\]|[\s|]", "", c)
        if not m.group(1) and not re.search(r"[@S]", sp): return s
        body, end = s[j:].split("\\end{tabular", 1)
        if "+" in c:
            # column i joins column i-1 when "+" stands between them
            joins, k = set(), 0
            for ch in c:
                if ch == "+": joins.add(k)
                else: k += 1
            rows = []
            for r in body.split("\\\\"):
                if "\\multicolumn" in r: r = cmd(r, "multicolumn", lambda a, o: a[2], 3)
                elif "&" in r:
                    cells = r.split("&"); r = cells[0] + "".join((" " + x.strip() + " ") if n in joins else "&" + x for n, x in enumerate(cells[1:], 1))
                rows.append(r)
            body = "\\\\".join(rows); c = re.sub(r"\+[a-zA-Z]", "", c)
        return s[:m.start()] + "\\begin{tabular}{" + "l" * len(c) + "}" + body + "\\end{tabular" + re.sub(r"^\*?", "", end)
    def table(m):
        s = spec(m.group(0)) if m.group(0).count("\\begin{tabular") == 1 else m.group(0)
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
    tex = re.sub(r"\$\s*\^\{?\\circ\}?\s*\$", "°", tex)
    left = sorted(set(re.findall(r"\\(?:qty|SI|si|num|ket|bra|ab|cite|bib[a-z]+|text(?:super|sub)script|usepackage|newcommand)(?![A-Za-z])", tex)))
    if left: print(f"  {P['page']}: commands left in the text: {left}")
    open(f"{out}/{P['page']}.tex", "w", encoding="utf-8", newline="\n").write(tex)
    print(P["page"], "refs", len(bib), "uncited", len([k for k in no if f"ref-{k}}}{{{no[k]}}}" not in tex]), "words", len(body.split()))


if __name__ == "__main__":
    papers, out = json.load(open(sys.argv[1], encoding="utf-8")), sys.argv[2]
    os.makedirs(out, exist_ok=True)
    for P in papers: convert(P, out)
