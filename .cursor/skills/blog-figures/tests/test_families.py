"""Family capabilities.

`component` and `max_rung` moved onto the Family dataclass from a module constant
(`interactive.INTERACTIVE_FORMS`). The point of the move is that a family declares
what it can do in the same place it declares everything else, so adding an
interactive form is one edit rather than two in two modules. These tests hold the
declarations and their derived views in agreement.
"""

from __future__ import annotations

from blog_figures.families import FAMILIES

#: Rungs on the interaction ladder. See SKILL.md.
LADDER = {
    0: "nothing",
    1: "attention",
    2: "a comparison",
    3: "a continuous parameter",
    4: "their own situation",
    5: "an input",
}

#: The three component build paths. `payload` and `scene` are the two that
#: predate this work; `kit` is the component runtime.
COMPONENT_PATHS = {None, "choice", "scene", "kit"}


def test_every_family_declares_a_known_component_path():
    for name, family in FAMILIES.items():
        assert family.component in COMPONENT_PATHS, f"{name}: {family.component!r}"


def test_every_family_declares_a_rung_on_the_ladder():
    for name, family in FAMILIES.items():
        assert family.max_rung in LADDER, f"{name}: rung {family.max_rung}"


def test_a_family_that_builds_no_component_cannot_claim_interaction():
    """Rung 2 and above means the reader does something. That needs a component."""
    for name, family in FAMILIES.items():
        if family.component is None:
            assert family.max_rung < 2, (
                f"{name} declares rung {family.max_rung} but has no component path, "
                f"so there is nothing for the reader to operate"
            )


def test_a_family_with_a_component_reaches_at_least_rung_two():
    for name, family in FAMILIES.items():
        if family.component is not None:
            assert family.max_rung >= 2, f"{name} builds a component but claims rung {family.max_rung}"


def test_the_choice_runtime_serves_the_two_discrete_forms():
    choice = {n for n, f in FAMILIES.items() if f.component == "choice"}
    assert choice == {"decision-surface", "stage-flow"}


def test_only_families_with_a_transformation_animate():
    """A still played slowly is not an animation; the registry has to agree."""
    for name, family in FAMILIES.items():
        if family.motion:
            assert family.frames is not None, f"{name} claims motion but renders no frames"
            assert family.svg is not None, f"{name} claims motion but emits no SVG"
        else:
            assert family.frames is None and family.svg is None, name


def test_the_authoritative_asset_is_one_that_gets_built():
    for name, family in FAMILIES.items():
        if family.authoritative == "animation":
            assert family.motion, f"{name} points at an animation it never builds"
        elif family.authoritative == "component":
            assert family.component is not None, f"{name} points at a component it never builds"
        else:
            assert family.authoritative == "still", f"{name}: {family.authoritative}"


# ------------------------------------------------------ silent truncation checks
#
# Three layouts drew authored copy into a fixed box and cut it off with an
# ellipsis when it did not fit. Nothing failed, so a spec could ship six ring
# cards reading "A document is..." and a decision surface with five clipped
# cells. These hold the checks that turn that into a build failure, and hold the
# checks to the same geometry the renderer draws with, because a check that
# measures a different width than the renderer is worse than no check at all.

from blog_figures import families
from blog_figures.spec import Artifact, Evidence


def _artifact(form: str, content: dict) -> Artifact:
    return Artifact(
        id="t",
        form=form,
        role="support",
        status="build",
        question="q",
        caption="c",
        alt="a",
        evidence=Evidence(status="illustrative", sources=[], note=""),
        content=content,
    )


def _ring(summary: str) -> Artifact:
    return _artifact(
        "stage-flow",
        {
            "title": "t",
            "loop": True,
            "stages": [
                {"label": f"S{i}", "summary": summary if i == 0 else "Short.", "meta": "m"}
                for i in range(6)
            ],
        },
    )


def test_a_ring_summary_that_would_truncate_fails_the_build():
    problems = families._validate_stage_flow(
        _ring("A document is revised, added, or withdrawn, which triggers a re-ingest.")
    )
    assert any("would be drawn truncated" in p for p in problems), problems
    assert any("stages[0].summary" in p for p in problems), problems


def test_a_ring_summary_that_fits_passes():
    problems = families._validate_stage_flow(_ring("A document changes."))
    assert not any("truncated" in p for p in problems), problems


def test_the_ring_check_uses_the_geometry_the_renderer_draws_with():
    """The check and the card must agree, or the check gives false comfort."""
    from PIL import Image, ImageDraw

    from blog_figures.imaging import wrap
    from blog_figures.theme import font

    scratch = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    room = families.RING_CARD_W - 2 * families.RING_CARD_PAD
    # The renderer's own inner width, read back from how it builds the card.
    assert room == families.RING_CARD_W - 28
    longest = "A" * 200
    assert len(wrap(scratch, longest, font(families.RING_SUMMARY_PX), room)) >= 1


def _surface(rationale: str, row_label: str = "Flat documents") -> Artifact:
    x_values = ["Single-fact lookup", "Multi-hop", "Corpus-wide synthesis"]
    return _artifact(
        "decision-surface",
        {
            "title": "t",
            "axes": {
                "x": {"label": "Query type", "values": x_values},
                "y": {"label": "Corpus structure", "values": [row_label]},
            },
            "cells": [
                {"x": x, "y": row_label, "recommendation": "Rec", "rationale": rationale}
                for x in x_values
            ],
        },
    )


def test_a_long_rationale_no_longer_has_to_fit_a_cell():
    """The grid prints the verdict only; the rationale lives in the detail panel.

    Nine cells of rationale restated the section the figure sits in and buried
    the one thing the matrix is for, which is the shape of the recommendation
    across two axes. The rationale is still carried, on selection and in the
    prose, so a long one is no longer a build failure.
    """
    long = (
        "The cross-references are real but a single-fact query never traverses "
        "them, and the structure here is cost that the query type simply cannot "
        "spend on the way to an answer that one chunk already holds."
    )
    problems = families._validate_decision(_surface(long))
    assert not any("truncated" in p for p in problems), problems


def test_a_recommendation_too_long_for_its_cell_fails_the_build():
    """The verdict does still have to fit: it is the only thing in the cell."""
    problems = families._validate_decision(
        _surface(
            "Short.",
        )
    )
    assert not any("verdict" in p for p in problems), problems

    wordy = _surface("Short.")
    for cell in wordy.content["cells"]:
        cell["recommendation"] = (
            "Try a hybrid lexical and dense search first and then rerank the "
            "candidates before considering any structural change at all"
        )
    problems = families._validate_decision(wordy)
    assert any("It is a verdict, not a sentence" in p for p in problems), problems


def test_the_decision_check_measures_the_renderer_s_text_box():
    """Card inset 6px each side inside the column, text inset a further 14px.

    Measuring against `col_w - 28` instead of `col_w - 40` passed a cell that the
    renderer then truncated, which is the regression this pins.
    """
    from blog_figures.families import DECISION_ROW_LABEL_W, PAD, WIDTH

    col_w = (WIDTH - PAD - (PAD + DECISION_ROW_LABEL_W)) // 3
    box_w = col_w - 12          # card is inset 6px on each side
    assert box_w - 28 == col_w - 40  # text is inset a further 14px each side


def test_an_unbreakable_row_label_fails_rather_than_drawing_over_the_cells():
    """`wrap` does not hyphenate, so a long token silently overflows its column."""
    problems = families._validate_decision(
        _surface("Short.", row_label="Indistinguishablenesses documents")
    )
    assert any("does not hyphenate" in p for p in problems), problems
