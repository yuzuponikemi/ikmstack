#!/usr/bin/env python3
"""台本 JSON を「番号|話者|台詞|根拠」の行にする。使い方: python3 number_lines.py script.json > lines.txt"""
import json
import sys

n = 0
for x in json.load(open(sys.argv[1]))["dialogue"]:
    if "section" in x:
        print("##", x["section"])
    else:
        print(f"{n}|{x['speaker']}|{x['line']}|{','.join(x.get('src', []))}")
        n += 1
