"""The component family.

Two kinds of test here. The cheap ones exercise validation, which is the surface a
driving model actually iterates against: every message has to name the offending
thing and say what to do, because a smaller model cannot infer the fix from a bare
rejection. The expensive ones drive a real browser, which is the only way to check
the things that only fail at render time.

The validation tests assert on message *content*, not just that a list is
non-empty. A validator that rejects without explaining is a validator that turns
into guesswork at the other end.
"""

from __future__ import annotations

import copy
import re

import pytest

from blog_figures.component.catalogue import KitUnavailable
from blog_figures.component.schema import validate_component
from blog_figures.spec import Artifact, Evidence

try:
    from blog_figures.component.catalogue import marks, models
    from blog_figures.component.emit import render_kit_component

    models(), marks()
    KIT = True
except (KitUnavailable, Exception):  # pragma: no cover - environment dependent
    KIT = False

needs_kit = pytest.mark.skipif(not KIT, reason="browser layer / kit bundle not installed")

BASE_CONTENT = {
    "stage": {"width": 620, "height": 360},
    "params": [
        {"id": "separation", "label": "Agent position", "min": 0, "max": 300,
         "value": 210, "bind": {"drag": "x"}},
        {"id": "capability", "label": "Agent capability", "min": 40, "max": 200,
         "value": 92, "bind": {"range": True}},
    ],
    "model": {"use": "circle-overlap", "with": {"r1": 118, "r2": "capability", "d": "separation"}},
    "readout": [
        {"id": "overlap", "label": "Overlap", "of": "fraction", "format": "percent"},
    ],
    "draw": [
        {"mark": "circle", "at": [190, 180], "r": 118, "token": "accent.secondary"},
        {"mark": "circle", "at": [{"ref": "separation", "offset": 190}, 180],
         "r": "capability", "token": "accent.primary"},
        {"mark": "intersection", "of": [0, 1], "token": "accent.support"},
        {"mark": "handle", "at": [{"ref": "separation", "offset": 190}, 180]},
    ],
    "samples": [
        {"id": "sample:a", "label": "Apart", "set": {"separation": 300}},
        {"id": "sample:b", "label": "Together", "set": {"separation": 20}},
    ],
}


def make(content_changes=None) -> Artifact:
    content = copy.deepcopy(BASE_CONTENT)
    if content_changes:
        content_changes(content)
    return Artifact(
        id="overlap",
        form="component",
        role="anchor",
        status="build",
        question="How much overlap?",
        caption="A caption.",
        alt="Alt text.",
        evidence=Evidence(status="illustrative"),
        content=content,
    )


# --------------------------------------------------------------------- valid


@needs_kit
def test_a_well_formed_component_validates_clean():
    assert validate_component(make()) == []


# ---------------------------------------------------------------- vocabulary


@needs_kit
def test_an_unknown_model_lists_the_available_ones():
    """Inventing a model is the likeliest failure; a bare rejection is a dead end."""
    def change(c):
        c["model"]["use"] = "overlap"
    problems = validate_component(make(change))
    message = "\n".join(problems)
    assert "unknown model 'overlap'" in message
    assert "circle-overlap" in message, "must name the real model that was meant"
    assert "available:" in message


@needs_kit
def test_an_unknown_mark_lists_the_available_ones():
    def change(c):
        c["draw"][0]["mark"] = "blob"
    message = "\n".join(validate_component(make(change)))
    assert "blob" in message and "available:" in message
    assert "circle" in message


@needs_kit
def test_a_model_missing_an_input_says_which_and_what_it_means():
    def change(c):
        del c["model"]["with"]["d"]
    message = "\n".join(validate_component(make(change)))
    assert "missing d" in message
    # The input's documentation is carried into the error, so the fix does not
    # require going and reading the catalogue.
    assert "distance between the two centres" in message
    assert "Fix:" in message


@needs_kit
def test_an_extra_model_input_is_rejected_with_the_real_signature():
    def change(c):
        c["model"]["with"]["radius"] = 10
    message = "\n".join(validate_component(make(change)))
    assert "does not take radius" in message
    assert "r1" in message and "r2" in message


# ------------------------------------------------------------------ wiring


@needs_kit
def test_a_readout_over_an_unknown_name_lists_the_scope():
    def change(c):
        c["readout"][0]["of"] = "overlapp"
    message = "\n".join(validate_component(make(change)))
    assert "overlapp" in message
    assert "fraction" in message and "separation" in message


@needs_kit
def test_a_mark_referring_to_an_unknown_name_is_caught():
    def change(c):
        c["draw"][1]["r"] = "capabilty"  # transposed
    message = "\n".join(validate_component(make(change)))
    assert "capabilty" in message
    assert "capability" in message, "the real name must appear so the typo is visible"


@needs_kit
def test_a_model_input_bound_to_a_missing_parameter_is_caught():
    def change(c):
        c["model"]["with"]["d"] = "distance"
    message = "\n".join(validate_component(make(change)))
    # A model input may now be bound to a `derived` value as well as to a
    # parameter, so the message names both and the test follows it.
    assert "'distance'" in message
    assert "neither a parameter nor a derived value" in message


# --------------------------------------------------------------- the reader


@needs_kit
def test_a_component_with_no_parameters_is_rejected():
    """Without a parameter the reader brings nothing, so it is not rung 3."""
    def change(c):
        c["params"] = []
    message = "\n".join(validate_component(make(change)))
    assert "no parameters" in message
    assert "still" in message.lower()


@needs_kit
def test_a_parameter_with_no_binding_has_nothing_to_operate_it():
    def change(c):
        c["params"][1].pop("bind")
    message = "\n".join(validate_component(make(change)))
    assert "no bind" in message
    assert "range: true" in message


@needs_kit
def test_two_dragged_parameters_are_rejected():
    def change(c):
        c["params"][1]["bind"] = {"drag": "x"}
    message = "\n".join(validate_component(make(change)))
    assert "only track one pointer" in message


@needs_kit
def test_a_dragged_parameter_without_a_handle_is_caught():
    """Nothing on the stage would look grabbable."""
    def change(c):
        c["draw"] = [m for m in c["draw"] if m["mark"] != "handle"]
    message = "\n".join(validate_component(make(change)))
    assert "handle" in message


@needs_kit
def test_a_parameter_starting_outside_its_range_is_caught():
    def change(c):
        c["params"][0]["value"] = 900
    message = "\n".join(validate_component(make(change)))
    assert "900" in message and "outside its range" in message


@needs_kit
def test_an_inverted_range_is_caught():
    def change(c):
        c["params"][0]["min"], c["params"][0]["max"] = 300, 0
    message = "\n".join(validate_component(make(change)))
    assert "cannot move" in message


# ------------------------------------------------------------------ readouts


@needs_kit
def test_unsorted_bands_are_rejected_because_later_ones_are_unreachable():
    def change(c):
        c["readout"][0] = {
            "id": "stage", "label": "Stage", "of": "fraction",
            "bands": [[0.9, "Late"], [0.2, "Early"]],
        }
    message = "\n".join(validate_component(make(change)))
    assert "out of order" in message
    assert "unreachable" in message


@needs_kit
def test_more_than_one_lead_readout_is_rejected():
    def change(c):
        c["readout"] = [
            {"id": "a", "label": "A", "of": "fraction", "lead": True},
            {"id": "b", "label": "B", "of": "lens", "lead": True},
        ]
    message = "\n".join(validate_component(make(change)))
    assert "only one" in message


# ------------------------------------------------------------------- samples


@needs_kit
def test_one_sample_is_rejected_because_multiples_need_a_change():
    def change(c):
        c["samples"] = c["samples"][:1]
    message = "\n".join(validate_component(make(change)))
    assert "at least 2" in message or "least 2" in message
    assert "one panel shows no change" in message


@needs_kit
def test_a_sample_setting_an_unknown_parameter_is_caught():
    def change(c):
        c["samples"][0]["set"] = {"seperation": 300}
    message = "\n".join(validate_component(make(change)))
    assert "seperation" in message and "separation" in message


@needs_kit
def test_too_many_samples_names_how_many_to_drop():
    def change(c):
        c["samples"] = [
            {"id": f"sample:{i}", "label": f"S{i}", "set": {"separation": i * 30}}
            for i in range(8)
        ]
    message = "\n".join(validate_component(make(change)))
    assert "drop 2" in message


# ------------------------------------------------------------------ emission


@needs_kit
def test_the_built_component_is_self_contained():
    """Anything fetched at runtime breaks in a CMS that blocks it."""
    html = render_kit_component(make(), "Alt text.")
    external = re.findall(r'(?:src|href)="(https?://[^"]+)"', html)
    assert external == []
    assert "cdn" not in html.lower().split("</style>")[0]
    # The kit is inlined, not linked.
    assert "<script>" in html
    assert "artifactSamples" in html


@needs_kit
def test_the_component_exposes_the_capture_contract():
    """The reduction pipeline drives these four; all three component paths agree."""
    html = render_kit_component(make(), "Alt text.")
    for name in ("artifactSamples", "setArtifactState", "artifactReadout", "artifactSummary"):
        assert name in html, f"{name} missing from the built component"


@needs_kit
def test_intersection_must_reference_circle_marks():
    def change(c):
        c["draw"][2]["of"] = [2, 3]
    message = "\n".join(validate_component(make(change)))
    assert "intersection" in message


# ------------------------------------------------------- the kit's own vocabulary


@needs_kit
def test_every_model_declares_inputs_and_outputs():
    for name, model in models().items():
        assert model["inputs"], f"{name} declares no inputs"
        assert model["outputs"], f"{name} declares no outputs"
        assert set(model["input_help"]) == set(model["inputs"]), name
        assert set(model["output_help"]) == set(model["outputs"]), name


@needs_kit
def test_every_mark_declares_its_properties():
    for name, mark in marks().items():
        assert mark["props"], f"{name} declares no props"
        assert mark["summary"], f"{name} has no summary"
