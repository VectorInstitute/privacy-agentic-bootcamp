# Artifact families

Four families are implemented. Every family produces a still and a text
alternative; the rest depends on what the claim is.

| Family | Still | Animation | Interactive | Authoritative |
| --- | --- | --- | --- | --- |
| `decision-surface` | yes | no | yes | still |
| `stage-flow` | yes | no | yes | still |
| `comparison-callback` | yes | no | no | still |
| `scene` | yes (small multiples) | yes | no | animation |

Only `scene` animates. The other three have nothing that moves. Stepping a
highlight through their parts is the still played slowly, so `animate: true` on
them is a validation error. What those families offer instead is interaction,
which is worth building when the reader brings their own state.

## Shared spec keys

```yaml
manuscript: draft.md                 # relative to the spec file
publication:
  title: Article title               # required
  date: 2026-01-15                   # required
  category: AI Engineering
  byline: Team name
  standfirst: Optional deck line

artifacts:
  - id: matching-marker-id           # must match an ARTIFACT marker exactly
    form: decision-surface           # see the table above
    role: anchor                     # anchor | support | transition
    status: build                    # build | planned | external
    animate: true                    # only meaningful for scene; omit elsewhere
    question: The reader question this artifact answers.
    caption: Rendered as "Figure N. <caption>".
    alt: Full text alternative. Required unless status is planned.
    evidence:
      status: measured               # measured | sourced | illustrative
      sources:                       # required for measured and sourced
        - Where the numbers came from
      note: Optional caveat.
    placement_note: Where this figure sits. Goes to the handoff README, not the manuscript.
    content: {}                      # family-specific, below
```

`role` sets the reader's expectation:

- `anchor`: the artifact the section is built around. At most one per section.
- `support`: reinforces a claim made in prose.
- `transition`: carries the reader between two ideas.

`evidence.status` records where a figure's claim comes from. It is stamped on
the figure only when there is a source behind it:

- `measured`: prints "Measured result"
- `sourced`: prints "Sourced from published work"
- `illustrative`: prints nothing

`illustrative` is the default, so stamping it would label every figure in a
document with the absence of a claim, which is a line readers learn to skip. A
figure that carries numbers or cites published work says so, because there the
provenance is what the reader needs. The status is still recorded in the spec
and travels in the handoff README either way, so nothing is lost for review.

## decision-surface

A matrix of situations. Two axes, one recommendation per cell. Use when the
reader's next move depends on two independent properties of their situation.

Every combination of axis values must have a cell. Validation rejects gaps.

```yaml
content:
  title: Match the approach to the situation
  axes:
    x:
      label: Second axis
      values: [Low, Medium, High]
    y:
      label: First axis
      values: [Simple, Mixed, Complex]
  default: { x: Medium, y: Mixed }
  cells:
    - x: Medium
      y: Mixed
      recommendation: What to do here         # required, short
      rationale: Why, in one or two sentences.   # required
      evidence: Optional supporting number or citation.
```

- **Still**: the whole matrix, every cell showing recommendation and rationale.
- **Component**: keyboard-navigable grid; collapses to a single column on narrow
  viewports with the axis coordinates shown on each cell.
- **Authoritative asset**: the still. The grid must be readable without
  interaction.

## stage-flow

An ordered sequence of two to six positions. Use for a progression, a pipeline,
or a lifecycle where the order carries meaning.

```yaml
content:
  title: What happens when a source document changes
  stages:
    - label: Ingest                       # required
      summary: One line shown on the card.  # required
      detail: Longer text shown in the detail panel.
      meta: Cost or latency annotation shown at the card foot.
```

- **Still**: all stages as connected cards.
- **Component**: keyboard-navigable card row with a live detail panel.
- **Authoritative asset**: the still.

If what matters about the sequence is that something *changes continuously* as
it advances, this is the wrong family; use `scene`.

## comparison-callback

A static before/after chart. Use to restate a measured result compactly,
especially when calling back to earlier published work.

```yaml
content:
  title: What the second index changed
  measures:
    - label: Answer accuracy
      tone: gain                        # gain | cost | neutral, default gain
      before: { label: Baseline, value: 40, display: 40% }
      after:  { label: With structure, value: 55, display: 55% }
      delta: +15 points
  notes:
    - Caveats printed under the chart.
```

`value` must be numeric; bars are scaled per measure against the larger of the
pair. `display` is the label shown next to the bar. `tone` controls colour:
`gain` is the brand accent, `cost` is amber, `neutral` is cyan. Use `cost` when a
larger "after" value is worse, as when a latency increase alongside an accuracy increase
must not read as two wins.

This family produces a still only. There is no animation and no component.

## scene

A declarative animation. Use when the claim is a transformation and the motion
itself carries meaning. See `references/motion.md` for the full DSL, the template
catalogue, and the four properties that animate.

Two templates ship: `overlap-continuum` (two circles whose intersection grows
across a progression) and `radial-dial` (concentric rings of labelled settings
that turn independently past a fixed index). Without a template, declare actors
and beats directly.

```yaml
form: scene
content:
  title: Two circles, one frontier
  template: overlap-continuum
  circles:
    a: { label: Base, short: A, sublabel: optional, fill: accent.support }
    b: { label: Loop, short: B, sublabel: optional, fill: accent.primary }
  stages:
    - { label: Start, overlap: 0.04, size: 0.5, caption: ..., note: ... }
    - { label: End, overlap: 1.0, size: 1.0, caption: ..., note: ... }
```

A scene may also declare a `readout`: named values whose reading changes beat to
beat, printed under the stage and inside every panel. Declare one whenever the
geometry encodes a *setting* rather than a quantity, and it is what keeps the small
multiples readable when the geometry alone would be a game of spot-the-angle.

### Interactive scenes

`interactive: true` on a `scene` replaces its animation with a component the
reader drives. One primary modality per artifact: this is instead of the
animation, not alongside it.

It is only available when the scene's template exposes **controls**, and it is
only worth building when the reader genuinely brings a choice:

| Template | Controls it exposes |
| --- | --- |
| `overlap-continuum` | one, stepping the progression, one detent per stage |
| `sliced-wheels` | one per wheel, so any combination of settings is reachable |

Controls set actor properties exactly as beats do, so the component, the
animation and the still are all built from the same actors and cannot drift. Two
controls that touch disjoint actors compose, which is why `sliced-wheels` reaches
N×M combinations from N+M rules rather than N×M of them.

The component is self-contained: inline SVG, CSS transitions, no animation
engine, no external requests. The script only sets attributes. It exposes
`window.setArtifactState("<control>:<index>")` so browser capture can select a
state directly instead of simulating clicks.

- **Still**: small multiples, one panel per beat, with each beat's caption printed
  underneath. This is the DOCX form and the honest reduction of a continuous
  animation, because the terminal frame alone would show the destination and hide the
  journey.
- **Animation**: `animation.svg` (CSS keyframes, no script) plus a downscaled
  `animation.webp` fallback.
- **Authoritative asset**: the animation.
