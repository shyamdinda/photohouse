#!/usr/bin/env python3
"""
PhotoHouse prompt generator.

Makes fresh image prompts for the four sets (nature/space x phone/desktop)
without repeating itself. Each prompt comes with a file name for the image.

Try it:   python promptgen.py 8
"""
import random
import re
import sys
from pathlib import Path

HISTORY = Path(__file__).resolve().parent / "bot_data" / "history.txt"

SETS = [("nature", "phone"), ("nature", "desktop"), ("space", "phone"), ("space", "desktop")]

COMPOSITION = {
    "phone": "vertical composition, tall portrait framing, main subject in the upper two thirds with calm space below",
    "desktop": "wide panoramic composition, cinematic widescreen framing",
}

# ------------------------------------------------------------------- nature
NATURE_SUBJECTS = [
    ("misty-pine-forest", "misty pine forest with tall dark conifers rising into soft fog, mossy forest floor"),
    ("alpine-lake", "alpine lake with a perfect mirror reflection of snow-capped peaks, wildflowers and smooth rocks in the foreground"),
    ("tropical-waterfall", "towering waterfall in a lush emerald tropical canyon, silky flowing water, giant ferns and thick moss"),
    ("autumn-forest-path", "winding path through a maple forest, red, orange and golden leaves covering the trail"),
    ("coastal-cliffs", "rocky coastal cliffs with powerful waves crashing against dark rocks and white spray"),
    ("mountain-valley", "wide mountain valley with a river winding through green meadows and layered ridges"),
    ("desert-dunes", "sweeping desert sand dunes with elegant wind-carved ripples and clean curves"),
    ("bamboo-forest", "dense bamboo forest with tall green stalks and a quiet winding path"),
    ("rolling-hills", "rolling green hills covered with wildflowers and a gentle winding trail"),
    ("frozen-lake", "frozen lake with clear cracked ice and a snow-covered pine forest on the shore"),
    ("tropical-beach", "secluded tropical beach with turquoise water, white sand and leaning palm trees"),
    ("glacier-valley", "rugged glacier valley with an ice-blue lake and jagged mountains"),
    ("lavender-field", "endless blooming lavender field with rows leading toward distant hills"),
    ("canyon-river", "deep red rock canyon with a calm turquoise river winding below"),
]
NATURE_LIGHTS = [
    ("sunrise", "soft pink and orange sunrise light"),
    ("golden-hour", "warm golden hour sunlight with long soft shadows"),
    ("misty-morning", "soft diffused morning light with drifting mist"),
    ("blue-hour", "calm blue hour twilight with a glowing horizon"),
    ("sunset", "vivid sunset with dramatic orange and purple clouds"),
    ("overcast", "soft moody overcast light with rich muted colors"),
    ("moonlight", "gentle moonlight under a clear starry sky"),
    ("storm-light", "dramatic storm clouds breaking with rays of light"),
]
NATURE_MOODS = ["peaceful and serene", "majestic and awe-inspiring", "quiet and dreamy", "fresh and vibrant"]
NATURE_SUFFIX = "photorealistic, ultra detailed, sharp focus, rich natural colors, 8k wallpaper"

# -------------------------------------------------------------------- space
SPACE_SUBJECTS = [
    ("pillar-nebula", "towering pillar of cosmic gas and dust in a nebula, wispy glowing structures lit from within"),
    ("ringed-planet", "giant ringed gas planet with sharp detailed rings rising above a barren cratered moon"),
    ("milky-way-ridge", "Milky Way galaxy arching over a silhouetted mountain ridge with glowing dust lanes"),
    ("spiral-galaxy", "spiral galaxy with a bright glowing core, curling arms and dark dust lanes"),
    ("planet-horizon", "curved horizon of a blue planet seen from orbit with a thin glowing atmosphere"),
    ("black-hole", "black hole with a glowing accretion disk and strong gravitational lensing"),
    ("twin-moons", "alien ocean world with two large moons hanging low over calm dark water"),
    ("star-cluster", "dense glittering star cluster with colorful stars of many sizes"),
    ("aurora-planet", "planet with shimmering auroras over its poles seen from a nearby moon"),
    ("comet-sky", "bright comet with a long ion tail crossing a deep starry sky"),
    ("crescent-planet", "crescent planet lit by a distant sun with a delicate atmospheric glow"),
    ("supernova-remnant", "expanding supernova remnant with delicate filaments of glowing gas"),
]
SPACE_PALETTES = [
    ("blue-teal", "deep blue and teal colors"),
    ("violet-magenta", "rich violet and magenta colors"),
    ("gold-amber", "warm gold and amber tones"),
    ("emerald", "emerald green and cyan hues"),
    ("crimson", "crimson and deep orange glow"),
    ("icy-white", "icy white and pale blue tones"),
    ("purple-pink", "soft purple and pink colors"),
]
SPACE_DETAILS = [
    "thousands of sharp stars", "subtle cosmic dust", "faint distant galaxies", "gentle star glow",
]
SPACE_SUFFIX = "cinematic space photography, ultra detailed, 8k wallpaper"


# ------------------------------------------------------------------ history
def load_history():
    if HISTORY.exists():
        return set(HISTORY.read_text(encoding="utf-8").split())
    return set()


def save_history(keys):
    HISTORY.parent.mkdir(parents=True, exist_ok=True)
    HISTORY.write_text("\n".join(sorted(keys)) + "\n", encoding="utf-8")


def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")


# ----------------------------------------------------------------- building
def build(category, kind, used, rng):
    """Return (name, prompt) for one new image, or None if every combination is used."""
    if category == "nature":
        combos = [(s, v) for s in NATURE_SUBJECTS for v in NATURE_LIGHTS]
    else:
        combos = [(s, v) for s in SPACE_SUBJECTS for v in SPACE_PALETTES]
    rng.shuffle(combos)
    for subject, variant in combos:
        name = f"{subject[0]}-{variant[0]}"
        key = f"{category}/{kind}/{name}"
        if key in used:
            continue
        used.add(key)
        if category == "nature":
            parts = [subject[1], variant[1], rng.choice(NATURE_MOODS), COMPOSITION[kind], NATURE_SUFFIX]
        else:
            parts = [subject[1], variant[1], rng.choice(SPACE_DETAILS), COMPOSITION[kind], SPACE_SUFFIX]
        return name, ", ".join(parts)
    return None


def make_batch(count, save=True):
    """Make `count` prompts, cycling through the four sets. Returns a list of dicts."""
    rng = random.Random()
    used = load_history()
    jobs = []
    for i in range(count):
        category, kind = SETS[i % len(SETS)]
        made = build(category, kind, used, rng)
        if made:
            jobs.append({"category": category, "kind": kind, "name": made[0], "prompt": made[1]})
    if save:
        save_history(used)
    return jobs


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    for job in make_batch(n, save=False):
        print(f"[{job['category']}/{job['kind']}] {job['name']}")
        print(job["prompt"])
        print()
