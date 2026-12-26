"""
AI orchestrator (Phase 2) — prompt → outline → editable deck (IR).

Two paths, same output contract (a valid DeckIR):

  * LLM path — if ANTHROPIC_API_KEY is set, Claude fills the IR via a structured
    prompt that hands it the archetype catalog. Model router-ready (one model
    today; the build plan upgrades this to cheap-bulk / strong-critique).
  * Deterministic path — a narrative generator that always produces a coherent,
    structurally-valid deck from any prompt with no network and no key. This is
    the graceful-degrade path (build-plan failure #18) and keeps the tool usable
    out of the box.

Everything returns a DeckIR that passes `validate_deck_structure`, so the rest
of the pipeline (render / export) never sees a malformed deck.
"""
from __future__ import annotations

import base64
import json
import os
import re
import urllib.request

from critics import auto_repair, critique
from ir import ARCHETYPE_INFO, DeckIR, SlideIR, validate_deck_structure

# ---- provider routing ------------------------------------------------------
# DeckForge is provider-agnostic (BYO-provider). Two families:
#   * OpenAI-compatible /chat/completions — one code path that differs only in
#     base_url / api_key / model. Covers DeepSeek, OpenAI, OpenRouter, Groq,
#     Together, Mistral, Fireworks, xAI, Ollama, LM Studio, or any custom endpoint.
#   * Anthropic (native SDK).
# Selection: DECKFORGE_PROVIDER forces it; otherwise the first *configured* cloud
# provider in PRIORITY wins (DeepSeek stays first, so existing setups are
# unchanged), then Anthropic, then the deterministic built-in generator.
# Per-provider env overrides (PROV = the upper-cased name):
#   <PROV>_API_KEY · <PROV>_BASE_URL · <PROV>_MODEL · <PROV>_VISION_MODEL
# plus the global DECKFORGE_MODEL override applied to whichever provider is active.
DEFAULT_MODELS = {
    "anthropic": "claude-sonnet-4-6",
}

# label/base/model defaults + capability flags per OpenAI-compatible provider.
OPENAI_COMPAT: dict[str, dict] = {
    "deepseek":   {"key": "DEEPSEEK_API_KEY",    "base": "https://api.deepseek.com",             "model": "deepseek-v4-flash",                                "label": "DeepSeek",    "tools": True},
    "openai":     {"key": "OPENAI_API_KEY",      "base": "https://api.openai.com/v1",            "model": "gpt-4o-mini",                                      "label": "OpenAI",      "tools": True, "vision": "gpt-4o-mini"},
    "openrouter": {"key": "OPENROUTER_API_KEY",  "base": "https://openrouter.ai/api/v1",         "model": "openai/gpt-4o-mini",                               "label": "OpenRouter",  "tools": True, "vision": "qwen/qwen3-vl-32b-instruct"},
    "groq":       {"key": "GROQ_API_KEY",        "base": "https://api.groq.com/openai/v1",       "model": "llama-3.3-70b-versatile",                          "label": "Groq",        "tools": True},
    "together":   {"key": "TOGETHER_API_KEY",    "base": "https://api.together.xyz/v1",          "model": "meta-llama/Llama-3.3-70B-Instruct-Turbo",          "label": "Together",    "tools": True},
    "mistral":    {"key": "MISTRAL_API_KEY",     "base": "https://api.mistral.ai/v1",            "model": "mistral-large-latest",                             "label": "Mistral",     "tools": True},
    "fireworks":  {"key": "FIREWORKS_API_KEY",   "base": "https://api.fireworks.ai/inference/v1","model": "accounts/fireworks/models/llama-v3p3-70b-instruct","label": "Fireworks",   "tools": True},
    "xai":        {"key": "XAI_API_KEY",         "base": "https://api.x.ai/v1",                  "model": "grok-2-latest",                                    "label": "xAI Grok",    "tools": True},
    "ollama":     {"key": "",                    "base": "http://localhost:11434/v1",            "model": "llama3.1",                                         "label": "Ollama (local)",   "tools": False, "local": True},
    "lmstudio":   {"key": "",                    "base": "http://localhost:1234/v1",             "model": "local-model",                                      "label": "LM Studio (local)","tools": False, "local": True},
    "custom":     {"key": "CUSTOM_API_KEY",      "base": "",                                     "model": "",                                                 "label": "Custom (OpenAI-compatible)", "tools": True},
}

# Cloud providers in auto-select priority order (DeepSeek first = unchanged default).
PRIORITY = ["deepseek", "openai", "openrouter", "groq", "together", "mistral", "fireworks", "xai"]


def _env(prov: str, suffix: str) -> str:
    return os.environ.get(f"{prov.upper()}_{suffix}", "").strip()


def _key_for(prov: str) -> str:
    """Explicit <PROV>_API_KEY wins; else the registry's named key env var."""
    spec = OPENAI_COMPAT.get(prov, {})
    return _env(prov, "API_KEY") or os.environ.get(spec.get("key", ""), "").strip()


def base_for(prov: str) -> str:
    return _env(prov, "BASE_URL") or OPENAI_COMPAT.get(prov, {}).get("base", "")


def _configured(prov: str) -> bool:
    """Usable? Cloud providers need a key; local ones (Ollama/LM Studio) only need
    to be explicitly chosen — we don't probe localhost on every selection."""
    spec = OPENAI_COMPAT.get(prov)
    if not spec:
        return False
    if spec.get("local"):
        return bool(base_for(prov))
    if prov == "custom":
        return bool(_key_for(prov) and base_for(prov))
    return bool(_key_for(prov))


def provider() -> str:
    forced = os.environ.get("DECKFORGE_PROVIDER", "").strip().lower()
    if forced == "deterministic":
        return forced
    if forced in OPENAI_COMPAT and (_configured(forced) or OPENAI_COMPAT[forced].get("local")):
        return forced
    if forced == "anthropic" and os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    for p in PRIORITY:                       # auto: first configured cloud provider
        if _configured(p):
            return p
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    return "deterministic"


def is_openai_compatible(prov: str | None = None) -> bool:
    return (prov or provider()) in OPENAI_COMPAT


def supports_tools(prov: str | None = None) -> bool:
    """Does the active provider support function-calling (the agentic researcher)?"""
    return bool(OPENAI_COMPAT.get(prov or provider(), {}).get("tools"))


def model_for(prov: str) -> str:
    # <PROV>_MODEL covers the legacy DEEPSEEK_MODEL automatically (PROV == DEEPSEEK).
    if prov in OPENAI_COMPAT:
        return (os.environ.get("DECKFORGE_MODEL") or _env(prov, "MODEL")
                or OPENAI_COMPAT[prov]["model"])
    if prov == "anthropic":
        return os.environ.get("DECKFORGE_MODEL") or DEFAULT_MODELS["anthropic"]
    return ""


def has_llm() -> bool:
    return provider() != "deterministic"


def mode() -> str:
    """Short identifier for the UI badge (the active provider id)."""
    return provider()


def status_label() -> dict:
    prov = provider()
    if prov in OPENAI_COMPAT:
        label = OPENAI_COMPAT[prov]["label"]
    elif prov == "anthropic":
        label = "Claude"
    else:
        label = "Built-in AI"
    return {"mode": prov, "llm": prov != "deterministic",
            "label": label, "model": model_for(prov)}


def _local_reachable(prov: str, timeout: float = 0.5) -> bool:
    """Is a local OpenAI-compatible daemon (Ollama/LM Studio) actually responding?
    Cheap GET /models with a short timeout — so the settings UI can show an honest
    status dot instead of 'ready' for a daemon that isn't running."""
    base = base_for(prov).rstrip("/")
    if not base:
        return False
    try:
        req = urllib.request.Request(base + "/models",
                                     headers=_oai_headers(prov, _key_for(prov)))
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status < 500
    except Exception:  # noqa: BLE001
        return False


def list_providers() -> list[dict]:
    """Every provider + whether it's usable — powers a BYO-provider settings UI.
    `configured` is honest per type: cloud = has an API key; local = the daemon is
    actually reachable right now (probed), so a stopped Ollama won't read as 'ready'."""
    out = []
    for p in [*PRIORITY, "ollama", "lmstudio", "custom"]:
        spec = OPENAI_COMPAT[p]
        usable = _local_reachable(p) if spec.get("local") else _configured(p)
        out.append({"id": p, "label": spec["label"], "local": bool(spec.get("local")),
                    "configured": usable, "tools": bool(spec.get("tools")),
                    "vision": bool(spec.get("vision")), "model": model_for(p),
                    "base": base_for(p)})
    out.append({"id": "anthropic", "label": "Claude", "local": False,
                "configured": bool(os.environ.get("ANTHROPIC_API_KEY")), "tools": False,
                "vision": False, "model": DEFAULT_MODELS["anthropic"], "base": ""})
    out.append({"id": "deterministic", "label": "Built-in AI", "local": True,
                "configured": True, "tools": False, "vision": False, "model": "", "base": ""})
    return out


# ---------------------------------------------------------------------------
# Public entry point
# ---------------------------------------------------------------------------
# Transparency: how the LAST generate_deck() actually ran. The UI reads this so a
# silent LLM failure can't masquerade as a successful AI generation (the user
# would otherwise just get a quietly-generic deterministic deck).
last_run: dict = {"degraded": False, "reason": "", "fallback_slides": 0}


def generate_deck(prompt: str, theme_key: str = "midnight", audience: str = "general",
                  detail: str = "medium", slides: int = 0, research: dict | None = None,
                  plan: dict | None = None, progress=None) -> DeckIR:
    global last_run
    last_run = {"degraded": False, "reason": "", "fallback_slides": 0}
    prompt = (prompt or "").strip()
    if not prompt:
        prompt = "A compelling overview presentation"
    deck = None
    if has_llm():
        try:
            import agents  # lazy: agents imports orchestrator at module load
            deck = agents.generate_deck_multiagent(prompt, theme_key, audience, detail, slides,
                                                   research=research, plan=plan, progress=progress)
            last_run["fallback_slides"] = getattr(agents, "last_fallback_count", 0)
        except Exception as e:  # noqa: BLE001
            deck = None
            last_run["reason"] = f"multi-agent failed: {e}"
        if deck is None:  # multi-agent failed → single-shot fallback
            try:
                cand = _generate_llm(prompt, theme_key, audience)
                if cand and not validate_deck_structure(cand):
                    deck = cand
            except Exception as e:  # noqa: BLE001
                last_run["reason"] = last_run["reason"] or f"single-shot failed: {e}"
    if deck is None:  # no provider / all LLM paths failed → deterministic
        if has_llm():                      # an AI provider IS set but every path failed
            last_run["degraded"] = True
            last_run["reason"] = last_run["reason"] or "all LLM paths failed"
        deck = _generate_deterministic(prompt, theme_key, audience)
    # always hand back a structurally clean, renderable deck
    deck, _ = auto_repair(deck)
    return deck


def rewrite_action_titles(deck: DeckIR) -> tuple[DeckIR, list[str]]:
    """LLM pass: rewrite weak topic-titles into claim-titles grounded in each
    slide's own content. No-op (returns unchanged) when no provider is set."""
    if not has_llm():
        return deck, []
    weak = [f for f in critique(deck)["findings"]
            if f["dim"] == "narrative" and f.get("fixable") and f["slide"] is not None]
    if not weak:
        return deck, []
    targets = []
    for f in weak:
        i = f["slide"]
        sl = deck.slides[i]
        ctx = " · ".join(t for _, t in _slide_texts(sl.content))[:400]
        targets.append({"i": i, "title": sl.content.get("title", ""), "context": ctx})

    sysmsg = ("You rewrite weak presentation slide titles into strong ACTION TITLES "
              "— a single claim that states the slide's takeaway, grounded ONLY in the "
              "provided context. Keep them under 9 words. Output ONLY JSON: "
              '{"titles": {"<index>": "<new title>"}}.')
    user = "Rewrite each title as a claim:\n" + json.dumps(targets, ensure_ascii=False)
    try:
        text = _call_llm(provider(), sysmsg, user)
        data = _extract_json(text) or {}
        new = data.get("titles", {})
    except Exception:  # noqa: BLE001
        return deck, []

    d = deck.model_copy(deep=True)
    changed = []
    for k, v in new.items():
        try:
            i = int(k)
        except (ValueError, TypeError):
            continue
        if 0 <= i < len(d.slides) and isinstance(v, str) and v.strip():
            old = d.slides[i].content.get("title", "")
            d.slides[i].content["title"] = v.strip()
            changed.append(f"slide {i+1}: '{old}' → '{v.strip()}'")
    return d, changed


def _slide_texts(content):
    """Yield (key, text) human-readable strings from a slide's content."""
    def walk(key, val):
        if isinstance(val, str):
            yield key, val
        elif isinstance(val, dict):
            for k, v in val.items():
                yield from walk(k, v)
        elif isinstance(val, (list, tuple)):
            for v in val:
                yield from walk(key, v)
    for k, v in content.items():
        yield from walk(k, v)


def generate_outline(prompt: str, audience: str = "general") -> list[dict]:
    """The control point: a section outline the user can approve/edit first."""
    deck = generate_deck(prompt, "midnight", audience)
    return [{"archetype": s.archetype,
             "title": s.content.get("title") or s.content.get("value")
             or s.content.get("quote", "")[:60] or ARCHETYPE_INFO[s.archetype]["label"]}
            for s in deck.slides]


# ---------------------------------------------------------------------------
# LLM path
# ---------------------------------------------------------------------------
_SYSTEM = """You are DeckForge, an expert presentation designer and management \
consultant. You write decks with consultant-grade argument quality: action \
titles that state a claim (not topics), one idea per slide, MECE structure, \
claim→evidence flow. You never invent precise statistics; when you use a number \
you keep it round and clearly illustrative.

You output ONLY a single JSON object matching the DeckForge Intent IR. No prose, \
no markdown fences."""

_IR_GUIDE = """The deck JSON shape:
{
 "title": str, "subtitle": str, "author": str, "theme_key": "<one of THEMES>",
 "slides": [ { "archetype": "<one of ARCHETYPES>", "content": {...}, "notes": str } ]
}

Content shape PER archetype (use these keys exactly):
- cover:      {kicker, title, subtitle, footer}
- section:    {num:"01", title, subtitle}
- agenda:     {kicker, title, items:[str,...]}            (3-6 items)
- kpi:        {kicker, title, items:[{value,label,delta?,up?bool}], caption?}  (2-4)
- stat:       {kicker, value:"73%", context, caption?}
- bento:      {kicker, title, tiles:[{icon,title,body,span?int,tall?bool}]}    (3-6)
- comparison: {kicker, title, columns:["",A,B,C], highlight:int, rows:[[label, v, v, v]]}
              (cell value may be true/false for ticks, or a string)
- process:    {kicker, title, steps:[{title, body}]}      (3-5)
- split:      {kicker, title, body:[str,...], visual:{kind:"stack",
              items:[{icon,title,sub,tag?}]}}
- chart:      {kicker, title, chart:"bar", cats:[str], values:[num], fmt?, caption?}
              or chart:"line"{labels,values} / "donut"{segments:[{label,value,color}]}
              / "radar"{axes:[str], series:[{name,values:[num],color}], vmax?}
- pricing:    {kicker, title, plans:[{name,price,period,features:[str],featured?,cta}]}
- quote:      {quote, attribution}
- cta:        {kicker, title, subtitle, button}

icons available: layers, shield, wand, target, bar, globe, type, palette, grid,
gauge, code, check, x, arrow-right, rocket, zap, lock, users, chart, sparkles.

Rules: 9-13 slides. Start with cover, end with cta. Use a section divider before
each major part. Titles must be claims ("Exports break on handoff"), not topics
("Exports"). Keep every slide to one idea. Pick the archetype that best fits each
idea — vary them."""


def _call_llm(prov: str, system: str, user: str) -> str:
    """Dispatch one chat completion to the active provider; returns raw text."""
    if prov in OPENAI_COMPAT:
        return _call_openai_compatible(prov, system, user)
    if prov == "anthropic":
        return _call_anthropic(system, user)
    return ""


def _content_text(content) -> str:
    """Normalise an assistant message's content: most providers return a string,
    but a few (OpenRouter/multimodal) return a list of {type,text} parts."""
    if isinstance(content, list):
        return "".join(p.get("text", "") for p in content if isinstance(p, dict))
    return content or ""


def _oai_headers(prov: str, key: str) -> dict:
    h = {"Content-Type": "application/json"}
    if key:
        h["Authorization"] = f"Bearer {key}"
    if prov == "openrouter":                 # OpenRouter wants attribution headers
        h["HTTP-Referer"] = "https://deckforge.local"
        h["X-Title"] = "DeckForge"
    return h


def _oai_endpoint(prov: str):
    """(base_url, api_key) for an OpenAI-compatible provider, or raise a clear error."""
    base = base_for(prov).rstrip("/")
    if not base:
        raise RuntimeError(f"no base_url for provider {prov!r} (set {prov.upper()}_BASE_URL)")
    key = _key_for(prov) or ("ollama" if OPENAI_COMPAT.get(prov, {}).get("local") else "")
    return base, key


def _call_openai_compatible(prov: str, system: str, user: str,
                            temperature: float = 0.7, max_tokens: int = 8000) -> str:
    """One chat completion over the OpenAI-compatible wire format (urllib, no SDK).
    The ONLY thing that differs across DeepSeek/OpenAI/OpenRouter/Groq/Ollama/… is
    base_url + api_key + model — so they all flow through here."""
    base, key = _oai_endpoint(prov)
    body = json.dumps({
        "model": model_for(prov),
        "messages": [{"role": "system", "content": system},
                     {"role": "user", "content": user}],
        "temperature": temperature, "max_tokens": max_tokens, "stream": False,
    }).encode("utf-8")
    req = urllib.request.Request(base + "/chat/completions", data=body,
                                 headers=_oai_headers(prov, key))
    with urllib.request.urlopen(req, timeout=180) as r:
        data = json.loads(r.read().decode("utf-8"))
    return _content_text(data["choices"][0]["message"]["content"])


def _call_deepseek(system: str, user: str) -> str:   # back-compat shim
    return _call_openai_compatible("deepseek", system, user)


def call_tools(messages: list, tools: list, temperature: float = 0.3,
               max_tokens: int = 1500, prov: str | None = None) -> dict:
    """One chat turn WITH function-calling tools on the active (or given)
    OpenAI-compatible provider. Returns the raw assistant message dict (which may
    carry `tool_calls`) — this is what the agentic researcher drives."""
    prov = prov or provider()
    if not supports_tools(prov):
        raise RuntimeError(f"provider {prov!r} does not support function calling")
    base, key = _oai_endpoint(prov)
    body = json.dumps({
        "model": model_for(prov), "messages": messages, "tools": tools,
        "tool_choice": "auto", "temperature": temperature,
        "max_tokens": max_tokens, "stream": False,
    }).encode("utf-8")
    req = urllib.request.Request(base + "/chat/completions", data=body,
                                 headers=_oai_headers(prov, key))
    with urllib.request.urlopen(req, timeout=120) as r:
        data = json.loads(r.read().decode("utf-8"))
    return data["choices"][0]["message"]


def call_deepseek_tools(messages: list, tools: list, temperature: float = 0.3,
                        max_tokens: int = 1500) -> dict:   # back-compat alias
    return call_tools(messages, tools, temperature, max_tokens)


# ---- vision (multimodal) ---------------------------------------------------
def vision_provider() -> str:
    """Which provider can read images? Prefer a vision-capable active provider,
    else OpenRouter (the proven path), else any configured one declaring `vision`."""
    p = provider()
    if p in OPENAI_COMPAT and (OPENAI_COMPAT[p].get("vision") or _env(p, "VISION_MODEL")):
        return p
    if _configured("openrouter"):
        return "openrouter"
    for cand in PRIORITY:
        if _configured(cand) and (OPENAI_COMPAT[cand].get("vision") or _env(cand, "VISION_MODEL")):
            return cand
    return ""


def has_vision() -> bool:
    return bool(vision_provider())


def vision_model_for(prov: str) -> str:
    return (_env(prov, "VISION_MODEL") or OPENAI_COMPAT.get(prov, {}).get("vision")
            or model_for(prov))


def call_vision(prompt: str, image_bytes: bytes, media_type: str = "image/png",
                prov: str | None = None, max_tokens: int = 900) -> str:
    """Send one image + a text prompt to a vision model; returns raw text. Uses the
    OpenAI-compatible multimodal `image_url` data-URI form. Raises if no vision
    provider is configured (callers degrade to non-vision heuristics)."""
    prov = prov or vision_provider()
    if not prov:
        raise RuntimeError("no vision-capable provider configured "
                           "(set OPENROUTER_API_KEY or <PROV>_VISION_MODEL)")
    base, key = _oai_endpoint(prov)
    b64 = base64.b64encode(image_bytes).decode()
    body = json.dumps({
        "model": vision_model_for(prov), "max_tokens": max_tokens,
        "messages": [{"role": "user", "content": [
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": f"data:{media_type};base64,{b64}"}},
        ]}],
    }).encode("utf-8")
    req = urllib.request.Request(base + "/chat/completions", data=body,
                                 headers=_oai_headers(prov, key))
    with urllib.request.urlopen(req, timeout=120) as r:
        data = json.loads(r.read().decode("utf-8"))
    return _content_text(data["choices"][0]["message"]["content"])


def _call_anthropic(system: str, user: str) -> str:
    import anthropic  # local import; only on the Anthropic path
    client = anthropic.Anthropic()
    resp = client.messages.create(
        model=model_for("anthropic"), max_tokens=8000, system=system,
        messages=[{"role": "user", "content": user}],
    )
    return "".join(b.text for b in resp.content if getattr(b, "type", "") == "text")


def _generate_llm(prompt: str, theme_key: str, audience: str) -> DeckIR | None:
    from deckforge import list_themes

    guide = (_IR_GUIDE
             .replace("THEMES", "/".join(list_themes()))
             .replace("ARCHETYPES", "/".join(ARCHETYPE_INFO.keys())))
    user = (f"Audience: {audience}\nTheme to use: {theme_key}\n\n"
            f"Build a deck for this request:\n\"\"\"\n{prompt}\n\"\"\"\n\n{guide}")

    text = _call_llm(provider(), _SYSTEM, user)
    data = _extract_json(text)
    if not data:
        return None
    data.setdefault("theme_key", theme_key)
    # be liberal in what we accept; drop slides that don't parse
    slides = []
    for s in data.get("slides", []):
        try:
            slides.append(SlideIR(**s))
        except Exception:  # noqa: BLE001
            continue
    data["slides"] = [s.model_dump() for s in slides]
    try:
        return DeckIR(**data)
    except Exception:  # noqa: BLE001
        return None


def _extract_json(text: str) -> dict | None:
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(json)?", "", text).rsplit("```", 1)[0].strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        m = re.search(r"\{.*\}", text, re.DOTALL)
        if m:
            try:
                return json.loads(m.group(0))
            except json.JSONDecodeError:
                return None
    return None


# ---------------------------------------------------------------------------
# Deterministic path — always works, structurally excellent
# ---------------------------------------------------------------------------
_STOP = {"a", "an", "the", "for", "to", "of", "on", "in", "and", "or", "with",
         "about", "presentation", "deck", "slides", "slide", "create", "make",
         "build", "generate", "pitch", "overview", "intro", "introduction"}


def _topic(prompt: str) -> str:
    """A clean, title-cased topic phrase pulled from the prompt."""
    # take the first clause, strip leading command verbs
    clause = re.split(r"[.\n:]", prompt, 1)[0]
    clause = re.sub(r"^\s*(create|make|build|generate|design|write)\s+"
                    r"(a|an|the)?\s*(deck|presentation|pitch)?\s*(about|on|for)?\s*",
                    "", clause, flags=re.I).strip()
    clause = re.sub(r"\s+", " ", clause)
    if not clause:
        clause = prompt.strip()
    words = clause.split()
    phrase = " ".join(words[:8])
    return phrase[:1].upper() + phrase[1:] if phrase else "Your Topic"


def _keywords(prompt: str, n: int = 6) -> list[str]:
    seen, out = set(), []
    for w in re.findall(r"[A-Za-z][A-Za-z\-]+", prompt.lower()):
        if w in _STOP or len(w) < 3 or w in seen:
            continue
        seen.add(w)
        out.append(w.capitalize())
        if len(out) >= n:
            break
    while len(out) < n:  # never starve the layouts
        out.append(["Strategy", "Execution", "Impact", "Growth", "Quality",
                    "Scale"][len(out) % 6])
    return out


def _generate_deterministic(prompt: str, theme_key: str, audience: str) -> DeckIR:
    topic = _topic(prompt)
    kw = _keywords(prompt)
    icons = ["target", "rocket", "shield", "bar", "globe", "zap"]

    aud_line = {
        "executive": "Built for an executive audience — lead with the decision.",
        "sales": "A sales narrative — problem, value, proof, ask.",
        "technical": "For a technical audience — how it works, then why it wins.",
        "investor": "An investor story — market, wedge, traction, ask.",
    }.get(audience, "A clear, persuasive walk-through.")

    slides: list[SlideIR] = [
        SlideIR(archetype="cover", content={
            "kicker": "DeckForge · 2026",
            "title": topic,
            "subtitle": aud_line,
            "footer": "Generated with DeckForge — fully editable",
        }),
        SlideIR(archetype="agenda", content={
            "kicker": "What's inside",
            "title": "The story, end to end",
            "items": [
                f"Why {topic.lower()} matters now",
                "The core idea in one picture",
                f"The {len(kw)} things that make it work",
                "How it compares to the alternatives",
                "The plan and the ask",
            ],
        }),
        SlideIR(archetype="section", content={
            "num": "01", "title": "Why now",
            "subtitle": f"The case for {topic.lower()}.",
        }),
        SlideIR(archetype="stat", content={
            "kicker": "The opportunity",
            "value": "3.5×",
            "context": f"Teams that get {topic.lower()} right move materially "
                       f"faster than those that don't.",
            "caption": "Illustrative — replace with your own data source.",
        }),
        SlideIR(archetype="bento", content={
            "kicker": "The core idea",
            "title": f"{len(kw)} pillars that make it work",
            "tiles": [
                {"icon": icons[i % len(icons)], "title": k,
                 "body": f"What '{k}' contributes and why it matters to the outcome."}
                for i, k in enumerate(kw)
            ],
        }),
        SlideIR(archetype="split", content={
            "kicker": "How it works",
            "title": "One idea, three moving parts",
            "body": [
                f"{kw[0]} sets the foundation.",
                f"{kw[1]} drives the core mechanism.",
                f"{kw[2]} turns it into a result you can measure.",
            ],
            "visual": {"kind": "stack", "items": [
                {"icon": "code", "title": kw[0], "sub": "The foundation", "tag": "BASE"},
                {"icon": "zap", "title": kw[1], "sub": "The engine", "tag": "CORE"},
                {"icon": "target", "title": kw[2], "sub": "The outcome", "tag": "RESULT"},
            ]},
        }),
        SlideIR(archetype="comparison", content={
            "kicker": "The landscape",
            "title": "Why this beats the status quo",
            "columns": ["", "This approach", "Status quo", "Do nothing"],
            "highlight": 1,
            "rows": [
                ["Speed to value", True, "Partial", False],
                ["Cost over time", True, False, "High"],
                ["Adaptable", True, "Partial", False],
                ["Measurable impact", True, True, False],
            ],
        }),
        SlideIR(archetype="chart", content={
            "kicker": "The proof",
            "title": "The trend points one way",
            "chart": "bar",
            "cats": kw[:4],
            "values": [42, 58, 71, 86],
            "fmt": "0",
            "caption": "Illustrative figures — bind to your own data in the editor.",
        }),
        SlideIR(archetype="section", content={
            "num": "02", "title": "The plan",
            "subtitle": "What happens next, and what we're asking for.",
        }),
        SlideIR(archetype="process", content={
            "kicker": "Roadmap",
            "title": "Four steps to get there",
            "steps": [
                {"title": "Start", "body": f"Stand up {kw[0].lower()} and baseline today."},
                {"title": "Build", "body": f"Ship {kw[1].lower()} to a first audience."},
                {"title": "Prove", "body": "Measure impact against the baseline."},
                {"title": "Scale", "body": "Roll out broadly with confidence."},
            ],
        }),
        SlideIR(archetype="quote", content={
            "quote": "The difference between keeping up\nand setting the pace.",
            "attribution": "— The thesis of this deck",
        }),
        SlideIR(archetype="cta", content={
            "kicker": "The ask",
            "title": "Let's make it happen",
            "subtitle": "Everything here is fully editable — change a word, a number, "
                        "or the whole theme, then export to PowerPoint.",
            "button": "Get started  →",
        }),
    ]
    return DeckIR(
        title=topic, subtitle=aud_line, author="DeckForge",
        theme_key=theme_key, slides=slides,
    )
