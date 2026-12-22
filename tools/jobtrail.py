#!/usr/bin/env python3
"""jobtrail — 会社の公開求人を、ウェブ保存版の全時点から時系列に並べる。

求人ページの「いま」だけでなく、Wayback Machine と Common Crawl に残る全時点を集め、
時点ごとの求人一覧と、職種ごとの初出・最終確認を表にする。E070（シンクサイト）で
手作業でやった手順を道具にしたもの。標準ライブラリだけで動く。

サブコマンド（上から順に使う）:

  discover   よくある採用管理サービス（HRMOS・Lever・Greenhouse・Ashby・HERP ほか）と
             自社サイトの採用パスに、保存版があるかを当てる。前方一致は区切り（/ ? #）つきで数え、
             別会社の綴り（jizai に対する jizaie）は「区切りの外」に分ける。重なる型は1回の照会にまとめ、
             照会の数は --max-queries（既定 30）まで。--only hrmos,herp,site で段階的に当たれる
  captures   1つの URL（または前方一致）の保存版の一覧を取る → captures.jsonl。
             最後に Wayback と Common Crawl の結果（どの索引が失敗したか）をまとめて出す
  fetch      保存版の本文を取る（Wayback は id_ で原文、Common Crawl は WARC の範囲取得）。
             captures の出力のほか、自分で用意した一覧（{timestamp, url} の jsonl・CDX の JSON・
             「時刻 URL」の行）も渡せる。1回の要求は --deadline 秒で打ち切る。gzip の本文は展開して保存する
  extract    保存した本文から求人を抜く → jobs.jsonl。一覧は ID・職名（Lever は部門・チーム・勤務地・
             勤務形態・雇用形態も）。個別ページは職名・本文・掲載日（JSON-LD の datePosted）・求人データの
             識別子（identifier。Talentio は募集コード）と「募集終了」等の表示。同じ日・同じ中身の重複は落とす
  timeline   時点ごとの件数・新規・消滅と、職種ごとの初出・最終確認を Markdown にする。
             突き合わせは職名（既定）・ID・識別子（--key ident。HRMOS の URL の使い回しに強い）。
             HERP の旧形式 /v1/<slug> と新形式 /careers/companies/<slug>/jobs は1つの置き場にまとめる
  live       いまのページを取って、同じ置き場に「live」の時点として足す。
             --lever <会社> は Lever の公開 API から全求人の本文・作成日時・給与幅を取る
  urls       前方一致の一覧から、個別求人ページの URL ごとに初回・最終の保存時刻を出す
  studio     STUDIO で作られたサイトの保存版から、各時点の公開版の求人本文を取り戻す
             （保存版の HTML には本文が無く、公開版ごとのページの JSON が別の置き場に残っている）。
             ページの表は保存版の HTML と公開版の index.json の両方から読む

例:
  python3 jobtrail.py discover --slug yaqumo --domain yaqumo.com
  python3 jobtrail.py captures https://hrmos.co/pages/yaqumo/jobs -o caps.jsonl
  python3 jobtrail.py fetch caps.jsonl -o snap/
  python3 jobtrail.py extract snap/ -o jobs.jsonl
  python3 jobtrail.py timeline jobs.jsonl -o timeline.md
  python3 jobtrail.py captures https://hrmos.co/pages/yaqumo/jobs/ --prefix -o jobcaps.jsonl
  python3 jobtrail.py urls jobcaps.jsonl -o joburls.md
  python3 jobtrail.py studio snap/ -o studio/
  python3 jobtrail.py fetch my_list.txt -o snap/            # 1行に「20260808183754 https://...」
  python3 jobtrail.py live --lever mujininc -o snap/        # Lever の公開 API
  python3 jobtrail.py timeline jobs.jsonl --key ident       # HRMOS: 求人データの識別子で突き合わせる
  python3 jobtrail.py selftest                              # 外へ出ない小さなテスト

読み方の注意（E070（シンクサイト）で本人に確かめて分かったこと。timeline の出力にも書く）:
- 初出・最終確認は「保存された時点」で、掲載期間そのものではない。時点の間は観測していない。
- 求人の差分は「会社が変わった」ではなく「その時期にどの席が空いていたか」を映す。
  同じ職名で技術が変わったら、移行と並行チームの両方を疑う。
- 公開求人は社員で採りたい席（リーダー・管理職）に偏る。業務委託の席は出にくい。
- 公開求人が長く出ないことは、補充をやめたシグナルになりうる。
- HRMOS は数字の URL を別の求人に使い回す。HERP の新形式の datePosted は日本時間を UTC と表示しているとみられる。

外部への要求には固定の汎用 User-Agent だけを付け、利用者の情報は送らない。
"""
from __future__ import annotations

import argparse
import unicodedata
import gzip
import hashlib
import html
import io
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections import OrderedDict, defaultdict

UA = "research-client/1.0"
CDX = "https://web.archive.org/cdx/search/cdx"
CC_COLLINFO = "https://index.commoncrawl.org/collinfo.json"
CC_DATA = "https://data.commoncrawl.org/"

# 採用管理サービスの公開ページの型。{s} は会社のスラッグ。
ATS_PATTERNS = [
    ("hrmos", "hrmos.co/pages/{s}/jobs"),
    ("lever", "jobs.lever.co/{s}"),
    ("greenhouse", "boards.greenhouse.io/{s}"),
    ("greenhouse", "job-boards.greenhouse.io/{s}"),
    ("ashby", "jobs.ashbyhq.com/{s}"),
    ("herp", "herp.careers/v1/{s}"),
    ("herp", "herp.careers/careers/companies/{s}/jobs"),
    ("talentio", "open.talentio.com/r/1/c/{s}"),
    ("talentio", "open.talentio.com/r/1/c/{s}.job-board"),
    ("jobcan", "recruit.jobcan.jp/{s}"),
    ("workable", "apply.workable.com/{s}"),
    ("smartrecruiters", "jobs.smartrecruiters.com/{s}"),
    ("wantedly", "www.wantedly.com/companies/{s}"),
    ("engage", "en-gage.net/{s}"),
    ("youtrust", "youtrust.jp/companies/{s}"),
]
SITE_PATHS = ["career", "careers", "recruit", "jobs", "join", "en/career", "en/careers",
              "jp/career", "jp/careers", "company/careers", "about/careers"]


# ---------------------------------------------------------------- HTTP
# 1リクエストの全体の締め切り（秒）。urlopen の timeout は受信1回ごとにしか効かず、
# 少しずつ届く応答では何分も止まるので、本文の読み込みを全体の時間で打ち切る。--deadline で変える。
DEADLINE = 150.0
# 再試行の回数の既定。--tries で変える。
TRIES = 4


def gunzip_if(b: bytes) -> bytes:
    """gzip の生のバイト（先頭 1f 8b）なら展開する。Wayback の id_ は元の圧縮のまま返すことがある。"""
    if b[:2] != b"\x1f\x8b":
        return b
    try:
        return gzip.decompress(b)
    except (OSError, EOFError, zlib.error):
        try:  # 途中で切れた gzip は読めたところまで
            return zlib.decompressobj(16 + zlib.MAX_WBITS).decompress(b)
        except zlib.error:
            return b


def _read_until(r, t_end: float) -> bytes:
    chunks = []
    while True:
        if time.monotonic() > t_end:
            raise TimeoutError("deadline exceeded")
        c = r.read1(65536)
        if not c:
            return b"".join(chunks)
        chunks.append(c)


def http_get(url: str, *, timeout: int = 90, headers: dict | None = None,
             tries: int | None = None, backoff: float = 15.0,
             deadline: float | None = None) -> tuple[int, bytes]:
    """GET。429・5xx・時間切れ・Wayback の一時停止ページは待って再試行する。
    1回の要求は deadline 秒（既定は DEADLINE）で打ち切る。gzip の本文は展開して返す。"""
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    tries = TRIES if tries is None else tries
    dl = DEADLINE if deadline is None else deadline
    last = (0, b"")
    for i in range(tries):
        t_end = time.monotonic() + dl
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=min(timeout, dl)) as r:
                body = _read_until(r, t_end)
                code = r.status
        except urllib.error.HTTPError as e:
            try:
                code, body = e.code, e.read()
            except Exception:
                code, body = e.code, b""
        except Exception as e:  # timeout, reset, deadline
            code, body = 0, f"{type(e).__name__}: {e}".encode()
        body = gunzip_if(body)
        last = (code, body)
        transient = code in (0, 429, 502, 503, 504) or (
            len(body) < 30000 and (b"Temporarily Offline" in body or b"Too Many Requests" in body))
        if not transient:
            return code, body
        if i + 1 < tries:
            wait = backoff * (i + 1)
            why = body[:60].decode("utf-8", "replace") if code == 0 else ""
            print(f"  retry {i+1}/{tries} code={code} {why} wait={wait:.0f}s {url[:100]}", file=sys.stderr, flush=True)
            time.sleep(wait)
    return last


# ---------------------------------------------------------------- CDX
def wayback_captures(url: str, prefix: bool = False, since: str | None = None,
                     only_ok: bool = True) -> list[dict]:
    q = {"url": url, "output": "json", "fl": "timestamp,original,statuscode,digest,mimetype"}
    if prefix:
        q["matchType"] = "prefix"
    if since:
        q["from"] = since
    code, body = http_get(CDX + "?" + urllib.parse.urlencode(q), timeout=180, deadline=max(DEADLINE, 300))
    if code != 200:
        print(f"  CDX failed code={code} for {url}", file=sys.stderr)
        return None  # 失敗。0件（[]）と区別する
    try:
        rows = json.loads(body or b"[]")
    except json.JSONDecodeError:
        print(f"  CDX returned non-JSON for {url} (blocked?)", file=sys.stderr)
        return None
    if not rows:
        return []
    head, out = rows[0], []
    for r in rows[1:]:
        d = dict(zip(head, r))
        if only_ok and d.get("statuscode") not in ("200", "-"):
            # 3xx/4xx も記録したいときは only_ok=False
            continue
        d["source"] = "wayback"
        out.append(d)
    return out


def cc_indexes(latest: int) -> list[str] | None:
    """Common Crawl の索引名を新しい順に。一覧（collinfo.json）が取れなければ None（0個と区別する）。"""
    code, body = http_get(CC_COLLINFO, timeout=60)
    if code != 200:
        return None
    try:
        return [c["id"] for c in json.loads(body)][:latest]
    except (ValueError, KeyError, TypeError):
        return None


def cc_captures(url: str, prefix: bool, latest: int, sleep: float,
                indexes: list[str] | None = None, tries: int = 2) -> tuple[list[dict], dict]:
    """Common Crawl の索引を引く。戻り値の report は索引ごとの結果
    （hit=該当あり・none=該当なし・failed=取得失敗 [(索引, code)]・collinfo_failed=索引の一覧が取れなかった）。"""
    out = []
    rep = {"queried": [], "hit": [], "none": [], "failed": [], "collinfo_failed": False}
    if not indexes:
        indexes = cc_indexes(latest)
        if indexes is None:
            rep["collinfo_failed"] = True
            return out, rep
    for idx in indexes:
        rep["queried"].append(idx)
        q = {"url": url + ("*" if prefix and not url.endswith("*") else ""), "output": "json"}
        code, body = http_get(f"https://index.commoncrawl.org/{idx}-index?" + urllib.parse.urlencode(q),
                              timeout=120, tries=tries)
        time.sleep(sleep)
        if code == 404:  # その索引に該当なし
            rep["none"].append(idx)
            continue
        if code != 200:
            rep["failed"].append((idx, code))
            continue
        n0 = len(out)
        for line in body.decode("utf-8", "replace").splitlines():
            try:
                d = json.loads(line)
            except json.JSONDecodeError:
                continue
            if d.get("status") != "200":
                continue
            out.append({"timestamp": d["timestamp"], "original": d["url"], "statuscode": d["status"],
                        "digest": d.get("digest"), "mimetype": d.get("mime"), "source": "cc",
                        "cc_index": idx, "filename": d["filename"], "offset": int(d["offset"]),
                        "length": int(d["length"])})
        (rep["hit"] if len(out) > n0 else rep["none"]).append(idx)
    return out, rep


def cc_summary(rep: dict) -> str:
    """captures の最後に出す Common Crawl の結果のまとめ（失敗を 0件と見誤らないように）。"""
    if rep["collinfo_failed"]:
        return ("Common Crawl: 索引の一覧（collinfo.json）が取れず、1つも照会していない（0件ではない）。"
                "時間を置くか、--cc-index CC-MAIN-2026-xx で索引名を直接渡す")
    s = (f"Common Crawl: {len(rep['queried'])} 索引を照会 → 該当あり {len(rep['hit'])}・"
         f"該当なし {len(rep['none'])}・取得失敗 {len(rep['failed'])}")
    if rep["failed"]:
        s += "（0件ではない。失敗した索引: " + ", ".join(f"{i}={c}" for i, c in rep["failed"]) + \
             "。--cc-index でこれだけ引き直せる）"
    return s


def dedupe(caps: list[dict]) -> list[dict]:
    """同じ URL で本文が同じ（digest 一致）の連続した保存は、最初の1つだけ残す。"""
    caps = sorted(caps, key=lambda d: (d["original"].rstrip("/"), d["timestamp"]))
    out, last = [], {}
    for d in caps:
        k = d["original"].rstrip("/").split("?")[0]
        if d.get("digest") and last.get(k) == d["digest"]:
            continue
        last[k] = d.get("digest")
        out.append(d)
    return sorted(out, key=lambda d: d["timestamp"])


# ---------------------------------------------------------------- discover
def url_norm(u: str) -> str:
    """比べるための URL の形（scheme・www.・既定のポートを落とし、小文字に）。"""
    u = re.sub(r"^[a-z][a-z0-9+.-]*://", "", u.strip().lower())
    u = re.sub(r"^www\.", "", u)
    return re.sub(r"^([^/]+):(?:80|443)(?=/|$)", r"\1", u)


def under(original: str, target: str) -> bool:
    """original が target そのものか、その下（/・?・# で区切られた先）か。
    前方一致の照会は区切りを見ないので、jizai が別会社の jizaie に、career が careers に当たる。"""
    o, t = url_norm(original), url_norm(target).rstrip("/")
    return o.startswith(t) and o[len(t):len(t) + 1] in ("", "/", "?", "#")


def plan_queries(targets: list[str]) -> tuple[list[str], dict]:
    """前方一致が重なる対象（career と careers、slug と slug-jp など）は、短い方の1回の照会でまとめて引く。
    戻り値は（照会する URL の並び, 対象→照会）。"""
    uniq = list(OrderedDict.fromkeys(url_norm(t).rstrip("/") for t in targets))
    qs = []
    for t in sorted(uniq, key=len):
        if not any(t.startswith(q) for q in qs):
            qs.append(t)
    qs.sort(key=uniq.index)
    return qs, {t: next(q for q in qs if t.startswith(q)) for t in uniq}


def cmd_discover(a):
    only = {k.strip() for k in (a.only or "").split(",") if k.strip()}
    targets = []
    for s in a.slug or []:
        for kind, pat in ATS_PATTERNS:
            targets.append((kind, pat.format(s=s)))
    for dom in a.domain or []:
        for p in SITE_PATHS:
            targets.append(("site", f"{dom}/{p}"))
    if only:
        targets = [(k, t) for k, t in targets if k in only]
    targets = list(OrderedDict(((k, url_norm(t).rstrip("/")), None) for k, t in targets))
    qs, cover = plan_queries([t for _, t in targets])
    if a.max_queries and len(qs) > a.max_queries:
        print(f"照会 {len(qs)} 件のうち先頭 {a.max_queries} 件だけ引く（--max-queries）。残りは「未照会」。"
              "--only hrmos,herp のように種類を絞るか、--max-queries 0 で全部", file=sys.stderr)
    else:
        print(f"照会 {len(qs)} 件（対象 {len(targets)} 件。前方一致が重なる型は1回にまとめた）", file=sys.stderr)
    res = {}
    for i, q in enumerate(qs):
        if a.max_queries and i >= a.max_queries:
            res[q] = "skip"
            continue
        res[q] = wayback_captures(q, prefix=True)
        time.sleep(a.sleep)
    print("| 種類 | URL（前方一致・区切りつき） | 保存数(200) | 個別URL数 | 初回 | 最終 | 区切りの外（別の綴り） |")
    print("|---|---|---|---|---|---|---|")
    for kind, t in targets:
        q = cover[t]
        caps = res[q]
        if caps == "skip":
            print(f"| {kind} | {t} | 未照会 | | | | |", flush=True)
            continue
        if caps is None:
            print(f"| {kind} | {t} | 取得失敗（再実行） | | | | |", flush=True)
            continue
        mine = [c for c in caps if under(c["original"], t)]
        outside = ""
        if t == q:  # 照会した前方一致のうち、どの対象にも区切りで合わない保存（別会社の綴りなど）
            ts_ = [u for u, qq in cover.items() if qq == q]
            rest = [c for c in caps if not any(under(c["original"], u) for u in ts_)]
            if rest:
                ex = sorted({re.split(r"[/?#]", url_norm(c["original"])[len(q):] or "-", maxsplit=1)[0] for c in rest})[:3]
                outside = f"{len(rest)}（例 {', '.join(q + e for e in ex)}）"
        if not mine:
            print(f"| {kind} | {t} | 0 | 0 | | | {outside} |", flush=True)
            continue
        urls = {c["original"].split("?")[0].rstrip("/") for c in mine}
        ts = sorted(c["timestamp"] for c in mine)
        print(f"| {kind} | {t} | {len(mine)} | {len(urls)} | {ts[0][:8]} | {ts[-1][:8]} | {outside} |", flush=True)


# ---------------------------------------------------------------- captures
def cmd_captures(a):
    caps, notes = [], []
    if a.source in ("wayback", "both"):
        wb = wayback_captures(a.url, prefix=a.prefix, since=a.since, only_ok=not a.all_status)
        if wb is None:
            if a.source == "wayback":
                sys.exit("Wayback CDX の取得に失敗。時間を置いて再実行する（0件ではない）")
            notes.append("Wayback: CDX の取得に失敗（0件ではない）。時間を置いて --source wayback で引き直す")
        else:
            caps += wb
            notes.append(f"Wayback: {len(wb)} 件")
    if a.source in ("cc", "both"):
        cc, rep = cc_captures(a.url.replace("https://", "").replace("http://", ""),
                              a.prefix, a.cc_latest, a.sleep, indexes=a.cc_index, tries=a.cc_tries)
        caps += cc
        notes.append(cc_summary(rep))
    n0 = len(caps)
    if not a.keep_dupes:
        caps = dedupe(caps)
    with open(a.out, "w") as f:
        for c in caps:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"captures: {n0} raw → {len(caps)} after digest dedupe → {a.out}")
    for n in notes:
        print("  " + n)


# ---------------------------------------------------------------- fetch
def slugify(u: str) -> str:
    u = re.sub(r"^https?://", "", u)
    return re.sub(r"[^A-Za-z0-9]+", "_", u).strip("_")[:90]


def fetch_cc(c: dict) -> tuple[int, bytes]:
    rng = f"bytes={c['offset']}-{c['offset'] + c['length'] - 1}"
    code, body = http_get(CC_DATA + c["filename"], headers={"Range": rng}, timeout=120)
    if code not in (200, 206):
        return code, b""
    try:
        rec = gzip.GzipFile(fileobj=io.BytesIO(body)).read()
    except OSError:
        return 0, b""
    # WARC header \r\n\r\n HTTP header \r\n\r\n body
    parts = rec.split(b"\r\n\r\n", 2)
    return 200, gunzip_if(parts[2]) if len(parts) == 3 else b""


TS14 = re.compile(r"^\d{8,14}$")


def load_caps(path: str) -> list[dict]:
    """fetch に渡す一覧を読む。次のどれでもよい（captures を作らずに自分で用意した一覧も渡せる）:
    - captures の出力（jsonl）。自前の jsonl は {"timestamp": "2024...", "url" か "original": "https://..."} だけで足りる
      （source を省くと wayback。live は取らない）
    - Wayback CDX の JSON 出力（先頭行が見出しの配列の配列）
    - 1行に「時刻 URL」（または CDX のテキスト出力のように時刻と URL を含む行）"""
    raw = open(path, encoding="utf-8").read()
    rows = []
    st = raw.lstrip()
    if st.startswith("[["):
        arr = json.loads(st)
        head = arr[0]
        rows = [dict(zip(head, r)) for r in arr[1:]]
    else:
        for n, line in enumerate(raw.splitlines(), 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("{"):
                rows.append(json.loads(line))
                continue
            toks = line.split()
            ts = next((t for t in toks if TS14.match(t)), None)
            url = next((t for t in toks if re.match(r"^https?://", t)), None)
            if not (ts and url):
                sys.exit(f"{path}:{n}: 時刻（14桁）と URL が読めない行: {line[:100]}")
            rows.append({"timestamp": ts, "original": url})
    out = []
    for d in rows:
        d = dict(d)
        d["original"] = d.get("original") or d.get("url")
        d["timestamp"] = str(d.get("timestamp") or d.get("ts") or "")
        if not d["original"] or not TS14.match(d["timestamp"]):
            sys.exit(f"{path}: 時刻と URL の無い行がある: {json.dumps(d, ensure_ascii=False)[:150]}")
        d.setdefault("source", "wayback")
        if d["source"] == "cc" and not all(k in d for k in ("filename", "offset", "length")):
            sys.exit(f"{path}: Common Crawl の行に filename/offset/length が無い（captures --source cc の出力を使う）")
        out.append(d)
    return out


def cmd_fetch(a):
    os.makedirs(a.out, exist_ok=True)
    idx_path = os.path.join(a.out, "fetched.jsonl")
    done = set()
    if os.path.exists(idx_path):
        for l in open(idx_path):
            d = json.loads(l)
            if d.get("ok"):
                done.add((d["timestamp"], d["original"], d["source"]))
    caps = load_caps(a.captures)
    if a.match:
        caps = [c for c in caps if re.search(a.match, c["original"])]
    if a.source != "both":
        caps = [c for c in caps if c["source"] == a.source]
    with open(idx_path, "a") as idx:
        for i, c in enumerate(caps):
            key = (c["timestamp"], c["original"], c["source"])
            if key in done:
                continue
            t0 = time.monotonic()
            if c["source"] == "cc":
                code, body = fetch_cc(c)
            else:
                code, body = http_get(f"https://web.archive.org/web/{c['timestamp']}id_/{c['original']}")
            ok = code == 200 and len(body) > 500
            name = f"{c['timestamp']}__{c['source']}__{slugify(c['original'])}.html"
            if ok:
                with open(os.path.join(a.out, name), "wb") as f:
                    f.write(body)
            rec = dict(timestamp=c["timestamp"], original=c["original"], source=c["source"],
                       ok=ok, code=code, bytes=len(body), path=name if ok else None,
                       sha256=hashlib.sha256(body).hexdigest() if ok else None)
            idx.write(json.dumps(rec, ensure_ascii=False) + "\n")
            idx.flush()
            print(f"[{i+1}/{len(caps)}] {'ok ' if ok else 'NG '}{code} {len(body):>7} "
                  f"{time.monotonic() - t0:5.0f}s {name}", flush=True)
            time.sleep(a.sleep)


LEVER_API = "https://api.lever.co/v0/postings/{c}?mode=json"


def cmd_live(a):
    """いまのページを取って、保存版と同じ置き場に「live」の時点として足す。
    --lever は Lever の公開 API の JSON を取る（extract で一覧として読み、本文・作成日時・給与幅も残す）。"""
    targets = [(u, "html") for u in a.urls] + [(LEVER_API.format(c=c), "json") for c in a.lever or []]
    if not targets:
        sys.exit("取る URL か --lever COMPANY を渡す")
    os.makedirs(a.out, exist_ok=True)
    ts = time.strftime("%Y%m%d%H%M%S", time.gmtime())
    with open(os.path.join(a.out, "fetched.jsonl"), "a") as idx:
        for url, typ in targets:
            code, body = http_get(url)
            if typ == "json":
                try:
                    ok = code == 200 and isinstance(json.loads(body), list)
                except ValueError:
                    ok = False
            else:
                ok = code == 200 and len(body) > 500
            name = f"{ts}__live__{slugify(url)}.{'json' if typ == 'json' else 'html'}"
            if ok:
                open(os.path.join(a.out, name), "wb").write(body)
            idx.write(json.dumps(dict(timestamp=ts, original=url, source="live", ok=ok, code=code,
                                      bytes=len(body), path=name if ok else None,
                                      sha256=hashlib.sha256(body).hexdigest() if ok else None),
                                 ensure_ascii=False) + "\n")
            print(f"{'ok ' if ok else 'NG '}{code} {len(body):>7} {url}")
            time.sleep(1)


# ---------------------------------------------------------------- extract
def text(s: str) -> str:
    s = s.replace("\x00", "")
    s = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
    s = html.unescape(re.sub(r"<[^>]+>", " ", s))
    return re.sub(r"\s+", " ", s).strip()


def html_lines(fr: str) -> str:
    """本文の HTML を行の形の文字にする（見出しは ■、箇条は ・）。"""
    fr = fr.replace("\x00", "")
    fr = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", "", fr)
    fr = re.sub(r"(?i)<h[1-6][^>]*>", "\n■", fr)
    fr = re.sub(r"(?i)<li[^>]*>", "\n・", fr)
    fr = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</li>|</h[1-6]>|<p[^>]*>|</tr>|</dt>|</dd>", "\n", fr)
    fr = html.unescape(re.sub(r"<[^>]+>", "", fr)).replace("\xa0", " ")
    out = []
    for ln in fr.split("\n"):
        ln = re.sub(r"[ \t]+", " ", ln).strip()
        if not ln:
            continue
        if out and out[-1] in ("■", "・"):
            out[-1] += ln
            continue
        out.append(ln)
    return "\n".join(l for l in out if l not in ("■", "・"))


def ex_hrmos(s: str):
    """HRMOS の一覧。求人の URL は数字（0201001）とは限らず、会社が付けた英数字（FV-404-SW）もある。"""
    out = OrderedDict()
    parts = re.split(r'(<a[^>]+href="[^"]*/pages/[^/"]+/jobs/([A-Za-z0-9_-]+)[^"]*"[^>]*>)', s)
    for i in range(1, len(parts), 3):
        jid, body = parts[i + 1], parts[i + 2]
        if jid in out:
            continue
        m = re.search(r"<h[23][^>]*>(.*?)</h[23]>", body[:6000], re.S)
        t = text(m.group(1)) if m else text(body.split("</a>")[0])[:120]
        if t:
            out[jid] = t
    m = re.search(r"全\s*(\d+)\s*件", s)
    return out, (int(m.group(1)) if m else None)


LEVER_MARK = re.compile(r'<div class="large-category-header">(.*?)</div>|'
                        r'<div class="posting-category-title[^"]*">(.*?)</div>|data-qa-posting-id="([^"]+)"', re.S)


def ex_lever(s: str):
    """Lever の一覧。職名に加えて、部門（department）・チーム・勤務地・勤務形態（workplaceType）・雇用形態（commitment）。"""
    out = OrderedDict()
    dept = team = None
    marks = list(LEVER_MARK.finditer(s))
    for i, m in enumerate(marks):
        if m.group(1) is not None:
            dept, team = text(m.group(1)), None
            continue
        if m.group(2) is not None:
            team = text(m.group(2))
            continue
        b = s[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(s)]
        t = re.search(r"<h5[^>]*>(.*?)</h5>", b, re.S)
        if not t:
            continue

        def cat(c):
            x = re.search(r'<span[^>]*class="[^"]*\b' + c + r'\b[^"]*"[^>]*>(.*?)</span>', b, re.S)
            return (text(x.group(1)).replace("—", "").strip(" /") or None) if x else None
        out.setdefault(m.group(3), {"title": text(t.group(1)), "department": dept, "team": team,
                                    "location": cat("location"), "workplaceType": cat("workplaceTypes"),
                                    "commitment": cat("commitment")})
    return out, None


def ms_date(ms) -> str | None:
    try:
        return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(int(ms) / 1000))
    except (TypeError, ValueError):
        return None


def lever_api_body(p: dict) -> str:
    parts = [p.get("opening") or "", p.get("descriptionBody") or p.get("description") or ""]
    for l in p.get("lists") or []:
        parts.append(f"<h3>{l.get('text', '')}</h3><ul>{l.get('content', '')}</ul>")
    parts.append(p.get("additional") or "")
    return html_lines("\n".join(parts))


def ex_lever_api(s: str):
    """Lever の公開 API（live --lever）の JSON。一覧の項目に、本文・作成日時（createdAt）・給与幅（salaryRange）を足す。"""
    out = OrderedDict()
    try:
        d = json.loads(s)
    except ValueError:
        return out, None
    for p in d if isinstance(d, list) else []:
        c = p.get("categories") or {}
        out[p["id"]] = {"title": p.get("text"), "department": c.get("department"), "team": c.get("team"),
                        "location": c.get("location"), "workplaceType": p.get("workplaceType"),
                        "commitment": c.get("commitment"), "created": ms_date(p.get("createdAt")),
                        "salaryRange": p.get("salaryRange"), "body": lever_api_body(p)}
    return out, len(out)


def ex_greenhouse(s: str):
    out = OrderedDict()
    for jid, t in re.findall(r'<a[^>]+href="[^"]*/jobs/(\d+)[^"]*"[^>]*>(.*?)</a>', s, re.S):
        t = text(t)
        if t:
            out.setdefault(jid, t[:150])
    return out, None


def ex_ashby(s: str):
    out = OrderedDict()
    for jid, t in re.findall(r'"id":"([0-9a-f-]{36})","title":"([^"]+)"', s):
        out.setdefault(jid, t)
    return out, None


def react_props(s: str):
    for raw in re.findall(r'data-react-props="([^"]+)"', s):
        try:
            d = json.loads(html.unescape(raw))
        except ValueError:
            continue
        if isinstance(d, dict):
            yield d


TALENTIO_CODE = re.compile(r"([A-Z]\d+_\d+)")


def ex_talentio(s: str):
    """Talentio の求人ボードは、求人の一覧を data-react-props 属性の JSON に持つ（本文の HTML は空）。
    ID は社内の募集コード（例 D03_003）があればそれ、無ければページ番号。"""
    out = OrderedDict()
    for d in react_props(s):
        home = d.get("recruitmentOpenPageHome") or {}
        for g in home.get("recruitmentPageGroups") or []:
            for pg in g.get("recruitmentOpenPages") or []:
                req = (pg.get("requisition") or {}).get("name") or ""
                m = TALENTIO_CODE.match(req)
                out.setdefault(m.group(1) if m else str(pg.get("id")), pg.get("name") or req)
    return out, None


def ex_herp(s: str):
    out = OrderedDict()
    # 旧形式 /v1/<slug>/<id> と新形式 /careers/companies/<slug>/jobs/<id> の両方
    pat = r'<a[^>]+href="[^"]*/(?:v1/[^/"]+|careers/companies/[^/"]+/jobs)/([A-Za-z0-9_-]{8,})"[^>]*>(.*?)</a>'
    for jid, t in re.findall(pat, s, re.S):
        t = text(t)
        if t:
            out.setdefault(jid, t[:150])
    return out, None


JOBLINK = re.compile(r'<a[^>]+href="([^"]*(?:/jobs?/|/careers?/|/recruit/|/positions?/|/openings?/)[^"#]+)"[^>]*>(.*?)</a>',
                     re.S | re.I)


NUMBERED = re.compile(r"^\s*([①-⑳]|\(\d{1,2}\)|（\d{1,2}）)\s*(.{2,80})$")


GENERIC_LINK = re.compile(r"^(apply( now)?|learn more|read more|see more|more|view( job| details)?|details?|"
                          r"open|詳細|詳しく見る|もっと見る|応募する|応募|エントリー|(この職種に)?エントリーする|応募フォームへ)$", re.I)
LISTING_ROOT = re.compile(r"/(jobs?|careers?|recruit|positions?|openings?)$", re.I)


def slug_title(key: str) -> str:
    return re.sub(r"[-_]+", " ", key).strip()


def ex_routes(s: str):
    """ノーコードのサイト（STUDIO・Nuxt など）は、本文の代わりにサイト全体のページの一覧を JSON で埋め込む。
    そこから求人のページ（careers/<slug> など）を拾う。これは「掲載中の職」ではなく「その時点でページが存在した職」。"""
    out = OrderedDict()
    for path in re.findall(r'"/?((?:careers?|jobs?|recruit|positions?)(?:/[A-Za-z0-9][A-Za-z0-9_-]*)+)"', s):
        key = path.rsplit("/", 1)[-1]
        if key.lower() in ("apply", "jobs", "entry", "form", "thanks"):
            continue
        out.setdefault(key, slug_title(key))
    return out


def ex_generic(s: str):
    out = OrderedDict()
    for href, t in JOBLINK.findall(s):
        path = href.split("?")[0].rstrip("/")
        if LISTING_ROOT.search(path):
            continue  # 一覧そのものへのリンク（ナビゲーション）
        key = path.rsplit("/", 1)[-1] or href
        t = text(t)
        if not t or len(t) > 150:
            continue
        if GENERIC_LINK.match(t) or len(t) < 3:
            t = slug_title(key)  # 「Apply Now」のようなボタンの文字は職名にしない
            out.setdefault(key, t)
        else:
            if key in out and out[key] == slug_title(key):
                out[key] = t  # 先にボタンの文字で入っていたら、本当の職名で上書き
            out.setdefault(key, t)
    if not out:
        # 小さい会社の採用ページは職種を「①〇〇 ②〇〇」と文で並べることが多い
        body = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", s, flags=re.S | re.I)
        body = re.sub(r"<(br|p|div|li|h\d|dt|dd|tr|td|th)[^>]*>", "\n", body, flags=re.I)
        for line in html.unescape(re.sub(r"<[^>]+>", "", body)).splitlines():
            m = NUMBERED.match(line)
            if m:
                t = m.group(2).strip()
                out.setdefault(t, t)
    return out, None


DETAIL = [re.compile(p) for p in (r"/pages/[^/]+/jobs/[A-Za-z0-9_-]+", r"jobs\.lever\.co/[^/]+/[0-9a-f-]{36}",
                                     r"/jobs/\d{4,}$", r"/career/jobs/[^/]+", r"/careers?/[^/]+/[^/]+",
                                     r"jobs\.ashbyhq\.com/[^/]+/[0-9a-f-]{36}", r"/positions/[^/]+$",
                                     r"open\.talentio\.com/.*/pages/\d+")]


HERP_DETAIL = re.compile(r"herp\.careers/(?:v1/[^/]+|careers/companies/[^/]+/jobs)/[A-Za-z0-9_-]{8,}$")


def is_detail(url: str) -> bool:
    u = url.split("?")[0].rstrip("/")
    if "herp.careers" in u:  # 汎用の /careers/x/y に当たってしまうので HERP は専用に判定する
        return bool(HERP_DETAIL.search(u))
    if "api.lever.co" in u:
        return False
    return any(p.search(u) for p in DETAIL)


# 個別ページの URL から（置き場, 求人 ID）を切り出す型。当たらなければ最後の区切りで切る
DETAIL_ID = [re.compile(p) for p in (r"jobs\.lever\.co/[^/]+/([0-9a-f-]{36})", r"jobs\.ashbyhq\.com/[^/]+/([0-9a-f-]{36})",
                                        r"hrmos\.co/pages/[^/]+/jobs/([A-Za-z0-9_-]+)", r"talentio\.com/.*/pages/(\d+)")]


def detail_key(board: str) -> tuple[str, str]:
    for p in DETAIL_ID:
        m = p.search(board)
        if m:
            return board[:m.start(1)].rstrip("/"), m.group(1)
    b, _, jid = board.rpartition("/")
    return b, jid


HERP_BOARD = re.compile(r"^herp\.careers/(?:v1/([^/?]+)|careers/companies/([^/?]+)/jobs)$")
LEVER_API_BOARD = re.compile(r"^api\.lever\.co/v0/postings/([^/?]+)")


def canon_board(board: str) -> str:
    """同じ求人の集まりを指す別の URL を1つの置き場にまとめる。
    HERP の旧形式 /v1/<slug> と新形式 /careers/companies/<slug>/jobs は同じ求人 ID を使う → herp.careers/<slug>。
    Lever の公開 API は一覧ページと同じ → jobs.lever.co/<company>。"""
    m = HERP_BOARD.match(board)
    if m:
        return f"herp.careers/{m.group(1) or m.group(2)}"
    m = LEVER_API_BOARD.match(board)
    if m:
        return f"jobs.lever.co/{m.group(1)}"
    return board


def detail_title(s: str) -> str:
    for pat in (r"<h1[^>]*>(.*?)</h1>", r"<title[^>]*>(.*?)</title>"):
        m = re.search(pat, s, re.S | re.I)
        if m and text(m.group(1)):
            return text(m.group(1))[:150]
    return ""


LDJSON = re.compile(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', re.S | re.I)


def ld_jobpostings(s: str) -> list[dict]:
    """ページに埋め込まれた求人データ（JSON-LD の JobPosting）。"""
    out = []
    for raw in LDJSON.findall(s):
        d = None
        for cand in (raw.strip(), html.unescape(raw.strip())):
            try:
                d = json.loads(cand, strict=False)
                break
            except ValueError:
                continue
        items = d if isinstance(d, list) else (d.get("@graph") or [d]) if isinstance(d, dict) else []
        for it in items:
            t = it.get("@type") if isinstance(it, dict) else None
            if t == "JobPosting" or (isinstance(t, list) and "JobPosting" in t):
                out.append(it)
    return out


def ld_ident(p: dict) -> str | None:
    v = p.get("identifier")
    if isinstance(v, list):
        v = v[0] if v else None
    if isinstance(v, dict):
        v = v.get("value") or v.get("name")
    return str(v) if v not in (None, "") else None


def lever_detail(s: str) -> dict | None:
    t = re.search(r'<div class="posting-headline">\s*<h2>(.*?)</h2>', s, re.S)
    if not t:
        return None
    cats = re.findall(r'<div [^>]*class="[^"]*posting-categor[^"]*\b(location|department|commitment|workplaceTypes)\b[^"]*"'
                      r'[^>]*>(.*?)</div>', s, re.S)
    sal = re.search(r'data-qa="salary-range"[^>]*>(.*?)</div>', s, re.S)
    i = s.find('<div class="section-wrapper page-full-width"', s.find("posting-header"))
    j = s.find("last-section-apply", i)
    r = {"title": text(t.group(1)), "body": html_lines(s[i:j if j > 0 else len(s)]) if i > 0 else ""}
    for k, v in cats:
        r["workplaceType" if k == "workplaceTypes" else k] = text(v).strip(" /") or None
    if sal:
        r["salary"] = text(sal.group(1))
    return r


def talentio_detail(s: str) -> dict | None:
    """Talentio の個別ページ。本文は data-react-props の recruitmentOpenPage の
    requisitionDetails（職務・応募資格など）と jobDescriptionDetails（勤務形態・給与・福利厚生など）にある。"""
    for d in react_props(s):
        p = d.get("recruitmentOpenPage")
        if not isinstance(p, dict):
            continue
        L = []
        for det in (p.get("requisitionDetails") or []) + (p.get("jobDescriptionDetails") or []):
            if det.get("selected") is False:
                continue
            v = det.get("value")
            v = "\n".join(str(x) for x in v if x) if isinstance(v, list) else str(v or "")
            L += ["■" + str(det.get("name") or "").strip(), v.replace("\r", "").strip(), ""]
        m = TALENTIO_CODE.match((p.get("requisition") or {}).get("name") or "")
        return {"title": (p.get("name") or "").strip(), "body": "\n".join(L).strip(),
                "ident": m.group(1) if m else None}
    return None


# 閉じた求人のページの表示。本文の中の「定員に達し次第募集終了」に当たらないよう、
# 見出し・ボタンなど短い要素の文字全体がこの形のときだけ「終了」とみなす。
CLOSED_TEXT = re.compile(
    r"^(?:募集終了(?:しています|しました|です)?|応募終了しました.*|この(?:募集|求人)は.{0,20}終了.*|募集は終了しました.*|"
    r"掲載(?:を)?終了(?:しました|しています)?|お探しの求人が見つかりません.*|この求人は現在募集を行っていない.*|"
    r"this job is no longer.*|this position (?:is|has been) (?:closed|filled).*|"
    r"(?:the )?job (?:posting )?you(?:'|’| a)re looking for (?:is no longer|was not found|has been).*|"
    r"sorry, we couldn(?:'|’)t find anything here.*|no longer accepting applications.*)$", re.I)
SHORT_EL = re.compile(r"<(title|h[1-4]|a|button|p|div|span|strong)\b[^>]*>([^<]{1,160})</\1>", re.I)


def closed_marker(s: str) -> str | None:
    body = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", s)
    for _, t in SHORT_EL.findall(body):
        t = re.sub(r"\s+", " ", html.unescape(t)).strip()
        if CLOSED_TEXT.match(t):
            return t[:60]
    return None


HERP_NEW_TZ = ("HERP 新形式の datePosted は日本時間を UTC（Z）と表示している疑い（同じ求人の旧形式より9時間遅い）。"
               "記録はそのまま。旧形式の値があればそちらを使う")


def detail_info(s: str, url: str, kind: str, empty_as_closed: bool = False) -> dict:
    """個別の求人ページから、職名・本文・掲載日（JSON-LD の datePosted）・求人データの識別子（identifier）・
    終了の表示を取る。値の無いものは入れない。"""
    r = {"title": detail_title(s)}
    jp = ld_jobpostings(s)
    if jp:
        p = jp[0]
        r.update(title=text(p.get("title") or "") or r["title"], posted=p.get("datePosted"),
                 valid_through=p.get("validThrough"), ident=ld_ident(p),
                 employment=p.get("employmentType"), body=html_lines(p.get("description") or ""))
        if "herp.careers/careers/companies/" in url and p.get("datePosted"):
            r["posted_note"] = HERP_NEW_TZ
    extra = lever_detail(s) if kind == "lever" else talentio_detail(s) if kind == "talentio" else None
    if extra:
        r.update({k: v for k, v in extra.items() if v})
    c = closed_marker(s)
    if c:
        r["closed"] = c
    elif empty_as_closed and not r.get("body") and len(text(s).replace(r["title"], "")) < 200:
        r["closed"] = "（本文なし）"
    return {k: v for k, v in r.items() if v not in (None, "", [])} | {"title": r.get("title") or ""}


EXTRACTORS = {"hrmos": ex_hrmos, "lever": ex_lever, "greenhouse": ex_greenhouse,
              "ashby": ex_ashby, "herp": ex_herp, "talentio": ex_talentio, "generic": ex_generic}


def guess_kind(url: str) -> str:
    for k in ("hrmos", "lever", "greenhouse", "ashby", "herp", "talentio"):
        if k in url:
            return k
    return "generic"


def read_snap(snapdir: str, path: str) -> str | None:
    fp = os.path.join(snapdir, path)
    if not os.path.exists(fp):
        return None
    return gunzip_if(open(fp, "rb").read()).decode("utf-8", errors="replace")


def as_jobs(jobs: OrderedDict) -> list[dict]:
    return [{"id": k, **v} if isinstance(v, dict) else {"id": k, "title": v} for k, v in jobs.items()]


def cmd_extract(a):
    fidx = os.path.join(a.snapdir, "fetched.jsonl")
    if not os.path.exists(fidx):
        sys.exit(f"{fidx} が無い。extract は fetch / live の置き場（保存の一覧 fetched.jsonl と本文）を読む。"
                 "自分で集めた HTML なら、URL と時刻の一覧を fetch に渡して取り直すか、fetched.jsonl を"
                 ' {"timestamp","original","source","ok":true,"path"} の行で書く')
    idx = [json.loads(l) for l in open(fidx) if l.strip()]
    n = dropped = missing = 0
    seen, recs = set(), []
    with open(a.out, "w") as f:
        for d in idx:
            if not d.get("ok") or (a.match and not re.search(a.match, d["original"])):
                continue
            s = read_snap(a.snapdir, d.get("path") or "")
            if s is None:
                missing += 1
                print(f"  WARN: 本文のファイルが無い: {d.get('path')}", file=sys.stderr)
                continue
            kind = a.kind if a.kind != "auto" else guess_kind(d["original"])
            board = re.sub(r"^https?://", "", d["original"]).split("?")[0].rstrip("/")
            q = d["original"].split("?", 1)[1] if "?" in d["original"] else ""
            jid = ""
            if is_detail(d["original"]):
                # 個別の求人ページ。一覧ではないので timeline では「その時点で生きていた」証拠として扱う
                board, jid = detail_key(board)
                info = detail_info(s, d["original"], kind, a.empty_as_closed)
                if a.no_body:
                    info.pop("body", None)
                rec = dict(timestamp=d["timestamp"], board=canon_board(board), source=d["source"],
                           kind="detail", stated_count=None, path=d["path"], jobs=[{"id": jid, **info}])
                label = f"detail{'（終了）' if info.get('closed') else ''}"
                msg = f"{info['title'][:40]} {info.get('posted') or ''}"
            else:
                if q and re.search(r"(category|tag|type|role|occupation|dept)", q, re.I):
                    board += "?" + q  # 分類で絞った一覧は別の置き場にする（混ぜると求人が大量に消えたように見える）
                if "api.lever.co" in d["original"]:
                    jobs, stated = ex_lever_api(s)
                    kind = "lever"
                else:
                    jobs, stated = EXTRACTORS[kind](s)
                if not jobs and kind == "generic":
                    routes = ex_routes(s)
                    if routes:
                        # ページ一覧はサイトのどのページにも同じものが入っているので、サイト単位の1本の時系列にまとめる
                        jobs, kind = routes, "routes"
                        board = board.split("/", 1)[0] + "（サイトのページ一覧）"
                jl = as_jobs(jobs)
                if a.no_body:
                    for j in jl:
                        j.pop("body", None)
                rec = dict(timestamp=d["timestamp"], board=canon_board(board), source=d["source"], kind=kind,
                           stated_count=stated, path=d["path"], jobs=jl)
                label, msg = kind, f"stated={stated} parsed={len(jobs)}"
            sha = d.get("sha256") or hashlib.sha256(s.encode()).hexdigest()
            keys = [(rec["board"], jid, d["timestamp"][:8], "sha", sha),
                    (rec["board"], jid, d["timestamp"][:8], "jobs", json.dumps(rec["jobs"], sort_keys=True, ensure_ascii=False))]
            recs.append((rec, keys, f"{d['timestamp'][:8]} {label:10} {rec['board'][:60]:60} {msg}"))
        # 同じ置き場・同じ日に同じ中身（本文のハッシュか、抜いた求人がまったく同じ）なら1つだけ残す。
        # 残すのはその中で最も遅い時点（timeline は同じ日の最後の時点を使うので、結果が変わらない）
        keep = set()
        for i in sorted(range(len(recs)), key=lambda i: (recs[i][0]["timestamp"], i), reverse=True):
            if not a.keep_dupes and any(k in seen for k in recs[i][1]):
                dropped += 1
                continue
            seen.update(recs[i][1])
            keep.add(i)
        for i, (rec, _, line) in enumerate(recs):
            if i in keep:
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n += 1
                print(line)
    print(f"extract: {n} snapshots → {a.out}" + (f"（同じ日・同じ中身の重複 {dropped} 件を落とした）" if dropped else "")
          + (f"（本文のファイルが無い {missing} 件）" if missing else ""))


# ---------------------------------------------------------------- timeline
CAVEATS = """> **読み方の注意**
> - 初出・最終確認は「保存された時点」。掲載の開始・終了はその間のどこか（時点の間は観測していない）。
> - 求人の差分は「会社が変わった」より「その時期にどの席が空いていたか」を映す。同じ職名で技術が変わったら、移行と並行チームの両方を疑う。
> - 公開求人は社員で採りたい席に偏る。業務委託・派遣の席は出にくいので、公開求人の構成から組織全体の構成は推せない。
> - 公開求人が長く出ないことは、補充をやめたシグナルになりうる。0件の時点は、ページの作りの変化（別サービスへの移転）でないか確かめる。
> - Wayback には Common Crawl 由来の保存が混ざる（時刻が秒まで同じ）。同じ時点を独立の2本と数えない。
> - 個別ページの URL は使い回されることがある（閉じた求人の URL に別の求人が載る。HRMOS で実例あり）。個別ページは見出しか、求人データの識別子（`--key ident`）で同定する。
> - 掲載日（datePosted）は会社が求人に付けた日付で、作り直し・再公開で新しくなることがある。HERP の新形式（/careers/companies/）は日本時間を UTC と表示しているとみられ、旧形式（/v1/）より9時間遅い（※を付けた）。
> - HERP の旧形式（/v1/<slug>）と新形式（/careers/companies/<slug>/jobs）の一覧は同じ求人 ID を使うので、1つの置き場（herp.careers/<slug>）にまとめている。
"""


def d8(ts: str) -> str:
    return f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"


def norm_title(t: str) -> str:
    # 全角・半角の揺れ（括弧・英数字・スラッシュ・空白）を畳んでから比べる
    t = unicodedata.normalize("NFKC", (t or "").replace("\x00", ""))
    return re.sub(r"\s+", "", t).lower()


def ts_num(ts: str) -> float:
    try:
        return time.mktime(time.strptime((ts + "00000000000000")[:14], "%Y%m%d%H%M%S"))
    except ValueError:
        return 0.0


def cmd_timeline(a):
    snaps = [json.loads(l) for l in open(a.jobs) if l.strip()]
    byboard, details = defaultdict(list), defaultdict(list)
    for s in snaps:
        s["board"] = canon_board(s["board"])  # 古い jobs.jsonl も HERP の新旧をまとめる
        if s["kind"] == "detail":
            details[s["board"]].append(s)
        else:
            byboard[s["board"]].append(s)
    # 個別ページの求人データの識別子。一覧の求人には、同じ置き場・同じ ID の個別ページの最も近い時点の識別子を借りる
    idents = defaultdict(list)
    for board, ss in details.items():
        for s in ss:
            j = s["jobs"][0]
            if j.get("ident") and not j.get("closed"):
                idents[(board, j["id"])].append((ts_num(s["timestamp"]), j["ident"]))

    def key_of(board, ts, j):
        if a.key == "id":
            return j["id"]
        if a.key == "title":
            return norm_title(j["title"])
        if j.get("ident"):
            return j["ident"]
        c = idents.get((board, j["id"]))
        if c:
            t = ts_num(ts)
            return min(c, key=lambda x: abs(x[0] - t))[1]
        return j["id"]
    L = ["# 求人の時系列（jobtrail）", "", CAVEATS]
    keyname = {"id": "ID", "title": "職名", "ident": "求人データの識別子（無ければ ID）"}[a.key]
    for board, ss in byboard.items():
        ss.sort(key=lambda s: s["timestamp"])
        # 同日の重複時点は1つに畳む（後のものを残す）
        day = OrderedDict()
        for s in ss:
            day[s["timestamp"][:8]] = s
        ss = list(day.values())
        L += [f"## {board}", ""]
        if any(x["kind"] == "routes" for x in ss):
            L += ["> 出典の欄に「（ページ一覧）」とある時点は、サイトに埋め込まれたページの一覧から拾った。"
                  "**掲載中の職ではなく、その時点でページが存在した職**（閉じた求人のページが残っていることがある）。", ""]
        L += ["| 時点 | 出典 | 表示件数 | 抽出件数 | 新規 | 消えた |", "|---|---|---|---|---|---|"]
        prev, first, last, title, n = None, {}, {}, {}, defaultdict(int)
        idsof, titles = defaultdict(set), defaultdict(list)
        for s in ss:
            ids = OrderedDict()
            for j in s["jobs"]:
                k = key_of(board, s["timestamp"], j)
                ids.setdefault(k, j["title"])
                idsof[k].add(j["id"])
            for k, t in ids.items():
                first.setdefault(k, s["timestamp"])
                last[k] = s["timestamp"]
                title[k] = t
                if t not in titles[k]:
                    titles[k].append(t)
                n[k] += 1
            new = [ids[k] for k in ids if prev is not None and k not in prev]
            gone = [prev[k] for k in (prev or {}) if k not in ids]
            sc = "" if s.get("stated_count") is None else str(s["stated_count"])
            src = s["source"] + ("（ページ一覧）" if s["kind"] == "routes" else "")
            L.append(f"| {d8(s['timestamp'])} | {src} | {sc} | {len(ids)} | "
                     f"{'<br>'.join(new) if prev is not None else '（最初の時点）'} | {'<br>'.join(gone)} |")
            prev = ids
        L += ["", f"職種ごと（{len(first)} 件、初出順。突き合わせは {keyname}）", "",
              "| ID | 職名 | 初出 | 最終確認 | 時点数 |", "|---|---|---|---|---|"]
        for k in sorted(first, key=lambda k: (first[k], k)):
            shown = " → ".join(titles[k]) if len(titles[k]) > 1 else title[k]  # 同じ ID のまま改名された職は経過を出す
            ids = ", ".join(sorted(idsof[k]))
            if a.key == "ident" and k not in idsof[k]:
                ids = f"{k}（URL: {ids}）"
            L.append(f"| {ids} | {shown} | {d8(first[k])} | {d8(last[k])} | {n[k]} |")
        multi = [k for k in first if len(idsof[k]) > 1]
        if a.key == "title" and multi:
            L += ["", f"> 同じ職名が別の ID で出た職種が {len(multi)} 件ある。ID の振り直しか、同じ職の再掲（一度閉じて再募集）。"
                  "ID で突き合わせると「消えて新規」に見えるので、職名で突き合わせている。"]
        if a.key == "ident" and multi:
            L += ["", f"> 同じ識別子の求人が別の URL で出たものが {len(multi)} 件ある（URL の付け替え）。"]
        L.append("")
    if details:
        L += ["## 個別の求人ページの保存（一覧が無い時点の補い）", "",
              "一覧の保存が無い時期でも、個別ページが保存されていればその時点で掲載中だったと言える。"
              "「終了の表示」の時点は、ページは残っていたが募集終了と出ていた（掲載中の証拠にしない）。", "",
              "| 置き場 | ID | 識別子 | 職名（ページの見出し） | 掲載日（datePosted） | 保存された時点 | 終了の表示 |",
              "|---|---|---|---|---|---|---|"]
        tz_note = False
        for board, ss in details.items():
            g = OrderedDict()
            for s in sorted(ss, key=lambda s: s["timestamp"]):
                j = s["jobs"][0]
                e = g.setdefault((j["id"], j["title"]), {"live": set(), "closed": set(), "ident": set(), "posted": []})
                e["closed" if j.get("closed") else "live"].add(d8(s["timestamp"]))
                if j.get("ident"):
                    e["ident"].add(j["ident"])
                if j.get("posted"):
                    p = j["posted"] + ("※" if j.get("posted_note") else "")
                    tz_note |= bool(j.get("posted_note"))
                    if p not in e["posted"]:
                        e["posted"].append(p)
            for (jid, t), e in sorted(g.items(), key=lambda kv: min(kv[1]["live"] | kv[1]["closed"])):
                L.append(f"| {board} | {jid} | {', '.join(sorted(e['ident']))} | {t} | {'<br>'.join(e['posted'])} | "
                         f"{', '.join(sorted(e['live']))} | {', '.join(sorted(e['closed']))} |")
        if tz_note:
            L += ["", "> ※ HERP の新形式のページの datePosted。日本時間を UTC と表示しているとみられる（旧形式より9時間遅い）。"
                  "そのまま載せている。"]
        L.append("")
    out = "\n".join(L)
    if a.out:
        open(a.out, "w").write(out)
        print(f"timeline → {a.out}")
    else:
        print(out)


# ---------------------------------------------------------------- studio
STUDIO_PUB = re.compile(r"storage\.googleapis\.com/studio-publish/projects/([A-Za-z0-9]+)/([A-Za-z0-9]+)/")
# ページの経路と UUID の並び。古い型は間に座標 {"x":..,"y":..} を挟み、新しい Nuxt のデータは経路の直後に UUID が来る
STUDIO_ROUTE = re.compile(r'"((?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+)",(?:\{"x":\d+,"y":\d+\},)?(?:\d+,)?(?:"page",)?'
                          r'"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"')
CSS_TOKEN = re.compile(r"^(?:[-\d.]+(?:px|%|em|rem|vw|vh|deg|s|fr)?|#[0-9a-fA-F]{3,8}|rgba?\([^)]*\)|"
                       r"(?:rgba?|translate|var|calc|hsla?)\(\)|solid|dashed|dotted|inset|none|auto|"
                       r"left|right|top|bottom|center)$")


def is_ident(line: str) -> bool:
    """ID・スラッグ・CSS のキーワードらしい ASCII の1語か（日本語の行や "Role" のような見出しは残す）"""
    return bool(re.fullmatch(r"[A-Za-z0-9_.-]+", line)) and (bool(re.search(r"[\d_.-]", line)) or line.islower())


def studio_texts(o, out: list) -> list:
    """STUDIO のページ JSON から、人が読む文字列だけを順に拾う（CSS の値・パス・ID は捨てる）"""
    if isinstance(o, str):
        for line in html.unescape(re.sub(r"<[^>]+>", "\n", o)).splitlines():
            line = line.strip()
            if (not line or line.startswith(("/", "http", "#")) or is_ident(line)
                    or all(CSS_TOKEN.match(t) for t in re.sub(r"\([^)]*\)", "()", line).split())):
                continue
            if line not in out:
                out.append(line)
    elif isinstance(o, dict):
        for v in o.values():
            studio_texts(v, out)
    elif isinstance(o, list):
        for v in o:
            studio_texts(v, out)
    return out


def unescape_slash(s: str) -> str:
    """2026-04 ごろからの STUDIO の保存は、URL や経路の / を \\u002F と書く。"""
    return s.replace("\\u002F", "/").replace("\\/", "/")


def studio_pubs(snapdir: str, match: str) -> OrderedDict:
    """保存版の HTML から、参照している公開版（project, publish）ごとに、時点と経路→UUID を集める。"""
    fidx = os.path.join(snapdir, "fetched.jsonl")
    if not os.path.exists(fidx):
        sys.exit(f"{fidx} が無い（fetch / live の置き場を渡す）")
    pubs = OrderedDict()  # (project, publish) -> {"ts": set, "routes": {route: (uuid, from)}}
    for d in (json.loads(l) for l in open(fidx) if l.strip()):
        if not d.get("ok"):
            continue
        s = read_snap(snapdir, d.get("path") or "")
        if s is None:
            continue
        s = unescape_slash(s)
        m = STUDIO_PUB.search(s)
        if not m:
            continue
        e = pubs.setdefault(m.groups(), {"ts": set(), "routes": OrderedDict()})
        e["ts"].add(d["timestamp"])
        for route, uuid in STUDIO_ROUTE.findall(s):
            if re.search(match, route):
                e["routes"].setdefault(route, (uuid, "html"))
    return pubs


def studio_index_routes(index: dict, match: str) -> list[tuple[str, str]]:
    """公開版の index.json の pages（id=経路、uuid）から、match に合うページ。"""
    out = []
    for pg in index.get("pages") or []:
        r, u = (pg.get("id") or "").strip("/"), pg.get("uuid")
        if u and r and re.search(match, r):
            out.append((r, u))
    return out


def cmd_studio(a):
    pubs = studio_pubs(a.snapdir, a.match)
    if not pubs:
        sys.exit("STUDIO の公開版を参照する保存版が無い（STUDIO 製のサイトではない）")
    os.makedirs(a.out, exist_ok=True)
    if not a.no_index:
        # 公開版のフォルダの index.json に全ページの経路と UUID がある。保存版の HTML から拾えない型でもここから取れる
        os.makedirs(os.path.join(a.out, "index"), exist_ok=True)
        for (proj, pub), e in pubs.items():
            code, body = http_get(f"https://storage.googleapis.com/studio-publish/projects/{proj}/{pub}/index.json")
            n0 = len(e["routes"])
            if code == 200:
                try:
                    for r, u in studio_index_routes(json.loads(body), a.match):
                        e["routes"].setdefault(r, (u, "index"))
                    open(os.path.join(a.out, "index", pub + ".json"), "wb").write(body)
                except ValueError:
                    code = -1
            print(f"index {code} {pub} +{len(e['routes']) - n0} pages")
            time.sleep(a.sleep)
    L = ["# STUDIO の公開版から取り戻した求人の本文", "",
         "> 保存版の HTML が参照する公開版（publish）ごとに、ページの JSON を取った。公開版は作り直すたびに新しい ID になり、"
         "古い公開版の JSON が残っていることがある。**本文はその公開版の時点のもの**で、参照した保存版の時点は下の表のとおり。"
         "経路の出どころは、保存版の HTML（html）か公開版の index.json（index）。", "",
         "| 公開版 | 参照した保存版の時点 | ページ | 出どころ | 結果 | 本文（先頭） |", "|---|---|---|---|---|---|"]
    with open(os.path.join(a.out, "studio.jsonl"), "w") as f:
        for (proj, pub), e in pubs.items():
            ts = sorted(e["ts"])
            for route, (uuid, src) in e["routes"].items():
                url = f"https://storage.googleapis.com/studio-publish/projects/{proj}/{pub}/page-views/{uuid}.json"
                code, body = http_get(url)
                lines = []
                if code == 200:
                    try:
                        lines = studio_texts(json.loads(body), [])
                    except ValueError:
                        code = -1
                name = f"{pub}__{slugify(route)}"
                if lines:
                    open(os.path.join(a.out, name + ".txt"), "w").write("\n".join(lines) + "\n")
                    open(os.path.join(a.out, name + ".json"), "wb").write(body)
                f.write(json.dumps(dict(project=proj, publish=pub, snapshots=ts, route=route, uuid=uuid, url=url,
                                        route_from=src, code=code, path=(name + ".txt") if lines else None,
                                        head=lines[:1]), ensure_ascii=False) + "\n")
                L.append(f"| {pub} | {d8(ts[0])}〜{d8(ts[-1])}（{len(ts)}） | {route} | {src} | {code} | "
                         f"{' / '.join(lines[:2])[:80] if lines else ''} |")
                print(f"{code} {pub} {route} ({src})")
                time.sleep(a.sleep)
    open(os.path.join(a.out, "studio.md"), "w").write("\n".join(L) + "\n")
    print(f"studio: {sum(len(e['routes']) for e in pubs.values())} pages in {len(pubs)} publishes → {a.out}")


# ---------------------------------------------------------------- urls
def cmd_urls(a):
    caps = [json.loads(l) for l in open(a.captures)]
    g = defaultdict(list)
    for c in caps:
        u = c["original"].split("?")[0].rstrip("/")
        g[u].append(c["timestamp"])
    L = ["| URL | 初回の保存 | 最終の保存 | 保存数 |", "|---|---|---|---|"]
    for u in sorted(g, key=lambda u: min(g[u])):
        ts = sorted(g[u])
        L.append(f"| {u} | {d8(ts[0])} | {d8(ts[-1])} | {len(ts)} |")
    out = "\n".join(L) + "\n"
    if a.out:
        open(a.out, "w").write(out)
        print(f"urls: {len(g)} → {a.out}")
    else:
        print(out)


# ---------------------------------------------------------------- selftest
def selftest():
    h = ('<p>全 2 件</p><a href="https://hrmos.co/pages/x/jobs/0001"><h2>制御ソフトウェアエンジニア</h2></a>'
         '<a href="https://hrmos.co/pages/x/jobs/0002"><h2>光学エンジニア</h2></a>')
    j, c = ex_hrmos(h)
    assert c == 2 and list(j.values()) == ["制御ソフトウェアエンジニア", "光学エンジニア"], (j, c)
    lv = '<div class="posting" data-qa-posting-id="abc"><a><h5 data-qa="posting-name">Field Service</h5></a></div>'
    assert ex_lever(lv)[0]["abc"]["title"] == "Field Service"
    gh = '<div class="opening"><a href="/x/jobs/123">Optics Engineer</a></div>'
    assert ex_greenhouse(gh)[0] == {"123": "Optics Engineer"}
    caps = [{"original": "u", "timestamp": "1", "digest": "a"}, {"original": "u", "timestamp": "2", "digest": "a"},
            {"original": "u", "timestamp": "3", "digest": "b"}]
    assert [c["timestamp"] for c in dedupe(caps)] == ["1", "3"]
    assert list(ex_generic("<tr><th>募集職種</th><td>①研究者（理論）<br>②エンジニア（光学）</td></tr>")[0]) == ["研究者（理論）", "エンジニア（光学）"]
    assert is_detail("https://hrmos.co/pages/x/jobs/0201001") and not is_detail("https://hrmos.co/pages/x/jobs")
    assert is_detail("https://x.com/en/career/jobs/experimental-physicist/") and not is_detail("https://x.com/en/career/jobs/")
    g = ('<a href="https://x.com/careers/">Careers</a><div><h3>Software Engineer</h3>'
         '<a href="https://x.com/positions/software-engineer/">Apply Now</a></div>')
    assert ex_generic(g)[0] == {"software-engineer": "software engineer"}, ex_generic(g)
    st = '{"meta":1},"careers/apply/optical-engineer",{"x":1},"careers/research-staff",[1],"careers/apply"'
    assert list(ex_routes(st)) == ["optical-engineer", "research-staff"], ex_routes(st)
    assert is_detail("https://nano-qt.com/positions/software-engineer/") and not is_detail("https://nano-qt.com/positions/")
    assert is_detail("https://jobs.ashbyhq.com/x/457b7524-9005-484c-86a7-65992c1b1189/application")
    st2 = '"careers/photonic-software-engineer",{"x":118,"y":118},"5debc72e-3137-47a6-9c9f-c7345e5b18aa",['
    assert STUDIO_ROUTE.findall(st2) == [("careers/photonic-software-engineer", "5debc72e-3137-47a6-9c9f-c7345e5b18aa")]
    assert studio_texts({"a": ["0px 0px 60px 0px", "Software Engineer", "/careers", "rgba(1, 2, 3, 0.2)",
                               "<p>本社（東京都新宿区）</p>", "1px solid #389fc9", "Pythonによる制御系ソフトウェア開発の経験", "Role",
                               "flex", "5debc72e-3137", "hero_title"]}, []) == [
        "Software Engineer", "本社（東京都新宿区）", "Pythonによる制御系ソフトウェア開発の経験", "Role"]
    tp = {"recruitmentOpenPageHome": {"recruitmentPageGroups": [{"recruitmentOpenPages": [
        {"id": 128840, "name": "ハードウェア制御ソフトウェアエンジニア", "requisition": {"name": "D03_003_制御"}},
        {"id": 7, "name": "PMO", "requisition": {}}]}]}}
    th = '<div data-react-props="' + html.escape(json.dumps(tp, ensure_ascii=False)) + '"></div>'
    assert ex_talentio(th)[0] == {"D03_003": "ハードウェア制御ソフトウェアエンジニア", "7": "PMO"}, ex_talentio(th)
    assert is_detail("https://open.talentio.com/r/1/c/optqc.job-board/pages/128840")
    assert norm_title("Ｒ＆Ｄ（制御）／Lead") == norm_title("R&D(制御)/Lead") and text("a\x00b") == "ab"
    assert is_detail("https://herp.careers/v1/sleenergy/z0Z9uiXu6nnh")
    assert is_detail("https://herp.careers/careers/companies/sleenergy/jobs/H97zx23iu7hN")
    assert not is_detail("https://herp.careers/careers/companies/sleenergy")
    assert not is_detail("https://herp.careers/careers/companies/sleenergy/jobs")
    hp = ('<a href="/careers/companies/x/jobs/H97zx23iu7hN"><span>106_電気電子エンジニア</span></a>'
          '<a href="https://herp.careers/v1/x/z0Z9uiXu6nnh">制御エンジニア</a>')
    assert ex_herp(hp)[0] == {"H97zx23iu7hN": "106_電気電子エンジニア", "z0Z9uiXu6nnh": "制御エンジニア"}
    assert GENERIC_LINK.match("この職種にエントリーする")
    # STUDIO: 座標の無い型、/ を \\u002F と書く型（2026-04 以降）、公開版の index.json
    st3 = unescape_slash('"recruit\\u002Fproductmanager","e1592b4f-fa0a-497e-ac35-0f6ab48a0578",[99,184]')
    assert STUDIO_ROUTE.findall(st3) == [("recruit/productmanager", "e1592b4f-fa0a-497e-ac35-0f6ab48a0578")]
    pub = unescape_slash('"https:\\u002F\\u002Fstorage.googleapis.com\\u002Fstudio-publish\\u002Fprojects\\u002FBmqMKmMzWX\\u002FXqz7pJkpaD\\u002F"')
    assert STUDIO_PUB.search(pub).groups() == ("BmqMKmMzWX", "Xqz7pJkpaD")
    assert studio_index_routes({"pages": [{"id": "/", "uuid": "a"}, {"id": "recruit/ml", "uuid": "b"}, {"id": "about", "uuid": "c"}]},
                               r"^recruit/") == [("recruit/ml", "b")]
    # discover: 前方一致に区切りを付ける（jizai は jizaie に当てない）。career と careers は1回の照会にまとめる
    assert under("https://herp.careers/v1/jizai/AbC", "herp.careers/v1/jizai") and under("http://herp.careers:443/v1/jizai", "herp.careers/v1/jizai")
    assert not under("https://herp.careers/v1/jizaie/AbC", "herp.careers/v1/jizai")
    assert not under("https://www.x.com/careers/a", "x.com/career") and under("https://www.x.com/careers?a=1", "x.com/careers")
    qs, cov = plan_queries(["x.com/career", "x.com/careers", "x.com/en/career", "x.com/en/careers", "x.com/recruit"])
    assert qs == ["x.com/career", "x.com/en/career", "x.com/recruit"] and cov["x.com/careers"] == "x.com/career", (qs, cov)
    selftest_detail()
    selftest_net()
    print("selftest ok")


def selftest_detail():
    """HRMOS の英数字 ID・求人データ（JSON-LD）・HERP の新旧・Lever・Talentio の本文・終了の表示・extract の重複。"""
    import tempfile
    from types import SimpleNamespace as NS
    # HRMOS は URL に会社が付けた英数字を使える。数字の URL と混ざる
    h = ('<p>全 2 件</p><li><a href="https://hrmos.co/pages/fv/jobs/FV-404-SW"><h2>ソフトウェアエンジニア</h2></a></li>'
         '<li><a href="https://hrmos.co/pages/fv/jobs/3264974"><h2>旧ソフトウェア</h2></a></li>')
    assert ex_hrmos(h) == (OrderedDict([("FV-404-SW", "ソフトウェアエンジニア"), ("3264974", "旧ソフトウェア")]), 2)
    assert is_detail("https://hrmos.co/pages/fv/jobs/FV-404-SW")
    assert detail_key("hrmos.co/pages/fv/jobs/FV-404-SW") == ("hrmos.co/pages/fv/jobs", "FV-404-SW")
    assert detail_key("jobs.lever.co/m/2e942834-6b11-455c-881b-31a4d25ea7e2/apply")[1] == "2e942834-6b11-455c-881b-31a4d25ea7e2"
    ld = ('<script type="application/ld+json">{"@type":"JobPosting","title":"ソフトウェアエンジニア",'
          '"datePosted":"2024-02-07T04:54:26.000Z","identifier":{"@type":"PropertyValue","value":"1996089786131701760"},'
          '"description":"\\u003ch2\\u003e業務\\u003c/h2\\u003e\\u003cul\\u003e\\u003cli\\u003e制御\\u003c/li\\u003e\\u003c/ul\\u003e"}</script>')
    i = detail_info(ld, "https://hrmos.co/pages/fv/jobs/FV-404-SW", "hrmos")
    assert i["ident"] == "1996089786131701760" and i["posted"].startswith("2024-02-07") and i["body"] == "■業務\n・制御", i
    # HERP: 新旧の一覧は同じ置き場。新形式の datePosted には注記
    assert canon_board("herp.careers/v1/atom") == canon_board("herp.careers/careers/companies/atom/jobs") == "herp.careers/atom"
    assert canon_board("herp.careers/v1/atom/requisition-groups/3ababec8") != "herp.careers/atom"
    assert canon_board("api.lever.co/v0/postings/mujininc") == "jobs.lever.co/mujininc"
    assert "posted_note" in detail_info(ld, "https://herp.careers/careers/companies/atom/jobs/4gpKG22KdZlR", "herp")
    assert "posted_note" not in detail_info(ld, "https://herp.careers/v1/atom/4gpKG22KdZlR", "herp")
    # Lever: 一覧の部門・チーム・勤務地・勤務形態・雇用形態、API の本文・作成日時・給与幅、個別ページの本文
    lv = ('<div class="large-category-header">1 - Software</div><div class="posting-category-title large-category-label">CV Team</div>'
          '<div class="posting" data-qa-posting-id="a1"><a><h5 data-qa="posting-name">CV Engineer</h5><div class="posting-categories">'
          '<span class="display-inline-block small-category-label workplaceTypes">On-site — </span>'
          '<span class="sort-by-commitment posting-category small-category-label commitment">Full-Time</span>'
          '<span class="sort-by-location posting-category small-category-label location">Tokyo</span></div></a></div>')
    assert ex_lever(lv)[0]["a1"] == {"title": "CV Engineer", "department": "1 - Software", "team": "CV Team",
                                     "location": "Tokyo", "workplaceType": "On-site", "commitment": "Full-Time"}, ex_lever(lv)
    api = json.dumps([{"id": "a1", "text": "CV Engineer", "categories": {"team": "CV Team", "location": "Tokyo"},
                       "workplaceType": "onsite", "createdAt": 1790660219023, "salaryRange": {"min": 8, "max": 15},
                       "descriptionBody": "<div>概要</div>", "lists": [{"text": "要件", "content": "<li>C++</li>"}]}])
    j = ex_lever_api(api)[0]["a1"]
    assert j["created"] == "2026-09-29T05:36:59Z" and j["salaryRange"]["max"] == 15 and j["body"] == "概要\n■要件\n・C++", j
    ldt = ('<div class="posting-headline"><h2>Robotics Engineer</h2><div class="posting-categories">'
           '<div class="sort-by-time posting-category location">Tokyo</div>'
           '<div class="sort-by-commitment posting-category commitment">Full-Time /</div></div></div>'
           '<div class="posting-header"></div><div class="section-wrapper page-full-width"><div>Mujin creates</div>'
           '<h3>Requirements</h3><ul><li>C++</li></ul></div><div class="last-section-apply">Apply</div>')
    i = detail_info(ldt, "https://jobs.lever.co/m/2e942834-6b11-455c-881b-31a4d25ea7e2", "lever")
    assert i["title"] == "Robotics Engineer" and i["commitment"] == "Full-Time" and "■Requirements\n・C++" in i["body"], i
    # Talentio: 個別ページの本文は data-react-props の recruitmentOpenPage
    tp = {"recruitmentOpenPage": {"name": "制御エンジニア", "requisition": {"name": "D03_003_制御"},
                                  "requisitionDetails": [{"name": "職務内容", "value": "装置の制御"}],
                                  "jobDescriptionDetails": [{"name": "給与", "value": "600万円〜", "selected": True},
                                                            {"name": "非表示", "value": "x", "selected": False}]}}
    th = '<div data-react-props="' + html.escape(json.dumps(tp, ensure_ascii=False)) + '"></div>'
    i = detail_info(th, "https://open.talentio.com/r/1/c/x/pages/128840", "talentio")
    assert i["title"] == "制御エンジニア" and i["ident"] == "D03_003" and i["body"] == "■職務内容\n装置の制御\n\n■給与\n600万円〜", i
    # 終了の表示（見出し・ボタンの文字全体）。本文の中の「募集終了」には当たらない
    assert closed_marker('<a class="sg-button l disabled">募集終了</a>') == "募集終了"
    assert closed_marker("<title>募集終了しています</title>") and closed_marker("<h2>This job is no longer available</h2>")
    assert closed_marker("<div>お探しの求人が見つかりませんでした</div>")
    assert closed_marker("<p>定員に達し次第、募集終了とします</p>") is None
    assert closed_marker('<script>{"children":"ページが見つかりません"}</script>') is None
    assert detail_info("<h1>x</h1>", "https://x.com/careers/a/b", "generic", empty_as_closed=True)["closed"] == "（本文なし）"
    with tempfile.TemporaryDirectory() as d:
        # fetched.jsonl が無いと、分かる言葉で止まる
        try:
            cmd_extract(NS(snapdir=d, out=os.path.join(d, "j.jsonl"), kind="auto", match=None, keep_dupes=False,
                           empty_as_closed=False, no_body=False))
            raise AssertionError("no SystemExit")
        except SystemExit as e:
            assert "fetched.jsonl が無い" in str(e)
        # 同じ日・同じ中身の保存（mujininc と mujininc/）は1つにする
        page = lv * 3
        open(os.path.join(d, "p.html"), "w").write(page)
        with open(os.path.join(d, "fetched.jsonl"), "w") as f:
            for ts, u in (("20260911083449", "https://jobs.lever.co/m/"), ("20260911083450", "https://jobs.lever.co/m"),
                          ("20261001000000", "https://jobs.lever.co/m")):
                f.write(json.dumps(dict(timestamp=ts, original=u, source="wayback", ok=True, path="p.html")) + "\n")
        import contextlib
        with contextlib.redirect_stdout(io.StringIO()):
            cmd_extract(NS(snapdir=d, out=os.path.join(d, "j.jsonl"), kind="auto", match=None, keep_dupes=False,
                           empty_as_closed=False, no_body=False))
        assert [json.loads(l)["timestamp"] for l in open(os.path.join(d, "j.jsonl"))] == ["20260911083450", "20261001000000"]
        # timeline: HERP の新旧の一覧を1つにまとめ、--key ident は個別ページの識別子で URL の使い回しを見分ける
        recs = [dict(timestamp="20260810000000", board="herp.careers/careers/companies/a/jobs", source="wayback", kind="herp",
                     jobs=[{"id": "AbCdEfGh1234", "title": "制御"}]),
                dict(timestamp="20261207000000", board="herp.careers/v1/a", source="live", kind="herp",
                     jobs=[{"id": "AbCdEfGh1234", "title": "制御"}]),
                dict(timestamp="20240101000000", board="hrmos.co/pages/x/jobs", source="wayback", kind="hrmos",
                     jobs=[{"id": "3176150", "title": "営業"}]),
                dict(timestamp="20260101000000", board="hrmos.co/pages/x/jobs", source="wayback", kind="hrmos",
                     jobs=[{"id": "3176150", "title": "営業"}]),
                dict(timestamp="20240102000000", board="hrmos.co/pages/x/jobs", source="wayback", kind="detail",
                     jobs=[{"id": "3176150", "title": "営業", "ident": "111"}]),
                dict(timestamp="20260102000000", board="hrmos.co/pages/x/jobs", source="wayback", kind="detail",
                     jobs=[{"id": "3176150", "title": "営業", "ident": "222", "posted": "2025-12-01"}])]
        open(os.path.join(d, "jobs.jsonl"), "w").write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in recs))
        with contextlib.redirect_stdout(io.StringIO()):
            cmd_timeline(NS(jobs=os.path.join(d, "jobs.jsonl"), out=os.path.join(d, "t.md"), key="ident"))
        t = open(os.path.join(d, "t.md")).read()
        assert t.count("## herp.careers/") == 1 and "## herp.careers/a" in t
        assert "| 111（URL: 3176150） |" in t and "| 222（URL: 3176150） |" in t and "2025-12-01" in t, t


def selftest_net():
    """HTTP まわり（gzip・全体の締め切り・自前の一覧・Common Crawl の失敗のまとめ）。外へは出ない。"""
    import tempfile
    import threading
    from http.server import BaseHTTPRequestHandler, HTTPServer
    global http_get
    # gzip のまま保存された本文は展開する。gzip でなければそのまま
    assert gunzip_if(gzip.compress("<html>求人</html>".encode())) == "<html>求人</html>".encode()
    assert gunzip_if(b"<html>") == b"<html>"

    # 1バイトずつ届く応答は、受信ごとの timeout では止まらないが、全体の締め切りで打ち切る
    class Slow(BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(200)
            self.send_header("Content-Length", "1000")
            self.end_headers()
            try:
                for _ in range(1000):
                    self.wfile.write(b"x"); self.wfile.flush(); time.sleep(0.05)
            except OSError:
                pass

        def log_message(self, *a):
            pass
    srv = HTTPServer(("127.0.0.1", 0), Slow)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    t0 = time.monotonic()
    code, body = http_get(f"http://127.0.0.1:{srv.server_port}/", tries=1, deadline=1.0, timeout=30)
    assert code == 0 and b"deadline" in body and time.monotonic() - t0 < 5, (code, body[:80])
    srv.shutdown()
    srv.server_close()

    with tempfile.TemporaryDirectory() as d:
        # 自前の一覧（jsonl・CDX の JSON・「時刻 URL」のテキスト）を fetch に渡せる
        open(os.path.join(d, "a.jsonl"), "w").write('{"timestamp": "20260808183754", "url": "https://herp.careers/v1/x/AbCdEfGh1234"}\n')
        open(os.path.join(d, "b.json"), "w").write('[["timestamp","original","statuscode"],["20260808183754","https://x.com/a","200"]]')
        open(os.path.join(d, "c.txt"), "w").write("com,x)/a 20260808183754 https://x.com/a text/html 200 ABC 123\n20250101000000 https://x.com/b\n")
        a = load_caps(os.path.join(d, "a.jsonl"))
        assert a[0]["original"].endswith("AbCdEfGh1234") and a[0]["source"] == "wayback"
        assert load_caps(os.path.join(d, "b.json"))[0]["original"] == "https://x.com/a"
        assert [c["original"] for c in load_caps(os.path.join(d, "c.txt"))] == ["https://x.com/a", "https://x.com/b"]

    # Common Crawl が落ちているとき、どの索引が失敗したか・一覧が取れなかったかをまとめる
    real = http_get
    try:
        http_get = lambda url, **k: (504, b"") if "CC-MAIN-2026-39" in url else (404, b"") if "-index" in url else (0, b"refused")
        cc, rep = cc_captures("x.com/a", False, 3, 0, indexes=["CC-MAIN-2026-39", "CC-MAIN-2026-33"])
        assert cc == [] and rep["failed"] == [("CC-MAIN-2026-39", 504)] and rep["none"] == ["CC-MAIN-2026-33"]
        assert "失敗した索引: CC-MAIN-2026-39=504" in cc_summary(rep)
        cc, rep = cc_captures("x.com/a", False, 3, 0)
        assert rep["collinfo_failed"] and "collinfo" in cc_summary(rep)
    finally:
        http_get = real


def add_net(s, deadline: float = DEADLINE, tries: int = TRIES):
    s.add_argument("--deadline", type=float, default=deadline,
                   help=f"1回の要求の全体の締め切り（秒、既定 {deadline:g}）。少しずつ届く応答で止まり続けないように")
    s.add_argument("--tries", type=int, default=tries, help=f"1つの URL の再試行の回数（既定 {tries}）")


def main():
    global DEADLINE, TRIES
    try:  # ファイルへリダイレクトしても進捗の行がその都度見えるように
        sys.stdout.reconfigure(line_buffering=True)
    except AttributeError:
        pass
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("discover", help="採用管理サービスと自社サイトの採用パスに保存版があるかを当てる")
    s.add_argument("--slug", action="append", help="会社の綴り（何度でも）"); s.add_argument("--domain", action="append")
    s.add_argument("--only", help="当たる種類を絞る（例 hrmos,herp,lever,site）。種類は ATS_PATTERNS の名前と site")
    s.add_argument("--max-queries", type=int, default=30,
                   help="CDX の照会の上限（既定 30、0 で無制限）。前方一致が重なる型は1回にまとめるので、対象の数より少ない")
    s.add_argument("--sleep", type=float, default=6); s.set_defaults(f=cmd_discover); add_net(s, tries=2)
    s = sp.add_parser("captures"); s.add_argument("url"); s.add_argument("--prefix", action="store_true")
    s.add_argument("--source", choices=["wayback", "cc", "both"], default="wayback")
    s.add_argument("--cc-latest", type=int, default=12, help="Common Crawl の新しい順の索引を何個引くか")
    s.add_argument("--cc-index", action="append",
                   help="引く Common Crawl の索引名（例 CC-MAIN-2026-39）。何度でも。索引の一覧が取れないときや、失敗した索引だけ引き直すとき")
    s.add_argument("--cc-tries", type=int, default=2, help="Common Crawl の索引1つあたりの再試行の回数（既定 2）")
    s.add_argument("--since"); s.add_argument("--all-status", action="store_true")
    s.add_argument("--keep-dupes", action="store_true"); s.add_argument("--sleep", type=float, default=4)
    s.add_argument("-o", "--out", required=True); s.set_defaults(f=cmd_captures); add_net(s)
    s = sp.add_parser("fetch", help="保存版の本文を取る（captures の出力か、自分で用意した URL と時刻の一覧から）")
    s.add_argument("captures", help="captures の出力（jsonl）、{timestamp, url} の jsonl、CDX の JSON、"
                                    "または1行に「時刻 URL」のテキスト")
    s.add_argument("-o", "--out", required=True)
    s.add_argument("--sleep", type=float, default=6); s.add_argument("--match", help="original に対する正規表現で絞る")
    s.add_argument("--source", choices=["wayback", "cc", "both"], default="both",
                   help="Wayback は混むと遅いので、Common Crawl を先に取ると早く読み始められる")
    s.set_defaults(f=cmd_fetch); add_net(s)
    s = sp.add_parser("live", help="いまのページを取って時点に足す"); s.add_argument("urls", nargs="*")
    s.add_argument("--lever", action="append", metavar="COMPANY",
                   help="Lever の公開 API（api.lever.co/v0/postings/<COMPANY>?mode=json）から全求人の本文・作成日時・"
                        "給与幅を取る。一覧ページの代わりになる")
    s.add_argument("-o", "--out", required=True); s.set_defaults(f=cmd_live); add_net(s, tries=2)
    s = sp.add_parser("extract"); s.add_argument("snapdir"); s.add_argument("-o", "--out", required=True)
    s.add_argument("--kind", choices=["auto", *EXTRACTORS], default="auto")
    s.add_argument("--match", help="この正規表現に合う URL の保存だけを読む（チーム紹介などを除く）")
    s.add_argument("--keep-dupes", action="store_true",
                   help="同じ置き場・同じ日・同じ中身（ハッシュ）の保存も別の時点として残す")
    s.add_argument("--empty-as-closed", action="store_true",
                   help="個別ページで本文が取れないものも「終了」とみなす（既定は「募集終了」等の表示があるときだけ）。"
                        "本文を JavaScript で描くサイトでは全部が終了に見えるので注意")
    s.add_argument("--no-body", action="store_true", help="個別ページ・Lever API の本文を jobs.jsonl に書かない")
    s.set_defaults(f=cmd_extract)
    s = sp.add_parser("timeline"); s.add_argument("jobs"); s.add_argument("-o", "--out")
    s.add_argument("--key", choices=["title", "id", "ident"], default="title",
                   help="職種の突き合わせ。既定は職名（採用管理サービスが ID を振り直すことがあるため）。"
                        "ident は個別ページの求人データの識別子（JSON-LD の identifier、Talentio は募集コード）で突き合わせる。"
                        "HRMOS は URL の番号を別の求人に使い回すので ident が確か。一覧の求人は同じ URL の個別ページの"
                        "最も近い時点の識別子を借り、無ければ ID のまま")
    s.set_defaults(f=cmd_timeline)
    s = sp.add_parser("urls"); s.add_argument("captures"); s.add_argument("-o", "--out"); s.set_defaults(f=cmd_urls)
    s = sp.add_parser("studio"); s.add_argument("snapdir"); s.add_argument("-o", "--out", required=True)
    s.add_argument("--match", default=r"^(careers?|jobs?|recruit|positions?)/", help="取るページの経路（正規表現）")
    s.add_argument("--no-index", action="store_true",
                   help="公開版の index.json（全ページの経路と UUID の表）を読まない。既定は読んで、保存版の HTML から"
                        "拾えなかったページも足す")
    s.add_argument("--sleep", type=float, default=0.5); s.set_defaults(f=cmd_studio); add_net(s, tries=2)
    s = sp.add_parser("selftest"); s.set_defaults(f=lambda a: selftest())
    a = p.parse_args()
    DEADLINE = getattr(a, "deadline", DEADLINE)
    TRIES = getattr(a, "tries", TRIES)
    a.f(a)


if __name__ == "__main__":
    main()
