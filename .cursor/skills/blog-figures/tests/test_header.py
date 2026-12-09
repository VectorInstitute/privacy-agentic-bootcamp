"""The generative header.

The header replaces a licensed stock banner with a per-post composition built
from the institute's own surfaces. Two properties have to hold or it is not worth
having: it must be reproducible (a featured image that changes on every build
makes every checksum meaningless), and the headline must stay legible over a
ground that moves.

The contrast test is the one that earns its place. Nothing in the spec predicts
legibility: the same gradient pair is fine at one warp position and unreadable at
another, so it is measured on the rendered pixels.
"""

from __future__ import annotations

import json

import pytest
from PIL import Image

from blog_figures import theme
from blog_figures.header import (
    CONTRAST_LARGE_TEXT_FLOOR,
    DEFAULT_SIZE,
    HeaderError,
    contrast_ratio,
    hash_text,
    headline_contrast,
    load_header,
    text_alternative,
)

try:
    from blog_figures.component.catalogue import require_kit

    require_kit()
    KIT = True
except Exception:  # pragma: no cover - environment dependent
    KIT = False

needs_kit = pytest.mark.skipif(not KIT, reason="browser layer / kit bundle not installed")

PUBLICATION = {"title": "When retrieval becomes agentic", "category": "AI Engineering"}


@pytest.fixture(autouse=True)
def _brand():
    theme.load_brand("vector")


# ------------------------------------------------------------------- loading


def test_no_header_block_means_no_header():
    """A post without a header block still builds; the header is opt-in."""
    assert load_header({}, PUBLICATION) is None


@needs_kit
def test_the_headline_falls_back_to_the_publication_title():
    header = load_header({"gradient": "aieng"}, PUBLICATION)
    assert header.headline == "When retrieval becomes agentic"


@needs_kit
def test_an_unknown_gradient_names_the_approved_pairs():
    with pytest.raises(HeaderError) as excinfo:
        load_header({"gradient": "neon"}, PUBLICATION)
    message = str(excinfo.value)
    assert "neon" in message
    assert "aieng" in message and "signature" in message


@needs_kit
def test_an_unknown_motif_lists_them_with_the_data_shape_each_suits():
    """The catalogue is indexed by data shape, so the error has to say so."""
    with pytest.raises(HeaderError) as excinfo:
        load_header({"field": {"motif": "swirl"}}, PUBLICATION)
    message = str(excinfo.value)
    assert "swirl" in message
    assert "constellation" in message
    assert "relational" in message, "the error must say what each motif is for"


@needs_kit
def test_an_unknown_reaction_names_the_known_ones():
    with pytest.raises(HeaderError) as excinfo:
        load_header({"reactive": ["explode"]}, PUBLICATION)
    message = str(excinfo.value)
    assert "explode" in message and "illuminate" in message


@needs_kit
def test_a_graph_seed_requires_the_constellation_motif():
    """The motif has to match the shape of the data, or the seed means nothing."""
    with pytest.raises(HeaderError) as excinfo:
        load_header(
            {"field": {"motif": "lattice", "seed": {"from": "nope.json", "as": "graph"}}},
            PUBLICATION,
        )
    # Reports the missing file first, which is the nearer problem.
    assert "not found" in str(excinfo.value)


@needs_kit
def test_a_graph_seed_against_the_wrong_motif_is_rejected(tmp_path):
    seed_file = tmp_path / "spine.json"
    seed_file.write_text(json.dumps({"nodes": [{"id": 0}], "edges": []}))
    with pytest.raises(HeaderError) as excinfo:
        load_header(
            {"field": {"motif": "lattice", "seed": {"from": str(seed_file), "as": "graph"}}},
            PUBLICATION,
        )
    assert "constellation" in str(excinfo.value)


@needs_kit
def test_the_brand_seed_carries_the_institute_pattern():
    header = load_header({"field": {"motif": "lattice", "seed": "brand"}}, PUBLICATION)
    assert len(header.field["cells"]) == 28
    assert header.field["grid"] == {"cols": 13, "rows": 8}


# ------------------------------------------------------------- determinism


def test_the_seed_hash_is_stable():
    """Matches `hashText` in header.js; both sides must agree or builds diverge."""
    assert hash_text("When retrieval becomes agentic") == hash_text(
        "When retrieval becomes agentic"
    )
    assert hash_text("a") != hash_text("b")
    assert 0 <= hash_text("anything") <= 0xFFFFFFFF


@needs_kit
def test_the_same_spec_produces_the_same_seed():
    a = load_header({"gradient": "aieng"}, PUBLICATION)
    b = load_header({"gradient": "aieng"}, PUBLICATION)
    assert a.seed == b.seed


# --------------------------------------------------------------- contrast


def test_contrast_ratio_matches_the_wcag_definition():
    assert contrast_ratio((255, 255, 255), (0, 0, 0)) == pytest.approx(21.0, abs=0.01)
    assert contrast_ratio((255, 255, 255), (255, 255, 255)) == pytest.approx(1.0, abs=0.01)


def test_headline_contrast_finds_the_worst_pixel_not_the_average():
    """A headline fails where the ground is lightest; a mean hides that spot."""
    image = Image.new("RGB", (200, 100), (10, 10, 40))
    # One bright band, the kind a gradient produces behind a descender.
    for x in range(60, 80):
        for y in range(0, 100):
            image.putpixel((x, y), (250, 250, 250))
    ratio, worst = headline_contrast(image, (0, 0, 200, 100))
    assert worst[0] > 200, "must report the bright band, not the dark majority"
    assert ratio < CONTRAST_LARGE_TEXT_FLOOR


def test_a_dark_ground_passes():
    image = Image.new("RGB", (200, 100), (20, 20, 50))
    ratio, _ = headline_contrast(image, (0, 0, 200, 100))
    assert ratio > CONTRAST_LARGE_TEXT_FLOOR


# ------------------------------------------------------------------- output


@needs_kit
def test_the_text_alternative_says_the_banner_is_decorative():
    header = load_header({"gradient": "aieng"}, PUBLICATION)
    text = text_alternative(header)
    assert "decorative" in text
    assert header.headline in text


def test_the_default_poster_is_2000_wide():
    """2000px is what the site's click-to-expand needs."""
    assert DEFAULT_SIZE[0] == 2000


# ------------------------------------------------------- the blank-ground guard


def test_saturation_separates_a_rendered_ground_from_a_blank_one():
    """The failure that motivated this check renders a structurally valid image.

    Under `--use-gl=swiftshader` the WebGL context came up and drew nothing about
    two launches in three. The canvas stayed transparent, the scrim composited
    over white, and the result was a grey banner that looked like a successful
    build. Checking that the GL context exists does not catch it; measuring the
    pixels does.
    """
    from blog_figures.header import MIN_GROUND_SATURATION, mean_saturation

    # What the failure produced: a near-neutral vertical gradient.
    blank = Image.new("RGB", (160, 100))
    for y in range(100):
        v = int(150 + 105 * (1 - abs(y - 38) / 62))
        for x in range(160):
            blank.putpixel((x, y), (v, v, v))
    assert mean_saturation(blank) < MIN_GROUND_SATURATION

    # What a working ground produces: the gradient pair, strongly saturated.
    good = Image.new("RGB", (160, 100))
    for y in range(100):
        k = y / 99
        colour = (int(0x8A * (1 - k) + 0x03 * k),
                  int(0x25 * (1 - k) + 0xBF * k),
                  int(0xC9 * (1 - k) + 0xDC * k))
        for x in range(160):
            good.putpixel((x, y), colour)
    assert mean_saturation(good) > MIN_GROUND_SATURATION


def test_the_capture_retries_before_giving_up():
    """The blank render was transient, so one bad launch must not fail a build."""
    from blog_figures.header import CAPTURE_ATTEMPTS

    assert CAPTURE_ATTEMPTS >= 2


# --------------------------------------------------------------- the grammar
#
# targets, forces, and overlays are checked against the catalogue the JavaScript
# publishes, so a misspelling fails the build with the vocabulary listed instead
# of rendering a banner with a slot silently missing.

TWO_CIRCLES = [
    {"shape": "circle", "at": [0.42, 0.42], "r": 0.26},
    {"shape": "circle", "at": [0.79, 0.42], "r": 0.26, "travel": {"by": [-0.37, 0], "period": 30}},
]


@needs_kit
def test_a_composition_of_targets_forces_and_overlays_loads():
    header = load_header(
        {
            "ground": {"gradient": "aieng"},
            "field": {"motif": "lattice"},
            "targets": TWO_CIRCLES,
            "forces": [{"force": "membrane", "band": 1.1}],
            "overlays": [{"mark": "lens", "of": [0, 1]}, {"mark": "axis", "track": 1}],
        },
        PUBLICATION,
    )
    payload = header.payload()
    assert payload["forces"][0]["force"] == "membrane"
    assert [o["mark"] for o in payload["overlays"]] == ["lens", "axis"]
    assert header.title == "none"


@needs_kit
@pytest.mark.parametrize("key", ["venn", "spine", "link", "regenerate", "hero"])
def test_a_retired_key_names_its_replacement(key):
    raw = {"gradient": "aieng", "field": {"motif": "lattice"}}
    if key == "hero":
        raw["hero"] = {"title": "banner"}
    else:
        raw["field"][key] = {}
    with pytest.raises(HeaderError, match=f"`{key}` is retired"):
        load_header(raw, PUBLICATION)


@needs_kit
def test_an_unknown_force_lists_the_available_ones():
    with pytest.raises(HeaderError) as excinfo:
        load_header(
            {"gradient": "aieng", "field": {"motif": "lattice"}, "forces": [{"force": "gravity"}]},
            PUBLICATION,
        )
    assert "membrane" in str(excinfo.value) and "homeostasis" in str(excinfo.value)


@needs_kit
def test_an_overlay_cannot_point_at_a_missing_target():
    with pytest.raises(HeaderError, match="declares 2 target"):
        load_header(
            {"gradient": "aieng", "field": {"motif": "lattice"}, "targets": TWO_CIRCLES,
             "overlays": [{"mark": "lens", "of": [0, 2]}]},
            PUBLICATION,
        )


@needs_kit
def test_forces_need_a_life_field():
    with pytest.raises(HeaderError, match="needs field.motif `lattice`"):
        load_header(
            {"gradient": "aieng", "field": {"motif": "flow"}, "targets": TWO_CIRCLES,
             "forces": [{"force": "membrane"}]},
            PUBLICATION,
        )


@needs_kit
def test_title_must_be_none_or_overlay():
    with pytest.raises(HeaderError, match="title is 'banner'"):
        load_header({"gradient": "aieng", "title": "banner"}, PUBLICATION)
