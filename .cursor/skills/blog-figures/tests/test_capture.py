"""Capture-driven reduction, exercised through a real browser.

These are the checks that only fail at render time, which is precisely the class
of defect the earlier arrangement could not catch: frames were rendered from the
same spec the component was built from, so the two could disagree and only a
human reading a contact sheet would notice.

Slow by nature (each launches Chromium). Deselect with `-m "not browser"`.
"""

from __future__ import annotations

import copy

import pytest

from blog_figures.spec import Artifact, Evidence

pytestmark = pytest.mark.browser

try:
    from blog_figures.component.capture import CaptureError, capture_samples, clear_cache
    from blog_figures.component.catalogue import require_kit

    require_kit()
    KIT = True
except Exception:  # pragma: no cover - environment dependent
    KIT = False

needs_kit = pytest.mark.skipif(not KIT, reason="browser layer / kit bundle not installed")

CONTENT = {
    "stage": {"width": 620, "height": 360},
    "params": [
        {"id": "separation", "label": "Agent position", "min": 0, "max": 300,
         "value": 210, "bind": {"drag": "x"}},
    ],
    "model": {"use": "circle-overlap", "with": {"r1": 118, "r2": 100, "d": "separation"}},
    "readout": [{"id": "overlap", "label": "Overlap", "of": "fraction", "format": "percent"}],
    "draw": [
        {"mark": "circle", "at": [190, 180], "r": 118, "token": "accent.secondary"},
        {"mark": "circle", "at": [{"ref": "separation", "offset": 190}, 180],
         "r": 100, "token": "accent.primary"},
        {"mark": "intersection", "of": [0, 1], "token": "accent.support"},
        {"mark": "handle", "at": [{"ref": "separation", "offset": 190}, 180]},
    ],
    "samples": [
        {"id": "sample:a", "label": "Apart", "set": {"separation": 300}},
        {"id": "sample:b", "label": "Together", "set": {"separation": 20}},
    ],
}


def make(artifact_id="cap", change=None) -> Artifact:
    content = copy.deepcopy(CONTENT)
    if change:
        change(content)
    return Artifact(
        id=artifact_id,
        form="component",
        role="anchor",
        status="build",
        question="How much overlap?",
        caption="A caption.",
        alt="Alt text.",
        evidence=Evidence(status="illustrative"),
        content=content,
    )


@pytest.fixture(autouse=True)
def _clear():
    clear_cache()
    yield
    clear_cache()


@needs_kit
def test_samples_are_captured_with_their_readouts():
    samples = capture_samples(make("cap-ok"), "Alt text.")
    assert len(samples) == 2
    assert [s.label for s in samples] == ["Apart", "Together"]
    for sample in samples:
        assert sample.image.width > 100 and sample.image.height > 100
        assert "Overlap" in sample.summary


@needs_kit
def test_the_captured_readout_matches_the_model():
    """The panels report what the model computes, not what the spec hoped."""
    samples = capture_samples(make("cap-values"), "Alt text.")
    apart, together = samples
    assert apart.readout["overlap"]["value"] == pytest.approx(0.0, abs=1e-6)
    assert together.readout["overlap"]["value"] > 0.5


@needs_kit
def test_a_dead_control_is_caught():
    """A model that ignores its parameter yields identical panels.

    This is the failure a smaller model is most likely to ship: a spec that binds
    a control the model never reads. It renders, it looks interactive, and every
    sample reads the same. Nothing but driving it catches this.
    """
    def change(content):
        # `d` pinned to a constant, so moving `separation` changes nothing.
        content["model"]["with"]["d"] = 150
    with pytest.raises(CaptureError) as excinfo:
        capture_samples(make("cap-dead", change), "Alt text.")
    message = str(excinfo.value)
    assert "same readout" in message
    assert "Fix:" in message


@needs_kit
def test_two_samples_landing_in_the_same_place_are_caught():
    """Bunched samples spend a panel saying nothing new.

    Three samples, two of which coincide: the all-identical check must not fire,
    so this isolates the duplicate-pair check.
    """
    def change(content):
        content["samples"] = [
            {"id": "sample:a", "label": "Apart", "set": {"separation": 300}},
            {"id": "sample:b", "label": "Also apart", "set": {"separation": 280}},
            {"id": "sample:c", "label": "Together", "set": {"separation": 20}},
        ]
    with pytest.raises(CaptureError) as excinfo:
        capture_samples(make("cap-bunched", change), "Alt text.")
    message = str(excinfo.value)
    assert "adds nothing" in message
    assert "Apart" in message and "Also apart" in message


@needs_kit
def test_a_mark_referring_to_a_missing_name_fails_in_the_browser():
    """Validation catches this statically; the browser is the backstop."""
    def change(content):
        content["draw"][1]["r"] = "nope"
    with pytest.raises(CaptureError) as excinfo:
        capture_samples(make("cap-badref", change), "Alt text.")
    assert "nope" in str(excinfo.value)


@needs_kit
def test_captures_are_cached_per_artifact():
    """`build` and `render-qa` both ask for the still; one browser trip is enough."""
    first = capture_samples(make("cap-cache"), "Alt text.")
    second = capture_samples(make("cap-cache"), "Alt text.")
    assert first is second
