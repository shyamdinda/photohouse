#!/usr/bin/env python3
"""
PhotoHouse review tool.

Keep this file inside your website folder (the one that holds build.py).

New images wait in   pending\\<category>\\<phone|desktop>\\
This tool shows them in your browser with Approve / Reject buttons.

  Approve -> image moves to  originals\\<category>\\<kind>
  Reject  -> image moves to  rejected\\  (never published)
  Publish -> runs build.py, then git add / commit / push

Nothing goes live until you press "Publish approved".

Run:   python review.py
Needs: Python 3, Pillow (pip install pillow), Git (only for the Publish button)
"""
import hashlib
import json
import os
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
CATEGORIES = ["nature", "space"]
KINDS = ["phone", "desktop"]
EXTS = {".png", ".jpg", ".jpeg", ".webp"}

PENDING = BASE_DIR / "pending"
REJECTED = BASE_DIR / "rejected"
CACHE = BASE_DIR / ".cache"
IGNORE_LINES = ["originals/", "pending/", "rejected/", ".cache/", "bot_data/", "__pycache__/"]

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


def resolve(item_id):
    """Turn an id like nature/phone/x.png into a safe path inside PENDING."""
    parts = item_id.split("/")
    if len(parts) != 3:
        return None
    cat, kind, name = parts
    if cat not in CATEGORIES or kind not in KINDS or name in ("", ".", "..") or "\\" in name:
        return None
    path = PENDING / cat / kind / name
    return path if path.is_file() else None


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
header{position:sticky;top:0;background:#171e2b;border-bottom:1px solid #273044;padding:12px 20px;display:flex;gap:16px;align-items:center;flex-wrap:wrap;z-index:5}
h1{font-size:1.1rem;margin:0 12px 0 0}
button{font:inherit;border:0;border-radius:6px;padding:9px 16px;cursor:pointer;font-weight:600}
button:disabled{opacity:.5;cursor:default}
.ok{background:#5fb98b;color:#06210f}.no{background:#d9605a;color:#2a0a08}.pub{background:#8fc9c2;color:#0c1a18}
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
<h1>PhotoHouse review</h1>
<span id="count"></span><span id="waiting"></span>
<button class="pub" id="pubbtn">Publish approved</button>
</header>
<main>
<pre id="log"></pre>
<p id="empty">No images waiting. New images appear here when they are placed in the pending folder. Refresh the page to check.</p>
<div id="lists"></div>
</main>
<div id="zoom"><img alt=""></div>
<script>
const $=s=>document.querySelector(s);
let data={items:[],waiting:0};
async function load(){
  data=await (await fetch('/api/list')).json(); render();
}
function render(){
  $('#count').textContent=data.items.length+' waiting for review';
  $('#waiting').textContent=data.waiting+' approved, not published yet';
  $('#empty').style.display=data.items.length?'none':'block';
  const groups={};
  data.items.forEach(i=>{(groups[i.cat+' / '+i.kind]=groups[i.cat+' / '+i.kind]||[]).push(i)});
  const root=$('#lists'); root.innerHTML='';
  Object.keys(groups).forEach(g=>{
    const h=document.createElement('h2'); h.textContent=g; root.appendChild(h);
    const box=document.createElement('div'); box.className='grid'; root.appendChild(box);
    groups[g].forEach(i=>{
      const c=document.createElement('div'); c.className='card '+i.kind;
      const img=document.createElement('img'); img.loading='lazy'; img.src='/preview?id='+encodeURIComponent(i.id);
      img.onclick=()=>{$('#zoom img').src='/preview?id='+encodeURIComponent(i.id);$('#zoom').style.display='flex'};
      const p=document.createElement('p'); p.textContent=i.name;
      const row=document.createElement('div'); row.className='row';
      const a=document.createElement('button'); a.className='ok'; a.textContent='Approve';
      const r=document.createElement('button'); r.className='no'; r.textContent='Reject';
      a.onclick=()=>act('approve',i,c); r.onclick=()=>act('reject',i,c);
      row.append(a,r); c.append(img,p,row); box.appendChild(c);
    });
  });
}
async function act(kind,item,card){
  card.querySelectorAll('button').forEach(b=>b.disabled=true);
  const res=await (await fetch('/api/'+kind,{method:'POST',body:JSON.stringify({id:item.id})})).json();
  if(res.ok){ data.items=data.items.filter(x=>x.id!==item.id); if(kind==='approve')data.waiting++; render(); }
  else { alert(res.message); card.querySelectorAll('button').forEach(b=>b.disabled=false); }
}
$('#pubbtn').onclick=async()=>{
  const b=$('#pubbtn'); b.disabled=true; b.textContent='Publishing...';
  const log=$('#log'); log.style.display='block'; log.textContent='Working, please wait...';
  const res=await (await fetch('/api/publish',{method:'POST',body:'{}'})).json();
  log.textContent=res.message; b.disabled=false; b.textContent='Publish approved';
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
        elif url.path == "/preview":
            item_id = parse_qs(url.query).get("id", [""])[0]
            path = resolve(item_id)
            if not path:
                self.send(404, "Not found", "text/plain")
            else:
                try:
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
