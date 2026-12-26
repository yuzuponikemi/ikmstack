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


def png(path, w, h):
    import struct
    import zlib
    chunk = lambda k, b: struct.pack(">I", len(b)) + k + b + struct.pack(">I", zlib.crc32(k + b))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)) + chunk(b"IDAT", zlib.compress((b"\0" + b"\xff" * w) * h)) + chunk(b"IEND", b""))


def test_figure_is_checked_and_prepared(tmp_path):
    png(tmp_path / "figs/fig1.png", 2000, 1000)
    v = example()
    fig = {"type": "figure", "from": v[1]["from"], "head": "原図", "fig": "fig1", "credit": "図1", "crop": [0, 0, 0.5, 0.5],
           "marks": [{"box": [0.1, 0.1, 0.2, 0.2], "text": "ここ", "at": v[1]["rows"][0]["at"]}], "labels": [{"box": [0, 0, 0.1, 0.1], "text": "軸"}]}
    v[1] = fig
    r = board(tmp_path, v)
    assert r.returncode == 0, r.stdout
    fig["marks"][0]["box"] = [0.7, 0.7, 0.1, 0.1]          # 見えている範囲の外
    assert "範囲の外" in board(tmp_path, v).stdout
    fig["marks"][0]["box"] = [0.9, 0.1, 0.2, 0.2]          # 右端をはみ出す
    assert "で書く" in board(tmp_path, v).stdout
    fig["marks"], fig["fig"] = [], "fig9"
    assert "が無い" in board(tmp_path, v).stdout


def test_page_units_keeps_guide_apart(tmp_path):
    import pytest
    pytest.importorskip("PIL")
    png(tmp_path / "images/a.png", 40, 20)
    (tmp_path / "c.html").write_text("""<body><h1 class="blk">題</h1><div class="g" id="g-1"><div class="g-n"><span class="g-tag">要点</span>短い
<details><summary>補足</summary><div>一般知識</div></details></div><div class="g-b"><p class="blk"><math><mrow><msup><mrow></mrow><mrow><mn>171</mn></mrow></msup><mi>Yb</mi></mrow></math> の話 [<a href="#x">3</a>]。</p><div class="en">English</div></div></div>
<figure><img src="images/a.png"><figcaption class="blk">図 1</figcaption></figure><h2 class="blk">参考文献</h2><p class="blk">文献</p></body>""")
    r = run("page_units.py", tmp_path / "c.html", tmp_path / "out")
    assert r.returncode == 0, r.stderr
    u = (tmp_path / "out/units.txt").read_text()
    assert "[g-1] (guide) 要点 短い" in u and "[g-1-ai1] (guide-ai)" in u and "¹⁷¹Yb の話。" in u and "[fig1] (figure) 図 1" in u
    assert "English" not in u and "文献" not in u and (tmp_path / "out/figs/grid/fig1.jpg").exists()


def test_shift_lines(tmp_path):
    say = lambda *s: json.dumps({"title": "x", "dialogue": [{"speaker": "Metan", "line": q} for q in s]}, ensure_ascii=False)
    (tmp_path / "a.json").write_text(say("一", "二", "三"))
    (tmp_path / "b.json").write_text(say("一", "足した", "二", "三"))
    (tmp_path / "v.json").write_text(json.dumps([{"type": "big", "from": [1], "textAt": [2, "三"], "text": "x"}]))
    (tmp_path / "d.json").write_text(json.dumps([{"line": 0, "face": "smile"}, {"line": 1, "face": "point"}, {"line": 2, "face": "normal", "telop": {"text": "え", "at": [2]}}]))
    r = run("shift_lines.py", *(tmp_path / f"{x}.json" for x in "abvd"))
    assert r.returncode == 0, r.stderr
    v, d = json.loads((tmp_path / "v.json").read_text()), json.loads((tmp_path / "d.json").read_text())
    assert v[0]["from"] == [2] and v[0]["textAt"] == [3, "三"]
    assert [x["face"] for x in d] == ["smile", "normal", "point", "normal"] and d[3]["telop"]["at"] == [3]


def test_new_scenes_are_checked(tmp_path):
    (tmp_path / "sims").mkdir()
    (tmp_path / "sims/a.json").write_text(json.dumps({"series": {"線": {}}}))
    v = example()
    n = next(i for i, x in enumerate(v) if x["type"] not in ("section", "big") and i > 3)
    at = v[n]["from"]
    for bad_v, want in (({"type": "plot", "sim": "a", "credit": "自作の模型", "stages": [{"show": ["無い線"], "at": at}]}, "無い線"),
                        ({"type": "layers3d", "stages": [{"show": "select", "at": at}]}, "plane"),
                        ({"type": "cavity", "stages": [{"show": "none", "at": at}]}, "知らない show")):
        w = list(v)
        w[n] = {**bad_v, "from": at, "head": "図"}
        assert want in board(tmp_path, w).stdout
    w = list(v)
    w[n] = {"type": "layers3d", "from": at, "head": "図", "stages": [{"show": "select", "plane": 2, "at": at}]}
    out = board(tmp_path, w).stdout
    assert "show" not in out and "plane" not in out, out


def test_clip3d_is_checked_and_timed(tmp_path):
    """3Dの場面: 合図が秒になり、場面の外の合図・続く場面・長すぎる場面は止める。"""
    v = example()
    i = next(k for k, x in enumerate(v) if x["type"] not in ("section", "big") and k > 2 and v[k + 1]["type"] != "section")
    v[i] = {"type": "clip3d", "from": v[i]["from"], "clip": "tour", "cues": {"go": v[i]["from"]}}
    r = board(tmp_path, v)
    assert "3Dの場面 1つ" in r.stdout and "合図" not in r.stdout and "clip" not in r.stdout.split("種類:")[1].split("\n", 1)[1], r.stdout
    out = tmp_path / "ch01.json"
    (tmp_path / "video").mkdir()
    (tmp_path / "a.mp3").write_bytes(b"")
    r = run("prepare.py", tmp_path / "timing.json", tmp_path / "a.mp3", out, "--video", tmp_path / "video", "--title", "t", "--book", "b", "--visuals", tmp_path / "visuals.json")
    assert r.returncode == 0, r.stderr
    c = next(x for x in json.loads(out.read_text())["visuals"] if x["type"] == "clip3d")
    assert c["src"].endswith("/tour.mp4") and c["cues"]["go"] == c["from"] < c["until"]
    bad = json.loads(json.dumps(v))
    bad[i]["cues"]["late"] = [0]
    assert "合図 late" in board(tmp_path, bad).stdout
    bad = json.loads(json.dumps(v))
    bad[i + 1] = {"type": "clip3d", "from": bad[i + 1]["from"], "clip": "tour", "cues": {}}
    o = board(tmp_path, bad).stdout
    assert "clip3d が続く" in o and "重ならない" in o
