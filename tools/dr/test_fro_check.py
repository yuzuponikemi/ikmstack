#!/usr/bin/env python3
"""回帰テスト: fro_check.py（事実→推論→意見の形式検査）.

    python3 tools/dr/test_fro_check.py      # 全件 PASS で終了コード 0
"""
from __future__ import annotations

import subprocess
import sys

# Windows の既定 stdio は cp1252 で、日本語の print が UnicodeEncodeError になる。
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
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


# --- GRADE 型の〔〕（出発点 − 格下げ = 確度） ---
SOURCES["s5"] = {"source_id": "s5", "tier": "vendor"}
CLAIMS["c005"] = {"claim_id": "c005", "question_id": "Q1", "stance": "supports", "source_id": "s5"}
G = """## Q1 問い
- F1. 事実A (claim:c001)
- F2. 事実B (claim:c002)
- F3. [反] 反証C (claim:c003)
- R1. 結論Xと見てよい。〔支 F1・F2／反 F3 → 出発点 high、格下げ 不一致1 → 確度 moderate〕
"""
e, w = run(G)
expect("GRADE: 正しい〔〕は ERROR 0 で、旧文法の警告も出ない", not e and not any(x.startswith("[W3]") for x in w))

e, _ = run(G.replace("確度 moderate", "確度 high"))
expect("GRADE G1: 出発点−格下げと確度が合わない", any(x.startswith("[G1]") for x in e))

e, _ = run(G.replace("格下げ 不一致1", "格下げ なし").replace("確度 moderate", "確度 high").replace("と見てよい", "と言える"))
expect("GRADE G2: 反を挙げたのに不一致を宣言しない", any(x.startswith("[G2]") and "不一致" in x for x in e))

md = G.replace("支 F1・F2／", "支 F1／").replace("格下げ 不一致1", "格下げ 不一致1").replace("確度 moderate", "確度 moderate")
e, _ = run(md)
expect("GRADE G2: 独立1本なのに不精確を宣言しない", any(x.startswith("[G2]") and "不精確" in x for x in e))

md = G.replace("- F2. 事実B (claim:c002)", "- F2. 事実B（利害関係者） (claim:c005)")
e, _ = run(md)
expect("GRADE G2: vendor の出典で偏りを宣言しない", any(x.startswith("[G2]") and "偏り" in x for x in e))

md = G.replace("- F2. 事実B (claim:c002)", "- F2. 事実B（利害関係者） (claim:c005)").replace("不一致1", "不一致1・偏り0")
e, _ = run(md)
expect("GRADE G3: 0段の判断に理由が無い", any(x.startswith("[G3]") for x in e))

md = G.replace("- F2. 事実B (claim:c002)", "- F2. 事実B（利害関係者） (claim:c005)").replace("不一致1", "不一致1・偏り0（自社に不利な結果）")
e, _ = run(md)
expect("GRADE: 0段に理由があれば通る", not e)
e, _ = run(md.replace("（自社に不利な結果）", "(自社に不利な結果)"))
expect("GRADE: 半角括弧の理由も受ける", not e)

e, _ = run(G.replace("と見てよい", "と言える"))
expect("GRADE G4: 確度 moderate なのに「と言える」", any(x.startswith("[G4]") for x in e))

e, _ = run(G.replace("と見てよい", "は明らかだ"))
expect("GRADE G4: 確度の述語が無い", any(x.startswith("[G4]") for x in e))

e, w = run(GOOD)
expect("旧文法は警告 W3（エラーではない）", not e and any(x.startswith("[W3]") for x in w))


# --- 範囲(scope)・研究デザイン(design)・偏りの印(flags)・型 ---
CLAIMS["c011"] = {"claim_id": "c011", "question_id": "Q2", "stance": "supports", "source_id": "s1",
                  "scope": {"models": ["A"], "environments": ["6中5"]}, "design": "intervention"}
CLAIMS["c012"] = {"claim_id": "c012", "question_id": "Q2", "stance": "supports", "source_id": "s2",
                  "scope": {"models": ["B"]}, "design": "observational", "flags": ["circular"]}
S2 = """## Q2 問い
- F1. 事実 (claim:c011)
- R1. 結論と言える。〔支 F1 → 範囲 models=A; environments=6中5 → 出発点 high、格下げ 不精確0（定義どおりの1研究） → 確度 high〕
"""
e, _ = run(S2)
expect("範囲: 支える事実の範囲内なら通る", not e)

e, _ = run(S2.replace("environments=6中5", "environments=*"))
expect("範囲: '*' に広げると間接性を要求(G2)", any(x.startswith("[G2]") and "間接性" in x for x in e))

e, _ = run(S2.replace("models=A;", "models=A,Z;"))
expect("範囲: 前提に無い値を足すと間接性を要求(G2)", any(x.startswith("[G2]") and "間接性" in x for x in e))

md = S2.replace("models=A,Z;", "models=A;").replace("models=A;", "models=A,Z;").replace("格下げ 不精確0（定義どおりの1研究）", "格下げ 不精確0（定義どおりの1研究）・間接性1（Z は類推）").replace("確度 high", "確度 moderate").replace("と言える", "と見てよい")
e, _ = run(md)
expect("範囲: 間接性を宣言すれば通る", not e)

S3 = S2.replace("(claim:c011)", "(claim:c012)").replace("models=A; environments=6中5", "models=B")
e, _ = run(S3)
expect("研究デザイン: 観察研究だけで出発点 high は G5", any(x.startswith("[G5]") for x in e))
expect("偏りの印: circular があれば偏りを要求(G2)", any(x.startswith("[G2]") and "偏り" in x for x in e))

e, _ = run(S2.replace("結論と言える", "この効果は A に限られると言える"))
expect("型: 網羅の語があるのに型を宣言しないと G6", any(x.startswith("[G6]") for x in e))
e, _ = run(S2.replace("結論と言える", "この効果は A に限られると言える").replace("→ 範囲", "→ 型 限定、範囲"))
expect("型: 型 限定 と範囲を書けば通る", not any(x.startswith("[G6]") for x in e))
e, _ = run(S2.replace("結論と言える", "X が原因と言える"))
expect("型: 因果の語があるのに 型 因果 が無いと G6", any(x.startswith("[G6]") for x in e))
e, _ = run(S3.replace("結論と言える", "X が原因と言える").replace("→ 範囲", "→ 型 因果、範囲"))
expect("型: 因果なのに介入研究が無く確度を下げないと G6", any(x.startswith("[G6]") and "介入" in x for x in e))

# --- P7: 引いていない反証 ---
CLAIMS["c099"] = {"claim_id": "c099", "question_id": "Q1", "stance": "refutes", "source_id": "s3", "risk": "supporting"}
e, w = run(GOOD)
expect("P7: risk が supporting の反証でも、引いていなければ警告", any(x.startswith("[P7]") and "c099" in x for x in w) and not e)
del CLAIMS["c099"]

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
