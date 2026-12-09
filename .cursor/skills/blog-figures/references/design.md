# Designing the artifact set

## Find the figures the author already drew

Markers tell you where the author *asked* for an artifact. The more valuable pass
is the one that finds the artifacts the author designed without noticing.

### Geometric narrative pass

Run this before proposing grids or recommendation matrices. The agent acts as
production, not as a taxonomy writer: look for analogies that want **geometry**
(circles, dials, wheels, frontiers, overlap, independent rotation) and stage those
first. Matrices of structured text are useful when the reader is situating themselves;
they are complementary, not the default.

Whenever prose instructs the reader to imagine something (*picture two
overlapping circles*, *think of it as a dial*, *turn one knob and hold the other*,
*at one end … at the other end*, *the line between them keeps moving*), the author
has specified a figure in words and left it unbuilt. That sentence is a design
brief. Nothing else in a manuscript is as strong a signal.

Two consequences:

- **Read the upstream documents, not only the draft.** Roadmaps, design notes,
  and planning docs state the organizing metaphor in plainer language than a
  polished draft allows itself. A model that appears in a roadmap and only
  implicitly in the article is usually the article's best anchor.
- **Propose cuts as well as additions.** A marker on a section whose claim is one
  sentence long should be reported back as unnecessary, not built to spec.

Secondary signals, in rough order of strength:

| Signal in the prose | What it wants |
| --- | --- |
| An explicit spatial metaphor (circles, overlap, continuum) | `scene` / `overlap-continuum`, usually as the section anchor |
| Independent controls with discrete settings, moved one at a time | `scene` / `radial-dial` |
| A quantity described as growing, shrinking, or crossing over | `scene` |
| Two named properties that jointly determine an answer | `decision-surface` |
| "first … then … finally", or numbered steps written out | `stage-flow` |
| A measured before and after in the same paragraph | `comparison-callback` |
| Four or more named entities in one structural paragraph | split the paragraph's job into one artifact |

If the prose never named two axes and you reach for `decision-surface` anyway,
re-run the geometric pass.

## Start from the reader question, not the visual

Every artifact answers one question the reader is actually holding at that point
in the article. If you cannot write the question, there is no artifact. There is
decoration. The `question` field is required for exactly this reason.

Good questions are specific and answerable from the artifact alone:

- "Given my situation, what should I build next?"
- "What has to happen downstream when this input changes?"

Bad questions are topics:

- the name of the subsystem
- "Overview of the architecture"

## Choosing a family

| The reader needs to | Family |
| --- | --- |
| Decide between options based on two properties of their situation | `decision-surface` |
| Follow an ordered progression, pipeline, or lifecycle | `stage-flow` |
| See how large a measured effect was | `comparison-callback` |
| Watch one thing turn into another | `scene` |

If none fits, mark the artifact `status: planned` with a descriptive `form` and
leave it unbuilt. A reserved position with an honest note is better than forcing
the content into the wrong family.

## Choosing a modality

Static is the default and needs no justification. The other two do.

**Animate only a transformation.** Write the sentence describing what moves and
what the motion means. "The second circle grows and slides over the first until
they coincide" is a transformation: position and size carry the claim, and no
single frame contains it. "The highlight moves to each stage in turn" is not a
transformation: nothing about the subject changes, only the reader's attention,
and attention is what captions and layout are for. Building the second kind is
how an animation becomes the still played slowly.

**Interact only where the reader supplies a parameter.** A reader with their own
inputs, their own workload, or their own budget has state worth selecting. A
reader watching a pipeline chooses nothing, so a component adds clicks and
removes nothing.

One primary modality per artifact. If a scene seems to want interaction too, the
artifact is two artifacts.

## Rhythm

- **One anchor per section, at most.** Two anchors compete and the reader skims
  both.
- **Anchors go after the paragraph that creates the need**, not before it. The
  reader has to feel the question before the answer helps.
- **Support artifacts stay small.** A support artifact that takes a full screen
  is an anchor that has not been labelled.
- **A long article does not need an artifact per section.** Sections that are
  pure argument should stay pure argument.

## The reduction test

Before building, write the `alt` text. If you cannot describe the artifact
completely in a paragraph, the artifact is doing too much and should be split.

After building, look at the still with the component closed and the animation
stopped. The still is what lands in the DOCX, in the PDF, in the screenshot
someone pastes into Slack, and in the reader's screen reader. Interaction and
motion may add depth; neither may ever be required for the core claim.

For a scene, the reduction is small multiples rather than the terminal frame. The
terminal frame shows where the transformation ended; the claim is the path.

## Rejection criteria

Cut an artifact if any of these hold:

- The prose already says it in one sentence and the artifact adds no structure.
- The numbers are not traceable to a recorded source.
- It restates the section heading.
- Its only content is a logo-and-arrow architecture diagram with no decision in it.
- It needs interaction to be understood.
- Its animation is the still revealed in pieces.
- It exists because the section "felt text-heavy".

## Evidence honesty

`evidence.status` is not metadata; it is printed on the artifact. An artifact
labelled `illustrative` is making a claim about a system design and is allowed to
be schematic. An artifact labelled `measured` is making a claim about the world
and every number in it must appear in `evidence.sources`.

When an artifact mixes both, split it. A single artifact cannot be half measured.
