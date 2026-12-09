"""Scene compiler tests.

These target the things that cannot be seen by reading the code and were only
ever caught by rendering a PNG and squinting at it: geometry that lands off
frame, text that survives compilation but not the panel scale, and the two
renderers drifting apart.
"""

from __future__ import annotations

import math

import pytest
from PIL import Image

from blog_figures import motion


def _wheels(**overrides):
    content = {
        "template": "sliced-wheels",
        "radius": 180,
        "wheels": [
            {
                "id": "left",
                "label": "Left control",
                "fill": "accent.support",
                "slices": ["One", "Two", "Three", "Four"],
            },
            {
                "id": "right",
                "label": "Right control",
                "fill": "accent.primary",
                "slices": ["Alpha", "Beta", "Gamma", "Delta"],
            },
        ],
        "beats": [
            {"label": "a", "caption": "a", "layout": "overlapped", "slices": "hidden"},
            {"label": "b", "caption": "b", "layout": "separated", "slices": "shown"},
            {"label": "c", "caption": "c", "turn": "left", "by": 1},
        ],
    }
    content.update(overrides)
    return content


def _dial(**overrides):
    content = {
        "template": "radial-dial",
        "outer_radius": 268,
        "ring_gap": 104,
        "rings": [
            {"id": "outer", "label": "Outer", "detents": ["A", "B", "C", "D"]},
            {"id": "inner", "label": "Inner", "detents": ["W", "X", "Y", "Z"]},
        ],
        "beats": [
            {"label": "a", "caption": "a", "reveal": True},
            {"label": "b", "caption": "b", "turn": "inner", "by": 1},
        ],
    }
    content.update(overrides)
    return content


# ------------------------------------------------------------------ primitives


def test_rotated_radial_element_is_not_clipped():
    """A tick far from its pivot must survive rotation at every angle.

    Regression: the scratch canvas used to be sized from the tile, not from the
    distance to the pivot, so every radial element except one at 0 degrees was
    silently clipped away.
    """
    ink = motion.rgb("line.strong")
    for degrees in (0, 45, 90, 180, 270, 315):
        actor = motion.Actor(
            id="tick",
            kind="rule",
            x=200,
            y=200,
            rotate=degrees,
            props={"w": 40, "inset": 120, "thickness": 6, "fill": "line.strong", "radial": True},
        )
        base = Image.new("RGB", (400, 400), (255, 255, 255))
        motion._draw_actor(base, actor, {"x": 200, "y": 200, "scale": 1, "opacity": 1, "rotate": degrees}, 1.0)
        painted = [xy for xy, px in zip(_coords(base), _pixels(base)) if px == ink]
        assert painted, f"nothing drawn at {degrees} degrees"
        # It must land on the far side of the pivot, at the inset radius.
        far = max(math.dist(xy, (200, 200)) for xy in painted)
        assert 140 <= far <= 170, f"tick at {degrees} degrees landed at radius {far:.0f}"


def _pixels(image):
    raw = image.convert("RGB").tobytes()
    return [tuple(raw[i : i + 3]) for i in range(0, len(raw), 3)]


def _coords(image: Image.Image):
    return ((x, y) for y in range(image.height) for x in range(image.width))


def test_upright_label_keeps_glyphs_level_while_orbiting():
    """`upright` orbits the anchor without turning the glyphs.

    The label's ink must occupy the same *height* at every angle, which is only
    true if the glyphs are not rotating with the ring.
    """
    heights = []
    for degrees in (0, 90, 180, 270):
        actor = motion.Actor(
            id="label",
            kind="text",
            x=200,
            y=200,
            rotate=degrees,
            props={
                "text": "Hybrid",
                "size": 20,
                "bold": True,
                "align": "middle",
                "fill": "line.strong",
                "offset_x": 120,
                "upright": True,
            },
        )
        base = Image.new("RGB", (400, 400), (255, 255, 255))
        motion._draw_actor(
            base, actor, {"x": 200, "y": 200, "scale": 1, "opacity": 1, "rotate": degrees}, 1.0
        )
        rows = [y for (x, y), px in zip(_coords(base), _pixels(base)) if px != (255, 255, 255)]
        assert rows, f"nothing drawn at {degrees} degrees"
        heights.append(max(rows) - min(rows))
    assert max(heights) - min(heights) <= 2, f"glyph height varied with angle: {heights}"


def test_non_animatable_property_is_rejected():
    """Only the five compositor-safe properties tween, so the two renderers agree."""
    with pytest.raises(motion.SceneError, match="non-animatable"):
        motion.build_scene(
            {
                "canvas": {"width": 400, "height": 200},
                "actors": [{"id": "c", "kind": "circle", "x": 100, "y": 100, "r": 40}],
                "beats": [
                    {"caption": "one"},
                    {"caption": "two", "set": {"c": {"r": 80}}},
                ],
            }
        )


# -------------------------------------------------------------------- staging


def test_single_beat_scene_is_rejected():
    with pytest.raises(motion.SceneError, match="at least two beats"):
        motion.build_scene(
            {
                "canvas": {"width": 400, "height": 200},
                "actors": [{"id": "c", "kind": "circle", "x": 10, "y": 10, "r": 4}],
                "beats": [{"caption": "only one"}],
            }
        )


def test_turn_counts_settings_not_degrees():
    scene = motion.build_scene(_wheels())
    left = [row for row in scene.readout if row.label == "Left control"][0]
    right = [row for row in scene.readout if row.label == "Right control"][0]
    assert left.values[-1] == "Two", "one turn should advance exactly one slice"
    assert right.values[-1] == "Alpha", "the untouched wheel must not move"


def test_readout_has_one_reading_per_beat():
    scene = motion.build_scene(_wheels())
    for row in scene.readout:
        assert len(row.values) == len(scene.beats)


def test_turning_an_unknown_control_names_the_known_ones():
    content = _wheels()
    content["beats"][2]["turn"] = "middle"
    with pytest.raises(motion.SceneError, match="known: left, right"):
        motion.build_scene(content)


def test_label_too_wide_for_its_slice_is_rejected_with_a_fix():
    content = _wheels(radius=90)
    with pytest.raises(motion.SceneError) as error:
        motion.build_scene(content)
    message = str(error.value)
    assert "short:" in message and "radius" in message, message


def test_dial_label_too_wide_for_its_band_is_rejected():
    content = _dial(ring_gap=210)
    content["rings"][1]["detents"] = ["A considerably longer setting", "B", "C", "D"]
    with pytest.raises(motion.SceneError):
        motion.build_scene(content)


def test_dial_short_form_shows_on_the_ring_and_full_name_in_the_readout():
    content = _dial()
    content["rings"][0]["detents"] = [
        {"name": "Hybrid search", "short": "Hybrid"},
        "B",
        "C",
        "D",
    ]
    scene = motion.build_scene(content)
    label = scene.actor("outer-label-0")
    assert label.props["text"] == "Hybrid"
    assert scene.readout[0].values[0] == "Hybrid search"


# --------------------------------------------------------------------- panels


def test_panel_text_is_measured_against_the_canvas():
    """The check that was missing when unreadable figure text shipped.

    Panels scale geometry to fit, so a label declared at 52px can render at 9px.
    The measurement has to reflect the panel, not the spec.
    """
    scene = motion.build_scene(
        {
            "template": "overlap-continuum",
            "circles": {"a": {"label": "A", "short": "A"}, "b": {"label": "B", "short": "B"}},
            "stages": [
                {"label": "one", "overlap": 0.1, "size": 0.5, "caption": "one"},
                {"label": "two", "overlap": 1.0, "size": 1.0, "caption": "two"},
            ],
        }
    )
    sizes = motion.panel_text_sizes(scene, (560, 300))
    assert sizes, "expected the panel legend glyphs to be measurable"
    assert all(size >= motion.PANEL_MIN_TEXT_PX for size in sizes.values()), sizes

    # The same glyphs in a much smaller panel must be reported as too small.
    cramped = motion.panel_text_sizes(scene, (150, 90))
    assert any(size < motion.PANEL_MIN_TEXT_PX for size in cramped.values()), cramped


def test_hidden_panel_actors_are_excluded_from_measurement_and_bounds():
    scene = motion.build_scene(_wheels())
    assert not any(key.endswith("-label-0") for key in motion.panel_text_sizes(scene, (253, 300)))


def test_panel_layer_actors_are_absent_from_the_animation():
    """`layer: panel` is the mirror of `layer: rail` and must not leak into the SVG."""
    scene = motion.build_scene(
        {
            "template": "overlap-continuum",
            "circles": {"a": {"label": "A", "short": "A"}, "b": {"label": "B", "short": "B"}},
            "stages": [
                {"label": "one", "overlap": 0.1, "size": 0.5, "caption": "one"},
                {"label": "two", "overlap": 1.0, "size": 1.0, "caption": "two"},
            ],
        }
    )
    svg = motion.render_svg(scene, description="test")
    assert "a-substrate-glyph" not in svg
    assert any(actor.id == "substrate-glyph" for actor in scene.actors)


def test_geometry_bounds_cover_every_keyframe():
    """A dial mid-turn must not leave the panel it was laid out for."""
    scene = motion.build_scene(_wheels())
    x0, y0, x1, y1 = motion._geometry_bounds(scene)
    tracks = motion._tracks(scene)
    for actor in scene.actors:
        if motion._panel_actor(actor) is None or actor.kind not in {"circle", "wedge"}:
            continue
        for state in tracks[actor.id]:
            radius = float(actor.props.get("r", 0)) * state["scale"]
            assert x0 <= state["x"] - radius and state["x"] + radius <= x1
            assert y0 <= state["y"] - radius and state["y"] + radius <= y1


# ------------------------------------------------------------------- renderers


@pytest.mark.parametrize("content", [_wheels(), _dial()])
def test_svg_is_self_contained(content):
    scene = motion.build_scene(content)
    svg = motion.render_svg(scene, description="test")
    assert "<script" not in svg
    assert "http://www.w3.org/2000/svg" in svg
    for scheme in ("https://", "url(", "@import", "xlink:href"):
        assert scheme not in svg.replace("http://www.w3.org/2000/svg", ""), scheme


@pytest.mark.parametrize("content", [_wheels(), _dial()])
def test_svg_settles_on_the_terminal_frame(content):
    """The resting style is the reduced-motion frame, so it must be the last beat."""
    scene = motion.build_scene(content)
    svg = motion.render_svg(scene, description="test")
    assert "prefers-reduced-motion" in svg
    assert "animation:none !important" in svg
    assert "1 both;" in svg, "animations must play once and fill forwards"
    assert "infinite" not in svg


@pytest.mark.parametrize("content", [_wheels(), _dial()])
def test_every_beat_renders_in_both_renderers(content):
    scene = motion.build_scene(content)
    for beat in scene.beats:
        frame = motion.render_at(scene, beat.at)
        assert frame.size == (scene.width, scene.height)
        panel = motion.render_panel(scene, beat.at, (253, 320))
        assert panel.size == (253, 320)


def test_panels_differ_between_beats():
    """If two beats look identical the scene is a still played slowly."""
    scene = motion.build_scene(_wheels())
    panels = [motion.render_panel(scene, beat.at, (300, 340)).tobytes() for beat in scene.beats]
    assert len(set(panels)) == len(panels), "some beats render identical panels"


# ---------------------------------------------------------------- still layout


def test_caption_budget_matches_what_the_renderer_draws():
    """A row must reserve exactly the space its caption block will occupy.

    Regression: the budget rounded the per-line advance down, which is invisible
    on a two-line caption and prints the note over the next row on a six-line one.
    """
    from PIL import ImageDraw

    from blog_figures import families
    from blog_figures.imaging import wrap
    from blog_figures.theme import font

    scratch = ImageDraw.Draw(Image.new("RGB", (1, 1)))
    beat = motion.Beat(
        at=0,
        label="Each carries its own menu",
        caption=(
            "These are not one ladder. The substrate wheel is how the corpus is "
            "represented; the loop wheel is what the control flow does. Reranking is "
            "neither: it stacks on top of whichever substrate you pick."
        ),
        note="flat chunks, single pass",
    )
    panel_w = 360
    budget = families._caption_height(beat, panel_w, scratch)

    step24, step20 = int(24 * families.LINE_SPACING), int(20 * families.LINE_SPACING)
    drawn = step24 * len(wrap(scratch, f"9. {beat.label}", font(24, bold=True), panel_w))
    drawn += families.BLOCK_GAP + step24 * len(wrap(scratch, beat.caption, font(24), panel_w))
    drawn += families.BLOCK_GAP + step20 * len(wrap(scratch, beat.note, font(20), panel_w))
    assert budget >= drawn, f"budget {budget} < drawn {drawn}"


# --------------------------------------------------------------- propagation


def _propagation_content(**overrides):
    content = {
        "template": "propagation",
        "sides": [
            {
                "id": "index",
                "label": "Chunk index",
                "seed": "c0",
                "nodes": [
                    {"id": f"c{i}", "x": (i % 3) / 2, "y": (i // 3) / 2} for i in range(6)
                ],
                "edges": [],
            },
            {
                "id": "graph",
                "label": "Knowledge graph",
                "seed": "g0",
                "nodes": [
                    {"id": f"g{i}", "x": (i % 3) / 2, "y": (i // 3) / 2} for i in range(6)
                ],
                "edges": [["g0", "g1"], ["g1", "g2"], ["g2", "g3"]],
            },
        ],
        "hops": [0, 1, 2],
        "beats": [{"label": f"{n} hops", "caption": "c"} for n in (0, 1, 2)],
    }
    content.update(overrides)
    return content


def test_structure_with_no_edges_never_spreads():
    """A vector index is a graph with no edges, and that is the whole comparison.

    If the zero-edge side ever grew, the figure would be arguing the opposite of
    the sentence it illustrates.
    """
    scene = motion.build_scene(_propagation_content())
    index_row = next(row for row in scene.readout if row.label == "Chunk index")
    assert index_row.values == ["1 of 6 nodes"] * 3

    graph_row = next(row for row in scene.readout if row.label == "Knowledge graph")
    counts = [int(value.split()[0]) for value in graph_row.values]
    assert counts == sorted(counts), "reach cannot shrink as the hop count grows"
    assert counts[0] == 1 and counts[-1] > counts[0]


def test_propagation_rejects_an_edge_to_a_node_that_does_not_exist():
    content = _propagation_content()
    content["sides"][1]["edges"].append(["g0", "nowhere"])
    with pytest.raises(motion.SceneError, match="unknown node"):
        motion.build_scene(content)


def test_propagation_requires_one_beat_per_hop_step():
    content = _propagation_content(hops=[0, 1, 2, 3])
    with pytest.raises(motion.SceneError, match="one beat per step"):
        motion.build_scene(content)


# -------------------------------------------------------------- fault gallery


def _fault_content(**overrides):
    content = {
        "template": "fault-gallery",
        "graph": {
            "nodes": [
                {"id": "a", "x": 0.5, "y": 0.0, "label": "A"},
                {"id": "b", "x": 0.0, "y": 1.0, "label": "B"},
                {"id": "c", "x": 1.0, "y": 1.0, "label": "C"},
            ],
            "edges": [["a", "b"], ["a", "c"]],
        },
        "healthy": {"label": "Healthy", "caption": "intact", "state": "intact"},
        "faults": [
            {
                "label": "Dropped edge",
                "caption": "an edge went missing",
                "state": "one edge dropped",
                "lost_edges": [["a", "b"]],
                "flag_nodes": ["b"],
            },
            {
                "label": "Split entity",
                "caption": "one thing became two",
                "state": "two nodes",
                "added_nodes": [{"id": "b2", "x": 0.25, "y": 0.6, "label": "B'"}],
                "added_edges": [["a", "b2"]],
            },
        ],
        "constant": {"label": "Query API", "value": "still answers"},
    }
    content.update(overrides)
    return content


def test_lost_elements_fade_rather_than_disappear():
    """A missing thing has to stay on screen to read as missing.

    Dropping the actor entirely renders a graph that simply looks different, and
    the reader has no way to see which edge is the one that went.
    """
    scene = motion.build_scene(_fault_content())
    dropped = scene.beats[1].set["edge-0"]["opacity"]
    assert 0 < dropped < 0.5, "a lost edge is a ghost, not an absence"
    assert scene.beats[0].set["edge-0"]["opacity"] == 1.0


def test_a_node_a_fault_introduces_is_hidden_in_every_other_beat():
    scene = motion.build_scene(_fault_content())
    visibility = [beat.set["node-b2"]["opacity"] for beat in scene.beats]
    assert visibility == [0.0, 0.0, 1.0]
    # Its edge arrives with it.
    assert scene.beats[2].set["edge-2"]["opacity"] == 1.0
    assert scene.beats[0].set["edge-2"]["opacity"] == 0.0


def test_losing_a_node_also_dims_the_edges_that_reached_it():
    """Otherwise an edge is left hanging in space with nothing on its end."""
    content = _fault_content()
    content["faults"][0] = {
        "label": "Missing node",
        "caption": "c",
        "lost_nodes": ["c"],
    }
    scene = motion.build_scene(content)
    assert scene.beats[1].set["node-c"]["opacity"] < 0.5
    assert scene.beats[1].set["edge-1"]["opacity"] < 0.5, "a->c should go with c"
    assert scene.beats[1].set["edge-0"]["opacity"] == 1.0, "a->b is untouched"


def test_a_constant_readout_repeats_in_every_beat():
    """The point of some figures is the value that does not move."""
    scene = motion.build_scene(_fault_content())
    row = next(row for row in scene.readout if row.label == "Query API")
    assert row.values == ["still answers"] * len(scene.beats)


def test_fault_gallery_rejects_damage_to_an_edge_the_graph_does_not_have():
    content = _fault_content()
    content["faults"][0]["lost_edges"] = [["b", "c"]]
    with pytest.raises(motion.SceneError, match="not in the graph"):
        motion.build_scene(content)


def test_fault_gallery_matches_an_edge_given_in_either_direction():
    content = _fault_content()
    content["faults"][0]["lost_edges"] = [["b", "a"]]
    scene = motion.build_scene(content)
    assert scene.beats[1].set["edge-0"]["opacity"] < 0.5


def test_fault_gallery_needs_something_to_compare():
    with pytest.raises(motion.SceneError, match="at least two faults"):
        motion.build_scene(_fault_content(faults=[{"label": "only one", "caption": "c"}]))


# ------------------------------------------------- sliced-wheels: driven overlap


def _overlap_wheels(agent_overlaps=(0.0, 0.2, 0.4, 0.4), **overrides):
    content = {
        "template": "sliced-wheels",
        "radius": 188,
        "wheels": [
            {
                "id": "substrate",
                "label": "Retrieval substrate",
                "slices": [{"name": n, "short": n} for n in ("Flat", "Hier", "Hybrid", "Graph")],
            },
            {
                "id": "agent",
                "label": "What the agent does",
                "slices": [
                    {"name": n, "short": n, "overlap": o}
                    for n, o in zip(("Shot", "Split", "ReAct", "Judge"), agent_overlaps)
                ],
            },
        ],
        "beats": [
            {"label": "a", "caption": "a", "layout": "separated"},
            {"label": "b", "caption": "b", "layout": "separated", "turn": "agent", "by": 1},
        ],
    }
    content.update(overrides)
    return content


def _wheel_x(control, choice, wheel_id):
    return control.states[choice][f"{wheel_id}-slice-0"]["x"]


def test_overlap_zero_puts_the_wheels_exactly_tangent():
    """Same reading of overlap as the two-circle figure: 0 means touching.

    Baseline RAG and a single-shot agent are the same claim in two figures, so
    they have to be the same picture.
    """
    scene = motion.build_scene(_overlap_wheels())
    agent = next(c for c in scene.controls if c.id == "agent")
    substrate = next(c for c in scene.controls if c.id == "substrate")

    gap = _wheel_x(agent, 0, "agent") - _wheel_x(substrate, 0, "substrate")
    assert gap == pytest.approx(2 * 188), "overlap 0 is centres two radii apart"


def test_more_overlap_moves_the_driving_wheel_closer():
    scene = motion.build_scene(_overlap_wheels())
    agent = next(c for c in scene.controls if c.id == "agent")
    anchor = next(c for c in scene.controls if c.id == "substrate")
    base = _wheel_x(anchor, 0, "substrate")
    gaps = [_wheel_x(agent, choice, "agent") - base for choice in range(4)]
    assert gaps == sorted(gaps, reverse=True), "a larger overlap is a smaller gap"
    assert gaps[2] == pytest.approx(gaps[3]), "equal overlap values must not drift apart"


def test_the_wheel_that_does_not_drive_never_moves():
    """The figure's whole claim is that one knob moves without the other."""
    scene = motion.build_scene(_overlap_wheels())
    substrate = next(c for c in scene.controls if c.id == "substrate")
    positions = {_wheel_x(substrate, choice, "substrate") for choice in range(4)}
    assert len(positions) == 1


def test_the_still_wheel_yields_its_facing_label_only_where_the_wheels_meet():
    """Two overlapping wheels put their facing labels in the same place.

    The wheel that holds still yields, but only for the settings of the moving
    wheel that bring the labels together. Written into the held wheel's own
    state, the suppression fired at every reading including the separated one,
    and a reader saw a wheel missing a label for no visible reason.
    """
    scene = motion.build_scene(_overlap_wheels())

    # Neither wheel's own states hide a label: that is no longer their job.
    for wheel_id in ("substrate", "agent"):
        control = next(c for c in scene.controls if c.id == wheel_id)
        for choice in range(4):
            shown = [
                control.states[choice][f"{wheel_id}-label-{slot}"]["opacity"] for slot in range(4)
            ]
            assert shown == [1.0] * 4, (wheel_id, choice)

    # The yielding is a pair rule: it names both settings and touches one label,
    # the held wheel's at three o'clock for that setting.
    assert scene.pair_rules, "overlapping settings need a rule between them"
    for rule in scene.pair_rules:
        assert set(rule.when) == {"substrate", "agent"}
        facing = (rule.when["substrate"] + 1) % 4
        assert rule.set == {f"substrate-label-{facing}": {"opacity": 0.0}}, (
            "exactly the label at three o'clock"
        )

    driving = {rule.when["agent"] for rule in scene.pair_rules}
    # Tangent wheels (overlap 0) leave more than a label's width of clear ground.
    assert 0 not in driving
    # At overlap 0.4 the hubs sit closer than two label radii, so every substrate
    # setting has to yield to that agent setting.
    assert {r.when["substrate"] for r in scene.pair_rules if r.when["agent"] == 2} == set(range(4))


def test_only_one_wheel_may_drive_the_overlap():
    content = _overlap_wheels()
    for item in content["wheels"][0]["slices"]:
        item["overlap"] = 0.1
    with pytest.raises(motion.SceneError, match="only one wheel"):
        motion.build_scene(content)


def test_a_wheel_that_moves_must_say_where_for_every_setting():
    content = _overlap_wheels()
    del content["wheels"][1]["slices"][2]["overlap"]
    with pytest.raises(motion.SceneError, match="every setting"):
        motion.build_scene(content)


def test_overlap_outside_zero_to_one_is_rejected():
    with pytest.raises(motion.SceneError, match="between 0 and 1"):
        motion.build_scene(_overlap_wheels(agent_overlaps=(0.0, 0.2, 1.6, 0.4)))
