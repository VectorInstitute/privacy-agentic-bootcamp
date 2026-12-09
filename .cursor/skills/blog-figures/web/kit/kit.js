/**
 * The component runtime.
 *
 * One loop: parameters the reader supplies, a model that derives quantities from
 * them, readouts that say what the figure now reads, and marks that draw it.
 * Nothing is keyframed and there are no baked states, so every position between
 * the author's chosen samples is reachable. That is the whole difference between
 * this and a row of buttons.
 *
 * The runtime owns keyboard operation, focus, the live region, and the reduced-
 * motion path, deriving all of them from the declared bindings. Accessibility is
 * therefore a property of the declaration rather than of the author remembering.
 *
 * It also owns the capture contract that the reduction pipeline drives:
 *
 *   window.artifactSamples()   -> [{id, label}]
 *   window.setArtifactState(id)
 *   window.artifactReadout()   -> {name: {value, display}}
 *   window.artifactSummary()   -> string
 *
 * `capture.mjs` already prefers setArtifactState over clicking, so the still and
 * the small multiples are screenshots of this component at declared sample
 * points. The reduction cannot drift from the thing it reduces, because it is
 * the thing it reduces.
 */

import { runModel } from "./models.js";
import { buildMark } from "./marks.js";
import { scaleLinear } from "d3-scale";
import { publishHeight } from "./embed.js";

const SVG_NS = "http://www.w3.org/2000/svg";
const reduceMotion =
  typeof matchMedia === "function" && matchMedia("(prefers-reduced-motion: reduce)").matches;

const FORMATS = {
  percent: (v) => `${Math.round(v * 100)}%`,
  number: (v) => (Number.isInteger(v) ? String(v) : v.toFixed(2)),
  integer: (v) => String(Math.round(v)),
  seconds: (v) => `${v.toFixed(2)}s`,
  ratio: (v) => `${v.toFixed(2)}×`,
};

export function mount(root, spec) {
  const tokens = spec.tokens ?? {};
  const token = (name) => tokens[name] ?? name;

  // ---------------------------------------------------------------- state
  const params = spec.params ?? [];
  const state = {};
  for (const p of params) state[p.id] = p.value ?? p.min ?? 0;

  const defsNode = document.createElementNS(SVG_NS, "defs");
  let uid = 0;

  /**
   * Resolve a spec value against the current scope.
   *
   * Deliberately not an expression evaluator. A number is a literal; a string is
   * a name looked up in scope; {ref, scale, offset} is a linear transform. An
   * unknown name fails loudly with the available names, because a silent
   * undefined becomes NaN three layers later where it is unattributable.
   */
  function value(v, scope) {
    if (typeof v === "number") return v;
    if (typeof v === "string") {
      if (!(v in scope)) {
        throw new Error(
          `'${v}' is not a parameter or a model output; available: ` +
            Object.keys(scope).sort().join(", ")
        );
      }
      return scope[v];
    }
    if (v && typeof v === "object" && "ref" in v) {
      return value(v.ref, scope) * (v.scale ?? 1) + (v.offset ?? 0);
    }
    throw new Error(`cannot resolve value ${JSON.stringify(v)}`);
  }

  const point = (at, scope) => [value(at[0], scope), value(at[1], scope)];

  function text(t, scope) {
    if (typeof t !== "string") return String(t ?? "");
    // "{name}" interpolates from scope; anything else is a literal.
    return t.replace(/\{([a-z0-9_.]+)\}/gi, (m, name) =>
      name in scope ? formatValue(scope[name], "number") : m
    );
  }

  function series(markSpec, scope) {
    const data = Array.isArray(markSpec.data) ? markSpec.data : scope[markSpec.data] ?? [];
    const points = data.map((d) => (Array.isArray(d) ? d : [d[markSpec.x], d[markSpec.y]]));
    const sx = scaleLinear().domain(markSpec.domain ?? [0, 1]).range(markSpec.range?.x ?? [0, spec.stage.width]);
    const sy = scaleLinear().domain(markSpec.range_y ?? [0, 1]).range(markSpec.range?.y ?? [spec.stage.height, 0]);
    return { sx, sy, points, baseline: markSpec.baseline ?? spec.stage.height };
  }

  const geometryOf = {};
  const ctx = {
    token,
    value,
    point,
    text,
    series,
    uid: () => `${spec.id}-${uid++}`,
    defs: (node) => {
      defsNode.appendChild(node);
      return document.createElementNS(SVG_NS, "g");
    },
    markGeometry: (index, scope) => geometryOf[index](scope),
  };

  // ---------------------------------------------------------------- stage
  const svg = document.createElementNS(SVG_NS, "svg");
  svg.setAttribute("viewBox", `0 0 ${spec.stage.width} ${spec.stage.height}`);
  svg.setAttribute("class", "ad-stage");
  svg.setAttribute("tabindex", "0");
  svg.setAttribute("role", "application");
  svg.setAttribute("aria-label", spec.stage_label ?? spec.question ?? "Interactive figure");
  svg.appendChild(defsNode);

  const marks = (spec.draw ?? []).map((markSpec, index) => {
    // Circle geometry is published so `intersection` can reference it by index
    // rather than recomputing the same numbers from the same inputs.
    if (markSpec.mark === "circle") {
      geometryOf[index] = (scope) => {
        const [cx, cy] = point(markSpec.at, scope);
        return { cx, cy, r: value(markSpec.r, scope) };
      };
    }
    const built = buildMark(markSpec, ctx);
    svg.appendChild(built.node);
    return built;
  });

  // ---------------------------------------------------------------- readouts
  function formatValue(v, format) {
    if (typeof v === "string") return v;
    return (FORMATS[format] ?? FORMATS.number)(v);
  }

  function readoutValues(scope) {
    const out = {};
    for (const r of spec.readout ?? []) {
      if (r.bands) {
        const raw = value(r.of, scope);
        let label = r.bands[r.bands.length - 1][1];
        for (const [limit, name] of r.bands) {
          if (raw < limit) { label = name; break; }
        }
        out[r.id] = { value: raw, display: label };
      } else {
        const raw = value(r.of, scope);
        out[r.id] = { value: raw, display: formatValue(raw, r.format) };
      }
    }
    return out;
  }

  // ---------------------------------------------------------------- chrome
  //
  // One card: stage on top, a reading strip along the bottom, sliders (when a
  // parameter declares one) in a row inside the same card. No title, no
  // question, no visible text alternative: the article page owns the caption,
  // and everything the figure needs to say while it is being operated fits in
  // the strip. The hint settles into a line under the card after the first
  // touch, and stills hide it.
  const wrap = document.createElement("div");
  wrap.className = "ad-component";
  wrap.setAttribute("data-artifact", spec.id);

  const card = document.createElement("div");
  card.className = "ad-card";

  // The reduction target: stage plus reading, without the sliders and the
  // floating hint, which are affordances a still cannot offer.
  const reduceBox = document.createElement("div");
  reduceBox.setAttribute("data-artifact-reduce", "");

  const stageCell = document.createElement("div");
  stageCell.className = "ad-stage-cell";
  stageCell.appendChild(svg);

  let cue = null;
  if (spec.hint) {
    cue = document.createElement("div");
    cue.className = "ad-cue";
    cue.setAttribute("aria-hidden", "true");
    cue.textContent = spec.hint;
    stageCell.appendChild(cue);
    // The instruction stops floating over the stage at the first touch, but it
    // does not leave. A reader who comes back to the figure still has to know
    // what it responds to, and an instruction that erases itself cannot be
    // recovered. It settles into a quiet line under the card, appended outside
    // the reduction box so the static still is unchanged.
    const settle = () => {
      if (!cue) return;
      cue.setAttribute("data-settled", "");
      cue.removeAttribute("aria-hidden");
      card.appendChild(cue);
      cue = null;
    };
    svg.addEventListener("pointerdown", settle, { once: true });
    svg.addEventListener("keydown", settle, { once: true });
  }

  const strip = document.createElement("div");
  strip.className = "ad-strip";
  const readoutNodes = {};
  for (const r of spec.readout ?? []) {
    if (r.lead) {
      const row = document.createElement("p");
      row.className = "ad-lead";
      row.setAttribute("role", "status");
      row.setAttribute("aria-live", "polite");
      readoutNodes[r.id] = row;
      strip.appendChild(row);
    } else {
      const row = document.createElement("div");
      row.className = "ad-metric";
      const k = document.createElement("span");
      k.className = "ad-k";
      k.textContent = r.label;
      const v = document.createElement("span");
      v.className = "ad-v";
      row.append(k, v);
      readoutNodes[r.id] = v;
      strip.appendChild(row);
    }
  }

  reduceBox.append(stageCell, strip);
  card.appendChild(reduceBox);

  const controls = document.createElement("div");
  controls.className = "ad-controls";
  for (const p of params) {
    if (!p.bind?.range) continue;
    const field = document.createElement("div");
    field.className = "ad-control";
    const label = document.createElement("label");
    label.textContent = p.label;
    label.htmlFor = `${spec.id}-${p.id}`;
    const input = document.createElement("input");
    Object.assign(input, { type: "range", id: `${spec.id}-${p.id}`, value: state[p.id] });
    input.min = p.min; input.max = p.max; input.step = p.step ?? 1;
    input.addEventListener("input", () => { state[p.id] = Number(input.value); render(); });
    p._input = input;
    field.append(label, input);
    controls.appendChild(field);
  }
  if (controls.childElementCount) card.appendChild(controls);

  wrap.appendChild(card);

  // The text alternative is for assistive tech, not a visible disclosure the
  // sighted reader has to scroll past; the shipped text-alternative.txt still
  // carries it for anyone who needs the plain file.
  if (spec.alt) {
    const altNode = document.createElement("p");
    altNode.className = "ad-sr";
    altNode.id = `${spec.id}-alt`;
    altNode.textContent = spec.alt;
    wrap.appendChild(altNode);
    svg.setAttribute("aria-describedby", altNode.id);
  }

  root.appendChild(wrap);

  // ---------------------------------------------------------------- bindings
  const dragParam = params.find((p) => p.bind?.drag);
  if (dragParam) {
    const axis = dragParam.bind.drag;
    const axisIndex = axis === "y" ? 1 : 0;
    let dragging = false;
    /** The pointer position in stage units, unclamped. */
    const rawStage = (event) => {
      const box = svg.getBoundingClientRect();
      const fx = (event.clientX - box.left) / box.width;
      const fy = (event.clientY - box.top) / box.height;
      const along = axis === "y" ? fy : fx;
      const size = axis === "y" ? spec.stage.height : spec.stage.width;
      return along * size;
    };
    // The pointer maps to the parameter through the handle's own geometry, not
    // one-to-one onto the value. A mark can draw the parameter through a derived
    // map and a mirror (`at: [{ref: gap, scale: -1, offset: 560}, …]`), and any
    // fixed pointer-to-value gain is then wrong twice: the handle crawls when
    // the geometry compresses the range, and it moves against the cursor when
    // the map descends. Inverting handleCoord() makes the grabbed point track
    // the cursor exactly, in whichever direction the drawing actually runs.
    const coordOf = (mark) => (v) => {
      const base = { ...state, [dragParam.id]: v };
      const scope = { ...base, ...derivedNow(base) };
      return value(mark.at[axisIndex], scope);
    };
    // A mark qualifies only if its coordinate actually moves with the
    // parameter; inverting a constant would slam the value to an endpoint.
    const responds = (mark) => {
      try {
        const f = coordOf(mark);
        return Math.abs(f(dragParam.max) - f(dragParam.min)) > 1e-6;
      } catch {
        return false;
      }
    };
    const handleMark = (spec.draw ?? [])
      .filter((m) => (m.mark === "handle" || m.mark === "circle") && m.at)
      .sort((a, b) => (a.mark === "handle" ? -1 : 0) - (b.mark === "handle" ? -1 : 0))
      .find(responds);
    const handleCoord = handleMark ? coordOf(handleMark) : null;
    const clamped = (v) => Math.max(dragParam.min, Math.min(dragParam.max, v));
    /** The parameter value that puts the handle at stage coordinate `target`. */
    const solveFor = (target) => {
      let lo = dragParam.min, hi = dragParam.max;
      const rising = handleCoord(hi) >= handleCoord(lo);
      if (!rising) [lo, hi] = [hi, lo];
      // Bisection over a piecewise-linear monotone map. Flat spans resolve to
      // one edge of the span, which is the correct reading of a plateau: the
      // handle holds still until the cursor has crossed it.
      for (let i = 0; i < 48; i++) {
        const mid = (lo + hi) / 2;
        if (handleCoord(mid) < target) lo = mid; else hi = mid;
      }
      return clamped((lo + hi) / 2);
    };
    // Grab offset in stage units: the distance from the cursor to the handle's
    // centre at grab time, held for the whole drag so the handle does not jump
    // to the cursor on pointerdown.
    let grabOffset = 0;
    if (!handleMark) {
      // Nothing draws the parameter, so there is no geometry to invert; the
      // stage itself is the scale and the value maps one-to-one onto it.
      svg.addEventListener("pointerdown", (e) => {
        dragging = true;
        grabOffset = state[dragParam.id] - rawStage(e);
        svg.setPointerCapture(e.pointerId);
        e.preventDefault();
      });
      svg.addEventListener("pointermove", (e) => {
        if (!dragging) return;
        state[dragParam.id] = clamped(rawStage(e) + grabOffset);
        render();
      });
    } else {
      svg.addEventListener("pointerdown", (e) => {
        dragging = true;
        grabOffset = handleCoord(state[dragParam.id]) - rawStage(e);
        svg.setPointerCapture(e.pointerId);
        e.preventDefault();
      });
      svg.addEventListener("pointermove", (e) => {
        if (!dragging) return;
        state[dragParam.id] = solveFor(rawStage(e) + grabOffset);
        render();
      });
    }
    const stop = () => { dragging = false; };
    svg.addEventListener("pointerup", stop);
    svg.addEventListener("pointercancel", stop);
  }

  // Keyboard operation covers every parameter, not only the dragged one: the
  // first two arrow axes are bound to the first two parameters so a keyboard
  // reader reaches the same states a pointer reader does.
  svg.addEventListener("keydown", (event) => {
    const primary = params[0];
    const secondary = params[1];
    const stepOf = (p) => (event.shiftKey ? p?.bind?.keys?.coarse ?? 24 : p?.bind?.keys?.step ?? 8);
    let handled = true;
    const bump = (p, delta) => {
      if (!p) return;
      state[p.id] = Math.max(p.min, Math.min(p.max, state[p.id] + delta));
      if (p._input) p._input.value = state[p.id];
    };
    switch (event.key) {
      case "ArrowLeft": bump(primary, -stepOf(primary)); break;
      case "ArrowRight": bump(primary, stepOf(primary)); break;
      case "ArrowDown": case "-": bump(secondary, -stepOf(secondary)); break;
      case "ArrowUp": case "+": case "=": bump(secondary, stepOf(secondary)); break;
      case "Home":
        for (const p of params) {
          state[p.id] = p.value ?? p.min;
          if (p._input) p._input.value = state[p.id];
        }
        break;
      default: handled = false;
    }
    if (handled) { event.preventDefault(); render(); }
  });

  /** Piecewise-linear maps from one parameter to another quantity.
   *
   * Still not an expression evaluator: a `derived` entry is a name, a source
   * parameter, and a table of stops that is interpolated between. That is
   * enough for the case a linear {ref, scale, offset} cannot express, which is
   * a quantity that holds flat and then steps, and it keeps the arithmetic in
   * the spec where it can be read rather than in a figure module where it
   * cannot. Stops must be sorted; validation rejects them otherwise.
   */
  function interpolate(stops, x) {
    if (!stops.length) return 0;
    if (x <= stops[0][0]) return stops[0][1];
    for (let i = 1; i < stops.length; i++) {
      const [x0, y0] = stops[i - 1], [x1, y1] = stops[i];
      if (x <= x1) {
        const span = x1 - x0;
        return span === 0 ? y1 : y0 + ((y1 - y0) * (x - x0)) / span;
      }
    }
    return stops[stops.length - 1][1];
  }

  function derivedNow(base) {
    const out = {};
    for (const d of spec.derived ?? []) {
      const from = d.from;
      if (!(from in base)) {
        throw new Error(
          `derived '${d.id}' reads '${from}', which is not a parameter; available: ` +
            Object.keys(base).sort().join(", ")
        );
      }
      out[d.id] = interpolate(d.stops ?? [], base[from]);
    }
    return out;
  }

  // ---------------------------------------------------------------- render
  function scopeNow() {
    const base = { ...state, ...derivedNow(state) };
    const inputs = {};
    for (const [k, v] of Object.entries(spec.model?.with ?? {})) {
      inputs[k] = typeof v === "string" && v in base ? base[v] : v;
    }
    const derived = spec.model?.use ? runModel(spec.model.use, inputs) : {};
    return { ...base, ...derived };
  }

  let lastScope = {};
  function render() {
    const scope = scopeNow();
    lastScope = scope;
    for (const m of marks) m.update(scope);
    const values = readoutValues(scope);
    for (const [id, node] of Object.entries(readoutNodes)) {
      if (values[id]) node.textContent = values[id].display;
    }
  }

  function summary() {
    const values = readoutValues(lastScope);
    const parts = (spec.readout ?? []).map((r) => `${r.label}: ${values[r.id]?.display}`);
    return parts.join("; ");
  }

  // ---------------------------------------------------------------- capture
  const samples = (spec.samples ?? []).map((s, i) => ({
    id: s.id ?? `sample:${i}`,
    label: s.label ?? `Sample ${i + 1}`,
    set: s.set ?? s,
  }));

  const api = {
    artifactSamples: () => samples.map(({ id, label }) => ({ id, label })),
    setArtifactState(id) {
      const sample = samples.find((s) => s.id === id) ?? samples[Number(String(id).split(":")[1])];
      if (!sample) return false;
      for (const [k, v] of Object.entries(sample.set)) {
        if (k in state) {
          state[k] = v;
          const p = params.find((q) => q.id === k);
          if (p?._input) p._input.value = v;
        }
      }
      render();
      return true;
    },
    artifactReadout: () => readoutValues(lastScope),
    artifactSummary: summary,
  };
  Object.assign(window, api);
  window.artifactReduceMotion = reduceMotion;

  render();
  root.dispatchEvent(new CustomEvent("artifact-ready", { bubbles: true }));
  publishHeight();
  return api;
}

// Auto-mount when the page embeds a spec, which is how the built component runs.
if (typeof document !== "undefined") {
  const boot = () => {
    const holder = document.querySelector("[data-artifact-spec]");
    const payload = document.getElementById("artifact-spec");
    if (holder && payload) mount(holder, JSON.parse(payload.textContent));
  };
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
}
