#!/usr/bin/env python3
"""回帰テスト: fro_check.py（事実→推論→意見の形式検査）.

    python3 tools/dr/test_fro_check.py      # 全件 PASS で終了コード 0
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from fro_check import check, parse  # noqa: E402

CLAIMS = {
    "c001": {"claim_id": "c001", "question_id": "Q1", "stance": "supports", "source_id": "s1"},
    "c002": {"claim_id": "c002", "question_id": "Q1", "stance": "supports", "source_id": "s2"},
    "c003": {"claim_id": "c003", "question_id": "Q1", "stance": "refutes", "source_id": "s3"},
    "c004": {"claim_id": "c004", "question_id": "Q1", "stance": "supports", "source_id": "s4"},
}
SOURCES = {"s1": {"source_id": "s1"}, "s2": {"source_id": "s2"}, "s3": {"source_id": "s3"},
           "s4": {"source_id": "s4", "derived_from": "s1"}}  # s4 は s1 の孫引き

FAILS: list[str] = []


def expect(name: str, cond: bool) -> None:
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


def run(md: str):
    return check(parse(md), CLAIMS, SOURCES)


GOOD = """## Q1 問い
- F1. 事実A (claim:c001)
- F2. 事実B (claim:c002)
- F3. [反] 反証C (claim:c003)
- R1. 結論〔支 F1・F2／反 F3 → 支持。独立2本〕
"""
e, w = run(GOOD)
expect("正しい形式は ERROR 0", not e)

e, _ = run(GOOD.replace("／反 F3", ""))
expect("[反] の事実をどの推論も引かないと P5", any(x.startswith("[P5]") for x in e))

e, _ = run(GOOD.replace("支 F1・F2／", "支 F1／").replace("独立2本", "独立1本"))
expect("「支持」で独立1本なら P3", any(x.startswith("[P3]") for x in e))

e, _ = run(GOOD.replace("独立2本", "独立3本"))
expect("〔〕の本数が出典を畳んだ本数と違えば P2", any(x.startswith("[P2]") for x in e))

md = GOOD.replace("- F2. 事実B (claim:c002)", "- F2. 事実B（孫引き） (claim:c004)")
e, _ = run(md)
expect("孫引きを畳んで本数を数える（s4→s1 で1本）", any(x.startswith("[P2]") or x.startswith("[P3]") for x in e))

md = GOOD.replace("- R1. 結論〔支 F1・F2／反 F3 → 支持。独立2本〕",
                  "- R1. 結論〔支 F1・F2／反 F3 → 支持。独立2本〕\n- R2. 別の結論〔支 F3 → 示唆。1研究〕")
e, _ = run(md)
expect("[反] の事実をある推論の支えに使える（役割は推論ごと）", not e)

e, w = run(GOOD.replace("独立2本", "独立1本（著者重複）"))
expect("著者重複の申告は ERROR でなく警告", not any(x.startswith("[P2]") for x in e) and any(x.startswith("[P2w]") for x in w))

e, _ = run(GOOD.replace("- F3. [反] 反証C (claim:c003)", "- F3. 反証C (claim:c003)").replace("／反 F3", "／反 F3"))
expect("台帳で refutes の主張を [反] 無しで並べると P6", any(x.startswith("[P6]") for x in e))

e, _ = run(GOOD.replace(" (claim:c001)", ""))
expect("事実の行にマーカが無いと P4", any(x.startswith("[P4]") for x in e))

e, _ = run(GOOD.replace("〔支 F1・F2／反 F3 → 支持。独立2本〕", "〔支持〕"))
expect("事実を引かない推論は P1", any(x.startswith("[P1]") for x in e))

# fail-closed: 推論の行が0件なら FAIL
with tempfile.TemporaryDirectory() as d:
    dp = Path(d)
    (dp / "r.md").write_text("## Q1\n- F1. 事実 (claim:c001)\n", encoding="utf-8")
    (dp / "c.jsonl").write_text('{"claim_id":"c001"}\n', encoding="utf-8")
    (dp / "s.jsonl").write_text("", encoding="utf-8")
    rc = subprocess.run([sys.executable, str(HERE / "fro_check.py"), str(dp / "r.md"),
                         "--claims", str(dp / "c.jsonl"), "--sources", str(dp / "s.jsonl")],
                        capture_output=True).returncode
    expect("推論の行が0件なら FAIL（fail-closed）", rc == 1)

print(f"\n{len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
