# Browser layer

The Node half of blog-figures. Components, decision surfaces, stage flows, and
the header are built and checked here; scene stills and comparison callbacks do
not need it.

## Install

```bash
cd web
npm ci
npx playwright install chromium
node kit/build.mjs
```

`blog-figures doctor` checks Node, Playwright, Chromium, and the built bundles.

## What is here

| Path | What it is |
| --- | --- |
| `kit/kit.js` | the continuous-parameter component runtime: params, model, readouts, marks |
| `kit/choice.js` | the discrete-choice runtime for `decision-surface` and `stage-flow` |
| `kit/canvas-host.js` | the host for project-supplied canvas figures |
| `kit/models.js`, `kit/marks.js` | the model and mark libraries `inspect` lists |
| `kit/pointer.js` | the smoothed pointer follower the kit and the header share |
| `kit/embed.js` | the iframe height reporter every runtime uses |
| `kit/header/` | the header: `ground.js`, `fields/`, `targets.js`, `forces.js`, `overlays.js`, `life.js` |
| `kit/build.mjs` | bundles each runtime into `kit/dist/` for inlining |
| `scripts/samples.mjs` | drives a component through its samples and screenshots each |
| `scripts/capture.mjs` | screenshots one page or SVG at a fixed viewport |
| `scripts/header.mjs` | captures the header's named frames |
| `scripts/a11y.mjs` | axe and keyboard checks for a component |
| `scripts/chart.mjs` | Observable Plot to standalone SVG through jsdom |
| `scripts/doctor.mjs` | the environment report `doctor` merges in |

Every capture script fails on console errors, page errors, or any request to a
host, because a figure that reaches the network breaks on a page that blocks it.

## Capture determinism

Fixed viewport, `deviceScaleFactor: 2`, `document.fonts.ready` awaited, and an
explicit settle. Every runtime exposes `window.setArtifactState(id)`,
`artifactSamples()`, `artifactReadout()`, and `artifactSummary()`, so capture
selects a state directly instead of simulating input.

## Known gap

`chart.mjs` sets the brand font by name. If that family is not installed, the
headless renderer falls back to a serif without an error. Check the resolved
font in `doctor` before trusting a chart's typography.
