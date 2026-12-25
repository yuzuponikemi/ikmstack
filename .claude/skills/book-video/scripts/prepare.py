#!/usr/bin/env python3
"""timing.json と mp3 から Remotion の入力(props.json と public/)を作る。

使い方: python3 prepare.py timing.json audio.mp3 props.json --video <W>/video --title T --book B [--until 秒]
--until を過ぎて始まる行は入れない。立ち絵は public/chars/manifest.json があれば使う。
"""
import argparse
import json
import shutil
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("timing"); ap.add_argument("audio"); ap.add_argument("out")
ap.add_argument("--video", required=True, help="Remotion プロジェクト(作業フォルダの video/)")
ap.add_argument("--title", required=True); ap.add_argument("--book", required=True)
ap.add_argument("--visuals", help="板書の図の指定(JSON)。時刻は [行番号, \"その行の中の言葉\"] で書く")
ap.add_argument("--direction", help="行ごとの表情・効果音・テロップ・ズームの指定(JSON)")
ap.add_argument("--until", type=float, default=float("inf"))
a = ap.parse_args()

lines, sections, pending = [], [], None
for x in json.loads(Path(a.timing).read_text()):
    if "section" in x:
        pending = x["section"]
        continue
    if pending:
        sections.append({"name": pending, "start": x["start"]})
        pending = None
    if x["start"] < a.until:
        lines.append({**x, "section": len(sections) - 1})


def when(ref):
    """[行番号, 言葉] を秒にする。言葉の時刻は、行の中の文字の位置から比例で見積もる。"""
    ln = lines[ref[0]]
    if len(ref) == 1:
        return ln["start"]
    if ref[1] not in ln["line"]:
        raise SystemExit(f"{ref[0]}行目に「{ref[1]}」が無い: {ln['line']}")
    return round(ln["start"] + (ln["end"] - ln["start"]) * ln["line"].index(ref[1]) / len(ln["line"]), 3)


def resolve(x):
    if isinstance(x, list):
        return [resolve(y) for y in x]
    if isinstance(x, dict):
        return {k: when(v) if k in ("at", "from", "headAt", "subAt", "textAt", "fill") else resolve(v) for k, v in x.items()}
    return x


def usable(v):
    return v["from"][0] < len(lines)


visuals = [resolve(v) for v in json.loads(Path(a.visuals).read_text()) if usable(v)] if a.visuals else []
if a.direction:
    for d in json.loads(Path(a.direction).read_text()):
        if d["line"] < len(lines):
            lines[d["line"]].update(resolve({k: v for k, v in d.items() if k != "line"}))

# 効果音: 行の指定 + 図の動きから自動(○✕は印の音、ほかはポップ、節の見出しはチャイム)
sounds = [{"name": x["se"], "at": x["start"]} for x in lines if x.get("se")]
for v in visuals:
    if v["type"] == "section":
        sounds.append({"name": "section", "at": v["from"]})
    for y in v.get("rows", []):
        sounds.append({"name": {"o": "ok", "x": "ng"}.get(y["mark"], "pop"), "at": y["at"]})
    for y in v.get("items", []) + v.get("steps", []) + v.get("layers", []) + v.get("parts", []) + v.get("notes", []) + v.get("phases", []) + [s for s in (v.get("left"), v.get("right")) if s]:
        sounds.append({"name": "pop", "at": y.get("at", v["from"])})
sounds.sort(key=lambda s: s["at"])
sounds = [s for i, s in enumerate(sounds) if i == 0 or s["at"] - sounds[i - 1]["at"] > 0.2]  # 重なりを間引く
pub = Path(a.video) / "public"
pub.mkdir(exist_ok=True)
audio = Path(a.out).stem + ".mp3"  # 章ごとに別名にして、並行して書き出せるようにする
shutil.copy(a.audio, pub / audio)
man = pub / "chars" / "manifest.json"
props = {"title": a.title, "book": a.book, "audio": audio, "duration": lines[-1]["end"] + 0.6,
         "sections": sections, "visuals": visuals, "sounds": sounds, "bgm": (pub / "sounds" / "bgm.wav").exists(), "lines": lines, "charas": json.loads(man.read_text()) if man.exists() else {}}
Path(a.out).write_text(json.dumps(props, ensure_ascii=False))
print(len(lines), "行", round(props["duration"], 1), "秒", len(sections), "節", len(visuals), "図", "立ち絵あり" if props["charas"] else "仮の絵")
