"""Tests for check_units.py and the numbering in build_site.py. All text here is made up.

  uv run --with pytest pytest .claude/skills/book-translate/tests
"""
import json
import os
import re
import subprocess
import sys

import pytest

SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts")
sys.path.insert(0, SCRIPTS)
import check_units  # noqa: E402


def rules(text, kind="para"):
    return [r for r, _, _ in check_units.check([{"id": "t-001", "kind": kind, "text": text}])]


@pytest.mark.parametrize("text,kind", [
    ("[", "heading"), ("[ [ [", "para"), ("***", "para"), ("[](#fig-1)", "para"), ("[", "cell"),
])
def test_symbol_only_is_found(text, kind):
    assert rules(text, kind) == ["symbol"]


@pytest.mark.parametrize("text,kind", [
    ("-", "cell"), ("?", "cell"), ("+/-", "cell"), ("", "cell"), ("", "image"), ("}", "code"),
    ("`->`", "para"), ("`$\\cdots$`", "para"), ("$$\\sum$$", "para"), ("7", "heading"), ("章", "heading"),
])
def test_symbol_only_is_not_found(text, kind):
    assert rules(text, kind) == []


@pytest.mark.parametrize("text", [
    "c|l & & & unsigned &0&0 weight &2&1",
    "|c|c| name size",
    "\\begin{tabular}{lcr} one",
    "stray {lcr} spec", "stray {|c|} spec", "p{3cm} wide",
    "one & two \\\\",
    "one & 12 & 13",
    "red & green & blue & black", "red&green&blue&black",
    "& one", "one &",
    "some \\textbf{bold} word", "above \\hline below", "50\\% of it",
])
def test_tex_is_found(text):
    assert rules(text) == ["tex"]


@pytest.mark.parametrize("text", [
    "The R&D team of Smith & Sons met Q&A staff.",
    "Writing, review & editing (lead); Tools & methods (equal); Plans & funds (equal).",
    "see `a & b & c & d` and ``x ` & & y``",
    "the sum `$\\begin{matrix} a & b \\\\ c & d \\end{matrix}$` holds",
    "$$\\begin{aligned} a &= b \\\\ c &= d \\end{aligned}$$",
    "<math><mtext>a & & b</mtext></math> as shown",
    "[link](https://example.com/?a=1&2&3) and https://example.com/?a=1&2&3",
    "?start=10&length=20",
    "the set {a, b, c} and in[] = {3, 4}", "a cost of $10 or $20",
    "open C:\\item\\new and \\\\server\\share",
    "true if x && y",
])
def test_legitimate_text_is_not_found(text):
    assert rules(text) == []


def test_code_units_are_skipped():
    assert rules("\\begin{x} a & & b \\\\", "code") == []


def write_jsonl(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def run(script, cwd, *args):
    return subprocess.run([sys.executable, "-I", "-X", "utf8", os.path.join(SCRIPTS, script), *args],
                          cwd=cwd, capture_output=True, text=True, encoding="utf-8")


def test_command_line_reports_ids_and_exit_codes(tmp_path):
    assert run("check_units.py", tmp_path).returncode == 2            # nothing to check
    write_jsonl(tmp_path / "data/ch01.src.jsonl", [{"id": "ch01-001", "kind": "para", "text": "Fine."}])
    ok = run("check_units.py", tmp_path)
    assert ok.returncode == 0 and "ch01: 1 units, symbol 0, tex 0" in ok.stdout
    write_jsonl(tmp_path / "data/ch02.src.jsonl", [{"id": "ch02-001", "kind": "heading", "text": "["},
                                                  {"id": "ch02-002", "kind": "para", "text": "a & & b"}])
    bad = run("check_units.py", tmp_path)
    assert bad.returncode == 1
    assert "ch02: 2 units, symbol 1, tex 1" in bad.stdout
    assert "ch02-001" in bad.stdout and "ch02-002" in bad.stdout
    assert run("check_units.py", tmp_path, "ch01").returncode == 0
    assert run("check_units.py", tmp_path, "ch01", "ch09").returncode == 2


def build(tmp_path, **config):
    (tmp_path / "data/src/images").mkdir(parents=True, exist_ok=True)
    for c in ("ch01", "appa"):
        write_jsonl(tmp_path / f"data/{c}.src.jsonl", [
            {"id": f"{c}-001", "kind": "heading", "level": 1, "text": "Title", "translate": True},
            {"id": f"{c}-002", "kind": "para", "level": None, "text": "Body.", "translate": True}])
        write_jsonl(tmp_path / f"data/{c}.B.jsonl", [{"id": f"{c}-001", "ja": "題"}, {"id": f"{c}-002", "ja": "本文。"}])
    book = {"title": "T", "order": ["ch01", "appa"], "labels": {"appa": "付録A"}, **config}
    (tmp_path / "data/book.json").write_text(json.dumps(book), encoding="utf-8")
    r = run("build_site.py", tmp_path, "site")
    if r.returncode:
        return r, None, None
    return (r, (tmp_path / "site/index.html").read_text(encoding="utf-8"),
            (tmp_path / "site/ch01.html").read_text(encoding="utf-8"))


def test_labels_are_shown_only_when_asked(tmp_path):
    _, index, page = build(tmp_path)
    assert "付録A" not in index and "付録A" not in page
    _, index, page = build(tmp_path, labeled=["appa"])
    assert re.search(r'<span class="no"[^>]*>付録A</span><div><a class="t" href="appa.html">', index)
    assert re.search(r'<a href="appa.html"><span class="no"[^>]*>付録A</span>題</a>', page)
    assert '<span class="no">1</span>' in index       # chapters keep their plain number


def test_labeled_page_without_a_label_is_an_error(tmp_path):
    r, _, _ = build(tmp_path, labeled=["ch01"])
    assert r.returncode != 0 and "ch01" in r.stderr
