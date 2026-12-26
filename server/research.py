"""
Web research for grounded deck generation (Phase 9).

Turns a topic (and/or user-supplied source URLs) into a compact, citation-tagged
RESEARCH BRIEF the architect can ground its plan in — so generated decks are
factual and source-backed, then exported as a fully-editable PPTX (no rival
chains research → build → editable export).

BUDGET-FIRST: this adds ZERO LLM calls. Search is a plain web-search API call;
pages are fetched (SSRF-guarded) and reduced to text deterministically; the brief
is assembled by truncation. The DeepSeek budget is untouched.

Search is provider-agnostic (same registry shape as imagegen / the LLM router):
  KEYED (better quality, used first when a key is present):
    tavily  — TAVILY_API_KEY       (returns snippets directly; cheapest)
    brave   — BRAVE_API_KEY
    serper  — SERPER_API_KEY       (Google via serper.dev)
    bing    — BING_SEARCH_KEY
  KEYLESS (always available, the default fallback — NO API key needed):
    duckduckgo — DuckDuckGo HTML endpoint (real web results)
    wikipedia  — Wikipedia search API (reliable encyclopedic grounding)
So "Research the web" works out of the box with no key at all. (DeepSeek's own API
has no built-in web search — its `tools` only support developer-defined functions —
so the keyless engine here is also what backs the optional DeepSeek-agentic mode.)
"""
from __future__ import annotations

import html as _htmllib
import json
import os
import re
import urllib.parse
import urllib.request
from urllib.parse import urlparse

MAX_SOURCES = 6
_BRIEF_CAP = 6500
_PER_SOURCE_CAP = 1500


def _domain(url: str) -> str:
    try:
        return urlparse(url).hostname or url
    except Exception:  # noqa: BLE001
        return url


def _get_json(url, headers=None, timeout=15):
    req = urllib.request.Request(url, headers=headers or {"User-Agent": "DeckForge/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
        return json.loads(r.read().decode())


def _post_json(url, payload, headers, timeout=20):
    req = urllib.request.Request(url, data=json.dumps(payload).encode(),
                                 headers={"Content-Type": "application/json", **headers})
    with urllib.request.urlopen(req, timeout=timeout) as r:  # noqa: S310
        return json.loads(r.read().decode())


# ----------------------------------------------------------------- providers
def _tavily(query, n):
    out = _post_json("https://api.tavily.com/search",
                     {"api_key": os.getenv("TAVILY_API_KEY"), "query": query,
                      "max_results": n, "search_depth": "basic"}, {})
    return [{"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("content", "")}
            for r in out.get("results", []) if r.get("url")]


def _brave(query, n):
    q = urllib.parse.quote(query)
    out = _get_json(f"https://api.search.brave.com/res/v1/web/search?q={q}&count={n}",
                    {"X-Subscription-Token": os.getenv("BRAVE_API_KEY"), "Accept": "application/json"})
    return [{"title": r.get("title", ""), "url": r.get("url", ""), "snippet": r.get("description", "")}
            for r in (out.get("web", {}).get("results", []))[:n] if r.get("url")]


def _serper(query, n):
    out = _post_json("https://google.serper.dev/search", {"q": query, "num": n},
                     {"X-API-KEY": os.getenv("SERPER_API_KEY")})
    return [{"title": r.get("title", ""), "url": r.get("link", ""), "snippet": r.get("snippet", "")}
            for r in out.get("organic", [])[:n] if r.get("link")]


def _bing(query, n):
    q = urllib.parse.quote(query)
    out = _get_json(f"https://api.bing.microsoft.com/v7.0/search?q={q}&count={n}",
                    {"Ocp-Apim-Subscription-Key": os.getenv("BING_SEARCH_KEY")})
    return [{"title": r.get("name", ""), "url": r.get("url", ""), "snippet": r.get("snippet", "")}
            for r in (out.get("webPages", {}).get("value", []))[:n] if r.get("url")]


# ----------------------------------------------------------- KEYLESS providers
_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
       "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")
_TAG = re.compile(r"<[^>]+>")
_DDG_A = re.compile(r'<a[^>]+class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', re.S)
_DDG_SNIP = re.compile(r'class="result__snippet"[^>]*>(.*?)</a>', re.S)


def _clean(s: str) -> str:
    return _htmllib.unescape(_TAG.sub("", s or "")).strip()


def _ddg_realurl(href: str) -> str:
    """DuckDuckGo wraps results in //duckduckgo.com/l/?uddg=<real-url>. Unwrap it."""
    if "uddg=" in href:
        q = urllib.parse.urlparse("https:" + href if href.startswith("//") else href).query
        got = urllib.parse.parse_qs(q).get("uddg")
        if got:
            return got[0]
    return href


def _duckduckgo(query, n):
    """DuckDuckGo HTML endpoint — real web results, NO API key."""
    data = urllib.parse.urlencode({"q": query, "kl": "us-en"}).encode()
    req = urllib.request.Request("https://html.duckduckgo.com/html/", data=data,
                                 headers={"User-Agent": _UA,
                                          "Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=15) as r:  # noqa: S310
        page = r.read().decode("utf-8", "ignore")
    anchors = _DDG_A.findall(page)
    snips = _DDG_SNIP.findall(page)
    out = []
    for i, (href, title) in enumerate(anchors[:n]):
        url = _ddg_realurl(href)
        if not url.startswith("http"):
            continue
        out.append({"title": _clean(title), "url": url,
                    "snippet": _clean(snips[i]) if i < len(snips) else ""})
    return out


def _wikipedia(query, n):
    """Wikipedia search API — keyless, reliable encyclopedic grounding."""
    q = urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": query,
                                "format": "json", "srlimit": n})
    out = _get_json(f"https://en.wikipedia.org/w/api.php?{q}", {"User-Agent": _UA})
    res = []
    for r in out.get("query", {}).get("search", [])[:n]:
        title = r.get("title", "")
        if not title:
            continue
        slug = urllib.parse.quote(title.replace(" ", "_"))
        res.append({"title": title, "url": f"https://en.wikipedia.org/wiki/{slug}",
                    "snippet": _clean(r.get("snippet", ""))})
    return res


def _keyless(query, n):
    """Always-on fallback: DuckDuckGo web results, topped up / backed by Wikipedia.
    Never raises — returns whatever it can so research works with no key."""
    out, seen = [], set()
    for fn in (_duckduckgo, _wikipedia):
        if len(out) >= n:
            break
        try:
            for r in fn(query, n) or []:
                u = r.get("url", "")
                if u and u not in seen:
                    seen.add(u)
                    out.append(r)
                    if len(out) >= n:
                        break
        except Exception:  # noqa: BLE001
            continue
    return out[:n]


PROVIDERS = {
    "tavily": {"fn": _tavily, "env": "TAVILY_API_KEY", "label": "Tavily", "keyless": False},
    "brave": {"fn": _brave, "env": "BRAVE_API_KEY", "label": "Brave Search", "keyless": False},
    "serper": {"fn": _serper, "env": "SERPER_API_KEY", "label": "Serper (Google)", "keyless": False},
    "bing": {"fn": _bing, "env": "BING_SEARCH_KEY", "label": "Bing", "keyless": False},
    "duckduckgo": {"fn": _duckduckgo, "env": None, "label": "DuckDuckGo (keyless)", "keyless": True},
    "wikipedia": {"fn": _wikipedia, "env": None, "label": "Wikipedia (keyless)", "keyless": True},
}
_KEYED = ("tavily", "brave", "serper", "bing")


def _available(name) -> bool:
    p = PROVIDERS[name]
    return True if p.get("keyless") else bool(os.getenv(p["env"]))


def _select():
    """A keyed provider when its key is set (best quality), else the always-on
    keyless engine. Force one with RESEARCH_PROVIDER=tavily|duckduckgo|..."""
    want = (os.getenv("RESEARCH_PROVIDER") or "").strip().lower()
    if want in PROVIDERS and _available(want):
        return PROVIDERS[want]["fn"]
    for name in _KEYED:
        if _available(name):
            return PROVIDERS[name]["fn"]
    return _keyless                          # keyless fallback — always works


def status() -> dict:
    return {"providers": [{"name": n, "label": p["label"], "available": _available(n),
                           "keyless": bool(p.get("keyless"))}
                          for n, p in PROVIDERS.items()],
            "can_search": True}             # keyless engine means search always works


def available() -> bool:
    """True if research can produce a brief at all — always True now (keyless engine)."""
    return True


# ----------------------------------------------------------------- fetch + brief
def _page_text(url: str) -> str:
    """SSRF-guarded fetch → plain text (reuses the branding/importer helpers)."""
    try:
        from branding import _fetch                  # _fetch guards via _assert_public
        from importer import html_to_text
        return _htmllib.unescape(html_to_text(_fetch(url, cap=400_000)))[:_PER_SOURCE_CAP]
    except Exception:  # noqa: BLE001
        return ""


def gather(query: str, urls=None, max_sources: int = MAX_SOURCES) -> dict:
    """Return {brief, sources:[{title,url}], used:int, searched:bool}. Never raises."""
    query = (query or "").strip()
    urls = [u.strip() for u in (urls or []) if isinstance(u, str) and u.strip()]
    candidates: list[dict] = []
    searched = False
    if urls:                                          # explicit sources win
        candidates = [{"title": _domain(u), "url": u, "snippet": ""} for u in urls[:max_sources]]
    else:
        fn = _select()
        if fn and query:
            searched = True
            try:
                candidates = fn(query, max_sources) or []
            except Exception:  # noqa: BLE001
                candidates = []
    blocks, out_sources = [], []
    for i, s in enumerate(candidates[:max_sources], 1):
        url = s.get("url", "")
        if not url:
            continue
        text = (s.get("snippet") or "").strip()
        if len(text) < 400:                            # enrich short/empty snippets by fetching
            page = _page_text(url)
            if page:
                text = (text + "\n" + page).strip()[:_PER_SOURCE_CAP]
        title = s.get("title") or _domain(url)
        blocks.append(f"[{i}] {title} ({_domain(url)})\n{text}".strip())
        out_sources.append({"title": title[:90], "url": url})
    brief = "\n\n".join(blocks)[:_BRIEF_CAP]
    return {"brief": brief, "sources": out_sources, "used": len(out_sources), "searched": searched}


# ----------------------------------------------------------- agentic (DeepSeek)
# DeepSeek can't search the web itself, but it CAN call developer-defined functions.
# So we hand it web_search + web_fetch (backed by the same keyless/keyed engine) and
# let it decide what to look up and read. Costs a few DeepSeek calls (opt-in).
_AGENT_SYS = (
    "You are a meticulous web-research agent for a presentation generator. Use the "
    "web_search tool to find authoritative, CURRENT sources on the topic, then web_fetch "
    "the 3-5 most relevant to read their full content. Prefer primary and reputable "
    "sources; follow the strongest leads. Do 1-3 searches and fetch the best results. "
    "When you have gathered enough solid material, reply with the single word DONE — "
    "do not write a summary (the deck is built from the sources you read)."
)
_TOOLS = [
    {"type": "function", "function": {
        "name": "web_search", "description": "Search the web; returns titles, URLs and snippets.",
        "parameters": {"type": "object", "properties": {
            "query": {"type": "string", "description": "the search query"}}, "required": ["query"]}}},
    {"type": "function", "function": {
        "name": "web_fetch", "description": "Fetch a URL and return its main text content.",
        "parameters": {"type": "object", "properties": {
            "url": {"type": "string", "description": "the page URL to read"}}, "required": ["url"]}}},
]


def _run_tool(name: str, args: dict, ctx: dict, max_sources: int) -> str:
    """Execute one tool the agent requested. Records sources into ctx and returns a
    short text result to feed back to the model."""
    if name == "web_search":
        q = (args.get("query") or "").strip()
        if not q:
            return "(empty query)"
        try:
            results = (_select()(q, max_sources) or [])
        except Exception:  # noqa: BLE001
            results = []
        lines = []
        for r in results:
            u = r.get("url", "")
            if u:
                ctx["found"].setdefault(u, {"title": r.get("title", ""), "snippet": r.get("snippet", "")})
                lines.append(f"- {r.get('title','')} | {u}\n  {(r.get('snippet','') or '')[:200]}")
        return "Search results:\n" + ("\n".join(lines) if lines else "(no results)")
    if name == "web_fetch":
        u = (args.get("url") or "").strip()
        if not u:
            return "(empty url)"
        text = _page_text(u)
        title = ctx["found"].get(u, {}).get("title") or _domain(u)
        ctx["fetched"][u] = {"title": title, "text": text}
        return (text[:1800] if text else "(could not fetch this URL)")
    return "(unknown tool)"


def agentic_gather(query: str, max_sources: int = MAX_SOURCES, max_rounds: int = 4) -> dict:
    """DeepSeek-driven research: the model calls web_search / web_fetch to decide what
    to look up. We run the tools, collect the sources it reads, and assemble the same
    citation brief gather() produces. Falls back to deterministic gather() if the model
    isn't available or anything fails. Returns the gather() shape (+ agentic flag)."""
    query = (query or "").strip()
    try:
        import orchestrator
        # agentic research needs any function-calling provider (not just DeepSeek).
        if not (orchestrator.has_llm() and orchestrator.supports_tools()):
            return {**gather(query, max_sources=max_sources), "agentic": False}
    except Exception:  # noqa: BLE001
        return {**gather(query, max_sources=max_sources), "agentic": False}

    ctx = {"found": {}, "fetched": {}}
    messages = [
        {"role": "system", "content": _AGENT_SYS},
        {"role": "user", "content": f"Research this topic for a presentation and gather solid, "
         f"current, source-backed facts:\n\n\"\"\"\n{query}\n\"\"\"\n\nAim for about {max_sources} "
         f"good sources."},
    ]
    try:
        for _ in range(max_rounds):
            msg = orchestrator.call_deepseek_tools(messages, _TOOLS)
            messages.append(msg)
            calls = msg.get("tool_calls") or []
            if not calls:
                break                                  # model replied DONE / no more tools
            for tc in calls:
                fn = tc.get("function", {}) or {}
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except Exception:  # noqa: BLE001
                    args = {}
                result = _run_tool(fn.get("name", ""), args, ctx, max_sources)
                messages.append({"role": "tool", "tool_call_id": tc.get("id", ""),
                                 "content": result[:2000]})
            if len(ctx["fetched"]) >= max_sources:
                break                                  # enough read — stop to save budget
    except Exception:  # noqa: BLE001
        pass

    # prefer the sources the agent actually READ; top up with search snippets.
    ordered = list(ctx["fetched"].items())
    for u, info in ctx["found"].items():
        if u not in ctx["fetched"]:
            ordered.append((u, {"title": info.get("title", ""), "text": info.get("snippet", "")}))
    if not ordered:
        return {**gather(query, max_sources=max_sources), "agentic": False}   # nothing → fallback

    blocks, sources = [], []
    for i, (url, info) in enumerate(ordered[:max_sources], 1):
        text = (info.get("text") or "").strip()
        if len(text) < 400:                            # enrich thin snippets by fetching
            page = _page_text(url)
            if page:
                text = (text + "\n" + page).strip()
        text = text[:_PER_SOURCE_CAP]
        title = info.get("title") or _domain(url)
        blocks.append(f"[{i}] {title} ({_domain(url)})\n{text}".strip())
        sources.append({"title": title[:90], "url": url})
    return {"brief": "\n\n".join(blocks)[:_BRIEF_CAP], "sources": sources,
            "used": len(sources), "searched": True, "agentic": True}


# ----------------------------------------------------------- synthesize a brief
_SYNTH_SYS = (
    "You are a research analyst preparing the brief for a presentation. Using ONLY the "
    "SOURCES provided, write a concise, fact-rich brief on the user's TOPIC that keeps "
    "their angle. Lead with the core thesis in one line, then 6-9 specific facts, figures "
    "and arguments a deck should cover — use the REAL numbers from the sources, don't "
    "invent any. Plain text (no markdown headers), about 180-280 words. End with a line "
    "'Sources:' followed by the numbered source URLs."
)


def synthesize_brief(prompt: str, data: dict) -> str:
    """Turn gathered sources into a clean, fact-rich brief to drop straight into the
    prompt box. One LLM call; falls back to a plain assembled list if no LLM/sources."""
    sources = data.get("sources", []) or []
    raw = (data.get("brief") or "").strip()
    src_list = "\n".join(f"[{i}] {s.get('title','')} - {s.get('url','')}"
                         for i, s in enumerate(sources, 1))
    if not sources:
        return prompt                                  # nothing found → leave prompt as-is
    try:
        import orchestrator
        if orchestrator.has_llm():
            user = f"TOPIC:\n{prompt}\n\nSOURCES:\n{raw}\n\nSOURCE LIST:\n{src_list}"
            text = orchestrator._call_llm(orchestrator.provider(), _SYNTH_SYS, user).strip()
            if text:
                return text
    except Exception:  # noqa: BLE001
        pass
    # deterministic fallback: the topic + the sources it found
    bullets = "\n".join(f"- {s.get('title','')} ({_domain(s.get('url',''))})" for s in sources)
    return f"{prompt}\n\nKey sources found:\n{bullets}\n\nSources:\n{src_list}"
