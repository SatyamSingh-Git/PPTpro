"""
Visual regression harness — the safety net for renderer changes.

One representative slide per archetype x 4 formats (wide/classic/square/story)
-> headless-Chrome screenshots -> pixel-diff against committed baselines.

  python tools/visreg.py run --baseline   # (re)create the baselines
  python tools/visreg.py run              # check current renderer vs baselines

Exit code 0 = all within tolerance; 1 = regressions (see tools/visreg/report.txt
and the *_diff.png images). Requires Pillow + Chrome; the shot loop drives one
Chrome process over CDP via tools/visreg_shoot.js (no npm deps).
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "server"))

VISDIR = ROOT / "tools" / "visreg"
WORK = VISDIR / "work"          # generated html + fresh shots
BASE = VISDIR / "baseline"      # committed reference shots
FORMATS = ["wide", "classic", "square", "story"]
TOLERANCE = 0.012               # fraction of pixels allowed to differ (anti-aliasing wiggle)

CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]


# ── representative content per archetype (deterministic, exercises the layout) ──
def sample_slides() -> list[tuple[str, dict]]:
    return [
        ("cover", {"kicker": "VISREG", "title": "A representative cover title", "subtitle": "Stable subtitle for diffing.", "footer": "footer"}),
        ("section", {"num": "01", "title": "Section divider", "subtitle": "A steady subtitle."}),
        ("agenda", {"kicker": "Agenda", "title": "What's inside", "items": ["First point", "Second point", "Third point", "Fourth point"]}),
        ("kpi", {"kicker": "Metrics", "title": "The numbers hold", "items": [
            {"value": "42%", "label": "Growth", "delta": "8%", "up": True},
            {"value": "3.1x", "label": "ROI"}, {"value": "12k", "label": "Users"}], "caption": "Source: internal"}),
        ("stat", {"kicker": "The stat", "value": "73%", "context": "Of teams report the effect within one quarter.", "caption": "Survey, n=200"}),
        ("bento", {"kicker": "Pillars", "title": "Four pillars", "tiles": [
            {"icon": "target", "title": "Focus", "body": "One idea per slide keeps it scannable."},
            {"icon": "zap", "title": "Speed", "body": "From prompt to deck in a minute."},
            {"icon": "shield", "title": "Trust", "body": "Citations and fact-checks built in."},
            {"icon": "layers", "title": "Depth", "body": "Editable all the way down."}]}),
        ("comparison", {"kicker": "Versus", "title": "Why this wins", "columns": ["", "Us", "Them"], "highlight": 1,
                        "rows": [["Speed", True, False], ["Editable", True, "Partial"], ["Price", "Free", "$$$"]]}),
        ("process", {"kicker": "How", "title": "Three steps", "steps": [
            {"title": "Start", "body": "Stand it up."}, {"title": "Build", "body": "Ship the core."},
            {"title": "Scale", "body": "Roll it out."}]}),
        ("timeline", {"kicker": "Roadmap", "title": "The year ahead", "events": [
            {"date": "Q1", "title": "Alpha", "body": "First users."}, {"date": "Q2", "title": "Beta", "body": "Open up."},
            {"date": "Q3", "title": "GA", "body": "Launch."}]}),
        ("funnel", {"kicker": "Pipeline", "title": "Conversion", "stages": [
            {"label": "Visitors", "value": "10k"}, {"label": "Signups", "value": "2k"}, {"label": "Paying", "value": "400"}]}),
        ("pyramid", {"kicker": "Strategy", "title": "The stack", "layers": [
            {"title": "Vision", "body": "Where we go."}, {"title": "Strategy", "body": "How we get there."},
            {"title": "Execution", "body": "What we do daily."}]}),
        ("cycle", {"kicker": "Flywheel", "title": "The loop", "steps": [
            {"title": "Attract", "body": "Content"}, {"title": "Convert", "body": "Trials"},
            {"title": "Delight", "body": "Support"}, {"title": "Refer", "body": "Word of mouth"}]}),
        ("diagram", {"kicker": "Concept", "title": "The hub", "diagram": "hub", "center": "Core idea", "items": [
            {"label": "North"}, {"label": "East"}, {"label": "South"}, {"label": "West"}]}),
        ("chart", {"kicker": "Data", "title": "Quarterly revenue", "chart": "bar",
                   "cats": ["Q1", "Q2", "Q3", "Q4"], "values": [40, 55, 71, 86], "fmt": "{:,.0f}", "caption": "Illustrative"}),
        ("dashboard", {"kicker": "KPIs", "title": "At a glance", "tiles": [
            {"label": "MRR", "value": "$42k", "delta": "8%", "up": True, "kind": "line", "spark": [3, 4, 5, 6, 7]},
            {"label": "Churn", "value": "2.1%", "kind": "bar", "spark": [5, 4, 4, 3, 2]},
            {"label": "NPS", "value": "61", "target": "70"}], "caption": "Live"}),
        ("table", {"kicker": "Detail", "title": "The table", "columns": [{"label": "Item"}, {"label": "A"}, {"label": "B"}],
                   "rows": [["Row one", "1", "2"], ["Row two", "3", "4"]]}),
        ("gantt", {"kicker": "Plan", "title": "Timeline", "scale": {"start": "2026-01-01", "end": "2026-06-30", "unit": "month"},
                   "tasks": [{"label": "Design", "start": "2026-01-01", "end": "2026-02-15"},
                             {"label": "Build", "start": "2026-02-01", "end": "2026-05-01"},
                             {"label": "Launch", "start": "2026-05-01", "end": "2026-06-01", "milestone": True}]}),
        ("split", {"kicker": "How it works", "title": "Two halves", "body": ["Point one stands alone.", "Point two adds detail."],
                   "visual": {"kind": "stack", "items": [{"icon": "code", "title": "Base", "sub": "Foundation", "tag": "ONE"},
                                                          {"icon": "zap", "title": "Core", "sub": "Engine", "tag": "TWO"}]}}),
        ("pricing", {"kicker": "Pricing", "title": "Plans", "plans": [
            {"name": "Starter", "price": "$9", "period": "/mo", "features": ["One", "Two"], "cta": "Start"},
            {"name": "Pro", "price": "$29", "period": "/mo", "features": ["One", "Two", "Three"], "featured": True, "cta": "Go"}]}),
        ("quote", {"quote": "A stable quote line\nfor the diff.", "attribution": "— Visreg"}),
        ("cta", {"kicker": "Next", "title": "Call to action", "subtitle": "One clear ask.", "button": "Do it"}),
    ]


def find_chrome() -> str:
    for c in CHROME_CANDIDATES:
        if Path(c).exists():
            return c
    raise SystemExit("no Chrome/Edge found for screenshots")


def gen_html() -> list[dict]:
    """Write one single-slide HTML per archetype x format; return the manifest."""
    from deckforge import get_theme
    from deckforge.schema import Deck, Slide
    from deckforge.html_render import render_html
    theme = get_theme("midnight")
    WORK.mkdir(parents=True, exist_ok=True)
    for old in WORK.glob("*.html"):
        old.unlink()
    manifest = []
    for arch, content in sample_slides():
        for fmt in FORMATS:
            d = Deck(title="visreg", theme_key="midnight", slides=[Slide(archetype=arch, content=content)])
            d.format = fmt
            name = f"{arch}_{fmt}"
            (WORK / f"{name}.html").write_text(render_html(d, theme), encoding="utf-8")
            manifest.append({"name": name, "file": str(WORK / f"{name}.html")})
    (WORK / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return manifest


def shoot() -> None:
    """Drive one headless Chrome over CDP through every manifest entry."""
    chrome = find_chrome()
    prof = VISDIR / "_prof"
    shutil.rmtree(prof, ignore_errors=True)
    proc = subprocess.Popen([chrome, "--headless=new", "--remote-debugging-port=9777",
                             f"--user-data-dir={prof}", "--no-first-run", "--hide-scrollbars",
                             "--window-size=1320,840", "about:blank"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        time.sleep(3)
        r = subprocess.run(["node", str(ROOT / "tools" / "visreg_shoot.js")],
                           capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            raise SystemExit(f"shoot failed:\n{r.stdout}\n{r.stderr}")
        print(r.stdout.strip())
    finally:
        proc.kill()
        shutil.rmtree(prof, ignore_errors=True)


def compare() -> int:
    from PIL import Image, ImageChops
    fails, lines = [], []
    shots = sorted(WORK.glob("*.png"))
    if not shots:
        raise SystemExit("no shots — run the shoot step first")
    for shot in shots:
        ref = BASE / shot.name
        if not ref.exists():
            lines.append(f"NEW   {shot.name} (no baseline)")
            continue
        a, b = Image.open(ref).convert("RGB"), Image.open(shot).convert("RGB")
        if a.size != b.size:
            b = b.resize(a.size)
        diff = ImageChops.difference(a, b).convert("L")
        bad = sum(1 for px in diff.getdata() if px > 24)        # ignore AA-level noise
        frac = bad / (a.size[0] * a.size[1])
        if frac > TOLERANCE:
            fails.append(shot.name)
            diff.save(WORK / f"{shot.stem}_diff.png")
            lines.append(f"FAIL  {shot.name}  {frac:.2%} pixels differ")
        else:
            lines.append(f"ok    {shot.name}  {frac:.2%}")
    (VISDIR / "report.txt").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(l for l in lines if not l.startswith("ok")) or "all ok")
    print(f"\n{len(shots) - len(fails)}/{len(shots)} within tolerance — report: tools/visreg/report.txt")
    return 1 if fails else 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["run", "gen", "shoot", "check", "baseline"])
    ap.add_argument("--baseline", action="store_true", help="with `run`: promote shots to baselines")
    args = ap.parse_args()
    if args.cmd in ("run", "gen"):
        n = len(gen_html())
        print(f"generated {n} pages")
        if args.cmd == "gen":
            return 0
    if args.cmd in ("run", "shoot"):
        shoot()
        if args.cmd == "shoot":
            return 0
    if args.cmd == "baseline" or (args.cmd == "run" and args.baseline):
        BASE.mkdir(parents=True, exist_ok=True)
        for old in BASE.glob("*.png"):
            old.unlink()
        n = 0
        for shot in WORK.glob("*.png"):
            if shot.stem.endswith("_diff"):
                continue
            shutil.copy2(shot, BASE / shot.name)
            n += 1
        print(f"baseline updated: {n} shots")
        return 0
    return compare()


if __name__ == "__main__":
    sys.exit(main())
