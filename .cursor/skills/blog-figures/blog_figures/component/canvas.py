"""Module-backed canvas figures.

The declarative kit is right for a figure whose claim is a parameter the reader
sets: params, a model, marks, a panel. It is wrong for a figure whose claim is a
*form*. A surface, a field, a flow rendered as flat SVG marks with a slider
beside it reads as a PDF figure with a control accidentally attached, and that is
worse than either a good still or a good looping animation.

So a component may hand rendering to a project module instead. It gets a canvas,
the brand tokens, its data, and the same pointer follower the header uses; it
returns named frames and a readout, which is what the reduction pipeline needs.
The module is bundled with esbuild and inlined, so the figure still reaches the
network for nothing.

This is the escape hatch `references/component.md` has always documented. It was
validated and never implemented, so a spec that used it failed in the browser
with `factory is not a function`.
"""

from __future__ import annotations

from ..errors import ArtifactError

import json
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from .. import theme
from .catalogue import WEB_ROOT, require_kit

CANVAS_BUNDLE = WEB_ROOT / "kit" / "dist" / "canvas.bundle.js"

#: Tokens handed to every module. A module resolves colours through `ctx.token`
#: and never writes a hex value, the same rule the declarative marks follow.
EXPOSED_TOKENS = (
    "accent.primary",
    "accent.secondary",
    "accent.support",
    "text.primary",
    "text.secondary",
    "text.accent",
    "text.accent.secondary",
    "text.accent.support",
    "line.rule",
    "surface.card",
    "surface.muted",
    "surface.page",
)


class CanvasError(ArtifactError, RuntimeError):
    """A canvas figure cannot be built as specified."""


def module_dir(project_root: Path) -> Path:
    return project_root / "components"


def discover(project_root: Path) -> dict[str, Path]:
    """Project-local figure modules, by name. Mirrors the `templates/*.py` rule."""
    folder = module_dir(project_root)
    if not folder.is_dir():
        return {}
    return {
        path.stem: path
        for path in sorted(folder.glob("*.js"))
        if not path.name.startswith("_")
    }


def bundle_module(name: str, source: Path) -> str:
    """Bundle one module to inlinable JS. Raises with the module's own error."""
    require_kit()
    with tempfile.TemporaryDirectory(prefix="artifact-module-") as tmp:
        out = Path(tmp) / f"{name}.js"
        result = subprocess.run(
            [
                "node", "kit/build-module.mjs",
                "--in", str(source.resolve()),
                "--name", name,
                "--out", str(out),
            ],
            cwd=WEB_ROOT, capture_output=True, text=True, timeout=120,
        )
        try:
            report = json.loads(result.stdout or "{}")
        except json.JSONDecodeError:
            raise CanvasError(
                f"[canvas] bundling '{name}' produced no readable report.\n"
                f"  stderr: {result.stderr.strip()[:400]}\n"
                f"  Fix: run kit/build-module.mjs directly from {WEB_ROOT}."
            ) from None
        if not report.get("ok"):
            raise CanvasError(
                f"[canvas] {source.name} could not be bundled: {report.get('error')}"
            )
        return out.read_text(encoding="utf-8")


def load_data(project_root: Path, reference: Any) -> Any:
    """Resolve `content.data`: inline, or `{from: <path>}` relative to the project."""
    if not isinstance(reference, dict) or "from" not in reference:
        return reference
    path = project_root / str(reference["from"])
    if not path.exists():
        raise CanvasError(
            f"[canvas] data file not found: {path}. "
            f"Fix: correct content.data.from, or inline the data."
        )
    return json.loads(path.read_text(encoding="utf-8"))


_STYLE = """
*{box-sizing:border-box}
html,body{margin:0;padding:0}
body{background:transparent;color:%(text)s;
  font-family:"Open Sans",Lato,"Noto Sans",Helvetica,Arial,sans-serif}
.fig{padding:0;max-width:1200px;margin:0 auto}
/* One card: stage on top, the frame buttons and hint in a strip below. The
   page owns the caption and the figure number, so the card carries neither. */
.fig__card{border-radius:14px;overflow:hidden;border:1px solid %(rule)s;
  background:%(card)s}
.fig__strip{padding:12px 18px 14px}
.fig__stage{position:relative;width:100%%;aspect-ratio:%(ratio)s;
  /* One flat surface, not the hero gradient. A ground that sweeps corner to
     corner puts identical elements on different colours, and its two endpoints
     are the same two hues the accents encode with, so each accent vanished at
     one end of its own figure. The lattice stays; the sweep does not. */
  background-image:url("%(lattice)s");
  background-color:%(page)s;
  background-color:%(muted)s;overflow:hidden;touch-action:pan-y}
.fig__frames{display:flex;flex-wrap:wrap;gap:.45rem}
.fig__frames button{font:inherit;font-size:.82rem;font-weight:700;cursor:pointer;
  padding:.35em .85em;border-radius:999px;border:1px solid %(rule)s;
  background:%(card)s;color:%(text)s}
.fig__frames button[aria-pressed="true"]{background:%(selected_bg)s;color:%(selected_text)s;
  border-color:%(selected_bg)s}
.fig__frames button:focus-visible{outline:3px solid %(accent2)s;outline-offset:2px}
.fig__hint{font-size:.82rem;color:%(muted_text)s;margin:.7rem 0 0}
.fig__frames:empty{display:none}
.fig__frames:empty + .fig__hint{margin:0}
.visually-hidden{position:absolute;width:1px;height:1px;overflow:hidden;
  clip:rect(0 0 0 0);white-space:nowrap}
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
<main class="fig" data-canvas-figure>
  <h1 class="visually-hidden">__TITLE__</h1>
  <div class="fig__card">
    <div class="fig__stage" data-stage data-artifact-reduce></div>
    <div class="fig__strip">
__FRAMES__
      __HINT__
    </div>
  </div>
  <p class="visually-hidden" data-live aria-live="polite"></p>
  <p class="visually-hidden">__ALT__</p>
</main>
<script type="application/json" id="figure-spec">__SPEC__</script>
<script>
__MODULE__
</script>
<script>
__HOST__
</script>
</body>
</html>
"""


def render_canvas_figure(artifact, alt: str, project_root: Path) -> str:
    """Emit a self-contained canvas figure. Raises CanvasError with a fix."""
    require_kit()
    content = artifact.content or {}
    render = content.get("render") or {}
    name = str(render.get("module") or "").strip()
    if not name:
        raise CanvasError(
            "[canvas] content.render.module is required for a canvas figure. "
            "Fix: name a module in <project>/components/."
        )

    available = discover(project_root)
    if name not in available:
        listing = ", ".join(sorted(available)) or "none"
        raise CanvasError(
            f"[canvas] no module '{name}' in {module_dir(project_root)}; found: {listing}. "
            f"Fix: add {name}.js there, or correct content.render.module."
        )

    if not CANVAS_BUNDLE.exists():
        raise CanvasError(
            f"[canvas] the canvas host bundle is missing ({CANVAS_BUNDLE}). "
            f"Fix: cd {WEB_ROOT} && node kit/build.mjs"
        )

    stage = content.get("stage") or {}
    width = int(stage.get("width", 900))
    height = int(stage.get("height", 520))

    spec = {
        "module": name,
        "tokens": {token: theme.TOKENS.get(token, "#000000") for token in EXPOSED_TOKENS},
        "data": load_data(project_root, content.get("data")),
        "summary": alt,
    }

    hint = content.get("hint")
    hint_html = f'<p class="fig__hint">{_escape(str(hint))}</p>' if hint else ""

    if theme.ground_enabled():
        ga, gb = theme.ground_colours()
        lattice = theme.lattice_data_uri(theme.lattice_cell(width, height))
    else:
        ga = gb = theme.TOKENS.get("surface.page", "#FFFFFF")
        lattice = "none"
    style = _STYLE % {
        "page": theme.TOKENS.get("surface.page", "#FFFFFF"),
        "text": theme.TOKENS.get("text.primary", "#222222"),
        "muted_text": theme.TOKENS.get("text.secondary", "#666666"),
        "muted": theme.TOKENS.get("surface.muted", "#F5F5F5"),
        "card": theme.TOKENS.get("surface.card", "#FFFFFF"),
        "rule": theme.TOKENS.get("line.rule", "#DDDDDD"),
        "accent": theme.TOKENS.get("accent.primary", "#EB088A"),
        "accent2": theme.TOKENS.get("accent.secondary", "#313CFF"),
        "accentText": theme.text_safe("accent.primary"),
        "ratio": f"{width} / {height}",
        "ga": ga,
        "gb": gb,
        "page": theme.TOKENS.get("surface.page", "#0B0920"),
        "lattice": lattice,
        "selected_bg": theme.TOKENS.get("surface.selected", theme.TOKENS.get("text.accent", "#EB088A")),
        "selected_text": theme.readable_on(
            theme.TOKENS.get("surface.selected", theme.TOKENS.get("text.accent", "#EB088A")),
            theme.TOKENS.get("text.inverse"),
        ),
    }

    # A figure that cycles on its own offers no frame buttons. Selecting a frame
    # calls `pin(frame.t)`, which sets the phase clock to a new value in one
    # step, and a surface part-way through a cross-fade snaps rather than
    # arrives: the click visibly tears the transition it was meant to control.
    # Where the cycle is the whole reading, the buttons were a second way to
    # drive one behaviour and the two disagreed. The still carries every frame
    # as its own panel, so the states stay reachable without the canvas.
    cycles = bool(content.get("cycle"))
    frames_html = (
        ""
        if cycles
        else '  <div class="fig__frames" data-frames role="group" aria-label="Views"></div>'
    )

    return (
        _TEMPLATE.replace("__STYLE__", style)
        .replace("__FRAMES__", frames_html)
        .replace("__TITLE__", _escape(str(content.get("title") or artifact.question or artifact.id)))
        .replace("__HINT__", hint_html)
        .replace("__ALT__", _escape(alt))
        .replace("__SPEC__", json.dumps(spec, ensure_ascii=False).replace("</", "<\\/"))
        .replace("__MODULE__", bundle_module(name, available[name]))
        .replace("__HOST__", CANVAS_BUNDLE.read_text(encoding="utf-8"))
    )


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


__all__ = [
    "CANVAS_BUNDLE",
    "CanvasError",
    "EXPOSED_TOKENS",
    "bundle_module",
    "discover",
    "load_data",
    "module_dir",
    "render_canvas_figure",
]
