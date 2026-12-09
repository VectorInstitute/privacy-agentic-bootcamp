# The scene DSL

`form: scene` is the only family that animates. It exists because some claims are
about a *transformation*, and a transformation drawn as a row of boxes with arrows
is a diagram of the destination rather than a picture of the change.

One scene description compiles to three assets:

| Asset | What it is | When it is used |
| --- | --- | --- |
| `animation.svg` | CSS keyframes, no script, no external references | the primary figure |
| `animation.webp` | downscaled raster sampling of the same timeline | CMS that will not take SVG |
| `still.png` | small multiples: one panel per beat | DOCX, print, screen readers, Slack |

The still is built from the same scene, so it cannot drift from the animation.

## The model

A scene is **actors** on a stage and **beats** on a timeline. A beat says what the
reader is being told and where the actors should be by the time it arrives. The
compiler tweens between them.

Each beat is *reached*, then *held* for the dwell so the reader can read it, then
*left*. Motion that never rests is motion nobody can read.

```
beat 0 ──hold──▶ move ──▶ beat 1 ──hold──▶ move ──▶ beat 2 ──hold──▶ terminal hold
```

## What animates

Exactly five properties: `x`, `y`, `scale`, `opacity`, `rotate`.

That limit is the reason the SVG and the WebP agree. Those five are what browsers
animate on the compositor and what Pillow reproduces exactly. Anything else is
static.

**A colour change is a cross-fade, not a tween.** Put two actors in the same place
and fade one out as the other fades in. Trying to tween a fill is the fastest way
to make the SVG and the raster fallback disagree.

**Radius is `scale`, not a radius keyframe.** Firefox and Safari disagree about CSS
geometry properties on SVG shapes; transforms are universal.

**`rotate` is degrees**, clockwise-positive, around the actor's `(x, y)`. Rules,
rects, and labels can be laid out radially so they orbit that point like spokes
on a dial; see *Radial props*.

## Reduced motion and the terminal frame

The SVG's resting CSS rule is the **terminal** state, and the keyframes run from
the initial state to it with `animation-fill-mode: both`. Under
`prefers-reduced-motion: reduce` the whole scene has `animation: none`, so the
reader sees the terminal frame with the final caption and nothing moves.

This is why the terminal frame has to be a legitimate figure on its own. Design
the ending first.

## Actor kinds

| Kind | Static props |
| --- | --- |
| `circle` | `r`, `fill`, `fill_opacity`, `stroke`, `stroke_width` |
| `wedge` | `r`, `start`, `extent`, `fill`, `fill_opacity`, `stroke`, `stroke_width` |
| `rect` | `w`, `h`, `radius`, `fill`, `fill_opacity`, `radial`, `inset` |
| `rule` | `w`, `thickness`, `fill`, `radial`, `inset` |
| `text` | `text`, `size`, `bold`, `fill`, `align`, `max_width`, `offset_x`, `offset_y`, `upright` |

Every kind also takes `layer` and `panel` (below).

### Radial props

`radial: true` on a `rule` or `rect` makes it rotate about its left edge rather
than its centre, so it reads as a spoke. `inset` moves the start of that spoke
out from the pivot, which is how a tick lands on a rim instead of running back
to the hub.

`upright: true` on a `text` actor separates *where* the label goes from *which
way up* it is: `offset_x` is an orbit radius that turns with the actor, while the
glyphs stay level and `offset_y` is a screen-space nudge that does not turn. A
label that rotates with its ring is upside down for half of every turn.

### Layers and panel overrides

`layer` decides which renderings an actor appears in:

| `layer` | Animation | Panels |
| --- | --- | --- |
| `stage` (default) | yes | yes |
| `rail` | yes | no |
| `panel` | no | yes |

`panel: {hide: true}` drops a single actor from the small multiples;
`panel: {text: "…", size: N, max_width: N}` substitutes a shorter or larger
version. Use it when prose-sized labels will not survive being scaled down —
`layer: panel` is the other half of the same idea, for a legend glyph that only
earns its place in the still.

**Panel text is measured, not trusted.** Panels scale geometry to fit, so a 21px
label can render at 7px. `validate` computes what each label will actually be in
panel pixels and fails below ~22px on the canvas (~8pt in the DOCX), naming the
actor and telling you to hide it, enlarge it, or move it into a readout.

## Readouts

A readout is a named value whose reading changes beat to beat, drawn in a band
between the stage and the caption, and again inside every panel at full size.

```yaml
content:
  readout:
    - label: Index
      fill: accent.support
      values: [flat, flat, hybrid, hybrid]   # exactly one per beat
```

Geometry answers *what moved*; a readout answers *what does it now say*. Any
scene whose actors encode a **setting** rather than a quantity should declare
one: a reader looking at a 250px panel can read four words far more reliably than
they can compare two angles. Templates may generate readouts themselves.

## Templates

A template expands a semantic description into actors and beats. Use one when it
fits; drop to raw actors and beats when it does not.

### `overlap-continuum`

Two circles whose intersection grows across a sequence of stages. Use it when the
prose says some version of *picture two overlapping things, and watch one slide
over the other*.

```yaml
form: scene
content:
  title: Two circles, one frontier
  template: overlap-continuum
  circles:
    a:
      label: Base               # printed above the fixed circle
      short: A                  # one-character glyph, panels only
      sublabel: optional second line
      fill: accent.support
    b:
      label: Loop               # printed below the moving circle
      short: B
      sublabel: optional second line
      fill: accent.primary
  stages:
    - label: Starting point     # rail tick and caption heading
      overlap: 0.04             # 0 = tangent, 1 = coincident
      size: 0.5                 # radius of b, as a fraction of a
      caption: One sentence the reader reads while the scene rests here.
      note: an optional second line, set smaller
    - label: Fully merged
      overlap: 1.0
      size: 1.0
      caption: ...
  move_seconds: 1.5             # optional
  dwell: 2.2                    # optional
  hold: 3.2                     # optional terminal hold
```

`overlap` is the fraction of the way from tangent to coincident, so the centre
distance is `(r_a + r_b) * (1 - overlap)`. Both `overlap` and `size` animate, which
is what makes the claim "the second circle grows *and* slides over the first"
readable as one continuous motion.

### `sliced-wheels`

Two or three wheels of labelled pie slices that turn independently. Use it when
each control has its **own menu** of settings and it matters which options belong
to which control, because a slice puts the label inside the thing it belongs to.

```yaml
form: scene
content:
  title: Two knobs, one at a time
  template: sliced-wheels
  radius: 188
  spread: 1.16            # centre separation, in wheel diameters
  overlap: 0.55           # intersection fraction when overlapped
  overlapped_scale: 0.62  # how far it zooms out to close on the overlap
  wheels:
    - id: left
      label: Left control            # readout row heading and caption under the wheel
      fill: accent.support
      slices:                        # a string, or {name, short}
        - {name: Flat chunks, short: Flat chunks}
        - {name: Hybrid search, short: Hybrid}
    - id: right
      label: Right control
      fill: accent.primary
      slices: [Single shot, Decomposition]
  beats:
    - {layout: overlapped, slices: hidden, reading: "in the overlap", label: …, caption: …}
    - {layout: separated, slices: hidden, reading: "not yet set", label: …, caption: …}
    - {layout: separated, slices: shown, label: …, caption: …}
    - {turn: left, by: 1, label: …, caption: …}
    - {turn: right, by: 1, label: …, caption: …}
    - {layout: overlapped, slices: hidden, reading: "both, tuned", label: …, caption: …}
```

`layout` and `slices` are what let a scene open on an overlap, part and enlarge to
do its work, then close back on the overlap it started from. The terminal frame
then equals the opening frame, so the animation reads as a clean loop even though
it plays once. **When you do that, check the terminal frame still carries a
claim**, because it is what a `prefers-reduced-motion` reader sees, and an opening frame
usually says less than the frame after the last turn. Prefer ending on the turned
state unless the closing overlap is itself the point.

`by` counts slices, so a turn always lands on a setting. `reading` supplies the
readout text for beats where the menus are hidden and there is nothing to read.

Same three guarantees as `radial-dial`: the readout is generated from whichever
slice sits under each wheel's pointer, slice labels are hidden in the panels
because eight of them at panel scale would be 6pt, and a label too wide for its
slice fails the build with the wheel, the label, the width it needs, and the
width available.

#### Settings that are also positions

A slice may carry `overlap`, in which case selecting it slides that wheel over
its neighbour by that much. This is for the case where a setting does not only
name a choice, it *places* the control against something else:

```yaml
- id: controller
  slices:
    - {name: "Manual: no automation", short: Manual, overlap: 0.0}
    - {name: Scheduled batch, short: Batch, overlap: 0.16}
    - {name: Event driven, short: Events, overlap: 0.34}
    - {name: Streaming, short: Stream, overlap: 0.34}
```

`overlap` reads exactly as it does in `overlap-continuum`: centres sit
`(r + r)(1 - overlap)` apart, so `0` is tangent and `1` is coincident. If both
figures are in the same article, the same value means the same thing in both, and
the reader carries the encoding from one to the other.

Only one wheel may drive, and it needs exactly two wheels to sit between. If both
moved, the distance between them would be the sum of two independent claims and
would mean nothing. The other wheel holds still, as the fixed circle does in
`overlap-continuum` while the other grows over it.

Two settings may share a value. That says they sit at the same place on the axis
the overlap measures while remaining different settings, which is the honest
encoding when the list is a set of architectures rather than a ladder.

Overlapping wheels put their facing labels in the same place and no radius makes
room for both, so the wheel that holds still drops the label pointing at the one
that moved. The moving wheel, which is the one the reader is setting, keeps all
of its labels.

### `propagation`

Two or three structures side by side, with the same change landing on each, and a
hop count that advances. Use it when the claim is *the same edit reaches further
in one structure than another*.

```yaml
form: scene
content:
  title: What one changed document touches
  template: propagation
  sides:
    - id: index
      label: Chunk index
      fill: accent.support
      seed: c5                       # the node the change lands on
      nodes: [{id: c0, x: 0.1, y: 0.12}, ...]   # x and y in 0..1 within the panel
      edges: []
    - id: graph
      label: Knowledge graph
      fill: accent.primary
      seed: g5
      nodes: [{id: g0, x: 0.14, y: 0.10}, ...]
      edges: [[g5, g4], [g4, g0], ...]
  hops: [0, 1, 2, 3]                 # one entry per beat
  beats:
    - {label: The edit lands, caption: ..., note: ...}
```

A structure with no edges is legitimate: its reach stays at one node however far
the hop count goes, which is the whole point when it sits beside something
densely connected. That is why this is one template rather than two.

The readout counts reached nodes per structure per beat, so the comparison is a
number rather than a judgement about which picture looks busier. The interactive
form exposes one control, the hop count.

Edges are drawn with radial `rule` actors, so a node-link layout needs no
primitive beyond the ones already listed. Positions are given, not solved: there
is no layout engine, and a graph big enough to need one is a different artifact.

### `fault-gallery`

One structure, drawn once, and the distinct ways it can be wrong. Use it when the
claim is *these failures are different from each other and land on the same
thing*. The prose signal is a set of named failure modes that share a victim.

```yaml
form: scene
content:
  title: What an update can break
  template: fault-gallery
  ghost_opacity: 0.22                # how faint a lost element goes
  state_label: Graph                 # readout row naming each beat's condition
  constant:                          # a readout row that repeats every beat
    label: Query API
    value: still answers
  graph:
    nodes: [{id: fault, x: 0.46, y: 0.0, label: Fault code E-12}, ...]
    edges: [[fault, unit], [fault, param], ...]
  healthy:                           # optional opening beat, the undamaged object
    label: After a good ingest
    state: intact
    caption: ...
  faults:
    - label: Structural regression
      state: one edge dropped        # this beat's value in the state readout
      lost_edges: [[fault, param]]   # were there, are not now
      lost_nodes: []
      added_nodes: [{id: param2, x: 0.78, y: 0.66, label: torque_limit}]
      added_edges: [[proc, param2]]  # appeared and should not have
      flag_nodes: [param]            # ring the node this fault is about
      caption: ...
```

Two to five faults. Everything the reader needs to compare is in one layout, so
comparing two modes is comparing two pictures of one graph rather than reading
two cards.

A lost element fades to `ghost_opacity` rather than being removed, because a
reader who never saw the healthy graph cannot notice a thing that is not
drawn. Losing a node dims the edges that reached it, so no edge is left hanging.
Nodes a fault introduces exist from the start at zero opacity and fade in, which
keeps the layout stable across beats.

The `constant` readout is for the value that does *not* move: in the example
above, that the query keeps working whichever fault landed, which is the shared
signature the prose is arguing for.

Prefer this over `stage-flow` whenever the modes are not a sequence. A row of
cards joined by arrows says the reader is looking at steps, and three independent
failure modes are not steps.

### `radial-dial`

Up to three **concentric** rings of labelled detents that turn independently past
a single fixed index mark. Use it rather than `sliced-wheels` when the controls
share one shaft and the point is that they are read together at one place.

Both templates answer the same shape of claim: *there are several controls, each
with discrete settings, and they move one at a time*. The prose signal is usually
*turn either knob*, *one at a time*, or *hold one still while the other moves*.

```yaml
form: scene
content:
  title: Two knobs, one at a time
  template: radial-dial
  outer_radius: 268          # optional
  ring_gap: 104              # optional; radius step between rings
  label_gap: 26              # optional; index pointer clearance
  rings:
    - id: storage
      label: Storage                 # readout row heading
      fill: accent.support
      detents:                       # a string, or {name, short}
        - {name: Row store, short: Rows}
        - {name: Column store, short: Columns}
    - id: compute
      label: Compute
      fill: accent.primary
      detents: [Single node, Cluster]
  beats:
    - {label: …, caption: …, note: …}              # establish; detents hidden
    - {label: …, caption: …, reveal: true}         # detents fade in
    - {turn: compute, by: 1, label: …, caption: …}   # one ring advances
    - {turn: storage, by: 1, label: …, caption: …}
```

`by` counts **detents**, not degrees, so a turn always lands on a setting.
Rotation is the only motion, the index is the only fixed thing, and the readout
is generated from whichever detent each ring currently shows, so the still is
never a game of spot-the-angle.

Three things the template enforces, because none of them can be fixed at render
time:

- **Detent zero is marked** with a longer, heavier tick. Evenly spaced ticks map
  onto themselves under a one-detent turn, so without a zero mark a 90° rotation
  is invisible.
- **Labels fit their band.** Each ring's labels sit inside its own rim, ticks
  outside it. If the widest `short` will not fit between a ring and the next one
  in, the build fails and names the label. Shorten the `short`, raise
  `outer_radius`, or lower `ring_gap`. The `name` still shows in full in the
  readout.
- **Detent labels are hidden in the panels** and carried by the readout instead.
  Eight orbiting labels at panel scale would be 6pt in the DOCX.

The template knows nothing about what the rings mean. A ring is a name, a colour,
and a list of settings.

## Raw scenes

Without a template, declare actors and beats directly. Every actor needs an `id`;
every beat needs a `caption`.

```yaml
content:
  title: ...
  canvas: {width: 1200, height: 480}
  actors:
    - {id: index, kind: circle, x: 380, y: 210, r: 140, fill: accent.support, fill_opacity: 0.55}
    - {id: budget, kind: rule, x: 600, y: 400, w: 900, thickness: 2, fill: line.rule}
  beats:
    - caption: The index is small and the latency budget is untouched.
      set:
        index: {scale: 0.6}
    - caption: Doubling the index buys recall and spends the budget.
      ease: ease-in-out
      set:
        index: {scale: 1.0}
        budget: {opacity: 0.4}
```

Beat times default to `index * (move_seconds + dwell)`. Set `at` explicitly to
override. Easings: `linear`, `ease-in`, `ease-out`, `ease-in-out`, `step`.

## Limits worth knowing before designing

- **Six beats maximum.** Past that the still becomes a wall of panels and the
  animation outlasts the reader's patience. Split the artifact.
- **No paths, no curves, no particles.** Circles, rectangles, rules, and text.
  A scene that needs more than these is a claim that needs a different form.
- **Font metrics differ slightly** between Pillow and the browser, so SVG and WebP
  line breaks can differ by a word. Keep captions to one or two lines.
- **The WebP is downscaled** to keep a fourteen-second animation under a megabyte.
  Do not treat it as the reference rendering.
