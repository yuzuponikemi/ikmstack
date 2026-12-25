#!/usr/bin/env python3
"""図と演出の指定を、書き出しの前に機械で検査する。問題があれば一覧にして終了コード1。

使い方: python3 check_board.py timing.json visuals.json direction.json
"""
import json
import re
import sys
from pathlib import Path

T, V, D = (json.loads(Path(p).read_text()) for p in sys.argv[1:4])
lines, sec_first, pend = [], [], False
for x in T:
    if "section" in x:
        pend = True
        continue
    if pend:
        sec_first.append(len(lines))
        pend = False
    lines.append(x)
ICONS = set(re.findall(r"'(\w+)'", (Path(__file__).resolve().parents[1] / "video/src/types.ts").read_text().split("export type IconName =")[1].split(";")[0]))
FACES = {"Zundamon": {"normal", "smile", "think", "surprise", "smug", "troubled", "shock"},
         "Metan": {"normal", "smile", "point", "surprise", "serious", "troubled"}}
KEYS = {"section": {}, "compare": {"left", "right", "op"}, "cards": {"items"}, "checks": {"rows"}, "flow": {"steps"}, "big": {"text"},
        "graph": {"xLabel", "yLabel", "series"}, "range": {"left", "right"}, "balance": {"notes"},
        "shape": {"shape", "layers"}, "bar": {"parts"}, "matrix": {"xLabel", "yLabel", "items"}, "integral": {"fill", "phases"}}
LIMIT = {"rows": 4, "items": 6, "steps": 4, "series": 3, "notes": 3, "layers": 4, "parts": 4, "phases": 3}
bad = []


def when(ref, where):
    try:
        ln = lines[ref[0]]
        if len(ref) == 1:
            return ln["start"]
        i = ln["line"].index(ref[1])
        return ln["start"] + (ln["end"] - ln["start"]) * i / len(ln["line"])
    except (ValueError, IndexError, TypeError):
        bad.append(f"{where}: 時刻 {ref} が台本に無い")
        return None


def width(s):
    return max(sum(0.58 if ord(c) < 128 else 1 for c in part) for part in s.split("\n"))


starts = [when(v.get("from"), f"図{i}") for i, v in enumerate(V)]
end = lines[-1]["end"]
for i, v in enumerate(V):
    w = f"図{i}({v.get('type')}, {v.get('from')})"
    if v.get("type") not in KEYS:
        bad.append(f"{w}: 知らない type"); continue
    for k in KEYS[v["type"]]:
        if k not in v:
            bad.append(f"{w}: {k} が無い")
    s = starts[i]
    nxt = starts[i + 1] if i + 1 < len(V) else end
    if s is None or nxt is None:
        continue
    if nxt <= s:
        bad.append(f"{w}: 次の図より後に始まる")
    elif nxt - s > 28:
        bad.append(f"{w}: {nxt - s:.0f}秒も同じ図のまま")
    elif nxt - s < {"section": 1.5, "big": 3}.get(v["type"], 5.5):
        bad.append(f"{w}: {nxt - s:.1f}秒しか出ない")
    if v["type"] not in ("section", "big") and not v.get("head") and i > 0:
        bad.append(f"{w}: head が無い")
    if v.get("head") and width(v["head"]) > 20.5:
        bad.append(f"{w}: head が長い(20字まで)")
    parts = [v[k] for k in ("left", "right", "mid") if isinstance(v.get(k), dict)]
    for k, n in LIMIT.items():
        if len(v.get(k, [])) > n:
            bad.append(f"{w}: {k} が {len(v[k])} 個(上限 {n})")
        parts += v.get(k, [])
    firsts = [when(p["at"], w) for p in parts if "at" in p]
    if v["type"] not in ("section", "big") and parts and len(firsts) == len(parts) and None not in firsts and min(firsts) - s > 5:
        bad.append(f"{w}: 見出しだけの時間が {min(firsts) - s:.1f}秒(5秒まで。from を遅らせるか、最初の項目を早める)")
    for p in parts + [{k2: v[k] for k, k2 in (("subAt", "at"),) if k in v}]:
        txt = p.get("text") or p.get("label") or ""
        if txt and width(txt) > 20.5:
            bad.append(f"{w}: 「{txt}」が長い({width(txt):.0f}字)")
        if p.get("sub") and width(p["sub"]) > 16:
            bad.append(f"{w}: sub「{p['sub']}」が長い(1行16字まで)")
        if p.get("icon") and p["icon"] not in ICONS:
            bad.append(f"{w}: 知らない icon {p['icon']}")
        if "at" not in p and p and v["type"] != "compare":
            bad.append(f"{w}: 「{txt}」に at が無い")
        if "at" in p:
            a = when(p["at"], w)
            if a is not None and not (s - 0.01 <= a <= nxt - 0.8):
                bad.append(f"{w}: 「{txt}」が出るのは {a:.1f}秒、図の表示は {s:.1f}〜{nxt:.1f}秒")
    for k in ("headAt", "fill", "textAt"):
        if k in v:
            when(v[k], w)
    if v.get("icon") and v["icon"] not in ICONS:
        bad.append(f"{w}: 知らない icon {v['icon']}")
    if v["type"] == "big" and (width(v.get("text", "")) > 14.5 or width(v.get("sub", "")) > 22):
        bad.append(f"{w}: big の text は14字、sub は1行22字まで")
    if i > 1 and v["type"] == V[i - 1]["type"] == V[i - 2]["type"]:
        bad.append(f"{w}: {v['type']} が3枚続く")
for n in sec_first:
    if not any(v["type"] == "section" and v["from"][0] == n for v in V):
        bad.append(f"節の最初の行 {n} に section が無い")

seen = [d["line"] for d in D]
if seen != list(range(len(lines))):
    bad.append(f"演出の行番号が 0〜{len(lines) - 1} の連番でない(件数 {len(seen)}、欠け {sorted(set(range(len(lines))) - set(seen))[:10]})")
for d in D:
    if d["line"] >= len(lines):
        continue
    who = lines[d["line"]]["speaker"]
    other = "Metan" if who == "Zundamon" else "Zundamon"
    if d.get("face", "normal") not in FACES[who]:
        bad.append(f"行{d['line']}: {who} に {d['face']} は無い")
    if d.get("react", "normal") not in FACES[other]:
        bad.append(f"行{d['line']}: 聞き手 {other} に {d['react']} は無い")
    if d.get("se") not in (None, "jump", "shock"):
        bad.append(f"行{d['line']}: 知らない se")
    if d.get("telop"):
        when(d["telop"]["at"], f"行{d['line']}の telop")
        if width(d["telop"]["text"]) > 8:
            bad.append(f"行{d['line']}: telop が長い「{d['telop']['text']}」")
last = {}
for d in D:
    if d["line"] >= len(lines):
        continue
    for k in ("telop", "se"):
        if d.get(k):
            t = lines[d["line"]]["start"]
            if k in last and t - last[k] < 40:
                bad.append(f"行{d['line']}: 前の {k} から {t - last[k]:.0f}秒(40秒以上あける)")
            last[k] = t
normal = sum(d.get("face", "normal") == "normal" for d in D) / max(1, len(D))
shock = sum(d.get("face") == "shock" for d in D)
if normal < 0.3:
    bad.append(f"normal の表情が {normal:.0%}(3割以上)")
if shock > 5:
    bad.append(f"shock が {shock} 回(5回まで)")
if sum(bool(d.get("zoom")) for d in D) > 6:
    bad.append("zoom が7回以上")
if sum(bool(d.get("react")) for d in D) > 0.3 * len(D):
    bad.append("react が多い(全体の3割まで)")
mins = end / 60
cnt = lambda k: sum(bool(d.get(k)) for d in D)
print(f"{len(V)}図({end / max(1, len(V)):.0f}秒に1枚) / {len(D)}行 / telop {cnt('telop')} zoom {cnt('zoom')} se {cnt('se')} react {cnt('react')} / {mins:.1f}分")
print("種類:", {t: sum(v.get('type') == t for v in V) for t in KEYS})
print("\n".join(bad) if bad else "問題なし")
sys.exit(bool(bad))
