#!/usr/bin/env python3
"""台本に行を足した・直した後、図と演出の行番号を新しい台本に合わせる。

使い方: python3 shift_lines.py 前の台本.json 新しい台本.json visuals.json direction.json
前の台本の行が、順番を保ったまま新しい台本に残っていることが前提(文が変わった行は、同じ位置の行とみなす)。
足した行の演出は normal で埋める。足した行に掛かる図は、図の担当が作る。元のファイルは .bak に残す。
"""
import difflib
import json
import shutil
import sys
from pathlib import Path

old, new = ([x for x in json.loads(Path(p).read_text())["dialogue"] if "section" not in x] for p in sys.argv[1:3])
vis, dire = Path(sys.argv[3]), Path(sys.argv[4])
a, b = [x["line"] for x in old], [x["line"] for x in new]
to, changed = {}, []
for op, i0, i1, j0, j1 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
    if op == "equal":
        to.update(zip(range(i0, i1), range(j0, j1)))
    elif op == "replace" and i1 - i0 <= j1 - j0:
        to.update(zip(range(i0, i1), range(j0, j1)))
        changed += [(i0 + k, j0 + k) for k in range(i1 - i0)]
gone = sorted(set(range(len(a))) - set(to))


def move(x):
    if isinstance(x, dict):
        return {k: ([to[v[0]], *v[1:]] if (k in ("at", "from", "fill") or k.endswith("At")) and isinstance(v, list) and v and v[0] in to else move(v)) for k, v in x.items()}
    return [move(y) for y in x] if isinstance(x, list) else x


for p in (vis, dire):
    shutil.copy(p, p.with_suffix(p.suffix + ".bak"))
vis.write_text(json.dumps(move(json.loads(vis.read_text())), ensure_ascii=False, indent=1))
D = {to[d["line"]]: {**move(d), "line": to[d["line"]]} for d in json.loads(dire.read_text()) if d["line"] in to}
dire.write_text(json.dumps([D.get(i, {"line": i, "face": "normal"}) for i in range(len(b))], ensure_ascii=False, indent=1))
added = sorted(set(range(len(b))) - set(to.values()))
print(f"{len(a)} → {len(b)} 行。足した行: {added}")
print("文が変わった行(前, 新):", changed, "/ 無くなった行:", gone)
