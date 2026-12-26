"""
Self-contained visual assets: inline line-icons and SVG chart generators.

Everything here renders offline with no CDN/network dependency, so the HTML
deck (and its headless-Chrome PDF) is fully portable. Icons use `currentColor`
so slide CSS controls their colour; charts follow "no chartjunk" rules:
one accent hue, direct value labels, no gridline noise.
"""
from __future__ import annotations

import math
import re

# ---- icons (24x24, stroke, round caps -- a clean Lucide-style set) ----------
_ICON_PATHS: dict[str, str] = {
    "arrow-right": '<path d="M5 12h14"/><path d="m13 6 6 6-6 6"/>',
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "x": '<path d="M18 6 6 18"/><path d="M6 6l12 12"/>',
    "zap": '<path d="M13 2 3 14h8l-1 8 10-12h-8z"/>',
    "layers": '<path d="m12 2 9 5-9 5-9-5 9-5Z"/><path d="m3 12 9 5 9-5"/><path d="m3 17 9 5 9-5"/>',
    "grid": '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/>',
    "code": '<path d="m9 18-6-6 6-6"/><path d="m15 6 6 6-6 6"/>',
    "sparkle": '<path d="M12 2.5 14 9l6.5 2-6.5 2L12 21.5 10 13l-6.5-2L10 9z"/>',
    "bar": '<path d="M4 20V10"/><path d="M10 20V4"/><path d="M16 20v-7"/><path d="M22 20H2"/>',
    "lock": '<rect x="4" y="10" width="16" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
    "globe": '<circle cx="12" cy="12" r="9.5"/><path d="M2.5 12h19"/><path d="M12 2.5c2.8 3 2.8 16 0 19"/><path d="M12 2.5c-2.8 3-2.8 16 0 19"/>',
    "rocket": '<path d="M5 16c-1.5 1.3-2 5-2 5s3.7-.5 5-2c.8-.9.7-2.2-.2-3-.9-.8-2.1-.8-2.8 0Z"/><path d="M9 14c5-1 9-5 11-11-6 2-10 6-11 11Z"/><path d="M14 9a2 2 0 1 0 0-.01"/>',
    "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1.4" fill="currentColor" stroke="none"/>',
    "type": '<path d="M4 7V5h16v2"/><path d="M12 5v14"/><path d="M9 19h6"/>',
    "palette": '<path d="M12 2.5a9.5 9.5 0 1 0 0 19c1.4 0 2-1 2-2 0-1.5 1-2 2.5-2H19a2.5 2.5 0 0 0 2.5-2.5C21.5 7 17.2 2.5 12 2.5Z"/><circle cx="7.5" cy="11" r="1.2" fill="currentColor" stroke="none"/><circle cx="12" cy="7.5" r="1.2" fill="currentColor" stroke="none"/><circle cx="16.5" cy="11" r="1.2" fill="currentColor" stroke="none"/>',
    "gauge": '<path d="M3.5 16a9 9 0 1 1 17 0"/><path d="m12 14 4-4"/><circle cx="12" cy="14" r="1.4" fill="currentColor" stroke="none"/>',
    "shield": '<path d="M12 2.5 4 6v6c0 5 3.4 8.2 8 9.5 4.6-1.3 8-4.5 8-9.5V6Z"/><path d="m9 12 2 2 4-4"/>',
    "cpu": '<rect x="6" y="6" width="12" height="12" rx="2"/><path d="M9 1.5v3M15 1.5v3M9 19.5v3M15 19.5v3M1.5 9h3M1.5 15h3M19.5 9h3M19.5 15h3"/>',
    "split": '<path d="M16 3h5v5"/><path d="M8 3H3v5"/><path d="M21 3 3 21"/>',
    "wand": '<path d="m15 4 5 5L9 20l-5-5z"/><path d="M14 7 17 10"/><path d="M5 3v3M3.5 4.5h3M19 14v2M18 15h2"/>',
    # ── expanded catalogue (deck/business concepts) ──────────────────────────
    "users": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
    "user": '<circle cx="12" cy="8" r="4"/><path d="M4 21v-1a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v1"/>',
    "star": '<path d="m12 2 3 6.5 7 .9-5 4.7 1.3 7L12 17.8 5.4 21l1.3-7-5-4.7 7-.9z"/>',
    "heart": '<path d="M12 21s-7-4.6-9.5-9A5 5 0 0 1 12 6a5 5 0 0 1 9.5 6c-2.5 4.4-9.5 9-9.5 9z"/>',
    "eye": '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12Z"/><circle cx="12" cy="12" r="3"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "lightbulb": '<path d="M9 18h6"/><path d="M10 22h4"/><path d="M12 2a6 6 0 0 0-4 10.5c.7.7 1 1.3 1 2.5h6c0-1.2.3-1.8 1-2.5A6 6 0 0 0 12 2Z"/>',
    "dollar": '<path d="M12 1v22"/><path d="M17 6.5C17 4.6 14.8 3.5 12 3.5S7 4.6 7 6.5 9.2 9.5 12 9.5s5 1.1 5 3-2.2 3-5 3-5-1.1-5-3"/>',
    "trending-up": '<path d="M3 17 9 11l4 4 8-8"/><path d="M16 7h5v5"/>',
    "trending-down": '<path d="M3 7l6 6 4-4 8 8"/><path d="M16 17h5v-5"/>',
    "calendar": '<rect x="3" y="4.5" width="18" height="17" rx="2"/><path d="M3 9.5h18M8 2.5v4M16 2.5v4"/>',
    "mail": '<rect x="2.5" y="5" width="19" height="14" rx="2"/><path d="m3 6 9 7 9-7"/>',
    "phone": '<path d="M5 3h3l2 5-2.5 1.5a12 12 0 0 0 5 5L19 14l5 2v3a2 2 0 0 1-2 2A18 18 0 0 1 3 5a2 2 0 0 1 2-2Z"/>',
    "settings": '<circle cx="12" cy="12" r="3.2"/><path d="M19.4 13.5a1 1 0 0 0 .2 1.1l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1 1 0 0 0-1.7.7v.1a2 2 0 1 1-4 0v-.1a1 1 0 0 0-1.7-.7l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1 1 0 0 0-.7-1.7H4a2 2 0 1 1 0-4h.1a1 1 0 0 0 .7-1.7l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1 1 0 0 0 1.7-.7V4a2 2 0 1 1 4 0v.1a1 1 0 0 0 1.7.7l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1 1 0 0 0 .2 1.1"/>',
    "search": '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
    "cloud": '<path d="M17.5 19a4.5 4.5 0 0 0 .5-9 6 6 0 0 0-11.6-1.5A4 4 0 0 0 6.5 19Z"/>',
    "database": '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.7 3.6 3 8 3s8-1.3 8-3V5"/><path d="M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3"/>',
    "flag": '<path d="M4 22V3"/><path d="M4 4h13l-2 3.5L17 11H4"/>',
    "award": '<circle cx="12" cy="9" r="6"/><path d="m9 14-1.5 7L12 18.5 16.5 21 15 14"/>',
    "briefcase": '<rect x="2.5" y="7.5" width="19" height="12" rx="2"/><path d="M8 7.5V6a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v1.5"/><path d="M2.5 12.5h19"/>',
    "message": '<path d="M21 11.5a8 8 0 0 1-11.7 7.1L3 21l2.4-6.3A8 8 0 1 1 21 11.5Z"/>',
    "link": '<path d="M9 15l6-6"/><path d="M10.5 6.5 12 5a4 4 0 0 1 6 6l-1.5 1.5"/><path d="M13.5 17.5 12 19a4 4 0 0 1-6-6l1.5-1.5"/>',
    "download": '<path d="M12 3v12"/><path d="m7 11 5 5 5-5"/><path d="M5 21h14"/>',
    "upload": '<path d="M12 21V9"/><path d="m7 13 5-5 5 5"/><path d="M5 4h14"/>',
    "refresh": '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 4v4h-4"/>',
    "alert": '<path d="M12 3 2.5 20h19z"/><path d="M12 10v4"/><circle cx="12" cy="17.5" r="0.6" fill="currentColor" stroke="none"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v5"/><circle cx="12" cy="8" r="0.7" fill="currentColor" stroke="none"/>',
    "thumbs-up": '<path d="M7 10v11H4V10z"/><path d="M7 10l4-7a2.5 2.5 0 0 1 2.5 2.5V8h5a2 2 0 0 1 2 2.4l-1.3 7A2 2 0 0 1 17 19H7"/>',
    "key": '<circle cx="7.5" cy="15.5" r="4"/><path d="m10.5 12.5 9-9"/><path d="M17 3l3 3M14.5 5.5l2.5 2.5"/>',
    "map-pin": '<path d="M12 22s7-6 7-12a7 7 0 1 0-14 0c0 6 7 12 7 12Z"/><circle cx="12" cy="10" r="2.5"/>',
    "filter": '<path d="M3 4h18l-7 8.5V20l-4 2v-9.5z"/>',
    "book": '<path d="M4 4.5A2.5 2.5 0 0 1 6.5 2H20v17H6.5A2.5 2.5 0 0 0 4 21.5z"/><path d="M4 21.5A2.5 2.5 0 0 1 6.5 19H20"/>',
    "leaf": '<path d="M11 20A7 7 0 0 1 4 13c0-5 4-9 16-9 0 10-5 16-9 16Z"/><path d="M4 21c3-7 7-10 13-12"/>',
    "pie": '<path d="M12 3v9h9a9 9 0 1 0-9-9Z"/><path d="M21.5 14.5A9 9 0 0 1 12 21"/>',
    "activity": '<path d="M2 12h4l3 8 4-16 3 8h6"/>',
    "building": '<rect x="4" y="2.5" width="16" height="19" rx="1.5"/><path d="M9 7h2M13 7h2M9 11h2M13 11h2M9 15h2M13 15h2"/><path d="M10 21.5v-3h4v3"/>',
    "compass": '<circle cx="12" cy="12" r="9.5"/><path d="m15.5 8.5-2 5-5 2 2-5z"/>',
    "box": '<path d="m12 2 9 5v10l-9 5-9-5V7z"/><path d="m12 12 9-5M12 12v10M12 12 3 7"/>',
    "truck": '<path d="M2 6h11v11H2z"/><path d="M13 9h4l3 3v5h-7z"/><circle cx="6" cy="18" r="2"/><circle cx="17" cy="18" r="2"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "minus": '<path d="M5 12h14"/>',
    "scale": '<path d="M12 3v18"/><path d="M7 21h10"/><path d="m5 7 14-2"/><path d="M5 7 2.5 13a3 3 0 0 0 5 0z"/><path d="m19 5-2.5 6a3 3 0 0 0 5 0z"/>',
    "puzzle": '<path d="M9 4a2 2 0 1 1 4 0c0 1 .5 1.5 1.5 1.5H17a1 1 0 0 1 1 1v2.5C18 10 18.5 10.5 19.5 10.5a2 2 0 1 1 0 4C18.5 14.5 18 15 18 16v3a1 1 0 0 1-1 1h-3c-1 0-1.5-.5-1.5-1.5a2 2 0 1 0-4 0C8.5 19.5 8 20 7 20H5a1 1 0 0 1-1-1v-2c0-1 .5-1.5 1.5-1.5a2 2 0 1 0 0-4C5.5 11.5 5 11 5 10V7a1 1 0 0 1 1-1h1.5C8.5 6 9 5.5 9 4Z"/>',
}

# Aliases: AI/free-text names → a canonical icon in the catalogue above. Keeps
# common synonyms from silently collapsing to the placeholder.
_ICON_ALIASES: dict[str, str] = {
    "sparkles": "sparkle", "spark": "sparkle", "magic": "wand", "ai": "sparkle",
    "chart": "bar", "graph": "bar", "analytics": "bar", "bar-chart": "bar",
    "people": "users", "team": "users", "group": "users", "audience": "users",
    "community": "users", "customers": "users", "partnership": "users",
    "person": "user", "profile": "user", "account": "user",
    "money": "dollar", "revenue": "dollar", "cost": "dollar", "price": "dollar",
    "cash": "dollar", "finance": "dollar", "budget": "dollar", "sales": "trending-up",
    "growth": "trending-up", "increase": "trending-up", "up": "trending-up",
    "decline": "trending-down", "decrease": "trending-down", "down": "trending-down",
    "idea": "lightbulb", "innovation": "lightbulb", "insight": "lightbulb",
    "solution": "lightbulb", "tip": "lightbulb",
    "goal": "target", "objective": "target", "mission": "target", "focus": "target",
    "milestone": "flag", "win": "award", "trophy": "award", "quality": "award",
    "success": "award", "achievement": "award",
    "time": "clock", "schedule": "calendar", "date": "calendar", "deadline": "calendar",
    "email": "mail", "contact": "mail", "call": "phone", "support": "phone",
    "config": "settings", "gear": "settings", "settings-gear": "settings",
    "process": "refresh", "cycle": "refresh", "loop": "refresh", "repeat": "refresh",
    "find": "search", "discover": "search", "research": "search", "explore": "compass",
    "strategy": "compass", "direction": "compass", "navigate": "compass",
    "data": "database", "storage": "database", "warehouse": "database",
    "feedback": "message", "chat": "message", "comment": "message",
    "security": "shield", "protection": "shield", "safe": "shield", "trust": "shield",
    "access": "key", "auth": "key", "login": "key", "password": "key",
    "risk": "alert", "warning": "alert", "caution": "alert", "issue": "alert",
    "approve": "thumbs-up", "like": "thumbs-up", "approval": "thumbs-up",
    "location": "map-pin", "place": "map-pin", "region": "globe", "market": "globe",
    "world": "globe", "international": "globe", "reach": "globe",
    "learn": "book", "education": "book", "docs": "book", "guide": "book",
    "knowledge": "book", "training": "book",
    "eco": "leaf", "sustainability": "leaf", "green": "leaf", "environment": "leaf",
    "company": "building", "enterprise": "building", "organization": "building",
    "office": "building", "business": "briefcase", "work": "briefcase", "job": "briefcase",
    "product": "box", "package": "box", "delivery": "truck", "logistics": "truck",
    "shipping": "truck", "speed": "zap", "fast": "zap", "energy": "zap", "power": "zap",
    "performance": "gauge", "metric": "gauge", "kpi": "gauge", "measure": "gauge",
    "metrics": "activity", "health": "activity", "pulse": "activity", "monitor": "activity",
    "share": "pie", "proportion": "pie", "fit": "puzzle", "integration": "puzzle",
    "component": "puzzle", "module": "puzzle", "balance": "scale", "fair": "scale",
    "compare": "scale", "legal": "scale", "design": "palette", "brand": "palette",
    "creative": "palette", "structure": "layers", "stack": "layers", "tech": "cpu",
    "engine": "cpu", "system": "cpu", "develop": "code", "build": "code",
    "engineering": "code", "watch": "eye", "view": "eye", "visibility": "eye",
    "love": "heart", "favorite": "star", "rating": "star", "premium": "star",
    "launch": "rocket", "ship": "rocket", "start": "rocket", "scale-up": "rocket",
    "category": "grid", "format": "type", "content": "type", "text": "type",
    "add": "plus", "remove": "minus", "type-tool": "type",
}

# Search tags per icon — what each one *means* — for offline semantic matching.
_ICON_TAGS: dict[str, str] = {
    "arrow-right": "next forward direction proceed continue go",
    "check": "done complete correct yes success approved verified",
    "x": "no wrong remove close cancel error incorrect",
    "zap": "energy power speed fast electric instant performance",
    "layers": "stack structure tiers levels architecture",
    "grid": "categories sections modules layout dashboard",
    "code": "develop build engineering software programming",
    "sparkle": "ai magic new shine special highlight",
    "bar": "chart graph analytics data metrics compare statistics",
    "lock": "security private secure protected closed",
    "globe": "world international global market region reach web",
    "rocket": "launch growth startup speed ambition ship scale",
    "target": "goal objective aim focus mission precision",
    "type": "text content typography format writing",
    "palette": "design color brand creative theme art",
    "gauge": "performance metric kpi measure speed dashboard",
    "shield": "security protection trust safe defense reliability",
    "cpu": "tech hardware processor system engine compute",
    "split": "branch diverge separate paths divide",
    "wand": "magic transform automatic generate effortless",
    "users": "people team group audience customers community partners",
    "user": "person profile account individual customer",
    "star": "favorite rating quality premium best featured",
    "heart": "love care wellbeing passion health",
    "eye": "view visibility watch monitor observe insight",
    "clock": "time schedule duration deadline timing speed",
    "lightbulb": "idea innovation insight solution creativity",
    "dollar": "money revenue cost price finance budget cash sales",
    "trending-up": "growth increase rise improve sales momentum gain",
    "trending-down": "decline decrease fall drop loss reduction",
    "calendar": "schedule date deadline planning timeline events",
    "mail": "email message contact communication inbox",
    "phone": "call contact support communication mobile",
    "settings": "configure options preferences control setup gear",
    "search": "find discover research explore lookup query",
    "cloud": "storage saas hosting infrastructure online sync",
    "database": "data storage records warehouse backend sql",
    "flag": "milestone goal marker priority checkpoint",
    "award": "win quality success achievement trophy recognition best",
    "briefcase": "business work job corporate professional career",
    "message": "chat feedback comment conversation communication",
    "link": "connect url reference integration relationship",
    "download": "import save get receive fetch",
    "upload": "export send share publish",
    "refresh": "cycle loop repeat renew process iterate sync",
    "alert": "warning risk caution issue danger attention",
    "info": "information detail note help about",
    "thumbs-up": "approve like positive approval satisfaction good",
    "key": "access auth security login credentials unlock",
    "map-pin": "location place region geography address",
    "filter": "refine sort segment narrow funnel criteria",
    "book": "learn education docs knowledge guide training read",
    "leaf": "eco sustainability green environment nature growth",
    "pie": "share proportion percentage distribution composition",
    "activity": "metrics health pulse monitor performance live",
    "building": "company enterprise organization office corporate",
    "compass": "strategy direction navigate explore guidance vision",
    "box": "product package container module asset",
    "truck": "delivery logistics shipping supply transport",
    "plus": "add new create increase more",
    "minus": "remove subtract less reduce",
    "scale": "balance fair compare justice weigh legal",
    "puzzle": "fit integration component module solve piece",
}


_DEFAULT_ICON = "sparkle"


def _tokens(s: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", (s or "").lower()) if len(t) > 1]


def resolve_icon(query: str) -> str:
    """Map any free-text/synonym icon request to the best real icon in the
    catalogue — fully offline, deterministic, dependency-free. Tiers:
      1) exact catalogue name        2) alias table
      3) tag/token overlap score     4) safe default placeholder
    This is why a writer asking for 'growth' or 'revenue' gets a sensible glyph
    instead of always collapsing to the placeholder."""
    q = (query or "").strip().lower()
    if not q:
        return _DEFAULT_ICON
    if q in _ICON_PATHS:
        return q
    if q in _ICON_ALIASES:
        return _ICON_ALIASES[q]
    qtoks = set(_tokens(q))
    if not qtoks:
        return _DEFAULT_ICON
    # an alias whose phrase shares a token (e.g. "market share" → share → pie)
    best, best_score = _DEFAULT_ICON, 0.0
    for name, tags in _ICON_TAGS.items():
        ttoks = set(_tokens(name)) | set(tags.split())
        inter = qtoks & ttoks
        if not inter:
            continue
        # score: shared tokens, with a small bonus for matching the icon's own name
        score = len(inter) + (0.5 if qtoks & set(_tokens(name)) else 0.0)
        if score > best_score:
            best, best_score = name, score
    if best_score == 0.0:
        for alias, target in _ICON_ALIASES.items():
            if qtoks & set(_tokens(alias)):
                return target
    return best


def search_icons(query: str, k: int = 8) -> list[dict]:
    """Ranked icon matches for an icon-picker UI: [{name, score}]."""
    qtoks = set(_tokens(query))
    scored = []
    for name, tags in _ICON_TAGS.items():
        ttoks = set(_tokens(name)) | set(tags.split())
        inter = qtoks & ttoks
        if inter:
            scored.append((len(inter) + (0.5 if qtoks & set(_tokens(name)) else 0.0), name))
    scored.sort(key=lambda s: -s[0])
    return [{"name": n, "score": round(sc, 1)} for sc, n in scored[:k]]


def list_icons() -> list[str]:
    return sorted(_ICON_PATHS)


def icon(name: str, size: int = 24, stroke: float = 1.75, cls: str = "") -> str:
    paths = _ICON_PATHS.get(name) or _ICON_PATHS.get(resolve_icon(name), _ICON_PATHS[_DEFAULT_ICON])
    c = f' class="{cls}"' if cls else ""
    return (
        f'<svg{c} width="{size}" height="{size}" viewBox="0 0 24 24" fill="none" '
        f'stroke="currentColor" stroke-width="{stroke}" stroke-linecap="round" '
        f'stroke-linejoin="round" aria-hidden="true">{paths}</svg>'
    )


# ---- SVG charts -------------------------------------------------------------
def _txt(x, y, s, *, size=13, fill="#fff", anchor="middle", weight=500,
         family="Inter", opacity=1.0):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" fill="{fill}" '
            f'text-anchor="{anchor}" font-weight="{weight}" font-family="{family}" '
            f'opacity="{opacity}">{s}</text>')


def bar_chart(cats, values, *, accent="#7C5CFF", text="#F4F5FB",
              muted="#A1A3B5", family="Inter", w=720, h=380, value_fmt="{:.0f}"):
    pad_l, pad_r, pad_t, pad_b = 16, 16, 44, 40
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b
    vmax = max(values) * 1.15 or 1
    n = len(values)
    gap = plot_w / n * 0.34
    bw = (plot_w - gap * (n - 1)) / n
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    out.append(f'<defs><linearGradient id="bg-bar" x1="0" y1="0" x2="0" y2="1">'
               f'<stop offset="0" stop-color="{accent}" stop-opacity="1"/>'
               f'<stop offset="1" stop-color="{accent}" stop-opacity="0.55"/>'
               f'</linearGradient></defs>')
    base_y = pad_t + plot_h
    for i, (c, v) in enumerate(zip(cats, values)):
        x = pad_l + i * (bw + gap)
        bh = (v / vmax) * plot_h
        if v > 0:
            bh = max(bh, 4)               # min-visible nub so a tiny value never vanishes
        y = base_y - bh
        out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{bh:.1f}" '
                   f'rx="7" fill="url(#bg-bar)"/>')
        out.append(_txt(x + bw / 2, y - 11, value_fmt.format(v), size=17,
                        fill=text, weight=700, family=family))
        out.append(_txt(x + bw / 2, base_y + 24, c, size=14, fill=muted, family=family))
    out.append(f'<line x1="{pad_l}" y1="{base_y:.1f}" x2="{w-pad_r}" y2="{base_y:.1f}" '
               f'stroke="{muted}" stroke-opacity="0.25" stroke-width="1"/>')
    out.append("</svg>")
    return "".join(out)


def donut_chart(segments, *, text="#F4F5FB", family="Inter", w=360, h=360,
                center_label="", center_sub=""):
    cx, cy, r, thick = w / 2, h / 2, min(w, h) / 2 - 14, 34
    total = sum(v for _, v, _ in segments) or 1
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    a0 = -math.pi / 2
    for _, v, color in segments:
        frac = v / total
        a1 = a0 + frac * 2 * math.pi
        large = 1 if frac > 0.5 else 0
        x0, y0 = cx + r * math.cos(a0), cy + r * math.sin(a0)
        x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
        out.append(f'<path d="M {x0:.1f} {y0:.1f} A {r:.1f} {r:.1f} 0 {large} 1 '
                   f'{x1:.1f} {y1:.1f}" fill="none" stroke="{color}" '
                   f'stroke-width="{thick}" stroke-linecap="round"/>')
        a0 = a1 + 0.04
    if center_label:
        out.append(_txt(cx, cy + 4, center_label, size=44, fill=text, weight=800, family=family))
    if center_sub:
        out.append(_txt(cx, cy + 30, center_sub, size=14, fill=text, weight=500,
                        family=family, opacity=0.6))
    out.append("</svg>")
    return "".join(out)


def line_chart(labels, values, *, accent="#22D3EE", text="#F4F5FB",
               muted="#A1A3B5", family="Inter", w=720, h=360):
    pad_l, pad_r, pad_t, pad_b = 18, 18, 28, 36
    plot_w, plot_h = w - pad_l - pad_r, h - pad_t - pad_b
    if not values:
        return (f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
                f'font-family="{family}"></svg>')
    labels = list(labels) + [""] * (len(values) - len(labels))  # never index past end
    vmax = max(values) * 1.15 or 1
    vmin = min(min(values) * 0.9, 0)
    n = len(values)
    def X(i): return pad_l + (plot_w * i / (n - 1) if n > 1 else 0)
    def Y(v): return pad_t + plot_h - (v - vmin) / (vmax - vmin) * plot_h
    pts = [(X(i), Y(v)) for i, v in enumerate(values)]
    poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = (f"M {pts[0][0]:.1f},{pad_t+plot_h:.1f} " +
            " ".join(f"L {x:.1f},{y:.1f}" for x, y in pts) +
            f" L {pts[-1][0]:.1f},{pad_t+plot_h:.1f} Z")
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    out.append(f'<defs><linearGradient id="bg-line" x1="0" y1="0" x2="0" y2="1">'
               f'<stop offset="0" stop-color="{accent}" stop-opacity="0.35"/>'
               f'<stop offset="1" stop-color="{accent}" stop-opacity="0"/>'
               f'</linearGradient></defs>')
    out.append(f'<path d="{area}" fill="url(#bg-line)"/>')
    out.append(f'<polyline points="{poly}" fill="none" stroke="{accent}" '
               f'stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>')
    for i, (x, y) in enumerate(pts):
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="{accent}"/>')
        out.append(_txt(x, pad_t + plot_h + 24, labels[i], size=13, fill=muted, family=family))
    out.append("</svg>")
    return "".join(out)


def area_chart(labels, values, *, accent="#22D3EE", text="#F4F5FB",
               muted="#A1A3B5", family="Inter", w=720, h=360, value_fmt="{:.0f}"):
    """Filled area chart with baseline gridlines — a softer cousin of line_chart."""
    pad_l, pad_r, pad_t, pad_b = 18, 18, 36, 38
    plot_w, plot_h = w - pad_l - pad_r, h - pad_t - pad_b
    if not values:
        return f'<svg viewBox="0 0 {w} {h}" font-family="{family}"></svg>'
    labels = list(labels) + [""] * (len(values) - len(labels))
    vmax = max(values) * 1.15 or 1
    vmin = min(min(values) * 0.9, 0)
    n = len(values)
    def X(i): return pad_l + (plot_w * i / (n - 1) if n > 1 else plot_w / 2)
    def Y(v): return pad_t + plot_h - (v - vmin) / (vmax - vmin or 1) * plot_h
    pts = [(X(i), Y(v)) for i, v in enumerate(values)]
    poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in pts)
    area = (f"M {pts[0][0]:.1f},{pad_t+plot_h:.1f} " +
            " ".join(f"L {x:.1f},{y:.1f}" for x, y in pts) +
            f" L {pts[-1][0]:.1f},{pad_t+plot_h:.1f} Z")
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    out.append(f'<defs><linearGradient id="bg-area" x1="0" y1="0" x2="0" y2="1">'
               f'<stop offset="0" stop-color="{accent}" stop-opacity="0.55"/>'
               f'<stop offset="1" stop-color="{accent}" stop-opacity="0.04"/>'
               f'</linearGradient></defs>')
    for g in range(1, 4):                       # faint gridlines
        gy = pad_t + plot_h * g / 4
        out.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w-pad_r}" y2="{gy:.1f}" '
                   f'stroke="{muted}" stroke-opacity="0.12" stroke-width="1"/>')
    out.append(f'<path d="{area}" fill="url(#bg-area)"/>')
    out.append(f'<polyline points="{poly}" fill="none" stroke="{accent}" '
               f'stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>')
    for i, (x, y) in enumerate(pts):
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="{accent}"/>')
        out.append(_txt(x, y - 12, value_fmt.format(values[i]), size=13, fill=text,
                        weight=700, family=family))
        out.append(_txt(x, pad_t + plot_h + 24, labels[i], size=13, fill=muted, family=family))
    out.append("</svg>")
    return "".join(out)


def pie_chart(segments, *, text="#F4F5FB", muted="#A1A3B5", family="Inter",
              w=380, h=360):
    """Full pie (wedges to centre) with leader percentages. segments=(label,value,color)."""
    cx, cy, r = w * 0.42, h / 2, min(w, h) / 2 - 22
    total = sum(v for _, v, _ in segments) or 1
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    a0 = -math.pi / 2
    legend_items = []
    for label, v, color in segments:
        frac = v / total
        a1 = a0 + frac * 2 * math.pi
        large = 1 if frac > 0.5 else 0
        x0, y0 = cx + r * math.cos(a0), cy + r * math.sin(a0)
        x1, y1 = cx + r * math.cos(a1), cy + r * math.sin(a1)
        out.append(f'<path d="M {cx:.1f} {cy:.1f} L {x0:.1f} {y0:.1f} '
                   f'A {r:.1f} {r:.1f} 0 {large} 1 {x1:.1f} {y1:.1f} Z" '
                   f'fill="{color}" stroke="#00000022" stroke-width="1"/>')
        if frac > 0.05:
            mid = (a0 + a1) / 2
            lx, ly = cx + r * 0.62 * math.cos(mid), cy + r * 0.62 * math.sin(mid)
            out.append(_txt(lx, ly + 4, f"{frac*100:.0f}%", size=14, fill="#fff",
                            weight=700, family=family))
        legend_items.append((label, color))
        a0 = a1
    ly = cy - (len(legend_items) - 1) * 13
    for label, color in legend_items:
        out.append(f'<rect x="{w-150:.0f}" y="{ly-9:.0f}" width="12" height="12" rx="3" fill="{color}"/>')
        out.append(_txt(w - 132, ly + 1, label, size=13, fill=text, anchor="start", family=family))
        ly += 26
    out.append("</svg>")
    return "".join(out)


def radar_chart(axes, series, *, family="Inter", text="#F4F5FB", muted="#A1A3B5",
                w=460, h=420, vmax=10, rings=4):
    """series = [(name, [vals...], color), ...]; axes = [label,...]."""
    cx, cy = w / 2, h / 2 + 6
    r = min(w, h) / 2 - 64
    n = len(axes)
    def pt(i, frac):
        ang = -math.pi / 2 + i * 2 * math.pi / n
        return cx + r * frac * math.cos(ang), cy + r * frac * math.sin(ang)
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    # rings
    for ring in range(1, rings + 1):
        frac = ring / rings
        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in (pt(i, frac) for i in range(n)))
        out.append(f'<polygon points="{poly}" fill="none" stroke="{muted}" '
                   f'stroke-opacity="0.18" stroke-width="1"/>')
    # spokes + axis labels
    for i, lab in enumerate(axes):
        x, y = pt(i, 1)
        out.append(f'<line x1="{cx}" y1="{cy}" x2="{x:.1f}" y2="{y:.1f}" '
                   f'stroke="{muted}" stroke-opacity="0.18"/>')
        lx, ly = pt(i, 1.22)
        anchor = "middle"
        if lx < cx - 8: anchor = "end"
        elif lx > cx + 8: anchor = "start"
        out.append(_txt(lx, ly + 4, lab, size=13, fill=muted, family=family, anchor=anchor))
    # series
    for name, vals, color in series:
        poly = " ".join(f"{x:.1f},{y:.1f}" for x, y in
                        (pt(i, v / vmax) for i, v in enumerate(vals)))
        out.append(f'<polygon points="{poly}" fill="{color}" fill-opacity="0.16" '
                   f'stroke="{color}" stroke-width="2.5" stroke-linejoin="round"/>')
        for i, v in enumerate(vals):
            x, y = pt(i, v / vmax)
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="3.5" fill="{color}"/>')
    out.append("</svg>")
    return "".join(out)


# ---- extended chart family (added 2026-06) ----------------------------------
# All take plain numeric arrays (the slide-content → args mapping lives in
# html_render._chart_svg_build), match the _txt helper, and fit a ~720x400 box.
def sparkline(values, *, kind="line", accent="#7C5CFF", w=220, h=46, fill=True):
    """A tiny axis-less trend (line or bar) for dashboard tiles. No <defs>/ids so
    many can coexist in one document. values = list of numbers."""
    vals = [v for v in values if isinstance(v, (int, float))]
    if not vals:
        return f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}"></svg>'
    pad = 4; n = len(vals)
    vmin, vmax = min(vals), max(vals); rng = (vmax - vmin) or 1
    def X(i): return pad + (w - 2 * pad) * (i / (n - 1) if n > 1 else 0.5)
    def Y(v): return h - pad - (v - vmin) / rng * (h - 2 * pad)
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="{h}" preserveAspectRatio="none">']
    if kind == "bar":
        bw = (w - 2 * pad) / n * 0.7
        for i, v in enumerate(vals):
            bh = (v - vmin) / rng * (h - 2 * pad)
            out.append(f'<rect x="{X(i)-bw/2:.1f}" y="{h-pad-bh:.1f}" width="{bw:.1f}" '
                       f'height="{max(bh,1):.1f}" rx="2" fill="{accent}" '
                       f'fill-opacity="{1 if i==n-1 else 0.5}"/>')
    else:
        pts = [(X(i), Y(v)) for i, v in enumerate(vals)]
        if fill and n > 1:
            area = (f"M{pts[0][0]:.1f},{h-pad:.1f} "
                    + " ".join(f"L{x:.1f},{y:.1f}" for x, y in pts)
                    + f" L{pts[-1][0]:.1f},{h-pad:.1f} Z")
            out.append(f'<path d="{area}" fill="{accent}" fill-opacity="0.13"/>')
        if n > 1:
            out.append(f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x,y in pts)}" '
                       f'fill="none" stroke="{accent}" stroke-width="2.5" '
                       f'stroke-linecap="round" stroke-linejoin="round"/>')
        out.append(f'<circle cx="{pts[-1][0]:.1f}" cy="{pts[-1][1]:.1f}" r="3" fill="{accent}"/>')
    out.append("</svg>")
    return "".join(out)


def _esc(s) -> str:
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _clip_txt(s, n: int) -> str:
    s = str(s or "")
    return s if len(s) <= n else s[:n - 1].rstrip() + "…"


def _nice_domain(lo, hi):
    """A padded [min,max] so points/bars don't kiss the plot edges."""
    if lo == hi:
        return (lo - 1, hi + 1) if lo else (0, 1)
    pad = (hi - lo) * 0.08
    return lo - pad, hi + pad


def _axes_frame(out, pad_l, pad_t, plot_w, plot_h, muted, *, gridrows=4):
    """Faint horizontal gridlines + baseline; shared by xy charts."""
    for g in range(gridrows + 1):
        gy = pad_t + plot_h * g / gridrows
        op = 0.28 if g == gridrows else 0.12
        out.append(f'<line x1="{pad_l:.1f}" y1="{gy:.1f}" x2="{pad_l+plot_w:.1f}" y2="{gy:.1f}" '
                   f'stroke="{muted}" stroke-opacity="{op}" stroke-width="1"/>')


def scatter_chart(series, *, accent="#7C5CFF", text="#F4F5FB", muted="#A1A3B5",
                  family="Inter", w=720, h=400, x_label="", y_label="", palette=None):
    """series = [(name, [(x,y),...], color), ...] — correlation on numeric X/Y."""
    palette = palette or [accent]
    pad_l, pad_r, pad_t, pad_b = 56, 20, 24, 50
    plot_w, plot_h = w - pad_l - pad_r, h - pad_t - pad_b
    pts = [p for _, ps, _ in series for p in ps] or [(0, 0), (1, 1)]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    x0, x1 = _nice_domain(min(xs), max(xs)); y0, y1 = _nice_domain(min(ys), max(ys))
    def X(v): return pad_l + (v - x0) / (x1 - x0 or 1) * plot_w
    def Y(v): return pad_t + plot_h - (v - y0) / (y1 - y0 or 1) * plot_h
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    _axes_frame(out, pad_l, pad_t, plot_w, plot_h, muted)
    out.append(f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t+plot_h:.1f}" '
               f'stroke="{muted}" stroke-opacity="0.28"/>')
    for si, (name, ps, color) in enumerate(series):
        col = color or palette[si % len(palette)]
        for (vx, vy) in ps:
            out.append(f'<circle cx="{X(vx):.1f}" cy="{Y(vy):.1f}" r="7" fill="{col}" '
                       f'fill-opacity="0.7" stroke="{col}" stroke-width="1.5"/>')
    if x_label:
        out.append(_txt(pad_l + plot_w / 2, h - 8, x_label, size=13, fill=muted, family=family))
    if y_label:
        out.append(f'<g transform="rotate(-90 14 {pad_t+plot_h/2:.0f})">'
                   + _txt(14, pad_t + plot_h / 2, y_label, size=13, fill=muted, family=family) + '</g>')
    if len(series) > 1:
        for si, (name, _, color) in enumerate(series):
            col = color or palette[si % len(palette)]
            ly = pad_t + 6 + si * 20
            out.append(f'<circle cx="{pad_l+plot_w-120:.0f}" cy="{ly-4:.0f}" r="5" fill="{col}"/>')
            out.append(_txt(pad_l + plot_w - 108, ly, name, size=12, fill=text, anchor="start", family=family))
    out.append("</svg>")
    return "".join(out)


def bubble_chart(series, *, accent="#7C5CFF", text="#F4F5FB", muted="#A1A3B5",
                 family="Inter", w=720, h=400, x_label="", y_label="", palette=None):
    """series = [(name, [(x,y,size),...], color), ...] — scatter + magnitude."""
    palette = palette or [accent]
    pad_l, pad_r, pad_t, pad_b = 56, 20, 24, 50
    plot_w, plot_h = w - pad_l - pad_r, h - pad_t - pad_b
    pts = [p for _, ps, _ in series for p in ps] or [(0, 0, 1), (1, 1, 1)]
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    sizes = [p[2] for p in pts if len(p) > 2] or [1]
    smax = max(sizes) or 1
    x0, x1 = _nice_domain(min(xs), max(xs)); y0, y1 = _nice_domain(min(ys), max(ys))
    def X(v): return pad_l + (v - x0) / (x1 - x0 or 1) * plot_w
    def Y(v): return pad_t + plot_h - (v - y0) / (y1 - y0 or 1) * plot_h
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    _axes_frame(out, pad_l, pad_t, plot_w, plot_h, muted)
    out.append(f'<line x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t+plot_h:.1f}" '
               f'stroke="{muted}" stroke-opacity="0.28"/>')
    bubbles = []
    for si, (name, ps, color) in enumerate(series):
        col = color or palette[si % len(palette)]
        for p in ps:
            vx, vy = p[0], p[1]
            sz = p[2] if len(p) > 2 else smax
            r = 8 + 34 * math.sqrt(max(sz, 0) / smax)
            bubbles.append((r, X(vx), Y(vy), col))
    for r, cx, cy, col in sorted(bubbles, key=lambda b: -b[0]):   # big behind small
        out.append(f'<circle cx="{cx:.1f}" cy="{cy:.1f}" r="{r:.1f}" fill="{col}" '
                   f'fill-opacity="0.32" stroke="{col}" stroke-width="2"/>')
    if x_label:
        out.append(_txt(pad_l + plot_w / 2, h - 8, x_label, size=13, fill=muted, family=family))
    if y_label:
        out.append(f'<g transform="rotate(-90 14 {pad_t+plot_h/2:.0f})">'
                   + _txt(14, pad_t + plot_h / 2, y_label, size=13, fill=muted, family=family) + '</g>')
    out.append("</svg>")
    return "".join(out)


def slope_chart(items, *, accent="#7C5CFF", text="#F4F5FB", muted="#A1A3B5",
                family="Inter", w=720, h=400, start_label="", end_label="",
                value_fmt="{:.0f}", palette=None):
    """items = [(label, start, end, color), ...] — before→after change/reorder."""
    palette = palette or [accent]
    pad_t, pad_b = 50, 30
    plot_h = h - pad_t - pad_b
    xl, xr = 150, w - 150
    vals = [v for _, a, b, _ in items for v in (a, b)] or [0, 1]
    lo, hi = _nice_domain(min(vals), max(vals))
    def Y(v): return pad_t + plot_h - (v - lo) / (hi - lo or 1) * plot_h
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    out.append(f'<line x1="{xl}" y1="{pad_t-14}" x2="{xl}" y2="{pad_t+plot_h:.0f}" stroke="{muted}" stroke-opacity="0.3"/>')
    out.append(f'<line x1="{xr}" y1="{pad_t-14}" x2="{xr}" y2="{pad_t+plot_h:.0f}" stroke="{muted}" stroke-opacity="0.3"/>')
    out.append(_txt(xl, pad_t - 24, start_label, size=14, fill=muted, weight=700, family=family))
    out.append(_txt(xr, pad_t - 24, end_label, size=14, fill=muted, weight=700, family=family))
    for i, (label, a, b, color) in enumerate(items):
        col = color or palette[i % len(palette)]
        ya, yb = Y(a), Y(b)
        out.append(f'<line x1="{xl}" y1="{ya:.1f}" x2="{xr}" y2="{yb:.1f}" stroke="{col}" stroke-width="2.5"/>')
        out.append(f'<circle cx="{xl}" cy="{ya:.1f}" r="5" fill="{col}"/>')
        out.append(f'<circle cx="{xr}" cy="{yb:.1f}" r="5" fill="{col}"/>')
        out.append(_txt(xl - 12, ya + 4, f"{label}  {value_fmt.format(a)}", size=12.5, fill=text, anchor="end", family=family))
        out.append(_txt(xr + 12, yb + 4, f"{value_fmt.format(b)}  {label}", size=12.5, fill=text, anchor="start", family=family))
    out.append("</svg>")
    return "".join(out)


def lollipop_chart(cats, values, *, accent="#7C5CFF", text="#F4F5FB", muted="#A1A3B5",
                   family="Inter", w=720, h=400, value_fmt="{:.0f}", palette=None):
    """Thin stem + circle — a lighter bar for top-N rankings."""
    palette = palette or [accent]
    pad_l, pad_r, pad_t, pad_b = 16, 16, 40, 40
    plot_w, plot_h = w - pad_l - pad_r, h - pad_t - pad_b
    vmax = (max(values) * 1.16) if values else 1
    n = len(values) or 1
    step = plot_w / n
    base_y = pad_t + plot_h
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    for i, (c, v) in enumerate(zip(cats, values)):
        col = palette[i % len(palette)]
        x = pad_l + step * (i + 0.5)
        sh = (v / vmax) * plot_h
        if v > 0:
            sh = max(sh, 6)              # min-visible stem so a tiny value never vanishes
        y = base_y - sh
        out.append(f'<line x1="{x:.1f}" y1="{base_y:.1f}" x2="{x:.1f}" y2="{y:.1f}" stroke="{col}" stroke-width="3"/>')
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="11" fill="{col}"/>')
        out.append(_txt(x, y - 18, value_fmt.format(v), size=15, fill=text, weight=700, family=family))
        out.append(_txt(x, base_y + 22, c, size=13, fill=muted, family=family))
    out.append(f'<line x1="{pad_l}" y1="{base_y:.1f}" x2="{w-pad_r}" y2="{base_y:.1f}" stroke="{muted}" stroke-opacity="0.25"/>')
    out.append("</svg>")
    return "".join(out)


def dumbbell_chart(items, *, a_color="#7C5CFF", b_color="#22D3EE", text="#F4F5FB",
                   muted="#A1A3B5", family="Inter", w=720, h=400, a_label="", b_label="",
                   value_fmt="{:.0f}"):
    """items = [(label, a, b), ...] — the GAP between two values per row."""
    pad_l, pad_r, pad_t, pad_b = 150, 70, 40, 24
    plot_w = w - pad_l - pad_r
    n = len(items) or 1
    vals = [v for _, a, b in items for v in (a, b)] or [0, 1]
    lo, hi = _nice_domain(min(vals), max(vals))
    def X(v): return pad_l + (v - lo) / (hi - lo or 1) * plot_w
    row_h = (h - pad_t - pad_b) / n
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    for i, (label, a, b) in enumerate(items):
        y = pad_t + row_h * (i + 0.5)
        xa, xb = X(a), X(b)
        out.append(f'<line x1="{xa:.1f}" y1="{y:.1f}" x2="{xb:.1f}" y2="{y:.1f}" stroke="{muted}" stroke-opacity="0.5" stroke-width="3"/>')
        out.append(f'<circle cx="{xa:.1f}" cy="{y:.1f}" r="8" fill="{a_color}"/>')
        out.append(f'<circle cx="{xb:.1f}" cy="{y:.1f}" r="8" fill="{b_color}"/>')
        out.append(_txt(pad_l - 14, y + 4, label, size=13, fill=text, anchor="end", family=family))
        lo_x, hi_x = (xa, xb) if xa <= xb else (xb, xa)
        out.append(_txt(lo_x - 12, y + 4, value_fmt.format(a if xa <= xb else b), size=11.5, fill=muted, anchor="end", family=family))
        out.append(_txt(hi_x + 12, y + 4, value_fmt.format(b if xa <= xb else a), size=11.5, fill=muted, anchor="start", family=family))
    if a_label or b_label:
        out.append(f'<circle cx="{pad_l}" cy="20" r="5" fill="{a_color}"/>')
        out.append(_txt(pad_l + 12, 24, a_label, size=12, fill=text, anchor="start", family=family))
        out.append(f'<circle cx="{pad_l+130}" cy="20" r="5" fill="{b_color}"/>')
        out.append(_txt(pad_l + 142, 24, b_label, size=12, fill=text, anchor="start", family=family))
    out.append("</svg>")
    return "".join(out)


def stacked_bar_chart(labels, series, *, text="#F4F5FB", muted="#A1A3B5",
                      family="Inter", w=720, h=400, normalize=False, value_fmt="{:.0f}",
                      palette=None):
    """series = [(name, [vals...], color), ...] stacked per category. normalize=True
    → each column sums to 100% (composition)."""
    palette = palette or ["#7C5CFF", "#22D3EE", "#F5A524", "#16C784", "#FF6B6B", "#A78BFA"]
    pad_l, pad_r, pad_t, pad_b = 16, 16, 30, 42
    plot_w, plot_h = w - pad_l - pad_r, h - pad_t - pad_b
    n = len(labels) or 1
    totals = [sum(s[1][i] for s in series) for i in range(n)]
    vmax = (max(totals) * 1.1) if not normalize and totals else (1 if normalize else 1)
    gap = plot_w / n * 0.4
    bw = (plot_w - gap * (n - 1)) / n
    base_y = pad_t + plot_h
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    for i in range(n):
        x = pad_l + i * (bw + gap)
        denom = (totals[i] or 1) if normalize else vmax
        y = base_y
        for si, (name, vals, color) in enumerate(series):
            col = color or palette[si % len(palette)]
            v = vals[i] if i < len(vals) else 0
            seg_h = (v / denom) * plot_h
            y -= seg_h
            if seg_h > 0:
                out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{seg_h:.1f}" '
                           f'fill="{col}" rx="2"/>')
                if seg_h > 22:
                    lab = f"{v/(totals[i] or 1)*100:.0f}%" if normalize else value_fmt.format(v)
                    out.append(_txt(x + bw / 2, y + seg_h / 2 + 4, lab, size=11.5, fill="#fff", weight=700, family=family))
        out.append(_txt(x + bw / 2, base_y + 22, labels[i], size=13, fill=muted, family=family))
    # legend
    for si, (name, _, color) in enumerate(series):
        col = color or palette[si % len(palette)]
        lx = pad_l + si * 130
        out.append(f'<rect x="{lx}" y="6" width="12" height="12" rx="3" fill="{col}"/>')
        out.append(_txt(lx + 18, 16, name, size=12, fill=text, anchor="start", family=family))
    out.append("</svg>")
    return "".join(out)


def combo_chart(cats, bars, line, *, accent="#7C5CFF", accent2="#22D3EE", text="#F4F5FB",
                muted="#A1A3B5", family="Inter", w=720, h=400, value_fmt="{:.0f}",
                line_fmt="{:.1f}"):
    """bars/line = (name, [vals], color) — columns on a left axis, line on a right axis."""
    bn, bv, bc = bars; ln, lv, lc = line
    bc = bc or accent; lc = lc or accent2
    pad_l, pad_r, pad_t, pad_b = 44, 48, 40, 42
    plot_w, plot_h = w - pad_l - pad_r, h - pad_t - pad_b
    n = len(cats) or 1
    bmax = (max(bv) * 1.16) if bv else 1
    lmin = min(min(lv), 0) if lv else 0
    lmax = (max(lv) * 1.12) if lv else 1
    gap = plot_w / n * 0.42
    bw = (plot_w - gap * (n - 1)) / n
    base_y = pad_t + plot_h
    def YL(v): return base_y - (v / (bmax or 1)) * plot_h
    def YR(v): return base_y - (v - lmin) / ((lmax - lmin) or 1) * plot_h
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    out.append(f'<defs><linearGradient id="cb-bar" x1="0" y1="0" x2="0" y2="1">'
               f'<stop offset="0" stop-color="{bc}" stop-opacity="1"/>'
               f'<stop offset="1" stop-color="{bc}" stop-opacity="0.55"/></linearGradient></defs>')
    _axes_frame(out, pad_l, pad_t, plot_w, plot_h, muted)
    centers = []
    for i in range(n):
        x = pad_l + i * (bw + gap)
        v = bv[i] if i < len(bv) else 0
        y = YL(v)
        out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{bw:.1f}" height="{base_y-y:.1f}" rx="6" fill="url(#cb-bar)"/>')
        out.append(_txt(x + bw / 2, y - 9, value_fmt.format(v), size=13, fill=text, weight=700, family=family))
        out.append(_txt(x + bw / 2, base_y + 22, cats[i], size=13, fill=muted, family=family))
        centers.append((x + bw / 2, i))
    pts = [(cx, YR(lv[i] if i < len(lv) else 0)) for cx, i in centers]
    if pts:
        out.append(f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x,y in pts)}" '
                   f'fill="none" stroke="{lc}" stroke-width="3" stroke-linejoin="round"/>')
        for (x, y), (_, i) in zip(pts, centers):
            out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="4.5" fill="{lc}"/>')
            if n <= 8:
                out.append(_txt(x, y - 12, line_fmt.format(lv[i] if i < len(lv) else 0), size=12, fill=lc, weight=700, family=family))
    out.append(f'<rect x="{pad_l}" y="6" width="12" height="12" rx="3" fill="{bc}"/>')
    out.append(_txt(pad_l + 18, 16, bn, size=12, fill=text, anchor="start", family=family))
    out.append(f'<line x1="{pad_l+150}" y1="12" x2="{pad_l+176}" y2="12" stroke="{lc}" stroke-width="3"/>')
    out.append(_txt(pad_l + 182, 16, ln, size=12, fill=text, anchor="start", family=family))
    out.append("</svg>")
    return "".join(out)


def waterfall_chart(steps, *, accent="#7C5CFF", text="#F4F5FB", muted="#A1A3B5",
                    family="Inter", w=720, h=400, value_fmt="{:.0f}",
                    pos_color="#16C784", neg_color="#FF6B6B"):
    """steps = [(label, value, type)] where type in {'delta','total'} (total/start/end
    are absolute pillars from 0; delta floats from the running total)."""
    cum = 0.0
    bars = []                                   # (label, lo, hi, kind, signed_value)
    for label, value, typ in steps:
        v = float(value)
        if typ in ("total", "start", "end"):
            lo, hi, cum = 0.0, v, v
            bars.append((label, min(0.0, hi), max(0.0, hi), "total", v))
        else:
            start = cum; cum += v
            bars.append((label, min(start, cum), max(start, cum), "pos" if v >= 0 else "neg", v))
    gmin = min([b[1] for b in bars] + [0.0]); gmax = max([b[2] for b in bars] + [0.0])
    pad_l, pad_r, pad_t, pad_b = 44, 18, 34, 48
    plot_w, plot_h = w - pad_l - pad_r, h - pad_t - pad_b
    n = len(bars) or 1
    gap = plot_w / n * 0.34
    bw = (plot_w - gap * (n - 1)) / n
    def Y(v): return pad_t + plot_h - (v - gmin) / ((gmax - gmin) or 1) * plot_h
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    zero_y = Y(0)
    out.append(f'<line x1="{pad_l}" y1="{zero_y:.1f}" x2="{w-pad_r}" y2="{zero_y:.1f}" stroke="{muted}" stroke-opacity="0.35"/>')
    prev_y = None
    for i, (label, lo, hi, kind, v) in enumerate(bars):
        x = pad_l + i * (bw + gap)
        ytop, ybot = Y(hi), Y(lo)
        col = accent if kind == "total" else (pos_color if kind == "pos" else neg_color)
        if prev_y is not None:
            out.append(f'<line x1="{x-gap:.1f}" y1="{prev_y:.1f}" x2="{x:.1f}" y2="{prev_y:.1f}" '
                       f'stroke="{muted}" stroke-opacity="0.4" stroke-dasharray="3 3"/>')
        out.append(f'<rect x="{x:.1f}" y="{ytop:.1f}" width="{bw:.1f}" height="{max(ybot-ytop,1):.1f}" rx="4" fill="{col}"/>')
        lab = value_fmt.format(v) if kind == "total" else (("+" if v >= 0 else "") + value_fmt.format(v))
        out.append(_txt(x + bw / 2, ytop - 9, lab, size=13, fill=text, weight=700, family=family))
        out.append(_txt(x + bw / 2, pad_t + plot_h + 22, label, size=12, fill=muted, family=family))
        prev_y = Y(hi if kind != "neg" else lo)
    out.append("</svg>")
    return "".join(out)


def tornado_chart(cats, left, right, *, accent="#7C5CFF", accent2="#22D3EE", text="#F4F5FB",
                  muted="#A1A3B5", family="Inter", w=720, h=400, value_fmt="{:.0f}"):
    """left/right = (name, [vals], color) — mirrored horizontal bars (population pyramid)."""
    ln, lv, lc = left; rn, rv, rc = right
    lc = lc or accent2; rc = rc or accent
    pad_t, pad_b, pad_r = 44, 16, 16
    gutter = 130
    n = len(cats) or 1
    plot_h = h - pad_t - pad_b
    cx = w / 2
    half = (w / 2) - pad_r - gutter / 2
    vmax = (max([abs(v) for v in lv] + [abs(v) for v in rv]) * 1.1) or 1
    row_h = plot_h / n
    bh = row_h * 0.62
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    out.append(_txt(pad_r, 18, ln, size=13, fill=lc, weight=700, anchor="start", family=family))
    out.append(_txt(w - pad_r, 18, rn, size=13, fill=rc, weight=700, anchor="end", family=family))
    for i in range(n):
        yc = pad_t + row_h * i + row_h / 2
        lw = abs(lv[i] if i < len(lv) else 0) / vmax * half
        rw = abs(rv[i] if i < len(rv) else 0) / vmax * half
        out.append(f'<rect x="{cx-gutter/2-lw:.1f}" y="{yc-bh/2:.1f}" width="{lw:.1f}" height="{bh:.1f}" rx="5" fill="{lc}"/>')
        out.append(f'<rect x="{cx+gutter/2:.1f}" y="{yc-bh/2:.1f}" width="{rw:.1f}" height="{bh:.1f}" rx="5" fill="{rc}"/>')
        if lw > 24:
            out.append(_txt(cx - gutter / 2 - lw - 6, yc + 4, value_fmt.format(abs(lv[i])), size=11.5, fill=muted, anchor="end", family=family))
        if rw > 24:
            out.append(_txt(cx + gutter / 2 + rw + 6, yc + 4, value_fmt.format(abs(rv[i])), size=11.5, fill=muted, anchor="start", family=family))
        out.append(_txt(cx, yc + 4, _clip_txt(str(cats[i]), 14), size=12.5, fill=text, weight=600, family=family))
    out.append("</svg>")
    return "".join(out)


def candlestick_chart(cats, ohlc, *, accent="#7C5CFF", text="#F4F5FB", muted="#A1A3B5",
                      family="Inter", w=720, h=400, value_fmt="{:.2f}",
                      up_color="#16C784", down_color="#FF6B6B"):
    """ohlc = [(o,h,l,c)] — open/high/low/close candles."""
    pad_l, pad_r, pad_t, pad_b = 50, 18, 24, 46
    plot_w, plot_h = w - pad_l - pad_r, h - pad_t - pad_b
    if not ohlc:
        return f'<svg viewBox="0 0 {w} {h}" font-family="{family}"></svg>'
    his = [max(o, hi, lo, c) for o, hi, lo, c in ohlc]
    los = [min(o, hi, lo, c) for o, hi, lo, c in ohlc]
    vmax = max(his) * 1.02; vmin = min(los) * 0.98
    def Y(v): return pad_t + plot_h - (v - vmin) / ((vmax - vmin) or 1) * plot_h
    n = len(ohlc); slot = plot_w / n; cwid = slot * 0.5
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    for g in range(5):
        gy = pad_t + plot_h * g / 4
        out.append(f'<line x1="{pad_l}" y1="{gy:.1f}" x2="{w-pad_r}" y2="{gy:.1f}" stroke="{muted}" stroke-opacity="0.12"/>')
        out.append(_txt(pad_l - 6, gy + 4, value_fmt.format(vmax - (vmax - vmin) * g / 4), size=10.5, fill=muted, anchor="end", family=family))
    k = max(1, -(-n // 10))
    for i, (o, hi, lo, c) in enumerate(ohlc):
        xc = pad_l + slot * i + slot / 2
        col = up_color if c >= o else down_color
        out.append(f'<line x1="{xc:.1f}" y1="{Y(max(o,hi,lo,c)):.1f}" x2="{xc:.1f}" y2="{Y(min(o,hi,lo,c)):.1f}" stroke="{col}" stroke-width="1.6"/>')
        top = Y(max(o, c)); bot = Y(min(o, c))
        out.append(f'<rect x="{xc-cwid/2:.1f}" y="{top:.1f}" width="{cwid:.1f}" height="{max(bot-top,1.5):.1f}" rx="1.5" fill="{col}"/>')
        if i % k == 0:
            out.append(_txt(xc, pad_t + plot_h + 22, str(cats[i]) if i < len(cats) else "", size=11.5, fill=muted, family=family))
    out.append("</svg>")
    return "".join(out)


# ---- perceptual sequential colormap (cold -> hot) ---------------------------
# Same idea as matplotlib's inferno/magma: cool+dark for low, bright+warm for high.
# Reused by the heatmap cells and the gauge arc so every "low -> high" reads with
# one visual language. The hot end matches the deck's danger-red; the cyan midpoint
# matches the typical accent, so data viz and UI chrome feel like one system.
_HEAT_DARK = [(0.0, "0C2A3A"), (0.30, "0E6E86"), (0.52, "27C7D6"),
              (0.72, "F4C04A"), (0.88, "FF7A45"), (1.0, "F8324F")]
_HEAT_LIGHT = [(0.0, "E8F4F7"), (0.30, "86D2DE"), (0.52, "27C7D6"),
               (0.72, "F4C04A"), (0.88, "FF7A45"), (1.0, "E11D2F")]


def _lerp_hex(a: str, b: str, t: float) -> str:
    ar, ag, ab = int(a[0:2], 16), int(a[2:4], 16), int(a[4:6], 16)
    br, bg, bb = int(b[0:2], 16), int(b[2:4], 16), int(b[4:6], 16)
    return "#%02X%02X%02X" % (round(ar + (br - ar) * t), round(ag + (bg - ag) * t),
                              round(ab + (bb - ab) * t))


def heat_ramp(t, dark: bool = True) -> str:
    """Map t in [0,1] to a perceptual cold->hot colour. dark=False uses a light-cold
    variant so low cells don't read as dark blotches on a light slide."""
    try:
        t = max(0.0, min(1.0, float(t)))
    except (TypeError, ValueError):
        t = 0.0
    stops = _HEAT_DARK if dark else _HEAT_LIGHT
    for i in range(len(stops) - 1):
        t0, c0 = stops[i]; t1, c1 = stops[i + 1]
        if t0 <= t <= t1:
            return _lerp_hex(c0, c1, (t - t0) / ((t1 - t0) or 1))
    return "#" + stops[-1][1]


def _lum(hexv: str) -> float:
    h = hexv.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def heatmap_chart(cols, rows, values, *, accent="#7C5CFF", text="#F4F5FB", muted="#A1A3B5",
                  family="Inter", w=720, h=400, value_fmt="{:.0f}", dark=True):
    """values = [[v per col] per row] — a colour-graded grid using the perceptual
    cold->hot ramp (low = cool, high = hot), so clusters read like a real heatmap
    instead of one hue fading in opacity."""
    pad_l, pad_r, pad_t, pad_b = 120, 16, 46, 16
    grid_w, grid_h = w - pad_l - pad_r, h - pad_t - pad_b
    nc = len(cols) or 1; nr = len(rows) or 1
    cw, ch = grid_w / nc, grid_h / nr
    flat = [v for row in values for v in row] or [0, 1]
    vmin, vmax = min(flat), max(flat)
    def norm(v): return (v - vmin) / ((vmax - vmin) or 1)
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    for r in range(nr):
        out.append(_txt(pad_l - 10, pad_t + r * ch + ch / 2 + 4, _clip_txt(str(rows[r]), 16), size=12, fill=muted, anchor="end", family=family))
    for c in range(nc):
        cx = pad_l + c * cw + cw / 2
        rot = f' transform="rotate(-32 {cx:.1f} {pad_t-12})"' if cw < 56 else ""
        out.append(f'<text x="{cx:.1f}" y="{pad_t-12}" font-size="12" fill="{muted}" text-anchor="middle" font-family="{family}"{rot}>{_esc(_clip_txt(str(cols[c]),14))}</text>')
    for r in range(nr):
        row = values[r] if r < len(values) else []
        for c in range(nc):
            v = row[c] if c < len(row) else vmin
            x = pad_l + c * cw; y = pad_t + r * ch
            cell = heat_ramp(norm(v), dark)
            out.append(f'<rect x="{x+2:.1f}" y="{y+2:.1f}" width="{cw-4:.1f}" height="{ch-4:.1f}" rx="4" '
                       f'fill="{cell}"/>')
            if cw > 34 and ch > 22:
                fill = "#10162B" if _lum(cell) > 0.6 else "#FFFFFF"   # contrast vs the cell
                out.append(_txt(x + cw / 2, y + ch / 2 + 4, value_fmt.format(v), size=12, fill=fill, weight=600, family=family))
    out.append("</svg>")
    return "".join(out)


def marimekko_chart(cats, weights, series, *, accent="#7C5CFF", text="#F4F5FB", muted="#A1A3B5",
                    family="Inter", w=720, h=400, palette=None):
    """Variable-WIDTH stacked columns: weights[i] = column i width; series=[(name,[vals],color)]
    where vals[i] is the segment's value within column i (stacked to 100%)."""
    palette = palette or ["#7C5CFF", "#22D3EE", "#F5A524", "#16C784", "#FF6B6B", "#A78BFA"]
    pad_l, pad_r, pad_t, pad_b = 16, 16, 30, 42
    plot_w, plot_h = w - pad_l - pad_r, h - pad_t - pad_b
    nc = len(cats) or 1
    total_w = sum(weights) or 1
    gap = 4
    usable = plot_w - gap * (nc - 1)
    out = [f'<svg viewBox="0 0 {w} {h}" width="100%" height="100%" '
           f'preserveAspectRatio="xMidYMid meet" font-family="{family}">']
    x_cursor = pad_l
    base_y = pad_t + plot_h
    for i in range(nc):
        cw = usable * (weights[i] / total_w)
        seg_total = sum((s[1][i] if i < len(s[1]) else 0) for s in series) or 1
        y_cursor = base_y
        for si, (name, vals, color) in enumerate(series):
            col = color or palette[si % len(palette)]
            v = vals[i] if i < len(vals) else 0
            seg_h = (v / seg_total) * plot_h
            y_cursor -= seg_h
            out.append(f'<rect x="{x_cursor:.1f}" y="{y_cursor:.1f}" width="{cw:.1f}" height="{seg_h:.1f}" fill="{col}"/>')
            if seg_h > 18 and cw > 40:
                out.append(_txt(x_cursor + cw / 2, y_cursor + seg_h / 2 + 4, f"{v/seg_total*100:.0f}%", size=11.5, fill="#fff", weight=600, family=family))
        out.append(_txt(x_cursor + cw / 2, base_y + 20, _clip_txt(str(cats[i]), max(6, int(cw / 7))), size=12, fill=text, weight=600, family=family))
        x_cursor += cw + gap
    for si, (name, _, color) in enumerate(series):
        col = color or palette[si % len(palette)]
        lx = pad_l + si * 130
        out.append(f'<rect x="{lx}" y="6" width="12" height="12" rx="3" fill="{col}"/>')
        out.append(_txt(lx + 18, 16, name, size=12, fill=text, anchor="start", family=family))
    out.append("</svg>")
    return "".join(out)
