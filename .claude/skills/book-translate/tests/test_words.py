"""Term and symbol marking in words.py: which explanation a word opens."""
import json
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import words  # noqa: E402

W = [
    {"k": "tweezer", "f": ["ピンセット"], "t": "t", "en": "e", "ex": "x"},
    {"k": "array", "f": ["ピンセットアレイ"], "t": "t", "en": "e", "ex": "x"},
    {"k": "pa", "f": ["PA"], "t": "t", "en": "e", "ex": "x"},
    {"k": "t2s", "m": ["T_2^*"], "t": "t", "en": "e", "ex": "x"},
    {"k": "t2", "m": ["T_2"], "t": "t", "en": "e", "ex": "x"},
    {"k": "yb", "m": ["=^171Yb"], "t": "t", "en": "e", "ex": "x"},
]


@pytest.fixture
def w(tmp_path):
    p = tmp_path / "ch01.words.json"
    p.write_text(json.dumps({"words": W, "eqs": {}, "panels": {}}, ensure_ascii=False), encoding="utf-8")
    return words.Words(str(p), [], {})


def keys(h):
    return re.findall(r'data-w="(\w+)"', h)


def test_longer_form_wins_and_repeats_are_not_marked(w):
    assert keys(w.text("ピンセットアレイとピンセット、ピンセット", set())) == ["array", "tweezer"]


def test_ascii_form_needs_a_word_boundary(w):
    assert keys(w.text("SPAM と PA 共鳴", set())) == ["pa"]


def test_links_are_left_alone(w):
    assert keys(w.text('<a href="#x">PA</a>', set())) == []


@pytest.mark.parametrize("tex,want", [
    (r"$T_2^*$", ["t2s"]), (r"$T_2 = 3\,\mathrm{s}$", ["t2"]),
    (r"${}^{171}\mathrm{Yb}$", ["yb"]), (r"${}^{171}\mathrm{Yb}{}^{174}\mathrm{Yb}$", []),
])
def test_symbols(w, tex, want):
    assert keys(w.math(tex, "<math></math>", set())) == want


def test_a_table_cell_is_not_a_jump_target(tmp_path):
    p = tmp_path / "ch01.words.json"
    p.write_text(json.dumps({"words": [dict(W[0], at="001")], "eqs": {}, "panels": {}}, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(SystemExit, match="table cell"):
        words.Words(str(p), [{"id": "ch01-001", "kind": "cell", "text": "x"}], {})


def test_subscripts_in_explanations():
    assert words.e("f_c と iΩ_ZX") == "f<sub>c</sub> と iΩ<sub>ZX</sub>"
    assert words.e("snake_case") == "snake_case"
