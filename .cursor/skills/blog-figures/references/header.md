# The header

A post can declare one generative banner in a top-level `header:` block. It ships
as the post's opening figure: a live page (`header.html`), a still
(`poster.png` and `poster.webp`, 2000px wide by default), and a text alternative.
It is not a featured image; where the site wants one, the site supplies it.

A header is a composition of named slots. Each slot takes a module and its
parameters, and no module knows what the article is about, so a new post needs
a new spec and no new code.

| Slot | What it is | Modules |
| --- | --- | --- |
| `ground` | the brand's WebGL fluid gradient, mixed between one pair of hues | `gradient: <pair>` from the brand's `web.fluid_gradient.approved_pairs` |
| `field` | a generative motif, chosen by the shape of the seed data | `lattice`, `flow`, `constellation` |
| `targets` | shapes the composition is organised around | `circle` |
| `forces` | restoring rules that hold a field running Conway's Game of Life toward the targets | `membrane`, `homeostasis` |
| `overlays` | low-opacity marks drawn relative to the targets, under the field | `lens`, `axis`, `links` |
| `reactive` | passive pointer responses | `illuminate`, `attract`, `reveal`, `write`, `parallax`, `none` |
| `scrim` | a darkening gradient over the field | `none`, `standard`, `strong` |

`blog-figures inspect` prints every module with its keys, read from the
JavaScript that implements it.

## A complete header example

Two equal circles held in a Life field. The second walks into the first and back
every 30 seconds, a lens marks their overlap, and an axis below tracks the
second circle.

```yaml
header:
  ground: {gradient: aieng}
  field:
    motif: lattice
    seed: brand
    cell: 8            # Life grid, in px; smaller is finer
    rate: 6            # generations per second, live
    warmup: 70         # generations run before the opening frame
    anchorCell: 54     # the brand pattern's own grid, independent of `cell`
  targets:
    - {shape: circle, at: [0.42, 0.42], r: 0.26, pulse: 0.012}
    - {shape: circle, at: [0.79, 0.42], r: 0.26, pulse: -0.012,
       travel: {by: [-0.37, 0], period: 30}}
  forces:
    - {force: membrane, band: 1.1, wallGrow: 0.7, wallThin: 0.012,
       interiorDensity: 0.02, interiorRate: 0.1, outsidePrune: 0.35}
  overlays:
    - {mark: lens, of: [0, 1], opacity: 0.055}
    - {mark: axis, at: 0.76, from: 0.34, to: 0.92, ticks: 4, track: 1}
    - {mark: links, within: 11, degree: 3, opacity: 0.14}
  reactive: [illuminate, reveal, write, parallax]
  scrim: standard
  size: [2000, 857]    # poster size in px; default
  title: none          # none (default) or overlay
  alt: >-
    Optional. Without it, the text alternative is generated from the slots.
```

## The `ground` slot

One gradient axis, two hues. A third colour has nowhere to go in the shader and
turns the mix to mud. The pairs a brand approves are listed in its web block.

## The `field` slot

Pick the motif by the shape of the seed data.

| Motif | Use for | Seed |
| --- | --- | --- |
| `lattice` | a discrete field, or a set of behaviours | `brand`, optionally with a `score` |
| `flow` | continuous direction, trajectories | `brand`, an integer, or `{text: ...}` |
| `constellation` | relational data, a graph | `{from: <path>, as: graph}` |

The lattice has two layers. The anchor is the brand's pixel pattern, tiled on
`anchorCell`, static and outside the rule. The population runs unmodified
Conway's Life (B3/S23) on `cell`. Running the rule over the anchor as well fills
the field with ash in seconds.

### Scores that seed behaviours

Life destroys the shape of anything that is not a still life, an oscillator,
or a spaceship, in an estimated 20 to 40 generations. A picture-shaped seed has
lost its shape before the reader arrives. A `score` therefore places named objects by behaviour:

| Behaviour | Objects | Reads as |
| --- | --- | --- |
| still | `block`, `tub`, `boat`, `beehive`, `loaf` | settled |
| oscillator | `blinker`, `toad`, `beacon`, `pulsar` | alive, going nowhere |
| spaceship | `glider`, `lwss` (lightweight spaceship) | travelling |
| gun | `gun` | producing without end |

```yaml
field:
  motif: lattice
  score:
    margin: 2
    population:
      - {object: block, arrange: pack, at: [0.72, 0.62], radius: 0.30, count: 26,
         means: a settled body of work}
      - {object: glider, heading: se, arrange: line, from: [0.40, 0.45],
         to: [0.50, 0.57], count: 3, means: requests in flight}
```

| Arrangement | Needs | Use for |
| --- | --- | --- |
| `at` | a point | one object |
| `pack` | `at`, `radius` | one dense body, filled centre-outward |
| `disc` | `at`, `radius` | a loose cloud |
| `line` | `from`, `to` | a stream already in flight |
| `scatter` | `region` (optional) | ambient population |

`heading` orients a spaceship (`se`, `sw`, `nw`, `ne`). Gliders travel only
diagonally. `means` never renders; it goes into the text alternative.

The build refuses a score with more than 25% of its objects unplaced, and a
field with fewer than 40 live cells at the opening frame. Both errors give the
measured value and the fix.

## The `targets` slot

Positions are fractions of the banner's width and height. A radius is a
fraction of the shorter side, so a composition keeps its shape at any size.

| Key | Meaning |
| --- | --- |
| `shape` | `circle` |
| `at` | `[x, y]` |
| `r` | radius |
| `travel` | `{by: [dx, dy], period: seconds}`: walks by `by` and back once per period, starting mid-walk |
| `pulse` | radius breathes by ± this fraction; a negative value is antiphase |

## The `forces` slot

Forces run after every Life generation and only correct toward a goal, so the
field keeps moving while the composition survives. They need `motif: lattice`.

`membrane` holds a wall of live cells on each target's boundary and keeps the
inside sparse. The rule eats the wall and the force regrows it, which is why the
shape undulates, and why a cursor writing into it (`reactive: [write]`) heals.
Use `of: [i, ...]` to limit it to some targets. Tune it by running the rule
headless and measuring wall fill against interior fill; a wall that fills about
80% of its band over an interior near 5% reads as a clear outline.

`homeostasis` heals damaged objects from the score and prunes stray ash. A
scored lattice gets it by default, and `forces: []` turns it off. Running it beside
a membrane puts two forces on the same cells, so pick one.

## The `overlays` slot

Overlays draw under the living cells and above the gradient. None of them draws
text.

| Mark | Keys | Draws |
| --- | --- | --- |
| `lens` | `of: [i, j]`, `opacity` | the intersection of two targets, filled faintly |
| `axis` | `at`, `from`, `to`, `ticks`, `opacity`, `track`, `marker` | a rule with ticks; a dot follows target `track` along it |
| `links` | `within`, `degree`, `opacity`, `width`, `minSize` | each colony of live cells as a node, linked to its nearest neighbours (lattice only) |

## The `reactive` slot

Every response is passive and turns off under `prefers-reduced-motion`. The kit's `pointer.js` smooths every response, so the field eases toward the
cursor and back rather than snapping. `write` lets the pointer seed live cells. The pointer's effect fades
after 1.6 seconds without movement, so a parked cursor does not churn the field.

## Named frames and determinism

The header renders at fixed, named frames:

| Frame | Time | Use |
| --- | --- | --- |
| `opening` | 0 s | the poster, the reduced-motion frame, and the first live frame |
| `settled` | 31 s | review |
| `late` | 62 s | review |

The random seed is an integer derived from `field.seed` (from the title when
the seed is `brand`), and every random choice goes through an explicit
pseudo-random number generator (PRNG), so two builds of one spec produce
byte-identical posters. `warmup` picks the moment the banner opens on, and it is the one number worth
iterating on. Build, look at `poster.png`, and change it.

## The optional title overlay

`title: none` is the default: the page around the banner prints the title. With
`title: overlay` the headline is set over the banner, and the build measures its
contrast on the captured pixels, failing below 3:1 with three fixes named.
