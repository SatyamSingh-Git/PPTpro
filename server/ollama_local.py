"""
Ollama local-model helper (BYO-provider, the private/offline path).

Ollama speaks two protocols: an OpenAI-compatible one at `/v1` (used by the
orchestrator's normal chat path) and a native one at `/api/*` for model
management. This module wraps the native API for the two things the chat path
can't do: list what's pulled, and pull a model on demand.

Everything is best-effort and degrades to a clear error — a missing/stopped
Ollama daemon never raises past here. No new dependency (urllib only).
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request

import orchestrator

# Curated, presentation-friendly models with human labels + download sizes — the
# offline "what should I pull?" knowledge Presenton bakes in. Not exhaustive; the
# user can pull anything, but these are sensible defaults for deck generation.
SUPPORTED: list[dict] = [
    {"name": "llama3.1",        "label": "Llama 3.1 8B",        "size": "4.7 GB", "good_for": "balanced default"},
    {"name": "llama3.2",        "label": "Llama 3.2 3B",        "size": "2.0 GB", "good_for": "fast / low-RAM"},
    {"name": "qwen2.5:7b",      "label": "Qwen 2.5 7B",         "size": "4.7 GB", "good_for": "strong JSON/structure"},
    {"name": "qwen2.5:14b",     "label": "Qwen 2.5 14B",        "size": "9.0 GB", "good_for": "higher quality"},
    {"name": "gemma2:9b",       "label": "Gemma 2 9B",          "size": "5.4 GB", "good_for": "tidy prose"},
    {"name": "mistral",         "label": "Mistral 7B",          "size": "4.1 GB", "good_for": "fast general"},
    {"name": "deepseek-r1:7b",  "label": "DeepSeek-R1 7B",      "size": "4.7 GB", "good_for": "reasoning"},
    {"name": "phi4",            "label": "Phi-4 14B",           "size": "9.1 GB", "good_for": "compact + capable"},
]


def _native_base() -> str:
    """The native Ollama API root (strip the OpenAI-compat `/v1` suffix)."""
    base = orchestrator.base_for("ollama").rstrip("/")
    return base[:-3].rstrip("/") if base.endswith("/v1") else base


def available() -> bool:
    """Is an Ollama daemon reachable right now?"""
    try:
        with urllib.request.urlopen(_native_base() + "/api/tags", timeout=2) as r:
            return r.status == 200
    except Exception:  # noqa: BLE001
        return False


def list_models() -> list[dict]:
    """Installed models: [{name, size_bytes, modified}]. [] if Ollama is down."""
    try:
        with urllib.request.urlopen(_native_base() + "/api/tags", timeout=5) as r:
            data = json.loads(r.read().decode("utf-8"))
    except Exception:  # noqa: BLE001
        return []
    out = []
    for m in data.get("models", []):
        out.append({"name": m.get("name", ""), "size_bytes": m.get("size", 0),
                    "modified": m.get("modified_at", "")})
    return out


def pull_model(name: str, timeout: int = 1800) -> dict:
    """Pull a model, blocking until done (reads the NDJSON progress stream to the
    end). Returns {ok, name, status|error}. Can take minutes — meant for an
    explicit user action, never the hot generation path."""
    name = (name or "").strip()
    if not name:
        return {"ok": False, "error": "no model name"}
    body = json.dumps({"model": name, "stream": True}).encode("utf-8")
    req = urllib.request.Request(_native_base() + "/api/pull", data=body,
                                 headers={"Content-Type": "application/json"})
    last = ""
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            for raw in r:                      # NDJSON: one status object per line
                line = raw.decode("utf-8", "replace").strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if obj.get("error"):
                    return {"ok": False, "name": name, "error": obj["error"]}
                last = obj.get("status", last)
    except urllib.error.URLError as e:
        return {"ok": False, "name": name, "error": f"Ollama unreachable: {e}"}
    except Exception as e:  # noqa: BLE001
        return {"ok": False, "name": name, "error": str(e)}
    return {"ok": True, "name": name, "status": last or "success"}
