"""The discrete-choice runtime, in a real browser.

`decision-surface` and `stage-flow` pages used to carry their own runtime as a
string inside Python, with a capture API no other path shared. They now run
`web/kit/choice.js` and publish the kit's contract, so `samples.mjs` drives them.
"""

from __future__ import annotations

import json
import subprocess

import pytest

from blog_figures.spec import Artifact, Evidence

pytestmark = pytest.mark.browser

try:
    from blog_figures.component.catalogue import WEB_ROOT, require_kit
    from blog_figures.component.choice import render_component

    require_kit()
    KIT = True
except Exception:  # pragma: no cover - environment dependent
    KIT = False

needs_kit = pytest.mark.skipif(not KIT, reason="browser layer / kit bundle not installed")

AXES = {"x": {"label": "Load", "values": ["Low", "High"]},
        "y": {"label": "Shape", "values": ["Flat", "Deep"]}}


def _surface() -> Artifact:
    cells = [
        {"x": x, "y": y, "recommendation": f"{y} at {x} </script>",
         "rationale": f"Because {y.lower()} and {x.lower()}."}
        for y in AXES["y"]["values"] for x in AXES["x"]["values"]
    ]
    return Artifact(
        id="choose", form="decision-surface", role="support", status="build",
        question="Which approach?", caption="c", alt="a" * 90,
        evidence=Evidence(status="illustrative"),
        content={"title": "Pick <one>", "axes": AXES, "cells": cells},
    )


@needs_kit
def test_the_page_is_self_contained_and_escapes_its_payload():
    page = render_component(_surface(), "summary")
    assert "<title>Pick &lt;one&gt;</title>" in page
    assert "</script>\"" not in page, "a cell's text closed the data script"
    assert "http://" not in page and "https://" not in page


@needs_kit
def test_samples_mjs_drives_every_option(tmp_path):
    html = tmp_path / "component.html"
    html.write_text(render_component(_surface(), "summary"), encoding="utf-8")
    result = subprocess.run(
        ["node", "scripts/samples.mjs", "--in", str(html), "--outdir", str(tmp_path / "shots")],
        cwd=WEB_ROOT, capture_output=True, text=True, timeout=120,
    )
    report = json.loads(result.stdout)
    assert report["problems"] == []
    assert len(report["samples"]) == 4
    assert report["samples"][0]["summary"].startswith("Shape: Flat")
