#!/usr/bin/env python3
"""Split an O'Reilly-style book chapter HTML (HTMLBook: data-type=chapter/sect1/…, as in O'Reilly web editions such as the SWE book) into
translation units (one block per heading / paragraph / list item / caption /
footnote / code block) with stable IDs, as JSONL.

Usage: python -I segment.py <chapter.html> <out.jsonl> --prefix ch01

Each line: {"id","kind","level","text","translate"}
- text is lightweight Markdown: *em*, `code`, [link](href), footnote refs as [^N].
- index-term anchors are dropped.
- code blocks are kept verbatim with translate=false.
- a <figure> with an <img> but no caption becomes kind "image" (text "", translate=false).
"""
from __future__ import annotations

import argparse
import json
import re
from html.parser import HTMLParser

BLOCK_TAGS = {"h1": "heading", "h2": "heading", "h3": "heading", "h4": "heading", "h5": "heading",
              "p": "para", "li": "item", "dt": "term", "dd": "para",
              "figcaption": "caption", "pre": "code",
              "caption": "caption", "th": "cell", "td": "cell"}


class Seg(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.blocks: list[dict] = []
        self.cur: dict | None = None
        self.buf: list[str] = []
        self.skip = 0              # inside indexterm anchor / head / script
        self.in_footnotes = False
        self.stack: list[tuple[str, dict]] = []
        self.link_stack: list[str | None] = []
        self.li_depth = 0
        self.quote = 0
        self.cstack: list[dict] = []   # open structural containers (section/list/li/dl/aside/blockquote/figure)
        self.cid = 0
        # Footnote numbers when ids carry none (sre.google: href="#id-2opuzSjFr", the number is
        # only the link text): collect the skipped text of a noteref / footnote-number <sup>.
        self.cap: dict | None = None
        self.pending: list[str] = []   # element ids seen since the last block -> "anchors" of the next

    BOXES = {"note", "tip", "warning", "caution", "important", "example", "exercise", "abstract"}   # admonition divs rendered as boxes
    CONTAINERS = {"div", "section", "ul", "ol", "li", "dl", "aside", "blockquote", "figure", "table", "tr"}
    SECT_LEVEL = {"chapter": 1, "foreword": 1, "preface": 1, "afterword": 1, "part": 1, "sect1": 2, "sect2": 3, "sect3": 4, "sect4": 5}

    def _ctx(self):
        # serialisable snapshot of the open containers (outermost first); figure dicts are shared
        # by reference so an <img> seen later still reaches the caption unit
        return [c for c in self.cstack if c["t"] != "section" and (c["t"] != "div" or c.get("dt") in self.BOXES)]

    def _level(self):
        for c in reversed(self.cstack):
            if c["t"] == "section":
                return self.SECT_LEVEL.get(c.get("dt"), 2)
        return 1

    # -- helpers
    def _start_block(self, tag, attrs):
        if self.cur is not None:      # nested block (p inside li): flush outer text first
            self._end_block()
        kind = BLOCK_TAGS[tag]
        level = None
        if tag.startswith("h"):
            in_aside = any(c["t"] == "aside" for c in self.cstack)
            level = None if in_aside else self._level()
        if self.in_footnotes and tag == "p":
            kind = "footnote"
        if self.quote and tag == "p":
            kind = "quote" if attrs.get("data-type") != "attribution" else "attribution"
        if attrs.get("class") == "byline":
            kind = "byline"
        self.cur = {"kind": kind, "level": level, "fid": attrs.get("id"), "ctx": self._ctx()}
        if self.pending:
            self.cur["anchors"], self.pending = self.pending, []
        if attrs.get("data-type") == "bibentry":     # a reference-list entry: shown, not translated
            self.cur["keep"] = True
        if tag == "th":
            self.cur["th"] = True
        self.buf = []

    def _end_block(self):
        if self.cur is None:
            return
        text = "".join(self.buf)
        if self.cur["kind"] != "code":
            text = re.sub(r"\s+", " ", text).strip()
        else:
            text = text.strip("\n")
        if text or self.cur["kind"] == "cell":   # empty table cells are kept so the grid survives
            self.cur["text"] = text
            self.blocks.append(self.cur)
            for c in self.cur["ctx"]:
                if c["t"] == "figure":
                    c["used"] = True
        self.cur, self.buf = None, []

    # -- parser hooks
    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("head", "script", "style"):
            self.skip += 1
            self.stack.append((tag, a))
            return
        if self.skip:
            self.stack.append((tag, a))
            if tag == "a" or tag == "span" or tag == "sup":
                self.skip += 1
            return
        dt = a.get("data-type")
        if tag == "a" and dt == "indexterm":
            self.skip += 1
            self.stack.append((tag, a))
            return
        self.stack.append((tag, a))
        if a.get("id") and dt not in ("noteref", "footnote"):
            # link targets: an id met inside a block belongs to it, otherwise to the next block
            (self.cur.setdefault("anchors", []) if self.cur is not None else self.pending).append(a["id"])
        if tag in self.CONTAINERS:
            self.cid += 1
            self.cstack.append({"t": tag, "id": self.cid, "dt": dt})
        if tag == "img":
            for c in reversed(self.cstack):
                if c["t"] == "figure":
                    c["img"] = a.get("src"); c["alt"] = a.get("alt")
                    if a.get("width"): c["w"] = a.get("width")
                    break
        if tag == "div" and dt == "footnotes":
            self.in_footnotes = True
        if tag == "blockquote":
            self.quote += 1
        if tag == "sup" and self.in_footnotes and self.cur is not None and not "".join(self.buf).strip():
            # footnote number marker at start of footnote paragraph -> skip it (keep the number).
            # Only the leading <sup>: a later one is content (SRE ch12: "r<sup>2</sup> = 0.9416").
            self.skip += 1
            if self.cap is None:
                self.cap = {"k": "fn", "txt": [], "depth": len(self.stack)}
            return
        if tag == "span" and a.get("class") == "label":
            pass
        if tag in BLOCK_TAGS:
            self._start_block(tag, a)
            return
        if self.cur is None:
            return
        if tag == "em" or tag == "i":
            self.buf.append("*")
        elif tag == "strong" or tag == "b":
            self.buf.append("**")
        elif tag == "code" and self.cur["kind"] != "code":
            self.buf.append("`")
        elif tag == "a":
            if dt == "noteref":
                m = re.search(r"fn(\d+)", a.get("href", ""))
                if not m:
                    self.cap = {"k": "ref", "txt": [], "pos": len(self.buf), "depth": len(self.stack)}
                self.buf.append(f"[^{m.group(1) if m else '?'}]")
                self.skip += 1
                self.link_stack.append(None)
                return
            href = a.get("href")
            self.link_stack.append(href)
            if href is not None:          # a bare <a id> is only a link target: no "[" in the text
                self.buf.append("[")

    def handle_endtag(self, tag):
        # pop to matching tag
        while self.stack:
            t, a = self.stack.pop()
            if t == tag:
                break
        if tag in ("head", "script", "style"):
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            if self.cap is not None and len(self.stack) < self.cap["depth"]:
                # the noteref <a> / footnote-number <sup> that opened the capture has closed
                num = re.sub(r"\D", "", "".join(self.cap["txt"]))
                if num and self.cap["k"] == "ref" and self.cur is not None:
                    self.buf[self.cap["pos"]] = f"[^{num}]"
                elif num and self.cap["k"] == "fn" and self.cur is not None:
                    self.cur["fnum"] = int(num)
                self.cap = None
            if tag in ("a", "span", "sup"):
                self.skip -= 1
                if tag == "a" and self.link_stack and self.link_stack[-1] is None:
                    self.link_stack.pop()
            return
        if tag == "div" and self.in_footnotes:
            self.in_footnotes = False
        if tag == "blockquote":
            self.quote -= 1
        if tag in self.CONTAINERS and self.cstack and self.cstack[-1]["t"] == tag:
            if self.cur is not None and tag in ("li", "figure", "aside", "blockquote", "tr", "table", "div"):
                self._end_block()
            c = self.cstack[-1]
            if tag == "figure" and c.get("img") and not c.get("used"):
                # a figure with an image but no caption (e.g. a display equation cut out of a PDF):
                # keep it as an untranslated image unit so the page still shows it
                self.blocks.append({"kind": "image", "level": None, "fid": None, "text": "", "ctx": self._ctx()})
            self.cstack.pop()
        if tag in BLOCK_TAGS:
            if self.cur is not None and BLOCK_TAGS[tag] in (self.cur["kind"], "para", "item", "heading", "caption", "code", "term", "cell") :
                self._end_block()
            return
        if self.cur is None:
            return
        if tag in ("em", "i"):
            self.buf.append("*")
        elif tag in ("strong", "b"):
            self.buf.append("**")
        elif tag == "code" and self.cur["kind"] != "code":
            self.buf.append("`")
        elif tag == "a" and self.link_stack:
            href = self.link_stack.pop()
            if href is not None:
                self.buf.append(f"]({href})")

    def handle_data(self, data):
        if self.cap is not None:
            self.cap["txt"].append(data)
        if self.skip or self.cur is None:
            return
        self.buf.append(data)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("html")
    ap.add_argument("out")
    ap.add_argument("--prefix", required=True)
    ap.add_argument("--keep-ids", help="earlier segmentation (JSONL) whose ids must be kept: units are "
                    "matched in order by text; new units get '<previous id>a', 'b', …")
    args = ap.parse_args()
    p = Seg()
    p.feed(open(args.html, encoding="utf-8").read())
    p._end_block()
    old = []
    if args.keep_ids:
        old = [json.loads(l) for l in open(args.keep_ids, encoding="utf-8") if l.strip()]
    oi, n, prev, suffix = 0, 0, f"{args.prefix}-000", 0
    recs = []
    for b in p.blocks:
        if old:
            if oi < len(old) and old[oi]["text"] == b["text"]:
                uid, prev, suffix = old[oi]["id"], old[oi]["id"], 0
                oi += 1
            else:
                suffix += 1
                uid = prev + ("abcdefghijklmnopqrstuvwxyz"[suffix - 1] if suffix <= 26 else f"z{suffix:02d}")
        else:
            n += 1
            uid = f"{args.prefix}-{n:03d}"
        rec = {"id": uid, "kind": b["kind"], "level": b["level"], "text": b["text"],
               "translate": b["kind"] not in ("code", "image") and b["text"] != "" and not b.get("keep")
                            and not (b["kind"] == "cell" and not re.search(r"[A-Za-z]", re.sub(r"`\$.*?\$`", "", b["text"])))}  # numbers and formulas only
        if b.get("th"):
            rec["th"] = True
        if b["kind"] == "footnote" and (b.get("fid") or b.get("fnum")):
            m = re.search(r"fn(\d+)", b.get("fid") or "")
            rec["footnote"] = int(m.group(1)) if m else b.get("fnum")
        ctx = []
        for c in b.get("ctx", []):
            d = {"t": c["t"], "id": c["id"]}
            if c.get("dt"): d["dt"] = c["dt"]
            if c.get("img"): d["img"] = c["img"]; d["alt"] = c.get("alt")
            if c.get("w"): d["w"] = c["w"]
            ctx.append(d)
        if ctx:
            rec["ctx"] = ctx
        if b.get("anchors"):
            rec["anchors"] = b["anchors"]
        recs.append(rec)
    if old and oi != len(old):
        raise SystemExit(f"could not keep ids: matched {oi}/{len(old)} earlier units (text changed?)")
    with open(args.out, "w", encoding="utf-8", newline="\n") as f:
        for rec in recs:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    new = [r["id"] for r in recs if old and r["id"] not in {o["id"] for o in old}]
    print(f"{len(recs)} units -> {args.out}" + (f"; new units: {new}" if old else ""))


if __name__ == "__main__":
    main()
