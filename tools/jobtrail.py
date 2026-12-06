#!/usr/bin/env python3
"""jobtrail — 会社の公開求人を、ウェブ保存版の全時点から時系列に並べる。

求人ページの「いま」だけでなく、Wayback Machine と Common Crawl に残る全時点を集め、
時点ごとの求人一覧と、職種ごとの初出・最終確認を表にする。E070（シンクサイト）で
手作業でやった手順を道具にしたもの。標準ライブラリだけで動く。

サブコマンド（上から順に使う）:

  discover   よくある採用管理サービス（HRMOS・Lever・Greenhouse・Ashby・HERP ほか）と
             自社サイトの採用パスに、保存版があるかを当てる
  captures   1つの URL（または前方一致）の保存版の一覧を取る → captures.jsonl
  fetch      保存版の本文を取る（Wayback は id_ で原文、Common Crawl は WARC の範囲取得）
  extract    保存した本文から求人（ID・職名）を抜く → jobs.jsonl
  timeline   時点ごとの件数・新規・消滅と、職種ごとの初出・最終確認を Markdown にする
  live       いまのページを取って、同じ置き場に「live」の時点として足す
  urls       前方一致の一覧から、個別求人ページの URL ごとに初回・最終の保存時刻を出す
  studio     STUDIO で作られたサイトの保存版から、各時点の公開版の求人本文を取り戻す
             （保存版の HTML には本文が無く、公開版ごとのページの JSON が別の置き場に残っている）

例:
  python3 jobtrail.py discover --slug yaqumo --domain yaqumo.com
  python3 jobtrail.py captures https://hrmos.co/pages/yaqumo/jobs -o caps.jsonl
  python3 jobtrail.py fetch caps.jsonl -o snap/
  python3 jobtrail.py extract snap/ -o jobs.jsonl
  python3 jobtrail.py timeline jobs.jsonl -o timeline.md
  python3 jobtrail.py captures https://hrmos.co/pages/yaqumo/jobs/ --prefix -o jobcaps.jsonl
  python3 jobtrail.py urls jobcaps.jsonl -o joburls.md
  python3 jobtrail.py studio snap/ -o studio/

読み方の注意（E070（シンクサイト）で本人に確かめて分かったこと。timeline の出力にも書く）:
- 初出・最終確認は「保存された時点」で、掲載期間そのものではない。時点の間は観測していない。
- 求人の差分は「会社が変わった」ではなく「その時期にどの席が空いていたか」を映す。
  同じ職名で技術が変わったら、移行と並行チームの両方を疑う。
- 公開求人は社員で採りたい席（リーダー・管理職）に偏る。業務委託の席は出にくい。
- 公開求人が長く出ないことは、補充をやめたシグナルになりうる。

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
def http_get(url: str, *, timeout: int = 90, headers: dict | None = None,
             tries: int = 4, backoff: float = 15.0) -> tuple[int, bytes]:
    """GET。429・5xx・Wayback の一時停止ページは待って再試行する。"""
    h = {"User-Agent": UA}
    if headers:
        h.update(headers)
    last = (0, b"")
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers=h)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                body = r.read()
                if r.headers.get("Content-Encoding") == "gzip":
                    body = gzip.decompress(body)
                code = r.status
        except urllib.error.HTTPError as e:
            code, body = e.code, e.read() if hasattr(e, "read") else b""
        except Exception as e:  # timeout, reset
            code, body = 0, str(e).encode()
        last = (code, body)
        transient = code in (0, 429, 502, 503, 504) or (
            len(body) < 30000 and (b"Temporarily Offline" in body or b"Too Many Requests" in body))
        if not transient:
            return code, body
        wait = backoff * (i + 1)
        print(f"  retry {i+1}/{tries} code={code} wait={wait:.0f}s {url[:100]}", file=sys.stderr)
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
    code, body = http_get(CDX + "?" + urllib.parse.urlencode(q), timeout=180)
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


def cc_indexes(latest: int) -> list[str]:
    code, body = http_get(CC_COLLINFO, timeout=60)
    if code != 200:
        return []
    return [c["id"] for c in json.loads(body)][:latest]


def cc_captures(url: str, prefix: bool, latest: int, sleep: float) -> list[dict]:
    out, failed = [], []
    for idx in cc_indexes(latest):
        q = {"url": url + ("*" if prefix and not url.endswith("*") else ""), "output": "json"}
        code, body = http_get(f"https://index.commoncrawl.org/{idx}-index?" + urllib.parse.urlencode(q),
                              timeout=120, tries=2)
        time.sleep(sleep)
        if code == 404:  # その索引に該当なし
            continue
        if code != 200:
            failed.append(idx)
            continue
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
    if failed:
        print(f"  WARN: Common Crawl の索引 {len(failed)} 個が取得失敗（0件ではない）: {' '.join(failed)}",
              file=sys.stderr)
    return out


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
def cmd_discover(a):
    targets = []
    for s in a.slug or []:
        for kind, pat in ATS_PATTERNS:
            targets.append((kind, pat.format(s=s)))
    for dom in a.domain or []:
        for p in SITE_PATHS:
            targets.append(("site", f"{dom}/{p}"))
    print("| 種類 | URL（前方一致） | 保存数(200) | 個別URL数 | 初回 | 最終 |")
    print("|---|---|---|---|---|---|")
    for kind, t in targets:
        caps = wayback_captures(t, prefix=True)
        time.sleep(a.sleep)
        if caps is None:
            print(f"| {kind} | {t} | 取得失敗（再実行） | | | |", flush=True)
            continue
        if not caps:
            print(f"| {kind} | {t} | 0 | 0 | | |", flush=True)
            continue
        urls = {c["original"].split("?")[0].rstrip("/") for c in caps}
        ts = sorted(c["timestamp"] for c in caps)
        print(f"| {kind} | {t} | {len(caps)} | {len(urls)} | {ts[0][:8]} | {ts[-1][:8]} |", flush=True)


# ---------------------------------------------------------------- captures
def cmd_captures(a):
    caps = []
    if a.source in ("wayback", "both"):
        wb = wayback_captures(a.url, prefix=a.prefix, since=a.since, only_ok=not a.all_status)
        if wb is None:
            sys.exit("Wayback CDX の取得に失敗。時間を置いて再実行する（0件ではない）")
        caps += wb
    if a.source in ("cc", "both"):
        caps += cc_captures(a.url.replace("https://", "").replace("http://", ""),
                            a.prefix, a.cc_latest, a.sleep)
    n0 = len(caps)
    if not a.keep_dupes:
        caps = dedupe(caps)
    with open(a.out, "w") as f:
        for c in caps:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"captures: {n0} raw → {len(caps)} after digest dedupe → {a.out}")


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
    return 200, parts[2] if len(parts) == 3 else b""


def cmd_fetch(a):
    os.makedirs(a.out, exist_ok=True)
    idx_path = os.path.join(a.out, "fetched.jsonl")
    done = set()
    if os.path.exists(idx_path):
        for l in open(idx_path):
            d = json.loads(l)
            if d.get("ok"):
                done.add((d["timestamp"], d["original"], d["source"]))
    caps = [json.loads(l) for l in open(a.captures)]
    if a.match:
        caps = [c for c in caps if re.search(a.match, c["original"])]
    if a.source != "both":
        caps = [c for c in caps if c["source"] == a.source]
    with open(idx_path, "a") as idx:
        for i, c in enumerate(caps):
            key = (c["timestamp"], c["original"], c["source"])
            if key in done:
                continue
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
            print(f"[{i+1}/{len(caps)}] {'ok ' if ok else 'NG '}{code} {len(body):>7} {name}")
            time.sleep(a.sleep)


def cmd_live(a):
    """いまのページを取って、保存版と同じ置き場に「live」の時点として足す。"""
    os.makedirs(a.out, exist_ok=True)
    ts = time.strftime("%Y%m%d%H%M%S", time.gmtime())
    with open(os.path.join(a.out, "fetched.jsonl"), "a") as idx:
        for url in a.urls:
            code, body = http_get(url, tries=2)
            ok = code == 200 and len(body) > 500
            name = f"{ts}__live__{slugify(url)}.html"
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


def ex_hrmos(s: str):
    out = OrderedDict()
    parts = re.split(r'(<a[^>]+href="[^"]*/pages/[^/"]+/jobs/(\d+)[^"]*"[^>]*>)', s)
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


def ex_lever(s: str):
    out = OrderedDict()
    for pid, t in re.findall(r'data-qa-posting-id="([^"]+)".*?<h5[^>]*>(.*?)</h5>', s, re.S):
        out.setdefault(pid, text(t))
    return out, None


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


def ex_talentio(s: str):
    """Talentio の求人ボードは、求人の一覧を data-react-props 属性の JSON に持つ（本文の HTML は空）。
    ID は社内の募集コード（例 D03_003）があればそれ、無ければページ番号。"""
    out = OrderedDict()
    for raw in re.findall(r'data-react-props="([^"]+)"', s):
        try:
            d = json.loads(html.unescape(raw))
        except ValueError:
            continue
        home = d.get("recruitmentOpenPageHome") or {}
        for g in home.get("recruitmentPageGroups") or []:
            for pg in g.get("recruitmentOpenPages") or []:
                req = (pg.get("requisition") or {}).get("name") or ""
                m = re.match(r"([A-Z]\d+_\d+)", req)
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


DETAIL = [re.compile(p) for p in (r"/pages/[^/]+/jobs/\d+", r"jobs\.lever\.co/[^/]+/[0-9a-f-]{36}",
                                     r"/jobs/\d{4,}$", r"/career/jobs/[^/]+", r"/careers?/[^/]+/[^/]+",
                                     r"jobs\.ashbyhq\.com/[^/]+/[0-9a-f-]{36}", r"/positions/[^/]+$",
                                     r"open\.talentio\.com/.*/pages/\d+")]


HERP_DETAIL = re.compile(r"herp\.careers/(?:v1/[^/]+|careers/companies/[^/]+/jobs)/[A-Za-z0-9_-]{8,}$")


def is_detail(url: str) -> bool:
    u = url.split("?")[0].rstrip("/")
    if "herp.careers" in u:  # 汎用の /careers/x/y に当たってしまうので HERP は専用に判定する
        return bool(HERP_DETAIL.search(u))
    return any(p.search(u) for p in DETAIL)


def detail_title(s: str) -> str:
    for pat in (r"<h1[^>]*>(.*?)</h1>", r"<title[^>]*>(.*?)</title>"):
        m = re.search(pat, s, re.S | re.I)
        if m and text(m.group(1)):
            return text(m.group(1))[:150]
    return ""


EXTRACTORS = {"hrmos": ex_hrmos, "lever": ex_lever, "greenhouse": ex_greenhouse,
              "ashby": ex_ashby, "herp": ex_herp, "talentio": ex_talentio, "generic": ex_generic}


def guess_kind(url: str) -> str:
    for k in ("hrmos", "lever", "greenhouse", "ashby", "herp", "talentio"):
        if k in url:
            return k
    return "generic"


def cmd_extract(a):
    idx = [json.loads(l) for l in open(os.path.join(a.snapdir, "fetched.jsonl"))]
    n = 0
    with open(a.out, "w") as f:
        for d in idx:
            if not d.get("ok") or (a.match and not re.search(a.match, d["original"])):
                continue
            s = open(os.path.join(a.snapdir, d["path"]), encoding="utf-8", errors="replace").read()
            kind = a.kind if a.kind != "auto" else guess_kind(d["original"])
            board = re.sub(r"^https?://", "", d["original"]).split("?")[0].rstrip("/")
            q = d["original"].split("?", 1)[1] if "?" in d["original"] else ""
            if q and not is_detail(d["original"]) and re.search(r"(category|tag|type|role|occupation|dept)", q, re.I):
                board += "?" + q  # 分類で絞った一覧は別の置き場にする（混ぜると求人が大量に消えたように見える）
            if is_detail(d["original"]):
                # 個別の求人ページ。一覧ではないので timeline では「その時点で生きていた」証拠として扱う
                jid = board.rsplit("/", 1)[-1]
                rec = dict(timestamp=d["timestamp"], board=board.rsplit("/", 1)[0], source=d["source"],
                           kind="detail", stated_count=None, path=d["path"],
                           jobs=[{"id": jid, "title": detail_title(s)}])
                f.write(json.dumps(rec, ensure_ascii=False) + "\n")
                n += 1
                print(f"{d['timestamp'][:8]} detail     {board[:60]:60} {rec['jobs'][0]['title'][:40]}")
                continue
            jobs, stated = EXTRACTORS[kind](s)
            if not jobs and kind == "generic":
                routes = ex_routes(s)
                if routes:
                    # ページ一覧はサイトのどのページにも同じものが入っているので、サイト単位の1本の時系列にまとめる
                    jobs, kind = routes, "routes"
                    board = board.split("/", 1)[0] + "（サイトのページ一覧）"
            rec = dict(timestamp=d["timestamp"], board=board, source=d["source"], kind=kind,
                       stated_count=stated, path=d["path"],
                       jobs=[{"id": k, "title": v} for k, v in jobs.items()])
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            n += 1
            print(f"{d['timestamp'][:8]} {kind:10} {board[:60]:60} stated={stated} parsed={len(jobs)}")
    print(f"extract: {n} snapshots → {a.out}")


# ---------------------------------------------------------------- timeline
CAVEATS = """> **読み方の注意**
> - 初出・最終確認は「保存された時点」。掲載の開始・終了はその間のどこか（時点の間は観測していない）。
> - 求人の差分は「会社が変わった」より「その時期にどの席が空いていたか」を映す。同じ職名で技術が変わったら、移行と並行チームの両方を疑う。
> - 公開求人は社員で採りたい席に偏る。業務委託・派遣の席は出にくいので、公開求人の構成から組織全体の構成は推せない。
> - 公開求人が長く出ないことは、補充をやめたシグナルになりうる。0件の時点は、ページの作りの変化（別サービスへの移転）でないか確かめる。
> - Wayback には Common Crawl 由来の保存が混ざる（時刻が秒まで同じ）。同じ時点を独立の2本と数えない。
> - 個別ページの URL は使い回されることがある（閉じた求人の URL に別の求人が載る）。個別ページは見出しで同定する。
"""


def d8(ts: str) -> str:
    return f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"


def norm_title(t: str) -> str:
    # 全角・半角の揺れ（括弧・英数字・スラッシュ・空白）を畳んでから比べる
    t = unicodedata.normalize("NFKC", t.replace("\x00", ""))
    return re.sub(r"\s+", "", t).lower()


def cmd_timeline(a):
    snaps = [json.loads(l) for l in open(a.jobs)]
    byboard, details = defaultdict(list), defaultdict(list)
    for s in snaps:
        if s["kind"] == "detail":
            details[s["board"]].append(s)
        else:
            byboard[s["board"]].append(s)
    L = ["# 求人の時系列（jobtrail）", "", CAVEATS]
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
            if a.key == "id":
                ids = OrderedDict((j["id"], j["title"]) for j in s["jobs"])
            else:  # 職名で突き合わせる（ID の振り直しに強い。同じ職名の複数枠は1つに畳まれる）
                ids = OrderedDict((norm_title(j["title"]), j["title"]) for j in s["jobs"])
            for j in s["jobs"]:
                idsof[j["id"] if a.key == "id" else norm_title(j["title"])].add(j["id"])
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
        L += ["", f"職種ごと（{len(first)} 件、初出順。突き合わせは {'ID' if a.key == 'id' else '職名'}）", "",
              "| ID | 職名 | 初出 | 最終確認 | 時点数 |", "|---|---|---|---|---|"]
        for k in sorted(first, key=lambda k: (first[k], k)):
            shown = " → ".join(titles[k]) if len(titles[k]) > 1 else title[k]  # 同じ ID のまま改名された職は経過を出す
            L.append(f"| {', '.join(sorted(idsof[k]))} | {shown} | {d8(first[k])} | {d8(last[k])} | {n[k]} |")
        multi = [k for k in first if len(idsof[k]) > 1]
        if a.key != "id" and multi:
            L += ["", f"> 同じ職名が別の ID で出た職種が {len(multi)} 件ある。ID の振り直しか、同じ職の再掲（一度閉じて再募集）。"
                  "ID で突き合わせると「消えて新規」に見えるので、職名で突き合わせている。"]
        L.append("")
    if details:
        L += ["## 個別の求人ページの保存（一覧が無い時点の補い）", "",
              "一覧の保存が無い時期でも、個別ページが保存されていればその時点で掲載中だったと言える。", "",
              "| 置き場 | ID | 職名（ページの見出し） | 保存された時点 |", "|---|---|---|---|"]
        for board, ss in details.items():
            g = defaultdict(list)
            for s in ss:
                j = s["jobs"][0]
                g[(j["id"], j["title"])].append(d8(s["timestamp"]))
            for (jid, t), ts in sorted(g.items(), key=lambda kv: min(kv[1])):
                L.append(f"| {board} | {jid} | {t} | {', '.join(sorted(set(ts)))} |")
        L.append("")
    out = "\n".join(L)
    if a.out:
        open(a.out, "w").write(out)
        print(f"timeline → {a.out}")
    else:
        print(out)


# ---------------------------------------------------------------- studio
STUDIO_PUB = re.compile(r"storage\.googleapis\.com/studio-publish/projects/([A-Za-z0-9]+)/([A-Za-z0-9]+)/")
STUDIO_ROUTE = re.compile(r'"((?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_-]+)",\{"x":\d+,"y":\d+\},(?:\d+,)?(?:"page",)?"([0-9a-f-]{36})"')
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


def cmd_studio(a):
    idx = [json.loads(l) for l in open(os.path.join(a.snapdir, "fetched.jsonl"))]
    pubs = OrderedDict()  # (project, publish) -> {"ts": [...], "routes": {route: uuid}}
    for d in idx:
        if not d.get("ok"):
            continue
        s = open(os.path.join(a.snapdir, d["path"]), encoding="utf-8", errors="replace").read()
        m = STUDIO_PUB.search(s)
        if not m:
            continue
        e = pubs.setdefault(m.groups(), {"ts": set(), "routes": OrderedDict()})
        e["ts"].add(d["timestamp"])
        for route, uuid in STUDIO_ROUTE.findall(s):
            if re.search(a.match, route):
                e["routes"].setdefault(route, uuid)
    if not pubs:
        sys.exit("STUDIO の公開版を参照する保存版が無い（STUDIO 製のサイトではない）")
    os.makedirs(a.out, exist_ok=True)
    L = ["# STUDIO の公開版から取り戻した求人の本文", "",
         "> 保存版の HTML が参照する公開版（publish）ごとに、ページの JSON を取った。公開版は作り直すたびに新しい ID になり、"
         "古い公開版の JSON が残っていることがある。**本文はその公開版の時点のもの**で、参照した保存版の時点は下の表のとおり。", "",
         "| 公開版 | 参照した保存版の時点 | ページ | 結果 | 本文（先頭） |", "|---|---|---|---|---|"]
    with open(os.path.join(a.out, "studio.jsonl"), "w") as f:
        for (proj, pub), e in pubs.items():
            ts = sorted(e["ts"])
            for route, uuid in e["routes"].items():
                url = f"https://storage.googleapis.com/studio-publish/projects/{proj}/{pub}/page-views/{uuid}.json"
                code, body = http_get(url, tries=2)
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
                                        code=code, path=(name + ".txt") if lines else None,
                                        head=lines[:1]), ensure_ascii=False) + "\n")
                L.append(f"| {pub} | {d8(ts[0])}〜{d8(ts[-1])}（{len(ts)}） | {route} | {code} | "
                         f"{' / '.join(lines[:2])[:80] if lines else ''} |")
                print(f"{code} {pub} {route}")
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
    assert ex_lever(lv)[0] == {"abc": "Field Service"}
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
    print("selftest ok")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = p.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("discover"); s.add_argument("--slug", action="append"); s.add_argument("--domain", action="append")
    s.add_argument("--sleep", type=float, default=6); s.set_defaults(f=cmd_discover)
    s = sp.add_parser("captures"); s.add_argument("url"); s.add_argument("--prefix", action="store_true")
    s.add_argument("--source", choices=["wayback", "cc", "both"], default="wayback")
    s.add_argument("--cc-latest", type=int, default=12, help="Common Crawl の新しい順の索引を何個引くか")
    s.add_argument("--since"); s.add_argument("--all-status", action="store_true")
    s.add_argument("--keep-dupes", action="store_true"); s.add_argument("--sleep", type=float, default=4)
    s.add_argument("-o", "--out", required=True); s.set_defaults(f=cmd_captures)
    s = sp.add_parser("fetch"); s.add_argument("captures"); s.add_argument("-o", "--out", required=True)
    s.add_argument("--sleep", type=float, default=6); s.add_argument("--match", help="original に対する正規表現で絞る")
    s.add_argument("--source", choices=["wayback", "cc", "both"], default="both",
                   help="Wayback は混むと遅いので、Common Crawl を先に取ると早く読み始められる")
    s.set_defaults(f=cmd_fetch)
    s = sp.add_parser("live", help="いまのページを取って時点に足す"); s.add_argument("urls", nargs="+")
    s.add_argument("-o", "--out", required=True); s.set_defaults(f=cmd_live)
    s = sp.add_parser("extract"); s.add_argument("snapdir"); s.add_argument("-o", "--out", required=True)
    s.add_argument("--kind", choices=["auto", *EXTRACTORS], default="auto")
    s.add_argument("--match", help="この正規表現に合う URL の保存だけを読む（チーム紹介などを除く）")
    s.set_defaults(f=cmd_extract)
    s = sp.add_parser("timeline"); s.add_argument("jobs"); s.add_argument("-o", "--out")
    s.add_argument("--key", choices=["title", "id"], default="title",
                   help="職種の突き合わせ。既定は職名（採用管理サービスが ID を振り直すことがあるため）")
    s.set_defaults(f=cmd_timeline)
    s = sp.add_parser("urls"); s.add_argument("captures"); s.add_argument("-o", "--out"); s.set_defaults(f=cmd_urls)
    s = sp.add_parser("studio"); s.add_argument("snapdir"); s.add_argument("-o", "--out", required=True)
    s.add_argument("--match", default=r"^(careers?|jobs?|recruit|positions?)/", help="取るページの経路（正規表現）")
    s.add_argument("--sleep", type=float, default=0.5); s.set_defaults(f=cmd_studio)
    s = sp.add_parser("selftest"); s.set_defaults(f=lambda a: selftest())
    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
