# /// script
# dependencies = ["numpy"]
# ///
"""narration.json を VOICEVOX で読み、背景音と混ぜて _generated/audio.wav と timing.json を作る。

使い方: uv run make_audio.py          全部作る
        uv run make_audio.py --kana   読み仮名だけ出す(誤読さがし。数秒)

VOICEVOX エンジンを 127.0.0.1:50021 で起動しておく。声・速さ・誤読の直しは viz.json。
"""
import io
import json
import sys
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
CFG = json.loads((HERE / "viz.json").read_text(encoding="utf-8"))
ROWS = json.loads((HERE / "narration.json").read_text(encoding="utf-8"))
SPK, SPEED = CFG["voice"]["speaker"], CFG["voice"].get("speed", 1.06)
ENG, SR = CFG["voice"].get("engine", "http://127.0.0.1:50021"), 48000
HEAD, GAP, CH_GAP, TAIL = 1.6, 0.45, 1.15, 7.0  # 冒頭 / 台詞の間 / 章の間 / 最後(出典を出す時間)


def post(path, query, body=b""):
    url = ENG + path + "?" + urllib.parse.urlencode(query)
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"}, method="POST")
    try:
        return urllib.request.urlopen(req, timeout=120).read()
    except urllib.error.HTTPError as e:
        sys.exit(f"VOICEVOX がエラーを返した({path} {query.get('text', '')}): {e.read().decode()[:300]}")
    except urllib.error.URLError:
        sys.exit(f"VOICEVOX エンジンにつながらない({ENG})。起動してからやり直す")


# --- 読み。辞書が読み違える語は viz.json の fix [[誤った仮名, 正しい仮名], ...] で直す(--kana の出力の書き方のまま)
used, queries = set(), []
ids = [r[0] for r in ROWS]
if len(set(ids)) != len(ids):
    sys.exit("narration.json の番号が重複している")
for row in ROWS:
    q = json.loads(post("/audio_query", {"text": row[2] if len(row) > 2 else row[1], "speaker": SPK}))
    kana = q["kana"]
    for i, (a, b) in enumerate(CFG["fix"]):
        if a in kana:
            used.add(i)
            kana = kana.replace(a, b)
    if kana != q["kana"]:
        q["accent_phrases"] = json.loads(post("/accent_phrases", {"text": kana, "speaker": SPK, "is_kana": "true"}))
        q["kana"] = kana
    queries.append(q)
    print(row[0], kana)
for i, (a, _) in enumerate(CFG["fix"]):
    if i not in used:
        print(f"注意: fix の「{a}」はどの台詞にも当たらなかった(仮名の区切りが変わった?)")
if "--kana" in sys.argv:
    sys.exit()

# --- 声
t, clips, lines, prev = HEAD, [], {}, None
for row, q in zip(ROWS, queries):
    q.update(speedScale=SPEED, outputSamplingRate=SR, outputStereo=False, prePhonemeLength=0.05, postPhonemeLength=0.05)
    w = wave.open(io.BytesIO(post("/synthesis", {"speaker": SPK}, json.dumps(q).encode())))
    a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
    if prev:
        t += CH_GAP if prev[0] != row[0][0] else GAP
    clips.append((t, a))
    lines[row[0]] = [round(t, 3), round(t + len(a) / SR, 3), row[1]]
    t += len(a) / SR
    prev = row[0]
T = t + TAIL
n = int(T * SR)
voice = np.zeros(n, np.float32)
for s, a in clips:
    k = int(s * SR)
    voice[k : k + len(a)] += a

# --- 背景音: ゆっくり変わる和音と小さな鐘。計算で作るので権利の問題がない
x = np.arange(n) / SR
music = np.zeros((n, 2), np.float32)
rng = np.random.default_rng(1)
CHORDS = [
    [110, 164.81, 220, 277.18, 329.63],
    [92.5, 138.59, 220, 277.18, 369.99],
    [73.42, 146.83, 220, 293.66, 369.99],
    [82.41, 164.81, 207.65, 246.94, 329.63],
]
L = 9.0
for c in range(int(T / L) + 2):
    c0 = c * L - 2
    idx = np.where((x > c0) & (x < c0 + L + 4))[0]
    if not len(idx):
        continue
    u = x[idx] - c0
    env = np.clip(u / 3.5, 0, 1) * np.clip((L + 4 - u) / 3.5, 0, 1)
    env = env * env * (3 - 2 * env)
    for j, f in enumerate(CHORDS[c % 4]):
        for d in (-0.25, 0.25):
            p = rng.uniform(0, 6.28)
            s = np.sin(2 * np.pi * (f + d) * u + p) + 0.25 * np.sin(4 * np.pi * (f + d) * u + p) * (0.5 + 0.5 * np.sin(0.7 * u + j))
            g = 0.055 / (1 + 0.35 * j)
            music[idx, 0] += s * env * g * (1 + d * 1.6)
            music[idx, 1] += s * env * g * (1 - d * 1.6)
    for b in range(4):
        k = int((c * L + b * L / 4 + rng.uniform(0, 0.05)) * SR)
        if k >= n:
            continue
        z = np.arange(min(int(3 * SR), n - k)) / SR
        f = CHORDS[c % 4][rng.integers(1, 5)] * 4
        s = np.sin(2 * np.pi * f * z) * np.exp(-z * 2.2) * np.minimum(z / 0.01, 1) * 0.018
        pan = rng.uniform(0.3, 0.7)
        music[k : k + len(z), 0] += s * pan
        music[k : k + len(z), 1] += s * (1 - pan)

# --- 話している間は背景音を下げて混ぜる
e = np.convolve(np.abs(voice[::480]), np.ones(60) / 60, "same")
duck = 1 - 0.45 * np.clip(np.interp(x, np.arange(len(e)) * 480 / SR, e) / 0.05, 0, 1)
fade = np.clip(x / 2, 0, 1) * np.clip((T - x) / 4, 0, 1)
out = voice[:, None] * 0.95 + music * (duck * fade)[:, None]
out *= 0.89 / np.abs(out).max()
(HERE / "_generated").mkdir(exist_ok=True)
with wave.open(str(HERE / "_generated/audio.wav"), "wb") as w:
    w.setnchannels(2)
    w.setsampwidth(2)
    w.setframerate(SR)
    w.writeframes((out * 32767).astype(np.int16).tobytes())
(HERE / "timing.json").write_text(json.dumps({"duration": round(T, 3), "lines": lines}, ensure_ascii=False, indent=0), encoding="utf-8")
print(f"長さ {T:.1f} 秒")
