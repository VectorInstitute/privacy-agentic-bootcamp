"""The Life score: the object vocabulary, placement, and what the build refuses.

Conway's Life erases anything that is not a still life, an oscillator, or a
spaceship. That makes a header seeded with a picture worthless within about
thirty generations, and it makes every failure in this subsystem *silent*: the
banner still renders, it just renders something nobody wrote. Every test here
covers a defect that shipped a valid-looking image during development.
"""

from __future__ import annotations

import json
import subprocess

import pytest

from blog_figures import theme
from blog_figures.header import (
    MAX_SKIPPED_FRACTION,
    MIN_LIVE_CELLS,
    HeaderError,
    _check_placement,
    load_header,
    text_alternative,
)

try:
    from blog_figures.component.catalogue import WEB_ROOT, require_kit

    require_kit()
    KIT = True
except Exception:  # pragma: no cover - environment dependent
    KIT = False

needs_kit = pytest.mark.skipif(not KIT, reason="browser layer / kit bundle not installed")

PUBLICATION = {"title": "When retrieval becomes agentic", "category": "AI Engineering"}


@pytest.fixture(autouse=True)
def _brand():
    theme.load_brand("vector")


def _life(expression: str):
    """Evaluate an expression against the real life.js, so nothing is mirrored."""
    result = subprocess.run(
        ["node", "--input-type=module", "-e",
         "import * as life from './kit/header/life.js';"
         f"console.log(JSON.stringify({expression}))"],
        cwd=WEB_ROOT, capture_output=True, text=True, timeout=60,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


def _rng():
    """A deterministic stand-in for the header's PRNG, defined inline in JS."""
    return (
        "(() => { let a = 12345; return () => { a |= 0; a = (a + 0x6d2b79f5) | 0;"
        " let t = Math.imul(a ^ (a >>> 15), 1 | a);"
        " t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;"
        " return ((t ^ (t >>> 14)) >>> 0) / 4294967296; }; })()"
    )


# ------------------------------------------------------------------- the rule


@needs_kit
def test_the_field_is_bounded_so_a_gun_survives():
    """The failure this replaced: a torus fed a gun its own output.

    On a wrapped field the glider stream comes back around into the gun and
    destroys it, so a composition built around something that "keeps producing"
    was ash by the opening frame. Bounded, the spaceships leave.
    """
    alive = _life(
        "(() => {"
        "  const cols = 90, rows = 60;"
        "  let a = new Uint8Array(cols * rows), b = new Uint8Array(cols * rows);"
        "  for (const [x, y] of life.OBJECTS.gun.cells) a[y * cols + x] = 1;"
        "  const counts = [];"
        "  for (let g = 0; g <= 600; g++) {"
        "    if (g % 150 === 0) counts.push(a.reduce((n, v) => n + v, 0));"
        "    life.step(a, cols, rows, b); const t = a; a = b; b = t;"
        "  }"
        "  return counts;"
        "})()"
    )
    # A gun in a bounded field settles to a steady population: the gun itself
    # plus whatever part of the stream is still on the board.
    assert all(count > 30 for count in alive), f"the gun died: {alive}"


@needs_kit
def test_a_still_life_is_still():
    """The claim the score rests on: a block never changes on its own."""
    changed = _life(
        "(() => {"
        "  const cols = 20, rows = 20;"
        "  let a = new Uint8Array(cols * rows), b = new Uint8Array(cols * rows);"
        "  for (const [x, y] of life.OBJECTS.block.cells) a[(y + 8) * cols + x + 8] = 1;"
        "  const first = Array.from(a);"
        "  for (let g = 0; g < 50; g++) { life.step(a, cols, rows, b); const t = a; a = b; b = t; }"
        "  return first.some((v, i) => v !== a[i]);"
        "})()"
    )
    assert changed is False


# --------------------------------------------------------------- placement


@needs_kit
def test_a_disc_centre_is_not_read_as_a_literal_placement():
    """A disc names its centre with `at`, and `at` used to win.

    The whole population landed on one cell, all but the first was rejected for
    overlap, and the banner rendered a single block where a body was written.
    """
    placed = _life(
        "life.placeScore({population: [{object: 'block', arrange: 'disc',"
        " at: [0.5, 0.5], radius: 0.4, count: 12}]},"
        f" {{cols: 60, rows: 40, random: {_rng()}}}).placed.length"
    )
    assert placed >= 10, f"only {placed} of 12 placed"


@needs_kit
def test_packing_orders_from_the_centre_outward():
    """A count too small for the circle must thin the rim, not hole the middle."""
    spots = _life(
        "life.placeScore({population: [{object: 'block', arrange: 'pack',"
        " at: [0.5, 0.5], radius: 0.4, pitch: 5, count: 6}]},"
        f" {{cols: 60, rows: 40, random: {_rng()}}}).placed"
        ".map(p => Math.hypot(p.x - 30, p.y - 20))"
    )
    assert spots[0] == min(spots), "the first object placed must be the innermost"


@needs_kit
def test_placement_keeps_objects_apart():
    """Two Life objects a cell apart annihilate each other within a few steps."""
    placed = _life(
        "life.placeScore({margin: 2, population: [{object: 'block',"
        " arrange: 'scatter', count: 400}]},"
        f" {{cols: 30, rows: 20, random: {_rng()}}}).placed"
    )
    for i, a in enumerate(placed):
        for b in placed[i + 1:]:
            assert max(abs(a["x"] - b["x"]), abs(a["y"] - b["y"])) > 2, (
                f"objects at {a['x']},{a['y']} and {b['x']},{b['y']} are touching"
            )


@needs_kit
def test_placement_is_reproducible():
    expression = (
        "life.placeScore({population: [{object: 'boat', arrange: 'scatter', count: 20}]},"
        f" {{cols: 50, rows: 30, random: {_rng()}}}).placed.map(p => [p.x, p.y])"
    )
    assert _life(expression) == _life(expression)


# -------------------------------------------------------------- spec checks


@needs_kit
def test_an_unknown_object_lists_them_by_behaviour():
    """The error has to teach the rule, because the rule is why the score exists."""
    with pytest.raises(HeaderError) as excinfo:
        load_header(
            {"field": {"motif": "lattice", "score": {"population": [{"object": "spiral"}]}}},
            PUBLICATION,
        )
    message = str(excinfo.value)
    assert "spiral" in message
    assert "glider" in message and "travels forever" in message
    assert "BEHAVIOUR" in message


@needs_kit
def test_a_score_needs_the_lattice():
    with pytest.raises(HeaderError) as excinfo:
        load_header(
            {"field": {"motif": "flow", "score": {"population": [{"object": "block", "at": [0, 0]}]}}},
            PUBLICATION,
        )
    assert "lattice" in str(excinfo.value)


@needs_kit
def test_a_disc_without_a_radius_is_rejected():
    """Without it every object collapses onto the centre point."""
    with pytest.raises(HeaderError) as excinfo:
        load_header(
            {"field": {"motif": "lattice", "score": {"population": [
                {"object": "block", "arrange": "disc", "at": [0.5, 0.5], "count": 9}
            ]}}},
            PUBLICATION,
        )
    assert "radius" in str(excinfo.value)


@needs_kit
def test_an_empty_population_is_rejected():
    with pytest.raises(HeaderError) as excinfo:
        load_header({"field": {"motif": "lattice", "score": {"population": []}}}, PUBLICATION)
    assert "empty" in str(excinfo.value)


# ------------------------------------------------------- the placement report


def test_a_score_that_mostly_did_not_fit_fails_the_build():
    """It renders. It renders something nobody wrote, which is worse."""
    with pytest.raises(HeaderError) as excinfo:
        _check_placement({
            "placed": 4,
            "alive": 400,
            "grid": {"cols": 70, "rows": 44},
            "skipped": [
                {"object": "block", "arrange": "disc", "reason": "no room after 40 attempts"}
            ] * 16,
        })
    message = str(excinfo.value)
    assert "16 of 20" in message
    assert f"{MAX_SKIPPED_FRACTION:.0%}" in message
    # The target is computed for the reader rather than described.
    # 0.4 of the shorter side of a 70x44 grid.
    assert "18 cells" in message, "the error must say what a radius means in cells"


def test_a_score_that_did_fit_passes():
    _check_placement({"placed": 20, "alive": 400, "grid": {"cols": 70, "rows": 44}, "skipped": []})


def test_a_field_that_decayed_to_nothing_fails_the_build():
    """A long warmup over unstable objects leaves a banner with nothing on it."""
    with pytest.raises(HeaderError) as excinfo:
        _check_placement({"placed": 20, "alive": 3, "grid": {"cols": 70, "rows": 44},
                          "skipped": []})
    message = str(excinfo.value)
    assert f"below {MIN_LIVE_CELLS}" in message
    assert "warmup" in message


def test_motifs_that_report_nothing_are_left_alone():
    _check_placement(None)


# ---------------------------------------------------------- the text it earns


@needs_kit
def test_the_text_alternative_carries_what_the_score_means():
    """`means` never renders, so this is the only place it can land."""
    header = load_header(
        {"field": {"motif": "lattice", "score": {"population": [
            {"object": "block", "arrange": "pack", "at": [0.7, 0.5], "radius": 0.3,
             "count": 12, "means": "a settled body of retrieval"},
            {"object": "gun", "at": [0.1, 0.3], "means": "the agent, which keeps producing"},
        ]}}},
        PUBLICATION,
    )
    text = text_alternative(header)
    assert "a settled body of retrieval" in text
    assert "the agent, which keeps producing" in text
    assert "decorative" in text


# ------------------------------------------------------- homeostasis

@needs_kit
def test_homeostasis_preserves_genome_under_attack():
    """A scored field with homeostasis keeps its composition where raw Life erases it.

    Place a gun and some blocks, run 500 generations. Without homeostasis the blocks
    are gone (gliders eat them). With homeostasis a significant fraction of block cells
    remain alive - the field self-repairs faster than it is destroyed.
    """
    import subprocess, tempfile, os

    def _run_script(js_source):
        fd, path = tempfile.mkstemp(suffix=".mjs", dir=WEB_ROOT)
        try:
            os.write(fd, js_source.encode("utf-8"))
            os.close(fd)
            result = subprocess.run(
                ["node", path],
                cwd=WEB_ROOT, capture_output=True, text=True, timeout=60,
            )
            assert result.returncode == 0, result.stderr[:500]
            return json.loads(result.stdout)
        finally:
            os.unlink(path)

    NO_HEAL_JS = (
        'import * as life from "./kit/header/life.js";\n'
        "const C=90,R=56;\n"
        "let a=new Uint8Array(C*R),b=new Uint8Array(C*R);\n"
        "const S={margin:1,population:[\n"
        "{object:'gun',at:[0.02,0.10]},\n"
        "{object:'block',arrange:'pack',at:[0.44,0.52],radius:0.20,pitch:4,count:5},\n"
        "{object:'block',arrange:'disc',at:[0.70,0.60],radius:0.12,pitch:4,count:3}\n"
        "]};\n"
        "const r=(()=>{let s=42>>>0;return()=>{s|=0;s=(s+0x6d2b79f5)|0;\n"
        "let t=Math.imul(s^(s>>>15),1|s);t=(t+Math.imul(t^(s>>>7),61|s))^t;\n"
        "return((t^(t>>>14))>>>0)/4294967296;}})();\n"
        "const{placed}=life.placeScore(S,{cols:C,rows:R,random:r});\n"
        "const gn=placed.filter(p=>['still','oscillator','gun'].includes(life.OBJECTS[p.entry.object]?.behaviour));\n"
        "for(const i of placed)for(const[cx,cy]of i.cells)\n"
        "if(i.x+cx>=0&&i.y+cy>=0&&i.x+cx<C&&i.y+cy<R)a[(i.y+cy)*C+i.x+cx]=1;\n"
        "for(let g=0;g<500;g++){life.step(a,C,R,b);const t=a;a=b;b=t;}\n"
        "let ba=0,bt=0;\n"
        "for(const o of gn){if(o.entry.object!=='block')continue;\n"
        "for(const[cx,cy]of o.cells){bt++;const x=o.x+cx,y=o.y+cy;\n"
        "if(x>=0&&y>=0&&x<C&&y<R&&a[y*C+x])ba++;}}\n"
        'console.log(JSON.stringify({blockAlive:ba,blockTotal:bt}))\n'
    )

    no_heal = _run_script(NO_HEAL_JS)
    # Without healing, gliders destroy most of the block composition (< 50% survive)
    assert no_heal["blockAlive"] < no_heal["blockTotal"] * 0.50

    WITH_HEAL_JS = (
        'import * as life from "./kit/header/life.js";\n'
        "const C=90,R=56;\n"
        "let a=new Uint8Array(C*R),b=new Uint8Array(C*R);\n"
        "const ag=new Float32Array(C*R);\n"
        "const S={margin:1,population:[\n"
        "{object:'gun',at:[0.02,0.10]},\n"
        "{object:'block',arrange:'pack',at:[0.44,0.52],radius:0.20,pitch:4,count:5},\n"
        "{object:'block',arrange:'disc',at:[0.70,0.60],radius:0.12,pitch:4,count:3}\n"
        "]};\n"
        "const r=(()=>{let s=42>>>0;return()=>{s|=0;s=(s+0x6d2b79f5)|0;\n"
        "let t=Math.imul(s^(s>>>15),1|s);t=(t+Math.imul(t^(s>>>7),61|s))^t;\n"
        "return((t^(t>>>14))>>>0)/4294967296;}})();\n"
        "const hr=(()=>{let s=999>>>0;return()=>{s|=0;s=(s+0x6d2b79f5)|0;\n"
        "let t=Math.imul(s^(s>>>15),1|s);t=(t+Math.imul(t^(s>>>7),61|s))^t;\n"
        "return((t^(t>>>14))>>>0)/4294967296;}})();\n"
        "const{placed}=life.placeScore(S,{cols:C,rows:R,random:r});\n"
        "const gn=placed.filter(p=>['still','oscillator','gun'].includes(life.OBJECTS[p.entry.object]?.behaviour));\n"
        "for(const i of placed)for(const[cx,cy]of i.cells)\n"
        "if(i.x+cx>=0&&i.y+cy>=0&&i.x+cx<C&&i.y+cy<R){a[(i.y+cy)*C+i.x+cx]=1;ag[(i.y+cy)*C+i.x+cx]=1;}\n"
        "for(let g=0;g<500;g++){\n"
        "life.step(a,C,R,b);const t=a;a=b;b=t;\n"
        "for(let i=0;i<a.length;i++)ag[i]=a[i]?Math.min(1,ag[i]+0.34):Math.max(0,ag[i]-0.12);\n"
        "life.homeostasis(a,ag,C,R,gn,{healProb:0.06},hr);\n"
        "}\n"
        "let ba=0,bt=0;\n"
        "for(const o of gn){if(o.entry.object!=='block')continue;\n"
        "for(const[cx,cy]of o.cells){bt++;const x=o.x+cx,y=o.y+cy;\n"
        "if(x>=0&&y>=0&&x<C&&y<R&&a[y*C+x])ba++;}}\n"
        'console.log(JSON.stringify({blockAlive:ba,blockTotal:bt}))\n'
    )

    with_heal = _run_script(WITH_HEAL_JS)
    # With homeostasis, significantly more blocks survive (> 50% vs < 50% without)
    assert with_heal["blockAlive"] > with_heal["blockTotal"] * 0.50
    assert with_heal["blockAlive"] > no_heal["blockAlive"]


@needs_kit
def test_homeostasis_is_a_noop_without_genome():
    result = _life(
        "(() => {"
        "  const cols = 20, rows = 20;"
        "  let a = new Uint8Array(cols * rows), b = new Uint8Array(cols * rows);"
        "  a[50] = 1; a[51] = 1;"
        "  const age = new Float32Array(cols * rows);"
        "  const r = () => 0.5;"
        "  life.homeostasis(a, age, cols, rows, [], {}, r);"
        "  return a[50] === 1 && a[51] === 1;"
        "})()"
    )
    assert result is True


@needs_kit
def test_homeostasis_exports():
    result = _life(
        "typeof life.homeostasis === 'function' && "
        "life.HEALABLE instanceof Set && "
        "life.HEALABLE.has('still') && "
        "life.HEALABLE.has('gun')"
    )
    assert result is True



# ------------------------------------------------------------------ membranes
#
# A membrane keeps a shape in Life without drawing it. Every generation runs
# unmodified B3/S23 and then a restoring force pulls the field back toward a
# target: the boundary band is repopulated, the outside is pruned, the interior
# is held sparse. The wall is therefore always being eaten and always growing
# back, which is what makes it move, and a cursor tearing a hole in it is just
# another deviation for the same force to correct.
#
# These pin the two properties that matter and that a screenshot cannot show:
# the wall persists indefinitely under the rule, and it heals.


def _membrane_run(script: str) -> dict:
    """Run a snippet against life.js in node and return its JSON result."""
    result = subprocess.run(
        ["node", "--input-type=module", "-e", script],
        cwd=WEB_ROOT, capture_output=True, text=True, timeout=120,
    )
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


_HARNESS = """
import { step, membrane } from './kit/header/life.js';
function rng(s0){let s=s0>>>0;return()=>{s=(s*1664525+1013904223)>>>0;return s/4294967296;};}
const cols=120, rows=60;
const cfg={band:0.9,wallGrow:0.7,wallThin:0.025,interiorDensity:0.02,interiorRate:0.2,outsidePrune:0.6};
const targets=[{cx:40,cy:30,r:18}];
let live=new Uint8Array(cols*rows), spare=new Uint8Array(cols*rows), age=new Float32Array(cols*rows);
const r=rng(11);
function run(n){for(let g=0;g<n;g++){step(live,cols,rows,spare);[live,spare]=[spare,live];
  for(let i=0;i<live.length;i++) age[i]=live[i]?Math.min(1,age[i]+0.34):Math.max(0,age[i]-0.12);
  membrane(live,age,cols,rows,targets,cfg,r);}}
function wallFill(){let n=0,on=0;
  for(let y=0;y<rows;y++)for(let x=0;x<cols;x++){
    const d=Math.hypot(x-40,y-30)-18;
    if(Math.abs(d)>cfg.band) continue; n++; if(live[y*cols+x]) on++;}
  return on/n;}
function strays(){let k=0;
  for(let y=0;y<rows;y++)for(let x=0;x<cols;x++){
    const d=Math.hypot(x-40,y-30)-18;
    if(d>cfg.band && live[y*cols+x]) k++;}
  return k;}
"""


def test_a_membrane_builds_a_wall_from_nothing():
    """Seeded with an empty field, the restoring force alone grows the shape."""
    out = _membrane_run(
        _HARNESS
        + "run(80); console.log(JSON.stringify({fill: wallFill()}));"
    )
    assert out["fill"] > 0.6, out


def test_a_membrane_persists_under_the_rule():
    """B3/S23 erases anything that is not a still life, oscillator or ship.

    The wall is none of those, so without the restoring force it would be gone.
    It has to still be there a thousand generations later.
    """
    out = _membrane_run(
        _HARNESS
        + "run(80); const early=wallFill(); run(1000);"
          "console.log(JSON.stringify({early, late: wallFill(), strays: strays()}));"
    )
    assert out["late"] > 0.6, out
    assert abs(out["late"] - out["early"]) < 0.25, out
    # Ash thrown clear of the wall would otherwise build into a halo.
    assert out["strays"] < 60, out


def test_a_membrane_never_settles():
    """If it stopped moving it would be a drawing again.

    The wall has to differ from itself between generations while holding its
    shape: that difference is the undulation the figure exists for.
    """
    out = _membrane_run(
        _HARNESS
        + "run(120); const a=Uint8Array.from(live); run(1); let d=0;"
          "for(let i=0;i<live.length;i++) if(live[i]!==a[i]) d++;"
          "console.log(JSON.stringify({changed: d, fill: wallFill()}));"
    )
    assert out["changed"] > 0, "a membrane that is identical each generation is a drawing"
    assert out["fill"] > 0.6, out


def test_a_torn_membrane_heals():
    """The cursor writes into the field; the wall has to close behind it."""
    out = _membrane_run(
        _HARNESS
        + """
// Measured on the torn arc alone. Against the whole circumference a one-radian
// tear can only move the number by about a sixth, which is not a test of
// anything: the arc has to go to nothing and come back.
function arcFill(){let n=0,on=0;
  for(let y=0;y<rows;y++)for(let x=0;x<cols;x++){
    const d=Math.hypot(x-40,y-30)-18;
    if(Math.abs(d)>cfg.band) continue;
    const ang=Math.atan2(y-30,x-40);
    if(ang<-2.6||ang>-1.6) continue;
    n++; if(live[y*cols+x]) on++;}
  return n? on/n : 0;}
run(120);
const before = arcFill();
for(let y=0;y<rows;y++)for(let x=0;x<cols;x++){
  const d=Math.hypot(x-40,y-30)-18;
  const ang=Math.atan2(y-30,x-40);
  if(Math.abs(d)<=3 && ang>=-2.6 && ang<=-1.6){ live[y*cols+x]=0; age[y*cols+x]=0; }
}
const torn = arcFill();
run(10);
console.log(JSON.stringify({before, torn, healed: arcFill()}));
"""
    )
    assert out["torn"] < out["before"] - 0.15, "the tear has to actually damage it"
    assert out["healed"] > out["before"] - 0.1, out


def test_a_membrane_with_no_targets_does_nothing():
    """A header that declares no shape must not have its field quietly pruned."""
    out = _membrane_run(
        _HARNESS.replace("const targets=[{cx:40,cy:30,r:18}];", "const targets=[];")
        + "for(let i=0;i<400;i++) live[i]=1; const before=live.reduce((a,b)=>a+b,0);"
          "membrane(live,age,cols,rows,targets,cfg,r);"
          "console.log(JSON.stringify({before, after: live.reduce((a,b)=>a+b,0)}));"
    )
    assert out["after"] == out["before"], out
