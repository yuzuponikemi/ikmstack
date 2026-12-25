#!/usr/bin/env python3
"""台本の形式を機械で検査する。問題があれば一覧にして終了コード1。

使い方: python3 check_script.py script.json units.txt [--chars 6500-7500] [--allow Google,API,CI,OS,CPU,...]
行番号は節の見出しを数えない(lines.txt と同じ)。
"""
import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("script"); ap.add_argument("units")
ap.add_argument("--chars", default="6500-7500")
ap.add_argument("--allow", default="Google,API,CI,OS,CPU,C")
a = ap.parse_args()
lo, hi = map(int, a.chars.split("-"))
allow = set(a.allow.split(","))
D = json.loads(Path(a.script).read_text())["dialogue"]
L = [x for x in D if "section" not in x]
ids = set(re.findall(r"^\[([^\]]+)\]", Path(a.units).read_text(), re.M))
bad = []
n = sum(len(x["line"]) for x in L)
if not lo <= n <= hi:
    bad.append(f"合計 {n}字(範囲 {lo}〜{hi})")
elif n > hi - 200:
    print(f"注意: {n}字。照合で数行足されることがあるので、{hi - 200}字までが安全")
run = 0
for i, x in enumerate(L):
    s = x["line"]
    w = f"{i}行「{s[:18]}」"
    if x["speaker"] not in ("Zundamon", "Metan"):
        bad.append(f"{w}: 話者 {x['speaker']}")
    if len(s) > 60:
        bad.append(f"{w}: {len(s)}字(60字まで)")
    if re.search(r"[()（）「」『』\[\]【】/／:：※→●■*#]|https?", s):
        bad.append(f"{w}: 括弧・記号がある")
    for e in re.findall(r"[A-Za-z][A-Za-z+#.\-]*", s):
        if e not in allow:
            bad.append(f"{w}: 英字「{e}」(カタカナにするか、章のフォルダの spoken_add.json に読みを足す)")
    if re.search(r"なのだわ|のだわ|なのよなのだ", s):
        bad.append(f"{w}: 口調が混ざっている")
    if x["speaker"] == "Zundamon" and re.search(r"(わよ|わね|かしら|のよ)[。、？！]?$", s) or x["speaker"] == "Metan" and re.search(r"のだ[。、？！]?$", s):
        bad.append(f"{w}: 相手の口調になっている")
    for u in x.get("src", []):
        if u not in ids:
            bad.append(f"{w}: 単元 {u} が無い")
    run = run + 1 if x["speaker"] == "Metan" else 0
    if run == 3:
        bad.append(f"{w}: めたんが3行続く")
short = [x["line"] for x in L if len(x["line"]) <= 10]
if not 0.1 <= len(short) / len(L) <= 0.3:
    bad.append(f"10字以下の行が {len(short) / len(L):.0%}(10〜30%)")
for s, c in Counter(x["line"] for x in L).items():
    if c > (2 if len(s) <= 10 else 1):
        bad.append(f"同じ文「{s}」が{c}回")
if not any(x.get("src") for x in L):
    bad.append("src が1つも無い")
secs = [x["section"] for x in D if "section" in x]
print(f"{len(L)}行 {n}字 / 10字以下 {len(short) / len(L):.0%} / src つき {sum(bool(x.get('src')) for x in L)}行 / 使った単元 {len({u for x in L for u in x.get('src', [])})}/{len(ids)} / 節 {secs}")
print("\n".join(bad) if bad else "問題なし")
sys.exit(bool(bad))
