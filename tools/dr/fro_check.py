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
  P7 この問いの反証で、根拠に1件も引いていないもの(risk を問わない。警告。選び方の偏りの網)

  GRADE 型の〔〕（推奨。docs/conventions/research.md「推論の確度は理由を書いて下げる」）:
    〔支 F1・F2／反 F5 → 出発点 high、格下げ 不一致1・偏り0（自社に不利な結果） → 確度 moderate〕
  G1 出発点 − 格下げ = 確度 ／ G2 機械で検出できる理由（不精確・不一致・偏り）の宣言漏れ ／
  G3 0段の判断に理由 ／ G4 推論の文の述語が確度に対応する（high「と言える」moderate「と見てよい」
  low「という読みと整合する」very_low「可能性がある」）
  G5 範囲・研究デザインの整合(台帳に scope / design があるとき) ／
  G6 型: 結論の文に網羅の語(限られる・すべて・常に…)や因果の語(原因…)があれば 型 一般化／限定／因果 を宣言する。
     因果は介入研究が要る。一般化・限定は 範囲 を書く。
  範囲の書き方: 〔支 F1・F2 → 範囲 models=A,B; tasks=C → 出発点 …〕。支える事実の scope の和を越えれば間接性を要求
  W3 旧文法（強さを本数で書く）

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

# GRADE 型の確度（E052-R004 から昇格）。〔支 … → 出発点 high、格下げ 不一致1・不精確1 → 確度 low〕
LV = {"high": 4, "高": 4, "moderate": 3, "中": 3, "low": 2, "低": 2, "very_low": 1, "ごく低": 1}
LV_NAME = {4: "high", 3: "moderate", 2: "low", 1: "very_low"}
LV_RE = r"(very_low|high|moderate|low|ごく低|高|中|低)"
# 確度ごとに推論の文の末尾に置く述語（書き手は強さの語を自分で選ばない）
PHRASE = {4: "と言える", 3: "と見てよい", 2: "という読みと整合する", 1: "可能性がある"}
REASONS = {"間接性": "indirectness", "不一致": "inconsistency", "不精確": "imprecision", "偏り": "risk_of_bias"}
DOWN_RE = re.compile(r"(間接性|不一致|不精確|偏り)(?:のおそれ)?\s*(\d)\s*(（[^）]*）|\([^)]*\))?")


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


BIAS_FLAGS = {"vendor_self_eval", "circular", "llm_judge_only", "coauthor_overlap"}
HIGH_DESIGNS = {"intervention", "replication", "document"}
# 結論の文に紛れる「網羅」「因果」の語。型の宣言が無いまま使うと G6。
# 語の照合は予想した語しか捕まえない(E052-R001)。これは型の宣言を促す網で、言い過ぎ全般の検出ではない。
SCOPE_WORDS = ("限られる", "に限る", "だけである", "のみである", "すべての", "全ての", "常に", "必ず", "例外なく", "一般に")
CAUSE_WORDS = ("原因", "引き起こ", "によって生じ", "のためである", "せいで", "に依存する", "に左右される")
FORMS = {"存在", "比較", "一般化", "限定", "因果", "不在", "記述"}


def parse_scope(br: str) -> dict[str, list[str]] | None:
    """〔… 範囲 models=A,B; tasks=C …〕を読む。無ければ None。"""
    m = re.search(r"範囲\s+([^→〕]+?)(?:\s*→|$)", br)
    if not m:
        return None
    out: dict[str, list[str]] = {}
    for part in re.split(r"[;；]", m.group(1)):
        if "=" in part:
            k, v = part.split("=", 1)
            out[k.strip()] = [x.strip() for x in re.split(r"[,，、]", v) if x.strip()]
    return out or None


def check_grade(q, rid, text, br, m_start, roots, ctr_f, sup, F, claims, by_sid) -> list[str]:
    """GRADE 型の〔〕を検査する。

    G1 出発点 − 格下げの合計 が、書いた確度と一致する（very_low より下には落ちない）
    G2 機械で検出できる格下げの理由が宣言されている
       不精確: 支える事実の独立した出典が2本未満／不一致: 反を挙げている／
       偏り: 支える事実の出典に tier=vendor（利害関係者）がある
       （間接性は台帳に範囲の注釈が無いので検出しない。書き手が宣言する）
    G3 0段（下げない判断）には（理由）を付ける
    G4 推論の文の末尾の述語が、確度に対応する述語になっている
    """
    e: list[str] = []
    start = LV[m_start.group(1)]
    downs = {}
    for name, lv, why in DOWN_RE.findall(br):
        downs[name] = (int(lv), why)
        if int(lv) == 0 and not why:
            e.append(f"[G3] {q} {rid}: {name}0（下げない判断）に（理由）が無い")
    m_fin = re.search(r"確度\s*" + LV_RE, br)
    if not m_fin:
        e.append(f"[G1] {q} {rid}: 〔〕に「確度 X」が無い")
        return e
    final = LV[m_fin.group(1)]
    calc = max(1, start - sum(lv for lv, _ in downs.values()))
    if calc != final:
        e.append(f"[G1] {q} {rid}: 出発点 {LV_NAME[start]} − 格下げ {sum(lv for lv, _ in downs.values())} = {LV_NAME[calc]} だが、確度 {LV_NAME[final]} と書いている")
    need = {}
    if len(roots) < 2:
        need["不精確"] = f"独立 {len(roots)} 本"
    if ctr_f:
        need["不一致"] = f"反 {'・'.join(ctr_f)}"
    vendors = sorted({claims[c]["source_id"] for x in sup for c in F[x]["claims"]
                      if c in claims and by_sid.get(claims[c].get("source_id") or "", {}).get("tier") == "vendor"})
    if vendors:
        need["偏り"] = f"利害関係者の出典 {vendors}"
    # 範囲・研究デザイン・偏りの印(台帳に scope / design / flags があるときだけ見る)
    sup_claims = [claims[c] for x in sup for c in F[x]["claims"] if c in claims]
    inf_scope = parse_scope(br)
    if inf_scope is not None:
        have: dict[str, set] = {}
        for c in sup_claims:
            for k, v in (c.get("scope") or {}).items():
                have.setdefault(k, set()).update(v)
        if not have:
            e.append(f"[G5] {q} {rid}: 範囲を宣言したが、支える事実の台帳に scope が無い(間接性を確かめられない)")
        else:
            extra = [f"{k}={v}" for k, vs in inf_scope.items() for v in vs
                     if "*" not in have.get(k, set()) and v not in have.get(k, set())]
            if extra:
                lv = 2 if any(v.endswith("=*") for v in extra) else 1
                need["間接性"] = f"支える事実の範囲に無い {extra}"
                if "間接性" in downs and downs["間接性"][0] < lv:
                    e.append(f"[G2] {q} {rid}: 間接性は {lv} 段以上({extra})")
    designs = {c.get("design") for c in sup_claims if c.get("design")}
    if designs and start == 4 and not designs & HIGH_DESIGNS:
        e.append(f"[G5] {q} {rid}: 出発点 high だが、支える事実の研究デザインは {sorted(designs)}(介入・再現・文書の記述が無い)")
    flags = sorted({f for c in sup_claims for f in (c.get("flags") or []) if f in BIAS_FLAGS})
    if flags:
        need.setdefault("偏り", f"偏りの印 {flags}")
    # 型(結論の文の網羅・因果)
    body0 = text.split("〔")[0]
    m_form = re.search(r"型\s*(" + "|".join(FORMS) + ")", br)
    form = m_form.group(1) if m_form else None
    if any(w in body0 for w in SCOPE_WORDS) and form not in ("一般化", "限定"):
        e.append(f"[G6] {q} {rid}: 結論の文に網羅の語があるのに、〔〕で 型 一般化／型 限定 を宣言していない")
    if any(w in body0 for w in CAUSE_WORDS) and form != "因果":
        e.append(f"[G6] {q} {rid}: 結論の文に因果の語があるのに、〔〕で 型 因果 を宣言していない")
    if form == "因果" and designs and "intervention" not in designs and start - sum(lv for lv, _ in downs.values()) > 1:
        e.append(f"[G6] {q} {rid}: 型 因果 だが、支える事実に介入研究が無い(確度は very_low まで下げる)")
    if form in ("一般化", "限定") and inf_scope is None:
        e.append(f"[G6] {q} {rid}: 型 {form} には〔〕に 範囲 を書く(何についての一般化・限定かを機械で確かめる)")
    for name, why in need.items():
        if name not in downs:
            e.append(f"[G2] {q} {rid}: 格下げの理由「{name}」を宣言していない（{why}）。下げないなら {name}0（理由）と書く")
    body = text.split("〔")[0]
    if PHRASE[final] not in body:
        e.append(f"[G4] {q} {rid}: 確度 {LV_NAME[final]} の述語「{PHRASE[final]}」が推論の文に無い")
    for lv, ph in PHRASE.items():
        if lv > final and ph in body and ph != PHRASE[final] and not (lv == 4 and PHRASE[final] in body):
            e.append(f"[G4] {q} {rid}: 確度 {LV_NAME[final]} なのに、より強い述語「{ph}」を使っている")
    return e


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
            m_start = re.search(r"出発点\s*" + LV_RE, br)
            if m_start:
                grade_errs = check_grade(q, rid, r["text"], br, m_start, roots, ctr_f, sup, F, claims, by_sid)
                errs.extend(grade_errs)
                continue
            warns.append(f"[W3] {q} {rid}: 旧文法（強さを本数で書く）。〔… → 出発点 X、格下げ … → 確度 Y〕に書き換えを推奨")
            st = stated_strength(br)
            if st == "supported" and len(roots) < 2:
                errs.append(f"[P3] {q} {rid}: 「支持」だが独立した出典は {len(roots)} 本")
            if st == "established" and len(roots) < 3:
                errs.append(f"[P3] {q} {rid}: 「確立」だが独立した出典は {len(roots)} 本")
        # P7: この問いの反証で、根拠に1件も引いていないもの(risk を問わない)。
        # E054: 書き手が判断駆動だけを一覧して書いたため、supporting の反証5件(「LLM で分解すると新たな
        # 事実誤りが入りうる」など)を見落とし、独立の書き手だけが拾った。選び方の偏りの一番安い網。
        cited_claims = {c for f in F.values() for c in f["claims"]}
        silent = sorted(cid for cid, c in claims.items()
                        if c.get("question_id") == q and c.get("stance") == "refutes" and cid not in cited_claims)
        if silent:
            dd = [c for c in silent if claims[c].get("risk") == "decision_driving"]
            warns.append(f"[P7] {q}: 引いていない反証 {len(silent)} 件(うち判断駆動 {len(dd)}): {', '.join(silent[:12])}"
                         + (" …" if len(silent) > 12 else "") + "。並べないなら、なぜ不要かを書き手が判断する")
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
