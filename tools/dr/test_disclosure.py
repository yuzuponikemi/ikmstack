#!/usr/bin/env python3
"""回帰テスト: ledger_to_prose_check.py の「食い違いの明記」(--disclose).

    python3 tools/dr/test_disclosure.py      # 全件 PASS で終了コード 0

発端(2026-12-18): dr ゲートが散文↔台帳の食い違いでコミットを止め続け、4本の調査が
1台の PC から出られず、origin の INDEX を壊した。明記すれば通す・明記の無い食い違いは
止める、の両方を固定する。
"""
from __future__ import annotations

import json
import os
import subprocess
import sys

# Windows の既定 stdio は cp1252 で、日本語の print が UnicodeEncodeError になる。
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TOOL = HERE / "ledger_to_prose_check.py"
FAILS: list[str] = []


def expect(name: str, cond: bool) -> None:
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def claim(cid: str, value: float) -> dict:
    v = {"status": "verified", "verifier": "t", "method": "t", "verdict_note": "t",
         "checked_at": "2026-12-18"}
    return {"claim_id": cid, "subject": "s", "attribute": "a", "value_raw": str(value),
            "value_num": value, "unit": "%", "claim_type": "fact", "risk": "decision_driving",
            "source_url": "https://example.org", "source_accessed": "2026-12-18",
            "verbatim_quote": "q",
            "citation_axes": {"reachable": None, "relevant": None, "supports": None},
            "verification": v}


def run(prose: Path, ledger: Path, *extra: str) -> tuple[int, str]:
    p = subprocess.run([sys.executable, str(TOOL), str(prose), str(ledger), *extra],
                       capture_output=True, text=True, encoding="utf-8",
                       env=dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8"))
    return p.returncode, p.stdout + p.stderr


with tempfile.TemporaryDirectory() as td:
    d = Path(td)
    ledger = d / "claims.jsonl"
    ledger.write_text("\n".join(json.dumps(claim(c, v)) for c, v in (("c001", 8.0), ("c002", 20.0))),
                      encoding="utf-8")
    prose = d / "r.md"
    prose.write_text("# R\n\n- 割合は 9% (claim:c001)\n- 比率は 20% (claim:c002)\n", encoding="utf-8")

    rc, out = run(prose, ledger)
    expect("明記の無い食い違いは止める(rc=1)", rc == 1 and "[FAIL]" in out)

    rc, out = run(prose, ledger, "--disclose")
    text = prose.read_text(encoding="utf-8")
    expect("--disclose で明記すると通る(rc=0, [DISCLOSED])", rc == 0 and "[DISCLOSED]" in out)
    expect("明記ブロックが本文に入る", "gen:dr-open-issues:start" in text and "[E3]" in text)

    rc, out = run(prose, ledger)
    expect("明記済みのまま再検査しても通る(ブロックの中身は照合しない)", rc == 0)

    prose.write_text(text.replace("比率は 20%", "比率は 30%"), encoding="utf-8")
    rc, out = run(prose, ledger)
    expect("新しく増えた食い違いは明記が無いので止める", rc == 1 and "明記されていないもの 1 件" in out)

    prose.write_text(prose.read_text(encoding="utf-8").replace("9% (claim:c001)", "8% (claim:c001)")
                     .replace("比率は 30%", "比率は 20%"), encoding="utf-8")
    rc, out = run(prose, ledger)
    expect("直ったら古い項目を警告(止めない)", rc == 0 and "もう出ていない項目" in out)
    rc, out = run(prose, ledger, "--disclose")
    expect("食い違いが0件なら --disclose でブロックを消す",
           rc == 0 and "[OK]" in out and "gen:dr-open-issues" not in prose.read_text(encoding="utf-8"))

print(f"\n{len(FAILS)} failure(s)")
sys.exit(1 if FAILS else 0)
