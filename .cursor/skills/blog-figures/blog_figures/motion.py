"""Scene DSL: declarative actors and beats compiled to motion.

A scene is a set of actors placed on a stage plus a list of beats that set actor
state at points in time. The compiler tweens between beats and emits three things
from the one description:

* an animated SVG — the primary asset. CSS keyframes, one playthrough, terminal
  state as the element's resting style so `prefers-reduced-motion` collapses to
  the final frame with no JavaScript.
* raster frames — the animated WebP fallback for surfaces that will not take SVG.
* panels — one still per beat, which is how a continuous animation reduces to a
  static figure without pretending motion was decoration.

Five properties animate: ``x``, ``y``, ``scale``, ``opacity``, ``rotate``. Those
are the properties browsers animate on the compositor and that Pillow can
reproduce, so the SVG and the WebP agree. A colour change is expressed by
cross-fading two actors, never by tweening a fill. ``rotate`` is degrees,
clockwise-positive, around the actor's ``(x, y)``.
"""

from __future__ import annotations

from .errors import ArtifactError

import math
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Iterable, Sequence
from xml.sax.saxutils import escape

from PIL import Image, ImageDraw

from . import theme
from .imaging import (
    draw_on,
    header_ground,
    logical,
    new_image,
    paste,
    measuring_draw,
    text_width,
    wrap,
)
from .theme import (
    LATTICE_COLS,
    LATTICE_ROWS,
    font,
    ground_colours,
    ground_enabled,
    ground_ink,
    ink_for,
    lattice_cell,
    lattice_seed,
    rgb,
    token,
)

ANIMATABLE = ("x", "y", "scale", "opacity", "rotate")

#: A beat is reached, held while the reader reads it, then left. Motion that never
#: rests is motion nobody can read.
DEFAULT_MOVE_SECONDS = 1.1
DEFAULT_DWELL_SECONDS = 1.9
DEFAULT_HOLD_SECONDS = 2.8
DEFAULT_FPS = 8
RASTER_WIDTH = 960
CAPTION_FADE = 0.35

HEADER_HEIGHT = 96
FOOTER_HEIGHT = 48
CAPTION_HEIGHT = 132
READOUT_HEIGHT = 62
PAD = 44

# Panel text is drawn at panel scale but measured against the canvas, because the
# canvas is what the DOCX embeds. Anything below this becomes unreadable in print.
PANEL_MIN_TEXT_PX = 22

SVG_FONT_STACK = "Open Sans, Lato, Noto Sans, Helvetica, Arial, sans-serif"

# (CSS timing function, Python easing) pairs. The Python side approximates the
# CSS curve closely enough that the WebP and the SVG stay in step.
EASINGS: dict[str, tuple[str, Callable[[float], float]]] = {
    "linear": ("linear", lambda p: p),
    "ease-in": ("cubic-bezier(0.42,0,1,1)", lambda p: p * p),
    "ease-out": ("cubic-bezier(0,0,0.58,1)", lambda p: 1.0 - (1.0 - p) ** 2),
    "ease-in-out": ("cubic-bezier(0.42,0,0.58,1)", lambda p: p * p * (3.0 - 2.0 * p)),
    "step": ("steps(1,end)", lambda p: 0.0),
}


class SceneError(ArtifactError):
    """Raised when a scene description cannot be compiled."""


@dataclass
class Actor:
    """One thing on the stage. ``props`` carries everything that does not animate."""

    id: str
    kind: str
    x: float = 0.0
    y: float = 0.0
    scale: float = 1.0
    opacity: float = 1.0
    rotate: float = 0.0
    layer: str = "stage"
    props: dict[str, Any] = field(default_factory=dict)


@dataclass
class Beat:
    """A moment in the timeline: what the reader is told, and where things move to."""

    at: float
    caption: str = ""
    note: str = ""
    label: str = ""
    ease: str = "ease-in-out"
    set: dict[str, dict[str, float]] = field(default_factory=dict)


@dataclass
class Readout:
    """A named value whose reading changes beat to beat.

    Geometry answers "what moved"; a readout answers "what does it now say". Any
    scene whose actors encode a *setting* rather than a quantity should declare
    one, because a reader looking at a small panel can read four words far more
    reliably than they can compare two angles.
    """

    label: str
    values: list[str]
    fill: str = "text.primary"


@dataclass
class Control:
    """One thing the reader can set, and what each setting does to the geometry.

    Controls are what make a scene interactive without inventing a second
    description of it. Each option names the actor properties it sets, exactly as
    a beat does, so the animation, the still, and the component are all built from
    the same actors.

    Controls are independent by construction: two controls that touch disjoint
    actors compose without a combinatorial blow-up, which is what lets a reader
    pick any pair of settings rather than step through a fixed tour of them.
    """

    id: str
    label: str
    options: list[str]
    #: One entry per option: actor id -> {animatable property: value}.
    states: list[dict[str, dict[str, float]]]
    fill: str = "text.primary"
    #: Optional per-option sentence shown beside the control.
    notes: list[str] = field(default_factory=list)
    #: What the reader is being invited to do. A progression, a set of
    #: alternatives, and a pair of independent knobs each want a different
    #: sentence, and only the template knows which of those it built.
    hint: str = ""

    def note(self, index: int) -> str:
        if not self.notes:
            return ""
        return self.notes[min(max(index, 0), len(self.notes) - 1)]


@dataclass
class PairRule:
    """A correction that depends on two controls at once.

    Controls are independent by construction, which is what keeps the state
    space linear instead of combinatorial. Overlapping geometry is the one place
    that breaks down: whether two labels land on top of each other depends on
    both settings, so a rule about it has to name both. Keep this rare, and keep
    it to properties that do not move anything, so the per-control states stay
    the single description of where things are.
    """

    when: dict[str, int]
    set: dict[str, dict[str, float]]


@dataclass
class Staging:
    """What a template or a raw spec compiles to before chrome is attached."""

    actors: list[Actor]
    beats: list[Beat]
    width: int
    stage_height: int
    readout: list[Readout] = field(default_factory=list)
    controls: list[Control] = field(default_factory=list)
    pair_rules: list[PairRule] = field(default_factory=list)


@dataclass
class Scene:
    width: int
    stage_height: int
    actors: list[Actor]
    beats: list[Beat]
    hold: float = DEFAULT_HOLD_SECONDS
    dwell: float = DEFAULT_DWELL_SECONDS
    title: str = ""
    eyebrow: str = ""
    footer: str = ""
    readout: list[Readout] = field(default_factory=list)
    controls: list[Control] = field(default_factory=list)
    pair_rules: list[PairRule] = field(default_factory=list)

    @property
    def duration(self) -> float:
        return (self.beats[-1].at if self.beats else 0.0) + self.hold

    @property
    def header_height(self) -> int:
        # Zero: the article page owns the caption and the figure number, so a
        # baked-in headline rendered the same words twice, once in the image
        # and once directly beneath it. The title survives as the SVG's
        # accessible name.
        return 0

    @property
    def footer_height(self) -> int:
        return FOOTER_HEIGHT if self.footer else 0

    @property
    def readout_height(self) -> int:
        return READOUT_HEIGHT if self.readout else 0

    @property
    def height(self) -> int:
        return (
            self.header_height
            + self.stage_height
            + self.readout_height
            + CAPTION_HEIGHT
            + self.footer_height
        )

    def reading(self, beat_index: int) -> list[tuple[str, str, str]]:
        """`(label, value, fill)` for each readout row at ``beat_index``."""
        rows: list[tuple[str, str, str]] = []
        for row in self.readout:
            if not row.values:
                continue
            index = min(max(beat_index, 0), len(row.values) - 1)
            rows.append((row.label, row.values[index], row.fill))
        return rows

    def actor(self, actor_id: str) -> Actor:
        for candidate in self.actors:
            if candidate.id == actor_id:
                return candidate
        raise SceneError(f"unknown actor '{actor_id}'")


# --------------------------------------------------------------------- timeline


def _tracks(scene: Scene) -> dict[str, list[dict[str, float]]]:
    """Resolve every actor to one state per beat. All actors share the time grid."""
    tracks: dict[str, list[dict[str, float]]] = {}
    for actor in scene.actors:
        state = {key: float(getattr(actor, key)) for key in ANIMATABLE}
        keys: list[dict[str, float]] = []
        for beat in scene.beats:
            delta = beat.set.get(actor.id) or {}
            unknown = [key for key in delta if key not in ANIMATABLE]
            if unknown:
                raise SceneError(
                    f"beat at {beat.at}s sets non-animatable {unknown} on '{actor.id}'; "
                    f"animatable properties are {', '.join(ANIMATABLE)}"
                )
            state = {**state, **{key: float(value) for key, value in delta.items()}}
            keys.append(dict(state))
        tracks[actor.id] = keys
    return tracks


def _ease(name: str) -> Callable[[float], float]:
    if name not in EASINGS:
        raise SceneError(f"unknown easing '{name}'; known: {', '.join(EASINGS)}")
    return EASINGS[name][1]


def state_at(scene: Scene, tracks: dict[str, list[dict[str, float]]], actor_id: str, t: float):
    keys = tracks[actor_id]
    beats = scene.beats
    if not keys:
        raise SceneError(f"actor '{actor_id}' has no keyframes")
    if t <= beats[0].at:
        return keys[0]
    for index in range(len(beats) - 1):
        start, end = beats[index].at, beats[index + 1].at
        if start <= t <= end:
            move_from = min(start + scene.dwell, end)
            if t <= move_from:
                return keys[index]
            span = end - move_from
            progress = 1.0 if span <= 0 else (t - move_from) / span
            progress = _ease(beats[index + 1].ease)(progress)
            a, b = keys[index], keys[index + 1]
            return {key: a[key] + (b[key] - a[key]) * progress for key in ANIMATABLE}
    return keys[-1]


def _active_beat(scene: Scene, t: float) -> int:
    active = 0
    for index, beat in enumerate(scene.beats):
        if t + 1e-6 >= beat.at:
            active = index
    return active


# ------------------------------------------------------------------ raster draw


def _alpha(image: Image.Image, factor: float) -> Image.Image:
    if factor >= 0.999:
        return image
    scaled = max(0.0, min(1.0, factor))
    image.putalpha(image.getchannel("A").point(lambda value: int(value * scaled)))
    return image


def _paste(base: Image.Image, tile: Image.Image, xy: tuple[float, float]) -> None:
    paste(base, tile, (round(xy[0]), round(xy[1])), tile)


def _paste_rotated(
    base: Image.Image,
    tile: Image.Image,
    *,
    hub: tuple[float, float],
    origin: tuple[float, float],
    degrees: float,
    opacity: float,
) -> None:
    """Paste ``tile`` so ``origin`` in tile-space lands on ``hub``, then rotate about it."""
    if opacity <= 0.02:
        return
    _alpha(tile, opacity)
    if abs(degrees) < 0.05:
        _paste(base, tile, (hub[0] - origin[0], hub[1] - origin[1]))
        return
    # The scratch canvas has to reach every corner of the tile *as measured from
    # the pivot*, not just span the tile. A radial tick sits hundreds of pixels
    # out from its own rotation origin and gets clipped away otherwise.
    reach = max(
        ((corner_x - origin[0]) ** 2 + (corner_y - origin[1]) ** 2) ** 0.5
        for corner_x in (0.0, logical(tile.width))
        for corner_y in (0.0, logical(tile.height))
    )
    diag = int(reach) + 4
    canvas = new_image("RGBA", (diag * 2, diag * 2), (0, 0, 0, 0))
    cx = cy = float(diag)
    paste(canvas, tile, (int(cx - origin[0]), int(cy - origin[1])), tile)
    rotated = canvas.rotate(
        -degrees, resample=Image.BICUBIC, center=(cx * theme.SCALE, cy * theme.SCALE)
    )
    _paste(base, rotated, (hub[0] - cx, hub[1] - cy))


def _lines(text: str, size: int, bold: bool, max_width: int) -> list[str]:
    scratch = measuring_draw()
    return wrap(scratch, text, font(size, bold=bold), max_width)


def _draw_text(
    base: Image.Image,
    text: str,
    *,
    xy: tuple[float, float],
    size: int,
    bold: bool = False,
    colour: str = "text.primary",
    opacity: float = 1.0,
    align: str = "start",
    max_width: int = 480,
    line_spacing: float = 1.34,
) -> int:
    if not text or opacity <= 0.02:
        return 0
    typeface = font(size, bold=bold)
    lines = _lines(text, size, bold, max_width)
    scratch = measuring_draw()
    widths = [text_width(scratch, line, typeface) for line in lines]
    line_h = int(size * line_spacing)
    width = int(max(widths)) + 4
    height = line_h * len(lines) + int(size * 0.5)
    tile = new_image("RGBA", (max(width, 1), max(height, 1)), (0, 0, 0, 0))
    draw = draw_on(tile)
    for index, line in enumerate(lines):
        if align == "middle":
            offset = (width - widths[index]) / 2
        elif align == "end":
            offset = width - widths[index]
        else:
            offset = 0.0
        draw.text((offset, index * line_h), line, font=typeface, fill=rgb(colour))
    _alpha(tile, opacity)
    x, y = xy
    if align == "middle":
        x -= width / 2
    elif align == "end":
        x -= width
    _paste(base, tile, (x, y))
    return height


def _draw_circle(base: Image.Image, actor: Actor, state: dict[str, float], scale: float) -> None:
    radius = float(actor.props.get("r", 60)) * state["scale"] * scale
    if radius <= 0 or state["opacity"] <= 0.02:
        return
    stroke = actor.props.get("stroke")
    stroke_width = max(1, int(float(actor.props.get("stroke_width", 2)) * scale))
    size = int(radius * 2) + stroke_width * 2 + 4
    tile = new_image("RGBA", (size, size), (0, 0, 0, 0))
    draw = draw_on(tile)
    inset = stroke_width + 2
    box = (inset, inset, inset + radius * 2, inset + radius * 2)
    fill = rgb(str(actor.props.get("fill", "accent.support")))
    fill_alpha = int(255 * float(actor.props.get("fill_opacity", 1.0)))
    draw.ellipse(
        box,
        fill=fill + (fill_alpha,),
        outline=(rgb(str(stroke)) + (255,)) if stroke else None,
        width=stroke_width if stroke else 0,
    )
    _paste_rotated(
        base,
        tile,
        hub=(state["x"] * scale, state["y"] * scale),
        origin=(size / 2, size / 2),
        degrees=state["rotate"],
        opacity=state["opacity"],
    )


def _draw_wedge(base: Image.Image, actor: Actor, state: dict[str, float], scale: float) -> None:
    """A pie slice. ``rotate`` turns it about its own centre, which is the hub."""
    radius = float(actor.props.get("r", 80)) * state["scale"] * scale
    extent = float(actor.props.get("extent", 90))
    if radius <= 0 or extent <= 0 or state["opacity"] <= 0.02:
        return
    stroke = actor.props.get("stroke")
    stroke_width = max(1, int(float(actor.props.get("stroke_width", 2)) * scale))
    pad = stroke_width + 2
    size = int(radius * 2) + pad * 2 + 4
    tile = new_image("RGBA", (size, size), (0, 0, 0, 0))
    draw = draw_on(tile)
    # Angles are degrees clockwise from the +x axis in y-down space, which is what
    # Pillow's pieslice and an SVG arc sweep both use, so the two renderers agree.
    start = float(actor.props.get("start", 0.0)) + state["rotate"]
    draw.pieslice(
        (pad, pad, pad + radius * 2, pad + radius * 2),
        start,
        start + min(extent, 359.9),
        fill=rgb(str(actor.props.get("fill", "accent.support")))
        + (int(255 * float(actor.props.get("fill_opacity", 1.0))),),
        outline=(rgb(str(stroke)) + (255,)) if stroke else None,
        width=stroke_width if stroke else 0,
    )
    _alpha(tile, state["opacity"])
    _paste(base, tile, (state["x"] * scale - size / 2, state["y"] * scale - size / 2))


def _draw_rect(base: Image.Image, actor: Actor, state: dict[str, float], scale: float) -> None:
    width = float(actor.props.get("w", 100)) * state["scale"] * scale
    height = float(actor.props.get("h", 40)) * state["scale"] * scale
    if width <= 0 or height <= 0 or state["opacity"] <= 0.02:
        return
    tile = new_image("RGBA", (int(width) + 4, int(height) + 4), (0, 0, 0, 0))
    draw = draw_on(tile)
    radius = float(actor.props.get("radius", 8)) * scale
    fill = rgb(str(actor.props.get("fill", "surface.card")))
    fill_alpha = int(255 * float(actor.props.get("fill_opacity", 1.0)))
    draw.rounded_rectangle(
        (2, 2, 2 + width, 2 + height),
        radius=max(0, radius),
        fill=fill + (fill_alpha,),
    )
    radial = bool(actor.props.get("radial", False))
    inset = float(actor.props.get("inset", 0)) * scale
    origin = (2.0 - inset, 2 + height / 2) if radial else (2 + width / 2, 2 + height / 2)
    _paste_rotated(
        base,
        tile,
        hub=(state["x"] * scale, state["y"] * scale),
        origin=origin,
        degrees=state["rotate"],
        opacity=state["opacity"],
    )


def _draw_rule(base: Image.Image, actor: Actor, state: dict[str, float], scale: float) -> None:
    width = float(actor.props.get("w", 100)) * state["scale"] * scale
    thickness = max(1.0, float(actor.props.get("thickness", 2)) * scale)
    if width <= 0 or state["opacity"] <= 0.02:
        return
    tile = new_image("RGBA", (int(width) + 2, int(thickness) + 2), (0, 0, 0, 0))
    draw = draw_on(tile)
    draw.rectangle(
        (0, 0, width, thickness),
        fill=rgb(str(actor.props.get("fill", "line.rule"))) + (255,),
    )
    radial = bool(actor.props.get("radial", False))
    inset = float(actor.props.get("inset", 0)) * scale
    origin = (-inset, thickness / 2) if radial else (width / 2, thickness / 2)
    _paste_rotated(
        base,
        tile,
        hub=(state["x"] * scale, state["y"] * scale),
        origin=origin,
        degrees=state["rotate"],
        opacity=state["opacity"],
    )


def _draw_actor(base: Image.Image, actor: Actor, state: dict[str, float], scale: float) -> None:
    if actor.kind == "circle":
        _draw_circle(base, actor, state, scale)
    elif actor.kind == "wedge":
        _draw_wedge(base, actor, state, scale)
    elif actor.kind == "rect":
        _draw_rect(base, actor, state, scale)
    elif actor.kind == "rule":
        _draw_rule(base, actor, state, scale)
    elif actor.kind == "text":
        text = str(actor.props.get("text", ""))
        if not text or state["opacity"] <= 0.02:
            return
        size = max(8, int(float(actor.props.get("size", 15)) * scale))
        bold = bool(actor.props.get("bold", False))
        max_width = int(float(actor.props.get("max_width", 360)) * scale)
        align = str(actor.props.get("align", "start"))
        typeface = font(size, bold=bold)
        lines = _lines(text, size, bold, max_width)
        scratch = measuring_draw()
        widths = [text_width(scratch, line, typeface) for line in lines]
        line_h = int(size * 1.34)
        width = int(max(widths)) + 4
        height = line_h * len(lines) + int(size * 0.5)
        tile = new_image("RGBA", (max(width, 1), max(height, 1)), (0, 0, 0, 0))
        draw = draw_on(tile)
        for index, line in enumerate(lines):
            if align == "middle":
                offset = (width - widths[index]) / 2
            elif align == "end":
                offset = width - widths[index]
            else:
                offset = 0.0
            draw.text(
                (offset, index * line_h),
                line,
                font=typeface,
                fill=rgb(str(actor.props.get("fill", "text.primary"))),
            )
        # Radial labels sit past the end of a spoke: offset along +x before rotate.
        offset_x = float(actor.props.get("offset_x", 0)) * scale
        offset_y = float(actor.props.get("offset_y", 0)) * scale
        anchor = {"middle": width / 2, "end": float(width)}.get(align, 0.0)
        if actor.props.get("upright"):
            # Orbit the anchor point, but keep the glyphs level. A label that
            # rotates with its ring is upside down for half of every turn.
            # `offset_x` is the orbit radius and turns with the actor; `offset_y`
            # is a screen-space nudge for optical centring and must not turn, or
            # the label drops below its tick at one side and rises at the other.
            radians = math.radians(state["rotate"])
            _paste_rotated(
                base,
                tile,
                hub=(
                    state["x"] * scale + offset_x * math.cos(radians),
                    state["y"] * scale + offset_x * math.sin(radians),
                ),
                origin=(anchor, -offset_y),
                degrees=0.0,
                opacity=state["opacity"],
            )
            return
        _paste_rotated(
            base,
            tile,
            hub=(state["x"] * scale, state["y"] * scale),
            origin=(anchor - offset_x, -offset_y),
            degrees=state["rotate"],
            opacity=state["opacity"],
        )
    else:
        raise SceneError(f"unknown actor kind '{actor.kind}'")


def render_at(
    scene: Scene,
    t: float,
    *,
    chrome: bool = True,
    layers: Sequence[str] | None = None,
) -> Image.Image:
    """Render the scene at time ``t`` as a flat RGB image."""
    tracks = _tracks(scene)
    top = scene.header_height if chrome else 0
    height = scene.height if chrome else scene.stage_height
    use_ground = ground_enabled()
    image = header_ground(scene.width, height) if use_ground else new_image(
        "RGB", (scene.width, height), rgb("surface.page")
    )

    if chrome:
        _draw_chrome(image, scene, t)

    stage = (
        new_image("RGBA", (scene.width, scene.stage_height), (0, 0, 0, 0))
        if use_ground
        else new_image("RGB", (scene.width, scene.stage_height), rgb("surface.page"))
    )
    for actor in scene.actors:
        if layers is None:
            # `panel` actors are the small-multiples counterpart of `rail`: legend
            # glyphs that exist only where prose-sized labels will not survive.
            if actor.layer == "panel":
                continue
        elif actor.layer not in layers:
            continue
        _draw_actor(stage, actor, state_at(scene, tracks, actor.id, t), 1.0)
    paste(image, stage, (0, top))
    return image


def _draw_chrome(image: Image.Image, scene: Scene, t: float) -> None:
    draw = draw_on(image)
    if scene.header_height:
        y = PAD - 12
        if scene.eyebrow:
            _draw_text(
                image,
                scene.eyebrow,
                xy=(PAD, y),
                size=15,
                bold=True,
                colour="accent.primary",
                max_width=scene.width - 2 * PAD,
            )
            y += 26
        if scene.title:
            _draw_text(
                image,
                scene.title,
                xy=(PAD, y),
                size=36,
                bold=True,
                max_width=scene.width - 2 * PAD,
            )
        draw.rectangle(
            (PAD, scene.header_height - 24, PAD + 64, scene.header_height - 20),
            fill=rgb("accent.primary"),
        )

    active = _active_beat(scene, t)
    readout_top = scene.header_height + scene.stage_height
    if scene.readout:
        rows = scene.reading(active)
        column = (scene.width - 2 * PAD) / max(1, len(rows))
        for index, (label, value, fill) in enumerate(rows):
            x = PAD + index * column
            _draw_text(
                image,
                label.upper(),
                xy=(x, readout_top + 6),
                size=15,
                bold=True,
                colour="text.secondary",
                max_width=int(column) - 16,
            )
            _draw_text(
                image,
                value,
                xy=(x, readout_top + 26),
                size=26,
                bold=True,
                colour=ink_for(fill),
                max_width=int(column) - 16,
            )

    caption_top = readout_top + scene.readout_height
    draw.line(
        (PAD, caption_top, scene.width - PAD, caption_top),
        fill=rgb("line.rule"),
        width=1,
    )
    beat = scene.beats[active]
    y = caption_top + 18
    if beat.label:
        _draw_text(
            image,
            beat.label,
            xy=(PAD, y),
            size=18,
            bold=True,
            colour="accent.secondary",
            max_width=scene.width - 2 * PAD,
        )
        y += 26
    if beat.caption:
        y += _draw_text(
            image,
            beat.caption,
            xy=(PAD, y),
            size=22,
            max_width=scene.width - 2 * PAD,
        )
    if beat.note:
        _draw_text(
            image,
            beat.note,
            xy=(PAD, y - 4),
            size=18,
            colour="text.secondary",
            max_width=scene.width - 2 * PAD,
        )

    if scene.footer:
        foot = scene.height - scene.footer_height
        draw.line((PAD, foot, scene.width - PAD, foot), fill=rgb("line.rule"), width=1)
        _draw_text(
            image,
            scene.footer,
            xy=(PAD, foot + 14),
            size=14,
            colour="text.secondary",
            max_width=scene.width - 2 * PAD,
        )


def render_frames(scene: Scene, *, fps: int = DEFAULT_FPS) -> list[Image.Image]:
    """Sample the timeline into raster frames, ending on a held terminal frame.

    Downscaled: the SVG is the primary asset and a full-resolution WebP of a
    fourteen-second scene is a multi-megabyte fallback nobody wants.
    """
    last = scene.beats[-1].at if scene.beats else 0.0
    count = max(2, int(round(last * fps)))
    times = [index / fps for index in range(count)] + [scene.duration]
    frames = [render_at(scene, t) for t in times]
    # RASTER_WIDTH caps the device width, whatever the still scale.
    scale = min(1.0, RASTER_WIDTH / frames[0].width)
    size = (int(frames[0].width * scale), int(frames[0].height * scale))
    return [frame.resize(size, Image.LANCZOS) for frame in frames]


def beat_times(scene: Scene) -> list[float]:
    return [beat.at for beat in scene.beats]


# ------------------------------------------------------------------- still panels


def _geometry_bounds(scene: Scene) -> tuple[float, float, float, float]:
    """Extent of everything a panel will draw, across every keyframe.

    Every keyframe, not just the terminal one: a dial that turns must not drift
    out of frame halfway through, and a panel must be laid out for the whole
    timeline so the panels of one still share a scale.
    """
    tracks = _tracks(scene)
    scratch = measuring_draw()
    xs: list[float] = []
    ys: list[float] = []
    for raw in scene.actors:
        actor = _panel_actor(raw)
        if actor is None:
            continue
        for state in tracks[raw.id]:
            if actor.kind in {"circle", "wedge"}:
                radius = float(actor.props.get("r", 60)) * state["scale"]
                xs += [state["x"] - radius, state["x"] + radius]
                ys += [state["y"] - radius, state["y"] + radius]
            elif actor.kind in {"rule", "rect"} and actor.props.get("radial"):
                reach = (
                    float(actor.props.get("inset", 0)) + float(actor.props.get("w", 80))
                ) * state["scale"]
                # Include every keyframe tip so a turning dial still fits the panel.
                rad = math.radians(state["rotate"])
                xs += [state["x"], state["x"] + reach * math.cos(rad)]
                ys += [state["y"], state["y"] + reach * math.sin(rad)]
            elif actor.kind == "text" and (
                actor.props.get("offset_x") or actor.props.get("radial")
            ):
                size = int(float(actor.props.get("size", 15)))
                bold = bool(actor.props.get("bold", False))
                lines = _lines(
                    str(actor.props.get("text", "")),
                    size,
                    bold,
                    int(float(actor.props.get("max_width", 360))),
                )
                half_w = max(
                    [text_width(scratch, line, font(size, bold=bold)) for line in lines] or [0]
                ) / 2
                half_h = size * 1.34 * len(lines) / 2
                reach = float(actor.props.get("offset_x", 0)) * state["scale"]
                rad = math.radians(state["rotate"])
                cx = state["x"] + reach * math.cos(rad)
                cy = state["y"] + reach * math.sin(rad)
                xs += [state["x"], cx - half_w, cx + half_w]
                ys += [state["y"], cy - half_h, cy + half_h]
    if not xs:
        return 0.0, 0.0, float(scene.width), float(scene.stage_height)
    pad = 28.0
    return min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad


def _panel_actor(actor: Actor) -> Actor | None:
    """Apply an actor's ``panel`` overrides. ``None`` means the panel omits it.

    Small multiples are not the animation shrunk down. An actor may need a
    shorter label, a larger type size, or to be dropped entirely when its job is
    already done by the readout. Templates and specs say so declaratively here
    rather than the panel renderer guessing per actor kind.
    """
    if actor.layer not in {"stage", "panel"}:
        return None
    override = actor.props.get("panel")
    if override is None:
        return actor
    if not isinstance(override, dict):
        raise SceneError(f"actor '{actor.id}': panel override must be a mapping")
    unknown = set(override) - {"hide", "text", "size", "max_width"}
    if unknown:
        raise SceneError(
            f"actor '{actor.id}': unknown panel override keys {sorted(unknown)}; "
            "known: hide, text, size, max_width"
        )
    if override.get("hide"):
        return None
    props = dict(actor.props)
    props.pop("panel", None)
    for key in ("text", "size", "max_width"):
        if key in override:
            props[key] = override[key]
    return replace(actor, props=props)


def _panel_layout(scene: Scene, size: tuple[int, int]) -> tuple[float, float, float, int]:
    """`(scale, offset_x, offset_y, band)` for fitting stage geometry into a panel."""
    width, height = size
    band = panel_band_height(scene, width)
    inner_h = max(1, height - band - 24)
    x0, y0, x1, y1 = _geometry_bounds(scene)
    span_x = max(1.0, x1 - x0)
    span_y = max(1.0, y1 - y0)
    scale = min((width - 24) / span_x, inner_h / span_y)
    offset_x = (width - span_x * scale) / 2 - x0 * scale
    offset_y = 12 + (inner_h - span_y * scale) / 2 - y0 * scale
    return scale, offset_x, offset_y, band


PANEL_READOUT_LABEL_PX = 17
PANEL_READOUT_VALUE_PX = 23


def panel_band_height(scene: Scene, panel_w: int) -> int:
    """Vertical space a panel reserves for the readout, wrapping included.

    Measured against the widest reading each row ever shows, so the band does not
    change height from panel to panel and the dials stay on a shared baseline.
    """
    if not scene.readout:
        return 0
    inner = max(40, panel_w - 24)
    total = 10
    for row in scene.readout:
        lines = max(
            (len(_lines(value, PANEL_READOUT_VALUE_PX, True, inner)) for value in row.values),
            default=1,
        )
        total += int(PANEL_READOUT_LABEL_PX * 1.34) + 2
        total += int(PANEL_READOUT_VALUE_PX * 1.34) * lines + 6
    return total


def geometry_aspect(scene: Scene) -> float:
    """Width-to-height ratio of the drawn geometry, for laying out small multiples."""
    x0, y0, x1, y1 = _geometry_bounds(scene)
    return max(0.25, min(6.0, max(1.0, x1 - x0) / max(1.0, y1 - y0)))


def panel_text_sizes(scene: Scene, size: tuple[int, int]) -> dict[str, float]:
    """Effective canvas-px size of every geometry label a panel would draw.

    The still is embedded in the DOCX at canvas width, so a label drawn inside a
    panel is measured on the same ruler as the title. This is what makes it
    possible to fail a build for text nobody could read in print.
    """
    scale, _, _, _ = _panel_layout(scene, size)
    sizes: dict[str, float] = {}
    for actor in scene.actors:
        panel_actor = _panel_actor(actor)
        if panel_actor is None or panel_actor.kind != "text":
            continue
        if not str(panel_actor.props.get("text", "")):
            continue
        sizes[actor.id] = float(panel_actor.props.get("size", 15)) * scale
    return sizes


def render_panel(scene: Scene, t: float, size: tuple[int, int]) -> Image.Image:
    """Render stage geometry fitted to a small panel, with the beat's readout.

    Geometry is scaled to fit; the readout is drawn at full canvas size, because
    it is the part of the panel that has to survive a DOCX page.
    """
    width, height = size
    panel = new_image("RGB", (width, height), rgb("surface.card"))
    scale, offset_x, offset_y, band = _panel_layout(scene, size)
    tracks = _tracks(scene)

    for actor in scene.actors:
        panel_actor = _panel_actor(actor)
        if panel_actor is None:
            continue
        state = dict(state_at(scene, tracks, actor.id, t))
        state["x"] += offset_x / scale
        state["y"] += offset_y / scale
        _draw_actor(panel, panel_actor, state, scale)

    if band:
        inner = max(40, width - 24)
        y = height - band + 8
        for row, (label, value, fill) in zip(scene.readout, scene.reading(_active_beat(scene, t))):
            _draw_text(
                panel,
                label,
                xy=(12, y),
                size=PANEL_READOUT_LABEL_PX,
                colour="text.secondary",
                max_width=inner,
            )
            y += int(PANEL_READOUT_LABEL_PX * 1.34) + 2
            _draw_text(
                panel,
                value,
                xy=(12, y),
                size=PANEL_READOUT_VALUE_PX,
                bold=True,
                colour=ink_for(fill),
                max_width=inner,
            )
            # Fixed advance per row so every panel's rows land on the same line.
            lines = max(
                (len(_lines(v, PANEL_READOUT_VALUE_PX, True, inner)) for v in row.values),
                default=1,
            )
            y += int(PANEL_READOUT_VALUE_PX * 1.34) * lines + 6
    return panel


# ---------------------------------------------------------------------- svg out


def _num(value: float) -> str:
    text = f"{value:.2f}".rstrip("0").rstrip(".")
    return text or "0"


def _transform(state: dict[str, float]) -> str:
    return (
        f"translate({_num(state['x'])}px,{_num(state['y'])}px) "
        f"rotate({_num(state['rotate'])}deg) "
        f"scale({_num(state['scale'])})"
    )


def _pct(t: float, duration: float) -> float:
    if duration <= 0:
        return 0.0
    return max(0.0, min(100.0, t / duration * 100.0))


def _stops(pairs: Iterable[tuple[float, str]]) -> str:
    seen: dict[str, str] = {}
    for percent, body in pairs:
        seen[f"{percent:.3f}"] = body
    return "".join(
        f"{key}%{{{value}}}" for key, value in sorted(seen.items(), key=lambda i: float(i[0]))
    )


def _svg_text_element(
    element_id: str,
    text: str,
    *,
    x: float,
    y: float,
    size: int,
    bold: bool,
    colour: str,
    align: str,
    max_width: int,
    extra_class: str = "",
) -> str:
    anchor = {"start": "start", "middle": "middle", "end": "end"}[align]
    lines = _lines(text, size, bold, max_width)
    line_h = size * 1.34
    spans = "".join(
        f'<tspan x="{_num(x)}" dy="{_num(0 if index == 0 else line_h)}">{escape(line)}</tspan>'
        for index, line in enumerate(lines)
    )
    classes = f'class="actor {extra_class}"'.strip()
    return (
        f'<g id="{element_id}" {classes}><text x="{_num(x)}" y="{_num(y + size)}" '
        f'text-anchor="{anchor}" font-size="{size}" '
        f'font-weight="{"700" if bold else "400"}" fill="{token(colour)}">{spans}</text></g>'
    )


def _svg_arc_path(radius: float, start: float, extent: float) -> str:
    """A pie slice around the origin, matching Pillow's pieslice conventions."""
    extent = min(extent, 359.9)
    a0, a1 = math.radians(start), math.radians(start + extent)
    x0, y0 = radius * math.cos(a0), radius * math.sin(a0)
    x1, y1 = radius * math.cos(a1), radius * math.sin(a1)
    large = 1 if extent > 180 else 0
    return (
        f"M0,0 L{_num(x0)},{_num(y0)} "
        f"A{_num(radius)},{_num(radius)} 0 {large},1 {_num(x1)},{_num(y1)} Z"
    )


def _svg_actor_shape(actor: Actor) -> str:
    if actor.kind == "wedge":
        stroke = actor.props.get("stroke")
        stroke_attr = (
            f' stroke="{token(str(stroke))}"'
            f' stroke-width="{_num(float(actor.props.get("stroke_width", 2)))}"'
            ' stroke-linejoin="round" vector-effect="non-scaling-stroke"'
            if stroke
            else ""
        )
        return (
            f'<path d="{_svg_arc_path(float(actor.props.get("r", 80)), float(actor.props.get("start", 0)), float(actor.props.get("extent", 90)))}" '
            f'fill="{token(str(actor.props.get("fill", "accent.support")))}" '
            f'fill-opacity="{_num(float(actor.props.get("fill_opacity", 1.0)))}"{stroke_attr}/>'
        )
    if actor.kind == "circle":
        stroke = actor.props.get("stroke")
        stroke_attr = (
            f' stroke="{token(str(stroke))}"'
            f' stroke-width="{_num(float(actor.props.get("stroke_width", 2)))}"'
            ' vector-effect="non-scaling-stroke"'
            if stroke
            else ""
        )
        return (
            f'<circle r="{_num(float(actor.props.get("r", 60)))}" '
            f'fill="{token(str(actor.props.get("fill", "accent.support")))}" '
            f'fill-opacity="{_num(float(actor.props.get("fill_opacity", 1.0)))}"{stroke_attr}/>'
        )
    if actor.kind == "rect":
        w = float(actor.props.get("w", 100))
        h = float(actor.props.get("h", 40))
        radial = bool(actor.props.get("radial", False))
        x0 = float(actor.props.get("inset", 0)) if radial else -w / 2
        return (
            f'<rect x="{_num(x0)}" y="{_num(-h / 2)}" width="{_num(w)}" height="{_num(h)}" '
            f'rx="{_num(float(actor.props.get("radius", 8)))}" '
            f'fill="{token(str(actor.props.get("fill", "surface.card")))}" '
            f'fill-opacity="{_num(float(actor.props.get("fill_opacity", 1.0)))}"/>'
        )
    if actor.kind == "rule":
        w = float(actor.props.get("w", 100))
        thickness = float(actor.props.get("thickness", 2))
        radial = bool(actor.props.get("radial", False))
        x0 = float(actor.props.get("inset", 0)) if radial else -w / 2
        return (
            f'<rect x="{_num(x0)}" y="{_num(-thickness / 2)}" width="{_num(w)}" '
            f'height="{_num(thickness)}" '
            f'fill="{token(str(actor.props.get("fill", "line.rule")))}"/>'
        )
    raise SceneError(f"unknown actor kind '{actor.kind}'")


def render_svg_body(scene: Scene) -> tuple[str, str]:
    """`(markup, base_css)` for the stage geometry at beat zero, unanimated.

    Shared with the interactive component so a reader driving the scene by hand
    sees the same actors as the animation, drawn by the same code. Base state is
    emitted as CSS rather than inline style, so a control's rule can override it;
    an inline transform would win over every selector and freeze the scene.
    """
    tracks = _tracks(scene)
    markup: list[str] = []
    rules: list[str] = []
    for actor in scene.actors:
        if actor.layer == "panel":
            continue
        element_id = f"a-{actor.id}"
        first = tracks[actor.id][0]
        if actor.kind == "text":
            offset_x = float(actor.props.get("offset_x", 0))
            offset_y = float(actor.props.get("offset_y", 0))
            upright = bool(actor.props.get("upright"))
            element = _svg_text_element(
                f"{element_id}-t" if upright else element_id,
                str(actor.props.get("text", "")),
                x=0 if upright else offset_x,
                y=offset_y,
                size=int(float(actor.props.get("size", 15))),
                bold=bool(actor.props.get("bold", False)),
                colour=str(actor.props.get("fill", "text.primary")),
                align=str(actor.props.get("align", "start")),
                max_width=int(float(actor.props.get("max_width", 360))),
            )
            if upright:
                counter_id = f"{element_id}-up"
                element = (
                    f'<g id="{element_id}" class="actor">'
                    f'<g id="{counter_id}" class="actor">{element}</g></g>'
                )
                rules.append(
                    f"#{counter_id}{{transform:translate({_num(offset_x)}px,0px) "
                    f"rotate({_num(-first['rotate'])}deg);}}"
                )
            markup.append(element)
        else:
            markup.append(f'<g id="{element_id}" class="actor">{_svg_actor_shape(actor)}</g>')
        rules.append(
            f"#{element_id}{{transform:{_transform(first)};opacity:{_num(first['opacity'])};}}"
        )
    return "".join(markup), "\n".join(rules)


def _ground_markup(scene: Scene) -> str:
    """SVG background for a scene: header ground or the plain page surface."""
    if not ground_enabled():
        return f'<rect width="{scene.width}" height="{scene.height}" fill="{token("surface.page")}"/>'

    a, b = ground_colours()
    ink = ground_ink()
    cell = lattice_cell(scene.width, scene.height)
    cells = "".join(
        f'<rect x="{cx * cell}" y="{cy * cell}" width="{cell}" height="{cell}" '
        f'fill="#FFFFFF" opacity="0.12"/>'
        for cx, cy in lattice_seed()
    )
    return (
        "<defs>"
        f'<linearGradient id="gg" x1="0" y1="0" x2="{scene.width}" y2="{scene.height}" '
        'gradientUnits="userSpaceOnUse">'
        f'<stop offset="0" stop-color="{a}"/><stop offset="1" stop-color="{b}"/>'
        "</linearGradient>"
        f'<pattern id="ggl" width="{LATTICE_COLS * cell}" height="{LATTICE_ROWS * cell}" '
        f'patternUnits="userSpaceOnUse">{cells}</pattern>'
        f'<linearGradient id="ggs" x1="0" y1="0" x2="0" y2="{scene.height}" '
        'gradientUnits="userSpaceOnUse">'
        f'<stop offset="0" stop-color="{ink}" stop-opacity="0.42"/>'
        f'<stop offset="0.38" stop-color="{ink}" stop-opacity="0"/>'
        f'<stop offset="1" stop-color="{ink}" stop-opacity="0.72"/>'
        "</linearGradient>"
        "</defs>"
        f'<rect width="{scene.width}" height="{scene.height}" fill="url(#gg)"/>'
        f'<rect width="{scene.width}" height="{scene.height}" fill="url(#ggl)"/>'
        f'<rect width="{scene.width}" height="{scene.height}" fill="url(#ggs)"/>'
    )


def render_svg(scene: Scene, *, description: str) -> str:
    """Emit a self-contained animated SVG. No scripts, no external references."""
    tracks = _tracks(scene)
    duration = scene.duration
    top = scene.header_height
    readout_top = top + scene.stage_height
    caption_top = readout_top + scene.readout_height

    rules: list[str] = [
        f".scene{{font-family:{SVG_FONT_STACK};}}",
        ".actor{transform-box:view-box;transform-origin:0 0;}",
        ".cap{transform-box:view-box;transform-origin:0 0;}",
    ]
    keyframes: list[str] = []
    body: list[str] = []
    counter_ids: dict[str, tuple[str, float, float]] = {}

    for actor in scene.actors:
        if actor.layer == "panel":
            continue
        keys = tracks[actor.id]
        terminal = keys[-1]
        element_id = f"a-{actor.id}"
        if actor.kind == "text":
            offset_x = float(actor.props.get("offset_x", 0))
            offset_y = float(actor.props.get("offset_y", 0))
            upright = bool(actor.props.get("upright"))
            element = _svg_text_element(
                f"{element_id}-t" if upright else element_id,
                str(actor.props.get("text", "")),
                x=0 if upright else offset_x,
                y=offset_y,
                size=int(float(actor.props.get("size", 15))),
                bold=bool(actor.props.get("bold", False)),
                colour=str(actor.props.get("fill", "text.primary")),
                align=str(actor.props.get("align", "start")),
                max_width=int(float(actor.props.get("max_width", 360))),
            )
            if upright:
                # Parent turns the label around the hub; this group turns it back,
                # so the glyphs stay level through the whole rotation.
                counter_id = f"{element_id}-up"
                counter_ids[actor.id] = (counter_id, offset_x, offset_y)
                element = (
                    f'<g id="{element_id}" class="actor">'
                    f'<g id="{counter_id}" class="actor">{element}</g></g>'
                )
            body.append(element)
        else:
            body.append(f'<g id="{element_id}" class="actor">{_svg_actor_shape(actor)}</g>')

        moves = any(
            any(abs(keys[i][key] - keys[i - 1][key]) > 1e-6 for key in ANIMATABLE)
            for i in range(1, len(keys))
        )
        rules.append(
            f"#{element_id}{{transform:{_transform(terminal)};"
            f"opacity:{_num(terminal['opacity'])};"
            + (f"animation:k-{actor.id} {_num(duration)}s linear 1 both;" if moves else "")
            + "}"
        )
        counter = counter_ids.get(actor.id)
        if counter is not None:
            counter_id, offset_x, offset_y = counter

            def _counter_css(state: dict[str, float]) -> str:
                # Orbit radius turns with the ring; the optical-centring nudge is
                # applied inside the counter-rotated group, in screen space.
                return (
                    f"transform:translate({_num(offset_x)}px,0px) "
                    f"rotate({_num(-state['rotate'])}deg);"
                )

            rules.append(
                f"#{counter_id}{{{_counter_css(terminal)}"
                + (f"animation:u-{actor.id} {_num(duration)}s linear 1 both;" if moves else "")
                + "}"
            )

        if not moves:
            continue

        def _emit(name: str, css: Callable[[dict[str, float]], str]) -> None:
            stops: list[tuple[float, str]] = []
            for index, beat in enumerate(scene.beats):
                body_css = css(keys[index])
                last_beat = index + 1 >= len(scene.beats)
                # Arrive, hold still for the dwell, then ease toward the next beat.
                stops.append(
                    (_pct(beat.at, duration), body_css + "animation-timing-function:linear;")
                )
                if not last_beat:
                    timing = EASINGS[scene.beats[index + 1].ease][0]
                    rest = min(beat.at + scene.dwell, scene.beats[index + 1].at)
                    stops.append(
                        (_pct(rest, duration), body_css + f"animation-timing-function:{timing};")
                    )
            stops.append((100.0, css(terminal)))
            keyframes.append(f"@keyframes {name}{{{_stops(stops)}}}")

        _emit(
            f"k-{actor.id}",
            lambda state: f"transform:{_transform(state)};opacity:{_num(state['opacity'])};",
        )
        if counter is not None:
            _emit(f"u-{actor.id}", _counter_css)

    # Caption band: one group per beat, cross-faded, terminal state is the last beat.
    caption_groups: list[str] = []
    for index, beat in enumerate(scene.beats):
        start = beat.at
        end = scene.beats[index + 1].at if index + 1 < len(scene.beats) else duration
        last = index == len(scene.beats) - 1
        cap_id = f"cap-{index}"
        rules.append(
            f"#{cap_id}{{opacity:{'1' if last else '0'};"
            f"animation:c-{index} {_num(duration)}s linear 1 both;}}"
        )
        stops = [(0.0, "opacity:0;")]
        if start > 0:
            stops.append((_pct(start, duration), "opacity:0;"))
        stops.append((_pct(min(start + CAPTION_FADE, end), duration), "opacity:1;"))
        if last:
            stops.append((100.0, "opacity:1;"))
        else:
            stops.append((_pct(max(end - CAPTION_FADE, start), duration), "opacity:1;"))
            stops.append((_pct(end, duration), "opacity:0;"))
            stops.append((100.0, "opacity:0;"))
        keyframes.append(f"@keyframes c-{index}{{{_stops(stops)}}}")

        parts: list[str] = []
        # The readout shares the caption's cross-fade group, so the reading can
        # never drift out of step with the sentence that explains it.
        rows = scene.reading(index)
        column = (scene.width - 2 * PAD) / max(1, len(rows))
        for position, (label, value, fill) in enumerate(rows):
            x = PAD + position * column
            parts.append(
                f'<g transform="translate({_num(x)},{_num(readout_top + 6)})">'
                + _svg_text_element(
                    f"{cap_id}-read{position}-k",
                    label.upper(),
                    x=0,
                    y=0,
                    size=15,
                    bold=True,
                    colour="text.secondary",
                    align="start",
                    max_width=int(column) - 16,
                )
                + "</g>"
                f'<g transform="translate({_num(x)},{_num(readout_top + 26)})">'
                + _svg_text_element(
                    f"{cap_id}-read{position}-v",
                    value,
                    x=0,
                    y=0,
                    size=26,
                    bold=True,
                    colour=ink_for(fill),
                    align="start",
                    max_width=int(column) - 16,
                )
                + "</g>"
            )

        y = caption_top + 18
        if beat.label:
            parts.append(
                f'<g transform="translate({PAD},{_num(y)})">'
                + _svg_text_element(
                    f"{cap_id}-label",
                    beat.label,
                    x=0,
                    y=0,
                    size=18,
                    bold=True,
                    colour="accent.secondary",
                    align="start",
                    max_width=scene.width - 2 * PAD,
                )
                + "</g>"
            )
            y += 26
        if beat.caption:
            parts.append(
                f'<g transform="translate({PAD},{_num(y)})">'
                + _svg_text_element(
                    f"{cap_id}-body",
                    beat.caption,
                    x=0,
                    y=0,
                    size=22,
                    bold=False,
                    colour="text.primary",
                    align="start",
                    max_width=scene.width - 2 * PAD,
                )
                + "</g>"
            )
            y += 28 * len(_lines(beat.caption, 22, False, scene.width - 2 * PAD))
        if beat.note:
            parts.append(
                f'<g transform="translate({PAD},{_num(y)})">'
                + _svg_text_element(
                    f"{cap_id}-note",
                    beat.note,
                    x=0,
                    y=0,
                    size=18,
                    bold=False,
                    colour="text.secondary",
                    align="start",
                    max_width=scene.width - 2 * PAD,
                )
                + "</g>"
            )
        caption_groups.append(f'<g id="{cap_id}" class="cap">{"".join(parts)}</g>')

    header: list[str] = []
    if scene.header_height:
        y = PAD - 12
        if scene.eyebrow:
            header.append(
                f'<g transform="translate({PAD},{_num(y)})">'
                + _svg_text_element(
                    "hdr-eyebrow",
                    scene.eyebrow,
                    x=0,
                    y=0,
                    size=15,
                    bold=True,
                    colour="accent.primary",
                    align="start",
                    max_width=scene.width - 2 * PAD,
                )
                + "</g>"
            )
            y += 26
        if scene.title:
            header.append(
                f'<g transform="translate({PAD},{_num(y)})">'
                + _svg_text_element(
                    "hdr-title",
                    scene.title,
                    x=0,
                    y=0,
                    size=36,
                    bold=True,
                    colour="text.primary",
                    align="start",
                    max_width=scene.width - 2 * PAD,
                )
                + "</g>"
            )
        header.append(
            f'<rect x="{PAD}" y="{scene.header_height - 22}" width="64" height="4" '
            f'fill="{token("accent.primary")}"/>'
        )

    footer: list[str] = []
    if scene.footer:
        foot = scene.height - scene.footer_height
        footer.append(
            f'<line x1="{PAD}" y1="{foot}" x2="{scene.width - PAD}" y2="{foot}" '
            f'stroke="{token("line.rule")}" stroke-width="1"/>'
        )
        footer.append(
            f'<g transform="translate({PAD},{foot + 14})">'
            + _svg_text_element(
                "ftr",
                scene.footer,
                x=0,
                y=0,
                size=14,
                bold=False,
                colour="text.secondary",
                align="start",
                max_width=scene.width - 2 * PAD,
            )
            + "</g>"
        )

    style = (
        "".join(rules)
        + "".join(keyframes)
        + "@media (prefers-reduced-motion: reduce){.scene *{animation:none !important;}}"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {scene.width} {scene.height}" '
        f'width="{scene.width}" height="{scene.height}" role="img" '
        f'aria-labelledby="svg-title svg-desc" class="scene">'
        f'<title id="svg-title">{escape(scene.title or "Animated diagram")}</title>'
        f'<desc id="svg-desc">{escape(description)}</desc>'
        f"<style>{style}</style>"
        + _ground_markup(scene)
        + "".join(header)
        + f'<g transform="translate(0,{top})">{"".join(body)}</g>'
        + f'<line x1="{PAD}" y1="{caption_top}" x2="{scene.width - PAD}" y2="{caption_top}" '
        f'stroke="{token("line.rule")}" stroke-width="1"/>'
        + "".join(caption_groups)
        + "".join(footer)
        + "</svg>"
    )


# ------------------------------------------------------------------- templates


def _stage_list(content: dict[str, Any]) -> list[dict[str, Any]]:
    return [dict(item) for item in (content.get("stages") or [])]


def _overlap_continuum(content: dict[str, Any]) -> Staging:
    """Two circles whose intersection grows across a sequence of stages.

    The reader question this answers is always the same shape: *how does the
    relationship between two things change along a progression?* Position and
    size carry the whole claim, which is why it earns motion.
    """
    stages = _stage_list(content)
    if len(stages) < 2:
        raise SceneError("overlap-continuum needs at least two stages")

    circles = content.get("circles") or {}
    left = dict(circles.get("a") or {})
    right = dict(circles.get("b") or {})

    width = 1200
    stage_height = 520
    base_r = float(content.get("radius", 148))
    centre_y = 210.0
    left_x = float(content.get("anchor_x", 430))

    def size_for(index: int, stage: dict[str, Any]) -> float:
        """Circle b's size. `size` is the original spelling of `size_b`."""
        explicit = stage.get("size_b", stage.get("size"))
        if explicit is not None:
            return float(explicit)
        span = max(1, len(stages) - 1)
        return 0.58 + 0.42 * (index / span)

    def size_a_for(stage: dict[str, Any]) -> float:
        """Circle a's size. Fixed at 1.0 unless a stage says otherwise.

        A progression where only b moves is the common case, so a holding still
        is the default. Some progressions change what a covers as well, and a
        stage that grows a while the overlap holds says "this step changed the
        substrate and not the control flow" in geometry rather than in caption.
        """
        return float(stage.get("size_a", 1.0))

    def centre_for(index: int, stage: dict[str, Any]) -> float:
        overlap = max(0.0, min(1.0, float(stage.get("overlap", 0.0))))
        radius_a = base_r * size_a_for(stage)
        radius_b = base_r * size_for(index, stage)
        return left_x + (radius_a + radius_b) * (1.0 - overlap)

    rail_y = 452.0
    rail_x0, rail_x1 = 150.0, float(width) - 150.0
    ticks = [
        rail_x0 + (rail_x1 - rail_x0) * (index / max(1, len(stages) - 1))
        for index in range(len(stages))
    ]

    actors: list[Actor] = [
        Actor(
            id="substrate",
            kind="circle",
            x=left_x,
            y=centre_y,
            scale=size_a_for(stages[0]),
            props={
                "r": base_r,
                "fill": str(left.get("fill", "accent.support")),
                "fill_opacity": 0.55,
                "stroke": str(left.get("fill", "accent.support")),
                "stroke_width": 2,
            },
        ),
        Actor(
            id="loop",
            kind="circle",
            x=centre_for(0, stages[0]),
            y=centre_y,
            scale=size_for(0, stages[0]),
            props={
                "r": base_r,
                "fill": str(right.get("fill", "accent.primary")),
                "fill_opacity": 0.45,
                "stroke": str(right.get("fill", "accent.primary")),
                "stroke_width": 2,
            },
        ),
        Actor(
            id="substrate-label",
            kind="text",
            x=left_x,
            y=centre_y - base_r * size_a_for(stages[0]) - 58,
            props={
                "text": str(left.get("label", "Substrate")),
                "size": 20,
                "bold": True,
                "align": "middle",
                "fill": "text.primary",
                "max_width": 340,
                "panel": {"hide": True},
            },
        ),
        Actor(
            id="loop-label",
            kind="text",
            x=centre_for(0, stages[0]),
            y=centre_y + base_r * size_for(0, stages[0]) + 14,
            props={
                "text": str(right.get("label", "Loop")),
                "size": 20,
                "bold": True,
                "align": "middle",
                "fill": "text.primary",
                "max_width": 340,
                "panel": {"hide": True},
            },
        ),
        # Panel-only legend glyphs. The prose-sized labels above are illegible at
        # panel scale, so the small multiples get a one-character stand-in instead
        # of a shrunken word. Sized generously because the panel is the only place
        # this is ever read, and the panel shrinks with the widest keyframe.
        Actor(
            id="substrate-glyph",
            kind="text",
            x=left_x,
            y=centre_y - 26,
            layer="panel",
            props={
                "text": str(left.get("short", "A")),
                "size": 62,
                "bold": True,
                "align": "middle",
                "fill": "text.primary",
                "max_width": 200,
            },
        ),
        Actor(
            id="loop-glyph",
            kind="text",
            x=centre_for(0, stages[0]),
            y=centre_y - 26,
            layer="panel",
            props={
                "text": str(right.get("short", "B")),
                "size": 62,
                "bold": True,
                "align": "middle",
                "fill": "text.primary",
                "max_width": 200,
            },
        ),
        Actor(
            id="rail",
            kind="rule",
            x=(rail_x0 + rail_x1) / 2,
            y=rail_y,
            props={"w": rail_x1 - rail_x0, "thickness": 2, "fill": "line.rule"},
        ),
        Actor(
            id="marker",
            kind="rule",
            x=ticks[0],
            y=rail_y,
            props={"w": 74, "thickness": 5, "fill": "accent.primary"},
            layer="rail",
        ),
    ]
    if left.get("sublabel"):
        actors.append(
            Actor(
                id="substrate-sublabel",
                kind="text",
                x=left_x,
                y=centre_y - base_r * size_a_for(stages[0]) - 28,
                props={
                    "text": str(left["sublabel"]),
                    "size": 14,
                    "align": "middle",
                    "fill": "text.secondary",
                    "max_width": 360,
                    "panel": {"hide": True},
                },
            )
        )
    if right.get("sublabel"):
        actors.append(
            Actor(
                id="loop-sublabel",
                kind="text",
                x=centre_for(0, stages[0]),
                y=centre_y + base_r * size_for(0, stages[0]) + 42,
                props={
                    "text": str(right["sublabel"]),
                    "size": 14,
                    "align": "middle",
                    "fill": "text.secondary",
                    "max_width": 360,
                    "panel": {"hide": True},
                },
            )
        )
    for index, stage in enumerate(stages):
        actors.append(
            Actor(
                id=f"tick-{index}",
                kind="text",
                x=ticks[index],
                y=rail_y + 16,
                opacity=1.0 if index == 0 else 0.3,
                layer="rail",
                props={
                    "text": str(stage.get("label", "")),
                    "size": 14,
                    "bold": True,
                    "align": "middle",
                    "fill": "text.primary",
                    "max_width": 220,
                },
            )
        )

    move = float(content.get("move_seconds", DEFAULT_MOVE_SECONDS))
    dwell = float(content.get("dwell", DEFAULT_DWELL_SECONDS))
    beats: list[Beat] = []
    for index, stage in enumerate(stages):
        centre = centre_for(index, stage)
        radius = base_r * size_for(index, stage)
        radius_a = base_r * size_a_for(stage)
        # A stage may retire a circle. When a progression ends with one thing
        # having absorbed the other, two coincident circles say "both are here";
        # fading one out says "only this one is left", which is the real claim.
        hidden = {str(name) for name in (stage.get("hide") or [])}
        unknown = hidden - {"a", "b"}
        if unknown:
            raise SceneError(
                f"stages[{index}].hide names {sorted(unknown)}; only 'a' and 'b' exist"
            )
        a_visible = 0.0 if "a" in hidden else 1.0
        b_visible = 0.0 if "b" in hidden else 1.0

        assignments: dict[str, dict[str, float]] = {
            "loop": {"x": centre, "scale": size_for(index, stage), "opacity": b_visible},
            "loop-glyph": {"x": centre, "opacity": b_visible},
            "substrate": {"scale": size_a_for(stage), "opacity": a_visible},
            "substrate-glyph": {"opacity": a_visible},
            "substrate-label": {"y": centre_y - radius_a - 58, "opacity": a_visible},
            "loop-label": {"x": centre, "y": centre_y + radius + 14},
            "marker": {"x": ticks[index]},
        }
        if left.get("sublabel"):
            assignments["substrate-sublabel"] = {
                "y": centre_y - radius_a - 28,
                "opacity": a_visible,
            }
        if right.get("sublabel"):
            assignments["loop-sublabel"] = {
                "x": centre,
                "y": centre_y + radius + 42,
                "opacity": b_visible,
            }
        for other in range(len(stages)):
            assignments[f"tick-{other}"] = {"opacity": 1.0 if other == index else 0.3}
        beats.append(
            Beat(
                at=index * (move + dwell),
                label=str(stage.get("label", "")),
                caption=str(stage.get("caption", "")),
                note=str(stage.get("note", "")),
                ease=str(stage.get("ease", "ease-in-out")),
                set=assignments,
            )
        )
    # Interactive form: a single control with one detent per stage. Dragging it is
    # the reader driving the same transformation the animation plays.
    control = Control(
        id="position",
        label=str(content.get("axis_label", "Position")),
        options=[str(stage.get("label", f"Stage {i + 1}")) for i, stage in enumerate(stages)],
        states=[beat.set for beat in beats],
        fill="accent.primary",
        notes=[str(stage.get("caption", "")) for stage in stages],
        hint=str(
            content.get(
                "hint",
                "Step through the positions. Each one is a design a real system sits at.",
            )
        ),
    )
    return Staging(
        actors=actors,
        beats=beats,
        width=width,
        stage_height=stage_height,
        controls=[control],
    )


def _radial_dial(content: dict[str, Any]) -> Staging:
    """Concentric rings of labelled detents that turn independently past a fixed index.

    The claim this answers is always the same shape: *there are several controls,
    each with a set of discrete settings, and they move one at a time.* Rotation
    is the only motion; the index mark is the only fixed thing; the readout says
    what each ring currently reads, so the still is not a game of spot-the-angle.

    Nothing here knows what the rings mean. A ring is a name and a list of
    settings.
    """
    rings = [dict(item) for item in (content.get("rings") or [])]
    if not rings:
        raise SceneError("radial-dial needs at least one ring")
    if len(rings) > 3:
        raise SceneError("radial-dial supports at most three rings; past that nothing is readable")

    index_angle = float(content.get("index_angle", -90.0))
    width = int(content.get("width", 1200))
    hub_x = float(content.get("hub_x", width / 2))
    outer = float(content.get("outer_radius", 250.0))
    ring_gap = float(content.get("ring_gap", 104.0))
    label_gap = float(content.get("label_gap", 46.0))
    tick = float(content.get("tick_length", 30.0))

    for position, ring in enumerate(rings):
        ring.setdefault("id", f"ring-{position}")
        ring["radius"] = float(ring.get("radius", outer - position * ring_gap))
        # A detent is a name, optionally with a short form. The ring shows the
        # short form because a band is narrow; the readout shows the full name
        # because that is where the reader actually reads the setting.
        detents: list[dict[str, str]] = []
        for value in ring.get("detents") or []:
            if isinstance(value, dict):
                name = str(value.get("name") or value.get("label") or "")
                if not name:
                    raise SceneError(f"ring '{ring.get('id')}': a detent needs a name")
                detents.append({"name": name, "short": str(value.get("short") or name)})
            else:
                detents.append({"name": str(value), "short": str(value)})
        ring["detents"] = detents
        if len(ring["detents"]) < 2:
            raise SceneError(
                f"ring '{ring['id']}' needs at least two detents; "
                "a control with one setting is not a control"
            )
        if ring["radius"] <= 40:
            raise SceneError(f"ring '{ring['id']}' has no room; reduce ring_gap or drop a ring")

    by_id = {str(ring["id"]): ring for ring in rings}
    if len(by_id) != len(rings):
        raise SceneError("ring ids must be unique")

    rings.sort(key=lambda ring: -float(ring["radius"]))
    label_size = int(content.get("label_size", 21))
    hub_r = 24.0
    scratch = measuring_draw()

    # Ticks sit outside each rim; labels sit inside it. That keeps a label clear
    # of its own ring's ticks at every angle, including the horizontal positions
    # where a label extends radially rather than tangentially.
    #
    # A label is placed as close to its own rim as it can go while staying inside
    # the band between this ring and the next one in. When the widest label the
    # ring will ever show does not fit that band there is no render-time fix, so
    # it fails here where the message can name the label and the ring.
    for position, ring in enumerate(rings):
        radius = float(ring["radius"])
        inner_edge = float(rings[position + 1]["radius"]) if position + 1 < len(rings) else hub_r
        half_width = max(
            text_width(scratch, detent["short"], font(label_size, bold=True)) / 2
            for detent in ring["detents"]
        )
        widest = max(
            (d["short"] for d in ring["detents"]),
            key=lambda short: text_width(scratch, short, font(label_size, bold=True)),
        )
        low = inner_edge + 10 + half_width
        high = radius - 10 - half_width
        if low > high:
            needed = 2 * half_width + inner_edge + 20
            raise SceneError(
                f"ring '{ring['id']}': '{widest}' needs a band {2 * half_width + 20:.0f}px "
                f"wide and this ring only offers {radius - inner_edge:.0f}px. Give the "
                f"detent a shorter `short:` (the readout still shows the full name), "
                f"raise outer_radius above {needed:.0f}, or lower ring_gap"
            )
        ring["label_radius"] = high
        ring["half_width"] = half_width

    raw_beats = [dict(item) for item in (content.get("beats") or [])]
    if len(raw_beats) < 2:
        raise SceneError("radial-dial needs at least two beats")
    reveals = any(beat.get("reveal") for beat in raw_beats)

    outer_radius = float(rings[0]["radius"])
    pointer_radius = outer_radius + tick * 1.9 + label_gap
    reach = pointer_radius + 22
    stage_height = int(2 * reach + 24)
    hub_y = stage_height / 2

    actors: list[Actor] = []
    for ring in rings:
        actors.append(
            Actor(
                id=f"{ring['id']}-disk",
                kind="circle",
                x=hub_x,
                y=hub_y,
                props={
                    "r": ring["radius"],
                    "fill": str(ring.get("fill", "accent.support")),
                    "fill_opacity": float(ring.get("fill_opacity", 0.18)),
                    "stroke": str(ring.get("fill", "accent.support")),
                    "stroke_width": 2.5,
                },
            )
        )

    for ring in rings:
        colour = str(ring.get("fill", "accent.support"))
        step = 360.0 / len(ring["detents"])
        for position in range(len(ring["detents"])):
            angle = index_angle + position * step
            # Evenly spaced ticks map onto themselves under a one-detent turn, so
            # the zero mark is the only thing that makes the rotation visible.
            zero = position == 0
            length = tick * (1.9 if zero else 1.0)
            actors.append(
                Actor(
                    id=f"{ring['id']}-tick-{position}",
                    kind="rule",
                    x=hub_x,
                    y=hub_y,
                    rotate=angle,
                    opacity=0.0 if reveals else 1.0,
                    props={
                        "w": length,
                        "inset": float(ring["radius"]) + 2,
                        "thickness": 7 if zero else 4,
                        "fill": colour,
                        "radial": True,
                    },
                )
            )

    # The index: fixed, and outside the rings so it never prints over a label.
    # Rotation is unreadable without something stationary to read it against.
    actors.append(
        Actor(
            id="index-line",
            kind="rule",
            x=hub_x,
            y=hub_y,
            rotate=index_angle,
            props={
                "w": label_gap - 8,
                "inset": outer_radius + tick * 1.9 + 6,
                "thickness": 3,
                "fill": "line.strong",
                "radial": True,
            },
        )
    )
    actors.append(
        Actor(
            id="index-head",
            kind="circle",
            x=hub_x + math.cos(math.radians(index_angle)) * pointer_radius,
            y=hub_y + math.sin(math.radians(index_angle)) * pointer_radius,
            props={"r": 10, "fill": "line.strong", "fill_opacity": 1.0},
        )
    )
    actors.append(
        Actor(
            id="hub",
            kind="circle",
            x=hub_x,
            y=hub_y,
            props={
                "r": hub_r,
                "fill": "surface.page",
                "fill_opacity": 1.0,
                "stroke": "text.primary",
                "stroke_width": 2,
            },
        )
    )

    for ring in rings:
        step = 360.0 / len(ring["detents"])
        radius = float(ring["label_radius"])
        for position, detent in enumerate(ring["detents"]):
            actors.append(
                Actor(
                    id=f"{ring['id']}-label-{position}",
                    kind="text",
                    x=hub_x,
                    y=hub_y,
                    rotate=index_angle + position * step,
                    opacity=0.0 if reveals else 1.0,
                    props={
                        "text": detent["short"],
                        "size": label_size,
                        "bold": True,
                        "align": "middle",
                        "fill": "text.primary",
                        "max_width": 320,
                        "offset_x": radius,
                        "offset_y": -label_size * 0.67,
                        "upright": True,
                        # The readout carries the reading in the small multiples;
                        # eight orbiting labels at panel scale would be 6pt in print.
                        "panel": {"hide": True},
                    },
                )
            )

    move = float(content.get("move_seconds", DEFAULT_MOVE_SECONDS))
    dwell = float(content.get("dwell", DEFAULT_DWELL_SECONDS))
    rotation = {str(ring["id"]): 0.0 for ring in rings}
    beats: list[Beat] = []
    readings: dict[str, list[str]] = {str(ring["id"]): [] for ring in rings}

    for position, raw in enumerate(raw_beats):
        turn = raw.get("turn")
        if turn is not None:
            if str(turn) not in by_id:
                raise SceneError(
                    f"beat {position} turns unknown ring '{turn}'; known: {', '.join(by_id)}"
                )
            ring = by_id[str(turn)]
            step = 360.0 / len(ring["detents"])
            # `by` counts detents advanced, so a turn always lands on a setting.
            rotation[str(turn)] -= float(raw.get("by", 1)) * step

        assignments: dict[str, dict[str, float]] = {}
        visible = 1.0 if (not reveals or any(b.get("reveal") for b in raw_beats[: position + 1])) else 0.0
        for ring in rings:
            ring_id = str(ring["id"])
            step = 360.0 / len(ring["detents"])
            for detent in range(len(ring["detents"])):
                angle = index_angle + detent * step + rotation[ring_id]
                assignments[f"{ring_id}-tick-{detent}"] = {"rotate": angle, "opacity": visible}
                assignments[f"{ring_id}-label-{detent}"] = {"rotate": angle, "opacity": visible}
            under = int(round(-rotation[ring_id] / step)) % len(ring["detents"])
            readings[ring_id].append(ring["detents"][under]["name"])

        beats.append(
            Beat(
                at=position * (move + dwell),
                label=str(raw.get("label", "")),
                caption=str(raw.get("caption", "")),
                note=str(raw.get("note", "")),
                ease=str(raw.get("ease", "ease-in-out")),
                set=assignments,
            )
        )

    readout = [
        Readout(
            label=str(ring.get("label", ring["id"])),
            values=readings[str(ring["id"])],
            fill=str(ring.get("fill", "text.primary")),
        )
        for ring in rings
    ]
    return Staging(
        actors=actors,
        beats=beats,
        width=width,
        stage_height=stage_height,
        readout=readout,
    )


def _sliced_wheels(content: dict[str, Any]) -> Staging:
    """Two or more wheels of labelled pie slices that turn independently.

    The claim this answers: *there are several controls, each offering a menu of
    named settings, and they are turned one at a time.* Each wheel carries its own
    menu inside its own slices, so which options belong to which control is
    structural rather than something the caption has to assert.

    Beats place the wheels with `layout: overlapped | separated` and reveal the
    menus with `slices: shown | hidden`, which is what lets a scene open on an
    overlap, part and enlarge to do its work, then close back on the overlap.

    Nothing here knows what the wheels mean. A wheel is a name, a colour, and a
    list of settings.
    """
    wheels = [dict(item) for item in (content.get("wheels") or [])]
    if len(wheels) < 2:
        raise SceneError("sliced-wheels needs at least two wheels")
    if len(wheels) > 3:
        raise SceneError("sliced-wheels supports at most three wheels")

    width = int(content.get("width", 1200))
    radius = float(content.get("radius", 186.0))
    spread = float(content.get("spread", 1.14))
    overlap = float(content.get("overlap", 0.55))
    shrink = float(content.get("overlapped_scale", 0.66))
    label_size = int(content.get("label_size", 19))
    title_size = int(content.get("title_size", 22))
    scratch = measuring_draw()

    for position, wheel in enumerate(wheels):
        wheel.setdefault("id", f"wheel-{position}")
        slices: list[dict[str, str]] = []
        for value in wheel.get("slices") or []:
            if isinstance(value, dict):
                name = str(value.get("name") or value.get("label") or "")
                if not name:
                    raise SceneError(f"wheel '{wheel['id']}': a slice needs a name")
                entry = {"name": name, "short": str(value.get("short") or name)}
                if value.get("overlap") is not None:
                    reading = float(value["overlap"])
                    if not 0.0 <= reading <= 1.0:
                        raise SceneError(
                            f"wheel '{wheel['id']}' slice '{name}': overlap is "
                            f"{reading}, and must be between 0 and 1"
                        )
                    entry["overlap"] = reading
                slices.append(entry)
            else:
                slices.append({"name": str(value), "short": str(value)})
        if len(slices) < 2:
            raise SceneError(
                f"wheel '{wheel['id']}' needs at least two slices; "
                "a control with one setting is not a control"
            )
        wheel["slices"] = slices

    by_id = {str(wheel["id"]): wheel for wheel in wheels}
    if len(by_id) != len(wheels):
        raise SceneError("wheel ids must be unique")

    # A wheel whose slices carry `overlap` drives how far it sits over its
    # neighbour, so a setting is a position as well as a reading. Only one wheel
    # may drive: if both moved, the distance between them would be the sum of two
    # independent claims and would mean nothing.
    driving = [
        wheel for wheel in wheels if any("overlap" in item for item in wheel["slices"])
    ]
    if len(driving) > 1:
        raise SceneError(
            "only one wheel may carry `overlap` on its slices; "
            f"{', '.join(str(w['id']) for w in driving)} all do"
        )
    driver = driving[0] if driving else None
    if driver is not None:
        if len(wheels) != 2:
            raise SceneError("`overlap` on slices needs exactly two wheels to sit between")
        missing = [item["name"] for item in driver["slices"] if "overlap" not in item]
        if missing:
            raise SceneError(
                f"wheel '{driver['id']}' gives overlap for some slices and not "
                f"{missing}; a wheel that moves has to say where for every setting"
            )

    # A slice label sits at the angular centre of its slice, on the radius that
    # gives it the most room. The widest label decides whether the wheel is big
    # enough; there is no render-time fix, so it fails here where the message can
    # name the label.
    label_radius = radius * 0.62
    for wheel in wheels:
        count = len(wheel["slices"])
        step = 360.0 / count
        # Chord available to a label at label_radius, inside a slice of `step`.
        room = 2 * label_radius * math.sin(math.radians(min(step, 180.0) / 2)) - 16
        widest = max(
            (item["short"] for item in wheel["slices"]),
            key=lambda short: text_width(scratch, short, font(label_size, bold=True)),
        )
        widest_px = text_width(scratch, widest, font(label_size, bold=True))
        if widest_px > room:
            raise SceneError(
                f"wheel '{wheel['id']}': '{widest}' is {widest_px:.0f}px wide and a "
                f"{step:.0f} degree slice offers {max(room, 0):.0f}px. Give the slice a "
                f"shorter `short:` (the readout still shows the full name), raise "
                f"`radius`, or use fewer slices"
            )

    centres = [(index - (len(wheels) - 1) / 2) for index in range(len(wheels))]
    hub_x = width / 2
    separated_x = [hub_x + offset * radius * 2 * spread for offset in centres]
    # Overlapped: neighbours sit at the requested intersection, at reduced scale.
    step_overlapped = radius * shrink * 2 * (1.0 - overlap)
    overlapped_x = [hub_x + offset * step_overlapped for offset in centres]

    stage_height = int(2 * (radius + title_size + 54))
    hub_y = stage_height / 2

    actors: list[Actor] = []
    for index, wheel in enumerate(wheels):
        wheel_id = str(wheel["id"])
        colour = str(wheel.get("fill", "accent.support"))
        count = len(wheel["slices"])
        step = 360.0 / count
        actors.append(
            Actor(
                id=f"{wheel_id}-disk",
                kind="circle",
                x=separated_x[index],
                y=hub_y,
                props={
                    "r": radius,
                    "fill": colour,
                    "fill_opacity": float(wheel.get("fill_opacity", 0.4)),
                    "stroke": colour,
                    "stroke_width": 2.5,
                },
            )
        )
        for position in range(count):
            actors.append(
                Actor(
                    id=f"{wheel_id}-slice-{position}",
                    kind="wedge",
                    x=separated_x[index],
                    y=hub_y,
                    opacity=0.0,
                    props={
                        "r": radius,
                        # Slice 0 opens at twelve o'clock so the reading at the
                        # pointer is the first setting before anything turns.
                        "start": -90.0 - step / 2 + position * step,
                        "extent": step,
                        "fill": colour,
                        # A ramp around the wheel, not an alternation. Alternating
                        # weights are symmetric under a half turn, and on a
                        # four-slice wheel that made a one-setting turn produce a
                        # picture identical to the one before it: the small
                        # multiples showed the first and last panels as the same
                        # image while their readouts differed. A monotonic ramp has
                        # no rotational symmetry, so any turn is visible even where
                        # the slice labels are too small to print.
                        "fill_opacity": 0.20 + 0.32 * (position / max(1, count - 1)),
                    },
                )
            )
            # The reading, drawn. Four equal slices are rotationally symmetric, so
            # turning a wheel by one setting produces a picture indistinguishable
            # from the one before it: the whole claim of this figure, that you can
            # see one knob move while the other holds, was carried by the readout
            # text alone. A lit slice at the pointer makes the turn visible as a
            # change in the geometry, which is what the figure is for.
            actors.append(
                Actor(
                    id=f"{wheel_id}-lit-{position}",
                    kind="wedge",
                    x=separated_x[index],
                    y=hub_y,
                    opacity=0.0,
                    props={
                        "r": radius,
                        "start": -90.0 - step / 2 + position * step,
                        "extent": step,
                        "fill": colour,
                        "fill_opacity": 0.92,
                    },
                )
            )
            actors.append(
                Actor(
                    id=f"{wheel_id}-divider-{position}",
                    kind="rule",
                    x=separated_x[index],
                    y=hub_y,
                    rotate=-90.0 - step / 2 + position * step,
                    opacity=0.0,
                    props={
                        "w": radius,
                        "thickness": 2.5,
                        "fill": "surface.page",
                        "radial": True,
                    },
                )
            )

    for index, wheel in enumerate(wheels):
        wheel_id = str(wheel["id"])
        count = len(wheel["slices"])
        step = 360.0 / count
        for position, item in enumerate(wheel["slices"]):
            actors.append(
                Actor(
                    id=f"{wheel_id}-label-{position}",
                    kind="text",
                    x=separated_x[index],
                    y=hub_y,
                    rotate=-90.0 + position * step,
                    opacity=0.0,
                    props={
                        "text": item["short"],
                        "size": label_size,
                        "bold": True,
                        "align": "middle",
                        "fill": "text.primary",
                        "max_width": 320,
                        "offset_x": label_radius,
                        "offset_y": -label_size * 0.67,
                        "upright": True,
                        # The readout carries the reading in the small multiples;
                        # eight orbiting labels at panel scale would be 6pt in print.
                        "panel": {"hide": True},
                    },
                )
            )

    for index, wheel in enumerate(wheels):
        wheel_id = str(wheel["id"])
        actors.append(
            Actor(
                id=f"{wheel_id}-pointer",
                kind="wedge",
                x=separated_x[index],
                y=hub_y - radius - 10,
                opacity=0.0,
                props={
                    "r": 19,
                    "start": 52,
                    "extent": 76,
                    "fill": "line.strong",
                    "fill_opacity": 1.0,
                },
            )
        )
        actors.append(
            Actor(
                id=f"{wheel_id}-title",
                kind="text",
                x=separated_x[index],
                y=hub_y + radius + 26,
                opacity=0.0,
                props={
                    "text": str(wheel.get("label", wheel_id)),
                    "size": title_size,
                    "bold": True,
                    "align": "middle",
                    "fill": str(wheel.get("fill", "text.primary")),
                    "max_width": int(radius * 2.4),
                    "panel": {"hide": True},
                },
            )
        )

    raw_beats = [dict(item) for item in (content.get("beats") or [])]
    if len(raw_beats) < 2:
        raise SceneError("sliced-wheels needs at least two beats")

    move = float(content.get("move_seconds", DEFAULT_MOVE_SECONDS))
    dwell = float(content.get("dwell", DEFAULT_DWELL_SECONDS))
    rotation = {str(wheel["id"]): 0.0 for wheel in wheels}
    readings: dict[str, list[str]] = {str(wheel["id"]): [] for wheel in wheels}
    beats: list[Beat] = []

    for position, raw in enumerate(raw_beats):
        layout = str(raw.get("layout", "separated"))
        if layout not in {"overlapped", "separated"}:
            raise SceneError(
                f"beat {position}: layout must be 'overlapped' or 'separated', not '{layout}'"
            )
        shown = str(raw.get("slices", "shown" if layout == "separated" else "hidden"))
        if shown not in {"shown", "hidden"}:
            raise SceneError(
                f"beat {position}: slices must be 'shown' or 'hidden', not '{shown}'"
            )
        turn = raw.get("turn")
        if turn is not None:
            if str(turn) not in by_id:
                raise SceneError(
                    f"beat {position} turns unknown wheel '{turn}'; known: {', '.join(by_id)}"
                )
            wheel = by_id[str(turn)]
            # `by` counts slices, so a turn always lands on a setting.
            rotation[str(turn)] -= float(raw.get("by", 1)) * (360.0 / len(wheel["slices"]))

        visible = 1.0 if shown == "shown" else 0.0
        wheel_scale = 1.0 if layout == "separated" else shrink
        assignments: dict[str, dict[str, float]] = {}
        for index, wheel in enumerate(wheels):
            wheel_id = str(wheel["id"])
            count = len(wheel["slices"])
            step = 360.0 / count
            x = separated_x[index] if layout == "separated" else overlapped_x[index]
            # The plain disk and the sliced wheel are the same circle drawn two
            # ways, so they cross-fade rather than stack their fills.
            assignments[f"{wheel_id}-disk"] = {
                "x": x,
                "scale": wheel_scale,
                "opacity": 1.0 - visible,
            }
            assignments[f"{wheel_id}-pointer"] = {
                "x": x,
                "y": hub_y - radius * wheel_scale - 10,
                "opacity": visible,
            }
            assignments[f"{wheel_id}-title"] = {
                "x": x,
                "y": hub_y + radius * wheel_scale + 26,
                "opacity": visible,
            }
            under_now = int(round(-rotation[wheel_id] / step)) % count
            for slot in range(count):
                assignments[f"{wheel_id}-slice-{slot}"] = {
                    "x": x,
                    "scale": wheel_scale,
                    "opacity": visible,
                    "rotate": rotation[wheel_id],
                }
                assignments[f"{wheel_id}-lit-{slot}"] = {
                    "x": x,
                    "scale": wheel_scale,
                    "opacity": visible if slot == under_now else 0.0,
                    "rotate": rotation[wheel_id],
                }
                assignments[f"{wheel_id}-divider-{slot}"] = {
                    "x": x,
                    "scale": wheel_scale,
                    "opacity": visible,
                    "rotate": -90.0 - step / 2 + slot * step + rotation[wheel_id],
                }
                assignments[f"{wheel_id}-label-{slot}"] = {
                    "x": x,
                    "scale": wheel_scale,
                    "opacity": visible,
                    "rotate": -90.0 + slot * step + rotation[wheel_id],
                }
            under = int(round(-rotation[wheel_id] / step)) % count
            readings[wheel_id].append(
                wheel["slices"][under]["name"] if visible else str(raw.get("reading", "—"))
            )

        beats.append(
            Beat(
                at=position * (move + dwell),
                label=str(raw.get("label", "")),
                caption=str(raw.get("caption", "")),
                note=str(raw.get("note", "")),
                ease=str(raw.get("ease", "ease-in-out")),
                set=assignments,
            )
        )

    readout = [
        Readout(
            label=str(wheel.get("label", wheel["id"])),
            values=readings[str(wheel["id"])],
            fill=str(wheel.get("fill", "text.primary")),
        )
        for wheel in wheels
    ]

    # Interactive form: each wheel is its own control. Selecting slice k rotates
    # that wheel so slice k sits under its pointer, and touches nothing else, so
    # any pair of settings is reachable without enumerating the pairs.
    controls: list[Control] = []
    for index, wheel in enumerate(wheels):
        wheel_id = str(wheel["id"])
        count = len(wheel["slices"])
        step = 360.0 / count
        options, states = [], []
        drives = driver is not None and wheel_id == str(driver["id"])
        anchor = separated_x[1 - index] if drives else 0.0
        side = 1.0 if drives and separated_x[index] >= anchor else -1.0
        for choice in range(count):
            turn = -choice * step
            if drives:
                # Same reading of overlap the two-circle figure uses: centres sit
                # (r + r)(1 - overlap) apart, so 0 is tangent and 1 is coincident.
                # The other wheel holds still, which is also how the substrate
                # circle behaves while the agent circle grows over it.
                reading = float(wheel["slices"][choice].get("overlap", 0.0))
                x = anchor + side * 2 * radius * (1.0 - reading)
            else:
                x = separated_x[index]
            # A control owns its whole wheel: position and scale as well as
            # rotation, and it retires the plain disk it is standing in for.
            # Otherwise the scene's opening overlap shows through underneath.
            assignment: dict[str, dict[str, float]] = {
                f"{wheel_id}-disk": {"x": x, "scale": 1.0, "opacity": 0.0},
                f"{wheel_id}-pointer": {"x": x, "y": hub_y - radius - 10, "opacity": 1.0},
                f"{wheel_id}-title": {"x": x, "y": hub_y + radius + 26, "opacity": 1.0},
            }
            for slot in range(count):
                assignment[f"{wheel_id}-slice-{slot}"] = {
                    "x": x, "scale": 1.0, "rotate": turn, "opacity": 1.0,
                }
                assignment[f"{wheel_id}-lit-{slot}"] = {
                    "x": x, "scale": 1.0, "rotate": turn,
                    "opacity": 1.0 if slot == choice else 0.0,
                }
                assignment[f"{wheel_id}-divider-{slot}"] = {
                    "x": x,
                    "scale": 1.0,
                    "rotate": -90.0 - step / 2 + slot * step + turn,
                    "opacity": 1.0,
                }
                assignment[f"{wheel_id}-label-{slot}"] = {
                    "x": x,
                    "scale": 1.0,
                    "rotate": -90.0 + slot * step + turn,
                    "opacity": 1.0,
                }
            options.append(wheel["slices"][choice]["name"])
            states.append(assignment)
        controls.append(
            Control(
                id=wheel_id,
                label=str(wheel.get("label", wheel_id)),
                options=options,
                states=states,
                fill=str(wheel.get("fill", "text.primary")),
                hint=str(content.get("hint", "")) if index == 0 else "",
            )
        )

    # Two wheels that overlap put their facing labels in the same place, and no
    # radius makes room for both, so the wheel that holds still yields the shared
    # ground to the one that moved into it.
    #
    # Which pair collides depends on both settings at once, so this is the one
    # thing here that a per-control state cannot say. Written into the held
    # wheel's own state it fired whenever that wheel was set, including at the
    # separated reading where the labels are nowhere near each other, and a
    # reader saw a wheel missing a label for no visible reason.
    pair_rules: list[PairRule] = []
    if driver is not None and len(wheels) == 2:
        driver_index = next(
            i for i, item in enumerate(wheels) if str(item["id"]) == str(driver["id"])
        )
        held = wheels[1 - driver_index]
        held_id = str(held["id"])
        held_count = len(held["slices"])
        held_x = separated_x[1 - driver_index]
        driver_count = len(driver["slices"])
        # Positive when the driving wheel sits to the right of the one that holds.
        toward = 1.0 if separated_x[driver_index] >= held_x else -1.0

        # Measured in the face that will draw them. An em-based estimate put
        # Open Sans about a third wider than it is and reported a collision at
        # the separated reading, where the labels clear each other by a comfortable
        # margin, so the label it was meant to protect went missing instead.
        scratch = measuring_draw()
        label_face = font(label_size, bold=True)

        def _label_width(text: str) -> float:
            return float(text_width(scratch, text, label_face))

        for driver_choice in range(driver_count):
            reading = float(driver["slices"][driver_choice]["overlap"]) if "overlap" in driver["slices"][driver_choice] else 0.0
            driver_x = held_x + toward * 2 * radius * (1.0 - reading)
            # Both facing labels sit label_radius in from their own hub.
            clear = abs(driver_x - held_x) - 2 * label_radius
            # turn is -choice * step, so the slot one place past the pointer
            # faces 0 degrees and the slot three places past faces 180.
            driver_slot = (driver_choice + (3 if toward > 0 else 1)) % driver_count
            driver_w = _label_width(str(driver["slices"][driver_slot]["short"]))
            for held_choice in range(held_count):
                held_slot = (held_choice + (1 if toward > 0 else 3)) % held_count
                held_w = _label_width(str(held["slices"][held_slot]["short"]))
                if clear - (held_w + driver_w) / 2.0 >= 8.0:
                    continue
                pair_rules.append(
                    PairRule(
                        when={held_id: held_choice, str(driver["id"]): driver_choice},
                        set={f"{held_id}-label-{held_slot}": {"opacity": 0.0}},
                    )
                )

    return Staging(
        actors=actors,
        beats=beats,
        width=width,
        stage_height=stage_height,
        readout=readout,
        controls=controls,
        pair_rules=pair_rules,
    )


def _propagation(content: dict[str, Any]) -> Staging:
    """How far one change reaches, in two or more structures side by side.

    Each structure is a set of nodes, a set of edges, and the node the change
    lands on. Beats advance a hop count, and every node within that many hops of
    the seed is marked. The readout counts them.

    A structure with no edges is a legitimate structure: its blast radius is one
    node at every hop, which is the whole point when it sits next to something
    densely connected. That is why this is one template and not two.
    """
    sides = [dict(item) for item in (content.get("sides") or [])]
    if len(sides) < 2:
        raise SceneError("propagation needs at least two structures to compare")
    if len(sides) > 3:
        raise SceneError("propagation supports at most three structures")

    width = int(content.get("width", 1200))
    panel_w = width / len(sides)
    node_r = float(content.get("node_radius", 15.0))
    title_size = int(content.get("title_size", 22))
    box = float(content.get("box", 0.74))

    for position, side in enumerate(sides):
        side.setdefault("id", f"side-{position}")
        nodes = [dict(node) for node in (side.get("nodes") or [])]
        if not nodes:
            raise SceneError(f"structure '{side['id']}' has no nodes")
        for index, node in enumerate(nodes):
            node.setdefault("id", f"n{index}")
            for axis in ("x", "y"):
                if axis not in node:
                    raise SceneError(
                        f"structure '{side['id']}' node '{node['id']}' needs x and y "
                        "in the range 0 to 1"
                    )
        side["nodes"] = nodes
        known = {str(node["id"]) for node in nodes}
        edges = [tuple(str(end) for end in edge) for edge in (side.get("edges") or [])]
        for edge in edges:
            if len(edge) != 2 or edge[0] not in known or edge[1] not in known:
                raise SceneError(f"structure '{side['id']}' has an edge to an unknown node: {edge}")
        side["edges"] = edges
        seed = str(side.get("seed") or nodes[0]["id"])
        if seed not in known:
            raise SceneError(f"structure '{side['id']}' seeds on unknown node '{seed}'")
        side["seed"] = seed

    hops = [int(value) for value in (content.get("hops") or [0, 1, 2])]
    captions = [dict(item) for item in (content.get("beats") or [])]
    if len(captions) != len(hops):
        raise SceneError(
            f"propagation has {len(hops)} hop steps and {len(captions)} beats; "
            "give one beat per step"
        )

    stage_height = int(content.get("height", 560))
    top = 78.0
    plot_h = stage_height - top - 70

    def reach(side: dict[str, Any], limit: int) -> set[str]:
        """Nodes within `limit` hops of the seed. No edges means just the seed."""
        adjacency: dict[str, set[str]] = {str(n["id"]): set() for n in side["nodes"]}
        for a, b in side["edges"]:
            adjacency[a].add(b)
            adjacency[b].add(a)
        frontier = {side["seed"]}
        seen = set(frontier)
        for _ in range(limit):
            frontier = {other for node in frontier for other in adjacency[node]} - seen
            seen |= frontier
        return seen

    actors: list[Actor] = []
    for position, side in enumerate(sides):
        origin_x = panel_w * position + panel_w * (1 - box) / 2
        span_x = panel_w * box
        colour = str(side.get("fill", "accent.support"))
        places = {
            str(node["id"]): (
                origin_x + span_x * float(node["x"]),
                top + plot_h * float(node["y"]),
            )
            for node in side["nodes"]
        }

        actors.append(
            Actor(
                id=f"{side['id']}-title",
                kind="text",
                x=panel_w * position + panel_w / 2,
                y=26,
                props={
                    "text": str(side.get("label", side["id"])),
                    "size": title_size,
                    "bold": True,
                    "align": "middle",
                    "fill": colour,
                    "max_width": int(panel_w - 40),
                    "panel": {"hide": True},
                },
            )
        )

        # Edges first so nodes sit on top of them.
        for index, (a, b) in enumerate(side["edges"]):
            ax, ay = places[a]
            bx, by = places[b]
            actors.append(
                Actor(
                    id=f"{side['id']}-edge-{index}",
                    kind="rule",
                    x=ax,
                    y=ay,
                    rotate=math.degrees(math.atan2(by - ay, bx - ax)),
                    props={
                        "w": math.dist((ax, ay), (bx, by)),
                        "thickness": 2,
                        "fill": "line.rule",
                        "radial": True,
                    },
                )
            )

        for node in side["nodes"]:
            node_id = str(node["id"])
            x, y = places[node_id]
            # Two circles in the same place, cross-faded: a colour change is not
            # something the five animatable properties can express.
            actors.append(
                Actor(
                    id=f"{side['id']}-node-{node_id}",
                    kind="circle",
                    x=x,
                    y=y,
                    props={
                        "r": node_r,
                        "fill": "surface.muted",
                        "fill_opacity": 1.0,
                        "stroke": "line.rule",
                        "stroke_width": 2,
                    },
                )
            )
            actors.append(
                Actor(
                    id=f"{side['id']}-hit-{node_id}",
                    kind="circle",
                    x=x,
                    y=y,
                    opacity=0.0,
                    props={
                        "r": node_r,
                        "fill": colour,
                        "fill_opacity": 1.0,
                        "stroke": colour,
                        "stroke_width": 2,
                    },
                )
            )

    move = float(content.get("move_seconds", DEFAULT_MOVE_SECONDS))
    dwell = float(content.get("dwell", DEFAULT_DWELL_SECONDS))
    beats: list[Beat] = []
    counts: dict[str, list[str]] = {str(side["id"]): [] for side in sides}

    for index, (limit, caption) in enumerate(zip(hops, captions)):
        assignment: dict[str, dict[str, float]] = {}
        for side in sides:
            marked = reach(side, limit)
            for node in side["nodes"]:
                node_id = str(node["id"])
                assignment[f"{side['id']}-hit-{node_id}"] = {
                    "opacity": 1.0 if node_id in marked else 0.0
                }
            total = len(side["nodes"])
            counts[str(side["id"])].append(f"{len(marked)} of {total} nodes")
        beats.append(
            Beat(
                at=index * (move + dwell),
                label=str(caption.get("label", "")),
                caption=str(caption.get("caption", "")),
                note=str(caption.get("note", "")),
                ease=str(caption.get("ease", "ease-in-out")),
                set=assignment,
            )
        )

    readout = [
        Readout(
            label=str(side.get("label", side["id"])),
            values=counts[str(side["id"])],
            fill=str(side.get("fill", "text.primary")),
        )
        for side in sides
    ]

    control = Control(
        id="hops",
        label=str(content.get("axis_label", "Hops from the change")),
        options=[str(caption.get("label", f"{h} hops")) for h, caption in zip(hops, captions)],
        states=[beat.set for beat in beats],
        fill="accent.primary",
        notes=[str(caption.get("caption", "")) for caption in captions],
        hint=str(
            content.get(
                "hint",
                "Step the change outward. The structures start from the same edit.",
            )
        ),
    )

    return Staging(
        actors=actors,
        beats=beats,
        width=width,
        stage_height=stage_height,
        readout=readout,
        controls=[control],
    )


def _fault_gallery(content: dict[str, Any]) -> Staging:
    """One structure, and the distinct ways it can be wrong.

    A set of failure modes that share a victim is usually drawn as a row of
    cards, one per mode. That layout says the modes are a sequence, which they
    are not, and it makes the reader take on trust the one thing worth showing:
    that each mode does something different to the same object.

    Here the object is drawn once and the beats damage it. An edge drops, an
    entity splits in two, a node never arrives. The structure is identical in
    every beat except for the damage, so the damage is the only thing that
    moves, and comparing two modes is comparing two pictures of one graph.

    Damage is expressed per fault:

        lost_nodes / lost_edges    were there, are not now: fade to a ghost so
                                   the reader can see the shape of the absence
        added_nodes / added_edges  appeared and should not have
        flag_nodes                 ring the node the fault is about

    Nothing is deleted from the scene. A `lost` element fades rather than
    vanishing, because a reader who never saw the healthy graph cannot notice
    a thing that is simply not drawn.
    """
    graph = content.get("graph") or {}
    faults = [dict(item) for item in (content.get("faults") or [])]
    if len(faults) < 2:
        raise SceneError("fault-gallery needs at least two faults to be worth comparing")
    if len(faults) > 5:
        raise SceneError("fault-gallery supports at most five faults; split the artifact")

    base_nodes = [dict(node) for node in (graph.get("nodes") or [])]
    if not base_nodes:
        raise SceneError("fault-gallery needs graph.nodes")
    for index, node in enumerate(base_nodes):
        node.setdefault("id", f"n{index}")
        for axis in ("x", "y"):
            if axis not in node:
                raise SceneError(
                    f"graph node '{node['id']}' needs x and y in the range 0 to 1"
                )

    # Nodes a fault introduces exist in the scene from the start at zero opacity,
    # so the split entity grows out of the layout rather than being composited in.
    extra: list[dict[str, Any]] = []
    for position, fault in enumerate(faults):
        for node in fault.get("added_nodes") or []:
            node = dict(node)
            for key in ("id", "x", "y"):
                if key not in node:
                    raise SceneError(
                        f"faults[{position}].added_nodes entries need id, x and y"
                    )
            node["added_by"] = position
            extra.append(node)

    nodes = base_nodes + extra
    known = {str(node["id"]) for node in nodes}
    if len(known) != len(nodes):
        raise SceneError("two nodes share an id; ids must be unique across the graph and faults")

    def edge_key(edge: Any) -> tuple[str, str]:
        pair = tuple(str(end) for end in edge)
        if len(pair) != 2 or pair[0] not in known or pair[1] not in known:
            raise SceneError(f"edge to an unknown node: {list(edge)}")
        return pair  # type: ignore[return-value]

    edges: list[tuple[str, str]] = [edge_key(edge) for edge in (graph.get("edges") or [])]
    base_count = len(edges)
    for fault in faults:
        for edge in fault.get("added_edges") or []:
            pair = edge_key(edge)
            if pair not in edges:
                edges.append(pair)
    index_of = {pair: index for index, pair in enumerate(edges)}

    def resolve(pair: Any) -> int:
        key = edge_key(pair)
        if key in index_of:
            return index_of[key]
        flipped = (key[1], key[0])
        if flipped in index_of:
            return index_of[flipped]
        raise SceneError(f"edge {list(pair)} is not in the graph")

    width = int(content.get("width", 1200))
    stage_height = int(content.get("height", 560))
    node_r = float(content.get("node_radius", 18.0))
    ghost = float(content.get("ghost_opacity", 0.16))
    # Edges are content here, not chrome, so the colour is settable. On a light
    # ground `line.rule` leaves plenty of room between "drawn" and "faded". On a
    # dark one it does not: measured on the aieng-header brand, a full-strength
    # line.rule edge is 1.60:1 against the card, so a ghost at any opacity lands
    # between 1.09 and 1.23 and the dropped edge simply disappears. The ghost
    # technique needs range beneath the healthy state, and only a token with
    # real contrast provides it.
    edge_fill = str(content.get("edge_fill", "line.rule"))
    healthy_fill = str(content.get("fill", "accent.support"))
    damage_fill = str(content.get("damage_fill", "accent.primary"))

    box = float(content.get("box", 0.62))
    span_x = width * box
    origin_x = (width - span_x) / 2
    top = 64.0
    plot_h = stage_height - top - 92

    places = {
        str(node["id"]): (
            origin_x + span_x * float(node["x"]),
            top + plot_h * float(node["y"]),
        )
        for node in nodes
    }

    actors: list[Actor] = []

    # Edges under nodes, so a node never has a line crossing its face.
    for position, (a, b) in enumerate(edges):
        ax, ay = places[a]
        bx, by = places[b]
        actors.append(
            Actor(
                id=f"edge-{position}",
                kind="rule",
                x=ax,
                y=ay,
                rotate=math.degrees(math.atan2(by - ay, bx - ax)),
                opacity=1.0 if position < base_count else 0.0,
                props={
                    "w": math.dist((ax, ay), (bx, by)),
                    "thickness": 2,
                    "fill": edge_fill,
                    "radial": True,
                },
            )
        )

    for node in nodes:
        node_id = str(node["id"])
        x, y = places[node_id]
        introduced = node.get("added_by") is not None
        actors.append(
            Actor(
                id=f"node-{node_id}",
                kind="circle",
                x=x,
                y=y,
                opacity=0.0 if introduced else 1.0,
                props={
                    "r": node_r,
                    "fill": healthy_fill,
                    "fill_opacity": 1.0,
                    "stroke": healthy_fill,
                    "stroke_width": 2,
                },
            )
        )
        # The ring is a separate actor because a colour change is not one of the
        # five properties that animate, and cross-fading is how the rest of this
        # module says "this became something else".
        actors.append(
            Actor(
                id=f"flag-{node_id}",
                kind="circle",
                x=x,
                y=y,
                opacity=0.0,
                props={
                    "r": node_r + 9,
                    "fill": damage_fill,
                    "fill_opacity": 0.0,
                    "stroke": damage_fill,
                    "stroke_width": 4,
                },
            )
        )
        if node.get("label"):
            # Labels sit on the far side of the node from the bulk of the graph:
            # above for nodes in the top half, below for the rest. In a layout
            # whose edges fan downward, that keeps names off the lines.
            above = float(node["y"]) < 0.5
            label_y = y - node_r - 26 if above else y + node_r + 9
            actors.append(
                Actor(
                    id=f"label-{node_id}",
                    kind="text",
                    x=x,
                    y=label_y,
                    opacity=0.0 if introduced else 1.0,
                    props={
                        "text": str(node["label"]),
                        "size": 15,
                        "align": "middle",
                        "fill": "text.secondary",
                        "max_width": 180,
                        # At four panels across, a 15px label lands near 4px. The
                        # panels carry the topology; the caption carries the names.
                        "panel": {"hide": True},
                    },
                )
            )

    move = float(content.get("move_seconds", DEFAULT_MOVE_SECONDS))
    dwell = float(content.get("dwell", DEFAULT_DWELL_SECONDS))

    healthy = dict(content.get("healthy") or {})
    beats: list[Beat] = []
    states: list[str] = []
    steps = [healthy, *faults] if healthy else list(faults)

    for index, step in enumerate(steps):
        assignment: dict[str, dict[str, float]] = {}
        lost_nodes = {str(item) for item in (step.get("lost_nodes") or [])}
        added_here = {
            str(node["id"]) for node in extra if node.get("added_by") == index - (1 if healthy else 0)
        }
        for node in nodes:
            node_id = str(node["id"])
            introduced = node.get("added_by") is not None
            if node_id in lost_nodes:
                visible = ghost
            elif introduced:
                visible = 1.0 if node_id in added_here else 0.0
            else:
                visible = 1.0
            assignment[f"node-{node_id}"] = {"opacity": visible}
            if node.get("label"):
                assignment[f"label-{node_id}"] = {"opacity": visible}
            assignment[f"flag-{node_id}"] = {
                "opacity": 1.0 if node_id in {str(i) for i in (step.get("flag_nodes") or [])} else 0.0
            }

        lost_edges = {resolve(edge) for edge in (step.get("lost_edges") or [])}
        added_edges = {resolve(edge) for edge in (step.get("added_edges") or [])}
        for position in range(len(edges)):
            if position in lost_edges:
                opacity = ghost
            elif position in added_edges:
                opacity = 1.0
            elif position < base_count:
                # An edge whose endpoint is gone goes with it.
                ends = edges[position]
                opacity = ghost if lost_nodes & set(ends) else 1.0
            else:
                opacity = 0.0
            assignment[f"edge-{position}"] = {"opacity": opacity}

        beats.append(
            Beat(
                at=index * (move + dwell),
                label=str(step.get("label", "")),
                caption=str(step.get("caption", "")),
                note=str(step.get("note", "")),
                ease=str(step.get("ease", "ease-in-out")),
                set=assignment,
            )
        )
        states.append(str(step.get("state", step.get("label", ""))))

    readout = [Readout(label=str(content.get("state_label", "Graph")), values=states)]
    if content.get("constant"):
        # A value that is the same in every beat is the point of some figures:
        # here, that the query keeps working no matter which fault landed.
        constant = dict(content["constant"])
        readout.append(
            Readout(
                label=str(constant.get("label", "")),
                values=[str(constant.get("value", ""))] * len(beats),
                fill=str(constant.get("fill", "text.primary")),
            )
        )

    control = Control(
        id="fault",
        label=str(content.get("axis_label", "Failure mode")),
        options=[str(step.get("label", f"Step {i + 1}")) for i, step in enumerate(steps)],
        states=[beat.set for beat in beats],
        fill=damage_fill,
        notes=[str(step.get("caption", "")) for step in steps],
        hint=str(
            content.get(
                "hint",
                "Pick a failure mode. The structure is the same in each one; "
                "only the damage moves.",
            )
        ),
    )

    return Staging(
        actors=actors,
        beats=beats,
        width=width,
        stage_height=stage_height,
        readout=readout,
        controls=[control],
    )


TEMPLATES: dict[str, Callable[[dict[str, Any]], Staging]] = {
    "overlap-continuum": _overlap_continuum,
    "radial-dial": _radial_dial,
    "sliced-wheels": _sliced_wheels,
    "propagation": _propagation,
    "fault-gallery": _fault_gallery,
}


#: What each actor kind accepts, beyond the animatable five. `inspect` prints
#: this table, so a new prop or kind is not discoverable until it is listed here.
ACTOR_PROPS = {
    "circle": "r, fill, fill_opacity, stroke, stroke_width",
    "wedge": "r, start, extent, fill, fill_opacity, stroke, stroke_width",
    "rect": "w, h, radius, fill, fill_opacity, radial, inset",
    "rule": "w, thickness, fill, radial, inset",
    "text": "text, size, bold, fill, align, max_width, offset_x, offset_y, upright",
}

#: Required content keys per built-in template, as `inspect` prints them.
TEMPLATE_KEYS = {
    "overlap-continuum": "circles{a,b}, stages[{label,overlap,size,size_a,caption,note,hide}]",
    "radial-dial": "rings[{id,label,fill,detents}], beats[{turn,by,reveal,label,caption}]",
    "sliced-wheels": (
        "wheels[{id,label,fill,slices[{name,short,overlap}]}], "
        "beats[{layout,slices,turn,by,reading}]"
    ),
    "propagation": "sides[{id,label,fill,seed,nodes,edges}], hops[], beats[{label,caption}]",
    "fault-gallery": (
        "graph{nodes,edges}, healthy{}, constant{label,value}, "
        "faults[{label,state,lost_nodes,lost_edges,added_nodes,added_edges,flag_nodes}]"
    ),
}


def template_keys(name: str) -> str:
    """Return the content keys a template reads, for `inspect`.

    A project-local template has no entry in `TEMPLATE_KEYS`, so its docstring's
    first line stands in.
    """
    if name in TEMPLATE_KEYS:
        return TEMPLATE_KEYS[name]
    doc = (TEMPLATES[name].__doc__ or "").strip()
    return doc.splitlines()[0] if doc else ""


def _actors_from_spec(content: dict[str, Any]) -> Staging:
    actors = []
    for index, raw in enumerate(content.get("actors") or []):
        if not raw.get("id") or not raw.get("kind"):
            raise SceneError(f"actors[{index}] needs both 'id' and 'kind'")
        known = {"id", "kind", "x", "y", "scale", "opacity", "rotate", "layer"}
        actors.append(
            Actor(
                id=str(raw["id"]),
                kind=str(raw["kind"]),
                x=float(raw.get("x", 0)),
                y=float(raw.get("y", 0)),
                scale=float(raw.get("scale", 1)),
                opacity=float(raw.get("opacity", 1)),
                rotate=float(raw.get("rotate", 0)),
                layer=str(raw.get("layer", "stage")),
                props={key: value for key, value in raw.items() if key not in known},
            )
        )
    seconds = float(content.get("move_seconds", DEFAULT_MOVE_SECONDS)) + float(
        content.get("dwell", DEFAULT_DWELL_SECONDS)
    )
    beats = []
    for index, raw in enumerate(content.get("beats") or []):
        beats.append(
            Beat(
                at=float(raw["at"]) if raw.get("at") is not None else index * seconds,
                caption=str(raw.get("caption", "")),
                note=str(raw.get("note", "")),
                label=str(raw.get("label", "")),
                ease=str(raw.get("ease", "ease-in-out")),
                set={
                    str(actor_id): {str(k): float(v) for k, v in (values or {}).items()}
                    for actor_id, values in (raw.get("set") or {}).items()
                },
            )
        )
    canvas = content.get("canvas") or {}
    return Staging(
        actors=actors,
        beats=beats,
        width=int(canvas.get("width", 1200)),
        stage_height=int(canvas.get("height", 470)),
        readout=_readout_from_spec(content, len(beats)),
    )


def _readout_from_spec(content: dict[str, Any], beat_count: int) -> list[Readout]:
    rows: list[Readout] = []
    for index, raw in enumerate(content.get("readout") or []):
        values = [str(value) for value in (raw.get("values") or [])]
        if len(values) != beat_count:
            raise SceneError(
                f"readout[{index}] has {len(values)} values for {beat_count} beats; "
                "a readout needs one reading per beat"
            )
        rows.append(
            Readout(
                label=str(raw.get("label", "")),
                values=values,
                fill=str(raw.get("fill", "text.primary")),
            )
        )
    return rows


def build_scene(
    content: dict[str, Any], *, title: str = "", eyebrow: str = "", footer: str = ""
) -> Scene:
    template = content.get("template")
    if template:
        if template not in TEMPLATES:
            raise SceneError(f"unknown scene template '{template}'; known: {', '.join(TEMPLATES)}")
        staging = TEMPLATES[template](content)
    else:
        staging = _actors_from_spec(content)
    if len(staging.beats) < 2:
        raise SceneError("a scene needs at least two beats; a single state is a still, not motion")
    scene = Scene(
        width=staging.width,
        stage_height=staging.stage_height,
        actors=staging.actors,
        beats=staging.beats,
        readout=staging.readout,
        controls=staging.controls,
        pair_rules=staging.pair_rules,
        hold=float(content.get("hold", DEFAULT_HOLD_SECONDS)),
        dwell=float(content.get("dwell", DEFAULT_DWELL_SECONDS)),
        title=title,
        eyebrow=eyebrow,
        footer=footer,
    )
    _tracks(scene)  # surfaces bad actor references and non-animatable properties early
    return scene
