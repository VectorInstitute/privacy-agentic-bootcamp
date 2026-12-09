"""Pillow drawing helpers shared by every artifact family."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from .theme import (
    SCRIM_STOPS,
    LATTICE_COLS,
    LATTICE_ROWS,
    font,
    ground_colours,
    ground_enabled,
    ground_ink,
    lattice_cell,
    lattice_seed,
    rgb,
)

from . import theme

# Animations are finite by default: a reader cannot pause a looping image,
# so the sequence plays once and holds on a complete final frame.


# ------------------------------------------------------------- device scale
#
# Renderers work in logical pixels (see `theme.LOGICAL_WIDTH`). These wrappers
# are the only place logical becomes device: images are allocated at device
# size, draw calls and pastes scale their coordinates, and text measurement
# comes back in logical units. At SCALE 1 every call passes through unchanged,
# so output is byte-identical to drawing on Pillow directly.


def _s(value):
    """Scale a coordinate, a coordinate sequence, or a nested list of them."""
    scale = theme.SCALE
    if scale == 1.0:
        return value
    if isinstance(value, (int, float)):
        return value * scale
    return type(value)(_s(item) for item in value) if isinstance(value, tuple) else [
        _s(item) for item in value
    ]


def _stroke(width):
    return width if theme.SCALE == 1.0 or not width else max(1, round(width * theme.SCALE))


def device_size(width: float, height: float) -> tuple[int, int]:
    """Device pixels for a logical size."""
    if theme.SCALE == 1.0:
        return (int(width), int(height))
    return (max(1, round(width * theme.SCALE)), max(1, round(height * theme.SCALE)))


def logical(value: float) -> float:
    """Logical pixels for a device measurement, such as an image's width."""
    return value if theme.SCALE == 1.0 else value / theme.SCALE


def new_image(mode: str, size: tuple[float, float], colour=0) -> Image.Image:
    """`Image.new` at the device size of a logical `size`."""
    return Image.new(mode, device_size(*size), colour)


def paste(base: Image.Image, tile: Image.Image, xy, mask=None) -> None:
    """`base.paste` with a logical offset."""
    x, y = xy
    if theme.SCALE != 1.0:
        x, y = round(x * theme.SCALE), round(y * theme.SCALE)
    base.paste(tile, (int(x), int(y)), mask)


class ScaledDraw:
    """`ImageDraw.Draw` that takes logical coordinates."""

    def __init__(self, image: Image.Image) -> None:
        self._draw = ImageDraw.Draw(image)

    def text(self, xy, text, **kwargs):
        return self._draw.text(_s(xy), text, **kwargs)

    def textlength(self, text, font=None, **kwargs) -> float:
        return logical(self._draw.textlength(text, font=font, **kwargs))

    def line(self, xy, fill=None, width=0, **kwargs):
        return self._draw.line(_s(xy), fill=fill, width=_stroke(width), **kwargs)

    def rectangle(self, xy, fill=None, outline=None, width=1):
        return self._draw.rectangle(_s(xy), fill=fill, outline=outline, width=_stroke(width))

    def rounded_rectangle(self, xy, radius=0, fill=None, outline=None, width=1, **kwargs):
        return self._draw.rounded_rectangle(
            _s(xy), radius=_s(radius), fill=fill, outline=outline, width=_stroke(width), **kwargs
        )

    def ellipse(self, xy, fill=None, outline=None, width=1):
        return self._draw.ellipse(_s(xy), fill=fill, outline=outline, width=_stroke(width))

    def polygon(self, xy, fill=None, outline=None, width=1):
        return self._draw.polygon(_s(xy), fill=fill, outline=outline, width=_stroke(width))

    def pieslice(self, xy, start, end, fill=None, outline=None, width=1):
        return self._draw.pieslice(
            _s(xy), start, end, fill=fill, outline=outline, width=_stroke(width)
        )

    def arc(self, xy, start, end, fill=None, width=1):
        return self._draw.arc(_s(xy), start, end, fill=fill, width=_stroke(width))


def crop(image: Image.Image, box) -> Image.Image:
    """`image.crop` with a logical box."""
    if theme.SCALE == 1.0:
        return image.crop(box)
    return image.crop(tuple(round(v * theme.SCALE) for v in box))


def draw_on(image: Image.Image) -> ScaledDraw:
    return ScaledDraw(image)


def measuring_draw() -> ScaledDraw:
    """A draw object for measuring text, with nothing to draw on."""
    return ScaledDraw(Image.new("RGB", (1, 1)))


def _hex_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _diagonal_gradient(width: int, height: int) -> Image.Image:
    """135deg linear gradient (top-left colour A to bottom-right colour B)."""
    a, b = ground_colours()
    ra, ga, ba = _hex_rgb(a)
    rb, gb, bb = _hex_rgb(b)
    total = max(1, width + height - 2)
    data = bytearray(width * height * 3)
    i = 0
    for y in range(height):
        for x in range(width):
            t = (x + y) / total
            data[i] = round(ra + (rb - ra) * t)
            data[i + 1] = round(ga + (gb - ga) * t)
            data[i + 2] = round(ba + (bb - ba) * t)
            i += 3
    return Image.frombytes("RGB", (width, height), bytes(data))


def _lattice_layer(width: int, height: int, alpha: int = 30, cell: int | None = None) -> Image.Image:
    """White pixel-lattice cells over transparency, for a soft-light-like veil.

    Sizes are device pixels; `cell` defaults to the cell for that size.
    """
    cell = cell or lattice_cell(width, height)
    layer = Image.new("RGBA", (width, height), (255, 255, 255, 0))
    draw = ImageDraw.Draw(layer)
    for tx in range(-1, width // (cell * LATTICE_COLS) + 2):
        for ty in range(-1, height // (cell * LATTICE_ROWS) + 2):
            ox, oy = tx * cell * LATTICE_COLS, ty * cell * LATTICE_ROWS
            for cx, cy in lattice_seed():
                x0 = ox + cx * cell
                y0 = oy + cy * cell
                draw.rectangle((x0, y0, x0 + cell - 1, y0 + cell - 1), fill=(255, 255, 255, alpha))
    return layer


def _scrim_layer(width: int, height: int) -> Image.Image:
    """Vertical ink scrim: dark at top and bottom, clear through the middle."""
    r, g, b = _hex_rgb(ground_ink())
    layer = Image.new("RGBA", (width, height), (r, g, b, 0))
    draw = ImageDraw.Draw(layer)
    for y in range(height):
        t = y / max(1, height - 1)
        if t <= SCRIM_STOPS[1][0]:
            span = SCRIM_STOPS[1][0]
            alpha = SCRIM_STOPS[0][1] + (SCRIM_STOPS[1][1] - SCRIM_STOPS[0][1]) * (t / span)
        else:
            lo, hi = SCRIM_STOPS[1][0], SCRIM_STOPS[2][0]
            alpha = SCRIM_STOPS[1][1] + (SCRIM_STOPS[2][1] - SCRIM_STOPS[1][1]) * ((t - lo) / (hi - lo))
        draw.line((0, y, width, y), fill=(r, g, b, round(alpha * 255)))
    return layer


def _device_cell(width: int, height: int) -> int:
    """The lattice cell for a logical size, in device pixels."""
    cell = lattice_cell(width, height)
    return cell if theme.SCALE == 1.0 else max(1, round(cell * theme.SCALE))


def header_ground(width: int, height: int) -> Image.Image:
    """The header ground at a logical size: fluid gradient, pixel lattice, and scrim."""
    # A copy: callers draw on the ground, and the cached original must stay clean.
    return _header_ground(*device_size(width, height), _device_cell(width, height)).copy()


@lru_cache(maxsize=24)
def _header_ground(width: int, height: int, cell: int) -> Image.Image:
    image = _diagonal_gradient(width, height).convert("RGBA")
    image = Image.alpha_composite(image, _lattice_layer(width, height, cell=cell))
    image = Image.alpha_composite(image, _scrim_layer(width, height))
    return image.convert("RGB")


def figure_ground(width: int, height: int) -> Image.Image:
    """A quiet ground for figures: the brand lattice on one flat surface.

    Not the header ground. A gradient that sweeps corner to corner is a hero
    device, and it fails as a ground for data for two measurable reasons.

    The same element lands on a different colour depending where it sits: in a
    four-panel figure the first panel sat on (112, 61, 198) and the fourth on
    (33, 150, 209), so four instances of one component stopped looking like one
    component.

    Worse, the two accents that carry meaning are the same two hues as the
    gradient's endpoints, so each one disappeared at one end of its own figure:
    `accent.support` measured 1.01:1 against the purple end and `accent.primary`
    1.49:1 against the cyan. Hue cannot encode anything when the background is
    already using it.

    The lattice stays, at a lower alpha, because it is a texture rather than a
    colour and it carries the brand without competing.
    """
    size = device_size(width, height)
    base = Image.new("RGBA", size, rgb("surface.page") + (255,))
    layer = _lattice_layer(*size, alpha=10, cell=_device_cell(width, height))
    return Image.alpha_composite(base, layer).convert("RGB")


def new_canvas(width: int, height: int, *, fill: str = "surface.page") -> Image.Image:
    """A blank figure canvas at a logical size."""
    if fill == "surface.page" and ground_enabled():
        return figure_ground(width, height)
    return new_image("RGB", (width, height), rgb(fill))


def text_width(draw: ImageDraw.ImageDraw, text: str, typeface: ImageFont.ImageFont) -> float:
    return draw.textlength(text, font=typeface)


def wrap(
    draw: ImageDraw.ImageDraw,
    text: str,
    typeface: ImageFont.ImageFont,
    max_width: float,
) -> list[str]:
    lines: list[str] = []
    for paragraph in text.split("\n"):
        words = paragraph.split()
        if not words:
            lines.append("")
            continue
        current = words[0]
        for word in words[1:]:
            candidate = f"{current} {word}"
            if text_width(draw, candidate, typeface) <= max_width:
                current = candidate
            else:
                lines.append(current)
                current = word
        lines.append(current)
    return lines


def draw_text_block(
    draw: ImageDraw.ImageDraw,
    text: str,
    *,
    xy: tuple[int, int],
    max_width: float,
    size: int,
    bold: bool = False,
    colour: str = "text.primary",
    line_spacing: float = 1.38,
    max_lines: int | None = None,
) -> int:
    """Draw wrapped text and return the y coordinate below the last line."""
    typeface = font(size, bold=bold)
    lines = wrap(draw, text, typeface, max_width)
    if max_lines is not None and len(lines) > max_lines:
        lines = lines[:max_lines]
        if lines:
            lines[-1] = lines[-1].rstrip(" .,;:") + "…"
    x, y = xy
    step = int(size * line_spacing)
    for line in lines:
        draw.text((x, y), line, font=typeface, fill=rgb(colour))
        y += step
    return y


def rounded_panel(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    *,
    fill: str = "surface.card",
    outline: str | None = "line.rule",
    width: int = 1,
    radius: int = 10,
) -> None:
    draw.rounded_rectangle(
        box,
        radius=radius,
        fill=rgb(fill),
        outline=rgb(outline) if outline else None,
        width=width,
    )


def accent_bar(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    *,
    colour: str = "accent.primary",
) -> None:
    draw.rectangle(box, fill=rgb(colour))


def save_png(image: Image.Image, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path, format="PNG", optimize=True)
    return path


def save_motion(
    frames: list[Image.Image], path: Path, *, fps: int = 10, final_ms: int = 3200
) -> Path:
    """Write a continuously sampled animation as a finite WebP fallback.

    Lossy at high quality: a tweened scene runs to a few hundred frames and the
    SVG is the primary asset, so file size matters more than pixel fidelity here.
    """
    if len(frames) < 2:
        raise ValueError("motion requires at least two frames")
    sizes = {frame.size for frame in frames}
    if len(sizes) != 1:
        raise ValueError(f"animation frames must share one size, got {sorted(sizes)}")
    durations = [max(1, round(1000 / fps))] * len(frames)
    durations[-1] = final_ms
    path.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        path,
        format="WEBP",
        save_all=True,
        append_images=frames[1:],
        duration=durations,
        loop=1,
        lossless=False,
        quality=88,
        method=4,
    )
    return path


def contact_sheet(frames: list[Image.Image], *, columns: int = 4, gap: int = 16) -> Image.Image:
    if not frames:
        raise ValueError("contact sheet requires at least one frame")
    scale = 520 / frames[0].width
    thumbs = [
        frame.resize((520, max(1, int(frame.height * scale))), Image.LANCZOS) for frame in frames
    ]
    columns = min(columns, len(thumbs))
    rows = (len(thumbs) + columns - 1) // columns
    cell_w, cell_h = thumbs[0].size
    sheet = Image.new(
        "RGB",
        (columns * cell_w + gap * (columns + 1), rows * cell_h + gap * (rows + 1)),
        rgb("surface.muted"),
    )
    for index, thumb in enumerate(thumbs):
        row, column = divmod(index, columns)
        sheet.paste(
            thumb,
            (gap + column * (cell_w + gap), gap + row * (cell_h + gap)),
        )
    return sheet
