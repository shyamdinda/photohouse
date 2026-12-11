#!/usr/bin/env python3
"""
PhotoHouse site builder.

Reads wallpapers from  originals/<category>/<phone|desktop>/  and writes a
complete static website into  public/ .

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

from PIL import Image, ImageOps

# ----------------------------------------------------------------- settings
SITE_NAME = "PhotoHouse"
SITE_URL = "https://photohouse.cc"
CONTACT_EMAIL = "shyamdinda@gmail.com"  # change this to your real email
# After Google AdSense approves the site, put your publisher id here, like "ca-pub-1234567890123456".
# build.py then adds the AdSense code to every page and creates ads.txt. Leave empty until then.
ADSENSE_ID = "ca-pub-5122937057437418"

CATEGORIES = {
    "nature": ("Nature", "Mountains, forests, oceans and weather, painted by AI."),
    "space": ("Space", "Nebulae, planets and night skies, painted by AI."),
}
CATEGORY_TEXT = {
    "nature": (
        "Our nature wallpapers bring the outdoors to your screen: quiet pine forests in morning fog, "
        "alpine lakes that mirror the mountains, waterfalls, coastlines, deserts and wide green valleys. "
        "Every picture is created with AI image tools, then sized for modern phones and desktop monitors. "
        "Phone wallpapers use a tall 9:16 shape, and desktop wallpapers use a wide 16:9 shape, so they fit "
        "your screen without ugly cropping. Pick a scene that matches your mood, tap download and set it as your background."
    ),
    "space": (
        "Our space wallpapers show nebulae, ringed planets, galaxies, comets and star-filled night skies. "
        "The images are created with AI image tools and imagine how the universe could look, with deep colors "
        "that look especially good on dark mode and OLED phone screens. Phone wallpapers use a tall 9:16 shape "
        "and desktop wallpapers use a wide 16:9 shape. All downloads are free for personal use."
    ),
}

KINDS = {
    "phone": {"label": "Phone", "thumb": 360, "preview": 900},
    "desktop": {"label": "Desktop", "thumb": 640, "preview": 1600},
}
MAX_LONG_EDGE = 3840  # largest size offered for download
EXTS = {".png", ".jpg", ".jpeg", ".webp"}

ROOT = Path(__file__).resolve().parent
SRC = ROOT / "originals"
OUT = ROOT / "public"
IMG = OUT / "img"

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
.lead{color:var(--muted);max-width:62ch;margin:0 0 28px}
.grid{display:grid;gap:14px;grid-template-columns:repeat(auto-fill,minmax(150px,1fr))}
.grid.desktop{grid-template-columns:repeat(auto-fill,minmax(260px,1fr))}
.card{display:block;position:relative;border-radius:6px;overflow:hidden;background:var(--panel)}
.card img{display:block;width:100%;height:auto}
.card span{position:absolute;left:0;right:0;bottom:0;padding:22px 10px 8px;font-size:.85rem;color:#fff;background:linear-gradient(transparent,rgba(0,0,0,.7));opacity:0;transition:opacity .15s}
.card:hover span,.card:focus-visible span{opacity:1}
.more{margin:20px 0 0}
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

# --------------------------------------------------------------- utilities
def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "image"


def titleize(stem):
    return re.sub(r"[-_]+", " ", stem).strip().title()


def esc(text):
    return html.escape(text, quote=True)


def is_fresh(target, source):
    return target.exists() and target.stat().st_mtime >= source.stat().st_mtime


def resized(im, width):
    if im.width <= width:
        return im.copy()
    return im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)


# ------------------------------------------------------------ image intake
def collect():
    """Find every source image and make its web versions. Returns a list of dicts."""
    items = []
    for cat in CATEGORIES:
        for kind, cfg in KINDS.items():
            folder = SRC / cat / kind
            if not folder.is_dir():
                continue
            files = [p for p in folder.iterdir() if p.suffix.lower() in EXTS]
            files.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            used = set()
            for path in files:
                slug = slugify(path.stem)
                while slug in used:
                    slug += "-2"
                used.add(slug)
                out_dir = IMG / cat / kind
                out_dir.mkdir(parents=True, exist_ok=True)
                thumb = out_dir / f"{slug}-thumb.webp"
                prev = out_dir / f"{slug}-preview.webp"
                full = out_dir / f"{slug}.jpg"
                with Image.open(path) as im:
                    im = ImageOps.exif_transpose(im).convert("RGB")
                    if not (is_fresh(thumb, path) and is_fresh(prev, path) and is_fresh(full, path)):
                        print(f"  processing {cat}/{kind}/{path.name}")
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
                base = f"/img/{cat}/{kind}/{slug}"
                items.append({
                    "cat": cat, "kind": kind, "slug": slug,
                    "title": titleize(path.stem),
                    "page": f"/w/{cat}-{kind}-{slug}.html",
                    "thumb": f"{base}-thumb.webp", "thumb_size": thumb_size,
                    "preview": f"{base}-preview.webp", "preview_size": prev_size,
                    "full": f"{base}.jpg", "full_size": full_size,
                    "full_bytes": full.stat().st_size,
                    "mtime": path.stat().st_mtime,
                })
    return items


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


# --------------------------------------------------------------- templates
def layout(title, desc, body, path, current="", og_image=None, extra_head=""):
    nav = ['<a href="/"%s>Home</a>' % (' aria-current="page"' if current == "home" else "")]
    for key, (name, _) in CATEGORIES.items():
        mark = ' aria-current="page"' if current == key else ""
        nav.append(f'<a href="/{key}.html"{mark}>{esc(name)}</a>')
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


def home_page(items):
    body = [
        f"<h1>Free wallpapers for your phone and desktop</h1>",
        '<p class="lead">Nature and space scenes made with AI, free to download in high resolution. '
        "No sign-up needed.</p>",
        '<p class="prose">Every wallpaper here comes in the right shape for your screen: tall 9:16 images for '
        "phones and wide 16:9 images for desktop monitors, up to 4K resolution. Browse the "
        '<a href="/nature.html">nature</a> and <a href="/space.html">space</a> collections, or read our '
        '<a href="/how-to-set-wallpaper.html">guide to setting a wallpaper</a> on iPhone, Android, Windows and Mac.</p>',
    ]
    new = sorted(items, key=lambda i: i["mtime"], reverse=True)
    for kind, cfg in KINDS.items():
        subset = [i for i in new if i["kind"] == kind][:12]
        if subset:
            body.append(f"<h2>New {cfg['label'].lower()} wallpapers</h2>")
            body.append(grid(subset, kind))
    if not items:
        body.append("<p>Wallpapers are on the way. Check back soon.</p>")
    cats = " ".join(f'<a href="/{k}.html">{esc(n)}</a>' for k, (n, _) in CATEGORIES.items())
    body.append(f'<p class="more">Browse by theme: {cats}</p>')
    return layout(SITE_NAME, "Free AI-made nature and space wallpapers for phone and desktop, "
                  "free to download in high resolution.", "\n".join(body), "/", "home")


def category_page(cat, items):
    name, desc = CATEGORIES[cat]
    body = [f"<h1>{esc(name)} wallpapers</h1>", f'<p class="lead">{esc(desc)} Free to download.</p>',
            f'<p class="prose">{esc(CATEGORY_TEXT[cat])}</p>']
    for kind, cfg in KINDS.items():
        subset = [i for i in items if i["cat"] == cat and i["kind"] == kind]
        if subset:
            body.append(f"<h2>{esc(name)} wallpapers for {cfg['label'].lower()}</h2>")
            body.append(grid(subset, kind))
    if not any(i["cat"] == cat for i in items):
        body.append("<p>New wallpapers are coming soon.</p>")
    return layout(f"{name} wallpapers", f"Free {name.lower()} wallpapers for phone and desktop. {desc}",
                  "\n".join(body), f"/{cat}.html", cat)


def image_page(it, items):
    name = CATEGORIES[it["cat"]][0]
    kind_label = KINDS[it["kind"]]["label"]
    fw, fh = it["full_size"]
    pw, ph = it["preview_size"]
    mb = it["full_bytes"] / (1024 * 1024)
    related = [i for i in items if i["cat"] == it["cat"] and i["kind"] == it["kind"] and i is not it][:6]
    rel_html = ""
    if related:
        rel_html = f"<h2>More {esc(name.lower())} wallpapers</h2>" + grid(related, it["kind"])
    title = f'{it["title"]} {kind_label.lower()} wallpaper'
    shape = ("a tall 9:16 shape that fits modern phone screens" if it["kind"] == "phone"
             else "a wide 16:9 shape that fits desktop monitors and laptops")
    about = (f"{it['title']} is a free {name.lower()} wallpaper created with AI. It has {shape}, "
             f"at {fw} by {fh} pixels, so it stays sharp on high-resolution displays.")
    jsonld = json.dumps({
        "@context": "https://schema.org", "@type": "ImageObject",
        "name": title, "description": about,
        "contentUrl": SITE_URL + it["full"], "thumbnailUrl": SITE_URL + it["thumb"],
        "width": fw, "height": fh, "encodingFormat": "image/jpeg",
        "acquireLicensePage": SITE_URL + "/terms.html",
        "creator": {"@type": "Organization", "name": SITE_NAME},
    })
    body = f"""
<h1>{esc(it["title"])}</h1>
<div class="view {it["kind"]}">
<div><img src="{it["preview"]}" width="{pw}" height="{ph}" alt="{esc(title)}"></div>
<div>
<p><a class="btn" href="{it["full"]}" download="{PHOTO_PREFIX}{it["slug"]}.jpg">Download free ({fw}&times;{fh})</a></p>
<dl>
<dt>Type</dt><dd>{kind_label} wallpaper</dd>
<dt>Theme</dt><dd><a href="/{it["cat"]}.html">{esc(name)}</a></dd>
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
    return layout(title, f"Download {it['title']}, a free {name.lower()} {kind_label.lower()} wallpaper "
                  f"in {fw}x{fh}.", body, it["page"], it["cat"], it["preview"],
                  extra_head=f'<script type="application/ld+json">{jsonld}</script>')


PHOTO_PREFIX = "photohouse-"


def simple_page(title, desc, html_body, path):
    return layout(title, desc, f'<div class="prose"><h1>{esc(title)}</h1>{html_body}</div>', path)


def static_pages():
    year = date.today().year
    return {
        "about.html": simple_page("About", f"About {SITE_NAME}.", f"""
<p>{SITE_NAME} is a free collection of nature and space wallpapers for phones and desktops.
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
<p>Browse more: <a href="/nature.html">nature wallpapers</a> and <a href="/space.html">space wallpapers</a>.</p>
"""
    return layout("How to set a wallpaper", "Step by step guide to setting a wallpaper on iPhone, Android, Windows and Mac.",
                  f'<div class="prose"><h1>How to set a wallpaper</h1>{body}</div>',
                  "/how-to-set-wallpaper.html", "guide")


def sitemap(items):
    urls = ["/"] + [f"/{c}.html" for c in CATEGORIES] + ["/how-to-set-wallpaper.html", "/about.html", "/contact.html", "/privacy.html", "/terms.html"]
    urls += [i["page"] for i in items]
    today = date.today().isoformat()
    rows = "".join(f"<url><loc>{SITE_URL}{u}</loc><lastmod>{today}</lastmod></url>" for u in urls)
    return f'<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{rows}</urlset>\n'


# -------------------------------------------------------------------- main
def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def main():
    if not SRC.is_dir():
        print("Folder 'originals' not found. Create originals/<nature|space>/<phone|desktop>/ and add images.")
        return
    print("Reading images...")
    items = collect()
    print(f"Found {len(items)} wallpapers.")

    # remove old generated pages (images in public/img are kept as a cache)
    shutil.rmtree(OUT / "w", ignore_errors=True)
    for name in ["index.html", "about.html", "contact.html", "privacy.html", "terms.html", "how-to-set-wallpaper.html"] + [f"{c}.html" for c in CATEGORIES]:
        (OUT / name).unlink(missing_ok=True)

    prune(items)
    write(OUT / "style.css", CSS.strip() + "\n")
    write(OUT / "how-to-set-wallpaper.html", guide_page())
    if ADSENSE_ID:
        pub = ADSENSE_ID.replace("ca-", "")
        write(OUT / "ads.txt", f"google.com, {pub}, DIRECT, f08c47fec0942fa0\n")
    write(OUT / "index.html", home_page(items))
    for cat in CATEGORIES:
        write(OUT / f"{cat}.html", category_page(cat, items))
    for it in items:
        write(OUT / it["page"].lstrip("/"), image_page(it, items))
    for name, text in static_pages().items():
        write(OUT / name, text)
    write(OUT / "sitemap.xml", sitemap(items))
    write(OUT / "robots.txt", f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n")
    print("Done. The website is ready in the 'public' folder.")


if __name__ == "__main__":
    main()
