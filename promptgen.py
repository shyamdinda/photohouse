#!/usr/bin/env python3
"""
PhotoHouse prompt generator. You do NOT need to edit this file.

Makes fresh image prompts, without repeating itself, for every category or sub-category that has
scene ideas. Ideas come from two places:
  - ready-made recipes (recipes.py) for nature, space, christmas-new-year, modern-house, technology
  - "idea:" lines that you write in categories.txt

Try it:   python promptgen.py 8
"""
import random

from config import BASE_DIR, KINDS, load_categories, slugify

try:
    from recipes import RECIPES
except ImportError:
    RECIPES = {}

HISTORY = BASE_DIR / "bot_data" / "history.txt"
CURSOR = BASE_DIR / "bot_data" / "cursor.txt"

COMPOSITION = {
    "phone": "vertical composition, tall portrait framing, main subject in the upper two thirds with calm space below",
    "desktop": "wide panoramic composition, cinematic widescreen framing",
}

# Used for every category that has no recipe of its own.
GENERIC = {
    "variants": [
        ("golden-hour", "warm golden hour light"),
        ("soft-morning", "soft diffused morning light"),
        ("dramatic-light", "dramatic cinematic lighting"),
        ("blue-tones", "cool blue moody tones"),
        ("bright-day", "bright clear daylight"),
        ("sunset", "vivid sunset colors"),
        ("misty", "soft mist and haze"),
        ("night-glow", "deep night atmosphere with soft glowing highlights"),
    ],
    "extras": ["calm and peaceful mood", "dramatic and powerful mood", "warm and inviting mood", "clean and elegant feel"],
    "angles": [
        "wide establishing shot", "close-up detail", "low angle view", "symmetrical centered framing",
        "aerial view", "telephoto compression with soft depth",
    ],
    "styles": [
        "photorealistic, ultra detailed, sharp focus, 8k wallpaper",
        "cinematic film look with subtle grain, ultra detailed, 8k wallpaper",
        "soft painterly digital art, ultra detailed, 8k wallpaper",
        "minimalist clean composition with soft colors, ultra detailed, 8k wallpaper",
    ],
    "suffix": "photorealistic, ultra detailed, sharp focus, 8k wallpaper",
}


def idea_parts(text):
    """'short-name | description'  or just 'description'  ->  (name, description)."""
    if "|" in text:
        name, desc = text.split("|", 1)
        name = slugify(name) or slugify(" ".join(desc.split()[:5]))
        return name, desc.strip()
    return slugify(" ".join(text.split()[:5])), text.strip()


def fallback_cfg(name, short, parent_name=None):
    """For a category with no ideas: use its title and short text, and let the lights, angles and
    styles supply the variety. Names get a number so the tool never runs out."""
    theme = short.strip().rstrip(".") or name.lower()
    if parent_name:
        if short.strip():
            theme = f"{name.lower()}, a {parent_name.lower()} theme, {theme}"
        else:
            theme = f"{name.lower()}, {parent_name.lower()} theme"
    cfg = dict(GENERIC)
    cfg["subjects"] = [(slugify(name) or "scene", theme)]
    cfg["endless"] = True
    return cfg


def units():
    """Everything that can make prompts: list of (category, sub or None, settings)."""
    result = []
    for key, node in load_categories().items():
        if node.status != "on":
            continue
        recipe = RECIPES.get(key)
        if recipe or node.ideas:
            cfg = dict(GENERIC)
            subjects = []
            if recipe:
                for field in ("variants", "extras", "angles", "styles", "suffix"):
                    if field in recipe:
                        cfg[field] = recipe[field]
                subjects = list(recipe["subjects"])
            subjects += [idea_parts(i) for i in node.ideas]
            cfg["subjects"] = subjects
            result.append((key, None, cfg))
        else:
            result.append((key, None, fallback_cfg(node.name, node.short)))
        for skey, sub in node.subs.items():
            if sub.status != "on":
                continue
            if sub.ideas:
                cfg = dict(GENERIC)
                cfg["subjects"] = [idea_parts(i) for i in sub.ideas]
                result.append((key, skey, cfg))
            else:
                result.append((key, skey, fallback_cfg(sub.name, sub.short, node.name)))
    return result


# ------------------------------------------------------------------ history
def load_history():
    if HISTORY.exists():
        return set(HISTORY.read_text(encoding="utf-8").split())
    return set()


def save_history(keys):
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text("\n".join(sorted(keys)) + "\n", encoding="utf-8")


def load_cursor():
    try:
        return int(CURSOR.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return 0


def save_cursor(value):
    CURSOR.parent.mkdir(parents=True, exist_ok=True)
    CURSOR.write_text(str(value), encoding="utf-8")


def describe():
    """Lines that say which categories make images and which do not (for the start of auto.py)."""
    lines = []
    ready = {(c, sb): cfg for c, sb, cfg in units()}
    for key, node in load_categories().items():
        if node.status == "off":
            lines.append(f"  {node.name}: OFF (hidden, no new images)")
            continue
        if node.status == "pause":
            lines.append(f"  {node.name}: PAUSED (shown on the site, no new images)")
            continue
        cfg = ready.get((key, None))
        if cfg is not None and cfg.get("endless"):
            lines.append(f"  {node.name}: ON, makes images from its title (add IDEAS in categories.txt for more variety)")
        else:
            lines.append(f"  {node.name}: ON, makes images")
        for skey, sub in node.subs.items():
            if sub.status != "on":
                lines.append(f"      - {sub.name}: {sub.status.upper()}")
            elif ready.get((key, skey), {}).get("endless"):
                lines.append(f"      - {sub.name}: ON, makes images from its title")
            else:
                lines.append(f"      - {sub.name}: ON, makes images")
    return lines


# ----------------------------------------------------------------- building
def compose(cfg, subject, variant, kind, rng):
    parts = [subject[1], variant[1], rng.choice(cfg["extras"])]
    if cfg.get("angles"):
        parts.append(rng.choice(cfg["angles"]))
    parts.append(COMPOSITION[kind])
    parts.append(rng.choice(cfg.get("styles") or [cfg["suffix"]]))
    return ", ".join(parts)


def build(category, sub, kind, cfg, used, rng):
    """Return (name, prompt) for one new image, or None if every combination is used."""
    combos = [(s, v) for s in cfg["subjects"] for v in cfg["variants"]]
    rng.shuffle(combos)
    prefix = f"{category}/{sub}/{kind}" if sub else f"{category}/{kind}"
    rounds = range(1, 100000) if cfg.get("endless") else range(1, 2)
    for number in rounds:
        for subject, variant in combos:
            name = f"{subject[0]}-{variant[0]}" + (f"-{number}" if number > 1 else "")
            key = f"{prefix}/{name}"
            if key in used:
                continue
            used.add(key)
            return name, compose(cfg, subject, variant, kind, rng)
    return None


def make_batch(count, save=True):
    """Make `count` prompts, cycling through every category and both shapes. Returns a list of dicts."""
    rng = random.Random()
    used = load_history()
    order = [(u, kind) for u in units() for kind in KINDS]
    jobs = []
    if not order:
        return jobs
    start = load_cursor() if save else 0
    made_count = 0
    step = 0
    while made_count < count and step < len(order) * 3 + count:
        (category, sub, cfg), kind = order[(start + step) % len(order)]
        step += 1
        made = build(category, sub, kind, cfg, used, rng)
        if made:
            jobs.append({"category": category, "sub": sub, "kind": kind, "name": made[0], "prompt": made[1]})
            made_count += 1
        elif step >= len(order) and made_count == 0:
            break  # nothing left anywhere
    if save:
        save_history(used)
        save_cursor((start + step) % len(order))
    return jobs


if __name__ == "__main__":
    import sys
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    for job in make_batch(n, save=False):
        where = job["category"] + ("/" + job["sub"] if job["sub"] else "")
        print(f"[{where}/{job['kind']}] {job['name']}")
        print(job["prompt"])
        print()
