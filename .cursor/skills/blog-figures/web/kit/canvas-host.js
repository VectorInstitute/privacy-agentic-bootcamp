/**
 * Host for a canvas figure: a project module in, the capture contract out.
 *
 * Why this exists. The declarative kit draws SVG marks and puts the reader's
 * controls in a panel beside the figure. That is the right shape for a figure
 * whose claim *is* a parameter the reader sets. It is the wrong shape for a
 * figure whose claim is a form: a surface, a field, a flow. Rendering those as
 * flat marks with a slider bolted on produces something that reads as a PDF
 * figure with a control accidentally attached, which is worse than either a good
 * still or a good animation.
 *
 * So a figure may instead supply a module. It gets a canvas, the brand tokens,
 * its data, and the same pointer follower the header uses, and it is responsible
 * for its own rendering. In exchange it must return the four things the
 * reduction pipeline drives, which is what this host publishes on its behalf.
 *
 * Modules are bundled and inlined at build time, so nothing here reaches the
 * network.
 */

const REGISTRY = "__artifactModules";

import { publishHeight } from "./embed.js";
export function mountCanvas(root, spec) {
  const registry = window[REGISTRY] || {};
  const factory = registry[spec.module];
  if (!factory) {
    throw new Error(
      `canvas module '${spec.module}' was not bundled; available: ` +
        `${Object.keys(registry).join(", ") || "none"}`
    );
  }

  const stage = root.querySelector("[data-stage]");
  const live = root.querySelector("[data-live]");

  const ctx = {
    token: (name) => spec.tokens[name] || spec.tokens["accent.primary"] || "#000000",
    data: spec.data,
    reduced:
      typeof matchMedia === "function" &&
      matchMedia("(prefers-reduced-motion: reduce)").matches,
  };

  const view = factory(stage, ctx);

  // Named frames are the reduction. A figure that animates on a loop has no
  // natural "state" to capture, so it declares the moments worth capturing and
  // the still is built from those.
  const frames = view.frames || [{ id: "frame:settled", label: "settled", t: 0 }];
  const byId = new Map(frames.map((f) => [f.id, f]));
  let current = frames[0];

  const announce = () => {
    if (!live) return;
    const readout = view.readout ? view.readout(current.t) : {};
    const text = Object.values(readout)
      .map((entry) => entry.display)
      .join("; ");
    if (text) live.textContent = text;
  };

  window.artifactSamples = () => frames.map((f) => ({ id: f.id, label: f.label }));

  window.setArtifactState = (id) => {
    const frame = byId.get(String(id));
    if (!frame) return false;
    current = frame;
    view.pin(frame.t);
    announce();
    return true;
  };

  window.resumeArtifact = () => {
    if (view.resume) view.resume();
  };

  window.artifactReadout = () => (view.readout ? view.readout(current.t) : {});

  // Per frame, not per figure. The reduction refuses to build small multiples
  // whose panels all say the same thing, and rightly: a figure whose summary is
  // its alt text at every state has states that carry nothing.
  window.artifactSummary = () => {
    const readout = view.readout ? view.readout(current.t) : {};
    const parts = Object.values(readout).map((entry) => entry.display);
    return parts.length ? parts.join("; ") : current.label;
  };

  window.artifactReduceMotion = view.reduced === true;

  // Keyboard reach. A canvas figure has nothing to tab to on its own, so the
  // frames are exposed as a real control: arrow keys step between them and the
  // live region announces the change. Without this the figure is decoration to a
  // keyboard reader, whatever it looks like to everyone else.
  const keys = root.querySelector("[data-frames]");
  if (keys) {
    frames.forEach((frame, index) => {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = frame.label;
      button.setAttribute("aria-pressed", String(index === 0));
      button.addEventListener("click", () => {
        [...keys.children].forEach((b) => b.setAttribute("aria-pressed", "false"));
        button.setAttribute("aria-pressed", "true");
        window.setArtifactState(frame.id);
      });
      keys.appendChild(button);
    });
    keys.addEventListener("keydown", (event) => {
      const step = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
      if (!step) return;
      event.preventDefault();
      const buttons = [...keys.children];
      const at = buttons.findIndex((b) => b.getAttribute("aria-pressed") === "true");
      const next = buttons[(at + step + buttons.length) % buttons.length];
      next.focus();
      next.click();
    });
  }

  announce();
  publishHeight();
  return view;
}

if (typeof document !== "undefined") {
  const boot = () => {
    const root = document.querySelector("[data-canvas-figure]");
    const payload = document.getElementById("figure-spec");
    if (root && payload) mountCanvas(root, JSON.parse(payload.textContent));
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
}
