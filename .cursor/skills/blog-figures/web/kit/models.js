/**
 * The model library.
 *
 * A model turns the reader's parameters into derived quantities. These are the
 * relations that recur across explanatory figures, so that the common rung-3
 * figure needs no new code: the spec names a model, binds its inputs, and reads
 * its outputs. That matters because author-written maths is where a figure most
 * often goes quietly wrong, and a named model is testable once instead of
 * re-derived per article.
 *
 * Every model declares `inputs` and `outputs` so `blog-figures inspect` can
 * print the vocabulary and `validate` can check a spec's `with:` block without
 * running anything.
 *
 * A model must be pure and total: same inputs, same outputs, no NaN, no throw.
 * Nothing sweeps the declared ranges for you, so test a new model at its bounds.
 */

/** Clamp helper. Models receive reader input, so nothing may assume a range. */
const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);

/** Guard against division by zero without silently producing Infinity. */
const safeDiv = (a, b) => (b === 0 ? 0 : a / b);

export const MODELS = {
  "circle-overlap": {
    summary: "Two circles and the lens where they intersect.",
    inputs: {
      r1: "radius of the first circle",
      r2: "radius of the second circle",
      d: "distance between the two centres",
    },
    outputs: {
      lens: "area of the intersection",
      union: "area covered by either circle",
      fraction: "lens / union, 0 when disjoint and 1 when coincident",
      covered1: "lens / area of circle 1: how much of the FIRST circle is shared",
      covered2: "lens / area of circle 2: how much of the SECOND circle is shared",
      contained: "1 when the smaller circle sits entirely inside the larger",
    },
    fn({ r1, r2, d }) {
      r1 = Math.max(0, r1);
      r2 = Math.max(0, r2);
      d = Math.max(0, d);
      const a1 = Math.PI * r1 * r1;
      const a2 = Math.PI * r2 * r2;
      let lens;
      if (d >= r1 + r2) {
        lens = 0;
      } else if (d <= Math.abs(r1 - r2)) {
        lens = Math.PI * Math.min(r1, r2) ** 2;
      } else {
        // Standard circular-lens area. The acos arguments are clamped because
        // floating point drifts a hair outside [-1,1] near tangency, and acos
        // returns NaN there, which would poison every downstream readout.
        const c1 = clamp((d * d + r1 * r1 - r2 * r2) / (2 * d * r1), -1, 1);
        const c2 = clamp((d * d + r2 * r2 - r1 * r1) / (2 * d * r2), -1, 1);
        const tri = Math.sqrt(
          Math.max(0, (-d + r1 + r2) * (d + r1 - r2) * (d - r1 + r2) * (d + r1 + r2))
        );
        lens = r1 * r1 * Math.acos(c1) + r2 * r2 * Math.acos(c2) - 0.5 * tri;
      }
      const union = a1 + a2 - lens;
      // `fraction` is the Jaccard index and is symmetric, which makes it the
      // wrong quantity for any claim of the form "how much of X is inside Y":
      // two coincident circles of slightly different size score 0.94, not 1.
      // `covered1` and `covered2` are the asymmetric readings, and a figure
      // whose label names one of the two circles wants one of these.
      return {
        lens,
        union,
        fraction: clamp(safeDiv(lens, union), 0, 1),
        covered1: clamp(safeDiv(lens, a1), 0, 1),
        covered2: clamp(safeDiv(lens, a2), 0, 1),
        contained: d <= Math.abs(r1 - r2) ? 1 : 0,
      };
    },
  },

  threshold: {
    summary: "A quantity measured against a cutoff it may cross.",
    inputs: { value: "the quantity", cutoff: "the point it crosses" },
    outputs: {
      over: "1 when value exceeds cutoff, else 0",
      margin: "signed distance from the cutoff",
      ratio: "value / cutoff",
    },
    fn({ value, cutoff }) {
      return {
        over: value > cutoff ? 1 : 0,
        margin: value - cutoff,
        ratio: safeDiv(value, cutoff),
      };
    },
  },

  ratio: {
    summary: "One quantity as a share of another.",
    inputs: { numerator: "the part", denominator: "the whole" },
    outputs: { ratio: "part / whole", percent: "the same, times 100", rest: "1 - ratio" },
    fn({ numerator, denominator }) {
      const ratio = clamp(safeDiv(numerator, denominator), 0, 1);
      return { ratio, percent: ratio * 100, rest: 1 - ratio };
    },
  },

  tradeoff: {
    summary: "Two costs that move against each other under one control.",
    inputs: {
      a: "the first cost at full weight",
      b: "the second cost at full weight",
      weight: "0 spends everything on a, 1 spends everything on b",
    },
    outputs: {
      a_cost: "what a costs at this weight",
      b_cost: "what b costs at this weight",
      total: "their sum, the quantity being minimised",
      balance: "the weight, echoed for readouts",
    },
    fn({ a, b, weight }) {
      const w = clamp(weight, 0, 1);
      const a_cost = a * (1 - w);
      const b_cost = b * w;
      return { a_cost, b_cost, total: a_cost + b_cost, balance: w };
    },
  },

  "scaling-law": {
    summary: "A power law, for anything that improves with diminishing returns.",
    inputs: {
      x: "the input being scaled",
      exponent: "the power; negative for a loss curve",
      coefficient: "multiplier",
    },
    outputs: { y: "coefficient * x ** exponent", decade: "log10 of x" },
    fn({ x, exponent, coefficient }) {
      const safeX = Math.max(1e-9, x);
      return {
        y: coefficient * Math.pow(safeX, exponent),
        decade: Math.log10(safeX),
      };
    },
  },

  interp: {
    summary: "A position along an ordered set of named stops.",
    inputs: { t: "position, 0 to 1", stops: "array of {at, value, label}" },
    outputs: {
      value: "interpolated between the bracketing stops",
      index: "index of the stop at or before t",
      label: "that stop's label",
    },
    fn({ t, stops }) {
      const list = Array.isArray(stops) && stops.length ? stops : [{ at: 0, value: 0, label: "" }];
      const pos = clamp(t, 0, 1);
      let i = 0;
      while (i < list.length - 1 && list[i + 1].at <= pos) i += 1;
      const lo = list[i];
      const hi = list[Math.min(i + 1, list.length - 1)];
      const span = hi.at - lo.at;
      const k = span > 0 ? (pos - lo.at) / span : 0;
      return {
        value: lo.value + (hi.value - lo.value) * k,
        index: i,
        label: lo.label ?? "",
      };
    },
  },

  "set-ops": {
    summary: "Two labelled sets and what they share.",
    inputs: { a: "size of set A", b: "size of set B", shared: "size of the intersection" },
    outputs: {
      intersection: "shared, clamped to the smaller set",
      union: "a + b - intersection",
      jaccard: "intersection / union",
      only_a: "members of A alone",
      only_b: "members of B alone",
    },
    fn({ a, b, shared }) {
      const intersection = clamp(shared, 0, Math.min(a, b));
      const union = a + b - intersection;
      return {
        intersection,
        union,
        jaccard: clamp(safeDiv(intersection, union), 0, 1),
        only_a: a - intersection,
        only_b: b - intersection,
      };
    },
  },

  "cost-latency": {
    summary: "Queueing behaviour: latency rising as utilisation approaches one.",
    inputs: {
      arrival: "requests per second",
      service_time: "seconds one request occupies a server",
      servers: "how many run in parallel",
    },
    outputs: {
      utilisation: "offered load per server, 0 to 1",
      latency: "expected wait plus service, seconds",
      saturated: "1 once utilisation reaches the knee",
    },
    fn({ arrival, service_time, servers }) {
      const n = Math.max(1, servers);
      const rho = clamp(safeDiv(arrival * service_time, n), 0, 0.999);
      // M/M/n is overkill for a figure; this is the standard M/M/1-per-server
      // approximation, which has the right shape and the right knee.
      const latency = service_time / (1 - rho);
      return { utilisation: rho, latency, saturated: rho >= 0.85 ? 1 : 0 };
    },
  },
};

/** Run a named model. Throws with the known names, never with a bare KeyError. */
export function runModel(name, inputs) {
  const model = MODELS[name];
  if (!model) {
    throw new Error(
      `unknown model '${name}'; available: ${Object.keys(MODELS).sort().join(", ")}`
    );
  }
  return model.fn(inputs);
}

/** Metadata for `inspect` and for the Python-side validator. */
export function modelCatalogue() {
  return Object.entries(MODELS).map(([name, m]) => ({
    name,
    summary: m.summary,
    inputs: Object.keys(m.inputs),
    outputs: Object.keys(m.outputs),
  }));
}
