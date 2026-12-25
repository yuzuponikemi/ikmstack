#!/usr/bin/env python3
"""効果音と BGM を合成して public/sounds/ に書く(素材の利用条件を避けるため自作)。

使い方: uv run --with numpy python make_sounds.py <W>/video
"""
import sys
import wave
from pathlib import Path

import numpy as np

SR = 48000
OUT = Path(sys.argv.pop(1)) / "public" / "sounds"
OUT.mkdir(parents=True, exist_ok=True)
rng = np.random.default_rng(93)


def hz(midi):
    return 440 * 2 ** ((midi - 69) / 12)


def tone(midi, dur, decay, partials=((1, 1.0), (4, 0.25), (10, 0.06)), attack=0.004):
    """木琴に近い、減衰する音。"""
    t = np.arange(int(dur * SR)) / SR
    y = sum(a * np.sin(2 * np.pi * hz(midi) * k * t) * np.exp(-t * decay * (1 + 0.5 * (k - 1))) for k, a in partials)
    return y * np.minimum(1, t / attack) * np.minimum(1, (dur - t) / 0.02)


def add(buf, y, at, gain=1.0):
    i = int(at * SR)
    n = min(len(y), len(buf) - i)
    if n > 0:
        buf[i:i + n] += y[:n] * gain


def save(name, y, peak):
    y = y / np.max(np.abs(y)) * peak
    with wave.open(str(OUT / f"{name}.wav"), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((y * 32767).astype(np.int16).tobytes())


def sweep(f0, f1, dur, decay):
    t = np.arange(int(dur * SR)) / SR
    f = f0 * (f1 / f0) ** (t / dur)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * decay) * np.minimum(1, t / 0.003) * np.minimum(1, (dur - t) / 0.01)


save("pop", sweep(420, 980, 0.11, 22), 0.5)                      # 図が出る
b = np.zeros(int(0.7 * SR)); add(b, tone(83, 0.5, 9), 0); add(b, tone(88, 0.55, 7), 0.11); save("ok", b, 0.5)   # ○
b = np.zeros(int(0.45 * SR))
for at in (0, 0.17):
    t = np.arange(int(0.14 * SR)) / SR
    add(b, np.tanh(3 * np.sin(2 * np.pi * 165 * t)) * np.minimum(1, t / 0.005) * np.minimum(1, (0.14 - t) / 0.02), at)
save("ng", b, 0.28)                                              # ✕
b = np.zeros(int(1.5 * SR))
for i, m in enumerate((72, 76, 79, 84)):
    add(b, tone(m, 1.1, 4), i * 0.09)
save("section", b, 0.5)                                          # 節の変わり目
b = np.zeros(int(1.6 * SR))
for m in (38, 39, 45, 50):
    add(b, tone(m, 1.5, 2.6, ((1, 1), (2, 0.6), (3, 0.4), (5, 0.2))), 0)
save("shock", b, 0.6)                                            # がーん
save("jump", sweep(300, 900, 0.2, 9), 0.4)                       # 驚き

# BGM: 96 BPM・48小節(2分)。ハ長調の穏やかな循環。16小節ごとに和音の並びと旋律の密度を変え、終わりの余韻は頭へ回して継ぎ目を消す
beat = 60 / 96
A = [(48, (60, 64, 67)), (45, (60, 64, 69)), (41, (60, 65, 69)), (43, (59, 62, 67))]
B = [(41, (60, 65, 69)), (43, (59, 62, 67)), (40, (59, 64, 67)), (45, (60, 64, 69))]
C = [(45, (60, 64, 69)), (41, (60, 65, 69)), (48, (60, 64, 67)), (43, (59, 62, 67))]
bars = A * 4 + B * 4 + C * 2 + A * 2
total = int(len(bars) * 4 * beat * SR)
b = np.zeros(total + 3 * SR)
penta = [72, 74, 76, 79, 81, 84]
idx = 2
for n, (bass, chord) in enumerate(bars):
    t0 = n * 4 * beat
    busy = (0.55, 0.22) if n < 16 else (0.35, 0.12) if n < 32 else (0.5, 0.3)   # 旋律の密度
    add(b, tone(bass, 1.6, 2.2, ((1, 1), (2, 0.3))), t0, 0.55)
    add(b, tone(bass + 7, 1.0, 3, ((1, 1), (2, 0.3))), t0 + 2 * beat, 0.35)
    for k in (1, 3):                                             # 裏拍の和音
        for m in chord:
            add(b, tone(m, 0.6, 7), t0 + k * beat, 0.16)
    for k in range(8):                                           # まばらな旋律
        if rng.random() < busy[k % 2]:
            idx = int(np.clip(idx + rng.integers(-2, 3), 0, 5))
            add(b, tone(penta[idx], 0.9, 5), t0 + k * beat / 2, 0.3)
b[:3 * SR] += b[total:total + 3 * SR]
save("bgm", b[:total], 0.5)
print(sorted(p.name for p in OUT.glob("*.wav")))
