"""
PhotoHouse shared settings. You do NOT need to edit this file.

It reads categories.txt (the form file you edit) and also notices any category or
sub-category folders that already exist in 'originals' or 'pending'.
"""
import hashlib
import re
from collections import OrderedDict
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
KINDS = ["phone", "desktop"]
CATEGORIES_FILE = BASE_DIR / "categories.txt"
SETTINGS_FILE = BASE_DIR / "settings.txt"
FEATURED_FILE = BASE_DIR / "featured.txt"
CACHE_DIR = BASE_DIR / ".cache"
KEY_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}

FORM_FIELDS = {"key", "title", "name", "short", "description", "about", "status", "parent", "label", "ideas", "idea"}
FIELD_LINE = re.compile(r"^([A-Za-z_ ]+?)\s*[:\uff1a]\s*(.*)$")


# ---------------------------------------------------------------- settings
def load_settings():
    """Read settings.txt (lines like  adsense-id = ca-pub-123...). Missing file = all defaults."""
    values = {}
    if SETTINGS_FILE.exists():
        for raw in SETTINGS_FILE.read_text(encoding="utf-8-sig").splitlines():
            line = raw.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip().lower()] = value.strip().strip('"').strip("'")
    return values


def slugify(text):
    return re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")


def titleize(text):
    return re.sub(r"[-_]+", " ", str(text)).strip().title()


# -------------------------------------------------------------- categories
class Node:
    """A category or a sub-category."""

    def __init__(self, key, name=None, short=""):
        self.key = key
        self.name = name
        self.short = short or ""
        self.long = None
        self.label = None
        self.ideas = []
        self.status = "on"      # on = active, pause = no new images but still shown, off = hidden
        self.subs = OrderedDict()


def default_long(name, short):
    intro = (short.strip() + " ") if short.strip() else ""
    if intro and intro[-2] not in ".!?":
        intro = intro[:-1] + ". "
    return (
        f"{intro}Our {name.lower()} wallpapers are created with AI image tools and sized for modern phones "
        "and desktop monitors. Phone wallpapers use a tall 9:16 shape and desktop wallpapers use a wide 16:9 "
        "shape, so they fit your screen without ugly cropping. Pick a picture you like, tap download and set it "
        "as your background. Every download is free for personal use."
    )


def _recipes():
    try:
        from recipes import RECIPES
        return RECIPES
    except ImportError:
        return {}


def parse_status(value):
    words = (value or "").strip().split()
    word = words[0].lower() if words else ""
    if word in ("off", "hide", "hidden", "stop", "disabled"):
        return "off"
    if word in ("pause", "paused", "hold"):
        return "pause"
    return "on"


def _parse_form(text):
    """The form file: blocks that start with a KEY: line, then TITLE:, SHORT:, DESCRIPTION:, STATUS:, ..."""
    entries = []
    current = None
    in_ideas = False
    last_field = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("="):
            in_ideas = False
            continue
        match = FIELD_LINE.match(line)
        if match and match.group(1).strip().lower() in FORM_FIELDS:
            field = match.group(1).strip().lower()
            value = match.group(2).strip()
            if field == "key":
                current = {"key": value, "ideas": []}
                entries.append(current)
                in_ideas = False
                last_field = None
            elif current is not None and field in ("ideas", "idea"):
                in_ideas = True
                last_field = None
                if value:
                    current["ideas"].append(value)
            elif current is not None:
                in_ideas = False
                current[field] = value
                last_field = field
            continue
        if current is not None and in_ideas:
            idea = line.lstrip("-\u2022* ").strip()
            if idea:
                current["ideas"].append(idea)
        elif current is not None and last_field:
            # a long description may continue on the next lines
            current[last_field] = (current.get(last_field, "") + " " + line).strip()
    return entries


def _nodes_from_entries(entries):
    nodes = OrderedDict()
    later = []
    for entry in entries:
        key = slugify(entry.get("key", ""))
        if not key:
            continue  # an empty form (the blank template) is ignored
        node = Node(key, entry.get("title") or entry.get("name") or None, entry.get("short", ""))
        node.long = entry.get("description") or entry.get("about") or None
        node.label = entry.get("label") or None
        node.ideas = entry.get("ideas", [])
        node.status = parse_status(entry.get("status"))
        parent = slugify(entry.get("parent", ""))
        if parent:
            later.append((parent, node))
        else:
            nodes[key] = node
    for parent, node in later:
        if parent in nodes:
            nodes[parent].subs[node.key] = node
        else:
            print(f"  (categories.txt) sub-category '{node.key}' skipped: main category '{parent}' not found")
    return nodes


def _parse_legacy(text):
    """The older one-line format:  key | Title | short   (sub-categories indented)."""
    nodes = OrderedDict()
    top = None
    current = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        indent = len(raw) - len(raw.lstrip())
        low = line.lower()
        if current is not None and low.startswith("idea:"):
            if line[5:].strip():
                current.ideas.append(line[5:].strip())
            continue
        if current is not None and low.startswith("about:"):
            current.long = line[6:].strip() or None
            continue
        parts = [p.strip() for p in line.split("|")]
        key = slugify(parts[0])
        if not key:
            continue
        name = parts[1] if len(parts) > 1 and parts[1] else None
        short = parts[2] if len(parts) > 2 else ""
        if indent > 0 and top is not None:
            node = top.subs.get(key) or Node(key)
            top.subs[key] = node
        else:
            node = nodes.get(key) or Node(key)
            nodes[key] = node
            top = node
        node.name = name or node.name
        node.short = short or node.short
        current = node
    return nodes


def _discover(nodes):
    """Folders that exist but are not in categories.txt become categories automatically."""
    for base in (BASE_DIR / "originals", BASE_DIR / "pending"):
        if not base.is_dir():
            continue
        for cdir in sorted(base.iterdir()):
            if not cdir.is_dir() or not KEY_PATTERN.match(cdir.name):
                continue
            node = nodes.get(cdir.name)
            if node is None:
                node = nodes[cdir.name] = Node(cdir.name)
            for child in sorted(cdir.iterdir()):
                if child.is_dir() and child.name not in KINDS and KEY_PATTERN.match(child.name):
                    node.subs.setdefault(child.name, Node(child.name))


def load_categories():
    """Ordered dict: category key -> Node (with .subs of Nodes). All texts are filled in, and a sub-category
    takes over OFF / PAUSE from its main category."""
    text = CATEGORIES_FILE.read_text(encoding="utf-8-sig") if CATEGORIES_FILE.exists() else ""
    entries = _parse_form(text)
    nodes = _nodes_from_entries(entries) if entries else _parse_legacy(text)
    _discover(nodes)
    recipes = _recipes()
    for key, node in nodes.items():
        recipe = recipes.get(key, {})
        if not node.name:
            node.name = recipe.get("name") or titleize(key)
        if not node.short:
            node.short = recipe.get("short", "")
        if not node.long:
            node.long = recipe.get("long") or default_long(node.name, node.short)
        if not node.label:
            node.label = recipe.get("label") or node.name.lower()
        for skey, sub in node.subs.items():
            if not sub.name:
                sub.name = titleize(skey)
            if not sub.long:
                sub.long = default_long(sub.name, sub.short)
            if not sub.label:
                sub.label = sub.name.lower()
            if node.status == "off":
                sub.status = "off"
            elif node.status == "pause" and sub.status == "on":
                sub.status = "pause"
    return nodes


def status_of(categories, cat, sub=None):
    """'on', 'pause' or 'off' for a category (or sub-category). Unknown names count as 'on'."""
    node = categories.get(cat)
    if node is None:
        return "on"
    if sub and sub in node.subs:
        return node.subs[sub].status
    return node.status


# --------------------------------------------------------------- featured
def read_featured():
    """Pictures you starred in the review page: ids like  nature/phone/name.png ."""
    if not FEATURED_FILE.exists():
        return set()
    return {ln.strip() for ln in FEATURED_FILE.read_text(encoding="utf-8-sig").splitlines()
            if ln.strip() and not ln.startswith("#")}


def write_featured(ids):
    lines = ["# Pictures you starred (shown first on the home page). Managed by review.py."] + sorted(ids)
    FEATURED_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")


# ---------------------------------------------------------------- previews
def make_preview(path):
    """Small JPG preview of a big picture, cached in .cache (used by review.py and auto.py)."""
    from PIL import Image, ImageOps
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(f"{path}|{path.stat().st_mtime}".encode()).hexdigest()
    out = CACHE_DIR / f"{key}.jpg"
    if not out.exists():
        with Image.open(path) as im:
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((700, 700))
            im.save(out, "JPEG", quality=82)
    return out.read_bytes()
