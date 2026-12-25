#!/usr/bin/env python3
"""Make SVG figures show the whole drawing. SVGs drawn for LaTeX (Inkscape, exported to PDF with "area = drawing")
often have a page smaller than the drawing and no viewBox, so a browser cuts their edges off.
Usage: python -X utf8 svg_fit.py <images dir> [--pdf <dir with the same figures as PDF>]
Needs playwright with Edge. For each SVG without a viewBox it sets viewBox/width/height to the box around the visible
elements (2% margin). With --pdf it prints the figures whose shape differs from the PDF's by over 12%: look at those."""
import argparse, os, re
from playwright.sync_api import sync_playwright

ap = argparse.ArgumentParser(); ap.add_argument("dir"); ap.add_argument("--pdf")
A = ap.parse_args()
JS = """()=>{const s=document.querySelector('svg'),m=s.getScreenCTM().inverse();let B=null;
 for(const e of s.querySelectorAll('path,rect,circle,ellipse,line,polyline,polygon,text,image,use')){
  if(e.closest('defs,marker,clipPath,mask,pattern,symbol'))continue;
  const c=getComputedStyle(e); if(c.display==='none'||c.visibility==='hidden'||+c.opacity===0)continue;
  const isT=e.tagName==='text'; if(isT&&!e.textContent.trim())continue;
  if(!isT&&c.fill==='none'&&c.stroke==='none')continue;
  let q; try{q=e.getBoundingClientRect()}catch(x){continue} if(!q.width&&!q.height)continue;
  const p=new DOMPoint(q.left,q.top).matrixTransform(m),r=new DOMPoint(q.right,q.bottom).matrixTransform(m);
  for(let k=e;k&&k!==s;k=k.parentNode)if(getComputedStyle(k).clipPath!=='none'){   // clipped art: its box is larger than what shows
   p.x=Math.max(p.x,0);p.y=Math.max(p.y,0);r.x=Math.min(r.x,s.width.baseVal.value);r.y=Math.min(r.y,s.height.baseVal.value);break}
  if(r.x<=p.x&&r.y<=p.y)continue;
  B=B?[Math.min(B[0],p.x),Math.min(B[1],p.y),Math.max(B[2],r.x),Math.max(B[3],r.y)]:[p.x,p.y,r.x,r.y]}
 return B&&[B[0],B[1],B[2]-B[0],B[3]-B[1],s.width.baseVal.value,s.height.baseVal.value]}"""
n = 0
with sync_playwright() as p:
    pg = p.chromium.launch(channel="msedge").new_page()
    for f in sorted(x for x in os.listdir(A.dir) if x.endswith(".svg")):
        path = os.path.join(A.dir, f); s = open(path, encoding="utf-8").read(); i = s.index("<svg")
        tag = re.match(r"<svg[^>]*>", s[i:]).group(0)
        if "viewBox" in tag: continue
        pg.set_content(s[i:].replace("<svg", '<svg overflow="visible"', 1)); b = pg.evaluate(JS)
        if not b: continue
        x, y, w, h, W, H = b; dw, dh = w, h
        if w < 1.4 * h: x -= (1.4 * h - w) / 2; w = 1.4 * h      # the page shows figures at full width: keep narrow ones low
        mg = .02 * w
        new = re.sub(r'\s(?:width|height)="[^"]*"', "", tag)
        new = new.replace("<svg", f'<svg viewBox="{x - mg:.1f} {y - mg:.1f} {w + 2 * mg:.1f} {h + 2 * mg:.1f}" width="{w + 2 * mg:.0f}" height="{h + 2 * mg:.0f}"', 1)
        open(path, "w", encoding="utf-8").write(s[:i] + new + s[i + len(tag):]); n += 1
        note = ""
        pdf = os.path.join(A.pdf or "", f[:-4] + ".pdf")
        if A.pdf and os.path.exists(pdf):
            import pymupdf
            r = pymupdf.open(pdf)[0].rect; d = (dw / dh) / (r.width / r.height)
            note = f"shape vs PDF {d:.2f}" + ("  <- LOOK" if abs(d - 1) > .12 else "")
        print(f"{f}: page {W:.0f}x{H:.0f} -> drawing {dw:.0f}x{dh:.0f} at ({x:.0f},{y:.0f}) {note}")
print(n, "fitted")
