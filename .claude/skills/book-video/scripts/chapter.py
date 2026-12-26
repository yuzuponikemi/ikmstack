#!/usr/bin/env python3
"""本の解説動画の、機械的な工程。作業フォルダ <W>(git 管理外)で回す。

  chapter.py setup                       <W>/video を用意する(npm install、効果音と BGM、立ち絵)
  chapter.py prep   ch09                 訳文から units.txt と glossary.json を作る
  chapter.py script ch09                 台本を検査し、lines.txt と readings.tsv を作る
  chapter.py voice  ch09                 音声と timing.json を作る
  chapter.py board  ch09                 図と演出を検査する
  chapter.py figs   ch09 [--only 3,8|all]  図を静止画にして figs_check/ に出す(下見。省くと原図を使う図だけ)
  chapter.py clips  ch09 [--shots] [--only 場面]  3Dの場面(clip3d)を書き出す。--shots は下見の静止画と名札の検査
  chapter.py build  ch09 [--until 秒]    動画を書き出し、点検用の一覧を作り、deliver へ置く

<W>/book.json の例は assets/book.example.json。章のデータは <W>/chapters/<章>/。
"""
import argparse
import json
import math
import re
import shutil
import subprocess
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("step", choices=["setup", "prep", "script", "voice", "board", "figs", "clips", "build"])
ap.add_argument("chapter", nargs="?")
ap.add_argument("--work", default=".")
ap.add_argument("--until", type=float)
ap.add_argument("--shots", action="store_true", help="clips: 映像でなく、1.2秒おきの静止画を clips_check/ に出す")
ap.add_argument("--only", help="figs: 静止画にする図の番号(例 14,38,59)。all で全部。省くと原図の図だけ。clips: 場面の名前")
a = ap.parse_args()
W = Path(a.work).expanduser().resolve()
B = json.loads((W / "book.json").read_text())
ch = a.chapter
d = W / "chapters" / (ch or "")
READ = d / "readings.json"


def path(key):
    return Path(B[key]).expanduser() if B.get(key) else None


def run(*cmd, **kw):
    r = subprocess.run([str(c) for c in cmd], **kw)
    if r.returncode:
        raise SystemExit(r.returncode)


def jsonl(p):
    return [json.loads(x) for x in Path(p).read_text().splitlines() if x.strip()]


def setup():
    v = W / "video"
    shutil.copytree(HERE.parent / "video", v, dirs_exist_ok=True, ignore=shutil.ignore_patterns("node_modules", "public"))
    if not (v / "node_modules").exists():
        run("npm", "ci", "--no-fund", "--no-audit", cwd=v)
    run("npx", "tsc", "--noEmit", cwd=v)
    if not (v / "public/sounds/bgm.wav").exists():
        run("uv", "run", "-q", "--with", "numpy", "python", HERE / "make_sounds.py", v)
    psd = B.get("psd") or {}
    if psd and not (v / "public/chars/manifest.json").exists():
        run("uv", "run", "-q", "--with", "psd-tools[composite]", "python", "-I", HERE / "export_chars.py", v,
            Path(psd["Zundamon"]).expanduser(), Path(psd["Metan"]).expanduser())
    try:
        urllib.request.urlopen("http://localhost:50021/version", timeout=3)
        engine = "動いている"
    except OSError:
        engine = "止まっている(VOICEVOX を起動する。Mac: open -g -a VOICEVOX)"
    print("立ち絵:", "あり" if (v / "public/chars/manifest.json").exists() else "無し(仮の絵になる)", "/ VOICEVOX:", engine,
          "/ 空き", shutil.disk_usage(W).free // 10**9, "GB")


def append_page(page, mark):
    """補足資料など、別のページを同じ章の材料に足す。ID と図の名前の頭に mark を付ける(s-p001、sfig1)。"""
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        run("uv", "run", "-q", "--with", "pillow", "python", "-I", HERE / "page_units.py", page, t)
        more = re.sub(r"(?m)^\[(fig\d+)?", lambda m: f"[{mark}{m[1]}" if m[1] else f"[{mark}-", (t / "units.txt").read_text())
        with open(d / "units.txt", "a") as f:
            f.write("\n" + more)
        for g in ("figs", "figs/grid"):
            for f in (t / g).glob("fig*.*"):
                shutil.copy(f, d / g / (mark + f.name))
        fonts = {**json.loads((d / "figs/fonts.json").read_text()), **{mark + k: v for k, v in json.loads((t / "figs/fonts.json").read_text()).items()}}
        (d / "figs/fonts.json").write_text(json.dumps(fonts))


def prep():
    src = path("source")
    d.mkdir(parents=True, exist_ok=True)
    if not (src / f"{ch}.src.jsonl").exists() and (src / f"{ch}.html").exists():   # 読むページから取る(図も取れる)
        run("uv", "run", "-q", "--with", "pillow", "python", "-I", HERE / "page_units.py", src / f"{ch}.html", d)
        for n, x in enumerate(B.get("append", {}).get(ch, [])):
            append_page(src / f"{x}.html", "s" * (n + 1))
        if not (d / "glossary.json").exists():
            (d / "glossary.json").write_text("[]")
        return
    units = jsonl(src / f"{ch}.src.jsonl")
    ja = {u["id"]: u["ja"] for u in jsonl(src / f"{ch}.B.jsonl")}
    with open(d / "units.txt", "w") as f:
        for u in units:
            text = ja.get(u["id"]) or u.get("text") or ""   # 訳さない単元(コードなど)は原文のまま
            if text.strip():
                f.write(f"[{u['id']}] ({u['kind']}{u.get('level') or ''}) {text}\n\n")
    shutil.copy(src / f"{ch}.src.jsonl", d / "source.jsonl")
    g = json.loads(path("glossary").read_text()) if B.get("glossary") else []
    sub = [{k: e[k] for k in ("en", "ja", "note") if e.get(k)} for e in g if ch in (e.get("chapters") or [])]
    (d / "glossary.json").write_text(json.dumps(sub, ensure_ascii=False, indent=0))
    heads = [f"{'  ' * ((u.get('level') or 1) - 1)}{ja.get(u['id'], u.get('text'))}" for u in units if u["kind"] == "heading"]
    print(ch, len(units), "単元", sum(map(len, ja.values())), "字", len(sub), "語\n" + "\n".join(heads))


def merge_spoken():
    """本全体の readings.json と、全部の章の spoken_add.json を合わせて、この章用の readings.json を作る。
    共有のファイルには書かない(章を並行して進めても、書き込みがぶつからない)。"""
    r = json.loads((W / "readings.json").read_text()) if (W / "readings.json").exists() else {}
    r.setdefault("spoken", {}); r.setdefault("dict", [])
    for f in [*sorted(W.glob("chapters/*/spoken_add.json")), d / "spoken_add.json"]:
        if f.exists():
            r["spoken"].update(json.loads(f.read_text()))
    (d / "readings.json").write_text(json.dumps(r, ensure_ascii=False, indent=1))
    return r["spoken"]


def script():
    allow = ",".join([*B.get("allow", ["Google", "API", "CI", "OS", "CPU", "C"]), *merge_spoken()])
    r = subprocess.run(["python3", str(HERE / "check_script.py"), str(d / "script.json"), str(d / "units.txt"), "--chars", B.get("chars_by", {}).get(ch) or B.get("chars", "6500-7500"), "--allow", allow])
    with open(d / "lines.txt", "w") as f:
        run("python3", HERE / "number_lines.py", d / "script.json", stdout=f)
    if r.returncode:
        raise SystemExit(1)
    run("python3", HERE / "readings.py", d / "script.json", d / "readings.tsv", "--readings", READ)


def voice():
    merge_spoken()
    run("python3", HERE / "synth.py", d / "script.json", d / "raw.mp3", "--voices", B.get("voices", "Zundamon=3,Metan=2"),
        "--readings", READ, "--timing", d / "timing.json")
    run("ffmpeg", "-y", "-loglevel", "error", "-i", d / "raw.mp3", "-af", "loudnorm=I=-16:TP=-1.5", "-ar", "48000", "-b:a", "160k", d / "voice.mp3")


def board():
    run("python3", HERE / "check_board.py", d / "timing.json", d / "visuals.json", d / "direction.json")


def make_props(part=""):
    title = json.loads((d / "script.json").read_text())["title"]
    num, _, name = title.partition(" ")
    if not name:
        num, name = "", title
    props = d / f"{ch}{part}.json"
    run("python3", HERE / "prepare.py", d / "timing.json", d / "voice.mp3", props, "--video", W / "video", "--title", name, "--book", f"{B['title']}　{num}".strip(),
        "--visuals", d / "visuals.json", "--direction", d / "direction.json", *(["--until", a.until] if a.until else []))
    return props


def figs():
    """原図の図ごとに、範囲が替わる直前と最後のコマを静止画にする。番号は visuals.json の番号。"""
    props = make_props("_figs")
    p = json.loads(props.read_text())
    out = d / "figs_check"
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir()
    bundle = d / "_bundle"
    shutil.rmtree(bundle, ignore_errors=True)
    run("npx", "remotion", "bundle", "src/index.ts", "--out-dir", bundle, "--log=error", cwd=W / "video")
    V = p["visuals"]
    jobs = []
    for i, v in enumerate(V):
        if a.only == "all" or (str(i) in a.only.split(",") if a.only else v["type"] == "figure"):
            end = V[i + 1]["from"] if i + 1 < len(V) else p["duration"]
            for j, t in enumerate([x["at"] for x in v.get("views", []) + v.get("stages", [])[1:] + v.get("phases", [])[1:]] + [end]):
                jobs.append((out / f"{i:03d}{'abcde'[j]}.jpg", t - 0.15))
    for f, t in jobs:
        run("npx", "remotion", "still", bundle, "Dialogue", f, f"--frame={int(t * 30)}", f"--props={props}", "--scale=0.6", "--image-format=jpeg", "--log=error", cwd=W / "video")
    shutil.rmtree(bundle)
    print(len(jobs), "枚:", out)


def clips():
    """3Dの場面を、台詞の合図の時刻に合わせて書き出す。3Dのフォルダは book.json の viz3d(無ければ雛形を置く)。"""
    v = path("viz3d")
    if not v:
        raise SystemExit("book.json に viz3d(3Dのフォルダ)が無い")
    if not (v / "director.js").exists():
        starter = HERE.parents[1] / "device-video/starter"
        shutil.copytree(HERE.parent / "clips3d", v, dirs_exist_ok=True)
        for f in ("kit.js", "ink.js", "stage.js"):
            shutil.copy(starter / f, v / f)
        print("雛形を置いた:", v)
    if not (v / "node_modules").exists():
        run("npm", "i", "--no-fund", "--no-audit", cwd=v)
    board()
    props = make_props()
    p = json.loads(props.read_text())
    out = d / "clips_check" if a.shots else W / "video/public/clips" / ch
    if a.shots:   # 照合用: 場面ごとの時刻と台詞
        with open(d / "clips.txt", "w") as f:
            for x in p["visuals"]:
                if x["type"] == "clip3d":
                    print(f"## {x['clip']} {x['from']:.1f}〜{x['until']:.1f}秒(静止画 000 は {x['from'] + 0.4:.1f}秒、以後1.2秒おき)", file=f)
                    print(*[f"  {i} {l['start']:.1f}〜{l['end']:.1f} {l['speaker']}: {l['line']}" for i, l in enumerate(p["lines"]) if l["end"] > x["from"] and l["start"] < x["until"]], sep="\n", file=f)
    run("node", v / "render.mjs", props, "shots" if a.shots else "video", out, *([a.only] if a.only else []))


def stale_clips(props):
    """書き出した3Dの時刻が、いまの台詞の時刻と合っているか。合わない場面の名前を返す。"""
    bad = []
    for v in json.loads(Path(props).read_text())["visuals"]:
        if v["type"] == "clip3d":
            f = W / "video/public" / v["src"]
            m = f.with_suffix(".json")
            if not f.exists() or not m.exists() or json.loads(m.read_text()) != {k: v[k] for k in ("from", "until", "cues")}:
                bad.append(v["clip"])
    return bad


def build():
    # 途中で止まったときに、前の動画や点検用の一覧を新しいものと取り違えないよう、先に消す
    for f in [d / f"{B.get('prefix', '')}{ch}{'_part' if a.until else ''}.mp4", *d.glob("sheet_*.jpg")]:
        f.unlink(missing_ok=True)
    board()
    part = "_part" if a.until else ""
    video, props = W / "video", make_props(part)
    if not a.until and (bad := stale_clips(props)):
        raise SystemExit(f"3Dの場面が無いか、台詞の時刻と合わない: {' '.join(bad)}(chapter.py clips {ch} で書き出す)")
    out = d / f"{B.get('prefix', '')}{ch}{part}.mp4"
    t = time.time()
    run("npx", "remotion", "render", "src/index.ts", "Dialogue", out, f"--props={props}", "--log=error", "--crf=23", cwd=video)
    print(f"書き出し {time.time() - t:.0f}秒  {out.stat().st_size / 1e6:.0f}MB")
    # 点検用: 各図が出そろった最後のコマの板書だけを切り出し、番号順に並べる(左上から右へ、12枚で1枚)
    p = json.loads(props.read_text())
    ends = [v["from"] for v in p["visuals"][1:]] + [p["duration"]]
    shots = d / "shots"
    shutil.rmtree(shots, ignore_errors=True)
    shots.mkdir()
    for f in d.glob("sheet_*.jpg"):
        f.unlink()
    for i, e in enumerate(ends):
        run("ffmpeg", "-y", "-loglevel", "error", "-ss", f"{max(0, e - 0.15):.2f}", "-i", out, "-frames:v", "1", "-vf", "scale=960:-1", shots / f"{i:03d}.jpg")
    run("ffmpeg", "-y", "-loglevel", "error", "-i", shots / "%03d.jpg", "-vf", "crop=600:410:180:5,tile=3x4:padding=8", d / "sheet_%02d.jpg")
    print("点検:", math.ceil(len(ends) / 12), "枚の sheet_*.jpg(1枚に図12個、左上から番号順)")
    if B.get("deliver") and not a.until:
        out_dir = path("deliver")
        out_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy(out, out_dir / out.name)
        print("置いた:", out_dir / out.name)


if a.step != "setup" and not ch:
    ap.error("章の ID が要る")
{"setup": setup, "prep": prep, "script": script, "voice": voice, "board": board, "figs": figs, "clips": clips, "build": build}[a.step]()
