"""Docs-style sidebar for the reading pages: the whole book's table of contents (parts, chapters,
and every chapter's h2/h3 headings), the current chapter expanded, scroll-spy highlighting of the
section being read, and a heading search box. Fixed on wide screens (1100px+); between 700 and 1100px the drawer (☰) opens beside the text and stays
open while you pick headings; below 700px it covers the text and closes on a pick.

render_html.py imports this (by file path, since it runs under python -I).
toc: list of {"type": "part", "title"} | {"type": "ch", "c", "href", "no", "title", "heads": [{"id","lv","t"}]}
"""
import html

CSS = r"""
.side{position:fixed;top:0;bottom:0;left:0;width:17.5rem;z-index:20;display:flex;flex-direction:column;
  background:var(--paper);border-right:1px solid var(--rule);font-family:var(--sans);font-size:.82rem;line-height:1.5;
  padding-top:env(safe-area-inset-top,0px);padding-left:env(safe-area-inset-left,0px);
  transform:translateX(-105%);transition:transform .2s ease}
.side-open .side{transform:none}
.scrim{display:none;position:fixed;inset:0;background:rgb(0 0 0/.35);z-index:15}
.side-open .scrim{display:block}
.side-h{display:flex;justify-content:space-between;align-items:center;gap:.5rem;padding:.8rem 1rem .3rem}
.side-h a{font-weight:700;color:var(--ink);text-decoration:none}
.side-x{font:inherit;font-size:1.1rem;line-height:1;background:none;border:0;color:var(--muted);cursor:pointer;padding:.3rem .5rem}
.side-q{margin:.3rem 1rem .5rem;padding:.45rem .6rem;border:1px solid var(--rule);border-radius:6px;background:var(--paper);
  color:var(--ink);font:inherit;font-size:16px;min-width:0}
@media (min-width:600px){.side-q{font-size:.82rem}}
.side-q:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.side-l{position:relative;overflow-y:auto;flex:1;padding:0 .6rem 3rem .8rem;overscroll-behavior:contain}
.side .pt{margin:1rem 0 .25rem .3rem;font-size:.72rem;font-weight:700;letter-spacing:.08em;color:var(--muted)}
.side summary{list-style:none;cursor:pointer;display:flex;gap:.25rem;align-items:baseline;padding:.28rem .3rem;border-radius:4px}
.side summary::-webkit-details-marker{display:none}
.side summary::before{content:"›";flex:none;width:.8rem;color:var(--muted);transition:transform .15s}
.side details[open]>summary::before{transform:rotate(90deg)}
.side summary a{flex:1;color:var(--ink);text-decoration:none}
.side .no{display:inline-block;min-width:1.5rem;color:var(--muted);font-variant-numeric:tabular-nums}
.side details.cur>summary a{font-weight:700;color:var(--accent)}
.side ul{list-style:none;margin:.1rem 0 .5rem .7rem;padding:0 0 0 .5rem;border-left:1px solid var(--rule)}
.side li{margin:0}
.side li a{display:block;padding:.2rem .5rem;border-radius:4px;color:var(--muted);text-decoration:none}
.side li.l3 a{padding-left:1.3rem;font-size:.95em}
.side summary:hover,.side li a:hover{background:var(--box)}
.side li a.on{color:var(--accent);background:var(--box);font-weight:700}
.side a:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.side .hide{display:none}
.side .none{padding:.5rem .3rem;color:var(--muted)}
.side-btn{font:inherit;cursor:pointer;background:none;border:1px solid var(--rule);border-radius:5px;color:var(--ink);padding:.1rem .55rem}
main h1,main h2,main h3,main h4{scroll-margin-top:3.6rem}
@media (min-width:700px) and (max-width:1099.98px){body.side-open{padding-left:17.5rem;--side:17.5rem}.side-open .scrim{display:none!important}}
@media (min-width:1100px){body{padding-left:17.5rem;--side:17.5rem}.side{transform:none;transition:none}.side-btn,.side-x,.scrim{display:none!important}}
@media (prefers-reduced-motion:reduce){.side{transition:none}}
"""

JS = r"""
(()=>{
const b=document.body, side=document.getElementById('side'), list=side.querySelector('.side-l');
// 700px and up: the opened drawer sits beside the text and stays open (also on the next page);
// below that it covers the text, so it closes when a heading is chosen.
const wide=()=>matchMedia('(min-width:700px)').matches;
const keep=v=>{try{v?sessionStorage.setItem('sideOpen','1'):sessionStorage.removeItem('sideOpen')}catch(e){}};
const open=()=>{b.classList.add('side-open');keep(1);side.querySelector('.side-q').focus({preventScroll:true})};
const close=()=>{b.classList.remove('side-open');keep(0)};
try{if(wide()&&sessionStorage.getItem('sideOpen'))b.classList.add('side-open')}catch(e){}
document.querySelector('.side-btn').addEventListener('click',open);
document.querySelectorAll('.scrim,.side-x').forEach(x=>x.addEventListener('click',close));
addEventListener('keydown',e=>{if(e.key==='Escape')close()});
side.addEventListener('click',e=>{if(e.target.closest('li a')&&!wide())close()});
const center=el=>{list.scrollTop=el.offsetTop-list.clientHeight/3};
const cur=side.querySelector('details.cur'); if(cur)list.scrollTop=cur.offsetTop-8;
// scroll spy over this chapter's headings
const links=new Map([...side.querySelectorAll('details.cur li a')].map(a=>[decodeURIComponent(a.hash.slice(1)),a]));
const hs=[...document.querySelectorAll('main h2[id],main h3[id]')].filter(h=>links.has(h.id));
let last=null, busy=false;
function spy(){busy=false;let h=null;for(const x of hs){if(x.getBoundingClientRect().top<130)h=x;else break}
  const a=h?links.get(h.id):null; if(a===last)return; if(last)last.classList.remove('on'); last=a;
  if(a){a.classList.add('on');const t=a.offsetTop;if(t<list.scrollTop+40||t>list.scrollTop+list.clientHeight-40)center(a)}}
addEventListener('scroll',()=>{if(!busy){busy=true;requestAnimationFrame(spy)}},{passive:true}); spy();
// heading search across the whole book
const q=side.querySelector('.side-q'), ds=[...side.querySelectorAll('details')], init=ds.map(d=>d.open);
const none=side.querySelector('.none');
q.addEventListener('input',()=>{const v=q.value.trim().toLowerCase(); let n=0; list.scrollTop=0;
  side.querySelectorAll('.pt').forEach(p=>p.classList.toggle('hide',!!v));
  ds.forEach((d,i)=>{const lis=[...d.querySelectorAll('li')];
    if(!v){d.classList.remove('hide');d.open=init[i];lis.forEach(li=>li.classList.remove('hide'));return}
    const t=d.querySelector('summary').textContent.toLowerCase().includes(v); let any=false;
    lis.forEach(li=>{const m=li.textContent.toLowerCase().includes(v);li.classList.toggle('hide',!m);any=any||m});
    d.classList.toggle('hide',!(t||any)); d.open=any; if(t||any)n++});
  none.classList.toggle('hide',!v||n>0)});
})();
"""


def build(toc, current, book_title="自分用和訳", home="index.html"):
    out = [f'<nav class="side" id="side" aria-label="本の目次"><div class="side-h"><a href="{home}">{html.escape(book_title)}</a>'
           '<button type="button" class="side-x" aria-label="目次を閉じる">×</button></div>'
           '<input class="side-q" type="search" placeholder="見出しを検索" aria-label="見出しを検索">'
           '<div class="side-l">']
    for e in toc:
        if e["type"] == "part":
            out.append(f'<div class="pt">{html.escape(e["title"])}</div>'); continue
        here = e["c"] == current
        base = "" if here else e["href"]
        no = f'<span class="no">{html.escape(e["no"])}</span>' if e.get("no") else ""
        if no and not e["no"].isdigit():   # a label such as "付録A" fills the column: add a gap
            no = no.replace('class="no"', 'class="no" style="margin-right:.5em"', 1)
        items = "".join(f'<li class="l{h["lv"]}"><a href="{base}#{h["id"]}">{html.escape(h["t"])}</a></li>' for h in e["heads"])
        out.append(f'<details{" open" if here else ""} class="{"cur" if here else ""}"><summary>'
                   f'<a href="{e["href"]}"{" aria-current=\"page\"" if here else ""}>{no}{html.escape(e["title"])}</a></summary>'
                   + (f"<ul>{items}</ul>" if items else "") + "</details>")
    out.append('<div class="none hide">見つかりません</div></div></nav><div class="scrim"></div>')
    return "".join(out)
