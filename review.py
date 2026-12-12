#!/usr/bin/env python3
"""
PhotoHouse review tool.

Keep this file inside your website folder (the one that holds build.py).

New images wait in   pending\\<category>\\<phone|desktop>\\
This tool shows them in your browser with Approve / Reject buttons.

  Approve -> image moves to  originals\\<category>\\<kind>
  Reject  -> image moves to  rejected\\  (never published)
  Publish -> runs build.py, then git add / commit / push

The "Published" tab lists images already on the website. There you can
Rename an image (changes its title and link) or Remove it from the site.
Removed images go to  removed\\  and can be put back by hand.
Press "Publish" afterwards to update the live site.

Nothing goes live until you press "Publish approved".

Run:   python review.py
Needs: Python 3, Pillow (pip install pillow), Git (only for the Publish button)
"""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from PIL import Image, ImageOps

# ----------------------------------------------------------------- settings
BASE_DIR = Path(os.environ.get("PH_DIR", str(Path(__file__).resolve().parent)))
SITE_DIR = BASE_DIR
PORT = 8765
from categories import ACTIVE as CATEGORIES  # categories are defined in categories.py
KINDS = ["phone", "desktop"]
EXTS = {".png", ".jpg", ".jpeg", ".webp"}

PENDING = BASE_DIR / "pending"
REJECTED = BASE_DIR / "rejected"
REMOVED = BASE_DIR / "removed"
CACHE = BASE_DIR / ".cache"
IGNORE_LINES = ["originals/", "pending/", "rejected/", "removed/", ".cache/", "bot_data/", "my_prompts.txt", "__pycache__/"]

state = {"approved_waiting": 0, "publishing": False}
lock = threading.Lock()


# ------------------------------------------------------------------ helpers
def list_pending():
    items = []
    for cat in CATEGORIES:
        for kind in KINDS:
            folder = PENDING / cat / kind
            if not folder.is_dir():
                continue
            files = [p for p in folder.iterdir() if p.suffix.lower() in EXTS]
            files.sort(key=lambda p: p.stat().st_mtime)
            for p in files:
                items.append({"id": f"{cat}/{kind}/{p.name}", "cat": cat, "kind": kind, "name": p.name})
    return items


def resolve_in(base, item_id):
    """Turn an id like nature/phone/x.png into a safe path inside `base`."""
    parts = item_id.split("/")
    if len(parts) != 3:
        return None
    cat, kind, name = parts
    if cat not in CATEGORIES or kind not in KINDS or name in ("", ".", "..") or "\\" in name:
        return None
    path = base / cat / kind / name
    return path if path.is_file() else None


def resolve(item_id):
    return resolve_in(PENDING, item_id)


def resolve_pub(item_id):
    return resolve_in(SITE_DIR / "originals", item_id)


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


def list_published():
    items = []
    for cat in CATEGORIES:
        for kind in KINDS:
            folder = SITE_DIR / "originals" / cat / kind
            if not folder.is_dir():
                continue
            files = [p for p in folder.iterdir() if p.suffix.lower() in EXTS]
            files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            for p in files:
                items.append({"id": f"{cat}/{kind}/{p.name}", "cat": cat, "kind": kind, "name": p.name})
    return items


def pub_preview(path):
    """Use the small web thumbnail of a published image when it exists."""
    cat, kind = path.parent.parent.name, path.parent.name
    thumb = SITE_DIR / "public" / "img" / cat / kind / f"{slugify(path.stem)}-thumb.webp"
    if thumb.is_file():
        return thumb.read_bytes(), "image/webp"
    return make_preview(path), "image/jpeg"


def unique_path(folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / name
    n = 2
    while dest.exists():
        dest = folder / f"{Path(name).stem}-{n}{Path(name).suffix}"
        n += 1
    return dest


def make_preview(path):
    CACHE.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(f"{path}|{path.stat().st_mtime}".encode()).hexdigest()
    out = CACHE / f"{key}.jpg"
    if not out.exists():
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((700, 700))
            im.save(out, "JPEG", quality=82)
    return out.read_bytes()


def approve(item_id):
    path = resolve(item_id)
    if not path:
        return False, "Image not found"
    cat, kind, _ = item_id.split("/")
    dest = unique_path(SITE_DIR / "originals" / cat / kind, path.name)
    shutil.move(str(path), str(dest))
    with lock:
        state["approved_waiting"] += 1
    return True, "approved"


def reject(item_id):
    path = resolve(item_id)
    if not path:
        return False, "Image not found"
    cat, kind, _ = item_id.split("/")
    dest = unique_path(REJECTED / cat / kind, path.name)
    shutil.move(str(path), str(dest))
    return True, "rejected"


def remove_published(item_id):
    path = resolve_pub(item_id)
    if not path:
        return False, "Image not found"
    cat, kind, _ = item_id.split("/")
    dest = unique_path(REMOVED / cat / kind, path.name)
    shutil.move(str(path), str(dest))
    with lock:
        state["approved_waiting"] += 1
    return True, "removed"


def rename_published(item_id, new_name):
    path = resolve_pub(item_id)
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
        with lock:
            state["approved_waiting"] += 1
    return True, dest.name


def run(cmd, log):
    log.append("> " + " ".join(cmd))
    try:
        r = subprocess.run(cmd, cwd=SITE_DIR, capture_output=True, text=True, timeout=1800)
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
            state["approved_waiting"] = 0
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
header{position:sticky;top:0;background:#171e2b;border-bottom:1px solid #273044;padding:12px 20px;display:flex;gap:12px;align-items:center;flex-wrap:wrap;z-index:5}
h1{font-size:1.1rem;margin:0 12px 0 0}
button{font:inherit;border:0;border-radius:6px;padding:9px 16px;cursor:pointer;font-weight:600}
button:disabled{opacity:.5;cursor:default}
.ok{background:#5fb98b;color:#06210f}.no{background:#d9605a;color:#2a0a08}.pub{background:#8fc9c2;color:#0c1a18}.tab{background:#232c3d;color:#e9edf4}.tab.on{background:#e9edf4;color:#10151f}.edit{background:#e0b85c;color:#2a1d00}
#waiting{color:#e0b85c}
main{padding:20px}
h2{font-size:1rem;color:#93a0b5;margin:28px 0 12px}
.grid{display:flex;flex-wrap:wrap;gap:16px}
.card{background:#171e2b;border-radius:8px;padding:10px;width:230px}
.card.desktop{width:370px}
.card img{width:100%;border-radius:6px;display:block;cursor:zoom-in}
.card p{margin:8px 0;font-size:.85rem;color:#93a0b5;word-break:break-all}
.row{display:flex;gap:8px}.row button{flex:1}
pre{background:#0b0f16;padding:12px;border-radius:6px;white-space:pre-wrap;max-height:260px;overflow:auto;display:none}
#empty{color:#93a0b5;display:none}
#zoom{position:fixed;inset:0;background:rgba(0,0,0,.9);display:none;align-items:center;justify-content:center;cursor:zoom-out;z-index:20}
#zoom img{max-width:96vw;max-height:96vh}
</style></head><body>
<header>
<h1>PhotoHouse</h1>
<button class="tab on" id="tabReview">Review</button>
<button class="tab" id="tabPub">Published</button>
<span id="waiting"></span>
<button class="pub" id="pubbtn">Publish changes</button>
</header>
<main>
<pre id="log"></pre>
<p id="empty"></p>
<div id="lists"></div>
</main>
<div id="zoom"><img alt=""></div>
<script>
const $=s=>document.querySelector(s);
let view='review', data={items:[],waiting:0}, pubItems=[];
async function load(){
  data=await (await fetch('/api/list')).json();
  pubItems=(await (await fetch('/api/published')).json()).items;
  render();
}
function groupBy(items){const g={};items.forEach(i=>{(g[i.cat+' / '+i.kind]=g[i.cat+' / '+i.kind]||[]).push(i)});return g;}
function btn(cls,text,fn){const b=document.createElement('button');b.className=cls;b.textContent=text;b.onclick=fn;return b;}
function render(){
  $('#tabReview').textContent='Review ('+data.items.length+')';
  $('#tabPub').textContent='Published ('+pubItems.length+')';
  $('#tabReview').className='tab'+(view==='review'?' on':'');
  $('#tabPub').className='tab'+(view==='pub'?' on':'');
  $('#waiting').textContent=data.waiting?data.waiting+' change(s) not published yet':'';
  const list=view==='review'?data.items:pubItems;
  $('#empty').style.display=list.length?'none':'block';
  $('#empty').textContent=view==='review'?'No images waiting. New images appear here when they are placed in the pending folder. Refresh the page to check.':'No published images yet.';
  const root=$('#lists'); root.innerHTML='';
  const groups=groupBy(list);
  Object.keys(groups).forEach(g=>{
    const h=document.createElement('h2'); h.textContent=g; root.appendChild(h);
    const box=document.createElement('div'); box.className='grid'; root.appendChild(box);
    groups[g].forEach(i=>{
      const c=document.createElement('div'); c.className='card '+i.kind;
      const src='/preview?'+(view==='pub'?'src=pub&':'')+'id='+encodeURIComponent(i.id);
      const img=document.createElement('img'); img.loading='lazy'; img.src=src;
      img.onclick=()=>{$('#zoom img').src=src;$('#zoom').style.display='flex'};
      const p=document.createElement('p'); p.textContent=i.name;
      const row=document.createElement('div'); row.className='row';
      if(view==='review'){
        row.append(btn('ok','Approve',()=>act('approve',i,c)),btn('no','Reject',()=>act('reject',i,c)));
      } else {
        row.append(btn('edit','Rename',()=>rename(i)),btn('no','Remove',()=>removePub(i,c)));
      }
      c.append(img,p,row); box.appendChild(c);
    });
  });
}
async function post(url,body){return await (await fetch(url,{method:'POST',body:JSON.stringify(body)})).json();}
async function act(kind,item,card){
  card.querySelectorAll('button').forEach(b=>b.disabled=true);
  const res=await post('/api/'+kind,{id:item.id});
  if(res.ok){ data.items=data.items.filter(x=>x.id!==item.id); if(kind==='approve')data.waiting++; load(); }
  else { alert(res.message); card.querySelectorAll('button').forEach(b=>b.disabled=false); }
}
async function rename(item){
  const stem=item.name.replace(/\\.[^.]+$/,'');
  const nn=prompt('New name (English letters, numbers and hyphens). The title and link of the page change too.',stem);
  if(!nn||nn===stem)return;
  const res=await post('/api/rename',{id:item.id,new_name:nn});
  if(res.ok){data.waiting++;load();}else alert(res.message);
}
async function removePub(item,card){
  if(!confirm('Remove "'+item.name+'" from the website?\\nThe file moves to the removed folder. The site changes after you press Publish changes.'))return;
  const res=await post('/api/remove',{id:item.id});
  if(res.ok){data.waiting++;load();}else alert(res.message);
}
$('#tabReview').onclick=()=>{view='review';render();};
$('#tabPub').onclick=()=>{view='pub';render();};
$('#pubbtn').onclick=async()=>{
  const b=$('#pubbtn'); b.disabled=true; b.textContent='Publishing...';
  const log=$('#log'); log.style.display='block'; log.textContent='Working, please wait...';
  const res=await post('/api/publish',{});
  log.textContent=res.message; b.disabled=false; b.textContent='Publish changes';
  if(res.ok){data.waiting=0;render();}
};
$('#zoom').onclick=()=>{$('#zoom').style.display='none'};
load();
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
        if url.path == "/":
            self.send(200, PAGE, "text/html; charset=utf-8")
        elif url.path == "/api/list":
            with lock:
                waiting = state["approved_waiting"]
            self.send_json({"items": list_pending(), "waiting": waiting})
        elif url.path == "/api/published":
            self.send_json({"items": list_published()})
        elif url.path == "/preview":
            query = parse_qs(url.query)
            item_id = query.get("id", [""])[0]
            published = query.get("src", [""])[0] == "pub"
            path = resolve_pub(item_id) if published else resolve(item_id)
            if not path:
                self.send(404, "Not found", "text/plain")
            else:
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
        length = int(self.headers.get("Content-Length", 0) or 0)
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except ValueError:
            data = {}
        if self.path == "/api/approve":
            ok, msg = approve(str(data.get("id", "")))
        elif self.path == "/api/reject":
            ok, msg = reject(str(data.get("id", "")))
        elif self.path == "/api/remove":
            ok, msg = remove_published(str(data.get("id", "")))
        elif self.path == "/api/rename":
            ok, msg = rename_published(str(data.get("id", "")), str(data.get("new_name", "")))
        elif self.path == "/api/publish":
            ok, msg = publish()
        else:
            self.send(404, "Not found", "text/plain")
            return
        self.send_json({"ok": ok, "message": msg})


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


def main():
    ensure_gitignore()
    for cat in CATEGORIES:
        for kind in KINDS:
            (PENDING / cat / kind).mkdir(parents=True, exist_ok=True)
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
