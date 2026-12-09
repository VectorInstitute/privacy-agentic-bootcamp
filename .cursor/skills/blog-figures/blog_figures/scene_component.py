"""Interactive scenes: the same actors, driven by the reader instead of a clock.

A scene animation answers "watch what happens". An interactive scene answers
"what happens if I pick this?", which is only worth building when the reader
genuinely brings a choice. The test is unchanged: if there is no parameter the
reader supplies, this is a slideshow with extra steps.

The geometry is the scene's own SVG body, so the component cannot drift from the
still or the animation. Each control option becomes a CSS rule keyed off a
`data-` attribute on the root, and the browser tweens between them. No animation
engine, no per-frame JavaScript, no external requests: the script only sets
attributes and text.

Two controls that touch disjoint actors compose, so N settings per control give
N^k reachable combinations from N*k rules rather than N^k of them.
"""

from __future__ import annotations

from html import escape

from . import motion
from .spec import Artifact
from .theme import (
    PALETTE,
    TOKENS,
    ground_colours,
    ground_enabled,
    ground_overlay_css,
    readable_on,
    text_safe,
)

TRANSITION_MS = 420

_SHELL = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
:root{color-scheme:light;--page:__PAGE__;--card:__CARD__;--text:__TEXT__;
--muted:__MUTED__;--rule:__RULE__;--accent:__ACCENT__;
--accent-text:__ACCENT_TEXT__;--focus:__FOCUS__;
--ga:__GROUND_A__;--gb:__GROUND_B__;--selected-bg:__SELECTED_BG__;
--selected-text:__SELECTED_TEXT__;}
*{box-sizing:border-box;}
.artifact{font-family:"Open Sans",Lato,"Noto Sans",Helvetica,Arial,sans-serif;
background:transparent;color:var(--text);max-width:1200px;margin:0 auto;padding:0;}
/* One card: the stage, the live note, and the controls are a single object on
   the article page. The caption, the number, and any framing text belong to
   the page, so the card carries none of them. */
.card{border-radius:14px;overflow:hidden;background:var(--card);
  border:1px solid var(--rule);}
.card--ground{background:linear-gradient(135deg,var(--ga),var(--gb));border:0;}
.stagewrap{position:relative;}
.stage{width:100%;height:auto;display:block;position:relative;z-index:3;}
__GROUND_EXTRAS__
.actor{transform-box:view-box;transform-origin:0 0;
transition:transform __MS__ms cubic-bezier(.42,0,.58,1),opacity __MS__ms linear;}
.strip{position:relative;z-index:4;padding:12px 18px 14px;}
.card--ground .strip{background:rgba(8,6,24,.5);}
.note{margin:0 0 10px;font-size:1rem;line-height:1.4;}
.note:empty{display:none;}
.controls{display:flex;flex-wrap:wrap;gap:12px 26px;}
.control{flex:0 1 auto;min-width:0;}
.control > .name{font-size:.72rem;letter-spacing:.08em;text-transform:uppercase;
color:var(--muted);margin:0 0 5px;}
.opts{display:flex;flex-wrap:wrap;gap:6px;padding:0;margin:0;list-style:none;}
.opts button{font:inherit;font-size:.9rem;padding:6px 12px;border-radius:999px;
border:1px solid var(--rule);background:transparent;color:var(--text);cursor:pointer;}
.opts button[aria-pressed="true"]{background:var(--selected-bg);border-color:var(--selected-bg);
color:var(--selected-text);font-weight:700;}
.opts button:focus-visible{outline:3px solid var(--focus);outline-offset:2px;}
/* The hint floats on the stage until the first choice, then settles into a quiet
   line under the card. Scaffolding comes off the stage once the reader is
   inside, but an instruction that erases itself cannot be got back. */
.cue{position:absolute;left:50%;top:12px;transform:translateX(-50%);z-index:5;
background:rgba(8,6,24,.62);color:#FFFFFF;font-size:.8rem;line-height:1.35;
padding:.45em 1.1em;border-radius:14px;pointer-events:none;max-width:min(46em,86%);
text-align:center;transition:opacity .5s;}
.cue[data-hidden]{opacity:0;}
.cue[data-settled]{position:static;transform:none;background:none;
max-width:none;text-align:left;border-radius:0;color:var(--muted);
font-size:.78rem;padding:2px 2px 0;}
.visually-hidden{position:absolute;width:1px;height:1px;overflow:hidden;
clip:rect(0 0 0 0);white-space:nowrap;}
@media (prefers-reduced-motion: reduce){.actor{transition:none;}}
__RULES__
</style>
</head>
<body>
<main class="artifact" data-artifact __DEFAULTS__>
  <h1 class="visually-hidden">__TITLE__</h1>
  <div class="card__CARD_GROUND__">
    <div class="stagewrap">__SVG__<div class="cue" aria-hidden="true">__HINT__</div></div>
    <div class="strip">
      <p class="note" id="note" aria-live="polite">__NOTE__</p>
      <div class="controls">__CONTROLS__</div>
    </div>
  </div>
  <p class="visually-hidden">__ALT__</p>
</main>
<script>
(function () {
  var root = document.querySelector("[data-artifact]");
  var notes = __NOTES__;
  var note = document.getElementById("note");
  var cue = document.querySelector(".cue");
  function apply(control, index, label) {
    root.setAttribute("data-" + control, String(index));
    var group = root.querySelector('[data-control="' + control + '"]');
    group.querySelectorAll("button").forEach(function (button, position) {
      button.setAttribute("aria-pressed", position === index ? "true" : "false");
    });
    if (notes[control] && notes[control][index]) note.textContent = notes[control][index];
    if (cue) {
      cue.setAttribute("data-settled", "");
      cue.removeAttribute("aria-hidden");
      var card = root.querySelector(".card");
      if (card) card.appendChild(cue);
      cue = null;
    }
  }
  root.querySelectorAll("[data-control]").forEach(function (group) {
    var control = group.getAttribute("data-control");
    group.querySelectorAll("button").forEach(function (button, index) {
      button.addEventListener("click", function () {
        apply(control, index, button.getAttribute("data-label"));
      });
    });
  });
  window.setArtifactState = function (id) {
    var parts = String(id).split(":");
    var group = root.querySelector('[data-control="' + parts[0] + '"]');
    if (!group) return false;
    var index = Number(parts[1] || 0);
    var button = group.querySelectorAll("button")[index];
    if (!button) return false;
    apply(parts[0], index, button.getAttribute("data-label"));
    return true;
  };
  // The host page sizes the iframe to the reported height, so the embedded
  // figure never scrolls inside itself.
  if (window.parent !== window) {
    var last = 0;
    var send = function () {
      // Body, not documentElement: the latter is floored at the iframe's own
      // viewport, so the embed could grow but never shrink.
      var style = getComputedStyle(document.body);
      var height = Math.ceil(document.body.scrollHeight +
        (parseFloat(style.marginTop) || 0) + (parseFloat(style.marginBottom) || 0));
      if (height !== last) {
        last = height;
        window.parent.postMessage({ type: "artifact:height", height: height }, "*");
      }
    };
    send();
    if (window.ResizeObserver) new ResizeObserver(send).observe(document.body);
    window.addEventListener("load", send);
  }
})();
</script>
</body>
</html>
"""

#: A curved arrow, drawn inline. It says "this turns" without a word of copy.
_ARROW = (
    '<svg width="30" height="22" viewBox="0 0 30 22" aria-hidden="true" fill="none">'
    '<path d="M3 17a12 12 0 0 1 22-5" stroke="__ACCENT__" stroke-width="2.4" '
    'stroke-linecap="round"/><path d="M25 4v8h-8" stroke="__ACCENT__" '
    'stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/></svg>'
)


def _rules(scene: motion.Scene) -> str:
    """One CSS rule per control option. Independent controls compose additively."""
    lines: list[str] = []
    for control in scene.controls:
        for index, assignment in enumerate(control.states):
            selector = f'[data-{control.id}="{index}"]'
            for actor_id, values in assignment.items():
                try:
                    actor = scene.actor(actor_id)
                except motion.SceneError:
                    continue
                if actor.layer == "panel":
                    continue
                state = {key: float(getattr(actor, key)) for key in motion.ANIMATABLE}
                state.update({k: float(v) for k, v in values.items()})
                body = (
                    f"transform:{motion._transform(state)};"
                    f"opacity:{motion._num(state['opacity'])};"
                )
                lines.append(f"{selector} #a-{actor_id}{{{body}}}")
                counter = f"{selector} #a-{actor_id}-up"
                if actor.props.get("upright"):
                    offset_x = float(actor.props.get("offset_x", 0))
                    lines.append(
                        f"{counter}{{transform:translate({motion._num(offset_x)}px,0px) "
                        f"rotate({motion._num(-state['rotate'])}deg);}}"
                    )

    # Rules that depend on two settings at once. Naming both controls makes the
    # selector more specific than either per-control rule, so it wins the cascade
    # wherever it applies and changes nothing anywhere else. Only opacity is set
    # here: position stays the per-control states' single description.
    for rule in scene.pair_rules:
        selector = "".join(f'[data-{cid}="{index}"]' for cid, index in rule.when.items())
        for actor_id, values in rule.set.items():
            if "opacity" not in values:
                continue
            try:
                scene.actor(actor_id)
            except motion.SceneError:
                continue
            lines.append(
                f"{selector} #a-{actor_id}"
                f"{{opacity:{motion._num(float(values['opacity']))};}}"
            )
    return "\n".join(lines)


def _controls_markup(scene: motion.Scene) -> str:
    blocks: list[str] = []
    for control in scene.controls:
        options = "".join(
            f'<li><button type="button" data-label="{escape(name)}" '
            f'aria-pressed="{"true" if index == 0 else "false"}">{escape(name)}</button></li>'
            for index, name in enumerate(control.options)
        )
        blocks.append(
            f'<div class="control" data-control="{escape(control.id)}">'
            f'<p class="name">{escape(control.label)}</p>'
            f'<ul class="opts">{options}</ul></div>'
        )
    return "".join(blocks)


def render_scene_component(artifact: Artifact, scene: motion.Scene, alt: str) -> str:
    """A self-contained interactive component driven by the scene's own controls."""
    if not scene.controls:
        raise motion.SceneError(
            f"artifact '{artifact.id}' asks for an interactive scene, but its template "
            "exposes no controls. Interaction needs a parameter the reader supplies"
        )

    body, base_rules = motion.render_svg_body(scene)
    svg = (
        f'<svg class="stage" xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {scene.width} {scene.stage_height}" role="img" '
        f'aria-label="{escape(alt[:300])}">{body}</svg>'
    )
    notes = {
        control.id: [control.note(index) for index in range(len(control.options))]
        for control in scene.controls
    }
    import json

    # A template knows what shape of choice it built; the fallbacks only have the
    # control count to go on.
    hint = next((control.hint for control in scene.controls if control.hint), "") or (
        "Pick a setting on each control. The controls are independent, so any "
        "combination is reachable."
        if len(scene.controls) > 1
        else "Pick a setting to see what it changes."
    )
    accent = TOKENS["accent.primary"]
    ground = ground_enabled()
    if ground:
        ga, gb = ground_colours()
        ground_extras = ground_overlay_css(".stagewrap", scene.width, scene.stage_height)
    else:
        ga = gb = TOKENS["surface.page"]
        ground_extras = ""
    selected_bg = TOKENS["surface.selected"]
    selected_text = readable_on(selected_bg, TOKENS["text.inverse"])
    return (
        # Base state first, control rules after, so a selected option wins.
        _SHELL.replace("__RULES__", base_rules + "\n" + _rules(scene))
        .replace("__CARD_GROUND__", " card--ground" if ground else "")
        .replace("__SVG__", svg)
        .replace("__CONTROLS__", _controls_markup(scene))
        .replace("__DEFAULTS__", " ".join(f'data-{c.id}="0"' for c in scene.controls))
        .replace("__NOTES__", json.dumps(notes, ensure_ascii=False))
        .replace("__NOTE__", escape(scene.controls[0].note(0)))
        .replace("__ARROW__", _ARROW.replace("__ACCENT__", accent))
        .replace("__HINT__", escape(hint))
        .replace("__TITLE__", escape(scene.title or artifact.id))
        .replace("__QUESTION__", escape(artifact.question or ""))
        .replace("__ALT__", escape(alt))
        .replace("__FOOT__", escape(scene.footer))
        .replace("__MS__", str(TRANSITION_MS))
        .replace("__PAGE__", TOKENS["surface.page"])
        .replace("__CARD__", TOKENS["surface.card"])
        .replace("__TEXT__", TOKENS["text.primary"])
        .replace("__MUTED__", TOKENS["text.secondary"])
        .replace("__RULE__", TOKENS["line.rule"])
        .replace("__ACCENT_TEXT__", text_safe("accent.primary"))
        .replace("__ACCENT__", accent)
        .replace("__FOCUS__", PALETTE["blue"])
        .replace("__GROUND_A__", ga)
        .replace("__GROUND_B__", gb)
        .replace("__GROUND_EXTRAS__", ground_extras)
        .replace("__SELECTED_BG__", selected_bg)
        .replace("__SELECTED_TEXT__", selected_text)
    )
