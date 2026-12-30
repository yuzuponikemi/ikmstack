#!/usr/bin/env python3
"""Convert a book written in LaTeX (one \\input file per chapter, e.g. KastnerRG/pp4fpgas) into HTMLBook
chapter files that segment.py reads. No TeX install is needed: pandoc (pypandoc_binary) does the reading,
this script does what LaTeX would have done around it.
Usage: python -I -X utf8 latex2htmlbook.py <repo dir> <out dir> --chapters pr01=preface ch01=intro ch02=fir ... [--unnumbered pr01 ...]
       (<page>=<file>: the page name; build_site.py numbers pages named chNN)
       [--appendix appa appb ...]  pages numbered A, B, … (\\appendix chapters)
       [--bib all.bib] [--glossary glossary.tex] [--macros macros.json]
       [--paper [--supplement sm02=ch02 ...]]  chapters are papers prepared by paper2chapter.py: REVTeX numbering
       (sections I, II, A; appendices A, B with equations (A1); figures 1, 2; tables I, II; all per paper), no
       chapter prefix. A supplement numbers its floats S1, S2, and its plain "Fig. 1" / "Fig. S1" become links.
Writes <out dir>/<name>.html per chapter and <out dir>/images/ (PDF figures rendered to PNG with pymupdf,
SVG copied), and <out dir>/labels.json (label -> page, number).
What it does before pandoc:
- numbering like LaTeX: chapters (in --chapters order, minus --unnumbered), sections, figures, tables and
  equations per chapter; "\\ref{x}" becomes a link "<page>.html#x" whose text is the number, captions get
  "Figure 3.2: " / "Table 3.1: ", section titles "3.2 ", equations a "(3.4)" tag
- \\lstinputlisting{file} -> the file's text as a code block; \\lstinline -> inline code
- \\gls/\\glspl/\\Gls -> the glossary entry's name (from \\newglossaryentry{key}{name=…}); \\term -> emphasis
- macros given in --macros ({"\\\\VHLS": "Vitis HLS", …}) are replaced as plain text
- environments aside / exercise -> note / example boxes
After pandoc: inline math -> <code>$…$</code>, display math -> its own <pre>$$…$$</pre> block (render_html.py
draws both as MathML), sections -> data-type chapter/sect1/…, footnotes -> HTMLBook footnotes,
citations (pandoc --citeproc) link to a reference list at the end of the chapter."""
import argparse, html, json, os, re, shutil
import pypandoc

ap = argparse.ArgumentParser()
ap.add_argument("repo"); ap.add_argument("out")
ap.add_argument("--chapters", nargs="+", required=True)
ap.add_argument("--unnumbered", nargs="*", default=[])
ap.add_argument("--bib"); ap.add_argument("--glossary"); ap.add_argument("--macros")
ap.add_argument("--appendix", nargs="*", default=[], help="pages numbered A, B, … (figures A.1, sections A.1) instead of 1, 2, …")
ap.add_argument("--paper", action="store_true"); ap.add_argument("--supplement", nargs="*", default=[])
A = ap.parse_args()
R = A.repo
os.makedirs(f"{A.out}/images", exist_ok=True)


def strip_comments(t):
    return re.sub(r"(?<!\\)%.*", "", t)


def strip_line(l):
    """drop a % comment, but not a % inside \\verb<d>…<d>"""
    out, i = [], 0
    while i < len(l):
        m = re.match(r"\\verb(.)(.*?)\1", l[i:])
        if m:
            out.append(m.group(0)); i += m.end(); continue
        if l[i] == "%" and (i == 0 or l[i - 1] != "\\"):
            break
        out.append(l[i]); i += 1
    return "".join(out)


def arg(t, i):
    """balanced {…} starting at t[i] == '{' -> (content, index after)"""
    assert t[i] == "{", t[i:i + 40]
    d = 0
    for j in range(i, len(t)):
        if t[j] == "{" and t[j - 1] != "\\": d += 1
        elif t[j] == "}" and t[j - 1] != "\\":
            d -= 1
            if d == 0:
                return t[i + 1:j], j + 1
    raise ValueError("unbalanced: " + t[i:i + 80])


def sub_cmd(t, name, fn, nargs=1, opt=False):
    """replace \\name[opt]{a}{b} by fn(args, opt)"""
    out, i = [], 0
    pat = re.compile(r"\\" + name + r"(?![A-Za-z])\s*")
    while True:
        m = pat.search(t, i)
        if not m:
            out.append(t[i:]); return "".join(out)
        j = m.end(); o = None
        if opt and j < len(t) and t[j] == "[":
            k = t.index("]", j); o = t[j + 1:k]; j = k + 1
            while j < len(t) and t[j] in " \t": j += 1
        args = []
        for _ in range(nargs):
            while j < len(t) and t[j] in " \t\n": j += 1
            if j >= len(t) or t[j] != "{":
                args = None; break
            a, j = arg(t, j); args.append(a)
        if args is None:          # bare \VHLS etc. handled elsewhere
            out.append(t[i:m.end()]); i = m.end(); continue
        out.append(t[i:m.start()]); out.append(fn(args, o)); i = j


GLS = {}
if A.glossary:
    g = strip_comments(open(f"{R}/{A.glossary}", encoding="utf-8").read())
    for m in re.finditer(r"\\newglossaryentry\{([^}]+)\}\s*\{", g):
        body, _ = arg(g, m.end() - 1)
        n = re.search(r"name\s*=\s*\{([^}]*)\}", body) or re.search(r"name\s*=\s*([^,]+)", body)
        GLS[m.group(1).strip()] = n.group(1).strip()
MACROS = json.load(open(A.macros, encoding="utf-8")) if A.macros else {}


def verb(s):
    s = s.replace("\n", " ")
    for d in "|!+@#=:;'":
        if d not in s:
            return f"\\verb{d}{s}{d}"
    return "\\texttt{" + re.sub(r"([_#&%$])", r"\\\1", s) + "}"


def lstinline(t):
    t = sub_cmd(t, "lstinline", lambda a, o: verb(a[0]), opt=True)
    return re.sub(r"\\lstinline(?:\[[^\]]*\])?([^A-Za-z{\s])(.*?)\1", lambda m: verb(m.group(2)), t)


def listing(a, o):
    src = open(f"{R}/{a[0]}", encoding="utf-8", errors="replace").read().replace("\t", "    ")
    if o:
        f = re.search(r"firstline\s*=\s*(\d+)", o); l = re.search(r"lastline\s*=\s*(\d+)", o)
        lines = src.split("\n")
        src = "\n".join(lines[(int(f.group(1)) - 1 if f else 0):(int(l.group(1)) if l else None)])
    return code_block(src)


CODE = []     # code blocks are kept out of pandoc's way (it cannot read verbatim inside \hbox{…} and the like)


def code_block(src):
    CODE.append(src.strip("\n"))
    return f" CODEBLOCK{len(CODE) - 1}X "


def svg_label(t):
    """a label written for LaTeX, shown as plain text: "\\small In[i]" -> "In[i]", "$\\log_2(N)$" -> "log₂(N)" """
    t = re.sub(r"\\(?:tiny|scriptsize|footnotesize|small|normalsize|large)\b\s*", "", t)
    t = re.sub(r"\$([^$]*)\$", r"\1", t).replace("\\log_2", "log₂")
    return re.sub(r"\\([%#&_])", r"\1", t)


def graphic(name):
    """-> path under images/ (png for PDFs, svg as is)"""
    base = name[:-4] if name.endswith((".pdf", ".png", ".svg", ".jpg")) else name
    for cand in (f"{base}.svg", f"images/{os.path.basename(base)}.svg"):
        if os.path.exists(f"{R}/{cand}") and not os.path.exists(f"{R}/{base}.png"):
            dst = os.path.basename(cand)
            svg = open(f"{R}/{cand}", encoding="utf-8").read().replace("\\_", "_")   # text meant for LaTeX (pdf_tex)
            svg = re.sub(r"<!DOCTYPE[^>\[]*(\[[^\]]*\])?\s*>", "", svg)   # Artifact pages refuse DTDs in SVG files
            svg = re.sub(r"(?<=>)[^<>]*[$\\][^<>]*(?=<)", lambda m: svg_label(m.group(0)), svg)
            open(f"{A.out}/images/{dst}", "w", encoding="utf-8").write(svg); return dst
    for ext in (".png", ".jpg"):
        for cand in (base + ext, f"images/{os.path.basename(base)}{ext}"):
            if os.path.exists(f"{R}/{cand}"):
                dst = os.path.basename(cand); shutil.copy(f"{R}/{cand}", f"{A.out}/images/{dst}"); return dst
    for cand in (base + ".pdf", f"images/{os.path.basename(base)}.pdf"):
        if os.path.exists(f"{R}/{cand}"):
            import pymupdf
            doc = pymupdf.open(f"{R}/{cand}"); pg = doc[0]
            dst = os.path.basename(base) + ".png"
            dpi = max(150, min(300, int(3000 * 72 / pg.rect.width)))   # wide figures are shown up to ~1,300 px
            pg.get_pixmap(dpi=dpi, clip=pg.rect).save(f"{A.out}/images/{dst}"); return dst
    print("  missing graphic:", name); return name


SUPP = dict(x.split("=") for x in A.supplement)
ROMAN = ["", "I", "II", "III", "IV", "V", "VI", "VII", "VIII", "IX", "X", "XI", "XII", "XIII", "XIV", "XV"]


def fl_no(kind, n, ch, cno, app):
    """number of the n-th figure / table / equation"""
    if not A.paper: return f"{cno}.{n}"
    if ch in SUPP: return f"S{n}"
    if kind == "table": return ROMAN[n]
    return f"{app}{n}" if kind == "equation" else str(n)


def sec_no(sec, lvl, cno, app):
    """-> (number shown in the heading, number used by \\ref)"""
    if not A.paper:
        no = ".".join([str(cno)] + [str(x) for x in sec[:lvl]]); return no + " ", no
    top = app or ROMAN[sec[0]]
    subs = [str(sec[1]) if app else chr(64 + sec[1]), chr(96 + sec[2]) if app else str(sec[2])][:lvl - 1]
    if lvl == 1: return (f"Appendix {app}: " if app else f"{top}. "), top
    return f"{subs[-1]}. ", " ".join([top] + subs)


# ---------- pass 1: per chapter text, numbering and labels
LABELS = {}            # label -> {"page", "no", "kind"}
TEXT = {}
nch = 0                # chapters numbered so far; cno is the number shown ("3", or "A" in an appendix)
cno = ""
FILE = {}            # page name -> .tex file ("ch02=fir" names the page of fir.tex ch02)
for item in A.chapters:
    page, _, f = item.partition("=")
    FILE[page] = f or page
A.chapters = list(FILE)
A.appendix = [next((p for p, f in FILE.items() if u in (p, f)), u) for u in A.appendix]
A.unnumbered = [next((p for p, f in FILE.items() if u in (p, f)), u) for u in A.unnumbered]
for ch in A.chapters:
    t = open(f"{R}/{FILE[ch]}.tex", encoding="utf-8").read()
    # code first: a "%" inside code is not a comment
    t = re.sub(r"(?m)^[ \t]*%.*\\begin\{(?:verbatim|lstlisting|python)\}.*$", "", t)
    t = re.sub(r"\\begin\{(verbatim|lstlisting|python)\}(?:\[[^\]]*\])?(.*?)\\end\{\1\}",
               lambda m: code_block(m.group(2).replace("\t", "    ")), t, flags=re.S)
    t = re.sub(r"\\lstinline(?:\[[^\]]*\])?\{([^{}\n]*)\}", lambda m: verb(m.group(1)), t)
    t = re.sub(r"\\lstinline(?:\[[^\]]*\])?([^A-Za-z{\s])(.*?)\1", lambda m: verb(m.group(2)), t)
    t = "\n".join(strip_line(l) for l in t.split("\n"))
    t = sub_cmd(t, "lstinputlisting", listing, opt=True)
    t = lstinline(t)
    t = re.sub(r"\\(begin|end)\{(table|figure)\*\}", r"\\\1{\2}", t)      # pandoc drops the caption of a table*
    t = sub_cmd(t, "note", lambda a, o: "")
    for k in ("gls", "Gls", "glspl", "Glspl"):
        t = sub_cmd(t, k, lambda a, o, k=k: GLS.get(a[0], a[0]) + ("s" if k.endswith("pl") else ""))
    t = re.sub(r"\\glsresetall\b", "", t)
    t = sub_cmd(t, "term", lambda a, o: "\\emph{" + a[0] + "}")
    for k in ("sym", "code"):
        t = sub_cmd(t, k, lambda a, o: "\\texttt{" + a[0] + "}")
    t = sub_cmd(t, "unit", lambda a, o: "\\frac{\\texttt{" + a[0] + "}}{\\texttt{" + a[1] + "}}", nargs=2)
    for k, v in MACROS.items():
        t = re.sub(re.escape(k) + r"(?![A-Za-z])(\{\})?\s?", lambda m, v=v: v + (" " if m.group(0).endswith(" ") else ""), t)
    t = sub_cmd(t, "includesvg", lambda a, o: "\\includegraphics{" + a[0] + "}")
    t = sub_cmd(t, "includegraphics", lambda a, o: "\\includegraphics{images/" + graphic(a[0]) + "}", opt=True)
    t = re.sub(r"\\begin\{aside\}", "\n\nBOXOPENnote\n\n", t); t = re.sub(r"\\end\{aside\}", "\n\nBOXCLOSE\n\n", t)
    t = re.sub(r"\\begin\{exercise\}", "\n\nBOXOPENexercise\n\n", t); t = re.sub(r"\\end\{exercise\}", "\n\nBOXCLOSE\n\n", t)
    t = re.sub(r"\\begin\{tabularpad\}", r"\\begin{tabular}", t)          # keeps its column spec
    t = re.sub(r"\\begin\{padbox\}\{[^}]*\}", "", t)
    t = re.sub(r"\\end\{padbox\}", "", t); t = re.sub(r"\\end\{tabularpad\}", r"\\end{tabular}", t)
    # a figure holding side-by-side minipages, each with its own caption -> one figure per minipage
    def split_fig(m):
        body = m.group(0)
        if body.count("\\caption") < 2 or "\\begin{minipage}" not in body:
            return body
        parts = re.split(r"\\begin\{minipage\}(?:\[[^\]]*\])?\{[^}]*\}|\\end\{minipage\}(?:\\hfill)?", body)
        inner = [p for p in parts if "\\caption" in p]
        return "\n".join("\\begin{figure}" + p + "\\end{figure}" for p in inner)
    t = re.sub(r"\\begin\{figure\}.*?\\end\{figure\}", split_fig, t, flags=re.S)
    # a \\label written inside the caption goes right after it
    LAB = r"\\label\s*\{[^}]*\}"
    t = sub_cmd(t, "caption", lambda a, o: "\\caption{" + re.sub(LAB, "", a[0]).strip() + "}" + "".join(re.findall(LAB, a[0])))
    numbered = ch not in A.unnumbered
    if numbered:
        if ch in A.appendix: cno = chr(65 + A.appendix.index(ch))
        else: nch += 1; cno = str(nch)
    sec = [0, 0, 0]; fig = tab = eq = 0; app = ""; in_app = False
    out, i, env = [], 0, []
    # align: LaTeX numbers each line without \nonumber; the page shows one tag for the block ("3.3" or "3.3–3.4")
    def align_count(m):
        body = m.group(1)
        flat = body                       # rows of a matrix inside the block are not lines of the block
        while True:
            f = re.sub(r"\\begin\{(\w+\*?)\}(?:(?!\\begin\{).)*?\\end\{\1\}", lambda x: "\\nonumber" if re.search(r"\\(nonumber|notag)\b", x.group(0)) else "M", flat, flags=re.S)
            if f == flat: break
            flat = f
        lines = [l for l in re.split(r"\\\\", flat) if l.strip()]
        k = sum(1 for l in lines if not re.search(r"\\(nonumber|notag)\b", l))
        body = re.sub(r"\\(nonumber|notag)\b", "", body)
        return f"\\begin{{align}}ALIGNLINES{k}X{body}\\end{{align}}"
    # an equation with \nonumber takes no number
    t = re.sub(r"\\begin\{equation\}((?:(?!\\end\{equation\}).)*?)\\end\{equation\}", lambda m: m.group(0) if not re.search(r"\\(nonumber|notag)\b", m.group(1))
               else "\\begin{equation*}" + re.sub(r"\\(nonumber|notag)\b", "", m.group(1)) + "\\end{equation*}", t, flags=re.S)
    # eqnarray is numbered line by line too; its "&=&" columns become align's "&="
    t = re.sub(r"\\begin\{eqnarray(\*?)\}(.*?)\\end\{eqnarray\1\}",
               lambda m: f"\\begin{{align{m.group(1)}}}" + re.sub(r"&\s*(=|\\approx|\\propto|\\equiv|\\leq?|\\geq?|<|>|\+|-)\s*&", r"&\1 ", m.group(2)) + f"\\end{{align{m.group(1)}}}", t, flags=re.S)
    t = re.sub(r"\\begin\{align\}(.*?)\\end\{align\}", align_count, t, flags=re.S)
    tok = re.compile(r"\\(chapter|section|subsection|subsubsection)(\*?)\s*\{|(?P<app>\\appendix)\b|\\begin\{(figure|table|equation|align)(\*?)\}(?:ALIGNLINES(\d+)X)?|"
                     r"\\end\{(figure|table|equation|align)\*?\}|\\caption\s*\{|\\label\s*\{")
    last = None            # (kind, no) for labels outside floats
    pending_float = None   # index in out where the float began (anchors go there)
    for m in tok.finditer(t):
        out.append(t[i:m.start()]); i = m.end()
        if m.group("app"):
            in_app = True; sec = [0, 0, 0]; continue
        if m.group(1):
            lvl = ["chapter", "section", "subsection", "subsubsection"].index(m.group(1))
            title, i = arg(t, m.end() - 1)
            if lvl == 0:
                out.append(f"\\chapter{m.group(2)}{{{title}}}"); last = ("chapter", str(cno) if numbered else "")
                continue
            if m.group(2) or not numbered:
                out.append(f"\\{m.group(1)}*{{{title}}}"); continue
            sec[lvl - 1] += 1
            for k in range(lvl, 3): sec[k] = 0
            if in_app and lvl == 1:
                app = chr(64 + sec[0]); eq = 0
            head, no = sec_no(sec, lvl, cno, app)
            out.append(f"\\{m.group(1)}*{{{head}{title}}}"); last = ("section", no)
        elif m.group(4):
            env.append([m.group(4), m.group(5), len(out), None])
            if m.group(4) in ("equation", "align") and not m.group(5):
                out.append(f"\\begin{{{m.group(4)}*}}")
                k = int(m.group(6)) if m.group(6) is not None else 1
                j = t.index(f"\\end{{{m.group(4)}", i); tags = re.findall(r"\\tag\{([^}]*)\}", t[i:j])
                if tags:              # numbered by hand
                    env[-1][3] = tags[0] + (f"–{tags[-1]}" if len(tags) > 1 else "")
                    t = t[:i] + re.sub(r"\\tag\{[^}]*\}", lambda x: " " * len(x.group(0)), t[i:j]) + t[j:]
                    LABELS.setdefault(f"eq-{ch}-{env[-1][3]}", {"page": ch, "no": env[-1][3], "kind": "equation"})
                    out.insert(len(out) - 1, f"\\hypertarget{{eq-{ch}-{env[-1][3]}}}{{}}"); env[-1][2] += 1
                elif k:
                    n1, n2 = (fl_no("equation", x, ch, cno, app) for x in (eq + 1, eq + k))
                    env[-1][3] = n1 + (f"–{n2}" if k > 1 else ""); eq += k
            else:
                out.append(m.group(0).split("ALIGNLINES")[0])
        elif m.group(7):
            e = env.pop() if env else None
            if e and e[0] in ("equation", "align") and not e[1]:
                tag = f"\\tag{{{e[3]}}}" if e[3] else ""
                out.append(f"{tag}\\end{{{e[0]}*}}")
            else:
                out.append(m.group(0))
        elif m.group(0).startswith("\\caption"):
            cap, i = arg(t, m.end() - 1)
            fl = next((e for e in reversed(env) if e[0] in ("figure", "table")), None)
            if fl and fl[0] == "table":
                tab += 1; fl[3] = fl_no("table", tab, ch, cno, app); out.append(f"\\caption{{Table {fl[3]}: {cap}}}")
            else:
                fig += 1
                no = fl_no("figure", fig, ch, cno, app)
                if fl: fl[3] = no
                out.append(f"\\caption{{Figure {no}: {cap}}}")
        elif m.group(0).startswith("\\label"):
            lab, i = arg(t, m.end() - 1)
            fl = next((e for e in reversed(env)), None)
            if fl and fl[0] in ("figure", "table"):
                LABELS[lab] = {"page": ch, "no": fl[3], "kind": fl[0]}
                out.insert(fl[2], f"\\hypertarget{{{lab}}}{{}}"); fl[2] += 1   # anchor right before the float
            elif fl and fl[0] in ("equation", "align"):
                LABELS[lab] = {"page": ch, "no": fl[3], "kind": "equation"}
                out.insert(fl[2], f"\\hypertarget{{{lab}}}{{}}"); fl[2] += 1
            else:
                LABELS[lab] = {"page": ch, "no": last[1] if last else "", "kind": last[0] if last else "?"}
                # a section label goes before its heading so the heading carries the anchor
                k = len(out) - 1
                while k >= 0 and out[k].strip() == "":
                    k -= 1
                if k >= 0 and out[k].lstrip().startswith(("\\section", "\\subsection", "\\subsubsection", "\\chapter")):
                    out.insert(k, f"\n\n\\hypertarget{{{lab}}}{{}}\n")
                else:
                    out.append(f"\\hypertarget{{{lab}}}{{}}")
    out.append(t[i:])
    TEXT[ch] = "".join(out)

# ---------- pass 2: refs, pandoc, HTML clean-up
LEVEL = {1: "chapter", 2: "sect1", 3: "sect2", 4: "sect3", 5: "sect4"}
missing = set()


def ref(a, o, cur):
    lab = a[0]
    L = LABELS.get(lab)
    if not L:
        missing.add(lab); return "??"
    no = L["no"] or "?"
    href = (f"#{lab}" if L["page"] == cur else f"{L['page']}.html#{lab}")
    return f"\\href{{{href}}}{{{no}}}"


def plain_refs(t, ch):
    """a supplement writes its figure and equation references by hand: link them"""
    by = {(L["page"], L["kind"], L["no"]): lab for lab, L in LABELS.items()}
    t = re.sub(r"(?<![A-Za-z])S(?=\\ref\b)", "", t)        # "Table~S\ref{x}": the number brings its own S
    def go(kind, no):
        lab = by.get((ch if no.startswith("S") else SUPP[ch], kind, no))
        return ref([lab], None, ch) if lab else no
    t = re.sub(r"(Figs?\.(?:~|\\,|\s)*)(S?\d+)", lambda m: m.group(1) + go("figure", m.group(2)), t)
    return re.sub(r"(Eqs?\.(?:~|\\,|\s)*\()(S\d+)(?=\))", lambda m: m.group(1) + go("equation", m.group(2)), t)


def put_code(h):
    pre = lambda n: f"<pre>{html.escape(CODE[int(n)], quote=False)}</pre>"
    h = re.sub(r"<p>\s*CODEBLOCK(\d+)X\s*</p>", lambda m: pre(m.group(1)), h)
    h = re.sub(r"<p>((?:(?!</p>).)*?)CODEBLOCK(\d+)X", lambda m: f"<p>{m.group(1)}</p>{pre(m.group(2))}<p>", h, flags=re.S)
    h = re.sub(r"CODEBLOCK(\d+)X", lambda m: pre(m.group(1)), h)
    return re.sub(r"<p>\s*</p>", "", h)


def to_htmlbook(h):
    h = put_code(h)
    h = re.sub(r'<section id="([^"]*)" class="level(\d)[^"]*">',
               lambda m: f'<section data-type="{LEVEL.get(int(m.group(2)), "sect4")}" id="{m.group(1)}">', h)
    h = re.sub(r'<section class="level(\d)[^"]*">', lambda m: f'<section data-type="{LEVEL.get(int(m.group(1)), "sect4")}">', h)
    # boxes
    # the markers may share a paragraph (a line ending in \\ before \begin{aside}): cut the paragraph there
    h = re.sub(r"(?:<br\s*/?>\s*)?BOXOPEN(\w+)", r'</p><div data-type="\1"><p>', h)
    h = re.sub(r"(?:<br\s*/?>\s*)?BOXCLOSE", "</p></div><p>", h)
    h = re.sub(r"<p>\s*</p>", "", h)
    h = re.sub(r"<p>BYLINE\s*", '<p class="byline">', h)
    # display math: its own block, out of the paragraph
    def disp(m):
        return f'</p>\n<pre data-math="1">$${html.escape(html.unescape(m.group(1)), quote=False)}$$</pre>\n<p>'
    h = re.sub(r'<span class="math display">\\\[(.*?)\\\]</span>', disp, h, flags=re.S)
    h = re.sub(r"<p>\s*</p>", "", h)
    h = re.sub(r'<span class="math inline">\\\((.*?)\\\)</span>',
               lambda m: f"<code>${html.escape(html.unescape(m.group(1)), quote=False)}$</code>", h, flags=re.S)
    # empty anchors from \hypertarget: keep them as <a id>
    h = re.sub(r'<span id="([^"]+)"(?: class="[^"]*")?></span>', r'<a id="\1"></a>', h)
    h = re.sub(r'<div id="([^"]+)"(?: class="[^"]*")?>\s*</div>', r'<a id="\1"></a>', h)
    h = re.sub(r'<p>\s*((?:<a id="[^"]+"></a>\s*)+)</p>', r'\1', h)
    # anchors of an equation / figure / table may sit at the end of the paragraph before it: hand them over
    h = re.sub(r'((?:<a id="[^"]+"></a>\s*)+)</p>\s*(?=<pre data-math|<figure|<table|<div[^>]*>\s*<(?:figure|table))', r'</p>\n\1', h)
    # reference entries of a paper (paper2chapter.py): segment.py keeps them untranslated
    h = re.sub(r'<a id="(ref-[^"]+)"></a>\s*<p>\s*BIBENTRY\s*', r'<p id="\1" data-type="bibentry">', h)
    # segment.py keeps one image per figure: the images before the last become figures of their own
    def split_images(m):
        body = m.group(2); ims = list(re.finditer(r"<img[^>]*>", body))
        if len(ims) < 2: return m.group(0)
        out, i = [], 0
        for k in ims[:-1]:
            out.append(re.sub(r"<p>\s*$", "", body[i:k.start()]) + f"<figure>{k.group(0)}</figure>"); i = k.end()
        rest = re.sub(r"^\s*</p>", "", body[i:])
        j = rest.index("<img"); lead = rest[:j]
        if lead.count("<p>") > lead.count("</p>"): lead = re.sub(r"<p>\s*$", "", lead); rest = re.sub(r"(<img[^>]*>)\s*</p>", r"\1", rest, count=1); j = rest.index("<img")
        return "".join(out) + lead + m.group(1) + rest[j:] + "</figure>"
    h = re.sub(r"(<figure[^>]*>)(.*?)</figure>", split_images, h, flags=re.S)
    # images inside paragraphs of a figure
    h = re.sub(r'<figure>\s*<p>\s*(<img[^>]*>)\s*</p>', r'<figure>\1', h)
    h = re.sub(r'src="images/', 'src="images/', h)
    # footnotes
    h = re.sub(r'<a href="#fn(\d+)" class="footnote-ref"[^>]*><sup>\d+</sup></a>',
               r'<a data-type="noteref" href="#fn\1">\1</a>', h)
    def fns(m):
        items = re.findall(r'<li id="fn(\d+)">(.*?)</li>', m.group(0), flags=re.S)
        body = "".join(f'<p data-type="footnote" id="fn{n}"><sup>{n}</sup>'
                       + re.sub(r'</?p>|<a href="#fnref\d+"[^>]*>.*?</a>', "", t).strip() + "</p>" for n, t in items)
        return f'<div data-type="footnotes">{body}</div>'
    h = re.sub(r'<section id="footnotes".*?</section>', fns, h, flags=re.S)
    # reference list -> a last section
    def refs(m):
        items = re.findall(r'<div id="(ref-[^"]+)"[^>]*>(.*?)</div>', m.group(0), flags=re.S)
        return ('<section data-type="sect1" id="references"><h2>References</h2>'
                + "".join(f'<p id="{i}">{re.sub(r"</?div[^>]*>", "", b).strip()}</p>' for i, b in items) + "</section>")
    h = re.sub(r'<div id="refs".*?</div>\s*</div>(?=\s*(?:</section>|$))', refs, h, flags=re.S)
    return h


BIB = None
if A.bib:
    # Keep only the cited entries, and tidy them: pandoc's BibTeX reader wants @type{key, …}, while old
    # files also use @type(key, …) and carry stray braces that LaTeX's bibtex tolerates.
    cited = set()
    for t in TEXT.values():
        for m in re.finditer(r"\\cite[a-z]*\*?(?:\[[^\]]*\])*\{([^}]*)\}", t):
            cited |= {k.strip() for k in m.group(1).split(",")}
    b = open(f"{R}/{A.bib}", encoding="utf-8", errors="replace").read()
    out = []
    # BibTeX knows no comments: an entry behind a "%" still counts
    for chunk in re.split(r"\n[ \t%]*(?=@)", "\n" + b):
        m = re.match(r"@(\w+)\s*[({]\s*([^,\s]+)\s*,", chunk)
        if not m or m.group(1).lower() in ("string", "comment", "preamble"):
            if m and m.group(1).lower() == "string": out.append(chunk.strip())
            continue
        if m.group(2) not in cited:
            continue
        body = chunk[m.end():].rstrip()
        body = re.sub(r"[)}]\s*$", "", body)
        # balance braces field by field: drop a "}" that closes nothing, close what stays open
        fixed, d = [], 0
        for c in body:
            if c == "{": d += 1
            elif c == "}":
                if d == 0: continue
                d -= 1
            fixed.append(c)
        out.append(f"@{m.group(1)}{{{m.group(2)},{''.join(fixed)}{'}' * d}\n}}")
    missing_bib = cited - {re.match(r"@\w+\{([^,]+),", e).group(1) for e in out if e.startswith("@") and not e.lower().startswith("@string")}
    if missing_bib:
        print("cited but not in the bibliography:", sorted(missing_bib))
    BIB = f"{A.out}/_bib.bib"
    open(BIB, "w", encoding="utf-8").write("\n\n".join(out) + "\n")

for ch in A.chapters:
    t = sub_cmd(plain_refs(TEXT[ch], ch) if ch in SUPP else TEXT[ch], "ref", lambda a, o: ref(a, o, ch))
    t = sub_cmd(t, "eqref", lambda a, o: "(" + ref(a, o, ch) + ")")
    # \hyperref[label]{text}; without a known label only the text stays
    t = sub_cmd(t, "hyperref", lambda a, o: ref([o], None, ch).rsplit("{", 1)[0] + "{" + a[0] + "}" if o in LABELS else a[0], opt=True)
    extra = ["--mathjax", "--section-divs", "--wrap=none", "--syntax-highlighting=none", "--top-level-division=chapter"]
    if A.bib:
        extra += ["--citeproc", f"--bibliography={BIB}", "--metadata=link-citations:true",
                  "--metadata=reference-section-title:References"]
    os.makedirs(f"{A.out}/_tex", exist_ok=True)       # what pandoc reads, for debugging
    open(f"{A.out}/_tex/{ch}.tex", "w", encoding="utf-8").write(t)
    h = pypandoc.convert_text(t, "html", format="latex", extra_args=extra)
    h = to_htmlbook(h)
    open(f"{A.out}/{ch}.html", "w", encoding="utf-8", newline="\n").write(f"<!doctype html><html><body>\n{h}\n</body></html>\n")
    print(ch, "figs", h.count("<figcaption"), "tables", h.count("<caption"), "math", h.count('data-math'),
          "boxes", h.count('<div data-type="note"') + h.count('<div data-type="example"'))
json.dump(LABELS, open(f"{A.out}/labels.json", "w", encoding="utf-8"), ensure_ascii=False, indent=0)
if missing:
    print("unresolved \\ref:", sorted(missing))
