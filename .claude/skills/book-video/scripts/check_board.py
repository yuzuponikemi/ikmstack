#!/usr/bin/env python3
"""図と演出の指定を、書き出しの前に機械で検査する。問題があれば一覧にして終了コード1。

使い方: python3 check_board.py timing.json visuals.json direction.json
"""
import json
import re
import struct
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
        "shape": {"shape", "layers"}, "bar": {"parts"}, "matrix": {"xLabel", "yLabel", "items"}, "integral": {"fill", "phases"}, "figure": {"fig", "credit"},
        "array": {"names", "phases"}, "wave": {"rows"}, "timeline": {"items"}, "sim": {"sim", "stages", "credit"}, "tweezer3d": {"stages"}, "plot": {"sim", "stages", "credit"}, "layers3d": {"stages"}, "cavity": {"stages"}, "clip3d": {"clip", "cues"}, "error": {"min", "max", "value", "err", "valueAt", "errAt"}}
LIMIT = {"rows": 4, "items": 6, "steps": 4, "series": 3, "notes": 3, "layers": 4, "parts": 4, "phases": 3, "marks": 5, "views": 4, "stages": 5, "labels": 10}
SHOWS = {"layers3d": {"stack", "focus", "all", "gradient", "select", "shelve"}, "cavity": {"rough", "filter", "single", "ring"}}
ALL3D = all(v.get("type") == "clip3d" for v in V)   # 全編3D(コースの章): 1場面の中でカメラと物が動き続けるので長くてよく、板書の代わりに表情で変化をつける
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


FIGS = Path(sys.argv[2]).resolve().parent / "figs"


def check_figure(v, w, s, nxt):
    """原図: 場所が 0〜1 に収まるか、囲みがその時の範囲に入っているか、小さすぎて読めない時間が長くないか。"""
    f = FIGS / f"{v.get('fig')}.png"
    if not f.exists():
        bad.append(f"{w}: 原図 {f} が無い"); return
    iw, ih = struct.unpack(">II", f.read_bytes()[16:24])
    stops = [(v.get("crop") or [0, 0, 1, 1], s)] + [(x.get("crop"), when(x.get("at"), w)) for x in v.get("views", [])]
    boxes = [("crop", c) for c, _ in stops] + [("box", x.get("box")) for x in v.get("marks", []) + v.get("labels", [])]
    ok = True
    for k, b in boxes:
        if not (isinstance(b, list) and len(b) == 4 and all(isinstance(q, (int, float)) for q in b) and min(b) >= 0 and b[2] > 0 and b[3] > 0
                and b[0] + b[2] <= 1.001 and b[1] + b[3] <= 1.001):
            bad.append(f"{w}: {k} {b} は [x, y, 幅, 高さ](0〜1、右下が1を超えない)で書く"); ok = False
    if not ok or any(t is None for _, t in stops):
        return
    if [t for _, t in stops] != sorted(t for _, t in stops):
        bad.append(f"{w}: views の時刻が前後している")
    fonts = json.loads((FIGS / "fonts.json").read_text()) if (FIGS / "fonts.json").exists() else {}
    font = fonts.get(v["fig"], 29)     # 原図の中の字の大きさ(画素)。分からなければ、300dpi の論文の図でよくある値
    small = 0
    for i, (c, t0) in enumerate(stops):
        t1 = stops[i + 1][1] if i + 1 < len(stops) else nxt
        if t1 - t0 < 2.5:
            bad.append(f"{w}: 範囲 {c} が {t1 - t0:.1f}秒しか出ない(2.5秒以上)")
        if min(900 / (c[2] * iw), 468 / (c[3] * ih)) * font < 17:
            small += t1 - t0
    if small > 7:
        bad.append(f"{w}: 縮んで字が読めない範囲が {small:.0f}秒続く(全体を見せるのは7秒まで。crop か views で1つの小図に寄る)")
    for m in v.get("labels", []):
        x, y, bw, bh = m["box"][0] + m["box"][2] / 2, m["box"][1] + m["box"][3] / 2, m["box"][2] * iw, m["box"][3] * ih
        if m.get("rot"):
            bw, bh = bh, bw
        rows = m["text"].split("\n")
        for c, _ in stops:
            if c[0] <= x <= c[0] + c[2] and c[1] <= y <= c[1] + c[3]:
                k = min(900 / (c[2] * iw), 468 / (c[3] * ih))
                px = min(32, bw * k / max(1, width(m["text"])), bh * k / len(rows) / 1.1)
                if px < 19 and k * font >= 17:
                    bad.append(f"{w}: 日本語の札「{m['text']}」が小さい({px:.0f}px。19px 以上になるよう、box を余白へ広げるか、crop を狭める)")
                break
    for m in v.get("marks", []):
        t = when(m.get("at"), w)
        if t is None:
            continue
        c = [c for c, t0 in stops if t0 <= t + 0.01][-1:] or [stops[0][0]]
        x, y = m["box"][0] + m["box"][2] / 2, m["box"][1] + m["box"][3] / 2
        if not (c[0][0] <= x <= c[0][0] + c[0][2] and c[0][1] <= y <= c[0][1] + c[0][3]):
            bad.append(f"{w}: 囲み「{m.get('text', '')}」が、そのとき見えている範囲の外にある")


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
    elif nxt - s > (75 if ALL3D else 60 if v["type"] == "clip3d" else 28):
        bad.append(f"{w}: {nxt - s:.0f}秒も同じ図のまま")
    elif nxt - s < {"section": 1.5, "big": 3}.get(v["type"], 5.5):
        bad.append(f"{w}: {nxt - s:.1f}秒しか出ない")
    if v["type"] not in ("section", "big", "clip3d") and not v.get("head") and i > 0:
        bad.append(f"{w}: head が無い")
    if v["type"] == "figure":
        check_figure(v, w, s, nxt)
    if v["type"] == "clip3d":
        if not re.fullmatch(r"[a-z][a-z0-9_]*", v.get("clip", "")) or sum(x.get("clip") == v.get("clip") for x in V) > 1:
            bad.append(f"{w}: clip「{v.get('clip')}」は、章の中で重ならない英小文字の名前にする")
    for k, r in (v.get("cues") or {}).items():
        a = when(r, w)
        if a is not None and not (s - 0.01 <= a <= nxt):
            bad.append(f"{w}: 合図 {k} が {a:.1f}秒、場面は {s:.1f}〜{nxt:.1f}秒")
    for st in v.get("stages", []) if v["type"] in SHOWS else []:
        if st.get("show") not in SHOWS[v["type"]]:
            bad.append(f"{w}: 知らない show {st.get('show')}")
        if v["type"] == "layers3d" and st.get("show") in ("focus", "select", "shelve") and st.get("plane") not in (1, 2, 3):
            bad.append(f"{w}: show {st['show']} には plane(1〜3、下から)が要る")
    if v["type"] in ("sim", "plot"):
        f = FIGS.parent / "sims" / f"{v.get('sim')}.json"
        if v["type"] == "plot" and f.exists():
            known = set(json.loads(f.read_text()).get("series", {}))
            for n in {n for st in v.get("stages", []) for n in st.get("show", [])} - known:
                bad.append(f"{w}: グラフに series「{n}」が無い(あるのは {sorted(known)})")
        if not (FIGS.parent / "sims" / f"{v.get('sim')}.json").exists():
            bad.append(f"{w}: 模型の記録 sims/{v.get('sim')}.json が無い")
        if "模型" not in v.get("credit", ""):
            bad.append(f"{w}: credit に、模型であること(論文の測定ではないこと)を書く")
    if v.get("head") and width(v["head"]) > 20.5:
        bad.append(f"{w}: head が長い(20字まで)")
    parts = [v[k] for k in ("left", "right", "mid", "ref") if isinstance(v.get(k), dict)]
    for k, n in LIMIT.items():
        if len(v.get(k, [])) > n:
            bad.append(f"{w}: {k} が {len(v[k])} 個(上限 {n})")
        parts += v.get(k, []) if k not in ("views", "labels") else []
    firsts = [when(p["at"], w) for p in parts if "at" in p]
    if "valueAt" in v:
        firsts, parts = [when(v["valueAt"], w), *firsts], [{"at": v["valueAt"]}, *parts]
    if v["type"] not in ("section", "big", "figure") and parts and len(firsts) == len(parts) and None not in firsts and min(firsts) - s > 5:
        bad.append(f"{w}: 見出しだけの時間が {min(firsts) - s:.1f}秒(5秒まで。from を遅らせるか、最初の項目を早める)")
    for p in parts + [{k2: v[k] for k, k2 in (("subAt", "at"),) if k in v}]:
        txt = p.get("text") or p.get("label") or ""
        if txt and width(txt) > 20.5:
            bad.append(f"{w}: 「{txt}」が長い({width(txt):.0f}字)")
        if p.get("sub") and width(p["sub"]) > 16:
            bad.append(f"{w}: sub「{p['sub']}」が長い(1行16字まで)")
        if p.get("icon") and p["icon"] not in ICONS:
            bad.append(f"{w}: 知らない icon {p['icon']}")
        if v["type"] == "figure" and txt and width(txt) > 14.5:
            bad.append(f"{w}: 札「{txt}」が長い(1行14字まで)")
        if "at" not in p and p and v["type"] != "compare":
            bad.append(f"{w}: 「{txt}」に at が無い")
        if "at" in p:
            a = when(p["at"], w)
            if a is not None and not (s - 0.01 <= a <= nxt - 0.8):
                bad.append(f"{w}: 「{txt}」が出るのは {a:.1f}秒、図の表示は {s:.1f}〜{nxt:.1f}秒")
    for k in ("headAt", "fill", "textAt", "valueAt", "errAt"):
        if k in v:
            when(v[k], w)
    if v.get("icon") and v["icon"] not in ICONS:
        bad.append(f"{w}: 知らない icon {v['icon']}")
    if v["type"] == "big" and (width(v.get("text", "")) > 14.5 or width(v.get("sub", "")) > 22):
        bad.append(f"{w}: big の text は14字、sub は1行22字まで")
    if i > 1 and v["type"] not in ("figure", "clip3d") and v["type"] == V[i - 1]["type"] == V[i - 2]["type"]:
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
if normal < 0.3 and not ALL3D:
    bad.append(f"normal の表情が {normal:.0%}(3割以上)")
if shock > 5:
    bad.append(f"shock が {shock} 回(5回まで)")
if sum(bool(d.get("zoom")) for d in D) > 6:
    bad.append("zoom が7回以上")
if sum(bool(d.get("react")) for d in D) > 0.3 * len(D):
    bad.append("react が多い(全体の3割まで)")
mins = end / 60
cnt = lambda k: sum(bool(d.get(k)) for d in D)
clips = [(starts[i + 1] if i + 1 < len(V) else end) - starts[i] for i, v in enumerate(V) if v.get("type") == "clip3d" and None not in starts]
if clips:
    print(f"3Dの場面 {len(clips)}つ、合計 {sum(clips):.0f}秒(全体の {sum(clips) / end:.0%})")
print(f"{len(V)}図({end / max(1, len(V)):.0f}秒に1枚) / {len(D)}行 / telop {cnt('telop')} zoom {cnt('zoom')} se {cnt('se')} react {cnt('react')} / {mins:.1f}分")
print("種類:", {t: sum(v.get('type') == t for v in V) for t in KEYS})
print("\n".join(bad) if bad else "問題なし")
sys.exit(bool(bad))
