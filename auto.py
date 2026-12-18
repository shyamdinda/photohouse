#!/usr/bin/env python3
"""
PhotoHouse automatic image maker. You do NOT need to edit this file.

Makes prompts, creates the images with your ComfyUI setup (C:\\stockbot\\generate.py), names them and
files them into   pending\\<category>\\[<sub-category>\\]<phone|desktop>\\
Then you open review.py in the browser and Approve / Reject.

Usage (run inside the website folder, ComfyUI must be open):
    python auto.py 8                     make 8 images with automatic prompts, then stop
    python auto.py loop                  keep making images; waits when too many are pending
    python auto.py file my_prompts.txt   make images from YOUR OWN prompts

Your own prompts: one prompt per line in a text file.
    category kind | file-name | prompt
    category kind | prompt                      (the file name is taken from the first words)
  category = a category from categories.txt, or  category/sub-category  (like  nature/mountains)
  kind     = phone, desktop, or  both  (both makes the same idea twice: tall and wide)
"""
import os
import re
import shutil
import sys
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
STOCKBOT_DIR = os.environ.get("STOCKBOT_DIR", r"C:\stockbot")
PENDING = BASE_DIR / "pending"
MAX_PENDING = 40       # in loop mode, wait while this many images are waiting for review
WAIT_SECONDS = 120     # how long to wait before checking again
MAX_FAILS_IN_ROW = 3   # stop after this many errors in a row

sys.path.insert(0, STOCKBOT_DIR)
sys.path.insert(0, str(BASE_DIR))

if not (Path(STOCKBOT_DIR) / "generate.py").is_file():
    sys.exit(f"generate.py was not found in {STOCKBOT_DIR}\n"
             "If your stockbot folder is somewhere else, change the STOCKBOT_DIR line at the top of auto.py.")
try:
    from generate import generate, SIZES
except ImportError as exc:
    sys.exit(f"generate.py was found but could not be loaded: {exc}\n"
             "If the message mentions 'requests', run:  pip install requests")
import promptgen
from config import IMAGE_EXTS, load_categories, make_preview

SIZE_FOR_KIND = {"phone": SIZES["P"], "desktop": SIZES["L"]}


def pending_count():
    return sum(1 for p in PENDING.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS)


def make_one(job):
    """Generate one image and move it into the right pending folder."""
    size = SIZE_FOR_KIND[job["kind"]]
    where = job["category"] + ("/" + job["sub"] if job.get("sub") else "")
    print(f"\n[{where}/{job['kind']}] {job['name']}  ({size[0]}x{size[1]})")
    made = generate(job["prompt"], name=job["name"], size=size)
    folder = PENDING / job["category"]
    if job.get("sub"):
        folder = folder / job["sub"]
    folder = folder / job["kind"]
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{job['name']}.png"
    n = 2
    while dest.exists():
        dest = folder / f"{job['name']}-{n}.png"
        n += 1
    shutil.move(made, str(dest))
    try:
        make_preview(dest)  # so the review page opens fast
    except Exception:
        pass
    print("  saved:", dest)


def run_jobs(jobs):
    """Returns False if we should stop (too many errors)."""
    fails = 0
    for job in jobs:
        try:
            make_one(job)
            fails = 0
        except SystemExit as exc:  # generate.py exits when ComfyUI is not running
            print("  Stopped:", exc)
            return False
        except Exception as exc:
            fails += 1
            print("  Error:", exc)
            if fails >= MAX_FAILS_IN_ROW:
                print("Too many errors in a row. Stopping.")
                return False
            time.sleep(10)
    return True


def load_file_jobs(path):
    """Read your own prompts from a text file. Returns a list of jobs."""
    categories = load_categories()
    jobs = []
    file = Path(path)
    if not file.is_absolute() and not file.exists():
        file = BASE_DIR / path
    if not file.is_file():
        sys.exit(f"Prompt file not found: {path}")
    for number, line in enumerate(file.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = [p.strip() for p in line.split("|")]
        head = parts[0].lower().split()
        problem = None
        if len(parts) not in (2, 3) or len(head) != 2:
            problem = "use  category kind | file-name | prompt"
        else:
            where, kind = head
            cat, _, sub = where.partition("/")
            if cat not in categories:
                problem = f"category '{cat}' is not in categories.txt (add it there first)"
            elif sub and sub not in categories[cat].subs:
                problem = f"sub-category '{sub}' is not under '{cat}' in categories.txt"
            elif categories[cat].status != "on":
                problem = f"category '{cat}' is {categories[cat].status.upper()} in categories.txt (set STATUS: ON to make images)"
            elif sub and categories[cat].subs[sub].status != "on":
                problem = f"sub-category '{sub}' is {categories[cat].subs[sub].status.upper()} in categories.txt"
            elif kind not in ("phone", "desktop", "both"):
                problem = "kind must be phone, desktop or both"
        if problem:
            print(f"  skipped line {number}: {problem}")
            continue
        prompt = parts[-1]
        raw_name = parts[1] if len(parts) == 3 else " ".join(prompt.split()[:5])
        name = re.sub(r"[^a-z0-9]+", "-", raw_name.lower()).strip("-") or "image"
        kinds = ["phone", "desktop"] if kind == "both" else [kind]
        for k in kinds:
            text = f"{prompt}, {promptgen.COMPOSITION[k]}" if kind == "both" else prompt
            jobs.append({"category": cat, "sub": sub or None, "kind": k, "name": name, "prompt": text})
    return jobs


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "8"
    if arg == "file":
        if len(sys.argv) < 3:
            sys.exit("Use:  python auto.py file my_prompts.txt")
        jobs = load_file_jobs(sys.argv[2])
        if not jobs:
            sys.exit("No usable prompts found in the file.")
        print(f"{len(jobs)} images to make.")
        run_jobs(jobs)
        print(f"\nDone. {pending_count()} images are waiting for review (run review.py).")
    elif arg == "loop":
        print("Loop mode. Every category takes its turn. Press Ctrl+C to stop.")
        for line in promptgen.describe():
            print(line)
        while True:
            waiting = pending_count()
            if waiting >= MAX_PENDING:
                print(f"{waiting} images are waiting for review. Checking again in {WAIT_SECONDS}s...")
                time.sleep(WAIT_SECONDS)
                continue
            jobs = promptgen.make_batch(4)
            if not jobs:
                sys.exit("No prompt ideas left. Add more 'idea:' lines in categories.txt, or use  python auto.py file my_prompts.txt")
            if not run_jobs(jobs):
                return
    else:
        try:
            count = int(arg)
            for line in promptgen.describe():
                print(line)
        except ValueError:
            sys.exit("Use:  python auto.py 8   or   python auto.py loop   or   python auto.py file my_prompts.txt")
        jobs = promptgen.make_batch(count)
        if not jobs:
            sys.exit("No prompt ideas available. Add 'idea:' lines in categories.txt, or use  python auto.py file my_prompts.txt")
        run_jobs(jobs)
        print(f"\nDone. {pending_count()} images are waiting for review (run review.py).")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
