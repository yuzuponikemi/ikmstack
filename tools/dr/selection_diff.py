#!/usr/bin/env python3
"""同じ台帳から書いた2つの根拠(F/R/O 形式)を比べ、事実の選び方と結論の強さの違いを出す.

選択と強調の偏りは、台帳上はどの選び方も正しいので、合否の検査では捕まらない(E054 で確認)。
そこで、同じ台帳だけを渡した独立の書き手(エージェント)に根拠を書かせ、元の書き手と突き合わせる。
**これは合否ではなく、人が読むための差分**である。

出すもの(下位問いごと):
  - 引いた主張の重なり(Jaccard)と、片方だけが引いた主張(stance・risk つき)
  - **片方だけが引いた反証**(stance=refutes)— 黙った反証の候補
  - 推論の確度の分布(high/moderate/low/very_low の件数)と平均
  - どちらも引かなかった判断駆動の反証(両方が黙った反証)

    python3 tools/dr/selection_diff.py <元の根拠.md> <独立の根拠.md> --claims <claims.jsonl>

正本: docs/conventions/research.md「事実の選び方の偏りを独立の書き手で見る」
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from fro_check import parse, load, LV, LV_RE  # noqa: E402


def certainties(sec: dict) -> list[int]:
    out = []
    for r in sec["R"].values():
        m = re.search(r"確度\s*" + LV_RE, r["bracket"])
        if m:
            out.append(LV[m.group(1)])
    return out


def cited(sec: dict) -> set[str]:
    return {c for f in sec["F"].values() for c in f["claims"]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("a", type=Path, help="元の書き手の根拠")
    ap.add_argument("b", type=Path, help="独立の書き手の根拠")
    ap.add_argument("--claims", required=True, type=Path)
    a = ap.parse_args()
    for p in (a.a, a.b, a.claims):
        if not p.is_file():
            print(f"[FATAL] ファイルが無い: {p}", file=sys.stderr)
            return 2
    A = parse(a.a.read_text(encoding="utf-8"))
    B = parse(a.b.read_text(encoding="utf-8"))
    claims = {c["claim_id"]: c for c in load(a.claims)}
    qs = sorted(set(A) | set(B), key=lambda q: int(q[1:]))
    if not qs:
        print("[FAIL] どちらにも `## Q…` の節が無い")
        return 1
    tag = lambda c: f"{c}({claims.get(c, {}).get('stance', '?')[:3]},{'dd' if claims.get(c, {}).get('risk') == 'decision_driving' else 'sup'})"
    name = {4: "high", 3: "moderate", 2: "low", 1: "very_low"}
    print(f"# selection_diff: A={a.a.name} / B={a.b.name}\n")
    tot_j = []
    for q in qs:
        sa, sb = cited(A.get(q, {"F": {}})), cited(B.get(q, {"F": {}}))
        j = len(sa & sb) / len(sa | sb) if sa | sb else 1.0
        tot_j.append(j)
        print(f"## {q}  重なり {len(sa & sb)} / 和 {len(sa | sb)}  (Jaccard {j:.2f})")
        only_a, only_b = sorted(sa - sb), sorted(sb - sa)
        print(f"  A だけ: {', '.join(tag(c) for c in only_a) or '—'}")
        print(f"  B だけ: {', '.join(tag(c) for c in only_b) or '—'}")
        ref_a = [c for c in only_b if claims.get(c, {}).get("stance") == "refutes"]
        ref_b = [c for c in only_a if claims.get(c, {}).get("stance") == "refutes"]
        if ref_a:
            print(f"  ⚠ A が引かず B が引いた反証: {', '.join(ref_a)}")
        if ref_b:
            print(f"  ⚠ B が引かず A が引いた反証: {', '.join(ref_b)}")
        both_silent = sorted(c for c, x in claims.items() if x.get("question_id") == q and x.get("stance") == "refutes"
                             and x.get("risk") == "decision_driving" and c not in sa | sb)
        if both_silent:
            print(f"  ⚠ どちらも引かなかった判断駆動の反証: {', '.join(both_silent)}")
        ca, cb = certainties(A.get(q, {"R": {}})), certainties(B.get(q, {"R": {}}))
        fmt = lambda xs: " ".join(f"{name[k]}×{xs.count(k)}" for k in (4, 3, 2, 1) if xs.count(k)) or "—"
        ma = sum(ca) / len(ca) if ca else 0
        mb = sum(cb) / len(cb) if cb else 0
        print(f"  確度 A: {fmt(ca)}（平均 {ma:.2f}） / B: {fmt(cb)}（平均 {mb:.2f}）\n")
    print(f"全体の Jaccard 平均 {sum(tot_j) / len(tot_j):.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
