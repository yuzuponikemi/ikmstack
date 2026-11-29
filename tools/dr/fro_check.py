#!/usr/bin/env python3
"""事実→推論→意見（F/R/O）形式の調査レポートを読み、推論の行を機械で検査する.

規約の正本: docs/conventions/research.md「根拠は事実・推論・意見に分けて書く」。
試作と評価は ikmnote E052-R003（E048 の3節で、並べただけの反証3件などを検出）。

レポートの各下位問いの節（`## Q…`）から、次の行を拾う:
  F<n>. <事実> (claim:cNNN)          — `[反]` が付いていれば反証
  R<n>. <推論>〔支 F1・F3／反 F4 → 支持。独立2本〕   — 役割（支／反）は推論ごとに書く
  O<n>. <意見>

検査:
  P1 推論が事実を1つ以上引いている（〔論理〕と書いたものは除く）
  P2 〔〕に書いた独立本数が、引いた事実の出典を derived_from で畳んだ本数と一致する
     （「1研究」は1本、「独立N本」「N研究」はN本として読む）
  P3 強さの語が本数に見合う（「支持」は2本以上。1本なら「1研究」「整合」「示唆」まで）
  P4 事実の行に claim マーカがある
  P5 `[反]` の事実を、どの推論も引いていない（反証を並べただけで扱っていない）
  P6 台帳で stance=refutes の主張を `[反]` 無しで並べている、またはその逆（台帳と表記の食い違い）
  W1 どの推論にも引かれていない事実（警告）

終了コード: 0 = ERROR なし / 1 = ERROR あり / 2 = 入力エラー
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path



def load(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]


def root_of(sid: str, by_sid: dict[str, dict]) -> str:
    """derived_from を辿って原典の source_id を返す（独立本数を数えるため）。"""
    seen = set()
    while sid in by_sid and sid not in seen:
        seen.add(sid)
        d = by_sid[sid].get("derived_from")
        if not d:
            return sid
        sid = d
    return sid

Q_RE = re.compile(r"^## (Q\d+)\b")
F_RE = re.compile(r"^- (F\d+)\.\s*(.*)$")
R_RE = re.compile(r"^- (R\d+)\.\s*(.*)$")
MARK_RE = re.compile(r"\(claim:(c[A-Za-z]*\d+)\)")
BRACKET_RE = re.compile(r"〔([^〕]*)〕")
FREF_RE = re.compile(r"F(\d+)")

# 〔〕内の語 → strength（強い語から順に照合）
STRENGTH_WORDS = [("確立", "established"), ("支持", "supported"), ("整合", "consistent_with"),
                  ("傍証", "consistent_with"), ("示唆", "suggests"), ("可能性", "possible")]


def parse(md: str) -> dict[str, dict]:
    secs: dict[str, dict] = {}
    cur = None
    for line in md.splitlines():
        m = Q_RE.match(line)
        if m:
            cur = secs.setdefault(m.group(1), {"F": {}, "R": {}})
            continue
        if cur is None:
            continue
        m = F_RE.match(line)
        if m:
            body = m.group(2)
            cur["F"][m.group(1)] = {"text": body, "counter": body.startswith("[反]"),
                                    "claims": MARK_RE.findall(body)}
            continue
        m = R_RE.match(line)
        if m:
            body = m.group(2)
            b = BRACKET_RE.findall(body)
            cur["R"][m.group(1)] = {"text": body, "bracket": b[-1] if b else ""}
    return secs


def stated_count(br: str) -> int | None:
    m = re.search(r"独立\s*(\d+)\s*(本|系統)", br) or re.search(r"(\d+)\s*研究", br)
    if m:
        return int(m.group(1))
    return None


def stated_strength(br: str) -> str | None:
    for w, s in STRENGTH_WORDS:
        if w in br:
            return s
    if re.search(r"\d+\s*研究", br):
        return "suggests"  # 「1研究」とだけ書いた場合は、本数の明示として扱い強さは最低限に置く
    return None


def check(secs: dict, claims: dict, by_sid: dict) -> tuple[list[str], list[str]]:
    errs: list[str] = []
    warns: list[str] = []
    for q, sec in secs.items():
        F, R = sec["F"], sec["R"]
        cited_all: set[str] = set()
        for fid, f in F.items():
            if not f["claims"]:
                errs.append(f"[P4] {q} {fid}: 事実の行に claim マーカが無い")
            for cid in f["claims"]:
                c = claims.get(cid)
                if not c:
                    continue
                if c.get("stance") == "refutes" and not f["counter"] and c.get("question_id") == q:
                    errs.append(f"[P6] {q} {fid}: 台帳で refutes の {cid} を [反] 無しで並べている")
                if f["counter"] and c.get("stance") == "supports" and c.get("question_id") == q:
                    warns.append(f"[P6w] {q} {fid}: [反] と書いたが台帳の {cid} は supports（台帳か表記を見直す）")
        for rid, r in R.items():
            br = r["bracket"]
            if br.lstrip().startswith("論理"):
                continue  # 事実ではなく推論どうしの論理で言うもの（引用元は本文に書く）
            refs = [f"F{n}" for n in FREF_RE.findall(br)]
            if not refs:
                errs.append(f"[P1] {q} {rid}: 〔〕で事実を引いていない")
                continue
            missing = [x for x in refs if x not in F]
            if missing:
                errs.append(f"[P1] {q} {rid}: 存在しない事実 {missing}")
            cited_all.update(refs)
            # 役割の明示（v2 文法）: 〔支 F1・F7／反 F8 → …〕。
            # 事実の欄の [反] は「問いの作業仮説に対して」の印で、個々の推論に対する役割とは限らない
            # （E052-R001 の c014、R002 の Emmons）。役割は推論ごとに書かせる。
            m_sup = re.search(r"支\s*([^／/反→]*)", br)
            m_ctr = re.search(r"反\s*([^／/支→]*)", br)
            if m_sup or m_ctr:
                sup = [f"F{n}" for n in FREF_RE.findall(m_sup.group(1))] if m_sup else []
                ctr_f = [f"F{n}" for n in FREF_RE.findall(m_ctr.group(1))] if m_ctr else []
            else:
                warns.append(f"[W2] {q} {rid}: 〔〕に役割（支／反）が無い。[反] の印から推測した")
                sup = [x for x in refs if x in F and not F[x]["counter"]]
                ctr_f = [x for x in refs if x in F and F[x]["counter"]]
            sup = [x for x in sup if x in F]
            roots = {root_of(claims[c]["source_id"], by_sid) for x in sup for c in F[x]["claims"]
                     if c in claims and claims[c].get("source_id")}
            n_stated = stated_count(br)
            if n_stated is not None and n_stated < len(roots) and ("著者重複" in br or "共著" in br):
                warns.append(f"[P2w] {q} {rid}: 出典IDでは {len(roots)} 本だが、著者重複として {n_stated} 本と申告（出典台帳では著者の重なりを判定できない）")
            elif n_stated is not None and n_stated != len(roots):
                errs.append(f"[P2] {q} {rid}: 〔〕は {n_stated} 本だが、引いた事実の出典を畳むと {len(roots)} 本 {sorted(roots)}")
            st = stated_strength(br)
            if st == "supported" and len(roots) < 2:
                errs.append(f"[P3] {q} {rid}: 「支持」だが独立した出典は {len(roots)} 本")
            if st == "established" and len(roots) < 3:
                errs.append(f"[P3] {q} {rid}: 「確立」だが独立した出典は {len(roots)} 本")
        for fid, f in F.items():
            if fid not in cited_all:
                if f["counter"]:
                    errs.append(f"[P5] {q} {fid}: [反] の事実をどの推論も引いていない（並べただけ）")
                else:
                    warns.append(f"[W1] {q} {fid}: どの推論にも引かれていない事実")
    return errs, warns


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("report", type=Path)
    ap.add_argument("--claims", required=True, type=Path)
    ap.add_argument("--sources", required=True, type=Path)
    a = ap.parse_args()
    for p in (a.report, a.claims, a.sources):
        if not p.is_file():
            print(f"[FATAL] ファイルが無い: {p}", file=sys.stderr)
            return 2
    secs = parse(a.report.read_text(encoding="utf-8"))
    n_r = sum(len(s["R"]) for s in secs.values())
    if not n_r:
        print("[FAIL] 推論の行（R1. …）が0件。F/R/O 形式で書かれていないか、見出しが `## Q…` でない")
        return 1
    claims = {c["claim_id"]: c for c in load(a.claims)}
    by_sid = {s["source_id"]: s for s in load(a.sources)}
    errs, warns = check(secs, claims, by_sid)
    for e in errs:
        print(e)
    for w in warns:
        print(w)
    n_f = sum(len(s["F"]) for s in secs.values())
    print(f"\n# fro_check: {a.report.name} — 節 {len(secs)} / 事実 {n_f} / 推論 {n_r}")
    print(f"  ERROR {len(errs)} / WARN {len(warns)}")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
