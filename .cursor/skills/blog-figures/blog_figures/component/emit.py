"""Assemble a component into one self-contained HTML file.

Self-contained means what it says: the kit bundle is inlined, the tokens are
inlined, and nothing is fetched. `capture.mjs` fails the build on any request to
a host, which is the check that keeps that true rather than aspirational, and it
is also what lets the file survive a CMS that blocks external resources.

The chrome here is intentionally close to `scene_component.py`'s, because the two
sit in the same article and a reader should not be able to tell which path built
which figure. Unifying them properly is deferred; what is not deferred is the
capture contract, which both expose identically.
"""

from __future__ import annotations

import json

from ..spec import Artifact
from ..theme import (
    TOKENS,
    _rgba,
    ground_enabled,
    ground_ink,
    ground_overlay_css,
    readable_on,
    text_safe,
)
from .catalogue import kit_source

_STYLE = """
:root{color-scheme:light;}
.ad-component{
  --page:%(surface.page)s; --card:%(surface.card)s; --text:%(text.primary)s;
  --muted:%(text.secondary)s; --rule:%(line.rule)s;
  --accent:%(accent.primary)s; --accent-text:%(accent.text)s; --focus:%(accent.secondary)s;
  --ga:%(ground.a)s; --gb:%(ground.b)s;
  font-family:"Open Sans",Lato,"Noto Sans",Helvetica,Arial,sans-serif;
  background:transparent; color:var(--text);
  max-width:1200px; margin:0 auto; padding:0;
  container-type:inline-size;
}
.ad-component *{box-sizing:border-box;}
/* One card. The stage, the reading, and the controls are a single object on
   the article page, because a figure that arrives as a stack of boxes reads
   as an app, and this is an illustration. */
.ad-card{border-radius:14px;overflow:hidden;background:var(--card);
  border:1px solid var(--rule);}
.ad-stage-cell{position:relative;}
.ad-stage{width:100%%;height:auto;display:block;background:transparent;
  touch-action:none;cursor:grab;position:relative;z-index:3;}
.ad-stage:active{cursor:grabbing;}
.ad-stage:focus-visible{outline:3px solid var(--focus);outline-offset:-3px;}
__GROUND_RULES__
.ad-strip{display:flex;flex-wrap:wrap;align-items:baseline;gap:.35rem 1.5rem;
  padding:12px 18px 13px;position:relative;z-index:4;}
.ad-lead{font-size:1.02rem;font-weight:700;line-height:1.3;color:var(--accent-text);
  margin:0;flex:1 1 14em;}
.ad-metric{display:flex;align-items:baseline;gap:.55rem;}
.ad-k{font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);}
.ad-v{font-size:.95rem;font-weight:700;font-variant-numeric:tabular-nums;}
.ad-controls{display:flex;flex-wrap:wrap;gap:.6rem 1.4rem;padding:0 18px 14px;}
.ad-control{display:flex;flex-direction:column;gap:.3rem;flex:1 1 220px;}
.ad-control label{font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;color:var(--muted);}
.ad-control input[type=range]{width:100%%;accent-color:var(--accent);background:transparent;height:20px;}
.ad-control input[type=range]:focus-visible{outline:3px solid var(--focus);outline-offset:3px;}
/* The hint floats on the stage until the first touch, then settles into a quiet
   line under the card: scaffolding comes off the stage once the reader is
   inside, but the instruction stays reachable. The settled line sits outside the
   reduction box, so the static still never shows it. */
.ad-cue{position:absolute;left:50%%;bottom:12px;transform:translateX(-50%%);
  z-index:5;background:rgba(8,6,24,.62);color:#FFFFFF;font-size:.8rem;
  line-height:1.35;padding:.45em 1.1em;border-radius:14px;pointer-events:none;
  max-width:min(46em,86%%);text-align:center;transition:opacity .5s;}
.ad-cue[data-hidden]{opacity:0;}
.ad-cue[data-settled]{position:static;transform:none;background:none;
  max-width:none;text-align:left;border-radius:0;color:var(--muted);
  font-size:.78rem;padding:0 18px 14px;}
.ad-handle{cursor:grab;}
.ad-sr{position:absolute;width:1px;height:1px;overflow:hidden;
  clip:rect(0 0 0 0);white-space:nowrap;}
@media (prefers-reduced-motion: reduce){.ad-component *{transition:none !important;}}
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
<main class="ad-component" data-artifact-spec><h1 class="ad-sr">__TITLE__</h1></main>
<script type="application/json" id="artifact-spec">__SPEC__</script>
<script>
__KIT__
</script>
</body>
</html>
"""


def _tokens() -> dict[str, str]:
    """Only the tokens the component stylesheet and marks actually resolve."""
    return dict(TOKENS)


def _style_tokens() -> dict[str, str]:
    """Style tokens with ground fallbacks, so `%%`-formatting never misses a key."""
    tokens = dict(TOKENS)
    tokens.setdefault("ground.a", TOKENS.get("surface.page", "#FFFFFF"))
    tokens.setdefault("ground.b", TOKENS.get("surface.page", "#FFFFFF"))
    # The lead reading is text on the card, so it takes the text-safe accent:
    # the fill accent is 3.7:1 on a light card.
    card = TOKENS.get("surface.card", "#FFFFFF")
    tokens["accent.text"] = readable_on(card, text_safe("accent.primary"))
    return tokens


def _ground_rules(stage: dict) -> str:
    """Lattice + scrim overlays for the stage cell, or nothing off the ground."""
    if not ground_enabled():
        return ""
    width = int(stage.get("width", 640))
    height = int(stage.get("height", 360))
    return (
        ".ad-card{background:linear-gradient(135deg,var(--ga),var(--gb));border:0;}"
        + ground_overlay_css(".ad-stage-cell", width, height)
        + f".ad-strip{{background:{_rgba(ground_ink(), 0.5)};}}"
    )


def build_payload(artifact: Artifact, alt: str) -> dict:
    content = artifact.content or {}
    return {
        "id": artifact.id,
        "title": str(content.get("title") or artifact.question or artifact.id),
        "question": artifact.question or "",
        "stage": content.get("stage") or {"width": 640, "height": 360},
        "stage_label": content.get("stage_label"),
        "params": content.get("params") or [],
        # Piecewise maps from a parameter to a derived quantity. Without this
        # line the spec validates and the figure then fails in the browser with
        # "not a parameter or a model output", because the names exist only in
        # the YAML the reader never runs.
        "derived": content.get("derived") or [],
        "model": content.get("model") or {},
        "readout": content.get("readout") or [],
        "draw": content.get("draw") or [],
        "samples": content.get("samples") or [],
        "hint": content.get("hint"),
        "alt": alt,
        "tokens": _tokens(),
    }


def render_kit_component(artifact: Artifact, alt: str) -> str:
    payload = build_payload(artifact, alt)
    style = (_STYLE % _style_tokens()).replace(
        "__GROUND_RULES__", _ground_rules(payload["stage"])
    )
    return (
        _TEMPLATE.replace("__STYLE__", style)
        .replace("__TITLE__", _escape(payload["title"]))
                # The spec goes in a JSON script block rather than into JS source, so a
        # caption containing a quote or a backslash cannot break the parser.
        .replace("__SPEC__", json.dumps(payload, ensure_ascii=False).replace("</", "<\\/"))
        .replace("__KIT__", kit_source())
    )


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )
