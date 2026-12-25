"""book-video の機械的な部分のテスト(VOICEVOX・Remotion は使わない)。

  uv run --with pytest pytest .claude/skills/book-video/tests
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
S = ROOT / "scripts"
A = ROOT / "assets"


def run(script, *args):
    return subprocess.run([sys.executable, str(S / script), *map(str, args)], capture_output=True, text=True)


def timing(tmp_path):
    """例題の台本から、文字数に比例した仮の時刻を作る。"""
    t, out = 0.0, []
    for row in (A / "example_lines.txt").read_text().splitlines():
        if row.startswith("## "):
            out.append({"section": row[3:]})
            t += 1.5
            continue
        _, who, line, _ = row.split("|")
        out.append({"speaker": who, "line": line, "start": round(t, 2), "end": round(t + len(line) / 5.8, 2), "mouth": []})
        t += len(line) / 5.8 + 0.28
    p = tmp_path / "timing.json"
    p.write_text(json.dumps(out, ensure_ascii=False))
    return p


def board(tmp_path, visuals):
    v = tmp_path / "visuals.json"
    v.write_text(json.dumps(visuals, ensure_ascii=False))
    return run("check_board.py", timing(tmp_path), v, A / "example_direction.json")


def example():
    return json.loads((A / "example_visuals.json").read_text())


def test_example_passes(tmp_path):
    r = board(tmp_path, example())
    assert r.returncode == 0, r.stdout


def test_board_catches_problems(tmp_path):
    v = example()
    v[0]["left"]["at"] = [2, "無い言葉"]
    v[1]["rows"][0]["text"] = "長" * 25
    v[3]["items"][0]["icon"] = "nothing"
    del v[4]["left"]["at"]
    del v[2]
    out = board(tmp_path, v).stdout
    for want in ("台本に無い", "が長い", "知らない icon", "at が無い", "section が無い"):
        assert want in out


def test_prepare_resolves_every_time(tmp_path):
    video = tmp_path / "video"
    video.mkdir()
    (tmp_path / "a.mp3").write_bytes(b"x")
    v = example()
    v[1] = {"type": "big", "from": [4], "text": "山盛り", "textAt": [5, "山盛り"], "sub": "重さが変わる", "subAt": [5, "重さ"]}
    (tmp_path / "v.json").write_text(json.dumps(v, ensure_ascii=False))
    r = run("prepare.py", timing(tmp_path), tmp_path / "a.mp3", tmp_path / "ch.json", "--video", video, "--title", "t", "--book", "b",
            "--visuals", tmp_path / "v.json", "--direction", A / "example_direction.json")
    assert r.returncode == 0, r.stderr
    props = json.loads((tmp_path / "ch.json").read_text())

    def walk(x):
        if isinstance(x, dict):
            for k, y in x.items():
                if k in ("at", "from") or k.endswith("At") or k == "fill":
                    assert isinstance(y, (int, float)), (k, y)
                walk(y)
        elif isinstance(x, list):
            for y in x:
                walk(y)

    walk(props["visuals"])
    assert (video / "public" / props["audio"]).exists()


def script(tmp_path, lines):
    p = tmp_path / "script.json"
    p.write_text(json.dumps({"title": "第1章 x", "dialogue": lines}, ensure_ascii=False))
    (tmp_path / "units.txt").write_text("[u1] (para) 本文\n\n")
    return p


def test_check_script(tmp_path):
    p = script(tmp_path, [
        {"speaker": "Zundamon", "line": "KPI(指標)の話なのだ。", "src": []},
        {"section": "節"},
        {"speaker": "Metan", "line": "一つ目よ。", "src": ["u9"]},
        {"speaker": "Metan", "line": "二つ目なのだ。", "src": []},
        {"speaker": "Metan", "line": "三つ目ね。", "src": []},
    ])
    out = run("check_script.py", p, tmp_path / "units.txt", "--chars", "1-100").stdout
    for want in ("括弧・記号", "英字「KPI」", "単元 u9 が無い", "めたんが3行続く", "相手の口調"):
        assert want in out


def test_apply_fixes_uses_line_numbers_without_sections(tmp_path):
    p = script(tmp_path, [
        {"speaker": "Zundamon", "line": "a", "src": []},
        {"section": "節"},
        {"speaker": "Metan", "line": "b", "yomi": "B", "src": []},
        {"speaker": "Zundamon", "line": "c", "src": []},
    ])
    f = tmp_path / "f.jsonl"
    f.write_text("\n".join(json.dumps(x) for x in [
        {"after": 0, "add": [{"speaker": "Metan", "line": "new", "src": []}]},
        {"line": 1, "old": "b", "fix": "b2"},
        {"line": 2, "old": "c", "fix": "c2"}]))
    assert run("apply_fixes.py", "script", p, f).returncode == 0
    d = json.loads(p.read_text())["dialogue"]
    assert [x.get("line", "##") for x in d] == ["a", "new", "##", "b2", "c2"]
    assert "yomi" not in d[3]          # 台詞が変わったら古い読みは捨てる
    f.write_text(json.dumps({"line": 0, "old": "ちがう", "fix": "x"}))
    assert run("apply_fixes.py", "script", p, f).returncode != 0


def test_apply_fixes_visuals(tmp_path):
    p = tmp_path / "v.json"
    p.write_text(json.dumps([{"a": 0}, {"a": 1}, {"a": 2}]))
    f = tmp_path / "f.jsonl"
    f.write_text('{"fig":1,"delete":true}\n{"after":2,"add":[{"a":9}]}\n{"fig":0,"fix":{"a":7}}\n')
    assert run("apply_fixes.py", "visuals", p, f).returncode == 0
    assert json.loads(p.read_text()) == [{"a": 7}, {"a": 2}, {"a": 9}]


def test_spoken_replacements():
    sys.path.insert(0, str(S))
    import synth
    synth.SPOKEN.update({"LGTM": "エルジーティーエム"})
    assert synth.spoken({"line": "先に LGTM を付ける。Google の CI・CD"}) == "先にエルジーティーエムを付ける。グーグルのシーアイCD"
    assert synth.spoken({"line": "この章は", "yomi": "このショウは"}) == "このショウは"


def test_board_types_agree():
    """図の種類は、描画・検査・指示書の3か所で揃っている。"""
    import re
    ts = set(re.findall(r"type: '(\w+)'", (ROOT / "video/src/types.ts").read_text()))
    vis = set(re.findall(r"case '(\w+)':", (ROOT / "video/src/Visuals.tsx").read_text()))
    brief = set(re.findall(r"^\| `(\w+)` \|", (ROOT / "briefs/board.md").read_text(), re.M))
    chk = (S / "check_board.py").read_text().split("KEYS = {")[1].split("}\nLIMIT")[0]
    assert ts == vis == set(re.findall(r'"(\w+)": \{', chk + "}")) and ts - {"integral"} == brief
    icons = set(re.findall(r"'(\w+)'", (ROOT / "video/src/types.ts").read_text().split("export type IconName =")[1].split(";")[0]))
    listed = set((ROOT / "briefs/board.md").read_text().split("icon: ")[1].split("\n")[0].split())
    assert icons == listed
