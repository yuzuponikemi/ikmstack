#!/usr/bin/env python3
"""3Dの場面の静止画で、2人と字幕の帯が入る所に明るい物が無いかを調べる(静止画には2人と字幕が写らない)。

  check_corners.py <章>/clips_check                                          場面ごとに、明るい所のあるコマを出す
  check_corners.py <章>/clips_check --over 動画.mp4 --out o.jpg tour:3 heat:12   できた動画の2人と字幕を、静止画に重ねて見る(12枚まで)

L = 左下(めたん)、R = 右下(ずんだもん)、B = 字幕の帯。数字は、コマの番号、画素の数、その枠の中の x の範囲、y の範囲。
床や机の端のように、隠れてよい物も出る。隠れて困る物(字、柱、指している相手)かどうかは目で見る。
"""
import argparse
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

BOX = {"L": (0, 625, 310, 810), "R": (1610, 635, 1920, 810), "B": (0, 812, 1920, 1080)}


def look(f):
    a, r = Image.open(f).convert("RGB"), {}
    for k, b in BOX.items():
        m = np.asarray(a.crop(b)).max(2) > 95
        if m.sum() > 60:
            ys, xs = np.nonzero(m)
            r[k] = (int(m.sum()), f"x{xs.min()}-{xs.max()}", f"y{ys.min()}-{ys.max()}")
    return r


ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("folder", type=Path)
ap.add_argument("shots", nargs="*", help="場面:コマの番号")
ap.add_argument("--over", help="2人と字幕を写し取る、できた動画")
ap.add_argument("--at", default="90", help="--over の動画の何秒から写すか(字幕が2行出ている所)")
ap.add_argument("--out", default="people.jpg")
a = ap.parse_args()
if a.over:
    with tempfile.TemporaryDirectory() as t:
        f = Path(t) / "p.png"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", a.at, "-i", a.over, "-frames:v", "1", "-vf", "scale=1920:1080", str(f)], check=True)
        P = Image.open(f).convert("RGB")
    S = []
    for x in a.shots[:12]:
        s, k = x.rsplit(":", 1)
        b = Image.open(a.folder / s / f"{int(k):03d}.jpg").convert("RGB")
        b.paste(P.crop((0, 810, 1920, 1080)), (0, 810))
        for c in ((0, 600, 330, 810), (1600, 600, 1920, 810)):
            b.paste(Image.blend(b.crop(c), P.crop(c), .6), c[:2])
        S.append(b.resize((800, 450)))
    W = Image.new("RGB", (2400, 450 * -(-len(S) // 3)))
    for i, b in enumerate(S):
        W.paste(b, (i % 3 * 800, i // 3 * 450))
    W.save(a.out)
    print("重ねた絵:", a.out)
else:
    for d in sorted(x for x in a.folder.iterdir() if x.is_dir()):
        with ThreadPoolExecutor(6) as p:
            R = list(p.map(look, sorted(d.glob("*.jpg"))))
        for k in BOX:
            v = [(i, *r[k]) for i, r in enumerate(R) if k in r]
            if v:
                print(f"{d.name} {k}: {len(v)}コマ", *sorted({v[0], v[len(v) // 2], v[-1]}))
