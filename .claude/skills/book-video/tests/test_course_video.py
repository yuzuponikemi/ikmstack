"""学習コースの章の動画(全編3D)の、機械的な部分のテスト。声・3D・Remotion は使わない。

  uv run --with pytest pytest .claude/skills/book-video/tests
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
S, EX = ROOT / "scripts", ROOT / "assets/course_example"


def run(script, *args):
    return subprocess.run([sys.executable, "-X", "utf8", str(S / script), *map(str, args)], capture_output=True, text=True, encoding="utf8")


@pytest.fixture
def chapter(tmp_path):
    d = tmp_path / "video/chapters/ex01"
    d.mkdir(parents=True)
    for f in EX.iterdir():
        shutil.copy(f, d / f.name)
    return d


def timing(d):
    t, out = 0.0, []
    for x in json.loads((d / "script.json").read_text(encoding="utf8"))["dialogue"]:
        e = t + len(x["line"]) / 5.8
        out.append({"speaker": x["speaker"], "line": x["line"], "start": round(t, 2), "end": round(e, 2), "mouth": []})
        t = e + 0.28
    (d / "timing.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf8")


def test_example_goes_through(chapter):
    assert run("scenes.py", "script", chapter).returncode == 0
    r = run("check_script.py", chapter / "script.json", chapter / "units.txt", "--chars", "150-400")
    assert r.returncode == 0, r.stdout
    r = run("scenes.py", "cues", chapter)
    assert r.returncode == 0, r.stderr
    timing(chapter)
    r = run("check_board.py", *(chapter / f"{x}.json" for x in ("timing", "visuals", "direction")))
    assert r.returncode == 0, r.stdout          # clip3d が3つ続いてよい
    v = json.loads((chapter / "visuals.json").read_text(encoding="utf8"))
    shots = set(re.findall(r"^  (ex01_\w+):", (chapter / "ex01.js").read_text(encoding="utf8"), re.M))
    assert [x["clip"] for x in v] == ["ex01_intro", "ex01_halve", "ex01_outro"] and {x["clip"] for x in v} == shots


@pytest.mark.parametrize("old, new, want", [
    ("Z|10回なのだ?|", "X|10回なのだ?|", "の形でない"),
    ("## halve", "## intro", "名前が重なる"),
    ("## halve", "## Halve_1", "英小文字"),
    ("# 第1章 半分ずつ探す\n", "", "1行目に"),
    ("## outro\n", "## empty\n## outro\n", "empty に台詞が無い"),
])
def test_bad_script_is_refused(chapter, old, new, want):
    f = chapter / "script.txt"
    s = f.read_text(encoding="utf8")
    assert old in s
    f.write_text(s.replace(old, new, 1), encoding="utf8")
    r = run("scenes.py", "script", chapter)
    assert r.returncode and want in r.stderr and not (chapter / "script.json").exists()


@pytest.mark.parametrize("old, new, want", [
    ('[1, "10回"]', '[1, "無い語"]', "に無い"),
    ('"m1": [4, "8を"]', '"m1": [9]', "この場面は"),
    ('"outro": {', '"last": {', "台本と違う"),
])
def test_bad_cues_are_refused(chapter, old, new, want):
    run("scenes.py", "script", chapter)
    f = chapter / "cues.py"
    s = f.read_text(encoding="utf8")
    assert old in s
    f.write_text(s.replace(old, new, 1), encoding="utf8")
    r = run("scenes.py", "cues", chapter)
    assert r.returncode and want in r.stderr


def test_yomi_changes_only_the_voice(chapter):
    (chapter / "yomi.json").write_text('[["辞書", "じしょ"]]', encoding="utf8")
    run("scenes.py", "script", chapter)
    x = json.loads((chapter / "script.json").read_text(encoding="utf8"))["dialogue"][0]
    assert "辞書" in x["line"] and "じしょ" in x["yomi"]


def test_fraction_reading():
    sys.path.insert(0, str(S))
    import synth
    assert synth.spoken({"line": "4分の1と1万分の3"}) == "4ぶんの1と1万ぶんの3"
    assert synth.spoken({"line": "10分の休み、30分のうち5回"}) == "10分の休み、30分のうち5回"     # 時間の「分」はそのまま


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg が無い")
def test_course_page(chapter, tmp_path):
    page = tmp_path / "chapters/C01.html"
    page.parent.mkdir()
    page.write_text('<main>\n\n<h2 id="intro">1</h2>\n<h2 id="p1">2</h2>\n<h2 id="summary">3</h2>\n</main>\n', encoding="utf8")
    before = page.read_text(encoding="utf8")
    (chapter / "ex01.json").write_text(json.dumps({"duration": 40, "visuals": [{"type": "clip3d", "clip": f"ex01_{n}", "from": t} for n, t in (("intro", 0), ("halve", 10), ("outro", 30))]}), encoding="utf8")
    mp4 = tmp_path / "media/ex01.mp4"
    mp4.parent.mkdir()
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=blue:s=160x90:d=40:r=2", str(mp4)], check=True)
    for _ in range(2):                                   # 2回回しても、図は1つ
        r = run("course_page.py", chapter, mp4)
        assert r.returncode == 0, r.stderr
    s = page.read_text(encoding="utf8")
    assert s.count("<figure") == 1 and s.count("<button") == 3 and 'src="../media/ex01.mp4"' in s and mp4.with_suffix(".jpg").exists()
    assert re.sub(r"\n\n<figure.*?</figure>", "", s, flags=re.S) == before
    page.write_text(before.replace('id="p1"', 'id="p9"'), encoding="utf8")
    r = run("course_page.py", chapter, mp4)
    assert r.returncode and "p1" in r.stderr


def test_only_one_render_at_a_time(tmp_path):
    """ほかの書き出しが動いている間は始めない。"""
    (tmp_path / "book.json").write_text('{"title": "t"}', encoding="utf8")
    hold = ("import sys,os,time,tempfile,pathlib\nf=open(pathlib.Path(tempfile.gettempdir())/'book-video-render.lock','a')\n"
            "if os.name=='nt':\n import msvcrt; f.seek(0); msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)\n"
            "else:\n import fcntl; fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)\nprint('held',flush=True); time.sleep(60)")
    p = subprocess.Popen([sys.executable, "-c", hold], stdout=subprocess.PIPE, text=True)
    try:
        if p.stdout.readline().strip() != "held":
            pytest.skip("いま本物の書き出しが動いている")
        r = run("chapter.py", "web", "ex01", "--work", tmp_path)
        assert r.returncode and "別の書き出し" in r.stderr
    finally:
        p.kill()
        p.wait()
    assert '"web"' in run("chapter.py", "web", "ex01", "--work", tmp_path).stderr      # 錠は残らない
