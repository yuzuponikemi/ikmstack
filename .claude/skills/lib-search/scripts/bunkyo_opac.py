#!/usr/bin/env python3
"""文京区立図書館 OPAC の蔵書検索(読み取り専用)。

使い方:
  bunkyo_opac.py --title "スタッフエンジニアの道"
  bunkyo_opac.py --title "Release It" --author Nygard
  bunkyo_opac.py --batch queries.tsv [--json]   # 1行 = title<TAB>author(任意)

出力: 検索語ごとにヒット件数・所蔵館の内訳・各資料(書誌番号/タイトル/著者/出版者/出版年/在架)。
ログイン・予約は扱わない(予約カート操作はしない)。標準ライブラリのみ。
"""
from __future__ import annotations

import argparse
import html
import http.cookiejar
import json
import re
import sys
import time
import urllib.parse
import urllib.request

BASE = "https://www.lib.city.bunkyo.tokyo.jp/opw/OPW/"
UA = "Mozilla/5.0 (personal OPAC lookup script)"
QUAL = {"title": "MZTI", "author": "MZAU", "publisher": "ZPB"}


class Opac:
    def __init__(self) -> None:
        self.cj = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cj))
        self.sid = None
        self.referer = BASE + "OPWSRCH1.CSP?DB=LIB&MODE=1"

    def _get(self, url: str) -> str:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": self.referer})
        with self.op.open(req, timeout=30) as r:
            return r.read().decode("utf-8", "replace")

    def _session(self) -> None:
        t = self._get(self.referer)
        m = re.search(r'name="SID" value="([^"]+)"', t)
        if not m:
            raise RuntimeError("SID が取れない(検索画面の形が変わった可能性)")
        self.sid = m.group(1)

    def search(self, title: str = "", author: str = "", publisher: str = "", count: int = 50,
               books_only: bool = True) -> dict:
        if self.sid is None:
            self._session()
        params = [("DB", "LIB"), ("SID", self.sid), ("PID2", "OPWSRCH1"), ("MODE", "1"),
                  ("FLG", "SEARCH"), ("WRTCOUNT", str(count))]
        if books_only:  # 資料区分=図書(CD・DVD 等を除く)
            params.append(('LOCAL("LIB","SK41","1")', "on2"))
        i = 0
        for key, val in (("title", title), ("author", author), ("publisher", publisher)):
            if not val:
                continue
            i += 1
            params += [(f"opr({i})", "OR" if i == 1 else "AND"), (f"qual({i})", QUAL[key]), (f"text({i})", val)]
        if i == 0:
            raise ValueError("title/author/publisher のどれかが必要")
        url = BASE + "OPWSRCHLIST.CSP?" + urllib.parse.urlencode(params)
        return parse(self._get(url))


def _txt(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def parse(t: str) -> dict:
    out: dict = {"query": "", "hits": 0, "branches": {}, "items": []}
    m = re.search(r"検索語：.*?</span>(.*?)<span", t, re.S)
    if m:
        out["query"] = _txt(m.group(1))
    m = re.search(r"件数： </span>(\d+)件", t)
    out["hits"] = int(m.group(1)) if m else 0
    for name, n in re.findall(r'id="a_SK51_\d+">\s*<a [^>]*>(.*?)&nbsp;<span[^>]*>\((\d+)\)', t, re.S):
        out["branches"][_txt(name)] = int(n)
    for row in re.findall(r"<TR[^>]*>(.*?)</TR>", t, re.S | re.I):
        if "bno_" not in row:
            continue
        cells = re.findall(r"<TD[^>]*>(.*?)</TD>", row, re.S | re.I)
        if len(cells) < 8:
            continue
        bno = re.search(r'name="bno_\d+" value="([^"]+)"', row)
        out["items"].append({
            "bno": bno.group(1) if bno else "",
            "kind": _txt(cells[2]), "title": _txt(cells[3]), "author": _txt(cells[4]),
            "publisher": _txt(cells[5]), "year": _txt(cells[6]), "on_shelf": _txt(cells[7]),
        })
    return out


def show(q: str, r: dict, limit: int = 10) -> None:
    br = " ".join(f"{k}({v})" for k, v in r["branches"].items()) or "-"
    print(f"## {q} → {r['hits']}件  所蔵館: {br}")
    for it in r["items"][:limit]:
        print(f"  - [{it['bno']}] {it['title']} / {it['author']} / {it['publisher']} {it['year']}"
              f"  在架:{it['on_shelf'] or 'なし'}")
    if r["hits"] > limit:
        print(f"  … ほか {r['hits'] - limit} 件(絞り込むか --limit を増やす)")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--title", default="")
    ap.add_argument("--author", default="")
    ap.add_argument("--publisher", default="")
    ap.add_argument("--batch", help="TSV: title<TAB>author(任意)。# 始まりは無視")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--all-media", action="store_true", help="CD・DVD 等も含める(既定は図書のみ)")
    ap.add_argument("--limit", type=int, default=10, help="1クエリあたり表示する件数")
    ap.add_argument("--wait", type=float, default=1.0, help="クエリ間の待ち秒(サーバに優しく)")
    a = ap.parse_args()

    queries = []
    if a.batch:
        for line in open(a.batch, encoding="utf-8"):
            line = line.rstrip("\n")
            if not line.strip() or line.startswith("#"):
                continue
            parts = line.split("\t")
            queries.append((parts[0].strip(), parts[1].strip() if len(parts) > 1 else "", ""))
    else:
        queries.append((a.title, a.author, a.publisher))

    opac, results = Opac(), []
    for n, (ti, au, pu) in enumerate(queries):
        if n:
            time.sleep(a.wait)
        label = " / ".join(x for x in (ti, au, pu) if x)
        try:
            r = opac.search(ti, au, pu, books_only=not a.all_media)
        except Exception as e:  # noqa: BLE001 — 1件の失敗で全体を止めない
            r = {"error": str(e), "hits": 0, "branches": {}, "items": []}
        r["label"] = label
        results.append(r)
        if not a.json:
            show(label, r, a.limit) if "error" not in r else print(f"## {label} → エラー: {r['error']}")
    if a.json:
        json.dump(results, sys.stdout, ensure_ascii=False, indent=1)
        print()
    return 0


if __name__ == "__main__":
    sys.exit(main())
