"""Brand tokens and font resolution.

Semantic names only. Artifact specs never set raw colour values, which is what
makes the brand swappable: the token names are the contract, the values are data.

A brand is a JSON file in ``brands/``. Select one with ``brand: <name-or-path>``
in the spec, or ``BLOG_FIGURES_BRAND`` in the environment. A brand file that
omits a token inherits it, so a new brand can be three colours rather than a
complete copy.
"""

from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

from .errors import ArtifactError

BRAND_DIR = Path(__file__).resolve().parent.parent / "brands"
DEFAULT_BRAND = "vector"

PALETTE = {
    "pink": "#EB088A",
    "blue": "#313CFF",
    "purple": "#8A25C9",
    "cyan": "#48C0D9",
    "amber": "#FF9E00",
    "lime": "#CFF933",
    "green": "#1DB47F",
    "red": "#E8553A",
    "black": "#000000",
    "white": "#FFFFFF",
    "ink": "#222222",
    "gray": "#666666",
    "card": "#F5F5F5",
}

TOKENS = {
    "surface.page": PALETTE["white"],
    "surface.card": PALETTE["card"],
    "surface.selected": PALETTE["pink"],
    "surface.muted": "#EDEDED",
    "text.primary": PALETTE["ink"],
    "text.secondary": PALETTE["gray"],
    "text.inverse": PALETTE["white"],
    "line.rule": "#D8D8D8",
    "line.strong": PALETTE["ink"],
    "accent.primary": PALETTE["pink"],
    "accent.secondary": PALETTE["blue"],
    "accent.support": PALETTE["cyan"],
    "evidence.measured": PALETTE["green"],
    "evidence.sourced": PALETTE["blue"],
    "evidence.illustrative": PALETTE["amber"],
}

FONT_REGULAR_CANDIDATES = (
    "~/.fonts/open-sans/OpenSans-Variable.ttf",
    "/usr/share/fonts/truetype/open-sans/OpenSans-Regular.ttf",
    "/usr/share/fonts/opentype/open-sans/OpenSans-Regular.ttf",
    "/Library/Fonts/OpenSans-Regular.ttf",
    "/usr/share/fonts/truetype/lato/Lato-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
)

FONT_BOLD_CANDIDATES = (
    "~/.fonts/open-sans/OpenSans-Variable.ttf",
    "/usr/share/fonts/truetype/open-sans/OpenSans-Bold.ttf",
    "/usr/share/fonts/opentype/open-sans/OpenSans-Bold.ttf",
    "/Library/Fonts/OpenSans-Bold.ttf",
    "/usr/share/fonts/truetype/lato/Lato-Bold.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
)

DOCX_FONT = "Open Sans"
ACTIVE_BRAND = DEFAULT_BRAND

#: The width every Pillow renderer lays out in. Coordinates, font sizes, and the
#: legibility floors are all in these logical pixels; `SCALE` maps them to device
#: pixels, so a still drawn for 1200 renders at 2000 with real detail rather
#: than an upscale.
LOGICAL_WIDTH = 1200
#: Still width a spec gets when it names none: wide enough for click-to-expand.
DEFAULT_STILL_WIDTH = 2000
SCALE = 1.0


def set_still_width(width: int | None) -> None:
    """Render stills `width` device pixels wide. None restores logical size."""
    global SCALE
    SCALE = (width or LOGICAL_WIDTH) / LOGICAL_WIDTH
    font.cache_clear()

#: What `load_brand` resets to before applying a brand. Without the reset, a
#: token one brand sets and the next omits would carry over, so building two
#: variants in one process gave the second a mix of both.
_DEFAULTS = {
    "palette": dict(PALETTE),
    "tokens": dict(TOKENS),
    "regular": FONT_REGULAR_CANDIDATES,
    "bold": FONT_BOLD_CANDIDATES,
    "docx": DOCX_FONT,
}

#: Web-surface brand data: shader colour pairs, the pixel-lattice motif, the
#: scrim, and the theme's own reveal easing. Empty for a brand that declares no
#: `web` block, which is why every consumer must degrade rather than assume.
#:
#: This is separate from PALETTE and TOKENS because it describes motion and
#: generative grounds, which the print and DOCX paths have no concept of. It is
#: read by the header system and the component runtime, never by the Pillow
#: renderers.
WEB: dict[str, object] = {}

class BrandError(ArtifactError, KeyError):
    """A brand, or a file it points at, cannot be resolved."""

    def __str__(self) -> str:  # KeyError would quote the message
        return str(self.args[0]) if self.args else ""


def _available_brands() -> list[str]:
    """Brand names that `load_brand` will accept.

    Searches one level down as well as the top level, because a brand that ships
    static assets wants its own directory (`brands/vector-web/vector-web.json`)
    rather than a loose file beside its asset folder. Before this, such a brand
    existed on disk and was unreachable by name, which is a failure with no error
    message attached to it.
    """
    names = {p.stem for p in BRAND_DIR.glob("*.json")}
    names |= {p.stem for p in BRAND_DIR.glob("*/*.json")}
    return sorted(names)


def _brand_file(name: str) -> Path:
    candidate = Path(name)
    if candidate.suffix == ".json" and candidate.exists():
        return candidate
    built_in = BRAND_DIR / f"{name}.json"
    if built_in.exists():
        return built_in
    nested = BRAND_DIR / name / f"{name}.json"
    if nested.exists():
        return nested
    available = ", ".join(_available_brands()) or "none"
    raise BrandError(f"unknown brand '{name}'; available: {available}, or give a path to a .json")


def _load_web(spec: object, brand_path: Path) -> None:
    """Resolve a brand's `web` block, which may be inline or a path to a sibling.

    A string is read as a path relative to the brand file. That keeps the common
    case (`"web": "vector-web/vector-web.json"`) to one line while letting a
    project brand inline the whole block if it prefers.
    """
    global WEB
    WEB = {}
    if not spec:
        return
    if isinstance(spec, str):
        web_path = (brand_path.parent / spec).resolve()
        if not web_path.exists():
            raise BrandError(
                f"brand '{brand_path}' points its web block at '{spec}', "
                f"which does not exist (looked in {web_path}). "
                f"Fix: correct the path, inline the block, or drop the key."
            )
        WEB = json.loads(web_path.read_text(encoding="utf-8"))
    elif isinstance(spec, dict):
        WEB = dict(spec)


def load_brand(name: str | None = None) -> None:
    """Make a brand the active palette, tokens, and fonts.

    Keys the brand omits fall back to the skill defaults, never to whichever
    brand was loaded before.
    """
    name = name or os.environ.get("BLOG_FIGURES_BRAND") or DEFAULT_BRAND
    brand_path = _brand_file(name)
    data = json.loads(brand_path.read_text(encoding="utf-8"))
    PALETTE.clear()
    PALETTE.update(_DEFAULTS["palette"])
    PALETTE.update(data.get("palette") or {})
    TOKENS.clear()
    TOKENS.update(_DEFAULTS["tokens"])
    TOKENS.update(data.get("tokens") or {})
    _load_web(data.get("web"), brand_path)
    fonts = data.get("fonts") or {}
    global FONT_REGULAR_CANDIDATES, FONT_BOLD_CANDIDATES, DOCX_FONT, ACTIVE_BRAND
    FONT_REGULAR_CANDIDATES = tuple(fonts.get("regular") or _DEFAULTS["regular"])
    FONT_BOLD_CANDIDATES = tuple(fonts.get("bold") or _DEFAULTS["bold"])
    DOCX_FONT = str(fonts.get("docx", _DEFAULTS["docx"]))
    ACTIVE_BRAND = data.get("name", name)
    font.cache_clear()
    font_path.cache_clear()


#: Accent colours are chosen for fills, where they sit on large areas and carry
#: the brand. As *text on a light surface* several of them fail WCAG: the pink is
#: 3.73:1 and the cyan 2.14:1 against white, both under the 4.5:1 floor. Rather
#: than dulling the brand everywhere, each accent gets a darker text-safe partner
#: and text resolves through it.
#:
#: This was found by running axe over the components of an article that was ready
#: to go to MarComms; all five failed the same way.
TEXT_SAFE = {
    "accent.primary": "text.accent",
    "accent.secondary": "text.accent.secondary",
    "accent.support": "text.accent.support",
}


def text_safe(name: str) -> str:
    """Resolve a token for use as text on a light surface.

    Pass any token name. Accent tokens map to their text-safe partner; everything
    else is returned unchanged, so this is always safe to apply.
    """
    mapped = TEXT_SAFE.get(name, name)
    if mapped in TOKENS:
        return TOKENS[mapped]
    return token(name)


def token(name: str) -> str:
    if name in TOKENS:
        return TOKENS[name]
    if name in PALETTE:
        return PALETTE[name]
    raise BrandError(f"unknown design token '{name}'; known: {', '.join(sorted(TOKENS))}")


def rgb(name: str) -> tuple[int, int, int]:
    value = token(name).lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


@lru_cache(maxsize=4)
def font_path(*, bold: bool = False) -> Path | None:
    candidates = FONT_BOLD_CANDIDATES if bold else FONT_REGULAR_CANDIDATES
    for candidate in candidates:
        # Brands may name a font under the user's home, so a candidate list can
        # be shared across machines instead of naming one operator's path.
        path = Path(candidate).expanduser()
        if path.exists():
            return path
    return None


@lru_cache(maxsize=64)
def font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """The brand face at `size` logical pixels, loaded at device size."""
    path = font_path(bold=bold)
    if path is None:
        return ImageFont.load_default()
    face = ImageFont.truetype(str(path), size if SCALE == 1.0 else size * SCALE)
    if bold:
        # A variable font loads at its default instance, which for Open Sans is
        # weight 400. Without this a bold request is served at regular weight and
        # nothing reports it. A static face carries no named instances and raises,
        # which is the normal path and not an error.
        try:
            face.set_variation_by_name("Bold")
        except Exception:  # noqa: BLE001 - static faces raise; that is expected
            pass
    return face


# ------------------------------------------------------------------- ground
#
# The header ground: the AI Engineering fluid gradient (135deg), the pixel
# lattice from the landing page composited over it, and the vertical scrim.
# A brand opts figures into it with `"ground.enabled": "1"` plus `ground.a` /
# `ground.b` / `ground.ink` tokens. Everything here degrades to the plain light
# surface when those tokens are absent, so the default brand is untouched.

LATTICE_COLS, LATTICE_ROWS = 13, 8

#: The AI Engineering landing page's 28-cell pixel seed, transcribed 1:1 from
#: the `vector-web` brand block. It is the static anchor the header tiles.
LATTICE_SEED = (
    (0, 6), (1, 7), (2, 2), (2, 6), (3, 3), (3, 4), (3, 7), (4, 2), (4, 4),
    (4, 5), (5, 0), (5, 3), (5, 4), (5, 6), (6, 1), (7, 2), (7, 5), (7, 7),
    (8, 4), (8, 6), (8, 7), (9, 3), (9, 4), (9, 7), (10, 3), (10, 5), (11, 4),
    (12, 5),
)

#: The header scrim's vertical stops: ink opacity 0.42 at the top, 0 at 38%,
#: 0.72 at the bottom. Headlines and captions sit in those darker bands.
SCRIM_STOPS = ((0.0, 0.42), (0.38, 0.0), (1.0, 0.72))


def text_token(token: str) -> str:
    """The NAME of the text-safe partner of an accent token, when the brand has one."""
    mapped = TEXT_SAFE.get(token, token)
    return mapped if mapped in TOKENS else token


def ink_for(token: str) -> str:
    """The readable counterpart of a fill token, for when it is used as text.

    A saturated accent is designed to be a filled shape. Reused as type on a
    dark card it stops being readable: measured on this brand, `accent.support`
    is 2.69:1 as text where its cyan counterpart is 8.00:1, so one series in
    every two-series figure was systematically harder to read than the other.
    Brands that define `text.<token>` supply a lighter ink for exactly this, and
    this is the one place that has to remember to ask for it.
    """
    # Returns a token NAME, not a value: every caller passes it straight to a
    # `colour=` that resolves names.
    return f"text.{token}" if f"text.{token}" in TOKENS else token


def _luminance(hex_colour: str) -> float:
    value = hex_colour.lstrip("#")
    channels = [int(value[i : i + 2], 16) / 255 for i in (0, 2, 4)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a: str, b: str) -> float:
    """WCAG contrast ratio between two hex colours."""
    la, lb = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def readable_on(background: str, preferred: str | None = None) -> str:
    """A text colour for `background`: `preferred` if it reaches 4.5:1, else
    whichever of white, the brand ink, and black reads best.

    Mid-luminance fills such as the brand pink reach 4.5:1 with neither white
    (4.3:1) nor a dark grey ink (3.7:1), only with black.
    """
    if preferred and contrast(preferred, background) >= 4.5:
        return preferred
    ink = TOKENS.get("text.primary", "#222222")
    return max(("#FFFFFF", ink, "#000000"), key=lambda colour: contrast(colour, background))


def ground_enabled() -> bool:
    """Whether figures should carry the header ground (gradient + lattice + scrim)."""
    return TOKENS.get("ground.enabled") == "1"


def ground_colours() -> tuple[str, str]:
    return (
        TOKENS.get("ground.a") or PALETTE.get("purple", "#8A25C9"),
        TOKENS.get("ground.b") or PALETTE.get("cyan", "#03BFDC"),
    )


def ground_ink() -> str:
    return TOKENS.get("ground.ink") or "#080618"


def lattice_seed() -> tuple[tuple[int, int], ...]:
    """The active brand's lattice seed cells, or the built-in seed without one."""
    cells = (WEB.get("pixel_lattice") or {}).get("seed_cells") if isinstance(WEB, dict) else None
    return tuple(tuple(cell) for cell in cells) if cells else LATTICE_SEED


def _rgba(hex_colour: str, alpha: float) -> str:
    value = hex_colour.lstrip("#")
    r, g, b = (int(value[i : i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alpha:g})"


def ground_overlay_css(selector: str, width: int, height: int) -> str:
    """CSS that lays the lattice and the scrim over `selector`, for a component stage.

    `selector` must be positioned. Every component runtime calls this, so the
    ground reads the same whichever path built the figure. Empty off the ground.
    """
    if not ground_enabled():
        return ""
    lattice = lattice_data_uri(lattice_cell(width, height))
    ink = ground_ink()
    stops = ",".join(f"{_rgba(ink, alpha)} {position * 100:g}%" for position, alpha in SCRIM_STOPS)
    return (
        f'{selector}::before{{content:"";position:absolute;inset:0;z-index:1;'
        f'background-image:url("{lattice}");background-repeat:repeat;pointer-events:none;}}'
        f'{selector}::after{{content:"";position:absolute;inset:0;z-index:2;pointer-events:none;'
        f"background:linear-gradient(180deg,{stops});}}"
    )


def lattice_cell(width: int, height: int) -> int:
    """Cell size in px: scales with the surface, never below a legible minimum."""
    return max(14, min(width, height) // 24)


def lattice_data_uri(cell: int, opacity: float = 0.045) -> str:
    """Tiled white pixel lattice as a self-contained SVG data URI for CSS.

    The default matches the raster ground's alpha. At 0.12 the tiles read as
    blocks laid over the figure rather than as texture under it, and the
    components looked busier than the stills of the same figures.
    """
    from urllib.parse import quote

    rects = "".join(
        f'<rect x="{cx * cell}" y="{cy * cell}" width="{cell}" height="{cell}" '
        f'fill="#FFFFFF" fill-opacity="{opacity}"/>'
        for cx, cy in lattice_seed()
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" '
        f'width="{LATTICE_COLS * cell}" height="{LATTICE_ROWS * cell}">{rects}</svg>'
    )
    return "data:image/svg+xml," + quote(svg)
