"""Brand resolution, including the web block.

The web block exists because motion, generative grounds, and the pixel motif have
no meaning in the Pillow and DOCX paths, so they do not belong in PALETTE/TOKENS.
Before it was wired up, `brands/vector-web/` sat on disk and `load_brand` could
not reach it: `_brand_file` only globbed `brands/*.json`, so the directory was
invisible with no error to say so. These tests hold that door open.
"""

from __future__ import annotations

import json

import pytest

from blog_figures import theme


@pytest.fixture(autouse=True)
def _restore_brand():
    """Every test here mutates module globals, which are process-wide."""
    yield
    theme.load_brand("vector")


def test_vector_brand_carries_a_web_block():
    theme.load_brand("vector")
    assert theme.WEB, "the vector brand should resolve its web block"


def test_nested_brand_is_reachable_by_name():
    """A brand shipping assets lives in its own directory; it must still resolve."""
    theme.load_brand("vector-web")
    assert theme.ACTIVE_BRAND == "vector-web"


def test_unknown_brand_names_the_available_ones():
    with pytest.raises(KeyError) as excinfo:
        theme.load_brand("no-such-brand")
    message = str(excinfo.value)
    assert "vector" in message
    assert "vector-web" in message, "nested brands must appear in the available set"


def test_lattice_seed_matches_the_institute_pattern():
    """28 cells on a 13x8 grid, transcribed from the AI Engineering hero SVG.

    The count is asserted because a transcription that silently drops a cell still
    renders a plausible-looking lattice. One was dropped exactly that way.
    """
    theme.load_brand("vector")
    lattice = theme.WEB["pixel_lattice"]
    cells = lattice["seed_cells"]
    assert len(cells) == 28
    assert len({tuple(c) for c in cells}) == 28, "seed cells must be unique"
    cols, rows = lattice["seed_grid"]["cols"], lattice["seed_grid"]["rows"]
    assert (cols, rows) == (13, 8)
    for x, y in cells:
        assert 0 <= x < cols and 0 <= y < rows, f"cell ({x},{y}) is outside the grid"


def test_gradient_pairs_are_two_hues_each():
    """The shader mixes between exactly two colours; a third has nowhere to go."""
    theme.load_brand("vector")
    for pair in theme.WEB["fluid_gradient"]["approved_pairs"]:
        assert set(pair) >= {"name", "a", "b"}
        for key in ("a", "b"):
            assert pair[key].startswith("#") and len(pair[key]) == 7, pair


def test_a_brand_without_a_web_block_degrades_rather_than_raising(tmp_path):
    minimal = tmp_path / "plain.json"
    minimal.write_text(json.dumps({"name": "plain", "palette": {"pink": "#FF00AA"}}))
    theme.load_brand(str(minimal))
    assert theme.WEB == {}
    assert theme.PALETTE["pink"] == "#FF00AA"


def test_a_web_block_pointing_nowhere_says_so(tmp_path):
    broken = tmp_path / "broken.json"
    broken.write_text(json.dumps({"name": "broken", "web": "missing/web.json"}))
    with pytest.raises(KeyError) as excinfo:
        theme.load_brand(str(broken))
    assert "does not exist" in str(excinfo.value)
