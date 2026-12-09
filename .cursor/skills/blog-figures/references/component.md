# The component kit

Read this while writing any `form: component`. `blog-figures inspect` prints the
live vocabulary; this explains what it means and how the pieces fit. The header
has its own reference, `header.md`.

## What a component is

Rung 3 and above on the interaction ladder: a figure the reader drives with a
continuous parameter, where the geometry is solved on every input event.

The distinction from the other interactive paths matters. `decision-surface` and
an interactive `scene` pre-bake every reachable state and tween between them, so
the reader picks from a menu the author wrote. A component computes, so every
position between the author's chosen samples is reachable. Use it when the reader
has a real parameter and the in-between positions are where they actually sit.

## The loop

```
params  →  model  →  readout
   ↓         ↓          ↓
   └──────→ draw ←──────┘
```

Four declared things, one loop, no keyframes:

- **params**: what the reader supplies, with a range and a binding.
- **model**: a named relation that derives quantities from them.
- **readout**: named values, formatted or banded, that say what the figure reads.
- **draw**: marks positioned from params and model outputs.

Plus **samples**: the positions the reduction is taken at.

## Writing a spec

```yaml
- id: two-set-overlap
  form: component
  role: anchor
  content:
    stage: {width: 620, height: 360}
    hint: Drag the right circle, or focus the figure and use the arrow keys.
    params:
      - id: separation
        label: Position
        min: 0
        max: 300
        value: 210
        bind: {drag: x, keys: {step: 8, coarse: 24}}
      - id: capability
        label: Size
        min: 40
        max: 200
        value: 92
        bind: {range: true}
    model:
      use: circle-overlap
      with: {r1: 118, r2: capability, d: separation}
    readout:
      - {id: stage, label: Reading, lead: true, of: fraction, bands: [[0.06, Apart], [0.30, Touching], [1.01, Overlapping]]}
      - {id: overlap, label: Overlap, of: fraction, format: percent}
    draw:
      - {mark: circle, at: [190, 180], r: 118, token: accent.secondary}
      - {mark: circle, at: [{ref: separation, offset: 190}, 180], r: capability, token: accent.primary}
      - {mark: intersection, of: [0, 1], token: accent.support}
      - {mark: handle, at: [{ref: separation, offset: 190}, 180]}
    samples:
      - {id: sample:apart, label: Apart, set: {separation: 300, capability: 70}}
      - {id: sample:together, label: Together, set: {separation: 10, capability: 118}}
```

### Values, and what they may be

A value in `draw` or `model.with` is one of exactly three things. There is no
expression language, deliberately: an evaluator would be one more surface to get
wrong, and the escape hatch below covers what it would have bought.

| Form | Meaning |
| --- | --- |
| `118` | a literal |
| `capability` | look up a param id or a model output |
| `{ref: separation, offset: 190, scale: 1}` | a linear transform of one of those |

An unknown name fails the build and the error lists what is in scope. A silent
`undefined` becomes `NaN` three layers later, where nothing points back to the
cause.

### Bindings

| Binding | Effect |
| --- | --- |
| `{drag: x}` or `{drag: y}` | the reader drags the stage. **One per component**: the stage tracks one pointer. |
| `{range: true}` | a slider in the panel |
| `{keys: {step, coarse}}` | arrow-key increment, and the shift-held increment |

The kit derives keyboard operation, focus, and the live region from these. The
first two params are bound to the horizontal and vertical arrow axes, so a
keyboard reader reaches the states a pointer reader does. `Home` resets.

A dragged param **must** have a `handle` mark, or nothing on the stage looks
grabbable.

### Readouts

`of` names a param or a model output. Then either:

- `format:` one of `percent`, `number`, `integer`, `seconds`, `ratio`; or
- `bands:` a list of `[limit, name]` pairs, ascending. The first band whose limit
  exceeds the value wins, so an unsorted list makes later bands unreachable and
  the build says so.

One readout may be `lead: true`. It is the headline, it gets the accent, and it
is the live region a screen reader hears on every change.

### Samples and the reduction

`samples` are the positions the still is taken at. The still is **small multiples
of screenshots of the component itself**, so it cannot drift from the thing it
reduces. The text alternative is built from the captured readouts for the same
reason.

Two to six samples. Spread them so each lands in a different band: the build
fails when two samples produce the same readout, because one panel would then say
nothing new.

## The escape hatch

When no model fits:

```yaml
model: {module: components/my-model.js}
draw:  {module: components/my-figure.js}
```

Discovered from `<project root>/components/*.js`, the same mechanism as
`templates/*.py` for scenes: no shadowing a built-in name, no duplicates within a
project, `_`-prefixed files skipped.

A module-backed model is swept across the declared parameter ranges at build time
and fails if any output is non-finite, out of declared bounds, or if no readout
varies across the sweep. That last check catches a control the model never reads,
which renders fine, looks interactive, and is dead.

Prefer a named model. A module is a maintenance burden attached to one article;
if the relation turns out to be general, propose it upstream.

## The capture contract

Every component path exposes the same four functions, and the reduction pipeline
drives them:

```js
window.artifactSamples()      // -> [{id, label}]
window.setArtifactState(id)   // -> bool
window.artifactReadout()      // -> {name: {value, display}}
window.artifactSummary()      // -> string
```

If you write a component by hand, implement these or nothing can reduce it.

## Brand colours in components

Colours are **tokens**, never hex. Beyond keeping figures on-palette, the token
layer carries a distinction that matters:

Accent colours are chosen for **fills**, where they sit on large areas. As **text
on a light surface** several of them fail WCAG. The Vector pink is 3.73:1 and
the cyan 2.14:1 against white, both under the 4.5:1 floor for body-size type.
Each accent therefore has a darker text-safe partner (`text.accent`,
`text.accent.support`), and anything carrying text resolves through
`theme.text_safe()`.

White text on a pink fill fails by the same ratio, inverted.
