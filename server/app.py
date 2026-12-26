"""
DeckForge API + static host (Phase 0/1/2).

Wraps the deckforge render core, the IR contract, the deck store and the AI
orchestrator behind one HTTP API, and serves the web editor from /.

Run:  python run.py        (from e:\\PPT)   →   http://127.0.0.1:8000
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

# make the sibling `deckforge` package importable no matter the launch cwd
ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fastapi import FastAPI, File, HTTPException, UploadFile  # noqa: E402
from fastapi.responses import FileResponse, HTMLResponse  # noqa: E402
from fastapi.staticfiles import StaticFiles  # noqa: E402
from pydantic import BaseModel  # noqa: E402

from config import load_env  # noqa: E402

load_env()  # pull API keys from e:\PPT\.env before the orchestrator reads them

from deckforge import get_theme, list_themes  # noqa: E402
import branding  # noqa: E402
import coach  # noqa: E402
import critics  # noqa: E402
import databind  # noqa: E402
import docx_export  # noqa: E402
import export as export_mod  # noqa: E402
import orchestrator  # noqa: E402
import importer  # noqa: E402
import assets  # noqa: E402
import imagegen  # noqa: E402
import stock  # noqa: E402
import store  # noqa: E402
import transforms  # noqa: E402
import palette_gen  # noqa: E402
import icons as icon_search  # noqa: E402
import deck_templates  # noqa: E402
import ollama_local  # noqa: E402
from ir import (ARCHETYPE_INFO, BrandKit, DeckIR, SlideIR, validate_deck_structure)  # noqa: E402
import agents  # noqa: E402

WEB_DIR = ROOT / "web"

app = FastAPI(title="DeckForge", version="0.2.0")


@app.middleware("http")
async def no_cache_assets(request, call_next):
    """Dev convenience: never let the browser cache the SPA assets, so edits to
    web/*.js|css show up on a plain refresh (no hard-reload needed)."""
    resp = await call_next(request)
    if not request.url.path.startswith("/api"):
        resp.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
    return resp


# ---- request models ---------------------------------------------------------
class GenerateReq(BaseModel):
    prompt: str
    theme_key: str = "midnight"
    audience: str = "general"
    detail: str = "medium"     # less | medium | detailed
    slides: int = 0            # 0 = let the architect choose by detail level
    save: bool = True
    research: bool = False      # ground the deck in web research + cite sources
    sources: list[str] = []     # optional explicit source URLs (used instead of search)
    plan: dict | None = None    # an approved outline (from /api/generate/outline) — skips the architect
    research_sources: list[dict] | None = None  # sources already gathered for the plan (don't re-search)
    agentic: bool = False       # let DeepSeek drive the search (web_search/web_fetch tools)


class DeckReq(BaseModel):
    deck: DeckIR
    rev: int | None = None    # optimistic-concurrency token (PUT only)
    force: bool = False       # overwrite even if another tab saved since


class RepairReq(BaseModel):
    deck: DeckIR
    action_titles: bool = False  # also run the LLM action-title pass (needs a provider)


# ---- meta -------------------------------------------------------------------
@app.get("/healthz")
def healthz():
    return {"ok": True}


@app.get("/api/status")
def status():
    return {**orchestrator.status_label(), "version": app.version}


# ---- providers (BYO-provider) ----------------------------------------------
@app.get("/api/providers")
def providers():
    """Every LLM provider + whether it's configured — powers a BYO-provider UI.
    Selection is via env (DECKFORGE_PROVIDER / <PROV>_API_KEY); this is read-only."""
    return {"active": orchestrator.provider(), "providers": orchestrator.list_providers()}


@app.get("/api/providers/ollama/models")
def ollama_models():
    """Installed local Ollama models + a curated 'pull these' shortlist."""
    return {"available": ollama_local.available(), "installed": ollama_local.list_models(),
            "supported": ollama_local.SUPPORTED}


class OllamaPullReq(BaseModel):
    model: str


@app.post("/api/providers/ollama/pull")
def ollama_pull(req: OllamaPullReq):
    """Pull a local model (blocking — can take minutes for a first download)."""
    res = ollama_local.pull_model(req.model)
    if not res.get("ok"):
        raise HTTPException(502, res.get("error", "pull failed"))
    return res


@app.get("/api/themes")
def themes():
    from deckforge.theme import STYLE_SPECS, category_of  # local import to avoid load-order issues
    out = []
    for key in list_themes():
        th = get_theme(key); p = th.palette; sp = STYLE_SPECS.get(th.style)
        out.append({
            "key": key, "name": p.name, "dark": p.dark, "style": th.style, "category": category_of(key),
            "bg": p.bg, "surface": p.surface, "surface2": p.surface2, "text": p.text,
            "muted": p.muted, "primary": p.primary, "secondary": p.secondary, "border": p.border,
            "heading_font": th.fonts.heading_web, "body_font": th.fonts.body_web,
            "spec": ({"bg": sp.bg, "card": sp.card, "head": sp.head, "kicker": sp.kicker, "cr": sp.cr}
                     if sp else {"bg": "flat", "card": "solid", "head": "solid", "kicker": "dash", "cr": 12}),
        })
    return out


class ThemeGenReq(BaseModel):
    seed: str = "#2563EB"          # brand seed colour (any hex)
    dark: bool = False
    secondary: str = "complement"  # complement | analogous | triadic | split
    font_mood: str = "modern"      # modern | clean | elegant | editorial | playful | minimal | bold
    name: str = ""


def _brand_payload(brand: BrandKit) -> dict:
    p = brand.palette
    return {"brand": brand.model_dump(),
            "contrast": palette_gen.palette_preview(p),
            "chart_ramp": palette_gen.chart_ramp(p.primary, 8, p.dark)}


@app.post("/api/themes/generate")
def theme_generate(req: ThemeGenReq):
    """One seed colour → a complete, WCAG-safe BrandKit (palette + fonts + chart
    ramp). Deterministic, no LLM, no network. Attach the returned brand to a deck
    to render every slide on it (both renderers + every Magic-Resize format)."""
    try:
        brand = palette_gen.theme_from_seed(req.seed, name=req.name, dark=req.dark,
                                            secondary=req.secondary, font_mood=req.font_mood)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"bad seed colour: {e}")
    return _brand_payload(brand)


@app.post("/api/themes/shuffle")
def theme_shuffle(dark: bool | None = None):
    """A fresh random-but-tasteful accessible theme — the 'surprise me' button."""
    return _brand_payload(palette_gen.shuffle_theme(dark=dark))


@app.get("/api/archetypes")
def archetypes():
    return [{"key": k, **v} for k, v in ARCHETYPE_INFO.items()]


# ---- icons (offline semantic search) ----------------------------------------
@app.get("/api/icons")
def icons_list():
    from deckforge.assets import list_icons
    return {"icons": list_icons(), "embed_backend": icon_search.embed_enabled()}


@app.get("/api/icons/search")
def icons_search(q: str, k: int = 8):
    """Free-text concept → best icons (offline lexical, or embeddings if enabled)."""
    return icon_search.search(q, max(1, min(24, k)))


# ---- decks CRUD -------------------------------------------------------------
@app.get("/api/decks")
def list_decks():
    return store.list_decks()


@app.get("/api/decks/{deck_id}")
def get_deck(deck_id: str):
    res = store.get_deck(deck_id)
    if not res:
        raise HTTPException(404, "deck not found")
    deck, meta = res
    return {"id": deck_id, "deck": deck.model_dump(), "meta": meta}


@app.post("/api/decks")
def create_deck(req: DeckReq):
    deck_id = store.save_deck(req.deck)
    return {"id": deck_id}


@app.put("/api/decks/{deck_id}")
def update_deck(deck_id: str, req: DeckReq):
    # optimistic concurrency: if another tab saved since this tab loaded, refuse
    # (unless force) so the slower tab can't silently clobber the newer work.
    if req.rev is not None and not req.force:
        on_disk = store.current_rev(deck_id)
        if on_disk > req.rev:
            raise HTTPException(409, "deck changed in another tab")
    store.save_deck(req.deck, deck_id)
    return {"id": deck_id, "ok": True, "rev": store.current_rev(deck_id)}


@app.delete("/api/decks/{deck_id}")
def remove_deck(deck_id: str):
    return {"ok": store.delete_deck(deck_id)}


@app.get("/api/templates")
def templates():
    return store.list_templates()


@app.post("/api/templates/{tid}/use")
def use_template(tid: str):
    deck = store.get_template(tid)
    if not deck:
        raise HTTPException(404, "template not found")
    return {"deck": deck.model_dump(), "id": store.save_deck(deck)}


@app.get("/api/decks/{deck_id}/versions")
def deck_versions(deck_id: str):
    return store.list_versions(deck_id)


@app.post("/api/decks/{deck_id}/restore/{vid}")
def restore_version(deck_id: str, vid: str):
    deck = store.get_version(deck_id, vid)
    if not deck:
        raise HTTPException(404, "version not found")
    store.save_deck(deck, deck_id)
    return {"deck": deck.model_dump()}


class SnapshotReq(BaseModel):
    label: str = ""
    deck: DeckIR | None = None


@app.post("/api/decks/{deck_id}/snapshot")
def snapshot_version(deck_id: str, req: SnapshotReq):
    """Save a NAMED restore point (never auto-pruned). Uses the deck in the body
    if given, else the current stored deck."""
    deck = req.deck
    if deck is None:
        got = store.get_deck(deck_id)
        if not got:
            raise HTTPException(404, "deck not found")
        deck = got[0]
    vid = store.save_version(deck_id, deck, label=(req.label or "Restore point").strip()[:60])
    return {"vid": vid, "ok": True}


# ---- generation -------------------------------------------------------------
@app.post("/api/outline")
def outline(req: GenerateReq):
    return {"outline": orchestrator.generate_outline(req.prompt, req.audience),
            "mode": orchestrator.mode()}


@app.post("/api/generate")
def generate(req: GenerateReq):
    research_info = None
    research_data = None
    if req.plan is not None and req.research_sources:
        # outline-first flow: research already ran for the plan — reuse its sources
        # (for the References slide + deck.sources) without searching again.
        research_data = {"brief": "", "sources": req.research_sources,
                         "used": len(req.research_sources), "searched": False}
    elif req.research:
        import research as research_mod
        if req.agentic and not req.sources:
            research_data = research_mod.agentic_gather(req.prompt)
        else:
            research_data = research_mod.gather(req.prompt, urls=req.sources)
        research_info = {"used": research_data["used"], "searched": research_data["searched"],
                         "sources": research_data["sources"],
                         "agentic": bool(research_data.get("agentic"))}
    deck = orchestrator.generate_deck(req.prompt, req.theme_key, req.audience,
                                      req.detail, req.slides, research=research_data,
                                      plan=req.plan)
    out = {"deck": deck.model_dump(), "mode": orchestrator.mode(),
           "run": dict(orchestrator.last_run)}
    if research_info is not None:
        out["research"] = research_info
    if req.save:
        out["id"] = store.save_deck(deck)
    return out


def _gather_research(req: GenerateReq):
    if not req.research:
        return None, None
    import research as research_mod
    if req.agentic and not req.sources:
        data = research_mod.agentic_gather(req.prompt)
    else:
        data = research_mod.gather(req.prompt, urls=req.sources)
    info = {"used": data["used"], "searched": data["searched"],
            "sources": data["sources"], "agentic": bool(data.get("agentic"))}
    return data, info


@app.post("/api/generate/outline")
def generate_outline_only(req: GenerateReq):
    """Outline-first: JUST the architect's plan, so the user can edit/reorder/
    rename slides BEFORE the writers spend any tokens."""
    if not orchestrator.has_llm():
        raise HTTPException(503, "outline generation needs an AI provider")
    research_data, research_info = _gather_research(req)
    plan = agents.plan_deck(req.prompt, req.audience, req.detail, req.slides, research_data)
    if not plan:
        raise HTTPException(502, "the architect could not produce an outline — try rephrasing")
    out = {"plan": plan, "mode": orchestrator.mode()}
    if research_info is not None:
        out["research"] = research_info
        out["research_data"] = research_data      # passed back on generate so writers stay grounded
    return out


@app.post("/api/generate/stream")
def generate_stream(req: GenerateReq):
    """SSE generation: real stage events + per-slide completion as it happens
    (no more simulated progress bars). Final event carries the saved deck."""
    import queue
    import threading
    from fastapi.responses import StreamingResponse

    q: queue.Queue = queue.Queue()

    def emit(ev, data):
        q.put({"ev": ev, "data": data})

    def run():
        try:
            research_data = None
            if req.research:
                emit("stage", "Researching the web…")
                research_data, info = _gather_research(req)
                emit("research", info)
            deck = orchestrator.generate_deck(req.prompt, req.theme_key, req.audience,
                                              req.detail, req.slides, research=research_data,
                                              plan=req.plan, progress=emit)
            emit("stage", "Reviewing & polishing…")
            out = {"deck": deck.model_dump(), "run": dict(orchestrator.last_run)}
            if req.save:
                out["id"] = store.save_deck(deck)
            emit("done", out)
        except Exception as e:  # noqa: BLE001
            emit("error", {"message": str(e)[:300]})
        finally:
            q.put(None)

    threading.Thread(target=run, daemon=True).start()

    def sse():
        while True:
            item = q.get()
            if item is None:
                break
            yield f"event: {item['ev']}\ndata: {json.dumps(item['data'], ensure_ascii=False)}\n\n"

    return StreamingResponse(sse(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


class SuggestImagesReq(BaseModel):
    slide: SlideIR
    deck_title: str = ""


@app.post("/api/images/suggest")
def suggest_images(req: SuggestImagesReq):
    """One cheap LLM call → 3 imagery ideas for the slide (an AI-gen prompt + a
    stock query each). The picker routes them into the existing pipelines."""
    if not orchestrator.has_llm():
        raise HTTPException(503, "image suggestions need an AI provider (set DEEPSEEK_API_KEY)")
    sysmsg = (
        "You art-direct presentation slides. Given ONE slide's JSON, return ONLY JSON "
        '{"suggestions": [{"prompt": str, "query": str, "why": str}]} with EXACTLY 3 ideas. '
        "Each `prompt` is a detailed AI image-generation prompt (subject + style + composition + "
        "mood; abstract/metaphorical visuals that COMPLEMENT the content, never text or charts in "
        "the image). Each `query` is a 2-4 word stock-photo search. `why` is <= 8 words.")
    user = (f'Deck: "{req.deck_title}"\nSlide:\n'
            + json.dumps({"archetype": req.slide.archetype, "content": req.slide.content},
                         ensure_ascii=False)[:2000])
    try:
        text = orchestrator._call_llm(orchestrator.provider(), sysmsg, user)
        data = orchestrator._extract_json(text) or {}
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"suggestion failed: {e}")
    sugg = [s for s in data.get("suggestions", [])
            if isinstance(s, dict) and s.get("prompt")][:3]
    if not sugg:
        raise HTTPException(502, "the model returned no usable suggestions")
    return {"suggestions": sugg}


class FromSourceReq(BaseModel):
    source: str                 # a URL, or pasted text (job post / README / doc / article)
    theme_key: str = "midnight"
    audience: str = "general"
    detail: str = "medium"
    save: bool = True


@app.post("/api/generate/from-source")
def generate_from_source(req: FromSourceReq):
    """Instant deck from ANYTHING: paste a URL or a document and get a deck
    grounded in (and citing) that source — rides the research pipeline."""
    if not orchestrator.has_llm():
        raise HTTPException(503, "needs an AI provider")
    import research as research_mod
    src = (req.source or "").strip()
    if not src:
        raise HTTPException(400, "paste a URL or some text")
    if re.match(r"^https?://\S+$", src):
        research_data = research_mod.gather(src, urls=[src])
        if not research_data["used"]:
            raise HTTPException(502, "could not read that URL")
        prompt = ("Build a presentation OF this source's content (detect what it is — article, "
                  "job posting, README, report — and structure the deck the way that kind of "
                  "document deserves). Stay faithful to the source; cite it.")
    else:
        research_data = {"brief": f"[1] Pasted document\n\"\"\"\n{src[:12000]}\n\"\"\"",
                         "sources": [{"title": "Pasted document", "url": ""}],
                         "used": 1, "searched": False}
        prompt = ("Build a presentation OF this document (detect what it is — job posting, README, "
                  "meeting notes, report — and structure the deck the way that kind of document "
                  "deserves). Stay faithful to its content.")
    deck = orchestrator.generate_deck(prompt, req.theme_key, req.audience, req.detail,
                                      0, research=research_data)
    out = {"deck": deck.model_dump(), "run": dict(orchestrator.last_run)}
    if req.save:
        out["id"] = store.save_deck(deck)
    return out


@app.post("/api/brands/from-logo")
async def brand_from_logo(file: UploadFile = File(...)):
    """Extract a brand palette from an uploaded logo/brand image (PIL pixel
    quantisation — same machinery as the URL screenshot path)."""
    import tempfile
    from pathlib import Path as _P
    data = await file.read()
    if len(data) > 12_000_000:
        raise HTTPException(400, "image too large (12 MB max)")
    tmp = _P(tempfile.gettempdir()) / f"df_logo_{store.new_id()}{_P(file.filename or 'x.png').suffix or '.png'}"
    tmp.write_bytes(data)
    try:
        kit = branding.ingest_logo(tmp, name=(file.filename or "Logo brand").rsplit(".", 1)[0])
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"could not read that image: {e}")
    finally:
        tmp.unlink(missing_ok=True)
    return kit.model_dump()


@app.get("/api/research/providers")
def research_providers():
    import research as research_mod
    return research_mod.status()


class ResearchRunReq(BaseModel):
    prompt: str
    sources: list[str] = []
    agentic: bool = False


@app.post("/api/research/run")
def research_run(req: ResearchRunReq):
    """Run research on its own and return the sources found (preview)."""
    import research as research_mod
    if req.agentic and not req.sources:
        data = research_mod.agentic_gather(req.prompt)
    else:
        data = research_mod.gather(req.prompt, urls=req.sources)
    return {"sources": data["sources"], "used": data["used"],
            "searched": data["searched"], "agentic": bool(data.get("agentic"))}


@app.post("/api/research/brief")
def research_brief(req: ResearchRunReq):
    """'Generate from web': research the topic, then synthesize a clean, fact-rich
    brief to drop into the prompt box. The user reviews it, then clicks Generate."""
    import research as research_mod
    if req.agentic and not req.sources:
        data = research_mod.agentic_gather(req.prompt)
    else:
        data = research_mod.gather(req.prompt, urls=req.sources)
    text = research_mod.synthesize_brief(req.prompt, data)
    return {"text": text, "sources": data["sources"], "used": data["used"],
            "agentic": bool(data.get("agentic"))}


# ---- render / validate ------------------------------------------------------
@app.get("/api/formats")
def formats():
    from deckforge.formats import FORMATS
    return [{"key": k, "name": v["name"], "w": v["w"], "h": v["h"], "icon": v["icon"],
             "pptx": v["pptx"] is not None} for k, v in FORMATS.items()]


@app.post("/api/render", response_class=HTMLResponse)
def render(req: DeckReq):
    return HTMLResponse(export_mod.render_deck_html(req.deck))


class SlotReq(BaseModel):
    deck: DeckIR
    idx: int


@app.post("/api/render/slot", response_class=HTMLResponse)
def render_slot(req: SlotReq):
    """One slide's .slot fragment — the editor's fast incremental preview path."""
    if req.idx < 0 or req.idx >= len(req.deck.slides):
        raise HTTPException(400, "slide index out of range")
    return HTMLResponse(export_mod.render_deck_slot(req.deck, req.idx))


@app.post("/api/validate")
def validate(req: DeckReq):
    return {
        "structure": validate_deck_structure(req.deck),       # malformed slides
        "quality": export_mod.validate_deck(req.deck),         # anti-patterns
    }


@app.post("/api/critique")
def critique(req: DeckReq):
    """The critic panel: scores + located findings across 5 dimensions."""
    return critics.critique(req.deck)


@app.post("/api/repair")
def repair(req: RepairReq):
    """Auto-repair: deterministic fixes (+ optional LLM action-title rewrite)."""
    deck, applied = critics.auto_repair(req.deck)
    if req.action_titles:
        deck, title_changes = orchestrator.rewrite_action_titles(deck)
        applied += title_changes
    return {"deck": deck.model_dump(), "applied": applied}


class FixSlideReq(BaseModel):
    deck: DeckIR
    idx: int
    use_ai: bool = True          # also run the targeted AI rewrite (needs a provider)
    audience: str = "general"


@app.post("/api/fix-slide")
def fix_slide(req: FixSlideReq):
    """Fix ONE slide's quality issues in place so the user can keep or undo it:
    deterministic repairs first, then a single targeted AI rewrite for whatever
    taste/copy/provenance findings remain. Returns just the updated slide + a
    plain-language list of what changed and the before/after slide score."""
    deck = req.deck
    if req.idx < 0 or req.idx >= len(deck.slides):
        raise HTTPException(400, "slide index out of range")
    idx = req.idx
    before = critics.critique(deck)["slide_scores"][idx]

    # 1. mechanical repairs (whole deck; keep only this slide + its messages)
    repaired, applied_all = critics.auto_repair(deck)
    applied = [m.split(":", 1)[1].strip() for m in applied_all
               if m.startswith(f"slide {idx + 1}:")]
    work = repaired.model_copy(deep=True)
    slide = work.slides[idx]

    # 2. what's still wrong on this slide → one AI directive
    remaining = [f for f in critics.critique(work)["findings"] if f.get("slide") == idx]
    instruction = critics.fix_instruction(remaining)
    has_llm = orchestrator.has_llm()
    used_ai = False
    if req.use_ai and instruction and has_llm:
        new_slide, ch, _msg = agents.edit_slide(slide, instruction, deck.title, req.audience)
        if ch:
            work.slides[idx] = new_slide
            slide = new_slide
            used_ai = True
            dims = ", ".join(sorted({f["dim"] for f in remaining}))
            applied.append(f"rewrote with AI to fix {dims}")

    after = critics.critique(work)["slide_scores"][idx]
    return {"slide": slide.model_dump(), "applied": applied,
            "changed": bool(applied) or used_ai,
            "before": before, "after": after, "ai": used_ai,
            "needs_ai": bool(instruction) and not has_llm}


# ---- IR transforms (Phase 7) ------------------------------------------------
class TransformReq(BaseModel):
    deck: DeckIR
    kind: str            # translate | retarget | tone | compress | expand
    option: str = ""     # language / audience / tone / target slide count


@app.post("/api/transform")
def transform(req: TransformReq):
    deck, changed, message = transforms.transform(req.deck, req.kind, req.option)
    return {"deck": deck.model_dump(), "changed": changed, "message": message}


# ---- per-slide AI edit ------------------------------------------------------
class EditSlideReq(BaseModel):
    slide: SlideIR
    command: str
    title: str = ""
    audience: str = "general"


class CopilotReq(BaseModel):
    deck: DeckIR
    command: str
    audience: str = "general"


@app.post("/api/copilot")
def copilot(req: CopilotReq):
    """Deck chat copilot: one LLM call parses the command into an op list
    (move/delete/insert/rewrite/restyle/retheme), then ops run over the existing
    edit infrastructure. Structural ops cost zero extra tokens."""
    if not orchestrator.has_llm():
        raise HTTPException(503, "the copilot needs an AI provider (set DEEPSEEK_API_KEY)")
    cmd = (req.command or "").strip()
    if not cmd:
        raise HTTPException(400, "empty command")
    try:
        ops = agents.copilot_ops(req.deck, cmd)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"could not parse the command: {e}")
    if not ops:
        return {"deck": req.deck.model_dump(), "applied": [], "ops": [],
                "message": "I couldn't map that to deck operations — try e.g. "
                           "'move pricing before the demo' or 'add a competitors slide after slide 4'."}
    deck, log = agents.apply_copilot_ops(req.deck, ops, req.audience)
    return {"deck": deck.model_dump(), "applied": log, "ops": ops,
            "message": "; ".join(log) if log else "No changes applied."}


class VariationsReq(BaseModel):
    deck: DeckIR
    idx: int
    audience: str = "general"


@app.post("/api/slide/variations")
def slide_variations(req: VariationsReq):
    """Three alternative takes on one slide (punchier / more visual / new angle),
    generated in parallel — the user picks one."""
    if not orchestrator.has_llm():
        raise HTTPException(503, "variations need an AI provider")
    if req.idx < 0 or req.idx >= len(req.deck.slides):
        raise HTTPException(400, "slide index out of range")
    alts = agents.slide_variations(req.deck.slides[req.idx], req.deck.title, req.audience)
    if not alts:
        raise HTTPException(502, "no usable variations came back — try again")
    return {"variations": [s.model_dump() for s in alts]}


@app.post("/api/edit-slide")
def edit_slide(req: EditSlideReq):
    """Revise ONE slide from a free-text instruction (only that slide changes)."""
    slide, changed, message = agents.edit_slide(req.slide, req.command, req.title, req.audience)
    return {"slide": slide.model_dump(), "changed": changed, "message": message}


class EditSlidesReq(BaseModel):
    slides: list[SlideIR]
    command: str
    title: str = ""
    audience: str = "general"


@app.post("/api/edit-slides")
def edit_slides(req: EditSlidesReq):
    """Apply one instruction to several slides at once (scope = all / selection)."""
    results = agents.edit_slides(req.slides, req.command, req.title, req.audience)
    return {"slides": [{"slide": s.model_dump(), "changed": ch, "message": m}
                       for (s, ch, m) in results]}


# ---- import / round-trip (Phase 3) -----------------------------------------
class UrlReq(BaseModel):
    url: str


class TextReq(BaseModel):
    text: str
    title: str = "Imported deck"


@app.post("/api/import/pptx")
async def import_pptx(file: UploadFile = File(...), restructure: bool = False):
    import tempfile
    from pathlib import Path as _P
    data = await file.read()
    tmp = _P(tempfile.gettempdir()) / f"df_import_{store.new_id()}.pptx"
    tmp.write_bytes(data)
    try:
        title = (file.filename or "Imported deck").rsplit(".", 1)[0]
        deck = importer.pptx_to_ir(str(tmp), title, restructure=restructure)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"could not read PPTX: {e}")
    finally:
        tmp.unlink(missing_ok=True)
    return {"deck": deck.model_dump(), "id": store.save_deck(deck)}


@app.post("/api/import/url")
def import_url(req: UrlReq):
    try:
        deck = importer.url_to_ir(req.url.strip())
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"could not import URL: {e}")
    return {"deck": deck.model_dump(), "id": store.save_deck(deck)}


@app.post("/api/import/text")
def import_text(req: TextReq):
    deck = importer.text_to_ir(req.text, req.title)
    return {"deck": deck.model_dump(), "id": store.save_deck(deck)}


# ---- deck → reusable template (vision + python-pptx) ------------------------
@app.post("/api/deck-templates/from-pptx")
async def template_from_pptx(file: UploadFile = File(...), name: str = "",
                             use_vision: bool = True):
    """Turn an uploaded .pptx into a reusable, on-brand template: python-pptx
    extracts exact colours/fonts/text; vision (when available) classifies each
    slide's layout into the nearest archetype. Output is pure IR, so the template
    works across both renderers and every format."""
    import tempfile
    from pathlib import Path as _P
    data = await file.read()
    tmp = _P(tempfile.gettempdir()) / f"df_tmpl_{store.new_id()}.pptx"
    tmp.write_bytes(data)
    try:
        nm = name or (file.filename or "Template").rsplit(".", 1)[0]
        tmpl = deck_templates.pptx_to_template(str(tmp), nm, use_vision=use_vision)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"could not build template: {e}")
    finally:
        tmp.unlink(missing_ok=True)
    tid = deck_templates.save_template(tmpl)
    return {"id": tid, "template": tmpl.model_dump(),
            "preview": deck_templates.template_sample_deck(tmpl).model_dump()}


@app.get("/api/deck-templates")
def deck_templates_list():
    return deck_templates.list_templates()


@app.get("/api/deck-templates/{tid}")
def deck_template_get(tid: str):
    tmpl = deck_templates.get_template(tid)
    if not tmpl:
        raise HTTPException(404, "template not found")
    return {"template": tmpl.model_dump(),
            "preview": deck_templates.template_sample_deck(tmpl).model_dump()}


@app.delete("/api/deck-templates/{tid}")
def deck_template_delete(tid: str):
    return {"ok": deck_templates.delete_template(tid)}


class TemplateApplyReq(BaseModel):
    prompt: str = ""
    audience: str = "general"
    detail: str = "medium"
    save: bool = True


@app.post("/api/deck-templates/{tid}/apply")
def deck_template_apply(tid: str, req: TemplateApplyReq):
    """Generate a NEW deck for `prompt` that follows the template's archetype
    sequence and renders on its brand (regenerated, fully editable). With no LLM
    configured it reskins the template's sample content onto the brand."""
    tmpl = deck_templates.get_template(tid)
    if not tmpl:
        raise HTTPException(404, "template not found")
    try:
        deck = deck_templates.apply_template(tmpl, req.prompt, req.audience, req.detail)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"could not apply template: {e}")
    out = {"deck": deck.model_dump()}
    if req.save:
        out["id"] = store.save_deck(deck)
    return out


# ---- media / images (Phase 8) ----------------------------------------------
@app.get("/api/assets/{aid}")
def serve_asset(aid: str):
    p = assets.path(aid)
    if not p:
        raise HTTPException(404, "asset not found")
    return FileResponse(str(p), media_type=assets.mime_for(aid))


@app.post("/api/assets/upload")
async def upload_asset(file: UploadFile = File(...)):
    data = await file.read()
    ext = (file.filename or "").rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else None
    try:
        aid = assets.save(data, ext)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return {"id": aid, "url": assets.url(aid)}


class AssetUrlReq(BaseModel):
    url: str


@app.post("/api/assets/from-url")
def asset_from_url(req: AssetUrlReq):
    import branding
    import urllib.request
    url = (req.url or "").strip()
    try:
        branding._assert_public(url)                       # SSRF guard (shared)
        ureq = urllib.request.Request(url, headers={"User-Agent": "DeckForge/1.0"})
        with urllib.request.urlopen(ureq, timeout=15) as r:  # noqa: S310 — guarded above
            data = r.read(12 * 1024 * 1024)
        aid = assets.save(data)
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"could not fetch image: {e}")
    return {"id": aid, "url": assets.url(aid)}


@app.get("/api/images/providers")
def image_providers():
    return {"generate": imagegen.status(), "stock": stock.status()}


class ImageSearchReq(BaseModel):
    query: str
    source: str = ""
    n: int = 16


@app.post("/api/images/search")
def image_search(req: ImageSearchReq):
    return {"results": stock.search(req.query, req.source, max(1, min(40, req.n)))}


class ImageGenReq(BaseModel):
    prompt: str
    size: str = "16:9"
    provider: str = ""
    palette: list[str] | None = None


@app.post("/api/images/generate")
def image_generate(req: ImageGenReq):
    try:
        data, prov = imagegen.generate(req.prompt, size=req.size,
                                       palette=req.palette, provider=req.provider or None)
        aid = assets.save(data, "png")
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"image generation failed: {e}")
    return {"id": aid, "url": assets.url(aid), "provider": prov}


# ---- delivery & coaching (Phase 8) -----------------------------------------
class PersonaReq(BaseModel):
    deck: DeckIR
    persona: str = "skeptical CFO"


@app.post("/api/speaker-notes")
def speaker_notes(req: DeckReq):
    deck, changed, message = coach.generate_speaker_notes(req.deck)
    return {"deck": deck.model_dump(), "changed": changed, "message": message}


@app.post("/api/prepare")
def prepare(req: DeckReq):
    return coach.prepare_qa(req.deck)


@app.post("/api/simulate")
def simulate(req: PersonaReq):
    return coach.simulate_audience(req.deck, req.persona)


class CoachExportReq(BaseModel):
    kind: str = "qa"               # qa | sim
    title: str = "Deck"
    qa: list[dict] = []
    objections: list[dict] = []
    persona: str = ""
    score: int | None = None
    summary: str = ""
    flags: list[str] = []
    wants: list[str] = []


@app.post("/api/export/coach/docx")
def export_coach_docx(req: CoachExportReq):
    path = docx_export.coach_docx(req.model_dump())
    return _download(
        path, "application/vnd.openxmlformats-officedocument.wordprocessingml.document")


# ---- brand kits (Phase 5) ---------------------------------------------------
class IngestReq(BaseModel):
    url: str


@app.get("/api/brands")
def list_brands():
    return branding.list_brands()


@app.post("/api/brands/ingest")
def ingest_brand(req: IngestReq):
    """Extract brand DNA (accent colours + fonts + wordmark) from a public URL."""
    try:
        kit = branding.ingest_url(req.url.strip())
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"could not ingest URL: {e}")
    return kit.model_dump()


class StyleReq(BaseModel):
    brand: BrandKit
    mood: str


@app.get("/api/brands/moods")
def brand_moods():
    return branding.list_moods()


@app.post("/api/brands/style")
def style_brand(req: StyleReq):
    """Live theme creator: restyle a brand into a mood (neon/professional/…)."""
    return branding.style_brand(req.brand, req.mood).model_dump()


@app.post("/api/brands")
def save_brand(brand: BrandKit):
    return {"id": branding.save_brand(brand)}


@app.get("/api/brands/{brand_id}")
def get_brand(brand_id: str):
    kit = branding.get_brand(brand_id)
    if not kit:
        raise HTTPException(404, "brand not found")
    return kit.model_dump()


@app.delete("/api/brands/{brand_id}")
def delete_brand(brand_id: str):
    return {"ok": branding.delete_brand(brand_id)}


# ---- datasets & data binding (Phase 5) -------------------------------------
class CsvReq(BaseModel):
    name: str = "dataset"
    csv: str


@app.get("/api/datasets")
def list_datasets():
    return databind.list_datasets()


@app.post("/api/datasets")
def upload_dataset(req: CsvReq):
    try:
        ds = databind.parse_csv(req.csv, req.name)
    except ValueError as e:
        raise HTTPException(400, str(e))
    databind.save_dataset(ds)
    return {"id": ds["id"], "name": ds["name"], "columns": ds["columns"],
            "rows": len(ds["rows"])}


@app.get("/api/datasets/{ds_id}")
def get_dataset(ds_id: str):
    ds = databind.get_dataset(ds_id)
    if not ds:
        raise HTTPException(404, "dataset not found")
    # return a small preview, not the whole table
    return {"id": ds["id"], "name": ds["name"], "columns": ds["columns"],
            "preview": ds["rows"][:8], "rows": len(ds["rows"])}


class UrlDsReq(BaseModel):
    url: str
    name: str = ""


@app.post("/api/datasets/from-url")
def dataset_from_url(req: UrlDsReq):
    """Snapshot a live source (CSV / JSON / HTML table / Google Sheet) into a
    refreshable dataset."""
    try:
        ds = databind.from_url(req.url, req.name)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"could not load data: {e}")
    databind.save_dataset(ds)
    return {"id": ds["id"], "name": ds["name"], "columns": ds["columns"],
            "rows": len(ds["rows"]), "source": "url"}


@app.post("/api/datasets/{ds_id}/refresh")
def refresh_dataset(ds_id: str):
    try:
        ds = databind.refresh(ds_id)
    except Exception as e:  # noqa: BLE001
        raise HTTPException(400, f"refresh failed: {e}")
    if not ds:
        raise HTTPException(404, "dataset not found")
    return {"id": ds["id"], "name": ds["name"], "columns": ds["columns"],
            "rows": len(ds["rows"]), "updated": ds.get("updated", 0)}


@app.delete("/api/datasets/{ds_id}")
def delete_dataset(ds_id: str):
    return {"ok": databind.delete_dataset(ds_id)}


@app.post("/api/bind/apply")
def bind_apply(req: DeckReq):
    """Resolve every chart `bind` into live numbers for the editor preview
    (the same computation export uses, so what you see is what you export)."""
    deck, notes = databind.compute_bindings(req.deck)
    return {"deck": deck.model_dump(), "notes": notes}


# ---- export -----------------------------------------------------------------
def _download(path: Path, media: str):
    return FileResponse(str(path), media_type=media, filename=path.name)


@app.post("/api/export/pptx")
def export_pptx(req: DeckReq):
    path = export_mod.export_pptx(req.deck)
    return _download(path, "application/vnd.openxmlformats-officedocument.presentationml.presentation")


@app.post("/api/export/html")
def export_html(req: DeckReq):
    path = export_mod.export_html(req.deck)
    return _download(path, "text/html; charset=utf-8")


@app.post("/api/export/pdf")
def export_pdf(req: DeckReq):
    path = export_mod.export_pdf(req.deck)
    if not path:
        raise HTTPException(503, "no Chrome/Edge found for PDF rendering")
    return _download(path, "application/pdf")


@app.post("/api/export/microsite")
def export_microsite(req: DeckReq):
    """One self-contained interactive share.html — slide nav, keyboard/touch,
    progress bar, fullscreen. Email it or host it anywhere; no login, no backend."""
    path = export_mod.export_microsite_file(req.deck)
    return _download(path, "text/html; charset=utf-8")


# ---- static web app (mounted last so /api/* wins) ---------------------------
if WEB_DIR.exists():
    app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
