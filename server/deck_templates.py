"""
Deck → reusable template (the "turn any .pptx into a styled, reusable template"
feature, mapped onto DeckForge's IR instead of React components).

Presenton goes PPTX → HTML → vision, which is lossy. We do better: python-pptx
gives us the EXACT colours, fonts and text directly (deterministic, free), and we
use vision ONLY for what it's good at — classifying each slide's LAYOUT into the
nearest DeckForge archetype. Because the output is plain IR, a template instantly
works across BOTH renderers (HTML + editable PPTX) and every Magic-Resize format —
something the React-template approach structurally can't do.

A DeckTemplate captures:
  * brand   — palette + fonts extracted from the deck (renders on-brand)
  * slides  — the ordered ARCHETYPE sequence + per-slide design overrides
  * fields  — the editable fields per slide with `max` lengths tuned to the
              observed text (Presenton's overflow-guard idea) + anonymised samples

Applying a template to a new prompt regenerates fresh, on-template, on-brand,
fully-editable content. Vision and even the LLM are optional — it degrades to a
deterministic structural+theme extraction and a content reskin.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
import uuid
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from pydantic import BaseModel, Field

import branding
import importer
import orchestrator
from critics import auto_repair
from ir import ARCHETYPE_INFO, BrandKit, DeckIR, SlideIR
from store import DATA_DIR

TEMPLATES_AI_DIR = DATA_DIR / "templates_ai"
TEMPLATES_AI_DIR.mkdir(parents=True, exist_ok=True)

_MAX_SLIDES = 40
# content-specific words that make a template topic-locked → stripped from field
# names/samples so a sales deck becomes a *reusable layout*, not a sales-only one.
_TOPIC_WORDS = re.compile(
    r"\b(revenue|sales|profit|market|customer|client|growth|budget|cost|q[1-4]\s?20\d\d|"
    r"20\d\d|arr|mrr|roi|kpi|churn|pipeline|forecast|acme|inc\.?|llc|corp)\b", re.I)


# ---- model -----------------------------------------------------------------
class TemplateSlide(BaseModel):
    archetype: str
    design: dict = Field(default_factory=dict)     # per-slide visual overrides
    fields: dict = Field(default_factory=dict)     # {name: {max:int, kind:str}}
    sample: dict = Field(default_factory=dict)      # anonymised content (drives preview)
    classified_by: str = "heuristic"               # vision | llm | heuristic


class DeckTemplate(BaseModel):
    id: str = ""
    name: str = "Imported template"
    description: str = ""
    brand: BrandKit | None = None
    theme_key: str = "slate"
    slides: list[TemplateSlide] = Field(default_factory=list)
    source: str = ""
    created: float = 0.0

    def meta(self) -> dict:
        prim = self.brand.palette.primary if self.brand else "#2563EB"
        dark = self.brand.palette.dark if self.brand else False
        return {"id": self.id, "name": self.name, "description": self.description,
                "slides": len(self.slides), "primary": prim, "dark": dark,
                "archetypes": [s.archetype for s in self.slides], "created": self.created}


# ---- rich PPTX extraction (text + exact colours + fonts) --------------------
def _rgb_hex(color) -> str | None:
    try:
        if color and getattr(color, "type", None) is not None and color.rgb is not None:
            return "#" + str(color.rgb)
    except Exception:  # noqa: BLE001  (theme colours raise on .rgb)
        return None
    return None


def extract_pptx_rich(path: str) -> list[dict]:
    """Per-slide: the importer's text skeleton PLUS exact fill/font colours and
    font families pulled straight from the OOXML (no rendering, no macros)."""
    from pptx import Presentation

    prs = Presentation(path)
    sw = int(prs.slide_width or 12192000)
    out = []
    base = importer.extract_pptx(path)        # reuse title/bullets/tables extraction
    for idx, sl in enumerate(prs.slides):
        colors: dict[str, int] = {}
        fonts: dict[str, int] = {}

        def bump(d, k, n=1):
            if k:
                d[k] = d.get(k, 0) + n

        for sh in sl.shapes:
            try:
                if sh.has_text_frame:
                    bump(colors, _rgb_hex(getattr(getattr(sh, "fill", None), "fore_color", None)), 2)
                    for para in sh.text_frame.paragraphs:
                        for run in para.runs:
                            f = run.font
                            if f.name:
                                bump(fonts, f.name)
                            bump(colors, _rgb_hex(f.color))
            except Exception:  # noqa: BLE001
                continue
        out.append({**base[idx], "colors": colors, "fonts": fonts,
                    "width": int(sw)})
    return out


def _derive_brand(rich: list[dict], name: str) -> BrandKit:
    """Build a BrandKit from the deck's own colours + fonts (reuses the brand
    machinery so the extracted theme is WCAG-completed and renders on both sides)."""
    weighted: dict[str, int] = {}
    fontc: dict[str, int] = {}
    for s in rich:
        for c, w in (s.get("colors") or {}).items():
            h = branding._hex_norm(c)
            if h:
                weighted[h] = weighted.get(h, 0) + w
        for f, w in (s.get("fonts") or {}).items():
            fontc[f] = fontc.get(f, 0) + w
    palette = branding.derive_palette(weighted) if weighted else branding.BrandPalette()
    fonts = [f for f, _ in sorted(fontc.items(), key=lambda kv: -kv[1])
             if f.lower() not in branding._GENERIC_FONTS]
    heading = fonts[0] if fonts else "Inter"
    body = fonts[1] if len(fonts) > 1 else heading
    return BrandKit(name=(name or "Imported")[:48], palette=palette,
                    heading_font=heading, body_font=body, logo_text=name[:24])


# ---- field schema + anonymisation ------------------------------------------
def _anon(text: str) -> str:
    """Neutralise topic-specific words so the sample reads as a reusable layout."""
    return _TOPIC_WORDS.sub("___", text) if isinstance(text, str) else text


def _fields_from_content(content: dict) -> dict:
    """Derive an editable field schema: each text field's max length tuned to the
    OBSERVED length (rounded up with headroom) — Presenton's overflow-guard idea."""
    fields: dict = {}

    def cap(n: int) -> int:
        return max(24, int(n * 1.4) // 8 * 8 + 8)

    def visit(prefix, val):
        if isinstance(val, str) and val.strip():
            fields[prefix] = {"kind": "text", "max": cap(len(val))}
        elif isinstance(val, list):
            if val and all(isinstance(x, str) for x in val):
                fields[prefix] = {"kind": "list", "max": cap(max(len(x) for x in val)),
                                  "count": len(val)}
            else:
                for i, x in enumerate(val):
                    if isinstance(x, dict):
                        for k, v in x.items():
                            if isinstance(v, str) and v.strip():
                                fields.setdefault(f"{prefix}[].{k}",
                                                  {"kind": "text", "max": cap(len(v))})
        elif isinstance(val, dict):
            for k, v in val.items():
                visit(f"{prefix}.{k}" if prefix else k, v)

    for k, v in content.items():
        visit(k, v)
    return fields


def _anon_content(content):
    if isinstance(content, str):
        return _anon(content)
    if isinstance(content, list):
        return [_anon_content(x) for x in content]
    if isinstance(content, dict):
        return {k: _anon_content(v) for k, v in content.items()}
    return content


# ---- archetype classification ----------------------------------------------
_ARCHS = list(ARCHETYPE_INFO.keys())
_ARCH_MENU = "\n".join(f"  - {k}: {v['use']}" for k, v in ARCHETYPE_INFO.items())

_VISION_PROMPT = (
    "You are a presentation layout analyst. Look at this ONE slide image and pick the "
    "single DeckForge archetype whose LAYOUT it most resembles. Judge by STRUCTURE "
    "(how content is arranged), not topic. Choose exactly one from:\n" + _ARCH_MENU +
    '\n\nReturn ONLY JSON: {"archetype": "<one name>", "confidence": 0.0-1.0}')

_LLM_CLASSIFY_SYS = (
    "You map a slide's extracted text to the DeckForge archetype whose LAYOUT fits "
    "best (by structure, not topic). Return ONLY JSON: {\"archetype\": \"<name>\"}.")


def _classify_vision(image_bytes: bytes) -> str | None:
    try:
        txt = orchestrator.call_vision(_VISION_PROMPT, image_bytes, max_tokens=120)
        data = orchestrator._extract_json(txt) or {}
        a = data.get("archetype")
        return a if a in _ARCHS else None
    except Exception:  # noqa: BLE001
        return None


def _classify_llm(rich_slide: dict) -> str | None:
    lines = []
    if rich_slide.get("title"):
        lines.append("Title: " + rich_slide["title"])
    for b in (rich_slide.get("bullets") or [])[:8]:
        lines.append("- " + b)
    if rich_slide.get("tables"):
        lines.append(f"(has a {len(rich_slide['tables'][0])}-column table)")
    user = ("Extracted text of one slide:\n" + "\n".join(lines)[:1200]
            + "\n\nArchetypes:\n" + _ARCH_MENU)
    try:
        txt = orchestrator._call_llm(orchestrator.provider(), _LLM_CLASSIFY_SYS, user)
        data = orchestrator._extract_json(txt) or {}
        a = data.get("archetype")
        return a if a in _ARCHS else None
    except Exception:  # noqa: BLE001
        return None


# ---- optional slide → image rendering (for vision) -------------------------
def render_pptx_images(path: str, max_slides: int = _MAX_SLIDES) -> list[bytes]:
    """Render each slide to a PNG via PowerPoint COM (Windows). Returns [] if
    PowerPoint isn't available — callers then fall back to text/heuristic. Guarded
    so a missing/flaky COM server never breaks the import."""
    if os.environ.get("DECKFORGE_PPTX_RENDER", "1").strip().lower() in ("0", "false", "no"):
        return []
    try:
        import pythoncom  # noqa: F401
        import win32com.client
    except Exception:  # noqa: BLE001
        return []
    out: list[bytes] = []
    tmp = Path(tempfile.mkdtemp(prefix="df_tmpl_"))
    app = pres = None
    try:
        import pythoncom
        pythoncom.CoInitialize()
        app = win32com.client.Dispatch("PowerPoint.Application")
        pres = app.Presentations.Open(os.path.abspath(path), WithWindow=False,
                                      ReadOnly=True)
        for i, slide in enumerate(pres.Slides, 1):
            if i > max_slides:
                break
            p = tmp / f"s{i}.png"
            slide.Export(str(p), "PNG", 1280, 720)
            if p.exists():
                out.append(p.read_bytes())
    except Exception:  # noqa: BLE001
        return out                       # whatever rendered before the failure
    finally:
        try:
            if pres is not None:
                pres.Close()
            if app is not None:
                app.Quit()
        except Exception:  # noqa: BLE001
            pass
    return out


# ---- build a template from a deck ------------------------------------------
def pptx_to_template(path: str, name: str = "", use_vision: bool = True) -> DeckTemplate:
    rich = extract_pptx_rich(path)[:_MAX_SLIDES]
    name = (name or Path(path).stem.replace("-", " ").replace("_", " ")).strip()[:60]
    brand = _derive_brand(rich, name)

    # heuristic baseline (always available) — gives archetype + a content skeleton
    base_slides = [importer._map_slide(i, s) for i, s in enumerate(rich)]

    # vision classification (best) when we can render slides AND have a VLM
    images: list[bytes] = []
    if use_vision and orchestrator.has_vision():
        images = render_pptx_images(path)

    def classify(i: int) -> tuple[str, str]:
        if i < len(images):
            a = _classify_vision(images[i])
            if a:
                return a, "vision"
        if orchestrator.has_llm():
            a = _classify_llm(rich[i])
            if a:
                return a, "llm"
        return base_slides[i].archetype, "heuristic"

    classified: list[tuple[str, str]] = [("", "")] * len(rich)
    if images or orchestrator.has_llm():
        with ThreadPoolExecutor(max_workers=6) as ex:
            futs = {ex.submit(classify, i): i for i in range(len(rich))}
            for f in as_completed(futs):
                i = futs[f]
                try:
                    classified[i] = f.result()
                except Exception:  # noqa: BLE001
                    classified[i] = (base_slides[i].archetype, "heuristic")
    else:
        classified = [(s.archetype, "heuristic") for s in base_slides]

    tslides: list[TemplateSlide] = []
    for i, base in enumerate(base_slides):
        arch, how = classified[i]
        arch = arch or base.archetype
        # if vision/LLM changed the archetype, re-map the content to that shape
        content = base.content if arch == base.archetype else _coerce_content(base, arch)
        tslides.append(TemplateSlide(
            archetype=arch, design=dict(base.design or {}),
            fields=_fields_from_content(content),
            sample=_anon_content(content), classified_by=how))

    how = "vision" if images else ("AI" if orchestrator.has_llm() else "structure")
    return DeckTemplate(
        name=name, description=f"Template extracted from {Path(path).name} ({how}).",
        brand=brand, theme_key="slate", slides=tslides, source=Path(path).name,
        created=time.time())


def _coerce_content(base: SlideIR, arch: str) -> dict:
    """Best-effort remap of a heuristic slide's content to a different archetype's
    shape (keeps the title; the writer fills the rest properly on apply)."""
    title = base.content.get("title") or base.content.get("value") or "Slide"
    if arch in ("cover", "section", "cta"):
        return {"title": title, "subtitle": base.content.get("subtitle", "")}
    if arch == "quote":
        return {"quote": title, "attribution": ""}
    if arch == "stat":
        return {"value": "42%", "context": title}
    return {"title": title}


# ---- preview deck (render the template's sample content) --------------------
def template_sample_deck(tmpl: DeckTemplate) -> DeckIR:
    slides = [SlideIR(archetype=s.archetype, content=dict(s.sample or {"title": s.archetype.title()}),
                      design=dict(s.design or {})) for s in tmpl.slides]
    deck = DeckIR(title=tmpl.name, theme_key=tmpl.theme_key, slides=slides, brand=tmpl.brand)
    deck, _ = auto_repair(deck)
    return deck


# ---- apply a template to a new prompt → a fresh on-brand deck ---------------
def apply_template(tmpl: DeckTemplate, prompt: str, audience: str = "general",
                   detail: str = "medium") -> DeckIR:
    """Regenerate a NEW deck for `prompt` that follows the template's archetype
    sequence and renders on its brand. Falls back to a content reskin (template
    samples + brand) when no LLM is configured."""
    seq = [s.archetype for s in tmpl.slides] or ["cover", "agenda", "cta"]
    deck = None
    if orchestrator.has_llm():
        plan = _plan_on_sequence(prompt, audience, detail, seq)
        if plan:
            import agents
            deck = agents.generate_deck_multiagent(prompt, tmpl.theme_key, audience,
                                                   detail, plan=plan)
    if deck is None:                       # no LLM / planning failed → reskin samples
        deck = template_sample_deck(tmpl)
        deck.title = (prompt or tmpl.name)[:80]
    # carry per-slide design overrides + the brand, then recolour charts on-brand
    deck.brand = tmpl.brand
    deck.theme_key = tmpl.theme_key
    for i, sl in enumerate(deck.slides):
        if i < len(tmpl.slides) and tmpl.slides[i].design:
            sl.design = {**tmpl.slides[i].design, **(sl.design or {})}
    deck = branding.brand_recolor(deck)
    deck, _ = auto_repair(deck)
    return deck


def _plan_on_sequence(prompt: str, audience: str, detail: str,
                      seq: list[str]) -> dict | None:
    """Architect call CONSTRAINED to the template's exact archetype sequence."""
    import agents
    d = agents._detail(detail)
    seq_lines = "\n".join(f"  {i}. {a}" for i, a in enumerate(seq))
    sys = agents._ARCHITECT_SYS
    user = f"""Design the CONTENT for a deck about the request below, for a {audience} audience.
You MUST follow this EXACT slide sequence (same archetypes, same count, same order) —
it is a fixed template; do not add, drop, or reorder slides:
{seq_lines}

REQUEST:
\"\"\"
{prompt}
\"\"\"

Output ONLY JSON:
{{"title": str, "subtitle": str, "author": str,
  "slides": [{{"archetype": "<the archetype for THIS position, copied from the sequence>",
    "title": "<an action-title claim>",
    "brief": "<the one thing this slide proves>",
    "points": ["<{d['points']} specific, substantive points>"]}}]}}
Rules: exactly {len(seq)} slides matching the sequence; be concrete and {d['density']};
round, illustrative numbers only — never invent precise fake statistics."""
    try:
        txt = orchestrator._call_llm(orchestrator.provider(), sys, user)
        plan = orchestrator._extract_json(txt)
    except Exception:  # noqa: BLE001
        return None
    if not plan or not isinstance(plan.get("slides"), list) or not plan["slides"]:
        return None
    # force the archetypes back onto the template sequence (don't trust drift)
    slides = plan["slides"][:len(seq)]
    while len(slides) < len(seq):
        slides.append({"title": "", "brief": "", "points": []})
    for i, a in enumerate(seq):
        slides[i]["archetype"] = a
    plan["slides"] = slides
    return plan


# ---- store -----------------------------------------------------------------
def list_templates() -> list[dict]:
    out = []
    for p in sorted(TEMPLATES_AI_DIR.glob("*.json"), key=lambda f: -f.stat().st_mtime):
        try:
            t = DeckTemplate(**json.loads(p.read_text(encoding="utf-8")))
        except Exception:  # noqa: BLE001
            continue
        out.append(t.meta())
    return out


def get_template(tid: str) -> DeckTemplate | None:
    p = TEMPLATES_AI_DIR / f"{tid}.json"
    if not p.exists():
        return None
    try:
        return DeckTemplate(**json.loads(p.read_text(encoding="utf-8")))
    except Exception:  # noqa: BLE001
        return None


def save_template(tmpl: DeckTemplate) -> str:
    tmpl.id = tmpl.id or uuid.uuid4().hex[:12]
    (TEMPLATES_AI_DIR / f"{tmpl.id}.json").write_text(
        json.dumps(tmpl.model_dump(), indent=2, ensure_ascii=False), encoding="utf-8")
    return tmpl.id


def delete_template(tid: str) -> bool:
    p = TEMPLATES_AI_DIR / f"{tid}.json"
    if p.exists():
        p.unlink()
        return True
    return False
