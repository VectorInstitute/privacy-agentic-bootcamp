"""The model library's derived quantities.

`circle-overlap` shipped one overlap reading, `fraction`, which is lens / union:
the Jaccard index, and symmetric. A figure whose readout said "Retrieval inside
the loop" was bound to it, so two coincident circles whose radii differed by a
few pixels reported 94% where the article's own axis says retrieval has been
absorbed entirely, and a half-covered circle reported 20% where the named
quantity was 32%. The asymmetric readings are separate outputs now, and these
tests hold the distinction, because a percentage under the wrong denominator is
the kind of error a figure states with total confidence.
"""

from __future__ import annotations

import json
import subprocess

import pytest

from blog_figures.component.catalogue import WEB_ROOT

pytestmark = pytest.mark.skipif(
    not (WEB_ROOT / "kit" / "models.js").exists(), reason="browser layer not installed"
)


def overlap(r1: float, r2: float, d: float) -> dict:
    """Run one `circle-overlap` evaluation in node and return its outputs."""
    script = (
        "import {MODELS} from './kit/models.js';"
        f"console.log(JSON.stringify(MODELS['circle-overlap'].fn({{r1:{r1},r2:{r2},d:{d}}})));"
    )
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=WEB_ROOT, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def declared_outputs() -> list[str]:
    script = (
        "import {MODELS} from './kit/models.js';"
        "console.log(JSON.stringify(Object.keys(MODELS['circle-overlap'].outputs)));"
    )
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=WEB_ROOT, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def test_a_contained_circle_is_entirely_covered():
    """The agent-native reading: the loop has absorbed retrieval, so it is 100%."""
    out = overlap(r1=120, r2=136, d=0)
    assert out["covered1"] == pytest.approx(1.0)
    assert out["contained"] == 1
    # And the symmetric reading is precisely the number that was wrong before.
    assert out["fraction"] < 0.95


def test_the_two_coverings_are_asymmetric():
    out = overlap(r1=120, r2=124, d=130)
    assert out["covered1"] != pytest.approx(out["covered2"])
    assert out["fraction"] < out["covered1"]
    assert out["fraction"] < out["covered2"]


def test_disjoint_circles_cover_nothing():
    out = overlap(r1=50, r2=40, d=300)
    assert out["covered1"] == 0
    assert out["covered2"] == 0
    assert out["lens"] == 0


def test_identical_circles_cover_each_other_completely():
    out = overlap(r1=60, r2=60, d=0)
    assert out["covered1"] == pytest.approx(1.0)
    assert out["covered2"] == pytest.approx(1.0)
    assert out["fraction"] == pytest.approx(1.0)


@pytest.mark.parametrize(
    "args",
    [(0, 0, 0), (0, 10, 0), (10, 0, 5), (-5, 10, -1), (1e-9, 1e-9, 1e-9)],
)
def test_the_model_is_total(args):
    """It takes reader input, so no combination may produce NaN or infinity."""
    out = overlap(*args)
    for key, value in out.items():
        assert isinstance(value, (int, float)), key
        assert value == value, f"{key} is NaN"
        assert abs(value) != float("inf"), key


def test_every_declared_output_is_returned():
    """`inspect` prints the declared list, so a spec can bind anything in it."""
    assert sorted(declared_outputs()) == sorted(overlap(10, 10, 5))
