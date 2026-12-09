/**
 * The lattice field: the brand's pixel pattern with a Conway's Life population on
 * top. Header targets, forces, and overlays apply here.
 */

import { placeScore, step as lifeStep } from "../life.js";
import { FORCES } from "../forces.js";
import { drawOverlays } from "../overlays.js";
import { rng } from "../random.js";
import { resolveTargets } from "../targets.js";

/**
 * Vector's own pixel field, alive. Discrete binary data.
 *
 * Two layers on one canvas, and keeping them separate is what makes the motif
 * work at all:
 *
 *   The ANCHOR is the institute's 28-cell pattern, tiled, static, and inert. It
 *   does not participate in the rule and the rule cannot consume it. That is the
 *   brand surface, and it stays exactly as the landing page draws it.
 *
 *   The POPULATION is this article's composition, seeded from a score of named
 *   Life objects and evolved under unmodified B3/S23. It is drawn brighter than
 *   the anchor, so the reading is the institute's pattern with something living
 *   on top of it.
 *
 * Running the rule over both at once was the obvious first design and it does not
 * work: 28 immortal cells per tile seed births continuously, the whole field
 * fills with ash inside a few seconds, and both the brand pattern and the
 * composition are lost.
 *
 * With no score the motif falls back to its previous behaviour, so a spec that
 * says nothing about a population still gets an evolving brand field.
 */
export function motifLattice(canvas, {
  seed, density, cell = 42, cells: seedCells, grid,
  score = null, rate = 6, warmup = 0, anchorCell = 50, write = false,
  targets = [], forces = null, overlays = [],
}) {
  const ctx = canvas.getContext("2d");
  let cols = 0, rows = 0, live = null, spare = null, age = null, anchor = null;
  let anchorCols = 0, anchorRows = 0;
  let dpr = 1, generation = 0, placement = { placed: 0, skipped: [] };
  let genome = []; // placed objects from the score, which homeostasis heals toward
  // The pointer's own PRNG, separate from the seeded field PRNG. Writes only
  // happen live, never in a pinned frame, so using the field PRNG here would be
  // fine for captures but would advance a stream that reseed() promises to
  // reproduce. A dedicated stream keeps that promise airtight.
  const writeRandom = rng((seed >>> 0) ^ 0x51ab7e);
  // The forces' PRNG: separate so a correction never advances the field's
  // deterministic stream, which frame pinning depends on.
  const healRandom = rng((seed >>> 0) ^ 0x3f9a2c1e);
  // A scored field with no forces declared heals toward its score, which is
  // what a score is for; `forces: []` turns that off.
  const steps = (forces ?? (score ? [{ force: "homeostasis" }] : [])).map((config) =>
    FORCES[config.force].make(config, {
      random: healRandom,
      get genome() { return genome; },
      targetsInCells,
    })
  );

  function alloc() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.max(1, canvas.offsetWidth * dpr);
    canvas.height = Math.max(1, canvas.offsetHeight * dpr);
    const nextCols = Math.max(8, Math.ceil(canvas.offsetWidth / cell));
    const nextRows = Math.max(6, Math.ceil(canvas.offsetHeight / cell));
    // The anchor gets its own, coarser grid. Its density is a brand property (the
    // landing page draws the pattern at 50px) and the Life grid's resolution is a
    // simulation property, set by how large the objects in the score are. Tying
    // them together made a fine Life grid produce a wallpaper of brand squares
    // dense enough to bury the composition.
    anchorCols = Math.max(4, Math.ceil(canvas.offsetWidth / anchorCell));
    anchorRows = Math.max(3, Math.ceil(canvas.offsetHeight / anchorCell));
    anchor = new Uint8Array(anchorCols * anchorRows);
    tileBrand(anchor, anchorCols, anchorRows);
    if (nextCols === cols && nextRows === rows && live) return;
    if (live) {
      // A resize (browser zoom included) keeps the living field: the old grid
      // is resampled onto the new one and the forces pull the shape back over
      // the next few generations. Reseeding here meant a black banner
      // that replayed its whole history before showing anything.
      const prior = { live, age, cols, rows };
      cols = nextCols; rows = nextRows;
      live = new Uint8Array(cols * rows);
      spare = new Uint8Array(cols * rows);
      age = new Float32Array(cols * rows);
      for (let y = 0; y < rows; y++) {
        const sy = Math.min(prior.rows - 1, Math.round((y * prior.rows) / rows));
        for (let x = 0; x < cols; x++) {
          const sx = Math.min(prior.cols - 1, Math.round((x * prior.cols) / cols));
          const from = sy * prior.cols + sx, to = y * cols + x;
          live[to] = prior.live[from];
          age[to] = prior.age[from];
        }
      }
      return;
    }
    cols = nextCols; rows = nextRows;
    live = new Uint8Array(cols * rows);
    spare = new Uint8Array(cols * rows);
    age = new Float32Array(cols * rows);
    reseed();
  }

  function tileBrand(into, w, h) {
    const gw = grid?.cols ?? 13, gh = grid?.rows ?? 8;
    for (let ty = 0; ty < Math.ceil(h / gh); ty++) {
      for (let tx = 0; tx < Math.ceil(w / gw); tx++) {
        for (const [sx, sy] of seedCells ?? []) {
          const x = sx + tx * gw, y = sy + ty * gh;
          if (x < w && y < h) into[y * w + x] = 1;
        }
      }
    }
  }

  let reseedCount = 0;
  function reseed() {
    reseedCount += 1;
    // A fresh PRNG per reseed, so re-running from generation 0 reproduces the
    // same field. Capturing named frames walks time backwards, and without this
    // the second visit to a frame would differ from the first.
    const r = rng(seed);
    live.fill(0);
    age.fill(0);
    generation = 0;
    if (score) {
      const { placed, skipped } = placeScore(score, { cols, rows, random: r });
      // Kept so the build can report a score that asked for more than fits. A
      // disc too small for its population silently loses most of it, and the
      // banner still renders, which is the failure this whole subsystem exists
      // to catch.
      placement = {
        placed: placed.length,
        grid: { cols, rows },
        skipped: skipped.map((s) => ({
          object: s.entry.object,
          arrange: s.entry.arrange ?? "at",
          reason: s.reason,
        })),
      };
      for (const item of placed) {
        for (const [cx, cy] of item.cells) {
          const x = item.x + cx, y = item.y + cy;
          if (x >= 0 && y >= 0 && x < cols && y < rows) live[y * cols + x] = 1;
        }
      }
      genome = placed;
    } else {
      tileBrand(live, cols, rows);
      const extra = Math.floor(cols * rows * (density ?? 0.04));
      for (let k = 0; k < extra; k++) live[Math.floor(r() * cols * rows)] = 1;
    }
    for (let i = 0; i < live.length; i++) age[i] = live[i];
    advance(warmup);
    // Ages reset to the surviving field AFTER warmup: the seed soup died
    // during the warmup but kept age 1, so generation 0 used to show a faint
    // ghost of the whole seed that the live page then spent two seconds
    // fading. The opening frame is the featured image, so it has to be the
    // settled composition, not the memory of how it started.
    for (let i = 0; i < live.length; i++) age[i] = live[i];
  }

  function advance(generations) {
    for (let g = 0; g < generations; g++) {
      lifeStep(live, cols, rows, spare);
      const previous = live;
      live = spare;
      spare = previous;
      generation += 1;
      // Forces run after the rule, never instead of it. Targets are read at the
      // generation being stepped, so a target that travels takes its wall along.
      if (steps.length) {
        const state = { live, age, cols, rows, seconds: Math.max(0, (generation - warmup) / Math.max(1e-6, rate)) };
        for (const stepForce of steps) stepForce(state);
      }
    }
  }

  /** Advance to the generation that time `t` implies, in either direction. */
  let genSkip = 0;         // generations the live clock has jumped past
  let lastSettleWall = null;
  function settleTo(t) {
    let want = Math.max(0, Math.floor(t * rate)) + warmup - genSkip;
    if (want < generation) {
      genSkip = 0; // named frames are captured out of order: replay exactly
      reseed();
      want = Math.max(0, Math.floor(t * rate)) + warmup;
    }
    // A gap between consecutive live draws (a backgrounded tab, a paused
    // banner) is skipped rather than simulated: nobody watched those
    // generations, and replaying minutes of them stalls the page for seconds.
    // A capture simulates its full distance, because its draws are not
    // separated by wall time.
    const wall = typeof performance !== "undefined" ? performance.now() : 0;
    const resumed = lastSettleWall !== null && wall - lastSettleWall > 1000;
    lastSettleWall = wall;
    if (resumed && want - generation > rate) {
      genSkip += want - generation - 1;
      want = generation + 1;
    }
    advance(want - generation);
  }

  alloc();
  if (window.ResizeObserver) new ResizeObserver(alloc).observe(canvas);

  // The field paints as pixels, never as rectangles. Drawing each cell with
  // fillRect put a thousand alpha-blended rects on the canvas every frame,
  // which is fine on a GPU-composited canvas and 30fps on a software-
  // rasterized one, and Linux browsers land on software often enough that the
  // header cannot bet against it. So: one ImageData at grid resolution, one
  // nearest-neighbour upscale, and one destination-out pass with a static
  // grid mask to carve the gaps back between the cells. Three canvas calls a
  // frame regardless of how many cells are alive.
  const layers = new Map(); // per (gw,gh): grid canvas + its ImageData
  let compose = null;       // full-resolution scratch the mask is applied on
  const gapMasks = new Map(); // per grid and backing size, so layers never thrash
  function cellsOf(buffer, alphaOf, w, h, pointer, gw = cols, gh = rows, mask = null) {
    const sx = w / gw, sy = h / gh;
    const pad = Math.max(1, Math.min(sx, sy) * 0.12);
    const key = gw + "x" + gh;
    let layer = layers.get(key);
    if (!layer) {
      const grid = document.createElement("canvas");
      grid.width = gw; grid.height = gh;
      const gctx = grid.getContext("2d");
      layer = { grid, gctx, image: gctx.createImageData(gw, gh) };
      layers.set(key, layer);
    }
    const px = layer.image.data;
    for (let y = 0; y < gh; y++) {
      for (let x = 0; x < gw; x++) {
        const i = y * gw + x;
        let alpha = alphaOf(i, buffer);
        // A mask turns the field from wallpaper into a shape: the cells are
        // only drawn where the composition says there is something, so the
        // living layer forms the figure instead of sitting behind it.
        if (alpha > 0.02 && mask && !mask((x + 0.5) * sx, (y + 0.5) * sy)) alpha = 0;
        if (alpha > 0.02 && pointer) {
          // `reveal`: cells nearer the pointer brighten, so the field responds
          // without the reader having to click anything.
          const dx = x / gw - pointer.x, dy = y / gh - pointer.y;
          alpha *= 1 + 0.7 * pointer.weight * Math.exp(-(dx * dx + dy * dy) / 0.02);
        }
        const o = i * 4;
        px[o] = 255; px[o + 1] = 255; px[o + 2] = 255;
        px[o + 3] = alpha > 0.02 ? Math.min(255, alpha * 255) : 0;
      }
    }
    layer.gctx.putImageData(layer.image, 0, 0);
    if (!compose || compose.width !== canvas.width || compose.height !== canvas.height) {
      compose = document.createElement("canvas");
      compose.width = canvas.width; compose.height = canvas.height;
    }
    const cc = compose.getContext("2d");
    cc.setTransform(dpr, 0, 0, dpr, 0, 0);
    cc.clearRect(0, 0, w, h);
    cc.imageSmoothingEnabled = false;
    cc.drawImage(layer.grid, 0, 0, gw, gh, 0, 0, w, h);
    const wantMask = key + ":" + canvas.width + "x" + canvas.height;
    let gapMask = gapMasks.get(wantMask);
    if (!gapMask) {
      gapMask = document.createElement("canvas");
      gapMask.width = canvas.width; gapMask.height = canvas.height;
      const mc = gapMask.getContext("2d");
      mc.setTransform(dpr, 0, 0, dpr, 0, 0);
      mc.fillStyle = "#000";
      for (let x = 0; x <= gw; x++) mc.fillRect(x * sx - pad, 0, pad * 2, h);
      for (let y = 0; y <= gh; y++) mc.fillRect(0, y * sy - pad, w, pad * 2);
      gapMasks.set(wantMask, gapMask);
    }
    cc.globalCompositeOperation = "destination-out";
    cc.setTransform(1, 0, 0, 1, 0, 0);
    cc.drawImage(gapMask, 0, 0);
    cc.globalCompositeOperation = "source-over";
    ctx.drawImage(compose, 0, 0, canvas.width, canvas.height, 0, 0, w, h);
  }

  // The pointer writes into the field: cells near the cursor come alive and
  // the rule takes them from there, so a drag leaves a living wake that
  // evolves into gliders and ash. The one interaction the reader performs
  // without noticing they are performing it.
  function stampPointer(pointer) {
    const px = pointer.x * cols, py = pointer.y * rows;
    const radius = 2.5;
    for (let dy = -3; dy <= 3; dy++) {
      for (let dx = -3; dx <= 3; dx++) {
        const d2 = dx * dx + dy * dy;
        if (d2 > radius * radius) continue;
        const x = Math.floor(px) + dx, y = Math.floor(py) + dy;
        if (x < 0 || y < 0 || x >= cols || y >= rows) continue;
        if (writeRandom() < 0.14 * pointer.weight) {
          live[y * cols + x] = 1;
          age[y * cols + x] = 1;
        }
      }
    }
  }

  /** The header's targets in CELL coordinates, for the forces. */
  function targetsInCells(seconds) {
    const w = canvas.offsetWidth, h = canvas.offsetHeight;
    if (!w || !h) return [];
    return resolveTargets(targets, w, h, seconds).map((t) => ({
      cx: (t.x * cols) / w, cy: (t.y * rows) / h, r: (t.r * cols) / w,
    }));
  }

  //: Seconds for a newly born cell to reach full brightness, and for a dead one
  //: to fade out. Deaths linger longer than births so a moving thing leaves a
  //: wake rather than a hard trailing edge.
  const AGE_RISE = 0.26;
  const AGE_FALL = 0.62;
  let lastDrawnAt = null;

  /** Ease every cell's brightness toward its state, on real elapsed time.
   *
   * This used to happen once per generation, in steps of +0.34 and -0.12. At two
   * generations a second that is a fade rendered as three discrete brightness
   * levels arriving twice a second, which is the choppiness: the field was not
   * animating between its states, it was cutting between them. Integrating here
   * instead means the rate sets how often the pattern changes and this sets how
   * smoothly it gets there, which are two different things and were tangled.
   */
  function easeAges(t) {
    const dt = lastDrawnAt === null ? 0 : Math.min(0.25, Math.max(0, t - lastDrawnAt));
    lastDrawnAt = t;
    if (dt === 0) return;
    const up = 1 - Math.exp(-dt / AGE_RISE);
    const down = 1 - Math.exp(-dt / AGE_FALL);
    for (let i = 0; i < live.length; i++) {
      const target = live[i] ? 1 : 0;
      age[i] += (target - age[i]) * (live[i] ? up : down);
    }
  }

  return {
    report: () => ({ ...placement, alive: live.reduce((n, v) => n + v, 0) }),
    draw(t, pointer) {
      settleTo(t);
      easeAges(t);
      if (write && pointer && pointer.weight > 0) stampPointer(pointer);
      const w = canvas.offsetWidth, h = canvas.offsetHeight;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      // The institute's surface, held back so the living layer reads on top.
      // It is a ground, never a figure: the composition has to win.
      const anchorOpacity = (score && score.anchorOpacity) ?? 0.06;
      cellsOf(
        anchor, (i, b) => (b[i] ? anchorOpacity : 0),
        w, h, null, anchorCols, anchorRows
      );
      // Under the population, so the living cells stay the figure. Nothing is
      // masked: the forces put the cells where they are.
      drawOverlays(ctx, overlays, {
        w, h, t, live, cols, rows, targets: resolveTargets(targets, w, h, t),
      });
      cellsOf(live, (i, b) => (b[i] ? 0.5 + 0.5 * age[i] : 0.24 * age[i]),
              w, h, pointer, cols, rows, null);
    },
  };
}
