"""
Phase 5 — Data binding (the "your data" half of trust).

A chart can carry a `bind` spec; at render/export time the numbers are COMPUTED
from a stored dataset — never authored by the model (BUILD_PLAN failure #1). The
chart also gets an automatic "Source: <dataset>" citation.

  bind = {
    "dataset": "<id>", "x": "<column>", "y": "<column>",
    "agg": "none|sum|mean|count",   # how to aggregate y within each x
    "sort": "none|asc|desc", "limit": 12
  }

Datasets are CSV uploaded into server/data/datasets (inside e:\\PPT). This is the
local stand-in for the Sheets/DB/API connectors in the full plan; the binding
contract is identical, so adding a connector later only changes the loader.
"""
from __future__ import annotations

import csv
import io
import json
import re
import time
import uuid
from urllib.parse import urlparse

from ir import DeckIR
from store import DATA_DIR

DATASETS_DIR = DATA_DIR / "datasets"
DATASETS_DIR.mkdir(parents=True, exist_ok=True)


# ---- dataset store ---------------------------------------------------------
def parse_csv(text: str, name: str) -> dict:
    """CSV text → a dataset dict {id, name, columns, rows}."""
    reader = csv.reader(io.StringIO(text))
    rows = [r for r in reader if any(c.strip() for c in r)]
    if not rows:
        raise ValueError("CSV is empty")
    header = [c.strip() or f"col{i+1}" for i, c in enumerate(rows[0])]
    data = [r + [""] * (len(header) - len(r)) for r in rows[1:]]  # pad short rows
    data = [r[:len(header)] for r in data]                        # trim long rows
    return {"id": uuid.uuid4().hex[:12], "name": name or "dataset",
            "columns": header, "rows": data}


def save_dataset(ds: dict) -> str:
    ds.setdefault("id", uuid.uuid4().hex[:12])
    (DATASETS_DIR / f"{ds['id']}.json").write_text(
        json.dumps(ds, ensure_ascii=False), encoding="utf-8")
    return ds["id"]


def get_dataset(ds_id: str) -> dict | None:
    p = DATASETS_DIR / f"{ds_id}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def list_datasets() -> list[dict]:
    out = []
    for p in DATASETS_DIR.glob("*.json"):
        try:
            ds = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        out.append({"id": ds["id"], "name": ds.get("name", "dataset"),
                    "columns": ds.get("columns", []), "rows": len(ds.get("rows", [])),
                    "source": (ds.get("source") or {}).get("type", "csv"),
                    "url": (ds.get("source") or {}).get("url", ""),
                    "updated": ds.get("updated", 0)})
    return out


def delete_dataset(ds_id: str) -> bool:
    p = DATASETS_DIR / f"{ds_id}.json"
    if p.exists():
        p.unlink()
        return True
    return False


# ---- live sources (URL snapshot) -------------------------------------------
# A dataset may carry `source` = {"type":"url","url":...}; it can then be
# REFRESHED (re-fetched). The loader is format-agnostic (CSV / JSON / HTML table)
# and provider-agnostic — adding Sheets-API/Excel/connectors later only adds a
# branch here, the bind contract is unchanged.
def _sheets_csv_url(url: str) -> str:
    """Rewrite a normal Google Sheets URL to its CSV export endpoint."""
    m = re.search(r"docs\.google\.com/spreadsheets/d/([\w-]+)", url)
    if not m or "format=csv" in url or "out:csv" in url:
        return url
    gid = ""
    g = re.search(r"[#&]gid=(\d+)", url)
    if g:
        gid = f"&gid={g.group(1)}"
    return f"https://docs.google.com/spreadsheets/d/{m.group(1)}/export?format=csv{gid}"


def _json_to_table(text: str) -> tuple[list[str], list[list[str]]]:
    data = json.loads(text)
    if isinstance(data, dict):
        for k in ("data", "rows", "results", "items", "records", "values"):
            if isinstance(data.get(k), list):
                data = data[k]
                break
        else:
            data = [data]
    if not isinstance(data, list) or not data:
        raise ValueError("no tabular JSON found")
    if isinstance(data[0], dict):
        cols: list[str] = []
        for row in data:
            if isinstance(row, dict):
                for k in row:
                    if str(k) not in cols:
                        cols.append(str(k))
        rows = [[("" if r.get(c) is None else str(r.get(c))) for c in cols]
                for r in data if isinstance(r, dict)]
        return cols, rows
    if isinstance(data[0], list):                       # array-of-arrays
        return [str(c) for c in data[0]], [[str(x) for x in r] for r in data[1:]]
    raise ValueError("unrecognised JSON shape")


def _html_to_table(html: str) -> tuple[list[str], list[list[str]]]:
    m = re.search(r"(?is)<table.*?</table>", html)
    if not m:
        raise ValueError("no <table> found on the page")
    rows: list[list[str]] = []
    for rm in re.finditer(r"(?is)<tr.*?</tr>", m.group(0)):
        cells = re.findall(r"(?is)<t[hd][^>]*>(.*?)</t[hd]>", rm.group(0))
        cells = [re.sub(r"\s+", " ", re.sub(r"(?s)<[^>]+>", " ", c)).strip() for c in cells]
        if any(cells):
            rows.append(cells)
    if not rows:
        raise ValueError("table had no rows")
    return rows[0], rows[1:]


def _detect_fmt(text: str, url: str) -> str:
    head = text.lstrip()[:1]
    low = url.lower().split("?")[0]
    if low.endswith(".json") or head in ("{", "["):
        return "json"
    if low.endswith((".html", ".htm")) or re.search(r"(?i)<table[\s>]", text[:5000]):
        return "html"
    return "csv"


def load_url(url: str) -> tuple[list[str], list[list[str]]]:
    """Fetch a URL (SSRF-guarded) and parse it into (columns, rows)."""
    from branding import _fetch                          # guards via _assert_public
    real = _sheets_csv_url(url.strip())
    text = _fetch(real, cap=4_000_000)
    fmt = _detect_fmt(text, real)
    if fmt == "json":
        cols, rows = _json_to_table(text)
    elif fmt == "html":
        cols, rows = _html_to_table(text)
    else:
        ds = parse_csv(text, "x")
        cols, rows = ds["columns"], ds["rows"]
    if not cols:
        raise ValueError("could not find any columns")
    rows = [(list(r) + [""] * (len(cols) - len(r)))[:len(cols)] for r in rows]
    return cols, rows


def _name_from_url(url: str) -> str:
    host = (urlparse(url).hostname or "url").replace("www.", "")
    return host[:40]


def from_url(url: str, name: str = "") -> dict:
    cols, rows = load_url(url)
    return {"id": uuid.uuid4().hex[:12], "name": name.strip() or _name_from_url(url),
            "columns": cols, "rows": rows,
            "source": {"type": "url", "url": url.strip()}, "updated": time.time()}


def refresh(ds_id: str) -> dict | None:
    ds = get_dataset(ds_id)
    if not ds:
        return None
    src = ds.get("source") or {}
    if src.get("type") != "url" or not src.get("url"):
        return ds                                       # nothing to refresh (static CSV)
    cols, rows = load_url(src["url"])
    ds["columns"], ds["rows"], ds["updated"] = cols, rows, time.time()
    save_dataset(ds)
    return ds


def refresh_all() -> list[str]:
    """Re-pull every URL-backed dataset. Returns human-readable notes."""
    notes = []
    for meta in list_datasets():
        if meta.get("source") != "url":
            continue
        try:
            ds = refresh(meta["id"])
            notes.append(f"{meta['name']}: refreshed {len(ds['rows'])} rows")
        except Exception as e:  # noqa: BLE001
            notes.append(f"{meta['name']}: refresh failed ({e})")
    return notes


# ---- compute ---------------------------------------------------------------
def _num(x) -> float:
    if isinstance(x, (int, float)):
        return float(x)
    s = str(x).strip().replace(",", "").replace("%", "")
    try:
        return float(s)
    except ValueError:
        return 0.0


def _compute_series(ds: dict, bind: dict) -> tuple[list[str], list[float]]:
    cols = ds["columns"]
    try:
        xi = cols.index(bind["x"])
        yi = cols.index(bind["y"])
    except (ValueError, KeyError):
        raise ValueError("bound column not found in dataset")

    agg = bind.get("agg", "none")
    pairs: list[tuple[str, float]] = []
    if agg in ("sum", "mean", "count"):
        groups: dict[str, list[float]] = {}
        for r in ds["rows"]:
            key = str(r[xi])
            groups.setdefault(key, []).append(_num(r[yi]))
        for k, vals in groups.items():
            if agg == "sum":
                v = sum(vals)
            elif agg == "mean":
                v = sum(vals) / len(vals) if vals else 0.0
            else:  # count
                v = float(len(vals))
            pairs.append((k, round(v, 2)))
    else:  # none — row-by-row
        for r in ds["rows"]:
            pairs.append((str(r[xi]), round(_num(r[yi]), 2)))

    sort = bind.get("sort", "none")
    if sort == "desc":
        pairs.sort(key=lambda kv: -kv[1])
    elif sort == "asc":
        pairs.sort(key=lambda kv: kv[1])

    limit = bind.get("limit") or 12
    pairs = pairs[:limit]
    return [k for k, _ in pairs], [v for _, v in pairs]


def compute_bindings(deck: DeckIR) -> tuple[DeckIR, list[str]]:
    """Resolve every chart `bind` into computed numbers + a source citation.
    Returns (deck, notes). Robust: a broken bind leaves the chart untouched."""
    notes: list[str] = []
    d = deck.model_copy(deep=True)
    for i, sl in enumerate(d.slides, 1):
        if sl.archetype != "chart":
            continue
        bind = sl.content.get("bind")
        if not isinstance(bind, dict) or not bind.get("dataset"):
            continue
        ds = get_dataset(bind["dataset"])
        if not ds:
            notes.append(f"slide {i}: bound dataset not found")
            continue
        c = sl.content
        kind = c.get("chart", "bar")
        try:
            if kind in ("scatter", "bubble"):
                pts = _compute_points(ds, bind, with_size=(kind == "bubble"))
                c["points"] = pts
                n = len(pts)
            else:
                labels, values = _compute_series(ds, bind)
                n = len(values)
                if kind in ("line", "area"):
                    c["labels"], c["values"] = labels, values
                elif kind in ("donut", "pie"):
                    c["segments"] = [{"label": l, "value": v, "color": ""}
                                     for l, v in zip(labels, values)]
                else:  # bar, lollipop, …
                    c["cats"], c["values"] = labels, values
        except ValueError as e:
            notes.append(f"slide {i}: {e}")
            continue
        # automatic citation (provenance) unless the author set one
        if not c.get("caption"):
            src = ds.get("source") or {}
            c["caption"] = f"Source: {ds['name']}" + (" (live)" if src.get("type") == "url" else "")
        notes.append(f"slide {i}: computed {n} points from '{ds['name']}'")
    return d, notes


def _compute_points(ds: dict, bind: dict, with_size: bool = False) -> list[dict]:
    """scatter/bubble: x & y (and optional size 'r') from numeric columns."""
    cols = ds["columns"]
    try:
        xi = cols.index(bind["x"])
        yi = cols.index(bind["y"])
    except (ValueError, KeyError):
        raise ValueError("bound column not found in dataset")
    ri = cols.index(bind["r"]) if (with_size and bind.get("r") in cols) else None
    limit = bind.get("limit") or 40
    pts = []
    for r in ds["rows"][:limit]:
        p = {"x": round(_num(r[xi]), 3), "y": round(_num(r[yi]), 3)}
        if with_size:
            p["r"] = round(_num(r[ri]), 3) if ri is not None else 1.0
        pts.append(p)
    return pts
