#!/usr/bin/env python3
"""回帰テスト: 検証ゲートは「何も確かめていない」状態で合格を返さない(fail-closed).

発端は E048(2026-11-29): 並行収集で claim_id を cA001 形式にしたところ、
ledger_to_prose_check の正規表現が `c\\d+` 決め打ちで1件も拾わず、照合0件のまま [OK] を返した。
同じ形の穴(0件で合格)を各ゲートについて固定する。

    python3 tools/dr/test_fail_closed.py      # 全件 PASS で終了コード 0
"""
from __future__ import annotations

import sys

# Windows の既定 stdio は cp1252 で、日本語の print が UnicodeEncodeError になる。
for _s in (sys.stdout, sys.stderr):
    if hasattr(_s, "reconfigure"):
        _s.reconfigure(encoding="utf-8", errors="replace")
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from ledger_to_prose_check import check  # noqa: E402
from dr_gate import run_gate  # noqa: E402

V = {"status": "verified", "verifier": "t", "method": "t", "verdict_note": "t", "checked_at": "2026-11-30"}


def claim(cid: str, risk: str = "decision_driving", value=None, status: str = "verified") -> dict:
    v = dict(V, status=status)
    return {"claim_id": cid, "subject": "s", "attribute": "a", "value_raw": str(value),
            "value_num": value, "unit": "%", "claim_type": "fact", "risk": risk,
            "source_url": "https://example.org", "source_accessed": "2026-11-30",
            "verbatim_quote": "q", "citation_axes": {}, "verification": v}


FAILS: list[str] = []


def expect(name: str, cond: bool) -> None:
    print(("PASS " if cond else "FAIL ") + name)
    if not cond:
        FAILS.append(name)


# --- ledger_to_prose_check ---
by_id = {"cA001": claim("cA001", value=25), "cB002": claim("cB002", value=39)}
errs, _, st = check("言及率は 25% (claim:cA001)、もう一方は 39% (claim:cB002)。", by_id)
expect("接頭辞つき ID のマーカを拾う", st["refs"] == 2 and not errs)

errs, _, st = check("言及率は 25% [[cA001]]。", by_id)
expect("[[cA001]] 形式も拾う", st["refs"] == 1 and not errs)

errs, _, _ = check("マーカの無い散文。25% と 39%。", by_id)
expect("判断駆動があるのにマーカ0件なら E0", any(e.startswith("[E0]") for e in errs))

errs, _, _ = check("マーカの無い散文。", {"c1": claim("c1", risk="supporting")})
expect("判断駆動が無い台帳ではマーカ0件でも E0 にしない", not any(e.startswith("[E0]") for e in errs))

errs, _, _ = check("値は 25% (claim:cZ999)。", by_id)
expect("台帳に無い接頭辞つき ID は E1", any(e.startswith("[E1]") for e in errs))

errs, _, _ = check("Obsidian のリンク [[some-note]] は claim ではない。 25% (claim:cA001) 39% (claim:cB002)", by_id)
expect("[[some-note]] を claim マーカと誤認しない", not any("some-note" in e for e in errs))

errs, _, _ = check("言及率は 30% (claim:cA001)。 39% (claim:cB002)", by_id)
expect("接頭辞つき ID でも数値ドリフト E3 を検出", any(e.startswith("[E3]") for e in errs))

errs, _, st = check("本文の数値には `(claim:cNNN)` を打つ。値は 25% (claim:cA001)、39% (claim:cB002)。", by_id)
expect("インラインコード内の記法説明をマーカと誤認しない", st["refs"] == 2 and not errs)

errs, _, st = check("値は 25% `(claim:cA001)`、39% `(claim:cB002)`。", by_id)
expect("バッククォートで囲んだマーカ(house style)を拾う", st["refs"] == 2 and not errs)

errs, _, st = check("マーカは (claim:cNNN) の形で打つ。値は 25% (claim:cA001)、39% (claim:cB002)。", by_id)
expect("仮 ID cNNN をマーカと数えない", st["refs"] == 2 and not errs)

errs, _, st = check("例:\n```\n値 (claim:c777)\n```\n値は 25% (claim:cA001)、39% (claim:cB002)。", by_id)
expect("コードブロック内のマーカ状文字列を数えない", st["refs"] == 2 and not errs)

# --- dr_gate ---
ok, _ = run_gate([], 0.065)
expect("空の台帳は受入不可", not ok)
ok, _ = run_gate([claim("c1", risk="supporting")], 0.065)
expect("判断駆動0件の台帳は受入不可", not ok)
ok, _ = run_gate([claim("c1")], 0.065)
expect("判断駆動が全数 verified なら受入可", ok)


# --- dr_gate R4: 範囲の注釈の独立検証 ---
c = claim("cS1"); c["scope"] = {"models": ["A"]}; c["scope_check"] = {"resolved": False, "missing_qualifiers": ["6中5"]}
ok, _ = run_gate([c], 0.065)
expect("範囲の注釈が出典と合わない判断駆動が残れば受入不可(R4)", not ok)
c["scope_check"] = {"resolved": False, "material": False, "flags_missing": ["preprint"]}
ok, lines = run_gate([c], 0.065)
expect("推論に効かない漏れ(material=false)は WARN で受入可", ok and any("推論に効かない" in l for l in lines))
c["scope_check"] = {"resolved": True}
ok, _ = run_gate([c], 0.065)
expect("範囲の注釈が検証済みなら受入可", ok)
c.pop("scope_check")
ok, lines = run_gate([c], 0.065)
expect("範囲の注釈が未検査なら WARN で受入可(既存の台帳を止めない)", ok and any("未検査" in l for l in lines))

# --- dr_coverage ---
from dr_coverage import run_gate as run_coverage  # noqa: E402

ok, _ = run_coverage([], [], [], None)
expect("下位問い0件の網羅ゲートは受入不可", not ok)
ok, _ = run_coverage([{"question_id": "Q1", "question": "q", "status": "exploratory"}], [], [], None)
expect("全て exploratory の網羅ゲートは受入不可", not ok)

print(f"\n{len(FAILS)} failed")
sys.exit(1 if FAILS else 0)
