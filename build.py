#!/usr/bin/env python
"""
DeckForge build CLI.

  python build.py                 # build the flagship deck (HTML + PDF + PPTX)
  python build.py --theme aurora  # override the theme
  python build.py --no-pdf        # skip the headless-Chrome PDF step
  python build.py --themes        # list available themes

Outputs land in ./out/.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from deckforge import build_deck, get_theme, list_themes, render_html, render_pptx, validate

OUT = Path(__file__).parent / "out"

_CHROME_CANDIDATES = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
]


def find_browser() -> str | None:
    for c in _CHROME_CANDIDATES:
        if os.path.exists(c):
            return c
    return None


def html_to_pdf(html_path: Path, pdf_path: Path) -> bool:
    browser = find_browser()
    if not browser:
        print("  ! no Chrome/Edge found; skipping PDF")
        return False
    if pdf_path.exists():
        try:
            pdf_path.unlink()
        except OSError:
            pass
    # An isolated --user-data-dir forces a fresh instance: without it, when the
    # user already has Chrome open, the launch attaches to the running process
    # and silently ignores --print-to-pdf. Old --headless prints most reliably.
    profile = Path(tempfile.gettempdir()) / f"deckforge_{uuid.uuid4().hex[:8]}"
    cmd = [
        browser, "--headless", "--disable-gpu", "--no-sandbox",
        "--no-first-run", "--no-default-browser-check",
        f"--user-data-dir={profile}", "--no-pdf-header-footer",
        "--virtual-time-budget=10000",
        f"--print-to-pdf={pdf_path}", html_path.as_uri(),
    ]
    try:
        subprocess.run(cmd, capture_output=True, timeout=120)
    except Exception as e:  # noqa: BLE001
        print(f"  ! PDF render failed: {e}")
        return False
    finally:
        import shutil
        shutil.rmtree(profile, ignore_errors=True)
    return pdf_path.exists() and pdf_path.stat().st_size > 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Build a DeckForge deck.")
    ap.add_argument("--theme", default=None, help="theme key (overrides deck default)")
    ap.add_argument("--no-pdf", action="store_true", help="skip headless-Chrome PDF")
    ap.add_argument("--themes", action="store_true", help="list themes and exit")
    ap.add_argument("--name", default="deckforge", help="output file stem")
    args = ap.parse_args()

    if args.themes:
        print("Themes:", ", ".join(list_themes()))
        return 0

    deck = build_deck()
    theme = get_theme(args.theme or deck.theme_key)
    OUT.mkdir(exist_ok=True)

    print(f"DeckForge: '{deck.title}'  theme={theme.key}  slides={len(deck.slides)}")

    warnings = validate(deck, theme)
    if warnings:
        print(f"\nValidation ({len(warnings)} note{'s' if len(warnings)!=1 else ''}):")
        for w in warnings:
            print("  -", w)
    else:
        print("Validation: clean (no anti-patterns detected).")

    html_path = OUT / f"{args.name}.html"
    html_path.write_text(render_html(deck, theme), encoding="utf-8")
    print(f"\n[html]  {html_path}  ({html_path.stat().st_size//1024} KB)")

    pptx_path = OUT / f"{args.name}.pptx"
    try:
        render_pptx(deck, theme, str(pptx_path))
    except PermissionError:
        alt = OUT / f"{args.name}-new.pptx"
        print(f"  ! {pptx_path.name} is open/locked; writing {alt.name} instead")
        render_pptx(deck, theme, str(alt))
        pptx_path = alt
    print(f"[pptx]  {pptx_path}  ({pptx_path.stat().st_size//1024} KB)  — fully editable")

    if not args.no_pdf:
        pdf_path = OUT / f"{args.name}.pdf"
        if html_to_pdf(html_path, pdf_path):
            print(f"[pdf]   {pdf_path}  ({pdf_path.stat().st_size//1024} KB)")

    print("\nDone. Open the HTML in a browser (arrow keys navigate) or the PPTX in PowerPoint.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
