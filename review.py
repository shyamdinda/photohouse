#!/usr/bin/env python3
"""
PhotoHouse review tool. You do NOT need to edit this file.

Review tab     new pictures wait in  pending\\<category>\\[<sub-category>\\]<phone|desktop>\\
               Approve -> moves to  originals\\...   Reject -> moves to  rejected\\
Published tab  pictures already on the website: star them (shown first on the home page),
               Rename them, or Remove them (they go to  removed\\  and can be put back by hand)
Upload tab     add pictures you made yourself (they wait in Review, or skip review)
Publish        runs build.py, then git add / commit / push. Nothing goes live before this.

Run:   python review.py
Needs: Python 3, Pillow (pip install pillow), Git (only for the Publish button)
"""
import io
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

from PIL import Image

from config import (BASE_DIR, IMAGE_EXTS, KEY_PATTERN, KINDS, load_categories, make_preview,
                    read_featured, slugify, write_featured)

# ----------------------------------------------------------------- settings
SITE_DIR = BASE_DIR
PORT = 8765
ORIGINALS = SITE_DIR / "originals"
PENDING = BASE_DIR / "pending"
REJECTED = BASE_DIR / "rejected"
REMOVED = BASE_DIR / "removed"
IGNORE_LINES = ["originals/", "pending/", "rejected/", "removed/", ".cache/", "bot_data/",
                "my_prompts.txt", "__pycache__/"]
MAX_UPLOAD = 80 * 1024 * 1024
CACHE_SECONDS = 20  # how long a folder scan is reused

state = {"waiting": 0, "publishing": False, "version": 0}
lock = threading.Lock()
scan_cache = {}


# ------------------------------------------------------------------ helpers
def bump():
    with lock:
        state["version"] += 1


def scan(base):
    """Every image under base/<category>/[<sub-category>/]<phone|desktop>/ as a list of dicts."""
    items = []
    if not base.is_dir():
        return items
    for cdir in sorted(base.iterdir()):
        if not cdir.is_dir() or not KEY_PATTERN.match(cdir.name):
            continue
        places = []
        for child in sorted(cdir.iterdir()):
            if not child.is_dir():
                continue
            if child.name in KINDS:
                places.append((None, child.name, child))
            elif KEY_PATTERN.match(child.name):
                for kind in KINDS:
                    if (child / kind).is_dir():
                        places.append((child.name, kind, child / kind))
        for sub, kind, folder in places:
            parts = [cdir.name] + ([sub] if sub else []) + [kind]
            with os.scandir(folder) as entries:
                for entry in entries:
                    if not entry.is_file() or os.path.splitext(entry.name)[1].lower() not in IMAGE_EXTS:
                        continue
                    items.append({
                        "id": "/".join(parts + [entry.name]),
                        "group": " / ".join(parts),
                        "cat": cdir.name, "sub": sub, "kind": kind, "name": entry.name,
                        "mtime": entry.stat().st_mtime,
                    })
    return items


def get_items(which, force=False):
    base = PENDING if which == "review" else ORIGINALS
    with lock:
        version = state["version"]
    cached = scan_cache.get(which)
    if not force and cached and cached[1] == version and time.time() - cached[0] < CACHE_SECONDS:
        return cached[2]
    items = scan(base)
    scan_cache[which] = (time.time(), version, items)
    return items


def query_items(which, params):
    cat = params.get("cat", "")
    sub = params.get("sub", "")
    kind = params.get("kind", "")
    text = params.get("q", "").strip().lower()
    out = []
    for item in get_items(which, force=params.get("refresh") == "1"):
        if cat and item["cat"] != cat:
            continue
        if sub == "_root" and item["sub"]:
            continue
        if sub and sub != "_root" and item["sub"] != sub:
            continue
        if kind and item["kind"] != kind:
            continue
        if text and text not in item["name"].lower() and text not in item["group"].lower():
            continue
        out.append(item)
    out.sort(key=lambda i: i["mtime"], reverse=params.get("sort") != "old")
    return out


def resolve_in(base, item_id):
    """Turn an id like nature/mountains/phone/x.png into a safe path inside `base`."""
    parts = item_id.split("/")
    if len(parts) not in (3, 4):
        return None
    *folders, kind, name = parts
    if kind not in KINDS or name in ("", ".", "..") or "\\" in name:
        return None
    if not all(KEY_PATTERN.match(f) for f in folders):
        return None
    path = base.joinpath(*folders, kind, name)
    return path if path.is_file() else None


def folder_parts(item_id):
    return item_id.split("/")[:-1]


def unique_path(folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / name
    n = 2
    while dest.exists():
        dest = folder / f"{Path(name).stem}-{n}{Path(name).suffix}"
        n += 1
    return dest


def pub_preview(path):
    """Use the small web thumbnail of a published image when it exists."""
    relative = path.parent.relative_to(ORIGINALS)
    thumb = SITE_DIR / "public" / "img" / relative / f"{slugify(path.stem)}-thumb.webp"
    if thumb.is_file():
        return thumb.read_bytes(), "image/webp"
    return make_preview(path), "image/jpeg"


# ------------------------------------------------------------------ actions
def approve(item_id):
    path = resolve_in(PENDING, item_id)
    if not path:
        return False, "Image not found"
    dest = unique_path(ORIGINALS.joinpath(*folder_parts(item_id)), path.name)
    shutil.move(str(path), str(dest))
    with lock:
        state["waiting"] += 1
    bump()
    return True, "approved"


def reject(item_id):
    path = resolve_in(PENDING, item_id)
    if not path:
        return False, "Image not found"
    dest = unique_path(REJECTED.joinpath(*folder_parts(item_id)), path.name)
    shutil.move(str(path), str(dest))
    bump()
    return True, "rejected"


def remove_published(item_id):
    path = resolve_in(ORIGINALS, item_id)
    if not path:
        return False, "Image not found"
    dest = unique_path(REMOVED.joinpath(*folder_parts(item_id)), path.name)
    shutil.move(str(path), str(dest))
    featured = read_featured()
    if item_id in featured:
        featured.discard(item_id)
        write_featured(featured)
    with lock:
        state["waiting"] += 1
    bump()
    return True, "removed"


def rename_published(item_id, new_name):
    path = resolve_in(ORIGINALS, item_id)
    if not path:
        return False, "Image not found"
    new_stem = slugify(os.path.splitext(new_name.strip())[0])
    if not new_stem:
        return False, "Please type a name using letters or numbers."
    dest = path.with_name(new_stem + path.suffix.lower())
    if dest.exists() and dest != path:
        return False, "Another image already has that name."
    if dest != path:
        path.rename(dest)
        featured = read_featured()
        if item_id in featured:
            featured.discard(item_id)
            featured.add("/".join(folder_parts(item_id) + [dest.name]))
            write_featured(featured)
        with lock:
            state["waiting"] += 1
        bump()
    return True, dest.name


def feature(item_id, on):
    if not resolve_in(ORIGINALS, item_id):
        return False, "Image not found"
    featured = read_featured()
    if on:
        featured.add(item_id)
    else:
        featured.discard(item_id)
    write_featured(featured)
    with lock:
        state["waiting"] += 1
    return True, "starred" if on else "unstarred"


def bulk(action, ids):
    functions = {"approve": approve, "reject": reject, "remove": remove_published}
    func = functions.get(action)
    if not func:
        return False, "Unknown action"
    done, errors = 0, []
    for item_id in ids[:1000]:
        ok, message = func(str(item_id))
        if ok:
            done += 1
        else:
            errors.append(f"{item_id}: {message}")
    return True, {"done": done, "errors": errors[:10]}


def upload(query, body, filename):
    """Save a picture you made yourself. Returns (ok, info)."""
    categories = load_categories()
    cat = query.get("cat", "")
    sub = query.get("sub", "")
    kind = query.get("kind", "auto")
    direct = query.get("direct") == "1"
    if cat not in categories or categories[cat].status == "off":
        return False, "Please choose a category that is not OFF."
    if sub and (sub not in categories[cat].subs or categories[cat].subs[sub].status == "off"):
        return False, "Please choose a valid sub-category."
    if len(body) > MAX_UPLOAD:
        return False, "File is too big (80 MB limit)."
    try:
        with Image.open(io.BytesIO(body)) as test:
            test.verify()
        with Image.open(io.BytesIO(body)) as im:
            width, height = im.size
            fmt = (im.format or "").upper()
    except Exception:
        return False, "This file is not a readable picture."
    ext = {"PNG": ".png", "JPEG": ".jpg", "WEBP": ".webp"}.get(fmt)
    if not ext:
        return False, "Only PNG, JPG and WEBP pictures are accepted."
    if kind not in KINDS:
        kind = "phone" if height > width else "desktop"
    stem = slugify(query.get("name", "")) or slugify(Path(filename).stem) or "image"
    base = ORIGINALS if direct else PENDING
    folder = base / cat / sub / kind if sub else base / cat / kind
    dest = unique_path(folder, stem + ext)
    dest.write_bytes(body)
    warnings = []
    ratio = width / height
    if kind == "phone":
        if min(width, height) < 1080:
            warnings.append(f"low resolution for a phone wallpaper ({width}x{height}); 1080 wide or more is better")
        if not 0.5 <= ratio <= 0.62:
            warnings.append("not close to the 9:16 phone shape")
    else:
        if max(width, height) < 1920:
            warnings.append(f"low resolution for a desktop wallpaper ({width}x{height}); 1920 wide or more is better")
        if not 1.65 <= ratio <= 1.9:
            warnings.append("not close to the 16:9 desktop shape")
    if not direct:
        try:
            make_preview(dest)
        except Exception:
            pass
    else:
        with lock:
            state["waiting"] += 1
    bump()
    where = "/".join([cat] + ([sub] if sub else []) + [kind])
    return True, {"saved": f"{where}/{dest.name}", "kind": kind, "direct": direct, "warnings": warnings}


def meta():
    categories = load_categories()
    rows = []
    for key, node in categories.items():
        rows.append({"key": key, "name": node.name, "status": node.status,
                     "subs": [{"key": k, "name": s.name, "status": s.status} for k, s in node.subs.items()]})
    with lock:
        waiting = state["waiting"]
    return {"categories": rows, "waiting": waiting,
            "review_total": len(get_items("review")), "published_total": len(get_items("pub"))}


def ensure_gitignore():
    """Keep big working folders out of GitHub."""
    path = BASE_DIR / ".gitignore"
    have = path.read_text(encoding="utf-8").splitlines() if path.exists() else []
    missing = [line for line in IGNORE_LINES if line not in have]
    if missing:
        with open(path, "a", encoding="utf-8") as f:
            if have and have[-1] != "":
                f.write("\n")
            f.write("\n".join(missing) + "\n")


def run(cmd, log):
    log.append("> " + " ".join(cmd))
    try:
        r = subprocess.run(cmd, cwd=SITE_DIR, capture_output=True, text=True, timeout=3600)
    except FileNotFoundError:
        log.append("Program not found: " + cmd[0])
        return None
    except subprocess.TimeoutExpired:
        log.append("Timed out.")
        return None
    out = (r.stdout + r.stderr).strip()
    if out:
        log.append(out)
    return r.returncode


def publish():
    log = []
    with lock:
        if state["publishing"]:
            return False, "Already publishing."
        state["publishing"] = True
    try:
        if not (SITE_DIR / "build.py").is_file():
            return False, f"build.py not found in {SITE_DIR}"
        if shutil.which("git") is None:
            return False, "Git is not installed (or not in PATH). Install Git for Windows, then try again."
        if run([sys.executable, "build.py"], log) != 0:
            return False, "\n".join(log) + "\n\nBuild failed. Nothing was published."
        if run(["git", "add", "-A"], log) != 0:
            return False, "\n".join(log)
        stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
        code = run(["git", "commit", "-m", f"new wallpapers {stamp}"], log)
        if code not in (0, 1):  # 1 = nothing to commit
            return False, "\n".join(log)
        if run(["git", "push"], log) != 0:
            return False, "\n".join(log) + "\n\nPush failed."
        with lock:
            state["waiting"] = 0
        return True, "\n".join(log) + "\n\nPublished. The site updates in a minute or two."
    finally:
        with lock:
            state["publishing"] = False


# --------------------------------------------------------------------- page
PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PhotoHouse review</title>
<style>
body{margin:0;background:#10151f;color:#e9edf4;font:16px/1.5 system-ui,Segoe UI,sans-serif}
header{position:sticky;top:0;background:#171e2b;border-bottom:1px solid #273044;z-index:5}
.bar{display:flex;gap:10px;align-items:center;flex-wrap:wrap;padding:10px 20px}
h1{font-size:1.1rem;margin:0 10px 0 0}
button,select,input[type=text]{font:inherit;border:0;border-radius:6px;padding:8px 14px}
button{cursor:pointer;font-weight:600}
button:disabled{opacity:.5;cursor:default}
select,input[type=text]{background:#232c3d;color:#e9edf4}
.ok{background:#5fb98b;color:#06210f}.no{background:#d9605a;color:#2a0a08}.pub{background:#8fc9c2;color:#0c1a18}
.tab{background:#232c3d;color:#e9edf4}.tab.on{background:#e9edf4;color:#10151f}.edit{background:#e0b85c;color:#2a1d00}
.star{background:#232c3d;color:#e0b85c}.star.on{background:#e0b85c;color:#2a1d00}
.muted{color:#93a0b5;font-size:.9rem}.warn{color:#e0b85c}
main{padding:16px 20px}
.grid{display:flex;flex-wrap:wrap;gap:14px}
.card{background:#171e2b;border-radius:8px;padding:10px;width:200px;position:relative}
.card.desktop{width:330px}
.card.sel{outline:2px solid #8fc9c2}
.card img{width:100%;border-radius:6px;display:block;cursor:zoom-in;background:#0b0f16;min-height:80px}
.card p{margin:6px 0 2px;font-size:.85rem;word-break:break-all}
.card .grp{color:#93a0b5;font-size:.75rem;margin:0 0 6px}
.card input[type=checkbox]{position:absolute;top:16px;left:16px;width:20px;height:20px}
.row{display:flex;gap:6px}.row button{flex:1;padding:7px 6px;font-size:.85rem}
pre{background:#0b0f16;padding:12px;border-radius:6px;white-space:pre-wrap;max-height:260px;overflow:auto;display:none}
#zoom{position:fixed;inset:0;background:#05080d;display:none;flex-direction:column;z-index:20}
#zbar{display:flex;gap:8px;align-items:center;flex-wrap:wrap;padding:8px 14px;background:#171e2b;border-bottom:1px solid #273044}
#zbar button{padding:7px 12px}
#zinfo{color:#93a0b5;font-size:.9rem;margin-right:auto;padding-left:6px}
#zstage{position:relative;flex:1;overflow:hidden;cursor:grab;touch-action:none}
#zstage.drag{cursor:grabbing}
#zimg{position:absolute;left:0;top:0;transform-origin:0 0;max-width:none;user-select:none;-webkit-user-drag:none;image-rendering:auto}
#zload{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);color:#93a0b5}
#zhelp{color:#6f7c92;font-size:.8rem;padding:4px 14px 8px;background:#0b0f16}
.panel{background:#171e2b;border-radius:8px;padding:18px;max-width:640px}
.panel label{display:block;margin:12px 0 4px;color:#93a0b5}
.drop{border:2px dashed #3a465e;border-radius:8px;padding:28px;text-align:center;margin:14px 0;color:#93a0b5}
.drop.over{border-color:#8fc9c2;color:#e9edf4}
ul.results{list-style:none;padding:0;margin:14px 0}ul.results li{margin:4px 0}
</style></head><body>
<header>
<div class="bar">
<h1>PhotoHouse</h1>
<button class="tab on" id="tabReview">Review</button>
<button class="tab" id="tabPub">Published</button>
<button class="tab" id="tabUpload">Upload</button>
<span class="warn" id="waiting"></span>
<button class="pub" id="pubbtn" style="margin-left:auto">Publish changes</button>
</div>
<div class="bar" id="filters"></div>
</header>
<main>
<pre id="log"></pre>
<div id="content"></div>
</main>
<div id="zoom">
<div id="zbar">
<span id="zinfo"></span>
<button class="tab" id="zprev" title="Previous (left arrow)">&lsaquo; Prev</button>
<button class="tab" id="znext" title="Next (right arrow)">Next &rsaquo;</button>
<button class="tab" id="zout" title="Zoom out (-)">&minus;</button>
<button class="tab" id="zfit" title="Fit to screen (0)">Fit</button>
<button class="tab" id="z100" title="Actual pixels (1)">100%</button>
<button class="tab" id="zin" title="Zoom in (+)">+</button>
<span id="zactions"></span>
<button class="tab" id="zclose" title="Close (Esc)">Close &times;</button>
</div>
<div id="zstage"><img id="zimg" alt=""><span id="zload"></span></div>
<div id="zhelp">Scroll to zoom, drag to move, double-click to switch between Fit and 100%. Keys: left and right arrows, + and -, 0 = fit, 1 = 100%, A = approve, R = reject, Esc = close.</div>
</div>
<script>
const $=s=>document.querySelector(s);
const st={tab:'review',cat:'',sub:'',kind:'',q:'',sort:'new',page:1,per:60,meta:null,list:{items:[],total:0,pages:1,page:1},sel:new Set()};
function h(tag,attrs,...kids){
  const e=document.createElement(tag);
  for(const k in (attrs||{})){
    if(k==='class')e.className=attrs[k];
    else if(k.startsWith('on'))e[k]=attrs[k];
    else if(k==='value')e.value=attrs[k];
    else if(k==='checked')e.checked=attrs[k];
    else if(k==='disabled')e.disabled=attrs[k];
    else e.setAttribute(k,attrs[k]);
  }
  kids.flat().forEach(c=>{if(c!==null&&c!==undefined&&c!==false)e.append(c.nodeType?c:document.createTextNode(String(c)));});
  return e;
}
async function api(url,opts){const r=await fetch(url,opts);return await r.json();}
async function post(url,body){return await api(url,{method:'POST',body:JSON.stringify(body||{})});}
function opt(value,text,selected){const o=h('option',{value:value},text);if(selected)o.selected=true;return o;}

async function loadMeta(){st.meta=await api('/api/meta');renderTop();}
async function loadList(){
  if(st.tab==='upload'){renderUpload();return;}
  const p=new URLSearchParams({tab:st.tab,cat:st.cat,sub:st.sub,kind:st.kind,q:st.q,sort:st.sort,page:st.page,per:st.per});
  st.list=await api('/api/items?'+p);
  st.page=st.list.page;
  st.sel.clear();
  renderList();
}
async function refresh(){await loadMeta();await loadList();}

function renderTop(){
  const m=st.meta;
  $('#tabReview').textContent='Review ('+m.review_total+')';
  $('#tabPub').textContent='Published ('+m.published_total+')';
  $('#tabReview').className='tab'+(st.tab==='review'?' on':'');
  $('#tabPub').className='tab'+(st.tab==='pub'?' on':'');
  $('#tabUpload').className='tab'+(st.tab==='upload'?' on':'');
  $('#waiting').textContent=m.waiting?m.waiting+' change(s) not published yet':'';
  renderFilters();
}
function renderFilters(){
  const box=$('#filters'); box.innerHTML='';
  if(st.tab==='upload'||!st.meta)return;
  const cats=st.meta.categories;
  const catSel=h('select',{onchange:e=>{st.cat=e.target.value;st.sub='';st.page=1;loadList();renderFilters();}},
    opt('','All categories',st.cat===''),
    cats.map(c=>opt(c.key,c.name+(c.status!=='on'?' ('+c.status.toUpperCase()+')':''),st.cat===c.key)));
  const cur=cats.find(c=>c.key===st.cat);
  const subSel=h('select',{onchange:e=>{st.sub=e.target.value;st.page=1;loadList();},disabled:!cur||!cur.subs.length},
    opt('','All sub-categories',st.sub===''),
    opt('_root','(main category only)',st.sub==='_root'),
    (cur?cur.subs:[]).map(s=>opt(s.key,s.name,st.sub===s.key)));
  const kindSel=h('select',{onchange:e=>{st.kind=e.target.value;st.page=1;loadList();}},
    opt('','Phone and desktop',st.kind===''),opt('phone','Phone only',st.kind==='phone'),opt('desktop','Desktop only',st.kind==='desktop'));
  let timer=null;
  const search=h('input',{type:'text',placeholder:'Search name...',value:st.q,oninput:e=>{
    clearTimeout(timer);const v=e.target.value;timer=setTimeout(()=>{st.q=v;st.page=1;loadList();},350);}});
  const sortSel=h('select',{onchange:e=>{st.sort=e.target.value;st.page=1;loadList();}},
    opt('new','Newest first',st.sort==='new'),opt('old','Oldest first',st.sort==='old'));
  const perSel=h('select',{onchange:e=>{st.per=parseInt(e.target.value,10);st.page=1;loadList();}},
    [30,60,120].map(n=>opt(String(n),n+' per page',st.per===n)));
  box.append(catSel,subSel,kindSel,search,sortSel,perSel);
}
function pager(){
  const L=st.list;
  return h('div',{class:'bar',style:'padding:6px 0'},
    h('button',{class:'tab',disabled:L.page<=1,onclick:()=>{st.page=L.page-1;loadList();window.scrollTo(0,0);}},'\\u2039 Prev'),
    h('span',{class:'muted'},'Page '+L.page+' of '+L.pages+'  ('+L.total+' pictures)'),
    h('button',{class:'tab',disabled:L.page>=L.pages,onclick:()=>{st.page=L.page+1;loadList();window.scrollTo(0,0);}},'Next \\u203a'));
}
function bulkBar(){
  const ids=[...st.sel];
  const all=h('input',{type:'checkbox',checked:ids.length>0&&ids.length===st.list.items.length,
    onchange:e=>{st.sel.clear();if(e.target.checked)st.list.items.forEach(i=>st.sel.add(i.id));renderList();}});
  const buttons=st.tab==='review'
    ?[h('button',{class:'ok',disabled:!ids.length,onclick:()=>bulkRun('approve')},'Approve selected ('+ids.length+')'),
      h('button',{class:'no',disabled:!ids.length,onclick:()=>bulkRun('reject')},'Reject selected ('+ids.length+')')]
    :[h('button',{class:'no',disabled:!ids.length,onclick:()=>bulkRun('remove')},'Remove selected ('+ids.length+')')];
  return h('div',{class:'bar',style:'padding:6px 0'},h('label',{class:'muted'},all,' Select all on this page'),buttons);
}
function card(i){
  const src='/preview?'+(st.tab==='pub'?'src=pub&':'')+'id='+encodeURIComponent(i.id);
  const box=h('input',{type:'checkbox',checked:st.sel.has(i.id),onchange:e=>{
    if(e.target.checked)st.sel.add(i.id);else st.sel.delete(i.id);renderList(true);}});
  const img=h('img',{loading:'lazy',src:src,alt:i.name});
  img.onclick=()=>openViewer(i.id);
  const row=h('div',{class:'row'});
  if(st.tab==='review'){
    row.append(h('button',{class:'ok',onclick:()=>one('approve',i)},'Approve'),h('button',{class:'no',onclick:()=>one('reject',i)},'Reject'));
  } else {
    row.append(h('button',{class:'star'+(i.featured?' on':''),title:'Show first on the home page',onclick:()=>star(i)},i.featured?'\\u2605':'\\u2606'),
      h('button',{class:'edit',onclick:()=>rename(i)},'Rename'),h('button',{class:'no',onclick:()=>removeOne(i)},'Remove'));
  }
  return h('div',{class:'card '+i.kind+(st.sel.has(i.id)?' sel':'')},box,img,h('p',{},i.name),h('p',{class:'grp'},i.group),row);
}
function renderList(keepScroll){
  const y=window.scrollY;
  const root=$('#content'); root.innerHTML='';
  if(!st.list.items.length){
    root.append(h('p',{class:'muted'},st.tab==='review'?'No pictures waiting here. New pictures appear when they are made or uploaded.':'No published pictures match.'));
    return;
  }
  root.append(pager(),bulkBar(),h('div',{class:'grid'},st.list.items.map(card)),pager());
  if(keepScroll)window.scrollTo(0,y);
}
async function one(kind,i){
  const res=await post('/api/'+kind,{id:i.id});
  if(!res.ok)alert(res.message);
  refresh();
}
async function bulkRun(action){
  const ids=[...st.sel];
  if(!ids.length)return;
  if(action==='remove'&&!confirm('Remove '+ids.length+' pictures from the website?'))return;
  const res=await post('/api/bulk',{action:action,ids:ids});
  if(res.ok&&res.message.errors.length)alert(res.message.errors.join('\\n'));
  refresh();
}
async function star(i){const res=await post('/api/feature',{id:i.id,on:!i.featured});if(!res.ok)alert(res.message);refresh();}
async function rename(i){
  const stem=i.name.replace(/\\.[^.]+$/,'');
  const nn=prompt('New name (English letters, numbers and hyphens). The title and link of the page change too.',stem);
  if(!nn||nn===stem)return;
  const res=await post('/api/rename',{id:i.id,new_name:nn});
  if(!res.ok)alert(res.message);
  refresh();
}
async function removeOne(i){
  if(!confirm('Remove "'+i.name+'" from the website?\\nThe file moves to the removed folder. The site changes after you press Publish changes.'))return;
  const res=await post('/api/remove',{id:i.id});
  if(!res.ok)alert(res.message);
  refresh();
}

/* ---------------- upload tab ---------------- */
function renderUpload(){
  const root=$('#content'); root.innerHTML='';
  const cats=st.meta.categories.filter(c=>c.status!=='off');
  let files=[];
  const catSel=h('select',{onchange:()=>fillSubs()},cats.map(c=>opt(c.key,c.name+(c.status==='pause'?' (PAUSED)':''),false)));
  const subSel=h('select',{});
  const kindSel=h('select',{},opt('auto','Detect automatically (tall = phone, wide = desktop)',true),opt('phone','Phone (tall)',false),opt('desktop','Desktop (wide)',false));
  const nameIn=h('input',{type:'text',placeholder:'Optional name for a single picture, like misty-lake-dawn'});
  const direct=h('input',{type:'checkbox'});
  const list=h('ul',{class:'results'});
  const info=h('p',{class:'muted'},'No pictures chosen.');
  const picker=h('input',{type:'file',multiple:'multiple',accept:'image/png,image/jpeg,image/webp',style:'display:none',onchange:e=>choose(e.target.files)});
  function fillSubs(){
    const c=cats.find(x=>x.key===catSel.value);
    subSel.innerHTML='';subSel.append(opt('','(main category)',true));
    (c?c.subs.filter(s=>s.status!=='off'):[]).forEach(s=>subSel.append(opt(s.key,s.name,false)));
  }
  function choose(fl){files=[...fl];info.textContent=files.length?files.length+' picture(s) chosen.':'No pictures chosen.';}
  const drop=h('div',{class:'drop',onclick:()=>picker.click()},'Drop pictures here, or click to choose files');
  drop.ondragover=e=>{e.preventDefault();drop.classList.add('over');};
  drop.ondragleave=()=>drop.classList.remove('over');
  drop.ondrop=e=>{e.preventDefault();drop.classList.remove('over');choose(e.dataTransfer.files);};
  const go=h('button',{class:'ok',onclick:async()=>{
    if(!files.length){alert('Choose pictures first.');return;}
    go.disabled=true;list.innerHTML='';
    for(const f of files){
      const q=new URLSearchParams({cat:catSel.value,sub:subSel.value,kind:kindSel.value,direct:direct.checked?'1':'0',name:files.length===1?nameIn.value:''});
      const li=h('li',{},f.name+' ...');list.append(li);
      try{
        const res=await api('/api/upload?'+q,{method:'POST',headers:{'X-Filename':encodeURIComponent(f.name)},body:f});
        if(res.ok){li.textContent='\\u2713 '+f.name+' -> '+res.message.saved+(res.message.direct?' (publish-ready)':' (waiting in Review)');
          res.message.warnings.forEach(w=>li.append(h('div',{class:'warn'},'Warning: '+w)));}
        else li.textContent='\\u2717 '+f.name+': '+res.message;
      }catch(err){li.textContent='\\u2717 '+f.name+': upload failed';}
    }
    go.disabled=false;files=[];info.textContent='Done.';loadMeta();
  }},'Upload');
  root.append(h('div',{class:'panel'},
    h('h2',{style:'margin-top:0'},'Upload your own pictures'),
    h('label',{},'Category'),catSel,h('label',{},'Sub-category'),subSel,h('label',{},'Shape'),kindSel,
    h('label',{},'Name'),nameIn,
    h('label',{},direct,' Skip review and add straight to the site (picture is already checked)'),
    drop,picker,info,go,list));
  fillSubs();
}

/* ---------------- tabs, publish, zoom ---------------- */
function setTab(t){st.tab=t;st.page=1;st.cat='';st.sub='';st.kind='';st.q='';st.sel.clear();renderTop();loadList();}
$('#tabReview').onclick=()=>setTab('review');
$('#tabPub').onclick=()=>setTab('pub');
$('#tabUpload').onclick=()=>setTab('upload');
$('#pubbtn').onclick=async()=>{
  const b=$('#pubbtn'); b.disabled=true; b.textContent='Publishing...';
  const log=$('#log'); log.style.display='block'; log.textContent='Working, please wait...';
  const res=await post('/api/publish',{});
  log.textContent=res.message; b.disabled=false; b.textContent='Publish changes';
  loadMeta();
};
/* ---------------- full-size viewer with zoom ---------------- */
const V={open:false,id:null,s:1,x:0,y:0,w:0,h:0,drag:null};
function vItems(){return st.list.items;}
function vIndex(){return vItems().findIndex(i=>i.id===V.id);}
function fullUrl(id){return '/full?'+(st.tab==='pub'?'src=pub&':'')+'id='+encodeURIComponent(id);}
function applyView(){
  const img=$('#zimg');
  img.style.transform='translate('+V.x+'px,'+V.y+'px) scale('+V.s+')';
  $('#zinfo').textContent=(V.w?V.w+' x '+V.h+' px   ':'')+Math.round(V.s*100)+'%   '+(vIndex()+1)+' of '+vItems().length+'   '+(V.id||'');
}
function fitView(){
  const st_=$('#zstage'); const sw=st_.clientWidth, sh=st_.clientHeight;
  if(!V.w)return;
  V.s=Math.min(sw/V.w,sh/V.h);
  V.x=(sw-V.w*V.s)/2; V.y=(sh-V.h*V.s)/2;
  applyView();
}
function zoomAt(factor,cx,cy){
  const st_=$('#zstage'); if(cx===undefined){cx=st_.clientWidth/2;cy=st_.clientHeight/2;}
  const ns=Math.min(12,Math.max(0.02,V.s*factor)); const k=ns/V.s;
  V.x=cx-(cx-V.x)*k; V.y=cy-(cy-V.y)*k; V.s=ns; applyView();
}
function actualSize(cx,cy){
  const st_=$('#zstage'); if(cx===undefined){cx=st_.clientWidth/2;cy=st_.clientHeight/2;}
  const k=1/V.s; V.x=cx-(cx-V.x)*k; V.y=cy-(cy-V.y)*k; V.s=1; applyView();
}
function showViewerItem(){
  const items=vItems(); const it=items.find(i=>i.id===V.id); if(!it){closeViewer();return;}
  V.w=0;V.h=0;
  const img=$('#zimg'); img.style.visibility='hidden'; $('#zload').textContent='Loading full size...';
  img.onload=()=>{V.w=img.naturalWidth;V.h=img.naturalHeight;$('#zload').textContent='';img.style.visibility='visible';fitView();};
  img.onerror=()=>{$('#zload').textContent='Could not load this picture.';};
  img.src=fullUrl(it.id);
  const box=$('#zactions'); box.innerHTML='';
  if(st.tab==='review'){
    box.append(h('button',{class:'ok',onclick:()=>viewerAct('approve')},'Approve (A)'),h('button',{class:'no',onclick:()=>viewerAct('reject')},'Reject (R)'));
  } else {
    box.append(h('button',{class:'star'+(it.featured?' on':''),onclick:()=>viewerStar()},it.featured?'\u2605 Starred':'\u2606 Star'));
  }
  applyView();
}
function openViewer(id){V.open=true;V.id=id;$('#zoom').style.display='flex';showViewerItem();}
function closeViewer(){V.open=false;$('#zoom').style.display='none';$('#zimg').removeAttribute('src');}
function step(delta){
  const items=vItems(); const n=vIndex()+delta;
  if(n>=0&&n<items.length){V.id=items[n].id;showViewerItem();}
}
async function viewerAct(kind){
  const items=vItems(); const idx=vIndex(); if(idx<0)return;
  const it=items[idx];
  const res=await post('/api/'+kind,{id:it.id});
  if(!res.ok){alert(res.message);return;}
  items.splice(idx,1);
  st.list.total=Math.max(0,st.list.total-1);
  if(!items.length){closeViewer();refresh();return;}
  V.id=items[Math.min(idx,items.length-1)].id;
  renderList(true); showViewerItem(); loadMeta();
}
async function viewerStar(){
  const it=vItems()[vIndex()]; if(!it)return;
  const res=await post('/api/feature',{id:it.id,on:!it.featured});
  if(!res.ok){alert(res.message);return;}
  it.featured=!it.featured; renderList(true); showViewerItem(); loadMeta();
}
const stage=$('#zstage');
stage.addEventListener('wheel',e=>{e.preventDefault();const r=stage.getBoundingClientRect();zoomAt(e.deltaY<0?1.2:1/1.2,e.clientX-r.left,e.clientY-r.top);},{passive:false});
stage.addEventListener('pointerdown',e=>{V.drag={x:e.clientX,y:e.clientY,vx:V.x,vy:V.y};stage.classList.add('drag');stage.setPointerCapture(e.pointerId);});
stage.addEventListener('pointermove',e=>{if(!V.drag)return;V.x=V.drag.vx+(e.clientX-V.drag.x);V.y=V.drag.vy+(e.clientY-V.drag.y);applyView();});
stage.addEventListener('pointerup',()=>{V.drag=null;stage.classList.remove('drag');});
stage.addEventListener('dblclick',e=>{const r=stage.getBoundingClientRect();
  if(Math.abs(V.s-1)<0.01)fitView();else actualSize(e.clientX-r.left,e.clientY-r.top);});
$('#zin').onclick=()=>zoomAt(1.4);
$('#zout').onclick=()=>zoomAt(1/1.4);
$('#zfit').onclick=()=>fitView();
$('#z100').onclick=()=>actualSize();
$('#zprev').onclick=()=>step(-1);
$('#znext').onclick=()=>step(1);
$('#zclose').onclick=closeViewer;
window.addEventListener('resize',()=>{if(V.open&&Math.abs(V.s)<=0.0001)fitView();});
document.addEventListener('keydown',e=>{
  if(!V.open)return;
  if(e.target&&(e.target.tagName==='INPUT'||e.target.tagName==='SELECT'))return;
  const k=e.key;
  if(k==='Escape')closeViewer();
  else if(k==='ArrowRight')step(1);
  else if(k==='ArrowLeft')step(-1);
  else if(k==='+'||k==='=')zoomAt(1.4);
  else if(k==='-'||k==='_')zoomAt(1/1.4);
  else if(k==='0')fitView();
  else if(k==='1')actualSize();
  else if((k==='a'||k==='A')&&st.tab==='review')viewerAct('approve');
  else if((k==='r'||k==='R')&&st.tab==='review')viewerAct('reject');
  else return;
  e.preventDefault();
});
loadMeta().then(loadList);
</script></body></html>
"""


# ------------------------------------------------------------------- server
class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, code, body, ctype):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def send_json(self, obj, code=200):
        self.send(code, json.dumps(obj), "application/json")

    def do_GET(self):
        url = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query, keep_blank_values=True).items()}
        if url.path == "/":
            self.send(200, PAGE, "text/html; charset=utf-8")
        elif url.path == "/api/meta":
            self.send_json(meta())
        elif url.path == "/api/items":
            which = "pub" if query.get("tab") == "pub" else "review"
            found = query_items(which, query)
            try:
                per = min(200, max(10, int(query.get("per", 60))))
                page = max(1, int(query.get("page", 1)))
            except ValueError:
                per, page = 60, 1
            pages = max(1, -(-len(found) // per))
            page = min(page, pages)
            chunk = [dict(i) for i in found[(page - 1) * per: page * per]]
            if which == "pub":
                starred = read_featured()
                for item in chunk:
                    item["featured"] = item["id"] in starred
            self.send_json({"items": chunk, "total": len(found), "page": page, "pages": pages, "per": per})
        elif url.path == "/full":
            item_id = query.get("id", "")
            path = resolve_in(ORIGINALS if query.get("src") == "pub" else PENDING, item_id)
            if not path:
                self.send(404, "Not found", "text/plain")
                return
            ctype = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                     ".webp": "image/webp"}.get(path.suffix.lower(), "application/octet-stream")
            self.send(200, path.read_bytes(), ctype)
        elif url.path == "/preview":
            item_id = query.get("id", "")
            published = query.get("src") == "pub"
            path = resolve_in(ORIGINALS if published else PENDING, item_id)
            if not path:
                self.send(404, "Not found", "text/plain")
                return
            try:
                if published:
                    body, ctype = pub_preview(path)
                    self.send(200, body, ctype)
                else:
                    self.send(200, make_preview(path), "image/jpeg")
            except Exception as exc:  # unreadable image
                self.send(500, str(exc), "text/plain")
        else:
            self.send(404, "Not found", "text/plain")

    def do_POST(self):
        url = urlparse(self.path)
        length = int(self.headers.get("Content-Length", 0) or 0)
        if url.path == "/api/upload":
            if length > MAX_UPLOAD + 1024:
                self.send_json({"ok": False, "message": "File is too big (80 MB limit)."})
                return
            body = self.rfile.read(length)
            query = {k: v[0] for k, v in parse_qs(url.query, keep_blank_values=True).items()}
            filename = unquote(self.headers.get("X-Filename", "image"))
            ok, info = upload(query, body, filename)
            self.send_json({"ok": ok, "message": info})
            return
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            data = {}
        if url.path == "/api/approve":
            ok, msg = approve(str(data.get("id", "")))
        elif url.path == "/api/reject":
            ok, msg = reject(str(data.get("id", "")))
        elif url.path == "/api/remove":
            ok, msg = remove_published(str(data.get("id", "")))
        elif url.path == "/api/rename":
            ok, msg = rename_published(str(data.get("id", "")), str(data.get("new_name", "")))
        elif url.path == "/api/feature":
            ok, msg = feature(str(data.get("id", "")), bool(data.get("on")))
        elif url.path == "/api/bulk":
            ok, msg = bulk(str(data.get("action", "")), [str(i) for i in data.get("ids", [])])
        elif url.path == "/api/publish":
            ok, msg = publish()
        else:
            self.send(404, "Not found", "text/plain")
            return
        self.send_json({"ok": ok, "message": msg})


def main():
    ensure_gitignore()
    for key, node in load_categories().items():
        for kind in KINDS:
            (PENDING / key / kind).mkdir(parents=True, exist_ok=True)
        for skey in node.subs:
            for kind in KINDS:
                (PENDING / key / skey / kind).mkdir(parents=True, exist_ok=True)
    if not (SITE_DIR / "build.py").is_file():
        print(f"build.py was not found in {SITE_DIR}")
        print("Put review.py in the same folder as build.py.")
        return
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    url = f"http://localhost:{PORT}"
    print(f"Review page: {url}")
    print(f"Pending folder: {PENDING}")
    print("Keep this window open. Press Ctrl+C to stop.")
    threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
