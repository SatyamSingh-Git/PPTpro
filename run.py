#!/usr/bin/env python
"""
DeckForge launcher.

  python run.py            # http://127.0.0.1:8000
  python run.py --port 9000

Everything (code, data, exports) stays inside e:\\PPT.
Set ANTHROPIC_API_KEY in your environment for Claude-quality generation;
without it, the built-in deterministic generator is used.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "server"))


def _port_owner(port: int) -> str:
    """Best-effort: who is holding `port`? Returns 'PID 1234 (python.exe)' or ''."""
    try:
        import subprocess
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True,
                             text=True, timeout=5).stdout
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 5 and parts[1].endswith(f":{port}") and parts[3] == "LISTENING":
                pid = parts[4]
                try:
                    name = subprocess.run(
                        ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV", "/NH"],
                        capture_output=True, text=True, timeout=5).stdout.split(",")[0].strip('"')
                except Exception:  # noqa: BLE001
                    name = "?"
                return f"PID {pid} ({name})"
    except Exception:  # noqa: BLE001
        pass
    return ""


def _free_port(host: str, want: int, tries: int = 6) -> tuple[int, str]:
    """First free port in [want, want+tries); also report who holds `want`."""
    import socket
    holder = ""
    for i in range(tries):
        port = want + i
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind((host, port))
                return port, holder
            except OSError:
                if port == want:
                    holder = _port_owner(port)
    return want, holder  # let uvicorn surface the bind error


def main() -> int:
    ap = argparse.ArgumentParser(description="Run the DeckForge web app.")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--reload", action="store_true",
                    help="auto-reload on code changes (or set DECKFORGE_RELOAD=1)")
    args = ap.parse_args()

    import os
    reload_on = args.reload or os.environ.get("DECKFORGE_RELOAD", "").strip() in ("1", "true", "yes")

    port, holder = _free_port(args.host, args.port)
    if port != args.port:
        who = f" by {holder}" if holder else ""
        print(f"\n  !! port {args.port} is in use{who} -> using {port} instead")
        if holder:
            print(f"     (to free it:  taskkill /PID {holder.split()[1]} /F)")

    import uvicorn
    mode = "  [auto-reload]" if reload_on else ""
    print(f"\n  DeckForge -> http://{args.host}:{port}{mode}\n")
    uvicorn.run("app:app", host=args.host, port=port, reload=reload_on,
                reload_dirs=[str(ROOT / "server"), str(ROOT / "deckforge")] if reload_on else None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
