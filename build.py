#!/usr/bin/env python3
"""
PhotoHouse site builder.

Reads wallpapers from  originals/<category>/[<sub-category>/]<phone|desktop>/  and writes a
complete static website into  public/ .  Categories come from categories.txt (and from the folders).

Usage (inside the photohouse folder):
    python build.py

Needs Python 3 and Pillow:   pip install pillow
"""
import html
import json
import re
import shutil
from datetime import date
from pathlib import Path

from PIL import Image, ImageFilter, ImageOps, ImageStat

from config import (CACHE_DIR, KEY_PATTERN, KINDS as KIND_NAMES, load_categories, load_settings,
                    read_featured, status_of, titleize)

# ----------------------------------------------------------------- settings
# Your own settings live in settings.txt, so this file never needs to be edited.
_S = load_settings()
SITE_NAME = _S.get("site-name", "PhotoHouse")
SITE_URL = _S.get("site-url", "https://photohouse.cc").rstrip("/")
CONTACT_EMAIL = _S.get("contact-email", "your-email@example.com")
ADSENSE_ID = _S.get("adsense-id", "")
try:
    MIN_IMAGES_TO_SHOW = int(_S.get("min-images", "12"))  # a category page appears once it has this many images
except ValueError:
    MIN_IMAGES_TO_SHOW = 12


def _number(name, default):
    try:
        return max(0, int(_S.get(name, default)))
    except ValueError:
        return default


HOME_PHONE = _number("home-phone-per-category", 6)      # best phone pictures per category on the home page
HOME_DESKTOP = _number("home-desktop-per-category", 3)  # best desktop pictures per category on the home page
HOME_NEW = _number("home-newest", 8)                    # newest pictures strip on the home page
OVERVIEW_COUNT = 12      # pictures per phone/desktop row on a category page
PER_PAGE = 48            # pictures per page on the "see all" pages

KINDS = {
    "phone": {"label": "Phone", "thumb": 360, "preview": 900},
    "desktop": {"label": "Desktop", "thumb": 640, "preview": 1600},
}
MAX_LONG_EDGE = 3840  # largest size offered for download
EXTS = {".png", ".jpg", ".jpeg", ".webp"}
KEEP_PREFIXES = ("google", "BingSiteAuth", ".well-known")  # files in public/ that are never deleted

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "originals"
OUT = ROOT / "public"
IMG = OUT / "img"
PHOTO_PREFIX = "photohouse-"

# --------------------------------------------------------------------- css
CSS = """
:root{--bg:#10151f;--panel:#171e2b;--line:#273044;--text:#e9edf4;--muted:#93a0b5;--accent:#8fc9c2}
*{box-sizing:border-box}
html{color-scheme:dark}
body{margin:0;background:var(--bg);color:var(--text);font:16px/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
a{color:var(--accent);text-decoration:none}
a:hover{text-decoration:underline}
a:focus-visible,button:focus-visible{outline:2px solid var(--accent);outline-offset:3px}
.wrap{max-width:1200px;margin:0 auto;padding:0 20px}
header.site{border-bottom:1px solid var(--line)}
header.site .wrap{display:flex;gap:24px;align-items:center;justify-content:space-between;padding-top:16px;padding-bottom:16px;flex-wrap:wrap}
.brand{font:700 1.35rem Georgia,"Times New Roman",serif;color:var(--text)}
nav a{margin-left:20px;color:var(--muted)}
nav a:hover,nav a[aria-current]{color:var(--text)}
h1,h2{font-family:Georgia,"Times New Roman",serif;line-height:1.2;font-weight:700}
h1{font-size:clamp(1.8rem,4vw,2.6rem);margin:40px 0 8px}
h2{font-size:1.5rem;margin:40px 0 16px}
.crumbs{margin:24px 0 0;color:var(--muted);font-size:.9rem}
.crumbs+h1{margin-top:8px}
.lead{color:var(--muted);max-width:62ch;margin:0 0 28px}
.grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(150px,1fr))}
.grid.desktop{grid-template-columns:repeat(auto-fill,minmax(260px,1fr))}
.card{display:block;position:relative;border-radius:6px;overflow:hidden;background:var(--panel)}
.card img{display:block;width:100%;height:auto}
.card span{position:absolute;left:0;right:0;bottom:0;padding:22px 10px 8px;font-size:.85rem;color:#fff;background:linear-gradient(transparent,rgba(0,0,0,.7));opacity:0;transition:opacity .15s}
.card:hover span,.card:focus-visible span{opacity:1}
.more{margin:20px 0 0}
.chips{display:flex;flex-wrap:wrap;gap:10px;margin:0 0 8px}
.chips a{border:1px solid var(--line);background:var(--panel);color:var(--text);padding:8px 16px;border-radius:999px}
.chips a:hover{border-color:var(--accent);text-decoration:none}
.pager{display:flex;flex-wrap:wrap;gap:8px;margin:32px 0 0}
.pager a,.pager span{border:1px solid var(--line);padding:6px 14px;border-radius:6px}
.pager span{background:var(--panel);color:var(--muted)}
.view{display:grid;gap:32px;grid-template-columns:minmax(0,1fr);margin:32px 0}
@media(min-width:820px){.view{grid-template-columns:minmax(0,1.4fr) minmax(0,1fr)}}
.view img{width:100%;height:auto;border-radius:6px;display:block;background:var(--panel)}
.view.phone img{max-width:420px}
.btn{display:inline-block;background:var(--accent);color:#0c1a18;font-weight:600;padding:12px 22px;border-radius:6px}
.btn:hover{text-decoration:none;filter:brightness(1.08)}
dl{display:grid;grid-template-columns:auto 1fr;gap:6px 18px;color:var(--muted);margin:20px 0}
dt{color:var(--text)}
dd{margin:0}
.ad{margin:28px 0;min-height:0}
.prose{max-width:68ch}
footer.site{border-top:1px solid var(--line);margin-top:60px;padding:24px 0 40px;color:var(--muted);font-size:.9rem}
footer.site a{margin-right:18px}
"""

TOP = []  # visible top-level sections, used by the menu and by sentences (filled in main)


# --------------------------------------------------------------- utilities
def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "image"


def esc(text):
    return html.escape(text, quote=True)


def join_words(words):
    if len(words) <= 1:
        return "".join(words)
    return ", ".join(words[:-1]) + " and " + words[-1]


def topics():
    """Category words for sentences, like 'Nature, space and technology'."""
    text = join_words([s["label"] for s in TOP]) or "beautiful"
    return text[:1].upper() + text[1:]


def category_links(suffix=""):
    return join_words([f'<a href="{sec_url(s)}">{esc(s["label"])}{suffix}</a>' for s in TOP])


def is_fresh(target, source):
    return target.exists() and target.stat().st_mtime >= source.stat().st_mtime


def resized(im, width):
    if im.width <= width:
        return im.copy()
    return im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)


def sec_url(sec, kind=None, page=1):
    """Web address of a category / sub-category page (optionally the 'see all' pages)."""
    base = sec["base"] + (f"-{kind}" if kind else "") + (f"-{page}" if page > 1 else "")
    return base + ".html"


# ------------------------------------------------------------ image intake
def places(categories):
    """Every folder that holds images: (category, sub-category or None, kind, folder).
    Categories switched OFF in categories.txt are skipped, so they leave the website."""
    found = []
    if not SRC.is_dir():
        return found
    for cdir in sorted(SRC.iterdir()):
        if not cdir.is_dir() or not KEY_PATTERN.match(cdir.name):
            continue
        if status_of(categories, cdir.name) == "off":
            continue
        for child in sorted(cdir.iterdir()):
            if not child.is_dir():
                continue
            if child.name in KIND_NAMES:
                found.append((cdir.name, None, child.name, child))
            elif KEY_PATTERN.match(child.name):
                if status_of(categories, cdir.name, child.name) == "off":
                    continue
                for kind in KIND_NAMES:
                    if (child / kind).is_dir():
                        found.append((cdir.name, child.name, kind, child / kind))
    return found


def collect(categories):
    """Find every source image and make its web versions. Returns a list of dicts."""
    items = []
    for cat, sub, kind, folder in places(categories):
        cfg = KINDS[kind]
        files = [p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in EXTS]
        files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
        used = set()
        rel = Path(cat) / sub / kind if sub else Path(cat) / kind
        for path in files:
            slug = slugify(path.stem)
            while slug in used:
                slug += "-2"
            used.add(slug)
            out_dir = IMG / rel
            out_dir.mkdir(parents=True, exist_ok=True)
            thumb = out_dir / f"{slug}-thumb.webp"
            prev = out_dir / f"{slug}-preview.webp"
            full = out_dir / f"{slug}.jpg"
            if not (is_fresh(thumb, path) and is_fresh(prev, path) and is_fresh(full, path)):
                with Image.open(path) as im:
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    print(f"  processing {rel.as_posix()}/{path.name}")
                    resized(im, cfg["thumb"]).save(thumb, "WEBP", quality=72, method=4)
                    resized(im, cfg["preview"]).save(prev, "WEBP", quality=80, method=4)
                    big = im
                    long_edge = max(im.size)
                    if long_edge > MAX_LONG_EDGE:
                        scale = MAX_LONG_EDGE / long_edge
                        big = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
                    big.save(full, "JPEG", quality=92, optimize=True, progressive=True)
            with Image.open(full) as fi:
                full_size = fi.size
            with Image.open(thumb) as ti:
                thumb_size = ti.size
            with Image.open(prev) as pi:
                prev_size = pi.size
            base = f"/img/{rel.as_posix()}/{slug}"
            page_key = "-".join([cat] + ([sub] if sub else []) + [kind, slug])
            items.append({
                "id": "/".join(([cat] + ([sub] if sub else []) + [kind, path.name])),
                "cat": cat, "sub": sub, "kind": kind, "slug": slug,
                "title": titleize(path.stem),
                "page": f"/w/{page_key}.html",
                "thumb": f"{base}-thumb.webp", "thumb_size": thumb_size,
                "preview": f"{base}-preview.webp", "preview_size": prev_size,
                "full": f"{base}.jpg", "full_size": full_size,
                "full_bytes": full.stat().st_size,
                "mtime": path.stat().st_mtime,
                "thumb_file": str(thumb),
            })
    return items


# ----------------------------------------------------- quality ranking
def image_score(thumb_file):
    """A rough 0..1 'looks good' guess from the small thumbnail: detail, contrast, color and exposure."""
    with Image.open(thumb_file) as im:
        im = im.convert("RGB")
        im.thumbnail((256, 256))
        gray = im.convert("L")
        sharp = ImageStat.Stat(gray.filter(ImageFilter.FIND_EDGES)).var[0]
        contrast = ImageStat.Stat(gray).stddev[0]
        mean = ImageStat.Stat(gray).mean[0]
        sat = ImageStat.Stat(im.convert("HSV")).mean[1]
    exposure = max(0.0, 1.0 - abs(mean - 105) / 105)
    return (min(sharp / 350, 1) * 0.35 + min(contrast / 65, 1) * 0.30
            + min(sat / 130, 1) * 0.20 + exposure * 0.15)


def add_scores(items):
    """Give every item a 'score' (cached in .cache/scores.json so only new pictures are measured)."""
    cache_file = CACHE_DIR / "scores.json"
    try:
        cache = json.loads(cache_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cache = {}
    fresh = {}
    for it in items:
        stamp = Path(it["thumb_file"]).stat().st_mtime
        entry = cache.get(it["thumb"])
        if entry and entry[0] == stamp:
            score = entry[1]
        else:
            try:
                score = image_score(it["thumb_file"])
            except Exception:
                score = 0.0
        fresh[it["thumb"]] = [stamp, score]
        it["score"] = score
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    cache_file.write_text(json.dumps(fresh), encoding="utf-8")


def best(items, count, featured):
    """The best pictures for the home page: starred ones first, then by score with a small bonus for new ones."""
    if not items or count <= 0:
        return []
    newest = sorted(items, key=lambda i: i["mtime"])
    fresh_rank = {id(i): n / max(1, len(newest) - 1) for n, i in enumerate(newest)}
    def key(i):
        return (i["id"] in featured, i["score"] * 0.85 + fresh_rank[id(i)] * 0.15)
    return sorted(items, key=key, reverse=True)[:count]


def prune(items):
    """Delete web images in public/img that no longer have a source image."""
    existing = [p for p in IMG.rglob("*") if p.is_file()] if IMG.is_dir() else []
    if not items:
        if existing:
            print("WARNING: no images found in 'originals', so nothing was deleted from public/img.")
        return
    keep = set()
    for it in items:
        for key in ("thumb", "preview", "full"):
            keep.add((OUT / it[key].lstrip("/")).resolve())
    removed = 0
    for path in existing:
        if path.resolve() not in keep:
            path.unlink()
            removed += 1
    for folder in sorted((d for d in IMG.rglob("*") if d.is_dir()), reverse=True):
        if not any(folder.iterdir()):
            folder.rmdir()
    if removed:
        print(f"Removed {removed} old web image files.")


# ---------------------------------------------------------------- sections
def make_sections(categories, items):
    """Categories and sub-categories that have enough images to get a page of their own."""
    top, hidden = [], []
    for ckey, cnode in categories.items():
        citems = [i for i in items if i["cat"] == ckey]
        if len(citems) < MIN_IMAGES_TO_SHOW:
            if citems:
                hidden.append(f"{cnode.name} ({len(citems)})")
            continue
        sec = {"cat": ckey, "sub": None, "name": cnode.name, "label": cnode.label, "short": cnode.short,
               "long": cnode.long, "items": citems, "base": f"/{ckey}", "subs": [], "parent": None}
        for skey, snode in cnode.subs.items():
            sitems = [i for i in citems if i["sub"] == skey]
            if len(sitems) < MIN_IMAGES_TO_SHOW:
                if sitems:
                    hidden.append(f"{cnode.name} / {snode.name} ({len(sitems)})")
                continue
            sec["subs"].append({"cat": ckey, "sub": skey, "name": snode.name, "label": snode.label,
                                "short": snode.short, "long": snode.long, "items": sitems,
                                "base": f"/{ckey}/{skey}", "subs": [], "parent": sec})
        top.append(sec)
    return top, hidden


def all_sections(top):
    for sec in top:
        yield sec
        yield from sec["subs"]


def section_for(it, top):
    """The most specific visible section an image belongs to."""
    for sec in top:
        if sec["cat"] == it["cat"]:
            for sub in sec["subs"]:
                if it["sub"] and sub["sub"] == it["sub"]:
                    return sub
            return sec
    return None


# --------------------------------------------------------------- templates
def layout(title, desc, body, path, current="", og_image=None, extra_head=""):
    nav = ['<a href="/"%s>Home</a>' % (' aria-current="page"' if current == "home" else "")]
    for sec in TOP:
        mark = ' aria-current="page"' if current == sec["cat"] else ""
        nav.append(f'<a href="{sec_url(sec)}"{mark}>{esc(sec["name"])}</a>')
    nav.append('<a href="/how-to-set-wallpaper.html"%s>Guide</a>' % (' aria-current="page"' if current == "guide" else ""))
    og = f'<meta property="og:image" content="{SITE_URL}{og_image}">' if og_image else ""
    ads = ""
    if ADSENSE_ID:
        ads = ('<script async src="https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client='
               + ADSENSE_ID + '" crossorigin="anonymous"></script>')
    full_title = title if title == SITE_NAME else f"{title} | {SITE_NAME}"
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{SITE_URL}{path}">
<meta property="og:title" content="{esc(full_title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="website">
{og}
<link rel="stylesheet" href="/style.css">
{ads}
{extra_head}
</head>
<body>
<header class="site"><div class="wrap">
<a class="brand" href="/">{SITE_NAME}</a>
<nav>{''.join(nav)}</nav>
</div></header>
<main class="wrap">
{body}
</main>
<footer class="site"><div class="wrap">
<a href="/about.html">About</a><a href="/contact.html">Contact</a><a href="/privacy.html">Privacy policy</a><a href="/terms.html">Terms</a>
<p>&copy; {date.today().year} {SITE_NAME}. Wallpapers are created with AI.</p>
</div></footer>
</body>
</html>
"""


def card(it):
    w, h = it["thumb_size"]
    return (f'<a class="card" href="{it["page"]}"><img src="{it["thumb"]}" width="{w}" height="{h}" '
            f'loading="lazy" alt="{esc(it["title"])} {esc(KINDS[it["kind"]]["label"].lower())} wallpaper">'
            f'<span>{esc(it["title"])}</span></a>')


def grid(items, kind):
    return f'<div class="grid {kind}">' + "".join(card(i) for i in items) + "</div>"


def home_page(items, featured):
    body = [
        "<h1>Free wallpapers for your phone and desktop</h1>",
        f'<p class="lead">{esc(topics())} scenes made with AI, free to download in high resolution. '
        "No sign-up needed.</p>",
        '<p class="prose">Every wallpaper here comes in the right shape for your screen: tall 9:16 images for '
        "phones and wide 16:9 images for desktop monitors, up to 4K resolution. "
        + (f"Browse the {category_links()} collections, or read our " if TOP else "Read our ")
        + '<a href="/how-to-set-wallpaper.html">guide to setting a wallpaper</a> on iPhone, Android, Windows and Mac.</p>',
    ]
    picks = [i for i in items if i["id"] in featured]
    if picks:
        body.append("<h2>Editor's picks</h2>")
        for kind in KINDS:
            subset = sorted([i for i in picks if i["kind"] == kind], key=lambda i: i["mtime"], reverse=True)[:12]
            if subset:
                body.append(grid(subset, kind))
    # every category gets its own row with its best pictures
    for sec in TOP:
        phone = best([i for i in sec["items"] if i["kind"] == "phone"], HOME_PHONE, featured)
        desktop = best([i for i in sec["items"] if i["kind"] == "desktop"], HOME_DESKTOP, featured)
        if not (phone or desktop):
            continue
        body.append(f'<h2><a href="{sec_url(sec)}">{esc(sec["name"])}</a></h2>')
        if phone:
            body.append(grid(phone, "phone"))
        if desktop:
            body.append(grid(desktop, "desktop"))
        body.append(f'<p class="more"><a href="{sec_url(sec)}">See all {esc(sec["name"].lower())} wallpapers &rarr;</a></p>')
    new = sorted(items, key=lambda i: i["mtime"], reverse=True)
    for kind, cfg in KINDS.items():
        subset = [i for i in new if i["kind"] == kind][:HOME_NEW]
        if subset:
            body.append(f"<h2>Newest {cfg['label'].lower()} wallpapers</h2>")
            body.append(grid(subset, kind))
    if not items:
        body.append("<p>Wallpapers are on the way. Check back soon.</p>")
    return layout(SITE_NAME, f"Free AI-made {topics().lower()} wallpapers for phone and desktop, "
                  "free to download in high resolution.", "\n".join(body), "/", "home")


def crumbs(sec):
    if sec["parent"]:
        parent = sec["parent"]
        return (f'<p class="crumbs"><a href="/">Home</a> &rsaquo; <a href="{sec_url(parent)}">{esc(parent["name"])}</a>'
                f' &rsaquo; {esc(sec["name"])}</p>')
    return f'<p class="crumbs"><a href="/">Home</a> &rsaquo; {esc(sec["name"])}</p>'


def section_title(sec):
    return f'{sec["name"]} wallpapers' if not sec["parent"] else f'{sec["name"]} wallpapers ({sec["parent"]["name"]})'


def section_page(sec):
    body = [crumbs(sec), f"<h1>{esc(sec['name'])} wallpapers</h1>"]
    if sec["short"]:
        body.append(f'<p class="lead">{esc(sec["short"])} Free to download.</p>')
    body.append(f'<p class="prose">{esc(sec["long"])}</p>')
    if sec["subs"]:
        chips = "".join(f'<a href="{sec_url(s)}">{esc(s["name"])} ({len(s["items"])})</a>' for s in sec["subs"])
        body.append(f"<h2>Collections</h2><div class=\"chips\">{chips}</div>")
    for kind, cfg in KINDS.items():
        subset = [i for i in sec["items"] if i["kind"] == kind]
        if not subset:
            continue
        body.append(f"<h2>{esc(sec['name'])} wallpapers for {cfg['label'].lower()}</h2>")
        body.append(grid(subset[:OVERVIEW_COUNT], kind))
        if len(subset) > OVERVIEW_COUNT:
            body.append(f'<p class="more"><a href="{sec_url(sec, kind)}">See all {len(subset)} '
                        f'{cfg["label"].lower()} wallpapers &rarr;</a></p>')
    desc = f"Free {sec['name'].lower()} wallpapers for phone and desktop. {sec['short']}".strip()
    return layout(section_title(sec), desc, "\n".join(body), sec_url(sec), sec["cat"])


def listing_pages(sec, kind):
    """The 'see all' pages for one shape, split into pages of PER_PAGE pictures."""
    cfg = KINDS[kind]
    subset = [i for i in sec["items"] if i["kind"] == kind]
    pages = []
    total = max(1, -(-len(subset) // PER_PAGE))
    for number in range(1, total + 1):
        chunk = subset[(number - 1) * PER_PAGE: number * PER_PAGE]
        pager = ""
        if total > 1:
            bits = []
            for n in range(1, total + 1):
                bits.append(f"<span>{n}</span>" if n == number else f'<a href="{sec_url(sec, kind, n)}">{n}</a>')
            if number < total:
                bits.append(f'<a href="{sec_url(sec, kind, number + 1)}">Next &rarr;</a>')
            pager = f'<nav class="pager" aria-label="Pages">{"".join(bits)}</nav>'
        heading = f"{sec['name']} {cfg['label'].lower()} wallpapers"
        body = crumbs(sec)
        body += (f"<h1>{esc(heading)}</h1>"
                 f'<p class="lead">{len(subset)} free {esc(cfg["label"].lower())} wallpapers'
                 f'{f", page {number} of {total}" if total > 1 else ""}. '
                 f'<a href="{sec_url(sec)}">Back to {esc(sec["name"])}</a></p>')
        body += grid(chunk, kind) + pager
        title = heading + (f" (page {number})" if number > 1 else "")
        desc = f"Free {sec['name'].lower()} wallpapers for {cfg['label'].lower()}, tall or wide and free to download."
        pages.append((sec_url(sec, kind, number),
                      layout(title, desc, body, sec_url(sec, kind, number), sec["cat"])))
    return pages


def image_page(it, items, top):
    sec = section_for(it, top)
    kind_label = KINDS[it["kind"]]["label"]
    node_name = sec["name"] if sec else titleize(it["sub"] or it["cat"])
    fw, fh = it["full_size"]
    pw, ph = it["preview_size"]
    mb = it["full_bytes"] / (1024 * 1024)
    related = [i for i in items if i["cat"] == it["cat"] and i["sub"] == it["sub"]
               and i["kind"] == it["kind"] and i is not it][:6]
    rel_html = ""
    if related:
        rel_html = f"<h2>More {esc(node_name.lower())} wallpapers</h2>" + grid(related, it["kind"])
    title = f'{it["title"]} {kind_label.lower()} wallpaper'
    shape = ("a tall 9:16 shape that fits modern phone screens" if it["kind"] == "phone"
             else "a wide 16:9 shape that fits desktop monitors and laptops")
    about = (f"{it['title']} is a free {node_name.lower()} wallpaper created with AI. It has {shape}, "
             f"at {fw} by {fh} pixels, so it stays sharp on high-resolution displays.")
    jsonld = json.dumps({
        "@context": "https://schema.org", "@type": "ImageObject",
        "name": title, "description": about,
        "contentUrl": SITE_URL + it["full"], "thumbnailUrl": SITE_URL + it["thumb"],
        "width": fw, "height": fh, "encodingFormat": "image/jpeg",
        "acquireLicensePage": SITE_URL + "/terms.html",
        "creator": {"@type": "Organization", "name": SITE_NAME},
    })
    theme = f'<a href="{sec_url(sec)}">{esc(node_name)}</a>' if sec else esc(node_name)
    body = f"""
<h1>{esc(it["title"])}</h1>
<div class="view {it["kind"]}">
<div><img src="{it["preview"]}" width="{pw}" height="{ph}" alt="{esc(title)}"></div>
<div>
<p><a class="btn" href="{it["full"]}" download="{PHOTO_PREFIX}{it["slug"]}.jpg">Download free ({fw}&times;{fh})</a></p>
<dl>
<dt>Type</dt><dd>{kind_label} wallpaper</dd>
<dt>Theme</dt><dd>{theme}</dd>
<dt>Resolution</dt><dd>{fw} &times; {fh} pixels</dd>
<dt>File</dt><dd>JPG, {mb:.1f} MB</dd>
</dl>
<p>{esc(about)}</p>
<p>Free for personal use. Please read the <a href="/terms.html">terms</a> before sharing.</p>
<!-- Ad slot: paste your AdSense unit here after approval -->
</div>
</div>
{rel_html}
"""
    return layout(title, f"Download {it['title']}, a free {node_name.lower()} {kind_label.lower()} wallpaper "
                  f"in {fw}x{fh}.", body, it["page"], it["cat"], it["preview"],
                  extra_head=f'<script type="application/ld+json">{jsonld}</script>')


def simple_page(title, desc, html_body, path):
    return layout(title, desc, f'<div class="prose"><h1>{esc(title)}</h1>{html_body}</div>', path)


def guide_page():
    body = """
<p class="lead">Short, step by step instructions for setting a downloaded wallpaper on your device.</p>
<h2>iPhone</h2>
<p>Download the image, open the Photos app and find it. Tap the share button, choose Use as Wallpaper, then
move and zoom the picture until it looks right. Tap Add and pick whether to use it for the Lock Screen, the
Home Screen or both. Tall 9:16 wallpapers fit iPhones best.</p>
<h2>Android</h2>
<p>Download the image, open the Gallery or Google Photos app and open the picture. Tap the three dots menu and
choose Set as wallpaper (or Use as). Select Home screen, Lock screen or both, adjust the crop and confirm. The exact
menu names differ a little between phone brands.</p>
<h2>Windows 10 and 11</h2>
<p>Download the wide 16:9 version. Right click the downloaded file and choose Set as desktop background.
You can also open Settings, go to Personalization, then Background, and browse to the picture. For the sharpest result,
choose Fill as the fit option.</p>
<h2>Mac</h2>
<p>Download the image, right click it in Finder and choose Set Desktop Picture. Or open System Settings, choose Wallpaper
and add the folder that holds your downloads.</p>
<h2>Tips for sharp wallpapers</h2>
<p>Pick a wallpaper with the same shape as your screen: phones are tall, monitors and laptops are wide. Dark wallpapers
can save a little battery on OLED phones and are easier on the eyes at night. If a wallpaper looks soft, check that you
downloaded the full resolution file from the picture page, not the small preview.</p>
""" + (f"<p>Browse more: {category_links(' wallpapers')}.</p>" if TOP else "")
    return layout("How to set a wallpaper", "Step by step guide to setting a wallpaper on iPhone, Android, Windows and Mac.",
                  f'<div class="prose"><h1>How to set a wallpaper</h1>{body}</div>',
                  "/how-to-set-wallpaper.html", "guide")


def static_pages():
    year = date.today().year
    return {
        "about.html": simple_page("About", f"About {SITE_NAME}.", f"""
<p>{SITE_NAME} is a free collection of {topics().lower()} wallpapers for phones and desktops.
Every image is created with AI image generation tools, then checked and sized for common screens.</p>
<p>The wallpapers are free to download. The site is supported by advertising.</p>""", "/about.html"),
        "contact.html": simple_page("Contact", f"Contact {SITE_NAME}.", f"""
<p>Questions, takedown requests or feedback? Write to
<a href="mailto:{esc(CONTACT_EMAIL)}">{esc(CONTACT_EMAIL)}</a>.</p>""", "/contact.html"),
        "privacy.html": simple_page("Privacy policy", f"Privacy policy of {SITE_NAME}.", f"""
<p>Last updated: {date.today().isoformat()}.</p>
<p>{SITE_NAME} does not ask you to create an account to download wallpapers and does not collect
personal information directly.</p>
<p>We use third-party services that may collect data about your visit. These include Cloudflare
(hosting and security) and Google AdSense (advertising). Google and its partners use cookies to show
ads based on your visits to this and other websites. You can opt out of personalised advertising at
<a href="https://www.google.com/settings/ads">google.com/settings/ads</a>.</p>
<p>If you have questions about this policy, contact us at
<a href="mailto:{esc(CONTACT_EMAIL)}">{esc(CONTACT_EMAIL)}</a>.</p>""", "/privacy.html"),
        "terms.html": simple_page("Terms of use", f"Terms of use of {SITE_NAME}.", f"""
<p>Wallpapers on {SITE_NAME} are free for personal use, such as phone and desktop backgrounds.</p>
<p>You may not sell the images, redistribute them as a collection, or present them as your own work
on other websites. Wallpapers are generated with AI, and laws about AI image ownership differ between
countries, so we make no claim about copyright beyond these terms.</p>
<p>The images are provided as they are, without any warranty. &copy; {year} {SITE_NAME}.</p>""", "/terms.html"),
    }


def sitemap(urls):
    today = date.today().isoformat()
    rows = "".join(f"<url><loc>{SITE_URL}{u}</loc><lastmod>{today}</lastmod></url>" for u in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>\n'


# -------------------------------------------------------------------- main
def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def clean_output():
    """Remove old generated pages (the img folder is kept as a cache)."""
    if not OUT.is_dir():
        return
    for child in OUT.iterdir():
        if child.name == "img" or child.name.startswith(KEEP_PREFIXES):
            continue
        if child.is_dir():
            shutil.rmtree(child, ignore_errors=True)
        elif child.suffix in {".html", ".xml", ".txt", ".css"}:
            child.unlink()


def main():
    if not SRC.is_dir():
        print("Folder 'originals' not found. Put images in originals/<category>/<phone|desktop>/ .")
        return
    if (OUT / "ads.txt").exists() and not ADSENSE_ID:
        print("STOP: your site has an AdSense file (public/ads.txt) but no AdSense id was found.")
        print("Open settings.txt and write your id on the line:  adsense-id = ca-pub-xxxxxxxxxxxxxxxx")
        print("Nothing was changed.")
        raise SystemExit(1)
    if CONTACT_EMAIL == "your-email@example.com":
        print("Note: please write your real email in settings.txt (contact-email = ...).")
    categories = load_categories()
    print("Reading images...")
    items = collect(categories)
    print(f"Found {len(items)} wallpapers on the site (categories set to OFF are left out).")
    add_scores(items)
    featured = read_featured()
    top, hidden = make_sections(categories, items)
    TOP[:] = top
    if hidden:
        print(f"Not shown on the menu yet (needs {MIN_IMAGES_TO_SHOW} images): " + ", ".join(hidden))

    prune(items)
    clean_output()
    write(OUT / "style.css", CSS.strip() + "\n")
    write(OUT / "index.html", home_page(items, featured))
    write(OUT / "how-to-set-wallpaper.html", guide_page())
    urls = ["/", "/how-to-set-wallpaper.html", "/about.html", "/contact.html", "/privacy.html", "/terms.html"]
    for sec in all_sections(top):
        write(OUT / sec_url(sec).lstrip("/"), section_page(sec))
        urls.append(sec_url(sec))
        for kind in KINDS:
            count = sum(1 for i in sec["items"] if i["kind"] == kind)
            if count > OVERVIEW_COUNT:
                for url, page_html in listing_pages(sec, kind):
                    write(OUT / url.lstrip("/"), page_html)
                    urls.append(url)
    for it in items:
        write(OUT / it["page"].lstrip("/"), image_page(it, items, top))
        urls.append(it["page"])
    for name, text in static_pages().items():
        write(OUT / name, text)
    write(OUT / "sitemap.xml", sitemap(urls))
    write(OUT / "robots.txt", f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n")
    if ADSENSE_ID:
        pub = ADSENSE_ID.replace("ca-", "")
        write(OUT / "ads.txt", f"google.com, {pub}, DIRECT, f08c47fec0942fa0\n")
    print("Done. The website is ready in the 'public' folder.")


if __name__ == "__main__":
    main()
