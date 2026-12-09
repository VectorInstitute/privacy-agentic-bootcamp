---
name: blog-figures
description: >-
  Design and build the figures for a finished technical article or blog post:
  stills, animated scenes, reader-driven interactive components, and an optional
  generative banner, all brand-consistent and checked in a real browser. Reads
  the manuscript for places where the prose is doing a figure's job, builds each
  figure with its still and text alternative, and writes an asset manifest that
  blog-handoff packages for publication. Does not write or edit prose. Read-only
  in consumer projects.
---

# blog-figures

The manuscript exists and the argument is settled. This skill finds the figures
the prose needs, builds them, reduces each to a still and a text alternative,
checks the result in a browser, and writes `output/asset-manifest.json`. The
`blog-handoff` skill turns that manifest into the folder a publishing team
receives.

## Skill root and project root layout

```bash
SKILL_ROOT="$(cd "$(dirname "$(find . .cursor/skills .claude/skills -name SKILL.md -path '*blog-figures*' 2>/dev/null | head -1)")" && pwd)"
```

| | Where | Holds |
| --- | --- | --- |
| Skill root | `$SKILL_ROOT` | the Python package, `web/`, `brands/`, `references/`, `schemas/` |
| Project root | wherever the spec sits, beside the manuscript | `figures.yaml`, `templates/`, `components/`, `output/` |

Never edit `$SKILL_ROOT` to make one article work. A project extends the skill
from its own directory:

| Extend with | Put it in | Refer to it as |
| --- | --- | --- |
| A scene template | `<project>/templates/*.py` | `template: <name>` |
| A component model or draw routine | `<project>/components/*.js` | `model: {module: ...}` |
| A palette | any `.json` brand file | `brand: <path>` |

Improvements that generalize go upstream through a pull request.

## Set up the environment

```bash
cd "$SKILL_ROOT"
uv sync --extra dev
cd web && npm ci && npx playwright install chromium && node kit/build.mjs && cd ..
uv run blog-figures doctor
```

`doctor` must pass first. The browser layer (Node, Playwright, Chromium, and
the built kit bundles) is required for components, decision surfaces, stage
flows, and the header, and for the accessibility pass in QA.

## Build and check the figures

```
- [ ] 0. blog-figures doctor                                  must pass
- [ ] 1. Read the manuscript twice. First for `<!-- ARTIFACT: id -->` markers;
         second, with any planning notes, for figures the author described in
         prose and never marked.
- [ ] 2. Read references/design.md. For each candidate, name the rung before the
         geometry. Write down what you propose to add and to cut, and why.
- [ ] 3. blog-figures inspect                                 the whole vocabulary
- [ ] 4. blog-figures plan --manuscript draft.md --out figures.yaml   new projects
- [ ] 5. Fill in the spec: references/catalogue.md for families, motion.md for
         scenes, component.md for components, header.md for the banner.
- [ ] 6. blog-figures validate figures.yaml                   blocking
- [ ] 7. blog-figures build --strict figures.yaml             builds, then QA
- [ ] 8. Read output/qa/report.md and fix every error. Repeat 6 to 8.
- [ ] 9. Look at output/qa/contact-sheet.png and every still, and drive each
         component.html with the keyboard alone. The report checks only what can
         be measured, so a figure can pass and still be wrong.
- [ ] 10. Hand output/asset-manifest.json to blog-handoff.
- [ ] 11. Report what you added, what you cut, and why.
```

## The interaction ladder of reader input

Choose the rung from the claim. The rungs list everything a reader can bring to
a figure, and geometry has no fixed list, so draw whatever the claim needs.

| Rung | Reader brings | Signal in the prose | Build |
| --- | --- | --- | --- |
| 0 | nothing | a settled fact, a measured result | a still. Most figures stop here. |
| 1 | attention | "first ... then ... finally" | `scene`, finite, settles |
| 2 | a comparison | "before and after", "A versus B" | `decision-surface`, `stage-flow`, or an interactive `scene` |
| 3 | a continuous parameter | "as one grows", "beyond a point" | `component` |
| 4 | their own situation | "it depends on your corpus" | `component` with a configured model |
| 5 | an input | "try a query like ..." | not implemented; use `status: planned` |

Rung 0 is the default. Nothing above it ships without its still, because the
still is what survives a document, an email, and a page that strips scripts.
Every interactive figure works from the keyboard alone, because each runtime
derives keyboard handling from the declared controls.

### Similar forms and when to use each

| You have | Use | Instead of |
| --- | --- | --- |
| Two properties of the reader's situation and what each pair implies | `decision-surface` | `component`: the reader picks a cell and varies nothing continuously |
| An ordered pipeline or lifecycle | `stage-flow` | `scene`: nothing moves |
| A change that is itself the claim | `scene` | `component`: with no reader parameter, interaction is a slideshow |
| A quantity the reader sets, where positions between presets matter | `component` | interactive `scene`, which pre-bakes states |
| A measured before and after | `comparison-callback` | anything animated: the numbers are settled |

If the first figure you propose for a section is a `decision-surface` and the
prose never named two axes, look again for a metaphor the author already wrote.

## Hard rules for every figure

1. Never edit the author's prose. If a section needs rewriting for a figure to
   work, say so and stop.
2. Never invent numbers. Every measured value traces to `evidence.sources`.
   Measured and sourced figures print their evidence label in a footer.
   `evidence.status: illustrative` marks a design and prints no footer.
3. Every figure reduces. If it cannot be understood from the still and the text
   alternative, it is a design failure.
4. Motion is a transformation. A highlight stepping through a static layout is
   the still played slowly, and `validate` refuses it.
5. Motion is finite. Animations play once and settle. The final frame is the
   reduced-motion frame, so design it first.
6. Interaction needs a parameter the reader supplies. `validate` rejects a component without one.
7. Nothing reaches the network. Components and the header inline everything,
   and capture fails the build on any request.

## Spec budgets and minimum sizes

`validate` refuses a spec that exceeds a count or falls below a text-size floor.
Alt text under 80 characters is a QA warning.

| Thing | Budget |
| --- | --- |
| Component parameters | 4 |
| Component readouts | 5 |
| Reduction samples | 2 to 6 |
| Scene beats | 6 |
| Canvas body text | 24 logical px or more |
| Canvas title text | 36 logical px or more |
| Panel text | 22 logical px or more, measured at the size it lands on the canvas |
| Alt text | 80 characters or more |

Stills are laid out on a 1200px logical canvas and rendered at `still_width`
device pixels (default 2000), so raising the width adds detail without
changing the layout.

## The generative header

An optional top-level `header:` block composes a generative banner from named
slots (ground, field, targets, forces, overlays, reactive, scrim). It ships as
the post's opening figure, never as a featured image. See
`references/header.md`.

## Commands and their effects

```bash
blog-figures doctor                        # environment; run first
blog-figures inspect [spec]                # families, templates, models, marks, header modules
blog-figures plan --manuscript M --out S   # scaffold a spec from markers
blog-figures validate S                    # blocking spec checks
blog-figures build [--strict] S            # render, write the manifest, run QA
blog-figures render-qa S                   # contact sheet and qa/report.md only
```

A failing command prints the error without a traceback, usually with a "Fix:"
line, and exits non-zero. `build`
always writes `qa/report.md`; `--strict` makes errors in it fail the command.

## Output folder layout

```
<project>/
  draft.md
  figures.yaml
  output/
    asset-manifest.json                  the contract with blog-handoff (schemas/asset-manifest.v2.json)
    artifacts/<id>/still.png             every figure
    artifacts/<id>/animation.svg         scenes
    artifacts/<id>/animation.webp        scenes, raster fallback
    artifacts/<id>/component.html        self-contained interactive
    artifacts/<id>/text-alternative.txt
    header/header.html, poster.png, poster.webp, text-alternative.txt
    qa/report.md, report.json, contact-sheet.png
```

## Top-level spec keys

| Key | Default | Effect |
| --- | --- | --- |
| `manuscript` | required | path to the manuscript, relative to the spec |
| `publication` | required | `title`, `date`, and optionally `byline`, `category`, or `standfirst` |
| `brand` | `vector` | a brand name from `brands/`, or a path to a brand `.json` |
| `still_width` | 2000 | device width of every still, 600 to 4000 |
| `header` | none | the banner; see `references/header.md` |
| `artifacts` | required | one entry per marker; see `references/catalogue.md` |

## Artifact status values

- `build`: rendered. Requires `alt` and valid `content`.
- `planned`: a reserved position with no assets. May have no marker.
- `external`: assets made elsewhere, listed under `content.assets`.

## Run the tests

```bash
cd "$SKILL_ROOT" && uv run pytest tests -q
uv run pytest tests -q -m "not browser"      # skip the Chromium tests
```

## Reference documents

- `references/design.md`: finding latent figures, choosing a rung, rejection criteria.
- `references/catalogue.md`: the families and their spec schemas.
- `references/motion.md`: the scene domain-specific language (DSL), covering actors, beats, and templates.
- `references/component.md`: the component kit, covering models, marks, bindings, and capture.
- `references/header.md`: the banner's slot grammar.
- `references/pitfalls.md`: failure modes seen in review.
