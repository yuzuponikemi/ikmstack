#!/usr/bin/env python3
"""全編を3Dの場面で作る動画(学習コースの章など)の、台本と合図の変換。chapter.py の script と board から呼ばれる。

  scenes.py script <章のフォルダ>   script.txt → script.json, scenes.json
  scenes.py cues   <章のフォルダ>   cues.py + scenes.json → visuals.json, direction.json

script.txt: 1行目「# 第5章 題」、場面の頭に「## 英小文字の名前」、台詞は「Z|台詞|単元,単元」(ずんだもん)か「M|…|…」(めたん)。
yomi.json(任意): [["書いた語", "読み"], …]。単純な文字の置き換えなので、短い語は別の語を壊す(「印」→「矢印」)。
cues.py: C = {場面: {合図の名前: [行番号] か [行番号, "その行の中の言葉"]}}、FACE = {行番号: 表情}、SE = {行番号: 効果音}。
場面の名前は <章>_<場面> になる(3Dのフォルダの ch/<章>.js の SHOTS と同じ名前)。
"""
import json
import re
import runpy
import sys
from pathlib import Path

WHO = {"Z": "Zundamon", "M": "Metan"}


def dump(path, x):
    path.write_text(json.dumps(x, ensure_ascii=False, indent=1), encoding="utf8")


def script(d):
    yomi = json.loads((d / "yomi.json").read_text(encoding="utf8")) if (d / "yomi.json").exists() else []
    out, scenes, title, bad = [], [], "", []
    for n, s in enumerate((d / "script.txt").read_text(encoding="utf8").splitlines(), 1):
        if not s.strip():
            continue
        if s.startswith("## "):
            scenes.append([s[3:].strip(), len(out)])
            if not re.fullmatch(r"[a-z][a-z0-9]*", scenes[-1][0]):
                bad.append(f"script.txt {n}行目: 場面の名前は英小文字と数字だけ「{scenes[-1][0]}」")
            continue
        if s.startswith("# "):
            title = s[2:].strip()
            continue
        who, _, rest = s.partition("|")
        if who not in WHO or not rest:
            bad.append(f"script.txt {n}行目: 「Z|台詞|単元」の形でない「{s[:20]}」")
            continue
        line, *src = rest.split("|")
        x = {"speaker": WHO[who], "line": line, "src": [u.strip() for u in src[0].split(",") if u.strip()] if src else []}
        said = line
        for a, b in yomi:
            said = said.replace(a, b)
        if said != line:
            x["yomi"] = said
        out.append(x)
    if not title:
        bad.append("script.txt の1行目に「# 第5章 題」が無い")
    if not scenes or scenes[0][1] != 0:
        bad.append("最初の台詞の前に「## 場面の名前」が無い")
    ends = [a for _, a in scenes[1:]] + [len(out)]
    bad += [f"場面 {n} に台詞が無い" for (n, a), b in zip(scenes, ends) if a == b]
    names = [n for n, _ in scenes]
    bad += [f"場面の名前が重なる: {n}" for n in sorted({n for n in names if names.count(n) > 1})]
    if bad:
        raise SystemExit("\n".join(bad))
    dump(d / "script.json", {"title": title, "dialogue": out})
    dump(d / "scenes.json", scenes)
    print(title, " ".join(f"{n}({b - a}行)" for (n, a), b in zip(scenes, ends)))


def cues(d):
    scenes = json.loads((d / "scenes.json").read_text(encoding="utf8"))
    lines = json.loads((d / "script.json").read_text(encoding="utf8"))["dialogue"]
    m = runpy.run_path(str(d / "cues.py"))
    C, face, se = m["C"], m.get("FACE", {}), m.get("SE", {})
    names = [n for n, _ in scenes]
    if names != list(C):
        raise SystemExit(f"cues.py の場面が台本と違う\n台本 {names}\ncues {list(C)}")
    bad = [f"cues.py: 行 {i} は無い" for i in {*face, *se} if not 0 <= i < len(lines)]
    for (n, a), b in zip(scenes, [x for _, x in scenes[1:]] + [len(lines)]):
        for k, c in C[n].items():
            if not a <= c[0] < b:
                bad.append(f"cues.py: {n} の {k} は {c[0]}行(この場面は {a}〜{b - 1}行)")
            elif len(c) > 1 and c[1] not in lines[c[0]]["line"]:
                bad.append(f"cues.py: {n} の {k}「{c[1]}」が {c[0]}行に無い: {lines[c[0]]['line']}")
    if bad:
        raise SystemExit("\n".join(bad))
    ch = d.resolve().name
    dump(d / "visuals.json", [{"type": "clip3d", "from": [a], "clip": f"{ch}_{n}", "cues": C[n]} for n, a in scenes])
    dump(d / "direction.json", [{"line": i, "face": face.get(i, "normal"), **({"se": se[i]} if i in se else {})} for i in range(len(lines))])


if __name__ == "__main__":
    {"script": script, "cues": cues}[sys.argv[1]](Path(sys.argv[2]))
