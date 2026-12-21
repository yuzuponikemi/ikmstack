#!/usr/bin/env python3
"""Copy a built site to <out dir> with every <img src="images/..."> embedded as a data: URI.
An Artifact holds at most 512 files per version; a book with hundreds of figures (E091 Lee &
Seshia: 576) does not fit as separate files, but fits as one file per page.
Usage: python -I inline_images.py <site dir> <out dir>"""
import base64, mimetypes, os, re, sys
site, out = sys.argv[1], sys.argv[2]
os.makedirs(out, exist_ok=True)
for f in sorted(os.listdir(site)):
    if not f.endswith(".html"):
        continue
    s = open(os.path.join(site, f), encoding="utf-8").read()
    def rep(m):
        p = os.path.join(site, m.group(2))
        if not os.path.isfile(p):
            return m.group(0)
        mt = mimetypes.guess_type(p)[0] or "image/png"
        return f'{m.group(1)}data:{mt};base64,{base64.b64encode(open(p, "rb").read()).decode()}{m.group(3)}'
    s, n = re.subn(r'(src=")(images/[^"]+)(")', rep, s)
    open(os.path.join(out, f), "w", encoding="utf-8").write(s)
    print(f"{f}: {n} images, {len(s) // 1024} KB")
