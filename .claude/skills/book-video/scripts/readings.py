#!/usr/bin/env python3
"""台本の各行を VOICEVOX がどう読むかを仮名で書き出す(合成前の読みの検査用)。

使い方: python3 readings.py script.json out.tsv [--readings readings.json] [--engine URL]
出力: 行番号(節の見出しは数えない) <TAB> 話者 <TAB> 台詞 <TAB> 仮名
行に "yomi" があれば、合成と同じくそれを読ませる。
"""
import argparse
import json
from pathlib import Path

import synth

ap = argparse.ArgumentParser()
ap.add_argument("script")
ap.add_argument("out")
ap.add_argument("--readings")
ap.add_argument("--engine", default=synth.ENGINE)
a = ap.parse_args()
synth.ENGINE = a.engine
synth.load_readings(a.readings)
rows = []
talk = [x for x in json.loads(Path(a.script).read_text())["dialogue"] if "section" not in x]
for i, it in enumerate(talk):
    q = json.loads(synth._req("POST", "/audio_query", {"text": synth.spoken(it), "speaker": 2}))
    kana = " ".join("".join(m["text"] for m in p["moras"]) + ("、" if p.get("pause_mora") else "")
                    for p in q["accent_phrases"])
    rows.append(f"{i}\t{it['speaker']}\t{it['line']}\t{kana}")
Path(a.out).write_text("\n".join(rows) + "\n")
print(len(rows), "行")
