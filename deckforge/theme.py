"""
Design-token system for DeckForge.

Encodes the industry-standard, research-backed design rules as deterministic
tokens so every generated slide is consistent and on-brand:

  - 76 curated palettes (bg / surface / text / muted / primary / secondary)
  - composable visual style profiles (background / cards / headings / kicker)
  - premium Google Font pairings + safe system fallbacks for editable PPTX
  - a modular type scale (Major Third / Perfect Fourth)
  - an 8/4pt spacing scale
  - a WCAG contrast checker used by the validation pass

Sizes are expressed in points (pt) -- PowerPoint's native unit. The HTML
renderer converts to px via PT_TO_PX (1pt = 4/3 px at 96dpi).
"""
from __future__ import annotations

from dataclasses import dataclass, field

# ---- canvas -----------------------------------------------------------------
# 16:9 = 13.333in x 7.5in = 960pt x 540pt = 1280px x 720px @96dpi
SLIDE_W_IN = 13.333
SLIDE_H_IN = 7.5
SLIDE_W_PX = 1280
SLIDE_H_PX = 720
PT_TO_PX = 4 / 3.0


def pt_px(pt: float) -> float:
    return round(pt * PT_TO_PX, 2)


# ---- spacing scale (8px base, 4px sub-step), in pt --------------------------
SPACE = [4, 8, 12, 16, 24, 32, 48, 64, 96]
SAFE_MARGIN_IN = 0.6  # content lane; only full-bleed art crosses it
GUTTER_PT = 20
GRID_COLS = 12


@dataclass(frozen=True)
class TypeScale:
    """Modular type scale. size(n) = base * ratio**n, rounded to even pt."""
    base: float = 19.0
    ratio: float = 1.25
    # explicit role sizes (pt) tuned for a live 16:9 deck
    kicker: float = 15
    caption: float = 13
    body: float = 19
    subtitle: float = 22
    title: float = 34
    section: float = 46
    cover: float = 64
    stat: float = 150


@dataclass(frozen=True)
class LineHeight:
    display: float = 1.05
    title: float = 1.15
    body: float = 1.45


@dataclass(frozen=True)
class StyleSpec:
    """A theme's *look* as composable flags (not just colour). The renderer
    turns these into CSS, so any combination is possible and new themes just
    pick the closest profile."""
    bg: str = "mesh"        # mesh | flat | grid | wash | stars | dream | iris
    card: str = "glass"     # glass | solid | flat | outline
    head: str = "grad"      # grad (gradient headings+button) | solid
    kicker: str = "dash"    # dash | bar | pill
    cr: int = 20            # card corner radius (px)
    sr: int = 22            # slide corner radius (px)
    grain: bool = True      # film-grain overlay
    orb: bool = True        # cover/cta glow orb


# Named look profiles. Themes reference one by name (see _STYLES).
STYLE_SPECS: dict[str, "StyleSpec"] = {
    "glow":      StyleSpec("mesh",  "glass",   "grad",  "dash", 20, 22, True,  True),
    "flat":      StyleSpec("flat",  "solid",   "solid", "dash", 14, 16, False, False),
    "halo":      StyleSpec("flat",  "solid",   "grad",  "dash", 14, 18, False, False),
    "neon":      StyleSpec("grid",  "outline", "grad",  "pill", 10, 14, False, True),
    "editorial": StyleSpec("flat",  "flat",    "solid", "bar",   6, 10, False, False),
    "edge":      StyleSpec("flat",  "outline", "solid", "bar",   8, 12, False, False),
    "wash":      StyleSpec("wash",  "glass",   "solid", "pill", 18, 18, False, False),
    "mono":      StyleSpec("flat",  "outline", "solid", "dash",  4,  8, False, False),
    "stars":     StyleSpec("stars", "glass",   "grad",  "dash", 16, 18, False, False),
    "dream":     StyleSpec("dream", "glass",   "solid", "dash", 18, 18, False, False),
    "iris":      StyleSpec("iris",  "glass",   "solid", "dash", 18, 18, False, False),
    # light grid / blueprint — the grid background from neon, but light + clean cards
    "blueprint": StyleSpec("grid",  "flat",    "solid", "dash",  8, 12, False, False),
}


@dataclass(frozen=True)
class Fonts:
    heading_web: str
    body_web: str
    # fonts that ship with Windows/Office so editable PPTX looks right with no install
    heading_pptx: str = "Segoe UI Semibold"
    body_pptx: str = "Segoe UI"
    mono_web: str = "JetBrains Mono"

    def google_families(self) -> list[str]:
        out = []
        for f in (self.heading_web, self.body_web, self.mono_web):
            if f and f not in out:
                out.append(f)
        return out


@dataclass(frozen=True)
class Palette:
    name: str
    bg: str           # 60% dominant
    surface: str      # cards / supporting panels
    surface2: str     # alt surface for depth / zebra
    text: str         # primary text
    muted: str        # secondary text
    primary: str      # 10% accent
    secondary: str    # 2nd accent (gradient partner)
    border: str        # hairline borders
    dark: bool = False  # is this a dark theme (affects glow/overlays)


@dataclass(frozen=True)
class Theme:
    key: str
    palette: Palette
    fonts: Fonts
    # visual style profile — drives the *look* (background, cards, decoration,
    # kicker, corners, headings) beyond colour, so themes don't all look alike.
    # one of: glow | flat | neon | editorial | wash | mono
    style: str = "glow"
    scale: TypeScale = field(default_factory=TypeScale)
    lh: LineHeight = field(default_factory=LineHeight)

    # validation limits (industry-standard, enforced pre-render)
    max_words: int = 42
    max_lines: int = 6
    max_chars_per_line: int = 52
    min_body_pt: float = 18
    min_contrast: float = 4.5

    # decor / "beauty" knobs (1.0 = the built-in look; moods push these higher)
    vibrancy: float = 1.0   # mesh-gradient intensity
    glow: float = 1.0       # orb / bloom strength


# ---- palettes ---------------------------------------------------------------
# 34 curated palettes across every category — dark (neutral / vibrant / elegant)
# and light (corporate / minimal / warm-editorial / fresh-tech / bold / natural).
# Inspired by Gamma's gallery + proven presentation colour systems. Every text/bg
# pair clears WCAG AA; accents are tuned as the 10% pop colour + gradient partner.
PALETTES: dict[str, Palette] = {
    # ── DARK · neutral / professional ──────────────────────────────────────
    "midnight": Palette(
        name="Midnight", bg="#0B0B12", surface="#15161F", surface2="#1D1F2B",
        text="#F4F5FB", muted="#A1A3B5", primary="#7C5CFF", secondary="#22D3EE",
        border="#2A2C3A", dark=True),
    "carbon": Palette(
        name="Carbon", bg="#0D1117", surface="#161B22", surface2="#1F262E",
        text="#E6EDF3", muted="#8B949E", primary="#58A6FF", secondary="#3FB950",
        border="#283039", dark=True),
    "onyx": Palette(
        name="Onyx", bg="#08090B", surface="#121317", surface2="#1A1C22",
        text="#EDEFF3", muted="#969BA6", primary="#3B82F6", secondary="#22D3EE",
        border="#24262E", dark=True),
    "obsidian": Palette(
        name="Obsidian", bg="#0B1020", surface="#141A2E", surface2="#1C2440",
        text="#EAEEF9", muted="#97A0B8", primary="#6366F1", secondary="#38BDF8",
        border="#232B45", dark=True),
    "eclipse": Palette(
        name="Eclipse", bg="#0A0814", surface="#16121F", surface2="#201A2E",
        text="#F3EFFF", muted="#ADA3C4", primary="#8B5CF6", secondary="#E879F9",
        border="#2A2340", dark=True),
    "graphite": Palette(
        name="Graphite", bg="#141414", surface="#1E1E1E", surface2="#282826",
        text="#F0EEE9", muted="#A6A29A", primary="#F59E0B", secondary="#2DD4BF",
        border="#30302D", dark=True),
    # ── DARK · vibrant / neon ──────────────────────────────────────────────
    "aurora": Palette(
        name="Aurora", bg="#0C0A1F", surface="#171433", surface2="#211C45",
        text="#FFFFFF", muted="#BDB6E6", primary="#A855F7", secondary="#EC4899",
        border="#2E2858", dark=True),
    "nebula": Palette(
        name="Nebula", bg="#070B1A", surface="#10182E", surface2="#182142",
        text="#EAF0FF", muted="#98A6C8", primary="#4F8CFF", secondary="#A06BFF",
        border="#1F2B4D", dark=True),
    "synthwave": Palette(
        name="Synthwave", bg="#16082B", surface="#21103D", surface2="#2C1850",
        text="#F8EFFF", muted="#C2A8DD", primary="#FF4D9D", secondary="#36E0F0",
        border="#3A2160", dark=True),
    "neon": Palette(
        name="Neon", bg="#050507", surface="#101015", surface2="#18181F",
        text="#F5F5F7", muted="#9A9AA6", primary="#FF2D78", secondary="#2DE2E6",
        border="#222230", dark=True),
    "ember": Palette(
        name="Ember", bg="#120D0B", surface="#1D1614", surface2="#281E1A",
        text="#F6EEE9", muted="#B09C92", primary="#FB7138", secondary="#F43F5E",
        border="#322521", dark=True),
    # ── DARK · elegant / premium ───────────────────────────────────────────
    "ink": Palette(
        name="Ink", bg="#0E0F11", surface="#17191C", surface2="#202327",
        text="#F2F1EC", muted="#9AA0A6", primary="#E0B25B", secondary="#6EA8FE",
        border="#2A2D31", dark=True),
    "noir": Palette(
        name="Noir", bg="#000000", surface="#0E0E0E", surface2="#161616",
        text="#FFFFFF", muted="#9B9B9B", primary="#FFFFFF", secondary="#A3A3A3",
        border="#242424", dark=True),
    "evergreen": Palette(
        name="Evergreen", bg="#07120E", surface="#0F1D17", surface2="#16271F",
        text="#EAF5EF", muted="#8FB0A2", primary="#34D399", secondary="#A3E635",
        border="#1E3329", dark=True),
    "royal": Palette(
        name="Royal", bg="#0A1228", surface="#121C3A", surface2="#1A274F",
        text="#F4F1E6", muted="#A9B0C9", primary="#E2B857", secondary="#6E8BD6",
        border="#233158", dark=True),
    # ── LIGHT · corporate / professional ───────────────────────────────────
    "slate": Palette(
        name="Slate", bg="#FFFFFF", surface="#F4F6F9", surface2="#E9EDF3",
        text="#0F172A", muted="#5B6677", primary="#2563EB", secondary="#0EA5E9",
        border="#DCE2EA"),
    "cloud": Palette(
        name="Cloud", bg="#FBFBFD", surface="#FFFFFF", surface2="#F1F2F7",
        text="#14151A", muted="#5E6473", primary="#4F46E5", secondary="#0EA5E9",
        border="#E5E7EF"),
    "cobalt": Palette(
        name="Cobalt", bg="#FFFFFF", surface="#F5F8FF", surface2="#E8F0FF",
        text="#0B1B3B", muted="#4B5B78", primary="#1D4ED8", secondary="#0F172A",
        border="#D8E3F5"),
    "azure": Palette(
        name="Azure", bg="#FCFDFF", surface="#FFFFFF", surface2="#EDF4FB",
        text="#0C2233", muted="#557089", primary="#0EA5E9", secondary="#2563EB",
        border="#DDE8F1"),
    "consultant": Palette(
        name="Consultant", bg="#FFFFFF", surface="#F6F7F9", surface2="#ECEEF1",
        text="#0E1A2B", muted="#5A6473", primary="#C8102E", secondary="#16365C",
        border="#DBDFE5"),
    # ── LIGHT · minimal / clean ─────────────────────────────────────────────
    "mist": Palette(
        name="Mist", bg="#F8FAFC", surface="#FFFFFF", surface2="#EEF2F6",
        text="#0F1B2D", muted="#56657A", primary="#475569", secondary="#0EA5E9",
        border="#E2E8F0"),
    "snow": Palette(
        name="Snow", bg="#FFFFFF", surface="#FAFAFA", surface2="#F2F2F2",
        text="#0A0A0A", muted="#6B7280", primary="#111827", secondary="#2563EB",
        border="#E5E7EB"),
    "paper": Palette(
        name="Paper", bg="#F7F7F4", surface="#FFFFFF", surface2="#EFEFEA",
        text="#111110", muted="#6A6A63", primary="#111110", secondary="#C2410C",
        border="#E2E2DA"),
    # ── LIGHT · warm / elegant editorial ────────────────────────────────────
    "editorial": Palette(
        name="Editorial", bg="#FAF8F3", surface="#FFFFFF", surface2="#F1ECE2",
        text="#1A1A1A", muted="#6B6B6B", primary="#8B5E34", secondary="#2C2C2C",
        border="#E6DECE"),
    "champagne": Palette(
        name="Champagne", bg="#FBF8F1", surface="#FFFFFF", surface2="#F2EBDC",
        text="#211D17", muted="#7A7163", primary="#B08D2D", secondary="#2B2B2B",
        border="#E8DEC9"),
    "sandstone": Palette(
        name="Sandstone", bg="#F6EFE4", surface="#FDF9F2", surface2="#EFE3D2",
        text="#2A2018", muted="#7C6E5D", primary="#C2683C", secondary="#4A3B2C",
        border="#E4D6C2"),
    "linen": Palette(
        name="Linen", bg="#F7F6F1", surface="#FFFFFF", surface2="#ECEDE4",
        text="#1C1C18", muted="#6E6F64", primary="#5B7053", secondary="#1C1C18",
        border="#E0E0D5"),
    "sunset": Palette(
        name="Sunset", bg="#FFFCF9", surface="#FCF3EC", surface2="#F7E7DA",
        text="#2B2118", muted="#7A6E62", primary="#EA580C", secondary="#1F2937",
        border="#EFDDCF"),
    # ── LIGHT · fresh / tech ────────────────────────────────────────────────
    "teal": Palette(
        name="Teal", bg="#FFFFFF", surface="#F0FDFA", surface2="#DCFCF4",
        text="#042F2E", muted="#4D6E6B", primary="#14B8A6", secondary="#6366F1",
        border="#CDE8E2"),
    "mint": Palette(
        name="Mint", bg="#FFFFFF", surface="#F2FBF6", surface2="#E1F6EA",
        text="#06281C", muted="#4E6E5F", primary="#10B981", secondary="#0891B2",
        border="#CDEBDB"),
    "arctic": Palette(
        name="Arctic", bg="#FBFDFE", surface="#FFFFFF", surface2="#EAF2F8",
        text="#0B2236", muted="#51697F", primary="#0284C7", secondary="#1E3A8A",
        border="#DCE8F0"),
    # ── LIGHT · bold / colourful & natural ──────────────────────────────────
    "coral": Palette(
        name="Coral", bg="#FFF9F7", surface="#FFFFFF", surface2="#FCEDE7",
        text="#2A1A16", muted="#82675E", primary="#FB6F61", secondary="#14304B",
        border="#F3DDD3"),
    "grape": Palette(
        name="Grape", bg="#FCFAFF", surface="#FFFFFF", surface2="#F2EBFC",
        text="#241433", muted="#6E5C84", primary="#7C3AED", secondary="#DB2777",
        border="#E7DBF7"),
    "forest": Palette(
        name="Forest", bg="#F6F8F4", surface="#FFFFFF", surface2="#E8EFE2",
        text="#14241A", muted="#5C6E5C", primary="#2F7D4F", secondary="#B45309",
        border="#DCE6D4"),

    # ── Gamma-inspired presets ───────────────────────────────────────────────
    "oxford": Palette(
        name="Oxford", bg="#FFFFFF", surface="#EEF1F6", surface2="#E4E8F0",
        text="#182547", muted="#5C667E", primary="#2F4FA2", secondary="#4F46E5", border="#DBE0EA"),
    "pearl": Palette(
        name="Pearl", bg="#FFFFFF", surface="#F2F3F5", surface2="#E9EBED",
        text="#0C0D0F", muted="#5F636B", primary="#16181C", secondary="#4B5563", border="#E4E6E9"),
    "charcoal": Palette(
        name="Charcoal", bg="#000000", surface="#1A1A1A", surface2="#242424",
        text="#FFFFFF", muted="#B2B2B2", primary="#FFFFFF", secondary="#9CA3AF", border="#2E2E2E", dark=True),
    "oasis": Palette(
        name="Oasis", bg="#E7D6BB", surface="#FBF6EC", surface2="#F0E5D0",
        text="#3A2C1E", muted="#7C6A52", primary="#E0883A", secondary="#8A5A2B", border="#E3D2B5"),
    "nightsky": Palette(
        name="Night Sky", bg="#0A1024", surface="#141C38", surface2="#1E2746",
        text="#EAF0FF", muted="#9DAAC8", primary="#5B8DEF", secondary="#8B7BF0", border="#243056", dark=True),
    "daydream": Palette(
        name="Daydream", bg="#EEF0FF", surface="#FFFFFF", surface2="#EAECFF",
        text="#2A3550", muted="#5E6B8A", primary="#4F6BFF", secondary="#22D3EE", border="#E2E5F5"),
    "blossom": Palette(
        name="Blossom", bg="#FBEFF1", surface="#FFFFFF", surface2="#FBEAF0",
        text="#20304E", muted="#6E5F70", primary="#2C8A86", secondary="#D08AB0", border="#F1DEE6"),
    "petal": Palette(
        name="Petal", bg="#FCEEEA", surface="#FFFFFF", surface2="#FBE4E4",
        text="#4A2630", muted="#8A6670", primary="#B05566", secondary="#E0917F", border="#F2D9D9"),
    "platinum": Palette(
        name="Platinum", bg="#EDEFF2", surface="#FFFFFF", surface2="#E6E8EC",
        text="#2A2E36", muted="#6A707C", primary="#6B7280", secondary="#9AA1AD", border="#DCDFE4"),
    "opal": Palette(
        name="Opal", bg="#EEEAF2", surface="#FFFFFF", surface2="#EFE9F0",
        text="#45414F", muted="#847E90", primary="#8A7BA8", secondary="#C8A6C0", border="#E6DEE8"),
    "prism": Palette(
        name="Prism", bg="#EEF1FF", surface="#FFFFFF", surface2="#E9EDFF",
        text="#2B3A66", muted="#5F6B92", primary="#3B6BF5", secondary="#7C5CFF", border="#E0E6FA"),
    "manuscript": Palette(
        name="Manuscript", bg="#F6F3EC", surface="#FFFFFF", surface2="#EDE9DF",
        text="#1C1A15", muted="#6A6456", primary="#2A2620", secondary="#7C5E3B", border="#E5E0D4"),
    "blaze": Palette(
        name="Blaze", bg="#050505", surface="#121212", surface2="#1A1A1A",
        text="#FFFFFF", muted="#B0A89E", primary="#FF7A1A", secondary="#FFB36B", border="#2A2A2A", dark=True),
    "spearmint": Palette(
        name="Spearmint", bg="#E8F5EF", surface="#FFFFFF", surface2="#DCEFE6",
        text="#16314B", muted="#557066", primary="#1FA98C", secondary="#16314B", border="#CFE6DB"),
    "vortex": Palette(
        name="Vortex", bg="#08070F", surface="#15131F", surface2="#1E1B2C",
        text="#F2EFFA", muted="#A39DBE", primary="#A855F7", secondary="#22D3EE", border="#272338", dark=True),
    "kraft": Palette(
        name="Kraft", bg="#F2EBDD", surface="#FFFFFF", surface2="#EAE1CE",
        text="#2E2115", muted="#786A52", primary="#6F4E2E", secondary="#A06A3A", border="#E6DAC2"),
    "pine": Palette(
        name="Pine", bg="#14302A", surface="#1B3A33", surface2="#234A41",
        text="#F3EAD9", muted="#A9BBB0", primary="#E89B7C", secondary="#EBC9A0", border="#2E5249", dark=True),
    "bluejay": Palette(
        name="Bluejay", bg="#FFFFFF", surface="#F1F2F5", surface2="#E7E9ED",
        text="#1B2440", muted="#5C6478", primary="#2F5BD0", secondary="#2F5BD0", border="#E0E2E8"),
    "sapphire": Palette(
        name="Sapphire", bg="#0F1830", surface="#1A2545", surface2="#2A3358",
        text="#F4F6FF", muted="#A9B2D0", primary="#8FA0E8", secondary="#6E7FD8", border="#2C3A63", dark=True),
    "twilight": Palette(
        name="Twilight", bg="#EAF0F8", surface="#FBF6EC", surface2="#E3EAF4",
        text="#14233F", muted="#5C6A86", primary="#D6409F", secondary="#2F5BD0", border="#DCE4F0"),
    "amethyst": Palette(
        name="Amethyst", bg="#15102A", surface="#211A3D", surface2="#2B2350",
        text="#F3EFFB", muted="#ADA4C8", primary="#E24FAE", secondary="#A855F7", border="#322A55", dark=True),
    "indigo": Palette(
        name="Indigo", bg="#0B1230", surface="#15204A", surface2="#1E2A5C",
        text="#EEF1FF", muted="#9AA6CE", primary="#5B7FE0", secondary="#4F46E5", border="#25305E", dark=True),

    # ── light grid / blueprint (light versions of the dark grid look) ────────
    "blueprint": Palette(
        name="Blueprint", bg="#F6F9FF", surface="#FFFFFF", surface2="#EAF1FE",
        text="#142647", muted="#54668C", primary="#2F6BE0", secondary="#5B8DEF", border="#DBE6F7"),
    "grid": Palette(
        name="Grid", bg="#F5FBF8", surface="#FFFFFF", surface2="#E6F4EE",
        text="#102A22", muted="#4F6E62", primary="#12977C", secondary="#3FB6A0", border="#D4E9DF"),
    "draft": Palette(
        name="Draft", bg="#FAF6EF", surface="#FFFFFF", surface2="#F0EADC",
        text="#221C12", muted="#6E6450", primary="#DE7A2A", secondary="#2C2620", border="#E7DDC8"),

    # ── gallery-inspired additions (Envato / DesignShack style families) ─────
    # LIGHT
    "classy": Palette(
        name="Classy", bg="#FBFAF5", surface="#FFFFFF", surface2="#ECEFE6",
        text="#1B2A1E", muted="#5C6A58", primary="#1F5132", secondary="#B08D2D", border="#E1E6D9"),
    "blush": Palette(
        name="Blush", bg="#FDF6F4", surface="#FFFFFF", surface2="#F6E6E6",
        text="#3A2730", muted="#8A6F78", primary="#C45B7C", secondary="#6D4756", border="#F0DCDD"),
    "sand": Palette(
        name="Sand", bg="#F6F2EC", surface="#FFFFFF", surface2="#ECE5DA",
        text="#2A2620", muted="#6F685C", primary="#9A8268", secondary="#2A2620", border="#E5DCCD"),
    "runway": Palette(
        name="Runway", bg="#FFFFFF", surface="#FAFAFA", surface2="#F0F0F0",
        text="#0A0A0A", muted="#6B6B6B", primary="#E11D48", secondary="#0A0A0A", border="#E6E6E6"),
    "aquarelle": Palette(
        name="Aquarelle", bg="#FBFAFF", surface="#FFFFFF", surface2="#F0ECFB",
        text="#2A2540", muted="#6C6486", primary="#7C6BF0", secondary="#F06BB0", border="#E7E0F6"),
    "emerald": Palette(
        name="Emerald", bg="#FFFFFF", surface="#F1FAF5", surface2="#DFF2E9",
        text="#06281C", muted="#4D6E5F", primary="#047857", secondary="#0F766E", border="#CFE8DC"),
    "plum": Palette(
        name="Plum", bg="#FCFAFF", surface="#FFFFFF", surface2="#F0EAFA",
        text="#241A33", muted="#645579", primary="#6D28D9", secondary="#4338CA", border="#E3D9F4"),
    "apricot": Palette(
        name="Apricot", bg="#FFF8F2", surface="#FFFFFF", surface2="#FCEBDC",
        text="#2E2117", muted="#806B5A", primary="#F97316", secondary="#DB2777", border="#F4DEC9"),
    "moss": Palette(
        name="Moss", bg="#F7F8F3", surface="#FFFFFF", surface2="#EBEFE2",
        text="#232A1C", muted="#5F6953", primary="#6B7B3A", secondary="#3F4A2C", border="#E0E6D2"),
    # DARK
    "deco": Palette(
        name="Deco", bg="#0B0B0C", surface="#161514", surface2="#201E1B",
        text="#F3EEE3", muted="#A89C86", primary="#C9A24B", secondary="#8A7B5A", border="#2B2823", dark=True),
    "wine": Palette(
        name="Wine", bg="#1A0E12", surface="#2A171D", surface2="#361E26",
        text="#F6E9EC", muted="#C2A0AA", primary="#D24D6A", secondary="#E0B15A", border="#3F2530", dark=True),
    "mocha": Palette(
        name="Mocha", bg="#17120E", surface="#221A14", surface2="#2D231B",
        text="#F2E9DE", muted="#B6A48F", primary="#C98A4B", secondary="#7CA37E", border="#332720", dark=True),
    "crimson": Palette(
        name="Crimson", bg="#120608", surface="#1E0D10", surface2="#281216",
        text="#F8ECEC", muted="#C49A9C", primary="#FF3B5C", secondary="#FF8A3C", border="#341A1E", dark=True),
    "steel": Palette(
        name="Steel", bg="#14171C", surface="#1E232B", surface2="#272D37",
        text="#EDF1F6", muted="#97A0AD", primary="#60A5FA", secondary="#94A3B8", border="#2C333D", dark=True),

    # ── premium / editorial presets (taste-forward) ──────────────────────────
    "studio": Palette(                       # warm editorial light — magazine restraint
        name="Studio", bg="#F7F4EF", surface="#FFFFFF", surface2="#EFE9DF",
        text="#1A1714", muted="#6E6457", primary="#B4451F", secondary="#2E5E4E", border="#E6DECF"),
    "regent": Palette(                       # black + gold luxe dark
        name="Regent", bg="#0B0B0D", surface="#16161A", surface2="#1F1F24",
        text="#F4F1E9", muted="#B8B0A0", primary="#D4AF37", secondary="#C9A24B", border="#2A2A30", dark=True),
    "meridian": Palette(                     # crisp modern corporate light
        name="Meridian", bg="#FFFFFF", surface="#F4F6FB", surface2="#E9EDF6",
        text="#131A2B", muted="#5A6478", primary="#3949AB", secondary="#0E9AA8", border="#DDE3EE"),
}


_DEF_FONTS = Fonts("Inter", "Inter")
_FONT_PAIRS: dict[str, Fonts] = {
    "midnight": Fonts("Space Grotesk", "Inter"),
    "carbon": Fonts("Inter", "Inter"),
    "onyx": Fonts("Manrope", "Inter"),
    "obsidian": Fonts("Sora", "Inter"),
    "eclipse": Fonts("Sora", "Inter"),
    "graphite": Fonts("Space Grotesk", "Inter"),
    "aurora": Fonts("Sora", "Inter"),
    "nebula": Fonts("Manrope", "Inter"),
    "synthwave": Fonts("Unbounded", "Inter"),
    "neon": Fonts("Space Grotesk", "Inter"),
    "ember": Fonts("Archivo", "Inter"),
    "ink": Fonts("Fraunces", "Inter", heading_pptx="Georgia"),
    "noir": Fonts("Archivo", "Inter"),
    "evergreen": Fonts("Space Grotesk", "Inter"),
    "royal": Fonts("Fraunces", "Inter", heading_pptx="Georgia"),
    "slate": Fonts("Inter", "Inter"),
    "cloud": Fonts("Plus Jakarta Sans", "Inter"),
    "cobalt": Fonts("Inter", "Inter"),
    "azure": Fonts("Outfit", "Inter"),
    "consultant": Fonts("Libre Franklin", "Inter"),
    "mist": Fonts("Hanken Grotesk", "Inter"),
    "snow": Fonts("Inter", "Inter"),
    "paper": Fonts("Archivo", "Inter"),
    "editorial": Fonts("Playfair Display", "Inter", heading_pptx="Georgia"),
    "champagne": Fonts("Cormorant Garamond", "Inter", heading_pptx="Georgia"),
    "sandstone": Fonts("Fraunces", "Inter", heading_pptx="Georgia"),
    "linen": Fonts("Spectral", "Inter", heading_pptx="Georgia"),
    "sunset": Fonts("DM Serif Display", "DM Sans", heading_pptx="Georgia"),
    "teal": Fonts("Space Grotesk", "IBM Plex Sans"),
    "mint": Fonts("Outfit", "Inter"),
    "arctic": Fonts("Outfit", "Inter"),
    "coral": Fonts("Poppins", "Inter"),
    "grape": Fonts("Sora", "Inter"),
    "forest": Fonts("Spectral", "Inter", heading_pptx="Georgia"),
    # Gamma-inspired presets
    "oxford": Fonts("Spectral", "Inter", heading_pptx="Georgia"),
    "pearl": Fonts("Manrope", "Inter"),
    "charcoal": Fonts("Inter", "Inter"),
    "oasis": Fonts("Fraunces", "Inter", heading_pptx="Georgia"),
    "nightsky": Fonts("Sora", "Inter"),
    "daydream": Fonts("Plus Jakarta Sans", "Inter"),
    "blossom": Fonts("Fraunces", "Inter", heading_pptx="Georgia"),
    "petal": Fonts("Poppins", "Inter"),
    "platinum": Fonts("Outfit", "Inter"),
    "opal": Fonts("Spectral", "Inter", heading_pptx="Georgia"),
    "prism": Fonts("Plus Jakarta Sans", "Inter"),
    "manuscript": Fonts("Lora", "Inter", heading_pptx="Georgia"),
    "blaze": Fonts("Archivo", "Inter"),
    "spearmint": Fonts("Sora", "Inter"),
    "vortex": Fonts("Sora", "Inter"),
    "kraft": Fonts("Fraunces", "Inter", heading_pptx="Georgia"),
    "pine": Fonts("Fraunces", "Inter", heading_pptx="Georgia"),
    "bluejay": Fonts("Playfair Display", "Inter", heading_pptx="Georgia"),
    "sapphire": Fonts("Playfair Display", "Inter", heading_pptx="Georgia"),
    "twilight": Fonts("Plus Jakarta Sans", "Inter"),
    "amethyst": Fonts("Sora", "Inter"),
    "indigo": Fonts("Inter", "Inter"),
    "blueprint": Fonts("Space Grotesk", "IBM Plex Sans"),
    "grid": Fonts("Space Grotesk", "IBM Plex Sans"),
    "draft": Fonts("Archivo", "Inter"),
    "classy": Fonts("Fraunces", "Inter", heading_pptx="Georgia"),
    "blush": Fonts("Cormorant Garamond", "Inter", heading_pptx="Georgia"),
    "sand": Fonts("Inter", "Inter"),
    "runway": Fonts("Archivo", "Inter"),
    "aquarelle": Fonts("Sora", "Inter"),
    "emerald": Fonts("Inter", "Inter"),
    "plum": Fonts("Plus Jakarta Sans", "Inter"),
    "apricot": Fonts("Poppins", "Inter"),
    "moss": Fonts("Inter", "Inter"),
    "deco": Fonts("Fraunces", "Inter", heading_pptx="Georgia"),
    "wine": Fonts("Playfair Display", "Inter", heading_pptx="Georgia"),
    "mocha": Fonts("Fraunces", "Inter", heading_pptx="Georgia"),
    "crimson": Fonts("Archivo", "Inter"),
    "steel": Fonts("Inter", "Inter"),
    "studio": Fonts("Fraunces", "Inter", heading_pptx="Georgia"),
    "regent": Fonts("Playfair Display", "Inter", heading_pptx="Georgia"),
    "meridian": Fonts("Plus Jakarta Sans", "Inter"),
}


# Each theme's visual style profile (the "look", beyond colour). Distributed so
# the dark group AND the light group each span several distinct looks.
_STYLES: dict[str, str] = {
    # glow — mesh-gradient bg, frosted-glass cards, grain, glow orbs, gradient headings
    "midnight": "glow", "aurora": "glow", "nebula": "glow", "eclipse": "glow", "obsidian": "glow",
    # flat — solid bg, solid bordered cards, no grain/orbs, solid headings (clean SaaS)
    "carbon": "flat", "onyx": "flat", "slate": "flat", "cloud": "flat", "cobalt": "flat",
    "snow": "flat", "mist": "flat", "arctic": "flat", "teal": "flat", "mint": "flat", "azure": "flat",
    # neon — grid background, outlined glowing cards, pill kicker, gradient headings (cyber)
    "neon": "neon", "synthwave": "neon",
    # editorial — flat paper/dark, hairline flat cards, serif solid headings, vertical-bar kicker, sharp corners
    "ink": "editorial", "editorial": "editorial", "champagne": "editorial", "sandstone": "editorial",
    "linen": "editorial", "royal": "editorial", "forest": "editorial", "paper": "editorial",
    # wash — bold diagonal gradient background, translucent cards, pill kicker (poster/vibrant)
    "ember": "wash", "coral": "wash", "grape": "wash", "sunset": "wash",
    # mono — minimal: flat bg, hairline outline cards, sharp corners, solid headings (brutalist/consulting)
    "noir": "mono", "graphite": "mono", "evergreen": "mono", "consultant": "mono",
    # Gamma-inspired presets
    "oxford": "editorial", "pearl": "flat", "charcoal": "flat", "oasis": "editorial",
    "nightsky": "stars", "daydream": "iris", "blossom": "dream", "petal": "dream",
    "platinum": "dream", "opal": "dream", "prism": "iris", "manuscript": "editorial",
    "blaze": "edge", "spearmint": "flat", "vortex": "halo", "kraft": "editorial",
    "pine": "edge", "bluejay": "editorial", "sapphire": "editorial", "twilight": "wash",
    "amethyst": "flat", "indigo": "flat",
    # light grid / blueprint
    "blueprint": "blueprint", "grid": "blueprint", "draft": "blueprint",
    # gallery additions
    "classy": "editorial", "blush": "editorial", "sand": "flat", "runway": "flat",
    "aquarelle": "dream", "emerald": "flat", "plum": "flat", "apricot": "wash", "moss": "flat",
    "deco": "editorial", "wine": "editorial", "mocha": "editorial", "crimson": "flat", "steel": "flat",
    # premium presets
    "studio": "editorial", "regent": "editorial", "meridian": "flat",
}


# Sub-category for the gallery's two-level browser: each theme is light/dark
# (palette.dark) AND one of six families. Used by the Design panel filters.
_CATEGORIES: dict[str, str] = {
    # dark
    "midnight": "tech", "carbon": "tech", "onyx": "tech", "obsidian": "tech", "eclipse": "creative",
    "graphite": "minimal", "aurora": "creative", "nebula": "tech", "synthwave": "bold", "neon": "bold",
    "ember": "bold", "ink": "elegant", "noir": "minimal", "evergreen": "tech", "royal": "elegant",
    "charcoal": "minimal", "nightsky": "creative", "blaze": "bold", "vortex": "creative",
    "pine": "elegant", "sapphire": "elegant", "amethyst": "bold", "indigo": "corporate",
    "deco": "elegant", "wine": "elegant", "mocha": "elegant", "crimson": "bold", "steel": "corporate",
    # light
    "slate": "corporate", "cloud": "corporate", "cobalt": "corporate", "azure": "corporate",
    "consultant": "corporate", "mist": "minimal", "snow": "minimal", "paper": "minimal",
    "editorial": "elegant", "champagne": "elegant", "sandstone": "elegant", "linen": "elegant",
    "sunset": "bold", "teal": "tech", "mint": "tech", "arctic": "corporate", "coral": "bold",
    "grape": "bold", "forest": "elegant", "oxford": "corporate", "pearl": "minimal", "oasis": "elegant",
    "daydream": "creative", "blossom": "creative", "petal": "creative", "platinum": "minimal",
    "opal": "creative", "prism": "creative", "manuscript": "elegant", "spearmint": "corporate",
    "kraft": "elegant", "bluejay": "corporate", "twilight": "creative",
    "blueprint": "tech", "grid": "tech", "draft": "tech",
    "classy": "elegant", "blush": "elegant", "sand": "minimal", "runway": "bold",
    "aquarelle": "creative", "emerald": "corporate", "plum": "corporate", "apricot": "bold", "moss": "minimal",
    # premium presets
    "regent": "elegant",                     # dark
    "studio": "elegant", "meridian": "corporate",   # light
}

CATEGORIES = ["minimal", "corporate", "tech", "bold", "elegant", "creative"]


def category_of(key: str) -> str:
    return _CATEGORIES.get(key, "creative")


def style_of(key: str) -> str:
    return _STYLES.get(key, "glow")


def get_theme(key: str = "midnight") -> Theme:
    if key not in PALETTES:
        raise ValueError(f"unknown theme {key!r}; choose from {list(PALETTES)}")
    return Theme(key=key, palette=PALETTES[key], fonts=_FONT_PAIRS.get(key, _DEF_FONTS),
                 style=_STYLES.get(key, "glow"))


def list_themes() -> list[str]:
    return list(PALETTES)


# ---- WCAG contrast ----------------------------------------------------------
def _srgb_to_lin(c: float) -> float:
    c = c / 255.0
    return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4


def _luminance(hex_color: str) -> float:
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return 0.2126 * _srgb_to_lin(r) + 0.7152 * _srgb_to_lin(g) + 0.0722 * _srgb_to_lin(b)


def contrast_ratio(fg: str, bg: str) -> float:
    l1, l2 = _luminance(fg), _luminance(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 2)


def hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = hex_color.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def with_alpha(hex_color: str, alpha: float) -> str:
    r, g, b = hex_to_rgb(hex_color)
    return f"rgba({r},{g},{b},{alpha})"
