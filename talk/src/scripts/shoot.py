"""Render the talk with headless Chrome:  py -I talk/src/scripts/shoot.py [slide ...] [--all-steps] [--size 1920x1080]

Default: every slide at its final build. --all-steps: every build of every slide.
Writes PNGs and DOM dumps to talk/src/data/shots/ (git-ignored) and prints script errors and overflow per frame,
as recorded by the engine's self-check (data-errors, data-overflow, data-lines on <body>). Exit code 1 if any frame fails.
"""
import argparse
import os
import queue
import re
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

TALK = Path(__file__).resolve().parents[2]
CHROME = (os.environ.get("CHROME") or shutil.which("google-chrome") or shutil.which("chrome")
          or shutil.which("chromium") or r"C:\Program Files\Google\Chrome\Application\chrome.exe")
WORKERS = 6
PROFILES = Path(os.environ.get("CHROME_PROFILES", TALK / "src" / "data" / "shots" / "profiles"))
free = queue.Queue()
for k in range(WORKERS):
    free.put(PROFILES / f"talk-shoot-{k}")


def slides_and_steps():
    """Slide count and the number of builds per slide, read from the deck in headless Chrome."""
    html = (TALK / "talk.html").read_text(encoding="utf-8")
    return len(re.findall(r'<section class="slide"', html))


def shoot(i, step, size, out):
    url = (TALK / "talk.html").as_uri() + f"#v{i}s{step}"
    png = out / f"s{i:02d}_step{step}.png"
    w, h = size.split("x")
    prof = free.get()
    try:
        base = [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--mute-audio", f"--window-size={w},{h}",
                "--virtual-time-budget=6000", "--run-all-compositor-stages-before-draw", f"--user-data-dir={prof}",
                "--disable-extensions", "--disable-default-apps", "--no-first-run"]
        png.unlink(missing_ok=True)
        image = subprocess.run(base + [f"--screenshot={png}", url], capture_output=True, timeout=120)
        capture = subprocess.run(base + ["--dump-dom", url], capture_output=True, timeout=120, text=True, encoding="utf-8")
        if image.returncode or capture.returncode or not png.is_file():
            return i, step, png, "Chrome did not render the frame"
        dom = capture.stdout
    finally:
        free.put(prof)
    (out / f"s{i:02d}_step{step}.dom.html").write_text(dom, encoding="utf-8")
    err = re.search(r'data-errors="([^"]*)"', dom)
    ovf = re.search(r'data-overflow="([^"]*)"', dom)
    lines = re.search(r'data-lines="([^"]*)"', dom)
    if not ovf:
        return i, step, png, "Deck layout check did not run"
    msg = (err.group(1) if err else "") + ((" OVERFLOW " + ovf.group(1)) if ovf and ovf.group(1) else "")
    if lines and int(lines.group(1)) > 2:
        msg += f" HEADLINE {lines.group(1)} lines"
    return i, step, png, msg


def max_steps():
    """Builds per slide: the deck exposes DECK.maxStep; read it once from a DOM dump with a tiny probe page."""
    probe = TALK / "src" / "data" / "shots" / "_probe.html"
    html = (TALK / "talk.html").read_text(encoding="utf-8").replace(
        "</body>", "<script>setTimeout(()=>{document.body.setAttribute('data-steps',"
        "Array.from({length:DECK.count},(_,i)=>DECK.maxStep(i)).join(','))},300)</script></body>")
    probe.write_text(html, encoding="utf-8")
    prof = free.get()
    try:
        dom = subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--virtual-time-budget=3000", f"--user-data-dir={prof}",
                              "--disable-extensions", "--no-first-run", "--dump-dom", probe.as_uri() + "#v1s0"],
                             capture_output=True, timeout=120, text=True, encoding="utf-8").stdout
    finally:
        free.put(prof)
        probe.unlink(missing_ok=True)
    if err := re.search(r'data-errors="([^"]+)"', dom):
        raise RuntimeError(f"Deck script failed: {err.group(1)}")
    steps = re.search(r'data-steps="([^"]+)"', dom)
    if not steps:
        raise RuntimeError("Chrome did not report the slide builds")
    return [int(x) for x in steps.group(1).split(",")]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slides", nargs="*", type=int)
    ap.add_argument("--all-steps", action="store_true")
    ap.add_argument("--size", default="1920x1080")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    out = TALK / "src" / "data" / "shots"
    out.mkdir(parents=True, exist_ok=True)
    steps = max_steps()
    ids = a.slides or list(range(1, len(steps) + 1))
    jobs = [(i, s) for i in ids for s in (range(steps[i - 1] + 1) if a.all_steps else [steps[i - 1]])]
    bad = 0
    with ThreadPoolExecutor(WORKERS) as ex:
        for i, s, png, msg in ex.map(lambda j: shoot(j[0], j[1], a.size, out), jobs):
            bad += bool(msg)
            print(f"slide {i:2d} step {s}  {'FAIL ' + msg if msg else 'ok'}  {png.name}")
    print(f"{len(jobs) - bad}/{len(jobs)} frames ok")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
