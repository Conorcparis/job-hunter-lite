import html, json
from pathlib import Path

CSS = """
:root{--bg:#f5f0e6;--ink:#1c1a15;--mute:#6f685a;--rule:#d9d0bd;--card:#fbf8f1;--acc:#1f5c4a;--warn:#9a5b00}
:root:not([data-theme=light]){}
@media(prefers-color-scheme:dark){:root:not([data-theme=light]){--bg:#15130e;--ink:#ece6d8;--mute:#9b937f;--rule:#34301f;--card:#1c1a13;--acc:#6fc4a6;--warn:#e0a24a}}
*{box-sizing:border-box}html,body{height:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:17px/1.5 "Iowan Old Style","Palatino Linotype",Palatino,Georgia,serif;
 padding:env(safe-area-inset-top,0) 0 env(safe-area-inset-bottom,0)}
main{max-width:760px;margin:0 auto;padding:28px 18px 60px}
header{display:flex;justify-content:space-between;align-items:baseline;gap:12px;flex-wrap:wrap;border-bottom:2px solid var(--ink);padding-bottom:12px}
h1{font-size:1.5rem;margin:0;font-weight:700;letter-spacing:-.01em}
.meta{color:var(--mute);font-size:.9rem}
button,.open{font:600 .95rem system-ui,sans-serif;border-radius:6px;cursor:pointer;text-decoration:none}
#all{background:var(--acc);color:var(--bg);border:0;padding:9px 16px}
.job{display:grid;grid-template-columns:3.2rem 1fr;gap:4px 14px;padding:18px 0;border-bottom:1px solid var(--rule)}
.job.done{opacity:.45}
.score{font:700 1.7rem ui-monospace,Menlo,monospace;color:var(--acc);text-align:right;line-height:1.1}
.title{font-size:1.15rem;font-weight:700;line-height:1.3}
.title a{color:inherit;text-decoration-color:var(--rule);text-underline-offset:3px}
.sub{color:var(--mute);font-size:.9rem}
.reason{margin:6px 0 0}.gap{color:var(--mute);font-size:.92rem;margin-top:2px}
.flag{color:var(--warn);font-size:.85rem;margin-top:2px}
.actions{margin-top:10px;display:flex;gap:8px;flex-wrap:wrap;grid-column:2}
.open{background:var(--ink);color:var(--bg);padding:8px 16px}
.act{background:transparent;color:var(--ink);border:1px solid var(--rule);padding:7px 12px}
.act.on{border-color:var(--acc);color:var(--acc)}
.empty{padding:40px 0;color:var(--mute)}
"""
JS = """
const st=JSON.parse(localStorage.getItem('jobs_state')||'{}');
function paint(){document.querySelectorAll('.job').forEach(j=>{const s=st[j.dataset.id];
 j.classList.toggle('done',!!s);j.querySelectorAll('.act').forEach(b=>b.classList.toggle('on',b.dataset.s===s));});}
document.querySelectorAll('.act').forEach(b=>b.onclick=()=>{const id=b.closest('.job').dataset.id;
 st[id]=st[id]===b.dataset.s?null:b.dataset.s;localStorage.setItem('jobs_state',JSON.stringify(st));paint();
 fetch('/mark',{method:'POST',body:JSON.stringify({id,status:st[id]||'shown'})}).catch(()=>{});});
const all=document.getElementById('all');if(all)all.onclick=()=>document.querySelectorAll('a.open').forEach(a=>window.open(a.href,'_blank','noopener'));
paint();
"""

def _safe_url(u): return u if u and u.startswith(("http://", "https://")) else "#"

def render(jobs, date_str, spend):
    e, rows = html.escape, ""
    for j in jobs:
        flag = f'<div class="flag">{j["unverified"]} claim(s) not found in your CV, score reduced</div>' if j.get("unverified") else ""
        age = j.get("posted_at") or j.get("first_seen") or ""
        rows += f"""<article class="job" data-id="{e(j['id'])}">
<div class="score">{j['final']:.1f}</div>
<div><div class="title"><a href="{e(_safe_url(j['url']))}" target="_blank" rel="noopener">{e(j['title'])}</a></div>
<div class="sub">{e(j.get('company') or '')} · {e(j.get('location') or 'location n/a')} · {e(age)} · {e(j['source'].split(':')[0])}</div>
<p class="reason">{e(j.get('reason') or '')}</p>{f'<div class="gap">Gap: {e(j["gap"])}</div>' if j.get('gap') else ''}{flag}</div>
<div class="actions"><a class="open" href="{e(_safe_url(j['url']))}" target="_blank" rel="noopener">Open job</a>
<button class="act" data-s="applied">Applied</button><button class="act" data-s="skipped">Skip</button></div></article>"""
    body = rows or '<p class="empty">Nothing cleared the minimum score today. That is the filter working, not a bug.</p>'
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>Jobs {e(date_str)}</title><style>{CSS}</style></head><body><main>
<header><h1>{len(jobs)} jobs · {e(date_str)}</h1><span class="meta">spend today ${spend:.3f}</span>
{'<button id="all">Open all</button>' if jobs else ''}</header>{body}</main><script>{JS}</script></body></html>"""

def write(jobs, date_str, spend, out_dir="digests"):
    d = Path(out_dir); d.mkdir(exist_ok=True)
    page = render(jobs, date_str, spend)
    (d / f"digest_{date_str}.html").write_text(page, encoding="utf-8")
    (d / "latest.html").write_text(page, encoding="utf-8")
    return d / f"digest_{date_str}.html"
