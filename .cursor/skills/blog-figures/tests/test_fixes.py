"""Regressions for defects found in the extraction review.

Each test names the failure it holds closed, so a later refactor that reopens one
fails with the reason attached.
"""

from __future__ import annotations

import json

import pytest

from blog_figures import motion, plugins, theme
from blog_figures.spec import Artifact, Evidence


@pytest.fixture(autouse=True)
def _restore_brand():
    yield
    theme.load_brand(theme.DEFAULT_BRAND)


def _artifact(**overrides) -> Artifact:
    fields = dict(
        id="reserved-one",
        form="scene",
        role="explain",
        status="planned",
        question="What happens?",
        caption="A caption that must not print twice.",
        alt="",
        evidence=Evidence(status="illustrative"),
    )
    fields.update(overrides)
    return Artifact(**fields)


def test_registering_project_templates_twice_does_not_raise(tmp_path):
    """`inspect <spec>` and `variants` both register more than once per process."""
    templates = tmp_path / "templates"
    templates.mkdir()
    (templates / "frontier.py").write_text(
        '"""points[{x,y}]"""\n'
        "TEMPLATE = 'frontier'\n"
        "def build(content):\n"
        "    '''points[{x,y}]'''\n"
        "    raise NotImplementedError\n",
        encoding="utf-8",
    )
    try:
        assert plugins.register(tmp_path) == ["frontier"]
        assert plugins.register(tmp_path) == ["frontier"]
        assert motion.template_keys("frontier") == "points[{x,y}]"
        plugins.register(tmp_path / "elsewhere")
        assert "frontier" not in motion.TEMPLATES, "a second project inherited the first's"
    finally:
        plugins.register(tmp_path / "elsewhere")


def test_a_project_template_may_not_shadow_a_built_in(tmp_path):
    templates = tmp_path / "templates"
    templates.mkdir()
    (templates / "dial.py").write_text(
        "TEMPLATE = 'radial-dial'\ndef build(content):\n    return None\n", encoding="utf-8"
    )
    with pytest.raises(motion.SceneError, match="already provides"):
        plugins.register(tmp_path)


def test_a_brand_omitting_a_token_gets_the_default_not_the_previous_brand(tmp_path):
    loud = tmp_path / "loud.json"
    loud.write_text(json.dumps({"name": "loud", "tokens": {"line.rule": "#123456"}}))
    quiet = tmp_path / "quiet.json"
    quiet.write_text(json.dumps({"name": "quiet", "fonts": {"docx": "Lato"}}))

    theme.load_brand(str(loud))
    assert theme.TOKENS["line.rule"] == "#123456"
    theme.load_brand(str(quiet))
    assert theme.TOKENS["line.rule"] == "#D8D8D8"
    assert theme.DOCX_FONT == "Lato"


def test_every_shipped_brand_inherits_the_full_font_list():
    for name in ("vector", "aieng-header", "aieng-light"):
        theme.load_brand(name)
        assert theme.FONT_REGULAR_CANDIDATES == theme._DEFAULTS["regular"], name


def test_the_default_pink_matches_the_brand_files():
    theme.load_brand("vector")
    assert theme._DEFAULTS["palette"]["pink"] == theme.PALETTE["pink"]


def test_drawing_on_the_header_ground_does_not_touch_the_cache():
    """Scene frames drew their captions onto one cached ground, so every beat's
    text piled up on the next frame. The animated WebPs shipped that way."""
    from blog_figures.imaging import header_ground

    first = header_ground(64, 40)
    first.paste((255, 0, 0), (0, 0, 64, 40))
    assert header_ground(64, 40).getpixel((10, 10)) != (255, 0, 0)


def test_a_still_renders_at_the_device_scale_with_the_same_layout():
    from blog_figures import families

    theme.load_brand("vector")
    artifact = Artifact(
        id="compare", form="comparison-callback", role="support", status="build",
        question="q", caption="c", alt="a" * 90, evidence=Evidence(status="illustrative"),
        content={"title": "Before and after", "measures": [
            {"label": "Accuracy", "before": {"label": "A", "value": 40, "display": "40%"},
             "after": {"label": "B", "value": 55, "display": "55%"}}]},
    )
    try:
        theme.set_still_width(None)
        small = families.FAMILIES["comparison-callback"].still(artifact)
        theme.set_still_width(2000)
        large = families.FAMILIES["comparison-callback"].still(artifact)
    finally:
        theme.set_still_width(None)
    assert small.width == 1200 and large.width == 2000
    assert abs(large.height / large.width - small.height / small.width) < 0.01
