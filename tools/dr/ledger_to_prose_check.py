#!/usr/bin/env python3
"""散文↔台帳の追跡検査.

検証可能なレポートは、散文中の各数値・断定に `(claim:cNNN)` か `[[cNNN]]` の
マーカで台帳行を紐づける。
本スクリプトは散文側の citation_error_rate を測り、次を検査する:

  E1 壊れた参照 : 散文が台帳に無い claim_id を参照
  E2 未検証参照 : 散文が verified でない主張を確定として参照
                  (段落に「要確認/暫定/未検証」等の明記がある場合、および補足主張を
                   抜き取りで非選定にした場合は W3 に降格 — 正直なラベル付けを罰しない)
  E3 数値ドリフト: マーカ直前の数値が、参照先台帳行の value_num と食い違う
                  (例: 散文「8 µm (claim:c001)」だが台帳は 8.2 µm)
                  見るのは**マーカと同じ文・同じ箇条書き項目・同じ表セル**の中だけ。
                  境目(改行 / 。 / ! / ? / ; / 表の | )を越えた数値は拾わない
  E0 照合0件   : 台帳に判断駆動の主張があるのに、散文のマーカが1件も無い
                  (fail-closed。何も照合していないのに OK を返さない)
  W1 未追跡数値 : 数値+単位がどのマーカからも離れている(出典紐づけ漏れの疑い)
  W2 未使用主張 : 台帳の decision_driving が散文から一度も参照されない

使い方:
    python3 tools/dr/ledger_to_prose_check.py <prose.md> <claims.jsonl>
    python3 tools/dr/ledger_to_prose_check.py <prose.md> <claims.jsonl> --disclose

食い違いの明記(disclosure):
  ERROR を直す前にコミットしたいとき(/dr-audit は後で回す)、`--disclose` で散文の末尾に
  「未照合の食い違い」節(生成ブロック)を書き込む。今の ERROR がすべてブロックに載って
  いれば ERROR は「明記済み」として扱い、終了コード 0(+ `[DISCLOSED]` の行)を返す。
  ブロックに無い ERROR が1件でもあれば従来どおり 1。ブロックの中身は照合の対象外。
  **なぜ**: ゲートの役目は食い違いを黙って残さないこと。読み手に見える形で明記されて
  いれば止める理由は無く、止めると「コミットできない記録が1台の PC に溜まる」
  (2026-12 に E073・E074・E075・E083 が溜まり、origin の INDEX を壊した)。

終了コード: 0 = ERROR なし、または全 ERROR が明記済み / 1 = 明記されていない ERROR あり / 2 = ファイル無し等
dr_gate の R3(台帳内引用整合)に対し、本スクリプトは散文側を見る。
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from validate_ledger import load_and_validate
from numeric_compare import compare, _decimals_of

# claim_id の形は決め打ちしない(実例 E048: 並行収集で cA001 形式にしたら `c\d+` 決め打ちの
# 正規表現が1件も拾わず、照合0件のまま [OK] を返した)。`(claim:…)` は書式が一意なので
# 中身を何でも受け、台帳に無ければ E1 にする。`[[…]]` は Obsidian のリンクと衝突するので
# 「c + 英字0個以上 + 数字」の形に限る。
MARKER_RE = re.compile(r"\(claim:([^)\s]+)\)|\[\[(c[A-Za-z]*\d+)\]\]")
# 数値+任意の単位(measurement っぽいものだけ拾う)
NUM_UNIT_RE = re.compile(
    r"([-+]?\d[\d,]*\.?\d*)\s*(%|g|kg|mg|µg|µL|uL|mL|L|µm|um|mm|nm|JPY|円|V|h|min|s|℃)?",
)


# マーカの手前を遡るときに越えてはいけない境目。
# **なぜ要るか**: 距離だけで数値を拾うと、隣の文・隣の箇条書き・隣のセルの数値を
# 主張値と突き合わせて偽の E3 を出す(実例 E007: 「51%…(2023年は41%)」の比較年の値や、
# 直前の箇条書きの数値を拾った)。回避を書き手の配慮に頼らず、ツール側で切る。
# ASCII のピリオドは小数点にも使うので、単独では境目にしない(後ろに空白が続く場合のみ)。
_LOCAL_BOUNDARY_RE = re.compile(r"[\n。．！？!?；;|]|\.\s")


def _clip_to_local_unit(seg: str) -> str:
    """seg の末尾から見て、直近の境目より後ろ(=マーカと同じ文・同じ項目)だけを残す。"""
    last = None
    for m in _LOCAL_BOUNDARY_RE.finditer(seg):
        last = m.end()
    return seg if last is None else seg[last:]


def _num_before(text: str, pos: int, window: int = 60):
    """pos の手前 window 文字から、最後に出る数値(+単位)を返す。無ければ None。

    window 内であっても、**マーカと同じ文・同じ箇条書き項目・同じ表セルの中**しか見ない
    (`_clip_to_local_unit`)。境目を越えた数値は「マーカが指す値」ではないため。
    """
    seg = _clip_to_local_unit(text[max(0, pos - window):pos])
    last = None
    for m in NUM_UNIT_RE.finditer(seg):
        raw = m.group(1)
        if not any(ch.isdigit() for ch in raw):
            continue
        last = (raw, (m.group(2) or "").strip())
    if not last:
        return None
    raw, unit = last
    try:
        val = float(raw.replace(",", ""))
    except ValueError:
        return None
    return val, unit, raw


# 散文が「確定ではない」と明記しているかを判定する語。reporting.md「事実と仮説を分ける」の
# 語頭ラベル(確定 / 仮説 / 暫定値(要再測) / 要確認)と、検証状態の明示表現に合わせる。
HEDGE_WORDS = ("要確認", "暫定", "未検証", "未了", "仮説", "unverified", "unreachable")


def _is_hedged(prose: str, pos: int) -> bool:
    """マーカ位置を含む段落に「確定ではない」旨の明記があるか。

    段落 = 空行で区切られた塊。段落単位で見るのは、語頭ラベル(『**要確認:** …』)が
    その段落全体に掛かる書き方を規約が採っているため(行単位だと箇条書きの2行目以降を
    取りこぼす)。
    """
    start = prose.rfind("\n\n", 0, pos) + 2
    end = prose.find("\n\n", pos)
    if end == -1:
        end = len(prose)
    para = prose[start:end]
    return any(w in para for w in HEDGE_WORDS)


_CODE_RE = re.compile(r"```.*?```|`[^`\n]*`", re.S)

# 「未照合の食い違い」の生成ブロック(--disclose が書く)。中身は照合しない。
DISCLOSE_START = "<!-- gen:dr-open-issues:start -->"
DISCLOSE_END = "<!-- gen:dr-open-issues:end -->"
_DISCLOSE_RE = re.compile(re.escape(DISCLOSE_START) + r".*?" + re.escape(DISCLOSE_END), re.S)
_DISCLOSED_ITEM_RE = re.compile(r"^- `(\[E\d\] .*)`$", re.M)


def disclosed_errors(prose: str) -> set[str]:
    """ERROR lines listed in the generated disclosure block (empty set if no block)."""
    m = _DISCLOSE_RE.search(prose)
    return set(_DISCLOSED_ITEM_RE.findall(m.group(0))) if m else set()


def render_disclosure(errors: list[str], prose_name: str) -> str:
    items = "\n".join(f"- `{e.replace('`', chr(39))}`" for e in errors)
    return (f"{DISCLOSE_START}\n"
            "## 未照合の食い違い(自動生成・dr-audit 前)\n\n"
            "> 本文の数値と出典台帳(claims.jsonl)を機械で突き合わせて見つかった食い違い。"
            "**検査ツールの誤検出を含む**(マーカ番号の数字を拾う、「減」の符号、隣の数値など)。"
            "`/dr-audit` で1件ずつ判定するまで、ここに挙がった数値は未確定として読む。"
            f"再生成: `python3 tools/dr/ledger_to_prose_check.py {prose_name} <claims.jsonl> --disclose`\n\n"
            f"{items}\n{DISCLOSE_END}")


def write_disclosure(prose_path: Path, errors: list[str]) -> None:
    text = prose_path.read_text(encoding="utf-8")
    if not errors:
        new = _DISCLOSE_RE.sub("", text).rstrip() + "\n"
    else:
        block = render_disclosure(errors, prose_path.name)
        new = (_DISCLOSE_RE.sub(lambda _m: block, text) if _DISCLOSE_RE.search(text)
               else text.rstrip() + "\n\n" + block + "\n")
    if new != text:
        prose_path.write_text(new, encoding="utf-8")
# 記法の説明に出てくる仮の ID(cNNN / cXXX / c###)。マーカとして数えない。
_PLACEHOLDER_ID_RE = re.compile(r"^c[A-Za-z]*?(N{2,}|X{2,}|#{2,})$")


def _blank_code(prose: str) -> str:
    """コードブロックとインラインコードの中身を同じ長さの空白に置き換える。

    ただし **マーカ1個だけのインラインコード**(`` `(claim:c004)` ``)は残す — 台帳の
    house style がマーカをバッククォートで囲んで書くため(E007・E010)。消すのは、
    コード例や記法説明に紛れたマーカ状の文字列。位置を保つので E3 と段落判定はそのまま使える。
    """
    def repl(m: re.Match) -> str:
        body = m.group(0)
        inner = body.strip("`")
        if MARKER_RE.fullmatch(inner):
            return body
        return re.sub(r"[^\n]", " ", body)
    prose = _DISCLOSE_RE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), prose)
    return _CODE_RE.sub(repl, prose)


def check(prose: str, by_id: dict[str, dict]) -> tuple[list[str], list[str], dict]:
    prose = _blank_code(prose)
    errors: list[str] = []
    warns: list[str] = []
    refs: list[str] = []

    for m in MARKER_RE.finditer(prose):
        cid = m.group(1) or m.group(2)
        if _PLACEHOLDER_ID_RE.match(cid):
            continue  # 記法説明の仮 ID(`(claim:cNNN)` など)
        refs.append(cid)
        claim = by_id.get(cid)
        if claim is None:
            errors.append(f"[E1] 壊れた参照: 台帳に無い {cid}")
            continue
        verification = claim.get("verification") or {}
        status = verification.get("status")
        if status != "verified":
            # 規約(reporting.md「いつ検証するか」)は「潰せなかった数値は成果物から落とすか
            # 『暫定』と明記する」を許している。散文がその明記をしている場合、または
            # 補足主張を抜き取りで意図的に検証対象外にした場合は、E2(差し戻し)ではなく
            # W3(注意)に落とす — さもないと「正直にラベルを付けた散文」が
            # 「ラベルを外した散文」より強く罰せられ、ラベルを外す誘因が生まれる。
            if _is_hedged(prose, m.start()):
                warns.append(
                    f"[W3] 未検証参照(暫定と明記あり): {cid} (status={status})"
                )
            elif verification.get("method") == "sampled-skip":
                warns.append(
                    f"[W3] 未検証参照(抜き取りで非選定): {cid} (status={status})"
                )
            else:
                errors.append(
                    f"[E2] 未検証参照: {cid} を確定として引用(status={status})"
                )
        # E3 数値ドリフト
        found = _num_before(prose, m.start())
        vnum = claim.get("value_num")
        if found and isinstance(vnum, (int, float)) and not isinstance(vnum, bool):
            pval, punit, praw = found
            decimals = _decimals_of(praw, pval)
            ok, _, detail = compare(pval, float(vnum), decimals)
            if not ok:
                errors.append(
                    f"[E3] 数値ドリフト: 散文 {praw}{punit} vs 台帳 {cid}={vnum}{claim.get('unit') or ''} ({detail})"
                )

    # W1 未追跡数値: マーカから遠い measurement
    marker_spans = [m.span() for m in MARKER_RE.finditer(prose)]

    def near_marker(pos: int, window: int = 60) -> bool:
        return any(abs(pos - s[0]) <= window or abs(pos - s[1]) <= window for s in marker_spans)

    for m in NUM_UNIT_RE.finditer(prose):
        if not m.group(2):  # 単位が無い数値は measurement と見なさない(誤検出抑制)
            continue
        if not any(ch.isdigit() for ch in m.group(1)):
            continue
        if not near_marker(m.start()):
            warns.append(f"[W1] 未追跡数値: '{m.group(1)}{m.group(2)}'(近傍に claim マーカ無し)")

    # W2 未使用の decision_driving
    referenced = set(refs)
    for cid, claim in by_id.items():
        if claim.get("risk") == "decision_driving" and cid not in referenced:
            warns.append(f"[W2] 未使用の判断駆動主張: {cid} {claim.get('subject')} / {claim.get('attribute')}")

    # E0 照合0件: 何も確かめていないのに合格させない(fail-closed)
    n_dd = sum(1 for c in by_id.values() if c.get("risk") == "decision_driving")
    if not refs and n_dd:
        errors.insert(0,
            f"[E0] 照合0件: 台帳に判断駆動の主張が {n_dd} 件あるのに、散文に claim マーカが1件も無い"
            "(マーカ未記入か、マーカの書式が認識されていない)")

    rate_total = len(refs)
    rate_bad = len([e for e in errors if e.startswith(("[E1]", "[E2]", "[E3]"))])  # E0 は率に含めない
    stats = {"refs": rate_total, "bad": rate_bad,
             "rate": (rate_bad / rate_total) if rate_total else 0.0}
    return errors, warns, stats


def main() -> int:
    ap = argparse.ArgumentParser(description="散文↔台帳の追跡検査(R003 A1)")
    ap.add_argument("prose", help="散文 markdown へのパス")
    ap.add_argument("ledger", help="claims.jsonl へのパス")
    ap.add_argument("--quiet", action="store_true", help="WARN を抑制")
    ap.add_argument("--disclose", action="store_true",
                    help="今の ERROR を散文末尾の「未照合の食い違い」ブロックに書き込む(無ければ消す)")
    args = ap.parse_args()

    prose_path, ledger_path = Path(args.prose), Path(args.ledger)
    for p in (prose_path, ledger_path):
        if not p.is_file():
            print(f"[FATAL] ファイルが無い: {p}", file=sys.stderr)
            return 2

    records, issues = load_and_validate(ledger_path)
    if [i for i in issues if i.level == "ERROR"]:
        print("[FATAL] 台帳にスキーマエラー。先に validate_ledger を通すこと。")
        return 2
    by_id = {r.get("claim_id"): r for r in records}

    errors, warns, stats = check(prose_path.read_text(encoding="utf-8"), by_id)
    if args.disclose:
        write_disclosure(prose_path, errors)
        print(f"wrote disclosure block ({len(errors)} item(s)) into {prose_path.name}")
    listed = disclosed_errors(prose_path.read_text(encoding="utf-8"))
    key = lambda e: e.replace("`", "'")  # noqa: E731 — the block stores items inside `...`
    undisclosed = [e for e in errors if key(e) not in listed]
    stale = len(listed - {key(e) for e in errors})
    for e in errors:
        print(e if e in undisclosed else f"{e}  (明記済み)")
    if not args.quiet:
        for w in warns:
            print(w)

    print(f"\n# ledger_to_prose_check: {prose_path.name}")
    print(f"  参照マーカ {stats['refs']} 件 / 散文側 citation_error_rate = "
          f"{stats['rate']:.1%} ({stats['bad']}/{stats['refs']})")
    print(f"  ERROR {len(errors)} / WARN {len(warns)}")
    if stale:
        print(f"  ⚠ 明記ブロックに、もう出ていない項目が {stale} 件残っている(--disclose で更新)")
    if undisclosed:
        print(f"[FAIL] 散文と台帳の追跡に破れあり(本文に明記されていないもの {len(undisclosed)} 件)。")
        print("  → 直すか、後で /dr-audit するなら --disclose で本文に明記してからコミットする。")
        return 1
    if errors:
        print(f"[DISCLOSED] 食い違い {len(errors)} 件はすべて本文の「未照合の食い違い」節に明記済み"
              "(/dr-audit 待ち)。")
        return 0
    print("[OK] 散文の参照は全て検証済み台帳行に追跡可能。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
