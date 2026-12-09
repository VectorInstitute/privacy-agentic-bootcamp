"""Artifact families.

Each family turns one validated spec into a still image, a set of named states,
and a text alternative. Motion is not universal: a family declares whether it has
anything to animate, and most do not. Stepping a highlight through a static layout
is not an animation, it is the still played slowly, so those families ship a still
and an interactive component instead.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Callable

from PIL import Image, ImageDraw

from . import motion
from .imaging import (
    accent_bar,
    crop,
    device_size,
    draw_on,
    draw_text_block,
    logical,
    new_canvas,
    paste,
    rounded_panel,
    measuring_draw,
    text_width,
    wrap,
)
from .spec import Artifact
from .theme import font, rgb, text_token

#: Logical canvas width; `theme.SCALE` maps it to the device width.
WIDTH = 1200
PAD = 44

FORM_LABELS = {
    "decision-surface": "Decision surface",
    "stage-flow": "Stage flow",
    "comparison-callback": "Comparison callback",
    "scene": "Animated scene",
    "component": "Interactive component",
}

EVIDENCE_LABELS = {
    "measured": "Measured result",
    "sourced": "Sourced from published work",
    "illustrative": "Illustrative system design",
}

#: Statuses that earn a stamp on the figure itself. `illustrative` is the default
#: status, so stamping it labels every figure with the absence of a claim, which
#: is noise the reader learns to skip. A figure that does carry measurements or
#: cites published work says so, because there the provenance is the point.
FOOTER_STATUSES = ("measured", "sourced")


def evidence_footer(artifact: Artifact) -> str:
    """The provenance stamp for a figure, empty when there is no claim to source."""
    if artifact.evidence.status not in FOOTER_STATUSES:
        return ""
    return EVIDENCE_LABELS.get(artifact.evidence.status, artifact.evidence.status)


@dataclass
class Family:
    name: str
    validate: Callable[[Artifact], list[str]]
    states: Callable[[Artifact], list[dict[str, str]]]
    still: Callable[[Artifact], Image.Image]
    text_alternative: Callable[[Artifact], str]
    #: Which asset the reader is meant to meet first. The still is still the
    #: reduction everything else must survive down to.
    authoritative: str = "still"
    #: Families that have a transformation to show. Only these produce frames.
    motion: bool = False
    frames: Callable[[Artifact], list[Image.Image]] | None = None
    svg: Callable[[Artifact], str] | None = None
    #: How the family builds a component, if it can. ``choice`` is the discrete
    #: runtime (`component/choice.py` and `web/kit/choice.js`); ``scene`` is the
    #: `scene_component.py` path (controls pre-baked into CSS rules); ``kit`` is
    #: the continuous-parameter runtime. ``None`` means the family has no
    #: interactive form at all.
    component: str | None = None
    #: The highest interaction rung the family can reach. See the ladder in
    #: SKILL.md: 0 nothing, 1 attention, 2 a comparison, 3 a continuous
    #: parameter, 4 the reader's own situation, 5 an input.
    max_rung: int = 0


# --------------------------------------------------------------------------- shared


def _title(artifact: Artifact) -> str:
    return str(artifact.content.get("title") or artifact.question or artifact.id)


def _caption_chip(
    draw: ImageDraw.ImageDraw,
    *,
    x: int,
    y: int,
    width: int,
    label: str,
    caption: str,
    note: str = "",
    caption_size: int = 24,
    note_size: int = 20,
    min_height: int = 0,
) -> int:
    """Draw a panel's label, caption, and note on a dark chip over the ground.

    Captions written directly on a generative gradient read badly. The scrim
    clears the middle band where they sit, and the brightest corner of the
    ground is exactly where the caption text lands; a muted colour there is
    below the legibility floor. Putting the copy on its own dark surface keeps
    the gradient as a backdrop without letting it decide the text's contrast.
    """
    scratch = measuring_draw()
    ty = y
    if label:
        ty += _block_height(label, width, scratch, 24, bold=True)
    if caption:
        ty += BLOCK_GAP + _block_height(caption, width, scratch, caption_size)
    if note:
        ty += BLOCK_GAP + _block_height(note, width, scratch, note_size)
    # A row of chips shares the height of its tallest, so the small multiples sit
    # on one baseline instead of a ragged edge. Each chip still hugs its own text
    # when it is drawn alone.
    bottom = max(ty + 8, y - 8 + min_height)
    chip = (x - 14, y - 8, x + width + 14, bottom)
    rounded_panel(draw, chip, fill="surface.page", outline="line.rule", width=1, radius=12)
    ty = y
    if label:
        ty = draw_text_block(
            draw, label, xy=(x, ty), max_width=width, size=24, bold=True, colour="accent.secondary"
        )
        ty += 4
    if caption:
        ty = draw_text_block(draw, caption, xy=(x, ty), max_width=width, size=caption_size)
    if note:
        draw_text_block(
            draw, note, xy=(x, ty + 4), max_width=width, size=note_size, colour="text.secondary"
        )
    return ty


def _draw_header(draw: ImageDraw.ImageDraw, artifact: Artifact) -> int:
    # Draws nothing. The article page prints "Figure N." and the caption
    # directly beneath the image, so a headline inside the image rendered the
    # same words twice. The title stays in the text alternative and in the
    # asset metadata.
    return PAD


#: Floor for body copy on a 1200px canvas. At DOCX width (~6.2") each canvas
#: pixel becomes ~0.37pt, so 24px is only ~9pt in the review document.
MIN_BODY_PX = 24
MIN_TITLE_PX = 36
DOCX_FIGURE_WIDTH_IN = 6.2
CANVAS_WIDTH_PX = WIDTH


def effective_docx_pt(canvas_px: float) -> float:
    """Point size a canvas pixel becomes when the still is dropped into the DOCX."""
    return canvas_px * (DOCX_FIGURE_WIDTH_IN * 72.0) / CANVAS_WIDTH_PX


def legibility_findings(sizes: dict[str, int]) -> list[str]:
    """Blocking findings when rendered text would be illegible in the DOCX."""
    findings: list[str] = []
    for name, size in sizes.items():
        points = effective_docx_pt(size)
        floor = MIN_TITLE_PX if "title" in name else MIN_BODY_PX
        if size < floor:
            findings.append(
                f"{name} is {size}px on the canvas (~{points:.1f}pt in the DOCX); "
                f"minimum is {floor}px so figure text stays readable in review"
            )
    return findings


def _draw_footer(draw: ImageDraw.ImageDraw, artifact: Artifact, y: int) -> None:
    label = evidence_footer(artifact)
    if not label:
        return
    draw.line((PAD, y, WIDTH - PAD, y), fill=rgb("line.rule"), width=1)
    draw_text_block(
        draw,
        label,
        xy=(PAD, y + 14),
        max_width=WIDTH - 2 * PAD,
        size=14,
        colour="text.secondary",
    )


def _evidence_dot(draw: ImageDraw.ImageDraw, xy: tuple[int, int], status: str) -> None:
    colour = f"evidence.{status}" if status in EVIDENCE_LABELS else "text.secondary"
    x, y = xy
    draw.ellipse((x, y, x + 10, y + 10), fill=rgb(colour))


# --------------------------------------------------------------- decision surface


def _decision_axes(artifact: Artifact) -> tuple[dict[str, Any], dict[str, Any]]:
    axes = artifact.content.get("axes") or {}
    return axes.get("x") or {}, axes.get("y") or {}


def _decision_cells(artifact: Artifact) -> list[dict[str, Any]]:
    return list(artifact.content.get("cells") or [])


def _validate_decision(artifact: Artifact) -> list[str]:
    problems: list[str] = []
    x_axis, y_axis = _decision_axes(artifact)
    x_values = list(x_axis.get("values") or [])
    y_values = list(y_axis.get("values") or [])
    if not x_values or not y_values:
        problems.append("content.axes.x.values and content.axes.y.values are required")
        return problems
    if not x_axis.get("label") or not y_axis.get("label"):
        problems.append("content.axes.x.label and content.axes.y.label are required")

    problems.extend(
        legibility_findings(
            {
                "decision-surface title": 36,
                "decision-surface axis label": 24,
                "decision-surface cell recommendation": 24,
                "decision-surface cell rationale": 24,
            }
        )
    )

    # Two things this layout truncates silently, both measured against the same
    # constants the renderer draws with.
    scratch = measuring_draw()
    label_room = DECISION_ROW_LABEL_W - 14
    label_face = font(DECISION_LABEL_PX, bold=True)
    for value in y_values:
        for token in str(value).split():
            width = text_width(scratch, token, label_face)
            if width > label_room:
                problems.append(
                    f"content.axes.y value '{value}' contains '{token}', which is "
                    f"{width:.0f}px at {DECISION_LABEL_PX}px bold and the row label "
                    f"column is {label_room}px. `wrap` does not hyphenate, so it would "
                    f"be drawn over the first column of cells. Fix: shorten the value"
                )

    # Must match `_decision_image` exactly: the card is inset 6px inside the
    # column on each side and the text is inset a further 14px, so the text box
    # is col_w - 40. Measuring against col_w - 28 passed a cell that the renderer
    # then truncated, which is the one way a check like this can be worse than
    # having none.
    col_w = (WIDTH - PAD - (PAD + DECISION_ROW_LABEL_W)) // max(1, len(x_values))
    column_room = col_w - 40
    # The grid no longer prints the rationale, so only the recommendation has to
    # fit a cell. The rationale is checked against the detail panel instead,
    # which is the full content width and has room for a sentence.
    for index, cell in enumerate(_decision_cells(artifact)):
        lines = wrap(
            measuring_draw(),
            str(cell.get("recommendation", "")),
            font(24, bold=True),
            column_room,
        )
        if len(lines) > 3:
            problems.append(
                f"content.cells[{index}] recommendation needs {len(lines)} lines in a "
                f"{column_room}px cell and there is room for 3. It is a verdict, not a "
                f"sentence: cut it to about six words."
            )

    cells = _decision_cells(artifact)
    provided = {(str(cell.get("x")), str(cell.get("y"))) for cell in cells}
    for y_value in y_values:
        for x_value in x_values:
            if (str(x_value), str(y_value)) not in provided:
                problems.append(f"content.cells is missing the cell x='{x_value}', y='{y_value}'")
    for index, cell in enumerate(cells):
        if not cell.get("recommendation"):
            problems.append(f"content.cells[{index}].recommendation is required")
        if not cell.get("rationale"):
            problems.append(f"content.cells[{index}].rationale is required")
    return problems


def _decision_order(artifact: Artifact) -> list[dict[str, Any]]:
    x_axis, y_axis = _decision_axes(artifact)
    lookup = {(str(c.get("x")), str(c.get("y"))): c for c in _decision_cells(artifact)}
    ordered: list[dict[str, Any]] = []
    for y_value in y_axis.get("values") or []:
        for x_value in x_axis.get("values") or []:
            cell = lookup.get((str(x_value), str(y_value)))
            if cell:
                ordered.append(cell)
    return ordered


def _decision_states(artifact: Artifact) -> list[dict[str, str]]:
    x_axis, y_axis = _decision_axes(artifact)
    return [
        {
            "id": f"{_slug(cell.get('y'))}--{_slug(cell.get('x'))}",
            "label": f"{y_axis.get('label', 'y')}: {cell.get('y')} · "
            f"{x_axis.get('label', 'x')}: {cell.get('x')}",
            "description": str(cell.get("recommendation", "")),
        }
        for cell in _decision_order(artifact)
    ]


def _slug(value: Any) -> str:
    return "".join(ch.lower() if ch.isalnum() else "-" for ch in str(value)).strip("-")


#: Decision-surface geometry. Validation measures against these so the check and
#: the renderer cannot disagree about what fits. 170 was too narrow to hold
#: "Cross-referenced" as one token at 24px bold (183px), and `wrap` does not
#: hyphenate, so the word simply drew over the first column of cards.
# Sized against Open Sans, the brand face. The previous 208 was calibrated
# while Open Sans was missing locally and the renderer fell back to Lato,
# which is narrower, so a row label that fitted in testing overflowed once
# the real face was installed.
DECISION_ROW_LABEL_W = 228
DECISION_LABEL_PX = 24
DECISION_RATIONALE_LINES = 6


def _decision_image(artifact: Artifact, selected: int | None) -> Image.Image:
    x_axis, y_axis = _decision_axes(artifact)
    x_values = [str(v) for v in x_axis.get("values") or []]
    y_values = [str(v) for v in y_axis.get("values") or []]
    ordered = _decision_order(artifact)

    row_label_w = DECISION_ROW_LABEL_W
    grid_x = PAD + row_label_w
    grid_w = WIDTH - PAD - grid_x
    col_w = grid_w // max(1, len(x_values))
    # The grid carries the verdict and nothing else. Nine cells of rationale is
    # nine paragraphs in boxes, which restates the section it sits in and makes
    # the one thing the figure is for, the shape of the recommendation across
    # two axes, the hardest thing to see. The rationale is a sentence the reader
    # gets by selecting a cell, and the prose beside the figure already argues it.
    # Tall enough for the longest verdict (up to the three lines it may use):
    # a fixed height printed a third line across the cell's bottom border.
    measure = measuring_draw()
    longest = max(
        (
            min(3, len(wrap(measure, str(cell.get("recommendation", "")),
                            font(24, bold=True), col_w - 12 - 28)))
            for cell in ordered
        ),
        default=1,
    )
    cell_h = max(122 if selected is None else 180, 46 + int(24 * 1.38) * longest)
    detail_h = 0 if selected is None else 220

    height = PAD + 140 + 52 + cell_h * len(y_values) + detail_h + 70
    image = new_canvas(WIDTH, height)
    draw = draw_on(image)
    y = _draw_header(draw, artifact)

    draw_text_block(
        draw,
        x_axis.get("label", ""),
        xy=(grid_x, y),
        max_width=grid_w,
        size=24,
        bold=True,
        colour="text.secondary",
    )
    draw_text_block(
        draw,
        y_axis.get("label", ""),
        xy=(PAD, y),
        max_width=row_label_w - 10,
        size=24,
        bold=True,
        colour="text.secondary",
    )
    y += 34

    for index, x_value in enumerate(x_values):
        draw_text_block(
            draw,
            x_value,
            xy=(grid_x + index * col_w + 12, y),
            max_width=col_w - 24,
            size=24,
            bold=True,
        )
    y += 44

    for row, y_value in enumerate(y_values):
        draw_text_block(
            draw,
            y_value,
            xy=(PAD, y + 16),
            max_width=row_label_w - 14,
            size=24,
            bold=True,
        )
        for column in range(len(x_values)):
            index = row * len(x_values) + column
            if index >= len(ordered):
                continue
            cell = ordered[index]
            box = (
                grid_x + column * col_w + 6,
                y + 4,
                grid_x + (column + 1) * col_w - 6,
                y + cell_h - 10,
            )
            active = selected == index
            rounded_panel(
                draw,
                box,
                fill="surface.selected" if active else "surface.card",
                outline="accent.primary" if active else "line.rule",
                width=2 if active else 1,
            )
            text_colour = "text.inverse" if active else "text.primary"
            inner_x = box[0] + 14
            inner_w = box[2] - box[0] - 28
            inner_y = draw_text_block(
                draw,
                str(cell.get("recommendation", "")),
                xy=(inner_x, box[1] + 16),
                max_width=inner_w,
                size=24,
                bold=True,
                colour=text_colour,
                max_lines=3,
            )

        y += cell_h

    if selected is not None and 0 <= selected < len(ordered):
        cell = ordered[selected]
        box = (PAD, y + 6, WIDTH - PAD, y + detail_h - 16)
        rounded_panel(draw, box, fill="surface.muted", outline="line.rule")
        inner_x = PAD + 18
        inner_w = WIDTH - 2 * PAD - 36
        inner_y = draw_text_block(
            draw,
            f"{y_axis.get('label', '')}: {cell.get('y')}  ·  "
            f"{x_axis.get('label', '')}: {cell.get('x')}",
            xy=(inner_x, box[1] + 16),
            max_width=inner_w,
            size=18,
            bold=True,
            colour="accent.secondary",
        )
        inner_y = draw_text_block(
            draw,
            str(cell.get("rationale", "")),
            xy=(inner_x, inner_y + 6),
            max_width=inner_w,
            size=18,
            max_lines=3,
        )
        if cell.get("evidence"):
            _evidence_dot(draw, (inner_x, inner_y + 12), artifact.evidence.status)
            draw_text_block(
                draw,
                str(cell["evidence"]),
                xy=(inner_x + 18, inner_y + 6),
                max_width=inner_w - 18,
                size=16,
                colour="text.secondary",
                max_lines=2,
            )
        y += detail_h

    _draw_footer(draw, artifact, y + 8)
    return image


def _decision_still(artifact: Artifact) -> Image.Image:
    return _decision_image(artifact, None)


def _decision_text(artifact: Artifact) -> str:
    x_axis, y_axis = _decision_axes(artifact)
    lines = [f"{_title(artifact)}.", ""]
    for cell in _decision_order(artifact):
        lines.append(
            f"- {y_axis.get('label', 'y')} {cell.get('y')}, "
            f"{x_axis.get('label', 'x')} {cell.get('x')}: "
            f"{cell.get('recommendation')}. {cell.get('rationale')}"
            + (f" Evidence: {cell['evidence']}" if cell.get("evidence") else "")
        )
    return "\n".join(lines)


# -------------------------------------------------------------------- stage flow


def _stages(artifact: Artifact) -> list[dict[str, Any]]:
    return list(artifact.content.get("stages") or [])


def _validate_stage_flow(artifact: Artifact) -> list[str]:
    problems: list[str] = []
    stages = _stages(artifact)
    if len(stages) < 2:
        problems.append("content.stages requires at least two stages")
    if len(stages) > 6:
        problems.append("content.stages supports at most six stages; split the artifact")
    for index, stage in enumerate(stages):
        if not stage.get("label"):
            problems.append(f"content.stages[{index}].label is required")
        if not stage.get("summary"):
            problems.append(f"content.stages[{index}].summary is required")
    problems.extend(
        legibility_findings(
            {
                "stage-flow title": 36,
                "stage-flow stage label": 24,
                "stage-flow stage summary": 24,
            }
        )
    )
    # The ring layout puts each summary in a fixed-width card. Measure what will
    # actually wrap there rather than trusting the sentence to be short: silent
    # truncation is the failure this catches, and an ellipsis in a six-card ring
    # is six cards that say nothing.
    if bool(artifact.content.get("loop")) and 2 < len(stages) <= 6:
        scratch = measuring_draw()
        room = RING_CARD_W - 2 * RING_CARD_PAD
        typeface = font(RING_SUMMARY_PX)
        for index, stage in enumerate(stages):
            summary = str(stage.get("summary", ""))
            lines = wrap(scratch, summary, typeface, room)
            if len(lines) > RING_SUMMARY_LINES:
                problems.append(
                    f"content.stages[{index}].summary needs {len(lines)} lines in the "
                    f"ring card and there is room for {RING_SUMMARY_LINES} "
                    f"({room}px at {RING_SUMMARY_PX}px): {summary!r}. It would be drawn "
                    f"truncated. Fix: shorten it to about "
                    f"{RING_SUMMARY_LINES * len(lines[0])} characters, or move the "
                    f"detail into `detail:` where the selected card shows it in full"
                )
    return problems


def _stage_states(artifact: Artifact) -> list[dict[str, str]]:
    return [
        {
            "id": _slug(stage.get("label")),
            "label": str(stage.get("label", "")),
            "description": str(stage.get("summary", "")),
        }
        for stage in _stages(artifact)
    ]


def _stage_image(artifact: Artifact, active: int | None) -> Image.Image:
    stages = _stages(artifact)
    count = max(1, len(stages))
    loop = bool(artifact.content.get("loop"))
    loop_label = str(artifact.content.get("loop_label") or "").strip()
    if loop and count > 2:
        return _stage_ring_image(artifact, stages, active, loop_label)

    gap = 16
    arrow = 22
    card_w = (WIDTH - 2 * PAD - (count - 1) * (gap + arrow)) // count
    card_h = 340 if active is None else 240
    detail_h = 0 if active is None else 200

    # `loop: true` draws the return edge from the last position to the first.
    # Without it a cycle renders as a straight pipeline, which says the opposite
    # of what a lifecycle claims: that the last step feeds the first. Prose is at
    # its worst describing a cycle, so a figure that flattens one has thrown away
    # the reason it exists.
    loop_h = 58 if loop else 0

    height = PAD + 140 + card_h + loop_h + detail_h + 70
    image = new_canvas(WIDTH, height)
    draw = draw_on(image)
    y = _draw_header(draw, artifact)

    for index, stage in enumerate(stages):
        x0 = PAD + index * (card_w + gap + arrow)
        box = (x0, y, x0 + card_w, y + card_h - 12)
        selected = active == index
        muted = active is not None and not selected
        rounded_panel(
            draw,
            box,
            fill="surface.card" if not selected else "surface.selected",
            outline="accent.primary" if selected else "line.rule",
            width=2 if selected else 1,
        )
        text_colour = (
            "text.inverse" if selected else ("text.secondary" if muted else "text.primary")
        )
        inner_x = x0 + 14
        inner_w = card_w - 28
        draw_text_block(
            draw,
            f"{index + 1}",
            xy=(inner_x, box[1] + 14),
            max_width=inner_w,
            size=22,
            bold=True,
            colour="text.inverse" if selected else "accent.primary",
        )
        inner_y = draw_text_block(
            draw,
            str(stage.get("label", "")),
            xy=(inner_x, box[1] + 46),
            max_width=inner_w,
            size=24,
            bold=True,
            colour=text_colour,
            max_lines=2,
        )
        inner_y = draw_text_block(
            draw,
            str(stage.get("summary", "")),
            xy=(inner_x, inner_y + 10),
            max_width=inner_w,
            size=24,
            colour="text.inverse" if selected else "text.secondary",
            max_lines=5,
        )
        if stage.get("meta"):
            draw_text_block(
                draw,
                str(stage["meta"]),
                xy=(inner_x, box[3] - 30),
                max_width=inner_w,
                size=16,
                bold=True,
                colour="text.inverse" if selected else "accent.secondary",
                max_lines=1,
            )
        if index < count - 1:
            ax = x0 + card_w + gap // 2
            ay = y + (card_h - 12) // 2
            draw.line((ax, ay, ax + arrow, ay), fill=rgb("line.rule"), width=2)
            draw.polygon(
                [(ax + arrow, ay), (ax + arrow - 7, ay - 5), (ax + arrow - 7, ay + 5)],
                fill=rgb("line.rule"),
            )

    if loop and count > 1:
        # Down from under the last card, back along the row, and up into the
        # first. Drawn beneath the cards rather than over them so it reads as a
        # return path and not as another stage.
        top = y + card_h - 12
        bottom = top + loop_h - 20
        last_x = PAD + (count - 1) * (card_w + gap + arrow) + card_w // 2
        first_x = PAD + card_w // 2
        colour = rgb("accent.primary")
        draw.line((last_x, top, last_x, bottom), fill=colour, width=2)
        draw.line((last_x, bottom, first_x, bottom), fill=colour, width=2)
        draw.line((first_x, bottom, first_x, top), fill=colour, width=2)
        draw.polygon(
            [(first_x, top), (first_x - 5, top + 9), (first_x + 5, top + 9)],
            fill=colour,
        )
        if loop_label:
            draw_text_block(
                draw,
                loop_label,
                xy=(first_x + 16, bottom - 26),
                max_width=last_x - first_x - 32,
                size=20,
                bold=True,
                colour=text_token("accent.primary"),
                max_lines=1,
            )

    y += card_h + loop_h

    if active is not None and 0 <= active < len(stages):
        stage = stages[active]
        box = (PAD, y + 6, WIDTH - PAD, y + detail_h - 16)
        rounded_panel(draw, box, fill="surface.muted", outline="line.rule")
        inner_x = PAD + 18
        inner_w = WIDTH - 2 * PAD - 36
        inner_y = draw_text_block(
            draw,
            str(stage.get("label", "")),
            xy=(inner_x, box[1] + 16),
            max_width=inner_w,
            size=15,
            bold=True,
            colour="accent.secondary",
        )
        draw_text_block(
            draw,
            str(stage.get("detail") or stage.get("summary", "")),
            xy=(inner_x, inner_y + 6),
            max_width=inner_w,
            size=15,
            max_lines=4,
        )
        y += detail_h

    _draw_footer(draw, artifact, y + 8)
    return image


#: Ring-layout card geometry. Validation measures against these, so the check and
#: the renderer cannot disagree about what fits.
RING_CARD_W = 216
RING_CARD_PAD = 14
RING_SUMMARY_PX = 20
RING_SUMMARY_LINES = 2


def _stage_ring_image(
    artifact: Artifact, stages: list[dict[str, Any]], active: int | None, loop_label: str
) -> Image.Image:
    """A cycle drawn as a cycle: the stages sit around a ring.

    A lifecycle that closes is a shape, and the shape is the claim. The straight
    layout plus a return edge says "pipeline, then back"; a ring says the last
    step feeds the first without needing the prose to. Six or fewer stages sit
    on the circumference, arrows run the circle between them, and the closing
    arrow is the one accent-coloured segment, so the loop reads at a glance.
    """
    count = len(stages)
    card_w, card_h = RING_CARD_W, 172
    radius = 276
    detail_h = 200 if active is not None else 0

    # The header height is measured on a scratch draw so the ring can sit
    # directly beneath it without guessing.
    probe = measuring_draw()
    header_y = _draw_header(probe, artifact)
    cx = WIDTH // 2
    cy = header_y + radius + card_h // 2 + 24
    height = cy + radius + card_h // 2 + detail_h + 70
    image = new_canvas(WIDTH, height)
    draw = draw_on(image)
    _draw_header(draw, artifact)

    angles = [(-math.pi / 2) + index * (2 * math.pi / count) for index in range(count)]

    def card_box(index: int) -> tuple[int, int, int, int]:
        a = angles[index]
        x = cx + radius * math.cos(a)
        y = cy + radius * math.sin(a)
        return (int(x) - card_w // 2, int(y) - card_h // 2, int(x) + card_w // 2, int(y) + card_h // 2)

    # The arrow circle runs inside the card ring, clear of the cards and of the
    # centre caption.
    inner_r = radius - card_h // 2 - 44

    # A faint guide circle so the ring reads even between arrowheads.
    draw.arc(
        (cx - inner_r, cy - inner_r, cx + inner_r, cy + inner_r),
        0,
        360,
        fill=rgb("line.rule"),
        width=1,
    )
    for index in range(count):
        a0, a1 = angles[index], angles[(index + 1) % count]
        p0 = (cx + inner_r * math.cos(a0), cy + inner_r * math.sin(a0))
        p1 = (cx + inner_r * math.cos(a1), cy + inner_r * math.sin(a1))
        closing = index == count - 1
        colour = rgb("accent.primary") if closing else rgb("line.rule")
        draw.line((p0[0], p0[1], p1[0], p1[1]), fill=colour, width=3 if closing else 2)
        dx, dy = p1[0] - p0[0], p1[1] - p0[1]
        length = math.hypot(dx, dy) or 1.0
        ux, uy = dx / length, dy / length
        px, py = -uy, ux
        tip = (p1[0] + ux * 4, p1[1] + uy * 4)
        draw.polygon(
            [
                tip,
                (p1[0] - ux * 11 + px * 6, p1[1] - uy * 11 + py * 6),
                (p1[0] - ux * 11 - px * 6, p1[1] - uy * 11 - py * 6),
            ],
            fill=colour,
        )

    for index, stage in enumerate(stages):
        box = card_box(index)
        selected = active == index
        muted = active is not None and not selected
        rounded_panel(
            draw,
            box,
            fill="surface.card" if not selected else "surface.selected",
            outline="accent.primary" if selected else "line.rule",
            width=2 if selected else 1,
        )
        text_colour = (
            "text.inverse" if selected else ("text.secondary" if muted else "text.primary")
        )
        inner_x = box[0] + 14
        inner_w = card_w - 28
        draw_text_block(
            draw,
            f"{index + 1}",
            xy=(inner_x, box[1] + 12),
            max_width=inner_w,
            size=18,
            bold=True,
            colour="text.inverse" if selected else "accent.primary",
        )
        inner_y = draw_text_block(
            draw,
            str(stage.get("label", "")),
            xy=(inner_x, box[1] + 38),
            max_width=inner_w,
            size=20,
            bold=True,
            colour=text_colour,
            max_lines=2,
        )
        # A gist, not the whole sentence: the claim of this figure is the ring,
        # and the prose and alt text carry the detail. Two lines rather than one
        # because one line fits about 24 characters here, which truncated every
        # summary in the first article to use this layout, and a card reading
        # "A document is..." carries less than no information. The card already
        # has the vertical room; `RING_SUMMARY_LINES` is what validation checks
        # against, so an over-long summary now fails the build instead of
        # quietly growing an ellipsis.
        inner_y = draw_text_block(
            draw,
            str(stage.get("summary", "")),
            xy=(inner_x, inner_y + 8),
            max_width=inner_w,
            size=RING_SUMMARY_PX,
            colour="text.inverse" if selected else "text.secondary",
            max_lines=RING_SUMMARY_LINES,
        )
        if stage.get("meta"):
            draw_text_block(
                draw,
                str(stage["meta"]),
                xy=(inner_x, box[3] - 26),
                max_width=inner_w,
                size=15,
                bold=True,
                colour="text.inverse" if selected else "accent.secondary",
                max_lines=1,
            )

    if loop_label:
        centre_w = int(inner_r * 1.5)
        draw_text_block(
            draw,
            loop_label,
            xy=(cx - centre_w // 2, cy - 46),
            max_width=centre_w,
            size=20,
            bold=True,
            colour=text_token("accent.primary"),
            max_lines=4,
        )

    y_below = cy + radius + card_h // 2 + 12
    if active is not None and 0 <= active < len(stages):
        stage = stages[active]
        box = (PAD, y_below + 6, WIDTH - PAD, y_below + detail_h - 16)
        rounded_panel(draw, box, fill="surface.muted", outline="line.rule")
        inner_x = PAD + 18
        inner_w = WIDTH - 2 * PAD - 36
        inner_y = draw_text_block(
            draw,
            str(stage.get("label", "")),
            xy=(inner_x, box[1] + 16),
            max_width=inner_w,
            size=15,
            bold=True,
            colour="accent.secondary",
        )
        draw_text_block(
            draw,
            str(stage.get("detail") or stage.get("summary", "")),
            xy=(inner_x, inner_y + 6),
            max_width=inner_w,
            size=15,
            max_lines=4,
        )
        y_below += detail_h

    _draw_footer(draw, artifact, y_below + 8)
    return crop(image, (0, 0, WIDTH, min(height, y_below + 70)))


def _stage_still(artifact: Artifact) -> Image.Image:
    return _stage_image(artifact, None)


def _stage_text(artifact: Artifact) -> str:
    lines = [f"{_title(artifact)}.", ""]
    for index, stage in enumerate(_stages(artifact), start=1):
        detail = stage.get("detail") or ""
        lines.append(
            f"{index}. {stage.get('label')}: {stage.get('summary')}"
            + (f" {detail}" if detail else "")
        )
    return "\n".join(lines)


# ----------------------------------------------------------- comparison callback


TONE_COLOURS = {
    "gain": "accent.primary",
    "cost": "evidence.illustrative",
    "neutral": "accent.support",
}


def _measures(artifact: Artifact) -> list[dict[str, Any]]:
    return list(artifact.content.get("measures") or [])


def _validate_comparison(artifact: Artifact) -> list[str]:
    problems: list[str] = []
    measures = _measures(artifact)
    if not measures:
        problems.append("content.measures requires at least one measure")
    for index, measure in enumerate(measures):
        if not measure.get("label"):
            problems.append(f"content.measures[{index}].label is required")
        tone = measure.get("tone", "gain")
        if tone not in TONE_COLOURS:
            problems.append(
                f"content.measures[{index}].tone must be one of {', '.join(TONE_COLOURS)}"
            )
        for side in ("before", "after"):
            payload = measure.get(side) or {}
            if not payload.get("label"):
                problems.append(f"content.measures[{index}].{side}.label is required")
            if not isinstance(payload.get("value"), (int, float)):
                problems.append(f"content.measures[{index}].{side}.value must be a number")
    return problems


def _comparison_states(artifact: Artifact) -> list[dict[str, str]]:
    return [
        {
            "id": _slug(measure.get("label")),
            "label": str(measure.get("label", "")),
            "description": str(measure.get("delta", "")),
        }
        for measure in _measures(artifact)
    ]


def _comparison_still(artifact: Artifact) -> Image.Image:
    measures = _measures(artifact)
    notes = [str(note) for note in artifact.content.get("notes") or []]
    row_h = 132
    notes_h = 40 * len(notes) + (18 if notes else 0)
    height = PAD + 150 + row_h * max(1, len(measures)) + notes_h + 90
    image = new_canvas(WIDTH, height)
    draw = draw_on(image)
    y = _draw_header(draw, artifact)

    label_w = 300
    bar_x = PAD + label_w
    bar_max = WIDTH - PAD - bar_x - 170

    for measure in measures:
        tone = TONE_COLOURS.get(str(measure.get("tone", "gain")), "accent.primary")
        draw_text_block(
            draw,
            str(measure.get("label", "")),
            xy=(PAD, y + 26),
            max_width=label_w - 20,
            size=15,
            bold=True,
            max_lines=3,
        )
        before = measure.get("before") or {}
        after = measure.get("after") or {}
        peak = max(float(before.get("value", 0)), float(after.get("value", 0))) or 1.0
        for offset, (side, colour) in enumerate(((before, "text.secondary"), (after, tone))):
            value = float(side.get("value", 0))
            width = max(4, int(bar_max * value / peak))
            top = y + 18 + offset * 44
            draw.rectangle((bar_x, top, bar_x + width, top + 26), fill=rgb(colour))
            draw_text_block(
                draw,
                str(side.get("label", "")),
                xy=(bar_x + 10, top + 4),
                max_width=max(40, width - 20),
                size=13,
                bold=True,
                colour="text.inverse",
                max_lines=1,
            )
            draw_text_block(
                draw,
                str(side.get("display") or side.get("value", "")),
                xy=(bar_x + width + 12, top + 4),
                max_width=150,
                size=14,
                bold=True,
                max_lines=1,
            )
        if measure.get("delta"):
            draw_text_block(
                draw,
                str(measure["delta"]),
                xy=(bar_x, y + 106),
                max_width=bar_max,
                size=13,
                colour=tone,
                max_lines=1,
            )
        y += row_h

    if notes:
        y += 8
        for note in notes:
            y = draw_text_block(
                draw,
                f"• {note}",
                xy=(PAD, y),
                max_width=WIDTH - 2 * PAD,
                size=13,
                colour="text.secondary",
                max_lines=2,
            )
            y += 6

    _draw_footer(draw, artifact, y + 8)
    return crop(image, (0, 0, WIDTH, min(height, y + 62)))


def _comparison_text(artifact: Artifact) -> str:
    lines = [f"{_title(artifact)}.", ""]
    for measure in _measures(artifact):
        before = measure.get("before") or {}
        after = measure.get("after") or {}
        lines.append(
            f"- {measure.get('label')}: {before.get('label')} "
            f"{before.get('display') or before.get('value')}, "
            f"{after.get('label')} {after.get('display') or after.get('value')}"
            + (f" ({measure['delta']})" if measure.get("delta") else "")
        )
    for note in artifact.content.get("notes") or []:
        lines.append(f"- {note}")
    return "\n".join(lines)


# ------------------------------------------------------------------------ scene


def _scene(artifact: Artifact) -> motion.Scene:
    return motion.build_scene(
        artifact.content,
        title=_title(artifact),
        eyebrow="",
        footer=evidence_footer(artifact),
    )


def _validate_scene(artifact: Artifact) -> list[str]:
    try:
        scene = _scene(artifact)
    except motion.SceneError as error:
        return [f"content: {error}"]
    problems: list[str] = []
    if len(scene.beats) > 6:
        problems.append("content supports at most six beats; split the artifact")
    for index, beat in enumerate(scene.beats):
        if not beat.caption:
            problems.append(
                f"beat {index} has no caption; motion the reader cannot read is decoration"
            )
    problems.extend(
        legibility_findings(
            {
                "scene title": 36,
                "scene panel label": 24,
                "scene panel caption": 24,
            }
        )
    )

    # Text drawn *inside* a panel is scaled with the geometry, so it can be a
    # third the size of the caption beside it. Measure what the panel will
    # actually draw rather than trusting the size in the spec.
    _, panel_w, panel_h = _scene_grid(scene)
    for actor_id, size in sorted(motion.panel_text_sizes(scene, (panel_w, panel_h)).items()):
        if size < motion.PANEL_MIN_TEXT_PX:
            problems.append(
                f"'{actor_id}' is {size:.0f}px inside the still's panels "
                f"(~{effective_docx_pt(size):.1f}pt in the DOCX). Give it "
                f"`panel: {{hide: true}}`, a larger `panel: {{size: N}}`, or move the "
                f"information into a readout row"
            )
    return problems


def _scene_states(artifact: Artifact) -> list[dict[str, str]]:
    return [
        {
            "id": _slug(beat.label or f"beat-{index}"),
            "label": beat.label or f"Beat {index + 1}",
            "description": beat.caption,
        }
        for index, beat in enumerate(_scene(artifact).beats)
    ]


SCENE_PANEL_GAP = 22

#: Vertical rhythm for the component family's small multiples. Named rather than
#: inlined because the row-height calculation and the drawing code must agree; a
#: disagreement of a few pixels prints one row's caption under the next row's
#: panel, with no error to say so.
COMPONENT_PANEL_TO_LABEL = 12
COMPONENT_LABEL_TO_SUMMARY = 4
COMPONENT_ROW_GAP = 26


#: `draw_text_block` advances by `int(size * LINE_SPACING)` per line. Anything that
#: budgets space for it has to use the same number, or the block overruns whatever
#: is drawn beneath it.
LINE_SPACING = 1.38
BLOCK_GAP = 4


def _block_height(text: str, panel_w: int, scratch: ImageDraw.ImageDraw, size: int, bold=False):
    return int(size * LINE_SPACING) * len(wrap(scratch, text, font(size, bold=bold), panel_w))


def _caption_height(beat: motion.Beat, panel_w: int, scratch: ImageDraw.ImageDraw) -> int:
    """Exactly the space the caption block below a panel will occupy.

    Measured with the renderer's own line advance rather than a rounded-down
    guess: a three-pixel-per-line shortfall is invisible on a two-line caption and
    prints the note over the next row on a six-line one.
    """
    label = f"9. {beat.label}" if beat.label else "9."
    height = _block_height(label, panel_w, scratch, 24, bold=True)
    height += BLOCK_GAP + _block_height(beat.caption, panel_w, scratch, 24)
    if beat.note:
        height += BLOCK_GAP + _block_height(beat.note, panel_w, scratch, 20)
    return height + 18


def _scene_grid(scene: motion.Scene) -> tuple[int, int, int]:
    """`(columns, panel_w, panel_h)` for the small multiples.

    The grid follows the scene's own geometry rather than a fixed panel size. A
    dial is square and wants a wide row of small panels; a pair of drifting
    circles is wide and wants two large ones. Picking a fixed 230px panel for
    both is how a square figure ends up as an unreadable smudge.
    """
    aspect = motion.geometry_aspect(scene)
    scratch = measuring_draw()
    best: tuple[int, tuple[int, int, int]] | None = None
    for columns in range(2, min(4, len(scene.beats)) + 1):
        panel_w = (WIDTH - 2 * PAD - SCENE_PANEL_GAP * (columns - 1)) // columns
        panel_h = int(round(panel_w / aspect)) + motion.panel_band_height(scene, panel_w) + 24
        panel_h = max(180, min(panel_h, 460))
        rows = [
            scene.beats[start : start + columns]
            for start in range(0, len(scene.beats), columns)
        ]
        total = sum(
            panel_h + 12 + max(_caption_height(beat, panel_w, scratch) for beat in row)
            for row in rows
        )
        if best is None or total < best[0]:
            best = (total, (columns, panel_w, panel_h))
    assert best is not None
    return best[1]


def _scene_still(artifact: Artifact) -> Image.Image:
    """Small multiples: one panel per beat.

    A continuous animation does not reduce to its terminal frame — the terminal
    frame is the destination, and the claim is the journey. Laying the beats out
    side by side is the honest static form of the same argument.
    """
    scene = _scene(artifact)
    beats = scene.beats
    columns, panel_w, panel_h = _scene_grid(scene)
    gap = SCENE_PANEL_GAP
    scratch = measuring_draw()

    # A filmstrip, not a card grid. The beats sit flush in one continuous
    # strip with hairline seams, and the captions run as open text beneath
    # their panels. The earlier layout boxed every panel and every caption in
    # its own rounded chip, and eight nested boxes read as an interface rather
    # than a figure.
    rows = [beats[start : start + columns] for start in range(0, len(beats), columns)]
    strip_w = WIDTH - 2 * PAD
    panel_w = strip_w // columns
    # The grid helper sized panels for the gapped layout; the flush strip gives
    # each panel more width, so its height is refitted to the same geometry.
    aspect = motion.geometry_aspect(scene)
    panel_h = int(round(panel_w / aspect)) + motion.panel_band_height(scene, panel_w) + 24
    panel_h = max(180, min(panel_h, 460))
    caption_w = panel_w - 36
    caption_heights = [
        max(_caption_height(beat, caption_w, scratch) for beat in row) for row in rows
    ]
    row_heights = [panel_h + 26 + tallest for tallest in caption_heights]

    height = PAD + 160 + sum(row_heights) + 70
    image = new_canvas(WIDTH, height)
    draw = draw_on(image)
    y = _draw_header(draw, artifact)

    number = 0
    for row, row_height, caption_h in zip(rows, row_heights, caption_heights):
        for column, beat in enumerate(row):
            number += 1
            x = PAD + column * panel_w
            width = panel_w if column < len(row) - 1 else strip_w - panel_w * (columns - 1)
            paste(image, motion.render_panel(scene, beat.at, (width, panel_h)), (x, y))
            if column > 0:
                draw.line((x, y, x, y + panel_h), fill=rgb("line.rule"), width=1)
            tx = x + 18
            ty = y + panel_h + 22
            label = f"{number}. {beat.label}" if beat.label else f"{number}."
            ty = draw_text_block(
                draw, label, xy=(tx, ty), max_width=caption_w, size=24, bold=True,
                colour="accent.secondary",
            )
            if beat.caption:
                ty = draw_text_block(
                    draw, beat.caption, xy=(tx, ty + 4), max_width=caption_w, size=24
                )
            if beat.note:
                draw_text_block(
                    draw, beat.note, xy=(tx, ty + 4), max_width=caption_w, size=20,
                    colour="text.secondary",
                )
        draw.rectangle((PAD, y + panel_h, WIDTH - PAD - 1, y + panel_h), fill=rgb("line.rule"))
        y += row_height

    _draw_footer(draw, artifact, y + 8)
    return crop(image, (0, 0, WIDTH, min(height, y + 62)))


def _scene_frames(artifact: Artifact) -> list[Image.Image]:
    return motion.render_frames(_scene(artifact))


def _scene_svg(artifact: Artifact) -> str:
    return motion.render_svg(_scene(artifact), description=artifact.alt or _scene_text(artifact))


def _scene_text(artifact: Artifact) -> str:
    lines = [f"{_title(artifact)}.", ""]
    for index, beat in enumerate(_scene(artifact).beats, start=1):
        parts = [part for part in (beat.label, beat.caption, beat.note) if part]
        lines.append(f"{index}. " + " ".join(parts))
    return "\n".join(lines)


# ------------------------------------------------------------------- component


def _component_alt(artifact: Artifact) -> str:
    return artifact.alt or ""


def _component_samples(artifact: Artifact):
    from .component.capture import capture_samples

    return capture_samples(artifact, _component_alt(artifact))


def _validate_component_family(artifact: Artifact) -> list[str]:
    from .component.schema import validate_component

    return validate_component(artifact)


def _component_states(artifact: Artifact) -> list[dict[str, str]]:
    """States come from the spec, not from a capture: `states` must stay cheap.

    `validate` and the review export both call this, and neither should pay for a
    browser launch.
    """
    # A canvas figure's reachable states are named frames rather than parameter
    # settings. They are declared in the spec as well as returned by the module,
    # so `validate` and the review export never launch a browser. The two are not
    # cross-checked yet; a module that renamed a frame would produce a still whose
    # panel labels disagree with the review document.
    if artifact.content.get("render"):
        return [
            {
                "id": str(frame.get("id") or f"frame:{index}"),
                "label": str(frame.get("label") or f"View {index + 1}"),
            }
            for index, frame in enumerate(artifact.content.get("frames") or [])
        ]

    states = []
    for index, sample in enumerate(artifact.content.get("samples") or []):
        states.append(
            {
                "id": str(sample.get("id") or f"sample:{index}"),
                "label": str(sample.get("label") or f"Sample {index + 1}"),
            }
        )
    return states


def _component_still(artifact: Artifact) -> Image.Image:
    """Small multiples, composed from screenshots of the component itself.

    The panels are captures rather than a second rendering of the same spec, so
    the still cannot disagree with the thing it reduces. That was the drift the
    contact sheet existed to catch by eye.
    """
    samples = _component_samples(artifact)
    columns = 2 if len(samples) <= 4 else 3
    gap = SCENE_PANEL_GAP
    panel_w = (WIDTH - 2 * PAD - gap * (columns - 1)) // columns

    scratch = measuring_draw()
    panels = []
    for sample in samples:
        shot = sample.image
        scale = panel_w / shot.width
        panels.append(
            shot.resize(device_size(panel_w, max(1, int(shot.height * scale))), Image.LANCZOS)
        )

    rows = [
        list(zip(samples, panels))[start : start + columns]
        for start in range(0, len(samples), columns)
    ]
    # Row height has to be derived from what the renderer will actually draw, at
    # the sizes it will actually draw it. Guessing a caption height is how row
    # one's text ends up under row two's panels, which is exactly what a
    # rounded-down guess did here and what `_scene_still` already documents.
    label_size, summary_size = 24, 20
    line_advance = lambda size: int(size * LINE_SPACING)  # noqa: E731

    def _sample_caption_height(sample, width: int) -> int:
        label_lines = len(wrap(scratch, f"9. {sample.label}", font(label_size, bold=True), width))
        summary_lines = len(wrap(scratch, sample.summary, font(summary_size), width))
        return (
            COMPONENT_PANEL_TO_LABEL
            + label_lines * line_advance(label_size)
            + COMPONENT_LABEL_TO_SUMMARY
            + summary_lines * line_advance(summary_size)
            + COMPONENT_ROW_GAP
        )

    row_heights = [
        max(logical(panel.height) for _, panel in row)
        + max(_sample_caption_height(sample, panel_w) for sample, _ in row)
        for row in rows
    ]

    height = PAD + 160 + sum(row_heights) + 70
    image = new_canvas(WIDTH, height)
    draw = draw_on(image)
    y = _draw_header(draw, artifact)

    number = 0
    for row, row_height in zip(rows, row_heights):
        for column, (sample, panel) in enumerate(row):
            number += 1
            x = PAD + column * (panel_w + gap)
            paste(image, panel, (x, y))
            _caption_chip(
                draw,
                x=x,
                y=y + logical(panel.height) + COMPONENT_PANEL_TO_LABEL + 2,
                width=panel_w,
                label=f"{number}. {sample.label}",
                caption=sample.summary,
                caption_size=summary_size,
            )
        y += row_height

    _draw_footer(draw, artifact, y + 8)
    return crop(image, (0, 0, WIDTH, min(height, y + 62)))


def _component_text(artifact: Artifact) -> str:
    """The text alternative reports what the figure reads at each sample.

    Built from captured readouts rather than from the spec, for the same reason
    the still is: it must describe the component that shipped.
    """
    lines = [_title(artifact)]
    # Without a title the heading falls back to the question, and the file then
    # opened with the same sentence twice.
    if artifact.question and artifact.question != lines[0]:
        lines.append(artifact.question)
    lines.append("")
    try:
        samples = _component_samples(artifact)
    except Exception:
        # A text alternative must never be the reason a build dies; the capture
        # failure is reported by the still and by QA, where it is actionable.
        for index, state in enumerate(_component_states(artifact), start=1):
            lines.append(f"{index}. {state['label']}")
        return "\n".join(lines)
    for index, sample in enumerate(samples, start=1):
        lines.append(f"{index}. {sample.label}: {sample.summary}")
    return "\n".join(lines)


FAMILIES: dict[str, Family] = {
    "decision-surface": Family(
        name="decision-surface",
        validate=_validate_decision,
        states=_decision_states,
        still=_decision_still,
        text_alternative=_decision_text,
        authoritative="still",
        component="choice",
        max_rung=2,
    ),
    "stage-flow": Family(
        name="stage-flow",
        validate=_validate_stage_flow,
        states=_stage_states,
        still=_stage_still,
        text_alternative=_stage_text,
        authoritative="still",
        component="choice",
        max_rung=2,
    ),
    "comparison-callback": Family(
        name="comparison-callback",
        validate=_validate_comparison,
        states=_comparison_states,
        still=_comparison_still,
        text_alternative=_comparison_text,
        authoritative="still",
    ),
    "component": Family(
        name="component",
        validate=_validate_component_family,
        states=_component_states,
        still=_component_still,
        text_alternative=_component_text,
        authoritative="component",
        component="kit",
        max_rung=4,
    ),
    "scene": Family(
        name="scene",
        validate=_validate_scene,
        states=_scene_states,
        still=_scene_still,
        text_alternative=_scene_text,
        authoritative="animation",
        motion=True,
        frames=_scene_frames,
        svg=_scene_svg,
        component="scene",
        max_rung=2,
    ),
}


def validate_content(artifact: Artifact) -> list[str]:
    family = FAMILIES.get(artifact.form)
    if family is None:
        return [f"unknown form '{artifact.form}'"]
    return family.validate(artifact)
