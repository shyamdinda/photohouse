#!/usr/bin/env python3
"""
PhotoHouse prompt generator.

Makes fresh image prompts for every active category (phone and desktop)
without repeating itself. Each prompt comes with a file name for the image.
Categories and their scene ideas live in categories.py.

Try it:   python promptgen.py 8
"""
import random
from pathlib import Path

from categories import ACTIVE, CATEGORIES

HISTORY = Path(__file__).resolve().parent / "bot_data" / "history.txt"
KINDS = ["phone", "desktop"]

COMPOSITION = {
    "phone": "vertical composition, tall portrait framing, main subject in the upper two thirds with calm space below",
    "desktop": "wide panoramic composition, cinematic widescreen framing",
}


def sets():
    return [(category, kind) for category in ACTIVE for kind in KINDS]


# ------------------------------------------------------------------ history
def load_history():
    if HISTORY.exists():
        return set(HISTORY.read_text(encoding="utf-8").split())
    return set()


def save_history(keys):
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text("\n".join(sorted(keys)) + "\n", encoding="utf-8")


# ----------------------------------------------------------------- building
def build(category, kind, used, rng):
    """Return (name, prompt) for one new image, or None if every combination is used."""
    cfg = CATEGORIES[category]
    combos = [(s, v) for s in cfg["subjects"] for v in cfg["variants"]]
    rng.shuffle(combos)
    for subject, variant in combos:
        name = f"{subject[0]}-{variant[0]}"
        key = f"{category}/{kind}/{name}"
        if key in used:
            continue
        used.add(key)
        parts = [subject[1], variant[1], rng.choice(cfg["extras"])]
        if cfg.get("angles"):
            parts.append(rng.choice(cfg["angles"]))
        parts.append(COMPOSITION[kind])
        parts.append(rng.choice(cfg.get("styles") or [cfg["suffix"]]))
        return name, ", ".join(parts)
    return None


def make_batch(count, save=True):
    """Make `count` prompts, cycling through all sets. Returns a list of dicts."""
    rng = random.Random()
    used = load_history()
    order = sets()
    jobs = []
    for i in range(count):
        category, kind = order[i % len(order)]
        made = build(category, kind, used, rng)
        if made:
            jobs.append({"category": category, "kind": kind, "name": made[0], "prompt": made[1]})
    if save:
        save_history(used)
    return jobs


if __name__ == "__main__":
    import sys
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    for job in make_batch(n, save=False):
        print(f"[{job['category']}/{job['kind']}] {job['name']}")
        print(job["prompt"])
        print()
