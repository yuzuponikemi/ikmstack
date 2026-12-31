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
  chapter.py web    ch09                 公開ページ用に、上限の大きさに収まる1本へ縮める(book.json の web)
  chapter.py page   ch09                 学習コースの章のページに、頭出しのボタンつきで載せる(<章>/page.json)
  chapter.py all    ch09 ch10 …          clips → build → web を、章を1つずつ、古い所だけ回す(止まったら同じ命令で続きから)

<W>/book.json の例は assets/book.example.json。章のデータは <W>/chapters/<章>/。
重い書き出し(clips・build・web)は、この PC で同時に1つだけ動く。重ねるとメモリが足りなくなる。
"""
import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

if not sys.flags.utf8_mode:   # Windows の既定の文字コードでは、日本語のファイルが読めない
    sys.exit(subprocess.run([sys.executable, "-X", "utf8", *sys.argv]).returncode)
os.environ["PYTHONUTF8"] = "1"
HERE = Path(__file__).resolve().parent
ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("step", choices=["setup", "prep", "script", "voice", "board", "figs", "clips", "build", "web", "page", "all"])
ap.add_argument("chapter", nargs="*")
ap.add_argument("--work", default=".")
ap.add_argument("--until", type=float)
ap.add_argument("--shots", action="store_true", help="clips: 映像でなく、1.2秒おきの静止画を clips_check/ に出す")
ap.add_argument("--only", help="figs: 静止画にする図の番号(例 14,38,59)。all で全部。省くと原図の図だけ。clips: 場面の名前")
a = ap.parse_args()
W = Path(a.work).expanduser().resolve()
B = json.loads((W / "book.json").read_text())


def use(name):
    global ch, d, READ
    ch, d = name, W / "chapters" / (name or "")
    READ = d / "readings.json"


use(a.chapter[0] if a.chapter else None)


def path(key):
    return Path(B[key]).expanduser() if B.get(key) else None


def path3d():
    v = path("viz3d")
    return v and W / v


def command(cmd):
    """python3 はいま動いている Python に、npm・npx は Windows の .cmd に読み替える。"""
    c = [str(x) for x in cmd]
    return [sys.executable if c[0] == "python3" else shutil.which(c[0]) or c[0], *c[1:]]


def run(*cmd, **kw):
    r = subprocess.run(command(cmd), **kw)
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
        urllib.request.urlopen("http://127.0.0.1:50021/version", timeout=3)
        engine = "動いている"
    except OSError:
        engine = "止まっている(VOICEVOX を起動する。Mac: open -g -a VOICEVOX。Docker: docker run -d -p 127.0.0.1:50021:50021 voicevox/voicevox_engine:cpu-latest)"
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
    if (d / "script.txt").exists():   # 場面つきの書式。直すのは script.txt のほう
        run("python3", HERE / "scenes.py", "script", d)
    allow = ",".join([*B.get("allow", ["Google", "API", "CI", "OS", "CPU", "C"]), *merge_spoken()])
    r = subprocess.run(command(["python3", HERE / "check_script.py", d / "script.json", d / "units.txt", "--chars", B.get("chars_by", {}).get(ch) or B.get("chars", "6500-7500"), "--allow", allow]))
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
    if (d / "cues.py").exists():
        run("python3", HERE / "scenes.py", "cues", d)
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
    v = path3d()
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
    if a.shots:
        print("2人と字幕の帯が入る所にある、明るい物(隠れて困る物でないか、静止画で見る):", flush=True)
        run("uv", "run", "-q", "--no-project", "--with", "pillow", "--with", "numpy", "python", HERE / "check_corners.py", out)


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
    run("npx", "remotion", "render", "src/index.ts", "Dialogue", out, f"--props={props}", "--log=error", f"--crf={B.get('crf', 23)}", *([f"--concurrency={B['concurrency']}"] if B.get("concurrency") else []), cwd=video)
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
    if all(v["type"] == "clip3d" for v in p["visuals"]):   # 全編3D: 板書が無いので、動画全体から等間隔に25コマ
        run("ffmpeg", "-y", "-loglevel", "error", "-i", out, "-vf", f"fps=25/{p['duration']:.2f},scale=480:-1,tile=5x5", "-frames:v", "1", d / "sheet_01.jpg")
        print("点検: sheet_01.jpg(動画全体から25コマ)")
    else:
        run("ffmpeg", "-y", "-loglevel", "error", "-i", shots / "%03d.jpg", "-vf", "crop=600:410:180:5,tile=3x4:padding=8", d / "sheet_%02d.jpg")
        print("点検:", math.ceil(len(ends) / 12), "枚の sheet_*.jpg(1枚に図12個、左上から番号順)")
    if B.get("deliver") and not a.until:
        out_dir = path("deliver")
        out_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy(out, out_dir / out.name)
        print("置いた:", out_dir / out.name)


def movie():
    return d / f"{B.get('prefix', '')}{ch}.mp4"


def web_file():
    return W / B["web"]["dir"] / f"{ch}.mp4"


def web():
    """公開ページ用の1本。Artifact は1ファイル15MBまでなので、長さからビットレートを決めて2パスで縮める(8〜10分なら 1280x720 で文字が読める)。"""
    if not B.get("web"):
        raise SystemExit('book.json に "web": {"dir": "ページの動画の置き場", "mb": 15} が無い')
    out, limit = web_file(), B["web"].get("mb", 15) * 1e6
    sec = float(subprocess.run(command(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", movie()]), capture_output=True, text=True, check=True).stdout)
    rate = min(900_000, int((limit - 4e5) * 8 / sec * .985 - 57000))
    if rate < 100_000:
        raise SystemExit(f"{sec / 60:.0f}分を {limit / 1e6:.0f}MB に入れると、映像が {rate / 1000:.0f}kbps になって文字が崩れる。動画を分けるか、上限を上げる")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=d) as t:
        new = Path(t) / "new.mp4"
        for _ in range(3):
            v = ["-vf", "scale=1280:-2:flags=lanczos", "-c:v", "libx264", "-preset", "veryslow", "-tune", "animation", "-b:v", rate, "-g", 300, "-pix_fmt", "yuv420p"]
            run("ffmpeg", "-v", "error", "-y", "-i", movie(), *v, "-pass", 1, "-an", "-f", "null", "-", cwd=t)
            run("ffmpeg", "-v", "error", "-y", "-i", movie(), *v, "-pass", 2, "-c:a", "aac", "-ac", 1, "-b:a", "56k", "-movflags", "+faststart", new, cwd=t)
            if new.stat().st_size < limit:
                break
            rate = int(rate * .95)
        else:
            raise SystemExit(f"{limit / 1e6:.0f}MB に収まらない")
        shutil.copy(new, out)
    print(f"ページ用 {out}  {sec / 60:.1f}分 {out.stat().st_size / 1e6:.1f}MB(映像 {rate / 1000:.0f}kbps)")


def page():
    run("python3", HERE / "course_page.py", d, web_file())


def newer(f, *src):
    return f.exists() and all(f.stat().st_mtime > s.stat().st_mtime for s in src if s.exists())


def everything():
    """章を1つずつ。もう新しい所は飛ばすので、途中で止まっても同じ命令で続きから回せる。1章の失敗で、残りの章を止めない。"""
    failed = []
    for name in a.chapter:
        use(name)
        print(f"== {name} {time.strftime('%H:%M')}", flush=True)
        try:
            board()
            src = [d / "voice.mp3", d / "timing.json", *([d / "cues.py"] if (d / "cues.py").exists() else [d / "visuals.json", d / "direction.json"])]
            code, v = [], path3d()
            if v and any(x["type"] == "clip3d" for x in json.loads((d / "visuals.json").read_text())):
                # 章ごとのファイルがあれば、ほかの章の直しでは作り直さない(共通の部品を直したときは clips を手で回す)
                code = [*v.glob(f"ch/{ch}*.js")] or [f for f in v.glob("*.*") if f.suffix in (".js", ".html", ".mjs")]
                done = [*(W / "video/public/clips" / ch).glob("*.mp4")]
                if not done or stale_clips(make_props()) or not all(newer(f, *code) for f in done):
                    clips()
            if not newer(movie(), *src, *code):
                build()
            if B.get("web") and not newer(web_file(), movie()):
                web()
        except SystemExit as e:
            print(f"失敗 {name}: {e}", flush=True)
            failed.append(name)
    print("終わり", time.strftime("%H:%M"), "失敗: " + " ".join(failed) if failed else "すべて成功")
    if failed:
        raise SystemExit(1)


def one_at_a_time():
    """この PC で重い書き出しを1つに限る。錠は OS が持つので、止められても残らない。
    止められた後は、子のプロセス(node・ffmpeg)だけが生き残って同じファイルに書き続けることがあるので、それも調べる。"""
    global LOCK
    LOCK = open(Path(tempfile.gettempdir()) / "book-video-render.lock", "a")
    try:
        if os.name == "nt":
            import msvcrt
            LOCK.seek(0)
            msvcrt.locking(LOCK.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(LOCK, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        raise SystemExit("この PC で、別の書き出しが動いている。終わってから回す(重ねるとメモリが足りなくなる)")
    ps = ["ps", "-axo", "pid=,args="]
    if os.name == "nt":
        ps = ["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-CimInstance Win32_Process | "
              "Where-Object { $_.Name -match '^(node|ffmpeg)' } | ForEach-Object { [string]$_.ProcessId + ' ' + $_.CommandLine }"]
    rows = subprocess.run(command(ps), capture_output=True, text=True, errors="replace").stdout.splitlines()
    here = W.as_posix().lower() + "/"
    left = [r.strip() for r in rows if "chapter.py" not in r and re.search(r"remotion|render\.mjs|ffmpeg", r) and here in r.replace("\\", "/").lower()]
    if left:
        raise SystemExit("前に止まった書き出しの子プロセスが残っていて、同じファイルに書いている。中身を確かめて止めてから回す:\n" + "\n".join(r[:160] for r in left))


if a.step != "setup" and not ch:
    ap.error("章の ID が要る")
if len(a.chapter) > 1 and a.step != "all":
    ap.error("章を複数書けるのは all だけ")
if a.step in ("build", "web", "all") or a.step == "clips" and not a.shots:
    one_at_a_time()
{"setup": setup, "prep": prep, "script": script, "voice": voice, "board": board, "figs": figs, "clips": clips, "build": build, "web": web, "page": page, "all": everything}[a.step]()
