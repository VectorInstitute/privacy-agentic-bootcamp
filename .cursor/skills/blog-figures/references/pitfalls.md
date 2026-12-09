# Pitfalls

Failure modes seen in review, and what to do instead. Delivery problems (what the
site accepts, what goes in the README) are in blog-handoff's instructions.

## The still was never checked

The most common failure. The component looks fine in a browser, the still has
clipped text in three cells, and nobody notices until the document is in review.
Open every PNG in `output/artifacts/` and every contact sheet in `output/qa/`
before running `blog-handoff`.

## Figure text illegible in the document

Stills are laid out on a 1200px logical canvas and placed about 6.2 inches wide
in the review document, whatever their device width. Canvas body copy under
about 24 logical px becomes sub-9pt type there. `validate` enforces the floors
(`MIN_BODY_PX`, `MIN_TITLE_PX`). Shorten the copy or split the figure; do not
shrink the text to fit more prose.

## Role chrome on the figure

Do not print `ANCHOR`, `SUPPORT`, or family names on stills or components. Role
is editorial metadata for the placement note, not a label for the reader.

## Two colours, two meanings

In a `comparison-callback`, the accent reads as "better". If a measure is a cost
that went up, set `tone: cost` on it. A latency increase drawn in the same accent
as an accuracy increase is a chart that lies.

## Interactive promised before the site can host it

A component is a self-contained HTML file. Whether the site can place it, and
how, is the site's decision. Build the still so the figure works without the
component, and let the handoff ask.

## Marker and spec drift

If the author moves or renames a marker, `validate` fails in both directions:
markers without specs and specs without markers. Re-read the manuscript and fix
the spec; do not delete the check.

## Numbers copied from memory

Every measured value comes from a recorded source. If the source is an earlier
article, cite it in `evidence.sources` and link it in the prose rather than
recreating its charts.

## The animation is the still played slowly

A highlight walking across a static layout is not motion. It costs a megabyte,
cannot be paused by a slow reader, and says less than the still it was cut from.
The static families reject `animate: true` for this reason. If the idea moves,
it belongs in a `scene`; if it does not, ship the still.

## The terminal frame does not stand alone

Under `prefers-reduced-motion` the animation never plays and the reader sees only
its final frame. If that frame is unlabelled, or shows a destination whose
meaning depended on the journey, those readers get nothing. Design the ending
first, and check it in a browser with reduced motion on.

## The caption drifts from the motion

A caption that changes while the geometry is still moving asks the reader to read
and watch at once. Scenes rest at each beat for the dwell. If a caption is too
long to read in that time, shorten it rather than lengthening the scene.

## Fonts differ between machines

The renderer falls back through Open Sans, Lato, Noto Sans, and DejaVu Sans.
Layout is measured at render time, so text does not overflow, but line breaks
shift. Run `doctor` and build the final version on a machine with Open Sans.
