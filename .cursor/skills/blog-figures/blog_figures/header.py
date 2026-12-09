"""The generative header: one banner per post, composed from named slots.

`ground`, `field`, `targets`, `forces`, `overlays`, `reactive`, and `scrim` each
take a module name and parameters (see `web/kit/header/header.js` and
`references/header.md`). This module validates a spec against the catalogue the
JavaScript publishes, renders the live page, and captures its poster.

A header is not an artifact. It has no manuscript marker and there is at most
one per post, so it is a top-level spec block with its own output directory. It
ships as the post's opening figure; whether a site can use it anywhere else is a
delivery decision, not something this module knows.

When the banner carries a title (`title: overlay`), contrast is measured on the
captured pixels: over a generative ground nothing in the spec predicts
legibility.
"""

from __future__ import annotations

from .errors import ArtifactError

import json
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from PIL import Image

from . import theme
from .component.catalogue import WEB_ROOT, KitUnavailable, require_kit

#: Poster size when the spec gives none: 2000px wide for click-to-expand, at
#: 21:9, a common banner shape.
DEFAULT_SIZE = (2000, 857)

#: Spec keys from before the slot grammar, with what replaced each.
_RETIRED = {
    "venn": "targets (two circles) plus a `membrane` force and a `lens` overlay",
    "spine": "an `axis` overlay",
    "link": "a `links` overlay",
    "regenerate": "`forces: []` (no forces) or `forces: [{force: homeostasis}]`",
}

#: WCAG AA for large text. A headline is always large text, so 3.0 is the correct
#: floor rather than 4.5; the build aims higher because a gradient moves.
CONTRAST_FLOOR = 4.5
CONTRAST_LARGE_TEXT_FLOOR = 3.0

HEADER_BUNDLE = WEB_ROOT / "kit" / "dist" / "header.bundle.js"

KNOWN_REACTIONS = ("illuminate", "attract", "reveal", "write", "parallax", "none")


class HeaderError(ArtifactError, RuntimeError):
    """The header cannot be built as specified."""


@dataclass
class Header:
    headline: str
    gradient: dict[str, str]
    field: dict[str, Any]
    targets: list[dict[str, Any]] = field(default_factory=list)
    #: None means the field's default: a scored lattice heals toward its score.
    forces: list[dict[str, Any]] | None = None
    overlays: list[dict[str, Any]] = field(default_factory=list)
    reactive: list[str] = field(default_factory=list)
    scrim: str = "standard"
    eyebrow: str = ""
    seed: int = 0
    alt: str = ""
    #: `none` (default): the banner carries no words, because the page around it
    #: prints the title. `overlay`: the headline is set over the banner.
    title: str = "none"
    size: tuple[int, int] = DEFAULT_SIZE

    def payload(self) -> dict:
        return {
            "headline": self.headline,
            "gradient": self.gradient,
            "field": self.field,
            "targets": self.targets,
            "forces": self.forces,
            "overlays": self.overlays,
            "reactive": self.reactive,
            "seed": self.seed,
            "scrim": self.scrim,
        }


def hash_text(text: str) -> int:
    """FNV-1a, matching `hashText` in header.js so both sides agree on a seed."""
    h = 2166136261
    for char in text:
        h ^= ord(char)
        h = (h * 16777619) & 0xFFFFFFFF
    return h


def _gradient_pair(name: str) -> dict[str, str]:
    pairs = {p["name"]: p for p in (theme.WEB.get("fluid_gradient") or {}).get("approved_pairs", [])}
    if name not in pairs:
        raise HeaderError(
            f"[header] unknown gradient '{name}'; available: {', '.join(sorted(pairs))}. "
            f"Fix: pick one, or add a pair to the brand's web block."
        )
    return pairs[name]


def _motifs() -> dict[str, dict]:
    """Motif metadata, read from the JS that implements them."""
    require_kit()
    result = subprocess.run(
        ["node", "--input-type=module", "-e",
         "import {MOTIFS, REACTIONS, OBJECTS, BEHAVIOURS, ARRANGEMENTS, FORCES, OVERLAYS, SHAPES} "
         "from './kit/header/header.js';"
         "const meta=(o)=>Object.fromEntries(Object.entries(o).map(([k,v])=>[k,"
         "{summary:v.summary,keys:v.keys,lattice:!!v.lattice}]));"
         "console.log(JSON.stringify({motifs: Object.fromEntries("
         "Object.entries(MOTIFS).map(([k,v])=>[k,{summary:v.summary,shape:v.shape}])),"
         "reactions: REACTIONS, forces: meta(FORCES), overlays: meta(OVERLAYS), shapes: SHAPES,"
         "objects: Object.fromEntries(Object.entries(OBJECTS).map("
         "([k,v])=>[k,{behaviour:v.behaviour,cells:v.cells.length}])),"
         "behaviours: BEHAVIOURS, arrangements: ARRANGEMENTS}))"],
        cwd=WEB_ROOT, capture_output=True, text=True, timeout=60,
    )
    if result.returncode != 0:
        raise HeaderError(f"[header] could not read the motif catalogue:\n{result.stderr.strip()}")
    return json.loads(result.stdout)


def load_header(raw: dict[str, Any], publication: dict[str, Any]) -> Header | None:
    """Build a Header from the spec block, or None when the post declares none."""
    if not raw:
        return None

    headline = str(raw.get("headline") or publication.get("title") or "").strip()
    if not headline:
        raise HeaderError(
            "[header] no headline. "
            "Fix: set header.headline, or publication.title, which it falls back to."
        )

    for key in ("hero", *_RETIRED):
        if key in raw or key in (raw.get("field") or {}):
            replacement = _RETIRED.get(key, "nothing: the banner is the opening figure; "
                                       "set `title: overlay` to put the headline on it")
            raise HeaderError(
                f"[header] `{key}` is retired. Use {replacement}. "
                f"See references/header.md."
            )

    ground = raw.get("ground") or {}
    gradient = _gradient_pair(str(ground.get("gradient") or raw.get("gradient") or "signature"))

    field_raw = dict(raw.get("field") or {})
    motif = str(field_raw.pop("motif", "lattice"))
    catalogue = _motifs()
    if motif not in catalogue["motifs"]:
        options = "\n".join(
            f"    {name}: {meta['summary']} (use for {meta['shape']})"
            for name, meta in catalogue["motifs"].items()
        )
        raise HeaderError(
            f"[header] unknown motif '{motif}'. Available:\n{options}\n"
            f"  Fix: pick the motif whose shape matches the seed you have."
        )

    seed_raw = field_raw.pop("seed", "brand")
    field_config: dict[str, Any] = {"motif": motif, "density": field_raw.pop("density", 0.4)}
    field_config.update(field_raw)

    if field_config.get("score"):
        _validate_score(field_config["score"], motif, catalogue)

    if seed_raw == "brand" or seed_raw is None:
        lattice = theme.WEB.get("pixel_lattice") or {}
        field_config["cells"] = lattice.get("seed_cells")
        field_config["grid"] = lattice.get("seed_grid")
        seed = hash_text(headline)
    elif isinstance(seed_raw, dict) and "text" in seed_raw:
        seed = hash_text(str(seed_raw["text"]))
    elif isinstance(seed_raw, dict) and "from" in seed_raw:
        seed, extra = _seed_from_file(seed_raw, motif)
        field_config.update(extra)
    elif isinstance(seed_raw, int):
        seed = seed_raw
    else:
        raise HeaderError(
            f"[header] cannot read seed {seed_raw!r}. "
            f"Fix: use `brand`, an integer, {{text: ...}}, or {{from: <path>, as: graph|field}}."
        )

    targets = _validate_targets(raw.get("targets"), catalogue)
    forces = _validate_slot(raw.get("forces"), "forces", "force", catalogue["forces"], motif, targets)
    overlays = _validate_slot(
        raw.get("overlays"), "overlays", "mark", catalogue["overlays"], motif, targets
    ) or []

    title = str(raw.get("title", "none"))
    if title not in ("none", "overlay"):
        raise HeaderError(
            f"[header] title is '{title}'; use 'none' (the page prints the title) "
            f"or 'overlay' (the headline is set over the banner)."
        )
    size = raw.get("size") or DEFAULT_SIZE
    if (not isinstance(size, (list, tuple)) or len(size) != 2
            or not all(isinstance(v, int) and v > 0 for v in size)):
        raise HeaderError(f"[header] size must be [width, height] in pixels, got {size!r}.")

    reactive = [str(r) for r in (raw.get("reactive") or ["illuminate"])]
    unknown = [r for r in reactive if r not in KNOWN_REACTIONS]
    if unknown:
        raise HeaderError(
            f"[header] unknown reaction(s) {', '.join(unknown)}; "
            f"available: {', '.join(KNOWN_REACTIONS)}. "
            f"Fix: pick from those, or drop the key for the default (illuminate)."
        )

    return Header(
        headline=headline,
        eyebrow=str(raw.get("eyebrow") or ""),
        gradient={"name": gradient["name"], "a": gradient["a"], "b": gradient["b"]},
        field=field_config,
        targets=targets,
        forces=forces,
        overlays=overlays,
        reactive=reactive,
        scrim=str(raw.get("scrim", "standard")),
        seed=seed & 0xFFFFFFFF,
        alt=str(raw.get("alt") or "").strip(),
        title=title,
        size=(int(size[0]), int(size[1])),
    )


def _validate_targets(raw: Any, catalogue: dict) -> list[dict[str, Any]]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise HeaderError("[header] targets must be a list of shapes.")
    shapes = catalogue["shapes"]
    for index, target in enumerate(raw):
        if not isinstance(target, dict) or target.get("shape") not in shapes:
            raise HeaderError(
                f"[header] targets[{index}] needs `shape`, one of: {', '.join(shapes)}. "
                f"Got {target!r}."
            )
        at = target.get("at")
        if not (isinstance(at, list) and len(at) == 2):
            raise HeaderError(
                f"[header] targets[{index}].at must be [x, y] as fractions of the banner."
            )
    return list(raw)


def _validate_slot(
    raw: Any, slot: str, key: str, available: dict, motif: str, targets: list
) -> list[dict[str, Any]] | None:
    """Check a forces or overlays list against the catalogue the JavaScript publishes."""
    if raw is None:
        return None
    if not isinstance(raw, list):
        raise HeaderError(f"[header] {slot} must be a list.")
    for index, entry in enumerate(raw):
        name = entry.get(key) if isinstance(entry, dict) else None
        if name not in available:
            listing = "\n".join(
                f"    {n}: {meta['summary']}\n      keys: {meta['keys']}"
                for n, meta in available.items()
            )
            raise HeaderError(
                f"[header] {slot}[{index}] needs `{key}`, one of:\n{listing}\nGot {entry!r}."
            )
        if (slot == "forces" or available[name].get("lattice")) and motif != "lattice":
            raise HeaderError(
                f"[header] {slot}[{index}] `{name}` acts on a Life field, so it needs "
                f"field.motif `lattice`, not '{motif}'."
            )
        for ref in entry.get("of") or ([entry["track"]] if "track" in entry else []):
            if not isinstance(ref, int) or not 0 <= ref < len(targets):
                raise HeaderError(
                    f"[header] {slot}[{index}] refers to target {ref!r}, and the header "
                    f"declares {len(targets)} target(s), indexed from 0."
                )
    return list(raw)


#: Arrangements that need a centre and a radius, and those that need endpoints.
_ARRANGE_REQUIRES = {
    "disc": ("at", "radius"),
    "pack": ("at", "radius"),
    "line": ("from", "to"),
}


def _validate_score(score: Any, motif: str, catalogue: dict) -> None:
    """Check a Life score before it renders.

    Every failure here produces an empty or unreadable banner that still builds,
    which is the class of defect this whole subsystem exists to stop. A misspelled
    object is silently skipped by the placer; a `disc` with no radius collapses to
    a point; a population on a motif that does not run the rule is ignored
    entirely.
    """
    if motif != "lattice":
        raise HeaderError(
            f"[header] field.score needs motif `lattice`, not '{motif}'. A score is a "
            f"set of Conway's Life objects and only the lattice runs the rule.\n"
            f"  Fix: set field.motif to lattice, or drop the score."
        )
    if not isinstance(score, dict):
        raise HeaderError(
            "[header] field.score must be a mapping with a `population` list. "
            "Fix: see references/component.md for the shape."
        )

    population = score.get("population") or []
    if not population:
        raise HeaderError(
            "[header] field.score has no population, so the field would be empty. "
            "Fix: add at least one entry, or drop the score to get the brand field."
        )

    objects = catalogue["objects"]
    behaviours = catalogue["behaviours"]
    arrangements = catalogue["arrangements"]

    for index, entry in enumerate(population):
        if not isinstance(entry, dict):
            raise HeaderError(f"[header] field.score.population[{index}] must be a mapping.")

        name = str(entry.get("object", ""))
        if name not in objects:
            listing = "\n".join(
                f"    {obj:<10} {behaviours.get(meta['behaviour'], meta['behaviour'])}"
                for obj, meta in sorted(objects.items(), key=lambda kv: kv[1]["behaviour"])
            )
            raise HeaderError(
                f"[header] field.score.population[{index}]: unknown Life object "
                f"'{name}'. Available:\n{listing}\n"
                f"  Fix: pick the object whose BEHAVIOUR matches what the article "
                f"says. A picture-shaped seed does not survive the rule."
            )

        arrange = entry.get("arrange")
        if arrange is not None and arrange not in arrangements:
            raise HeaderError(
                f"[header] field.score.population[{index}]: unknown arrangement "
                f"'{arrange}'; available: {', '.join(sorted(arrangements))}. "
                f"Fix: pick one, or drop `arrange` and give an explicit `at`."
            )
        for key in _ARRANGE_REQUIRES.get(str(arrange), ()):
            if entry.get(key) is None:
                raise HeaderError(
                    f"[header] field.score.population[{index}]: `arrange: {arrange}` "
                    f"needs `{key}` and it is missing, so the objects would collapse "
                    f"onto one point.\n"
                    f"  Fix: add {key}: "
                    f"{'[x, y] as fractions of the field' if key != 'radius' else 'a fraction of the shorter side'}."
                )

        if entry.get("at") is None and arrange is None:
            raise HeaderError(
                f"[header] field.score.population[{index}]: give either `at` or "
                f"`arrange`. Fix: `at: [0.5, 0.5]` for one object, or "
                f"`arrange: scatter` with a `count`."
            )


def _seed_from_file(seed_raw: dict, motif: str) -> tuple[int, dict]:
    """Seed the field from real article data.

    This is the case where the header becomes a visual manifestation of the piece
    rather than a brand pattern. Kept as the exception: a header that demands
    reading has stopped being a header.
    """
    path = Path(str(seed_raw["from"]))
    if not path.exists():
        raise HeaderError(
            f"[header] seed file not found: {path}. "
            f"Fix: correct header.field.seed.from, or use `brand`."
        )
    data = json.loads(path.read_text(encoding="utf-8"))
    kind = str(seed_raw.get("as", "graph"))
    seed = hash_text(json.dumps(data, sort_keys=True))
    if kind == "graph":
        if motif != "constellation":
            raise HeaderError(
                f"[header] seed `as: graph` needs motif `constellation`, not '{motif}'. "
                f"Fix: change the motif, or declare the seed's real shape."
            )
        return seed, {"nodes": data.get("nodes") or [], "edges": data.get("edges") or []}
    if kind == "field":
        if motif != "lattice":
            raise HeaderError(
                f"[header] seed `as: field` needs motif `lattice`, not '{motif}'. "
                f"Fix: change the motif, or declare the seed's real shape."
            )
        return seed, {"cells": data.get("cells") or [], "grid": data.get("grid")}
    raise HeaderError(
        f"[header] unknown seed shape '{kind}'; known: graph, field. "
        f"Fix: say what shape the data is, so the motif can be checked against it."
    )


# ------------------------------------------------------------------- rendering

_STYLE = """
*{box-sizing:border-box}
/* The header fills whatever it is put in. A fixed min-height meant that an
   embed of any other shape got the banner plus a band of empty ground beneath
   it, almost as tall as the banner itself, and the capture viewport is set
   explicitly anyway so the shipped rasters are unaffected. */
html,body{margin:0;padding:0;height:100%%}
body{background:%(page)s}
.hdr{position:relative;isolation:isolate;overflow:hidden;
  width:100%%;height:100%%;min-height:%(height)dpx;display:flex;align-items:flex-end;
  background:%(fallback)s;
  font-family:"Open Sans",Lato,"Noto Sans",Helvetica,Arial,sans-serif;}
@supports (height: 1cqh) { .hdr{min-height:0} }
.hdr canvas{position:absolute;inset:0;width:100%%;height:100%%;display:block}
.hdr__ground{z-index:0}
.hdr__field{z-index:1}
.hdr__scrim{position:absolute;inset:0;z-index:2;pointer-events:none;background:%(scrim)s}
.hdr__inner{position:relative;z-index:3;width:min(1100px,calc(100%% - 5rem));
  margin-inline:auto;padding-block:clamp(3rem,8vw,5rem);color:#fff;
  will-change:transform}
.hdr__eyebrow{font-size:.72rem;letter-spacing:.2em;text-transform:uppercase;
  color:rgba(255,255,255,.78);margin:0 0 1.2rem}
.hdr__title{font-size:clamp(2rem,1rem + 4.4vw,3.8rem);font-weight:800;
  letter-spacing:-.03em;line-height:1.02;margin:0;text-wrap:balance;
  text-shadow:0 2px 30px rgba(10,5,30,.35)}
/* Parallax is driven per frame by the smoother in header.js rather than by a CSS
   transition; a transition on top of that adds a second lag and reintroduces the
   snap it replaced. Under reduced motion the script never writes a transform. */
"""

_TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
__STYLE__
</style>
</head>
<body>
<header class="hdr" data-header data-artifact="header" data-artifact-reduce
        role="img" aria-label="__ALT__">
  <canvas class="hdr__ground" data-ground aria-hidden="true"></canvas>
  <canvas class="hdr__field" data-field aria-hidden="true"></canvas>
  <div class="hdr__scrim" aria-hidden="true"></div>
  <div class="hdr__inner" data-inner>__INNER__</div>
</header>
<script type="application/json" id="header-spec">__SPEC__</script>
<script>
__BUNDLE__
</script>
</body>
</html>
"""


def render_header(header: Header) -> str:
    """Return the self-contained live header page."""
    height = header.size[1]
    scrim = (theme.WEB.get("scrim") or {}).get(
        "css", "linear-gradient(180deg, rgba(8,6,24,.42) 0%, rgba(8,6,24,0) 42%, rgba(8,6,24,.55) 100%)"
    )
    if header.scrim == "none":
        scrim = "none"
    elif header.scrim == "strong":
        scrim = "linear-gradient(180deg, rgba(8,6,24,.58) 0%, rgba(8,6,24,.18) 42%, rgba(8,6,24,.72) 100%)"

    style = _STYLE % {
        "page": theme.TOKENS.get("surface.page", "#FFFFFF"),
        "height": height,
        "fallback": f"linear-gradient(135deg, {header.gradient['a']}, {header.gradient['b']})",
        "scrim": scrim,
    }
    inner = ""
    if header.title == "overlay":
        eyebrow = (
            f'<p class="hdr__eyebrow">{_escape(header.eyebrow)}</p>' if header.eyebrow else ""
        )
        inner = f'{eyebrow}<h1 class="hdr__title">{_escape(header.headline)}</h1>'
    require_kit()
    if not HEADER_BUNDLE.exists():
        raise HeaderError(
            f"[header] the header bundle is missing ({HEADER_BUNDLE}). "
            f"Fix: cd {WEB_ROOT} && node kit/build.mjs"
        )
    return (
        _TEMPLATE.replace("__STYLE__", style)
        .replace("__INNER__", inner)
        .replace("__ALT__", _escape(text_alternative(header)))
        .replace("__TITLE__", _escape(header.headline))
        .replace("__SPEC__", json.dumps(header.payload(), ensure_ascii=False).replace("</", "<\\/"))
        .replace("__BUNDLE__", HEADER_BUNDLE.read_text(encoding="utf-8"))
    )


def text_alternative(header: Header) -> str:
    if header.alt:
        return header.alt
    motif = header.field.get("motif")
    text = (
        f"Header for '{header.headline}'. A generative banner: a {motif} field "
        f"over a two-colour gradient in the {header.gradient['name']} pair. "
        f"The banner is decorative and carries no information the article does not state."
    )
    # `means` is the one place a score says, in words, what it is a picture of.
    # It never renders, so this is where it has to land or it is lost.
    meanings = [
        str(entry["means"]).strip()
        for entry in ((header.field.get("score") or {}).get("population") or [])
        if isinstance(entry, dict) and entry.get("means")
    ]
    if meanings:
        text += " Read loosely, it holds " + _join(meanings) + "."
    return text


def _join(items: list[str]) -> str:
    if len(items) == 1:
        return items[0]
    return ", ".join(items[:-1]) + ", and " + items[-1]


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


# ------------------------------------------------------------------- contrast


#: A working ground is strongly saturated: the gradient pairs are all vivid. The
#: SwiftShader failure mode is a transparent canvas, which composites to the
#: scrim over white and reads as near-neutral grey. Saturation separates the two
#: cleanly, where checking that the GL context exists does not: the context is
#: created successfully and simply renders nothing.
MIN_GROUND_SATURATION = 0.15

#: How many times to re-launch the browser before giving up. The failure is
#: transient, roughly one launch in four in this container.
CAPTURE_ATTEMPTS = 3


def mean_saturation(image: Image.Image) -> float:
    """Mean HSV saturation, sampled. A blank ground scores near zero."""
    small = image.convert("RGB").resize((120, 75), Image.LANCZOS).convert("HSV")
    values = small.tobytes()[1::3]
    return sum(values) / (len(values) * 255.0)


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    def channel(value: int) -> float:
        c = value / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(a: tuple[int, int, int], b: tuple[int, int, int]) -> float:
    la, lb = _relative_luminance(a), _relative_luminance(b)
    lighter, darker = max(la, lb), min(la, lb)
    return (lighter + 0.05) / (darker + 0.05)


def headline_contrast(image: Image.Image, box: tuple[int, int, int, int]) -> tuple[float, tuple[int, int, int]]:
    """Worst-case contrast of white headline text over the ground it sits on.

    The brightest pixel in the headline's band is used rather than the mean: the
    headline fails where the ground is lightest, and an average hides exactly that
    spot.
    """
    region = image.crop(box).convert("RGB")
    small = region.resize((min(region.width, 160), min(region.height, 60)), Image.LANCZOS)
    raw = small.tobytes()
    pixels = [tuple(raw[i : i + 3]) for i in range(0, len(raw), 3)]
    brightest = max(pixels, key=_relative_luminance)
    return contrast_ratio((255, 255, 255), brightest), brightest


__all__ = [
    "HeaderBuild",
    "build_header",
    "CONTRAST_FLOOR",
    "CONTRAST_LARGE_TEXT_FLOOR",
    "DEFAULT_SIZE",
    "Header",
    "HeaderError",
    "KNOWN_REACTIONS",
    "contrast_ratio",
    "hash_text",
    "headline_contrast",
    "load_header",
    "render_header",
    "text_alternative",
]


# --------------------------------------------------------------------- capture


@dataclass
class HeaderBuild:
    """What a built header leaves on disk, plus the check that gates it."""

    html: Path
    poster: Path
    text: Path
    #: Measured only when the banner carries a title.
    contrast: float | None = None
    worst_pixel: tuple[int, int, int] | None = None
    problems: list[str] = field(default_factory=list)


def build_header(header: Header, out_dir: Path) -> HeaderBuild:
    """Render, capture, and check a header. Raises when it cannot be made legible."""
    require_kit()
    out_dir.mkdir(parents=True, exist_ok=True)
    # The directory is owned by this step; files a previous spec produced would
    # otherwise ship beside the new ones.
    for stale in out_dir.iterdir():
        if stale.is_file():
            stale.unlink()
    html_path = out_dir / "header.html"
    html_path.write_text(render_header(header), encoding="utf-8")

    for attempt in range(1, CAPTURE_ATTEMPTS + 1):
        try:
            return _capture_and_check(
                header, out_dir, html_path, final=attempt == CAPTURE_ATTEMPTS
            )
        except _BlankGround:
            continue
    raise HeaderError(  # pragma: no cover - only reached if every attempt is blank
        "[header] the WebGL ground rendered blank on every attempt."
    )


class _BlankGround(RuntimeError):
    """Transient: the ground rendered nothing. Retried rather than reported."""


#: Above this fraction of a score going unplaced, the banner is not the
#: composition that was written. Some loss is normal: placement rejects overlaps
#: so objects do not annihilate each other, and a scatter into a busy region will
#: drop one or two.
MAX_SKIPPED_FRACTION = 0.25

#: Below this many live cells the field reads as empty, whatever the score said.
MIN_LIVE_CELLS = 40


def _check_placement(field_report: Any) -> None:
    """Fail a score that did not land, instead of shipping the banner it produced.

    A disc whose radius is too small for its population, or a region already full,
    loses most of its objects and still renders. The result looks deliberate and
    is not, which is the exact failure a reviewer cannot catch by looking.
    """
    if not isinstance(field_report, dict):
        return  # motifs other than a scored lattice report nothing

    placed = int(field_report.get("placed") or 0)
    skipped = list(field_report.get("skipped") or [])
    grid = field_report.get("grid") or {}
    total = placed + len(skipped)

    if skipped and total and len(skipped) / total > MAX_SKIPPED_FRACTION:
        reasons: dict[str, int] = {}
        for item in skipped:
            key = f"{item.get('object')} ({item.get('arrange')}): {item.get('reason')}"
            reasons[key] = reasons.get(key, 0) + 1
        listing = "\n".join(f"    {count} x {key}" for key, count in sorted(reasons.items()))
        raise HeaderError(
            f"[header] {len(skipped)} of {total} objects in field.score could not be "
            f"placed ({len(skipped) / total:.0%}, budget {MAX_SKIPPED_FRACTION:.0%}) "
            f"on a {grid.get('cols')}x{grid.get('rows')} grid:\n{listing}\n"
            f"  Placement rejects overlaps on purpose: two Life objects within a "
            f"cell or two annihilate each other in the first few generations.\n"
            f"  Fix: raise `radius` (it is a fraction of the shorter side, so "
            f"0.4 is {0.4 * min(grid.get('cols', 1), grid.get('rows', 1)):.0f} cells "
            f"here), lower `count`, or shrink `cell` to get a finer grid."
        )

    alive = field_report.get("alive")
    if alive is not None and alive < MIN_LIVE_CELLS:
        raise HeaderError(
            f"[header] the field holds {alive} live cells at the opening frame, "
            f"below {MIN_LIVE_CELLS}; the banner would read as empty.\n"
            f"  Conway's Life erases anything that is not a still life, an "
            f"oscillator, or a spaceship, so a long `warmup` over a score of "
            f"unstable objects leaves nothing.\n"
            f"  Fix: lower `warmup`, or add objects whose behaviour persists "
            f"(a gun keeps producing; still lifes never decay)."
        )


def _capture_and_check(header: Header, out_dir: Path, html_path: Path, *, final: bool) -> HeaderBuild:
    with tempfile.TemporaryDirectory(prefix="artifact-header-") as tmp:
        shots = Path(tmp) / "frames"
        result = subprocess.run(
            [
                "node", "scripts/header.mjs",
                "--in", str(html_path.resolve()),
                "--outdir", str(shots.resolve()),
                "--width", str(header.size[0]),
                "--height", str(header.size[1]),
            ],
            cwd=WEB_ROOT, capture_output=True, text=True, timeout=300,
        )
        try:
            report = json.loads(result.stdout or "{}")
        except json.JSONDecodeError:
            raise HeaderError(
                f"[header] capture produced no readable report.\n"
                f"  stderr: {result.stderr.strip()[:400]}\n"
                f"  Fix: run scripts/header.mjs directly from {WEB_ROOT} and read the error."
            ) from None

        if not report.get("ok"):
            problems = "\n".join(f"    {p}" for p in report.get("problems", []))
            raise HeaderError(f"[header] capture failed:\n{problems}")

        _check_placement(report.get("field"))

        frames = {f["name"]: Path(f["file"]) for f in report.get("frames", [])}
        if "opening" not in frames:
            raise HeaderError(
                f"[header] the 'opening' frame was not captured; got "
                f"{', '.join(sorted(frames)) or 'none'}. "
                f"Fix: check the FRAMES table in web/kit/header/header.js."
            )

        # The opening frame is the poster, the reduced-motion frame, and the
        # first frame the live header draws, so a reader who sees the still and
        # then the live banner sees one composition.
        poster = out_dir / "poster.png"
        opening = Image.open(frames["opening"]).convert("RGB")
        opening.save(poster, optimize=True)
        opening.save(out_dir / "poster.webp", quality=88, method=6)

        # Measured on a text-free frame: the headline is white, so including its
        # glyphs would always report 1:1. A blank ground composites to the scrim
        # over white, which is a valid image nobody would ship on purpose.
        ground_image = Image.open(frames.get("opening-untitled", frames["opening"])).convert("RGB")
        saturation = mean_saturation(ground_image)
        if saturation < MIN_GROUND_SATURATION:
            if not final:
                raise _BlankGround()
            raise HeaderError(
                f"[header] the ground rendered blank: mean saturation {saturation:.3f}, "
                f"floor {MIN_GROUND_SATURATION}. The WebGL context came up but drew "
                f"nothing, so the banner is the scrim over white.\n"
                f"  Fix: re-run the build; this is transient. If it persists, check that "
                f"Chromium can reach a GL backend."
            )

        ratio = worst = None
        box = report.get("headline") or {}
        if header.title == "overlay" and box:
            # Padded outward: the failure is usually just off the glyphs, where a
            # bright band of the gradient rises behind the descenders.
            crop = (
                max(0, box.get("x", 0) - 8),
                max(0, box.get("y", 0) - 8),
                min(ground_image.width, box.get("x", 0) + box.get("w", 0) + 8),
                min(ground_image.height, box.get("y", 0) + box.get("h", 0) + 8),
            )
            ratio, worst = headline_contrast(ground_image, crop)

    text_path = out_dir / "text-alternative.txt"
    text_path.write_text(text_alternative(header) + "\n", encoding="utf-8")

    problems: list[str] = []
    if ratio is not None and ratio < CONTRAST_LARGE_TEXT_FLOOR:
        problems.append(
            f"[contrast] the headline reads at {ratio:.2f}:1 against the ground it was "
            f"rendered over (worst pixel rgb{worst}); large text needs "
            f"{CONTRAST_LARGE_TEXT_FLOOR:.1f}:1 and this build aims for "
            f"{CONTRAST_FLOOR:.1f}:1.\n"
            f"  Fix: set scrim: strong, switch to a darker gradient pair "
            f"(currently '{header.gradient['name']}'), or shorten the headline so it "
            f"clears the bright band."
        )

    build = HeaderBuild(
        html=html_path,
        poster=poster,
        text=text_path,
        contrast=ratio,
        worst_pixel=worst,
        problems=problems,
    )
    if problems:
        raise HeaderError("\n".join(problems))
    return build
