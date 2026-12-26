"""
Config & secrets loading (kept inside e:\\PPT).

Loads a local `.env` file so API keys never have to live in the shell. Looks for
`e:\\PPT\\.env` first, then `e:\\PPT\\server\\.env`. Values already present in the
real environment win (we only fill what's missing).

No external dependency (python-dotenv) — a 6-line parser is enough.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env() -> None:
    for p in (ROOT / ".env", ROOT / "server" / ".env"):
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, val = line.split("=", 1)
            key, val = key.strip(), val.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = val
