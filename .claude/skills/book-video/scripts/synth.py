#!/usr/bin/env python3
"""対談台本(JSON)を VOICEVOX で読み上げて 1 本の mp3 にし、字幕と口パク用の時刻を書き出す。

標準ライブラリ + ffmpeg だけで動く。

台本: {"title": "...", "dialogue": [{"speaker": "Zundamon", "line": "...", "yomi"?: "..."}, {"section": "見出し"}, ...]}
使い方:
  python3 synth.py script.json out.mp3 --voices Zundamon=3,Metan=2 [--readings readings.json] [--timing timing.json]

readings.json(どちらも任意):
  {"spoken": {"LGTM": "エルジーティーエム"},                 # 読ませる前の文字の置き換え(長い語から順に当てる)
   "dict": [{"surface": "辛い", "pronunciation": "ツライ", "accent_type": 0}]}   # VOICEVOX のユーザー辞書
"""
from __future__ import annotations

import argparse
import http.client
import io
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path

ENGINE = "http://127.0.0.1:50021"  # "localhost" waits 2 s per request on Windows (IPv6 first)
SILENCE_SECTION_MS = 1500  # 区切り
BACKCHANNEL_CHARS = 10     # この字数以下の行を相づちとみなし、前後の間を短くする
SILENCE_BACKCHANNEL_MS = 100
SILENCE_NATURAL_MS = 280


def _req(method: str, path: str, params: dict | None = None, body: bytes | None = None,
         ctype: str = "application/json") -> bytes:
    url = ENGINE + path + ("?" + urllib.parse.urlencode(params) if params else "")
    r = urllib.request.Request(url, data=body, method=method, headers={"Content-Type": ctype})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(r, timeout=120) as f:
                return f.read()
        except urllib.error.HTTPError:
            raise  # エンジンが返した 4xx/5xx は再試行しない
        except (http.client.HTTPException, ConnectionError, urllib.error.URLError):
            if attempt == 3:
                raise
            time.sleep(1 + attempt)
    raise AssertionError("unreachable")


def register_dict(entries: list[dict]) -> None:
    existing = json.loads(_req("GET", "/user_dict"))
    by_surface = {}
    for uuid, w in existing.items():
        by_surface[w["surface"]] = uuid
    for e in entries:
        # VOICEVOX は surface を全角に正規化して保存する
        params = {"surface": e["surface"], "pronunciation": e["pronunciation"],
                  "accent_type": e.get("accent_type", 1), "word_type": "PROPER_NOUN"}
        hit = next((u for s, u in by_surface.items()
                    if s == e["surface"] or s == _zenkaku(e["surface"])), None)
        if hit:
            _req("PUT", f"/user_dict_word/{hit}", params)
        else:
            _req("POST", "/user_dict_word", params)


def _zenkaku(s: str) -> str:
    return "".join(chr(ord(c) + 0xFEE0) if 0x21 <= ord(c) <= 0x7E else c for c in s)


# 英字の略語と中点は、前後に余計な間が入るので仮名に開いてから読ませる。本ごとの語は readings.json の spoken に足す
SPOKEN = {"Google": "グーグル", "API": "エーピーアイ", "CPU": "シーピーユー",
          "OS": "オーエス", "CI": "シーアイ", "・": ""}


def load_readings(path: str | None) -> None:
    if path and Path(path).exists():
        r = json.loads(Path(path).read_text())
        SPOKEN.update(r.get("spoken", {}))
        register_dict(r.get("dict", []))


def spoken(item: dict) -> str:
    """読ませる文。行に "yomi" があればそれを優先する(読み間違いの個別修正用)。"""
    t = item.get("yomi", item["line"])
    for k, v in sorted(SPOKEN.items(), key=lambda x: -len(x[0])):
        t = t.replace(f" {k} ", v).replace(f"{k} ", v).replace(f" {k}", v).replace(k, v)
    # 「4分の1」は時間の「分」と取られて「ヨンプンノイチ」と読まれる
    return re.sub(r"(?<=[0-9０-９十百千万億兆])分の(?=[0-9０-９一二三四五六七八九十])", "ぶんの", t)


def synth_line(text: str, speaker: int, speed: float, intonation: float) -> tuple[bytes, list]:
    q = json.loads(_req("POST", "/audio_query", {"text": text, "speaker": speaker}))
    q["speedScale"] = speed
    q["intonationScale"] = intonation
    q["prePhonemeLength"] = 0.05
    q["postPhonemeLength"] = 0.05
    wav = _req("POST", "/synthesis", {"speaker": speaker}, json.dumps(q).encode())
    return wav, mouth_shapes(q)


def mouth_shapes(q: dict) -> list:
    """口パク用。[行の先頭からの秒, 母音] の列。母音は a i u e o N(閉じ気味) か ""(閉じる)。"""
    speed = q["speedScale"]
    t = q["prePhonemeLength"] / speed
    out: list = []
    for ph in q["accent_phrases"]:
        for m in ph["moras"] + ([ph["pause_mora"]] if ph.get("pause_mora") else []):
            t += (m.get("consonant_length") or 0) / speed
            v = m["vowel"]
            shape = "" if v in ("pau", "cl") else (v if v == "N" else v.lower())
            if not out or out[-1][1] != shape:
                out.append([round(t, 3), shape])
            t += m["vowel_length"] / speed
    out.append([round(t, 3), ""])
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("script")
    ap.add_argument("out")
    ap.add_argument("--voices", required=True, help="Name=id,Name=id")
    ap.add_argument("--readings")
    ap.add_argument("--speed", type=float, default=1.1)
    ap.add_argument("--intonation", type=float, default=1.0)
    ap.add_argument("--engine", default=ENGINE, help="VOICEVOX 互換 API の URL")
    ap.add_argument("--timing", help="各行の開始・終了秒を書き出す JSON(動画の字幕・口パク用)")
    a = ap.parse_args()
    globals()["ENGINE"] = a.engine

    if not shutil.which("ffmpeg"):
        print("ffmpeg が見つからない", file=sys.stderr)
        return 1
    voices = {k: int(v) for k, v in (p.split("=") for p in a.voices.split(","))}
    load_readings(a.readings)

    doc = json.loads(Path(a.script).read_text())
    items = doc["dialogue"]
    t0 = time.time()
    params = None
    frames: list[bytes] = []
    prev = None
    n = 0
    timing: list[dict] = []
    for it in items:
        if "section" in it:
            timing.append({"section": it["section"]})
            if params:
                frames.append(b"\0" * int(params[2] * SILENCE_SECTION_MS / 1000) * params[1] * params[0])
            prev = None
            continue
        sp = it["speaker"]
        if sp not in voices:
            print(f"声の割り当てが無い話者: {sp}", file=sys.stderr)
            return 1
        wav, mouth = synth_line(spoken(it), voices[sp], a.speed, a.intonation)
        with wave.open(io.BytesIO(wav)) as w:   # in memory: Windows cannot reopen a NamedTemporaryFile
            p = (w.getnchannels(), w.getsampwidth(), w.getframerate())
            if params is None:
                params = p
            elif p != params:
                print(f"形式の違う wav: {p} != {params}", file=sys.stderr)
                return 1
            data = w.readframes(w.getnframes())
        if prev is not None:
            short = min(len(it["line"]), len(prev_line)) <= BACKCHANNEL_CHARS
            ms = SILENCE_BACKCHANNEL_MS if short else SILENCE_NATURAL_MS
            frames.append(b"\0" * int(params[2] * ms / 1000) * params[1] * params[0])
        bps = params[0] * params[1] * params[2]
        start = sum(len(f) for f in frames) / bps
        frames.append(data)
        timing.append({"speaker": sp, "line": it["line"], "start": round(start, 3),
                       "end": round(start + len(data) / bps, 3), "mouth": mouth})
        prev = sp
        prev_line = it["line"]
        n += 1
        if n % 20 == 0:
            print(f"  {n}/{len(items)} 行  {time.time() - t0:.0f}s", flush=True)

    if a.timing:
        Path(a.timing).write_text(json.dumps(timing, ensure_ascii=False, indent=1))
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        with wave.open(tf.name, "wb") as w:
            w.setnchannels(params[0])
            w.setsampwidth(params[1])
            w.setframerate(params[2])
            w.writeframes(b"".join(frames))
        tmp = tf.name
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", tmp, "-codec:a", "libmp3lame",
                    "-b:a", "128k", "-metadata", f"title={doc.get('title', out.stem)}", str(out)],
                   check=True)
    Path(tmp).unlink()
    total = sum(len(f) for f in frames) / (params[0] * params[1] * params[2])
    print(f"完了: {out}  {n}行  音声 {total / 60:.1f}分  合成 {time.time() - t0:.0f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())
