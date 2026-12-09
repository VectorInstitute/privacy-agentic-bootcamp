/**
 * The generative header, composed from named slots:
 *
 *   ground    the brand's WebGL fluid gradient (ground.js)
 *   field     a generative motif, chosen by the shape of the seed data (fields/)
 *   targets   shapes the composition is organised around (targets.js)
 *   forces    restoring rules that hold the field toward the targets (forces.js)
 *   overlays  quiet marks drawn relative to the targets (overlays.js)
 *   reactive  passive pointer responses (REACTIONS below, pointer.js)
 *   scrim     a darkening gradient, set in CSS by the page
 *
 * No slot knows what the article is about. A composition is a choice of module
 * and parameters per slot, so a new article needs a new spec and no new code.
 *
 * Everything is deterministic: the seed is an integer, the PRNG is explicit, and
 * `setArtifactState("frame:<name>")` renders a named frame rather than whatever
 * the clock says, so two builds of one spec produce the same poster.
 */

import { makeGround } from "./ground.js";
import { motifConstellation } from "./fields/constellation.js";
import { motifFlow } from "./fields/flow.js";
import { motifLattice } from "./fields/lattice.js";
import { makeSmoother } from "../pointer.js";

export { ARRANGEMENTS, BEHAVIOURS, OBJECTS } from "./life.js";
export { FORCES } from "./forces.js";
export { OVERLAYS } from "./overlays.js";
export { SHAPES } from "./targets.js";
export { hashText } from "./random.js";

export const MOTIFS = {
  lattice: {
    summary:
      "The brand's pixel pattern, static, with a Conway's Life population on top. " +
      "Seed it with a score of named Life objects and hold it with forces, so the " +
      "composition survives the rule instead of decaying to ash.",
    shape: "a discrete binary field, or a set of behaviours (settled, breathing, travelling, producing)",
    // The landing page composites its lattice with soft-light, which is right for
    // a uniform texture and wrong here: it flattens the anchor and the living
    // layer to the same weight, and the composition disappears into the
    // wallpaper. Screen keeps the two separable by alpha alone.
    blend: "screen",
    opacity: 0.92,
    make: motifLattice,
  },
  flow: {
    summary: "Particle traces following a vector field.",
    shape: "continuous direction, trajectories",
    // Thin marks need an additive blend or they disappear into a mid-tone ground.
    blend: "screen",
    opacity: 0.7,
    make: motifFlow,
  },
  constellation: {
    summary: "A force-laid node-link field.",
    shape: "relational data, a graph",
    blend: "screen",
    opacity: 0.85,
    make: motifConstellation,
  },
};

export const REACTIONS = {
  illuminate: "the ground's warp centre and the field follow the pointer",
  attract: "the field bends toward the pointer",
  reveal: "the field brightens near the pointer",
  write: "the pointer writes into the Life field, leaving a living wake",
  parallax: "layers separate on pointer and on scroll",
  none: "no pointer response",
};


// Pointer response is a nudge off the header's own motion, not a steering
// wheel: the ground is fBm whose first octave has period ~1, so the nudge is a
// fraction of one octave or the field re-rolls as the cursor crosses it.
const GROUND_NUDGE = 0.055; // noise-domain units at full presence
const PARALLAX_PX = [-10, -6];
// A parked cursor lets go after this long. Otherwise `write` feeds a permanent
// churning blob under it, and headless Chromium's synthetic pointermove at
// (0,0) disturbs every capture.
const IDLE_AFTER = 1.6;

export function mountHeader(root, spec) {
  const reduced =
    typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

  const groundCanvas = root.querySelector("[data-ground]");
  const fieldCanvas = root.querySelector("[data-field]");
  const inner = root.querySelector("[data-inner]");

  const seed = spec.seed >>> 0;
  const ground = makeGround(groundCanvas, {
    a: spec.gradient.a,
    b: spec.gradient.b,
    seed,
  });

  const motif = MOTIFS[spec.field.motif];
  if (!motif) {
    throw new Error(
      `unknown header motif '${spec.field.motif}'; available: ${Object.keys(MOTIFS).join(", ")}`
    );
  }
  fieldCanvas.style.mixBlendMode = motif.blend ?? "soft-light";
  fieldCanvas.style.opacity = String(motif.opacity ?? 0.95);
  const reactions = new Set(reduced ? [] : spec.reactive ?? []);
  const field = motif.make(fieldCanvas, {
    seed,
    ...spec.field,
    targets: spec.targets ?? [],
    forces: spec.forces ?? null,
    overlays: spec.overlays ?? [],
    write: reactions.has("write"),
  });
  const smoother = makeSmoother({ idleAfter: IDLE_AFTER });

  if (reactions.size) {
    root.addEventListener("pointermove", (e) => {
      const box = root.getBoundingClientRect();
      smoother.aim((e.clientX - box.left) / box.width, (e.clientY - box.top) / box.height);
    });
    root.addEventListener("pointerleave", () => smoother.release());
  }

  const fieldReacts =
    reactions.has("attract") ||
    reactions.has("reveal") ||
    reactions.has("illuminate") ||
    reactions.has("write");

  function frame(t, dt = 0) {
    // dt = 0 leaves the smoother exactly where it is and returns no pointer, so a
    // pinned frame is a pure function of `t`. Determinism of the captured image
    // depends on that.
    const pointer = smoother.advance(dt);
    if (reactions.has("illuminate") && ground.setNudge) {
      const k = pointer ? GROUND_NUDGE * pointer.weight : 0;
      ground.setNudge(pointer ? (pointer.x - 0.5) * k : 0, pointer ? (pointer.y - 0.5) * k : 0);
    }
    if (reactions.has("parallax") && inner) {
      const dx = pointer ? (pointer.x - 0.5) * PARALLAX_PX[0] * pointer.weight : 0;
      const dy = pointer ? (pointer.y - 0.5) * PARALLAX_PX[1] * pointer.weight : 0;
      inner.style.transform = `translate3d(${dx.toFixed(2)}px, ${dy.toFixed(2)}px, 0)`;
    }
    ground.draw(t);
    field.draw(t, fieldReacts ? pointer : null);
  }

  // `opening` is t=0, and it is three things at once: the captured featured
  // image, the `prefers-reduced-motion` poster, and the first frame the live
  // header draws. The reader who lands on the article sees the still they were
  // shown in the feed, and it moves off from there. Previously the featured image
  // was captured at t=31 while the live header started at t=0, so the two showed
  // unrelated compositions.
  //
  // `settled` and `late` exist for review: they are what the banner looks like
  // once it has travelled, and nothing ships from them.
  const FRAMES = { opening: 0, settled: 31, late: 62 };

  // Pinning a frame has to stop the clock as well as draw it. Without the pause,
  // the animation loop keeps running and overdraws the pinned frame before the
  // screenshot lands, so the captured featured image differs on every build even
  // though the PRNG is seeded. Two builds of the same article must agree, or the
  // manifest checksums mean nothing.
  let pinned = false;
  window.setArtifactState = (id) => {
    const name = String(id).replace(/^frame:/, "");
    const t = FRAMES[name];
    if (t === undefined) return false;
    pinned = true;
    smoother.reset();
    if (ground.setQuality) ground.setQuality(true);
    frame(t);
    return true;
  };
  window.resumeArtifact = () => {
    pinned = false;
    if (ground.setQuality) ground.setQuality(false);
  };
  window.artifactSamples = () =>
    Object.keys(FRAMES).map((name) => ({ id: `frame:${name}`, label: name }));
  window.artifactReadout = () => ({});
  // The capture asks these before trusting anything it screenshots.
  window.artifactGroundOk = () => ground.ok === true;
  window.artifactFieldReport = () => (field.report ? field.report() : null);
  window.artifactSummary = () =>
    `${spec.field.motif} field over a ${spec.gradient.name} gradient`;

  if (reduced) {
    // A static poster never pays the per-frame cost, so it gets full quality.
    if (ground.setQuality) ground.setQuality(true);
    frame(FRAMES.opening);
    return;
  }
  // A banner the reader has scrolled past costs nothing: the simulation and
  // both canvases stop until it is back in view. This is most of the page's
  // CPU story, because the header sits above everything the reader spends
  // time reading.
  let visible = true;
  if (typeof IntersectionObserver === "function") {
    new IntersectionObserver((entries) => {
      visible = entries.some((entry) => entry.isIntersecting);
    }).observe(root);
  }
  let t0 = null;
  let prev = null;
  const loop = (now) => {
    if (t0 === null) t0 = now;
    // Clamped: a backgrounded tab hands back a multi-second dt on return, which
    // would teleport the smoother and produce exactly the snap this replaced.
    const dt = prev === null ? 0 : Math.min(0.05, (now - prev) / 1000);
    prev = now;
    if (!pinned && visible) frame((now - t0) / 1000, dt);
    requestAnimationFrame(loop);
  };
  requestAnimationFrame(loop);
}

if (typeof document !== "undefined") {
  const boot = () => {
    const root = document.querySelector("[data-header]");
    const payload = document.getElementById("header-spec");
    if (root && payload) mountHeader(root, JSON.parse(payload.textContent));
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
}
