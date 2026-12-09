/**
 * The mark vocabulary.
 *
 * A mark is one drawable thing. Each declares which of its properties are
 * dynamic, and the runtime builds the SVG once and then patches only those
 * attributes. Rebuilding the DOM on every pointer move is what makes a figure
 * feel cheap; patching attributes is what makes it feel like the reader is
 * moving the thing itself.
 *
 * Colours are design tokens, never hex. The renderer resolves them, so a figure
 * cannot be off-palette by accident and a brand change reaches every figure.
 */

import { line as d3line, area as d3area, curveMonotoneX, curveLinear } from "d3-shape";
import { scaleLinear } from "d3-scale";

const SVG_NS = "http://www.w3.org/2000/svg";

const el = (name, attrs = {}) => {
  const node = document.createElementNS(SVG_NS, name);
  for (const [k, v] of Object.entries(attrs)) {
    if (v !== undefined && v !== null) node.setAttribute(k, String(v));
  }
  return node;
};

const CURVES = { linear: curveLinear, monotone: curveMonotoneX };

/**
 * Every mark: build(spec, ctx) -> {node, update(scope)}.
 *
 * `ctx` carries the token resolver and the stage geometry. `scope` is
 * {...params, ...derived} and is the only thing a mark may read at update time.
 */
export const MARKS = {
  circle: {
    summary: "A circle. The workhorse for sets, regions, and nodes.",
    props: ["at", "r", "token", "fill_opacity", "stroke_width", "stroke"],
    build(spec, ctx) {
      const node = el("circle", {
        fill: ctx.token(spec.token ?? "accent.primary"),
        "fill-opacity": spec.fill_opacity ?? 0.15,
        stroke: ctx.token(spec.stroke ?? spec.token ?? "accent.primary"),
        "stroke-width": spec.stroke_width ?? 2.5,
      });
      return {
        node,
        update(scope) {
          const [cx, cy] = ctx.point(spec.at, scope);
          node.setAttribute("cx", cx);
          node.setAttribute("cy", cy);
          node.setAttribute("r", Math.max(0, ctx.value(spec.r, scope)));
        },
      };
    },
  },

  intersection: {
    summary: "The lens where two circle marks overlap, drawn as a clipped circle.",
    props: ["of", "token", "fill_opacity"],
    build(spec, ctx) {
      // A clipPath is used rather than a computed lens path because the clip
      // follows the two circles exactly, including the degenerate cases
      // (tangent, contained) where a hand-built path would need special cases.
      const clipId = `clip-${ctx.uid()}`;
      const clip = el("clipPath", { id: clipId });
      const clipCircle = el("circle");
      clip.appendChild(clipCircle);
      const group = el("g", { "clip-path": `url(#${clipId})` });
      const lens = el("circle", {
        fill: ctx.token(spec.token ?? "accent.support"),
        "fill-opacity": spec.fill_opacity ?? 0.5,
      });
      group.appendChild(lens);
      const frag = el("g");
      frag.appendChild(ctx.defs(clip));
      frag.appendChild(group);
      const [firstRef, secondRef] = spec.of;
      return {
        node: frag,
        update(scope) {
          const first = ctx.markGeometry(firstRef, scope);
          const second = ctx.markGeometry(secondRef, scope);
          clipCircle.setAttribute("cx", first.cx);
          clipCircle.setAttribute("cy", first.cy);
          clipCircle.setAttribute("r", first.r);
          lens.setAttribute("cx", second.cx);
          lens.setAttribute("cy", second.cy);
          lens.setAttribute("r", second.r);
        },
      };
    },
  },

  rect: {
    summary: "A rectangle. Bars, panels, bands.",
    props: ["at", "w", "h", "token", "fill_opacity", "radius"],
    build(spec, ctx) {
      const node = el("rect", {
        fill: ctx.token(spec.token ?? "accent.primary"),
        "fill-opacity": spec.fill_opacity ?? 1,
        rx: spec.radius ?? 0,
      });
      return {
        node,
        update(scope) {
          const [x, y] = ctx.point(spec.at, scope);
          const w = Math.max(0, ctx.value(spec.w, scope));
          const h = Math.max(0, ctx.value(spec.h, scope));
          node.setAttribute("x", x);
          node.setAttribute("y", y);
          node.setAttribute("width", w);
          node.setAttribute("height", h);
        },
      };
    },
  },

  line: {
    summary: "A polyline through data. Use for a curve the reader is varying.",
    props: ["data", "x", "y", "domain", "range", "token", "stroke_width", "curve"],
    build(spec, ctx) {
      const node = el("path", {
        fill: "none",
        stroke: ctx.token(spec.token ?? "accent.primary"),
        "stroke-width": spec.stroke_width ?? 2.5,
        "stroke-linejoin": "round",
        "stroke-linecap": "round",
      });
      return {
        node,
        update(scope) {
          const { sx, sy, points } = ctx.series(spec, scope);
          const path = d3line()
            .x((d) => sx(d[0]))
            .y((d) => sy(d[1]))
            .curve(CURVES[spec.curve] ?? curveMonotoneX);
          node.setAttribute("d", path(points) ?? "");
        },
      };
    },
  },

  area: {
    summary: "A filled region under a curve.",
    props: ["data", "x", "y", "domain", "range", "token", "fill_opacity", "curve"],
    build(spec, ctx) {
      const node = el("path", {
        fill: ctx.token(spec.token ?? "accent.primary"),
        "fill-opacity": spec.fill_opacity ?? 0.18,
        stroke: "none",
      });
      return {
        node,
        update(scope) {
          const { sx, sy, points, baseline } = ctx.series(spec, scope);
          const path = d3area()
            .x((d) => sx(d[0]))
            .y0(baseline)
            .y1((d) => sy(d[1]))
            .curve(CURVES[spec.curve] ?? curveMonotoneX);
          node.setAttribute("d", path(points) ?? "");
        },
      };
    },
  },

  axis: {
    summary: "A labelled baseline with ticks.",
    props: ["at", "length", "domain", "orient", "ticks", "labels", "label"],
    build(spec, ctx) {
      const group = el("g");
      // On a dark, saturated ground `line.rule` measures barely above the
      // background, so an axis drawn in it is a row of floating labels with no
      // line under them. A named axis is content and gets the readable ink.
      const rule = el("line", {
        stroke: ctx.token(spec.labels ? "text.secondary" : "line.rule"),
        "stroke-width": 1,
        opacity: spec.labels ? 0.55 : 1,
      });
      group.appendChild(rule);
      const horizontal = (spec.orient ?? "x") === "x";
      const [x0, y0] = spec.at;
      const length = spec.length;
      const scale = scaleLinear().domain(spec.domain ?? [0, 1]).range([0, length]);
      // Named stops rather than numbers. An axis whose positions have names is
      // a different thing from a measured scale: "baseline, advanced, agentic,
      // agent-native" are the readings, and printing 0.25 / 0.5 / 0.75 beside
      // them would invite the reader to treat the spacing as a quantity.
      const stops = spec.labels
        ? spec.labels.map((name, i) => ({
            value: spec.labels.length === 1 ? 0 : i / (spec.labels.length - 1),
            text: name,
          }))
        : scale.ticks(spec.ticks ?? 4).map((v) => ({ value: v, text: String(v) }));
      for (const stop of stops) {
        const tick = stop.text;
        const offset = scale(stop.value);
        const tx = horizontal ? x0 + offset : x0;
        const ty = horizontal ? y0 : y0 - offset;
        group.appendChild(
          el("line", {
            x1: tx, y1: ty,
            x2: horizontal ? tx : tx - 5,
            y2: horizontal ? ty + 5 : ty,
            stroke: ctx.token(spec.labels ? "text.secondary" : "line.rule"),
            "stroke-width": 1,
            opacity: spec.labels ? 0.55 : 1,
          })
        );
        const text = el("text", {
          x: horizontal ? tx : tx - 9,
          y: horizontal ? ty + 22 : ty + 4,
          "text-anchor": horizontal ? "middle" : "end",
          // Named stops are content, not chrome. At 12px in the secondary ink
          // they sat under the legibility floor on a gradient ground, which
          // made the one thing telling the reader what the positions are the
          // least readable thing in the figure.
          fill: ctx.token(spec.labels ? "text.primary" : "text.secondary"),
          "font-size": spec.labels ? 15 : 12,
          "font-weight": spec.labels ? 600 : 400,
        });
        text.textContent = String(tick);
        group.appendChild(text);
      }
      if (spec.label) {
        const label = el("text", {
          x: horizontal ? x0 + length / 2 : x0 - 9,
          y: horizontal ? y0 + 38 : y0 - length - 12,
          "text-anchor": horizontal ? "middle" : "end",
          fill: ctx.token("text.secondary"),
          "font-size": 12,
          "letter-spacing": 1,
        });
        label.textContent = spec.label;
        group.appendChild(label);
      }
      rule.setAttribute("x1", x0);
      rule.setAttribute("y1", y0);
      rule.setAttribute("x2", horizontal ? x0 + length : x0);
      rule.setAttribute("y2", horizontal ? y0 : y0 - length);
      return { node: group, update() {} };
    },
  },

  label: {
    summary: "Static or bound text on the stage.",
    props: ["at", "text", "token", "size", "anchor", "weight", "tracking"],
    build(spec, ctx) {
      const node = el("text", {
        "text-anchor": spec.anchor ?? "middle",
        fill: ctx.token(spec.token ?? "text.primary"),
        "font-size": spec.size ?? 13,
        "font-weight": spec.weight ?? 700,
        "letter-spacing": spec.tracking ?? 0,
      });
      return {
        node,
        update(scope) {
          const [x, y] = ctx.point(spec.at, scope);
          node.setAttribute("x", x);
          node.setAttribute("y", y);
          node.textContent = ctx.text(spec.text, scope);
        },
      };
    },
  },

  handle: {
    summary: "The grab point for a dragged parameter. Marks a figure as operable.",
    props: ["at", "r", "token", "label", "axis"],
    build(spec, ctx) {
      // A dot is not an affordance. A figure whose entire interaction is one
      // drag has to say so on the thing that moves: a ring the reader can see
      // they could take hold of, two chevrons pointing the way it travels, and
      // the word, small, beneath it. Putting that in a caption instead means
      // the reader meets a picture that looks finished and never touches it.
      const group = el("g", { class: "ad-handle-group" });
      const ring = el("circle", {
        r: spec.r ?? 13,
        fill: "none",
        stroke: ctx.token(spec.token ?? "accent.primary"),
        "stroke-width": 2,
        opacity: 0.9,
        class: "ad-handle",
      });
      const dot = el("circle", {
        r: 3.5,
        fill: ctx.token(spec.token ?? "accent.primary"),
      });
      const arrows = el("path", {
        fill: "none",
        stroke: ctx.token(spec.token ?? "accent.primary"),
        "stroke-width": 2,
        "stroke-linecap": "round",
        "stroke-linejoin": "round",
        opacity: 0.9,
      });
      group.appendChild(ring);
      group.appendChild(dot);
      group.appendChild(arrows);
      let text = null;
      if (spec.label) {
        text = el("text", {
          "text-anchor": "middle",
          fill: ctx.token("text.secondary"),
          "font-size": 12,
          "letter-spacing": 1.2,
        });
        text.textContent = String(spec.label).toUpperCase();
        group.appendChild(text);
      }
      return {
        node: group,
        update(scope) {
          const [cx, cy] = ctx.point(spec.at, scope);
          const r = spec.r ?? 13;
          ring.setAttribute("cx", cx);
          ring.setAttribute("cy", cy);
          dot.setAttribute("cx", cx);
          dot.setAttribute("cy", cy);
          const g = r + 9;
          arrows.setAttribute(
            "d",
            `M ${cx - g + 4} ${cy - 5} L ${cx - g - 1} ${cy} L ${cx - g + 4} ${cy + 5} ` +
              `M ${cx + g - 4} ${cy - 5} L ${cx + g + 1} ${cy} L ${cx + g - 4} ${cy + 5}`
          );
          if (text) {
            text.setAttribute("x", cx);
            text.setAttribute("y", cy + r + 26);
          }
        },
      };
    },
  },
};

export function buildMark(spec, ctx) {
  const mark = MARKS[spec.mark];
  if (!mark) {
    throw new Error(
      `unknown mark '${spec.mark}'; available: ${Object.keys(MARKS).sort().join(", ")}`
    );
  }
  return mark.build(spec, ctx);
}

export function markCatalogue() {
  return Object.entries(MARKS).map(([name, m]) => ({
    name,
    summary: m.summary,
    props: m.props,
  }));
}
