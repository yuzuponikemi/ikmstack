#!/usr/bin/env python3
"""できた動画を、学習コースの章のページの先頭に載せる(場面ごとの頭出しのボタンと、最初に見せる絵つき)。chapter.py page から呼ばれる。

  course_page.py <章のフォルダ> <ページ用の mp4>

<章>/page.json: {"page": "../chapters/C05.html", "poster": 秒(任意), "scenes": {"intro": ["ボタンの横の言葉", "本文の見出しの id"], …}}
page は作業フォルダ(book.json のある所)から。scenes は台本の場面と同じ順。もう一度回すと、前の図を置き換える。
ボタンの動きと見た目は、course-build の course.js と course.css(.ch-video)にある。
"""
import html
import json
import os
import re
import subprocess
import sys
from pathlib import Path


def clock(t):
    return f"{int(t // 60)}:{int(t % 60):02d}"


def main(d, mp4):
    P = json.loads((d / "page.json").read_text(encoding="utf8"))
    D = json.loads((d / f"{d.name}.json").read_text(encoding="utf8"))
    page = (d.parents[1] / P["page"]).resolve()
    s = page.read_text(encoding="utf8")
    at = {v["clip"].split("_", 1)[-1]: v["from"] for v in D["visuals"] if v["type"] == "clip3d"}
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(mp4)], capture_output=True, text=True, check=True).stdout)
    bad = []
    if list(at) != list(P["scenes"]):
        bad.append(f"page.json の場面が動画と違う\n動画 {list(at)}\npage {list(P['scenes'])}")
    if abs(dur - D["duration"]) > .5:
        bad.append(f"動画は {dur:.1f}秒、台本は {D['duration']:.1f}秒(書き出しが古い)")
    bad += [f"{page.name} に id=\"{i}\" が無い" for _, i in P["scenes"].values() if f'id="{i}"' not in s]
    s = re.sub(r'\n*<figure id="ch-video".*?</figure>', "", s, flags=re.S)
    if len(re.findall(r"<main[^>]*>", s)) != 1:
        bad.append(f"{page.name} に <main> が1つでない")
    if bad:
        raise SystemExit("\n".join(bad))
    jpg = mp4.with_suffix(".jpg")
    starts = list(at.values())
    shot = P.get("poster", min(dur - 1, starts[min(2, len(starts) - 1)] + 12))   # 省くと、3つ目の場面が始まって12秒後
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(shot), "-i", str(mp4), "-frames:v", "1", "-q:v", "4", str(jpg)], check=True)
    url = lambda f: Path(os.path.relpath(f, page.parent)).as_posix()
    li = "".join(f'<li><button type="button" data-t="{t + (.05 if t else 0):.2f}">{clock(t)}</button> <span>{html.escape(P["scenes"][k][0])} <a href="#{P["scenes"][k][1]}">本文へ</a></span></li>' for k, t in at.items())
    fig = f'''

<figure id="ch-video" class="ch-video">
  <video controls playsinline preload="metadata" poster="{url(jpg)}" src="{url(mp4)}"></video>
  <ol>{li}</ol>
  <figcaption><b>この章の動画({int(dur // 60)}分{int(dur % 60)}秒)。</b>時刻のボタンで、見たい所から始められます。形と大きさは仮です。音声 VOICEVOX:ずんだもん、VOICEVOX:四国めたん。立ち絵 坂本アヒル。</figcaption>
</figure>'''
    s = re.sub(r"<main[^>]*>", lambda m: m[0] + fig, s, count=1)
    with open(page, "w", encoding="utf8", newline="\n") as f:
        f.write(s)
    print(clock(dur), "->", page)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
