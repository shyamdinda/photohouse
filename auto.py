#!/usr/bin/env python3
"""
PhotoHouse automatic image maker.

Makes prompts (promptgen.py), creates the images with your ComfyUI setup
(C:\\stockbot\\generate.py), names them and files them into
    pending\\<category>\\<phone|desktop>\\
Then you open review.py in the browser and Approve / Reject.

Usage (run inside the website folder, ComfyUI must be open):
    python auto.py 8        make 8 images and stop
    python auto.py loop     keep making images; waits when too many are pending
"""
import os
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

SIZE_FOR_KIND = {"phone": SIZES["P"], "desktop": SIZES["L"]}


def pending_count():
    return sum(1 for p in PENDING.rglob("*") if p.is_file() and p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"})


def make_one(job):
    """Generate one image and move it into the right pending folder."""
    size = SIZE_FOR_KIND[job["kind"]]
    print(f"\n[{job['category']}/{job['kind']}] {job['name']}  ({size[0]}x{size[1]})")
    made = generate(job["prompt"], name=job["name"], size=size)
    folder = PENDING / job["category"] / job["kind"]
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{job['name']}.png"
    n = 2
    while dest.exists():
        dest = folder / f"{job['name']}-{n}.png"
        n += 1
    shutil.move(made, str(dest))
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


def main():
    arg = sys.argv[1] if len(sys.argv) > 1 else "8"
    if arg == "loop":
        print("Loop mode. Press Ctrl+C to stop.")
        while True:
            waiting = pending_count()
            if waiting >= MAX_PENDING:
                print(f"{waiting} images are waiting for review. Checking again in {WAIT_SECONDS}s...")
                time.sleep(WAIT_SECONDS)
                continue
            jobs = promptgen.make_batch(4)
            if not jobs:
                print("All prompt combinations are used up. Add more subjects in promptgen.py.")
                return
            if not run_jobs(jobs):
                return
    else:
        try:
            count = int(arg)
        except ValueError:
            sys.exit("Use:  python auto.py 8   or   python auto.py loop")
        jobs = promptgen.make_batch(count)
        if not jobs:
            sys.exit("All prompt combinations are used up. Add more subjects in promptgen.py.")
        run_jobs(jobs)
        print(f"\nDone. {pending_count()} images are waiting for review (run review.py).")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
