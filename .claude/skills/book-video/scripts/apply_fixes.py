#!/usr/bin/env python3
"""照合・点検の指摘(JSON Lines)を当てる。元のファイルは .bak に残す。

  python3 apply_fixes.py script  script.json  check_script.jsonl
      {"line": 番号, "old": "元の台詞", "fix": "直した台詞", "src"?: [...]}                         置き換え
      {"after": 番号, "add": [{"speaker": "...", "line": "...", "src": [...]}]}     その行の後に足す
  python3 apply_fixes.py yomi    script.json  check_readings.jsonl
      {"line": 番号, "old": "元の台詞", "yomi": "読ませる文"}                        字幕はそのままで読みだけ直す
  python3 apply_fixes.py visuals visuals.json check_visuals.jsonl
      {"fig": 番号, "fix": {図の全体}} / {"fig": 番号, "delete": true} / {"after": 番号, "add": [{図}, ...]}
番号は当てる前のファイルのもの(まとめて当てるので、途中でずれない)。
"""
import json
import shutil
import sys
from pathlib import Path

mode, target, fixes = sys.argv[1], Path(sys.argv[2]), [json.loads(x) for x in Path(sys.argv[3]).read_text().splitlines() if x.strip()]
doc = json.loads(target.read_text())
n = 0
if mode == "visuals":
    new = {f["fig"]: [] if f.get("delete") else [f["fix"]] for f in fixes if "fig" in f and (f.get("delete") or f.get("fix"))}
    added = {}
    for f in fixes:
        if f.get("add"):
            added.setdefault(f["after"], []).extend(f["add"])
    n = len(new) + sum("add" in f for f in fixes)
    doc = added.get(-1, []) + [y for i, x in enumerate(doc) for y in new.get(i, [x]) + added.get(i, [])]
else:
    D = doc["dialogue"]
    pos = [i for i, x in enumerate(D) if "section" not in x]
    key = "fix" if mode == "script" else "yomi"
    for f in fixes:
        if f.get(key):
            x = D[pos[f["line"]]]
            if x["line"] != f["old"]:
                raise SystemExit(f"{f['line']}行の台詞が old と違う:\n  今: {x['line']}\n  old: {f['old']}")
            x["line" if mode == "script" else "yomi"] = f[key]
            if mode == "script":
                x["src"] = f.get("src", x.get("src", []))
                x.pop("yomi", None)   # 台詞が変わったら、前の読みは無効
            n += 1
    if mode == "script":
        for f in sorted((f for f in fixes if f.get("add")), key=lambda f: -f["after"]):
            D[pos[f["after"]] + 1:pos[f["after"]] + 1] = f["add"]
            n += 1
shutil.copy(target, target.with_suffix(target.suffix + ".bak"))
target.write_text(json.dumps(doc, ensure_ascii=False, indent=1))
print(f"{n}/{len(fixes)} 件を当てた: {target}")
