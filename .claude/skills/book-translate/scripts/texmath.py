"""TeX math -> MathML for the reading pages (render_html.py). Inline math reaches the page as a code span
`$…$`, display math as a code unit "$$…$$" (from latex2htmlbook.py). Needs `pip install latex2mathml`.
Anything the converter cannot read stays as code, so a page never loses a formula."""
import html
import re

try:
    from latex2mathml.converter import convert as _convert
except ImportError:          # no converter: formulas stay as TeX code
    _convert = None

# commands latex2mathml lacks, rewritten to ones it has
_FIX = [(r"\\text\{--\}", "–"), (r"\\displaystyle\b", ""), (r"\\(?:nonumber|notag)\b", ""), (r"\\arg\b", r"\\mathrm{arg}\\,"), (r"\\limits\b", ""), (r"\\mathbb\{1\}", r"\\mathbb{I}"),
        (r"\\lvert\b", "|"), (r"\\rvert\b", "|"), (r"\\text\{([^}]*)\}", r"\\mathrm{\1}"),
        (r"\\operatorname\{([^}]*)\}", r"\\mathrm{\1}"), (r"\\mbox\{([^}]*)\}", r"\\mathrm{\1}"),
        (r"\\texttt\{([^}]*)\}", r"\\mathtt{\1}"), (r"\\allowbreak\b", ""), (r"\\enskip\b", r"\\ "), (r"~", r"\\ "),
        (r"\\mathrm\{([A-Za-z])\}", r"\\text{\1}")]      # a single \mathrm letter would come out italic


def _prep(tex):
    tex = re.sub(r"\\(?:begin|end)\{(?:(?:equation|align|gather)\*?|split)\}", "", tex)
    for a, b in _FIX:
        tex = re.sub(a, b, tex)
    return re.sub(r"(\\\\|\\)\s*$", "", tex.strip()).strip()     # a line break (or a stray "\") at the very end


def mathml(tex, display=False):
    """-> MathML string, or None when it cannot be converted"""
    if _convert is None:
        return None
    tex = _prep(tex)
    if display:
        # "&" outside matrices/cases means aligned rows: latex2mathml lines them up for align*, not aligned
        bare = tex
        while True:
            b = re.sub(r"\\begin\{(\w+\*?)\}(?:(?!\\begin\{).)*?\\end\{\1\}", "", bare, flags=re.S)
            if b == bare: break
            bare = b
        if "&" in bare:
            tex = "\\begin{align*}" + tex + "\\end{align*}"
    try:
        m = _convert(tex, display="block" if display else "inline")
    except Exception:
        return None
    return m if "<merror" not in m else None


def inline_math(code_text):
    """code span text (already HTML-escaped) -> MathML when it is $…$, else None"""
    m = re.fullmatch(r"\$(.+)\$", code_text, flags=re.S)
    if not m:
        return None
    return mathml(html.unescape(m.group(1)))


def display_math(text):
    """code unit text "$$…$$" -> (MathML or None, equation number or None)"""
    m = re.fullmatch(r"\$\$(.*)\$\$", text.strip(), flags=re.S)
    if not m:
        return None, None
    tex = m.group(1)
    no = re.search(r"\\tag\{([^}]*)\}", tex)
    tex = re.sub(r"\\tag\{[^}]*\}", "", tex)
    return mathml(tex, display=True), (no.group(1) if no else None)
