/**
 * Observable Plot to standalone SVG, rendered headless with jsdom.
 *
 * This is the missing chart path. Until now a data plot could only enter the
 * skill as `status: external`, meaning somebody made it elsewhere and its colours
 * and type sizes were nobody's responsibility.
 *
 * Renders without a browser on purpose: a chart is static output, so paying for
 * a Chromium launch per figure is waste. Capture through Playwright stays for the
 * things that genuinely need a browser, which is the interactive components.
 *
 * Usage:
 *   node scripts/chart.mjs --spec chart.json --out chart.svg
 *
 * The spec is JSON, so the Python side can write it:
 *   {
 *     "width": 1200, "height": 520,
 *     "title": "...", "caption": "...",
 *     "x": {"label": "..."}, "y": {"label": "...", "grid": true},
 *     "marks": [
 *       {"type": "barY", "data": [{"k": "a", "v": 3}], "x": "k", "y": "v", "fill": "accent.primary"}
 *     ]
 *   }
 *
 * Brand tokens resolve here, so a chart cannot be off-palette by accident.
 */

import * as Plot from "@observablehq/plot";
import { JSDOM } from "jsdom";
import { readFile, writeFile, mkdir } from "node:fs/promises";
import { resolve, dirname } from "node:path";

function arg(name, fallback = null) {
  const index = process.argv.indexOf(`--${name}`);
  if (index === -1) return fallback;
  return process.argv[index + 1] ?? fallback;
}

const specPath = arg("spec");
const outPath = arg("out");
const brandPath = arg("brand", resolve(import.meta.dirname, "../../brands/vector.json"));
if (!specPath || !outPath) {
  console.error("usage: chart.mjs --spec <chart.json> --out <chart.svg> [--brand <brand.json>]");
  process.exit(2);
}

const spec = JSON.parse(await readFile(resolve(specPath), "utf8"));
const brand = JSON.parse(await readFile(resolve(brandPath), "utf8"));

/** Semantic token in, hex out. Raw hex passes through so one-off ramps stay possible. */
function colour(value) {
  if (typeof value !== "string") return value;
  if (value.startsWith("#")) return value;
  return brand.tokens?.[value] ?? brand.palette?.[value] ?? value;
}

const dom = new JSDOM("<!doctype html><html><body></body></html>");
globalThis.window = dom.window;
globalThis.document = dom.window.document;
// Node 24 defines `navigator` as a getter-only global, so it is defined rather
// than assigned. Plot only reads it for feature detection.
if (!Object.getOwnPropertyDescriptor(globalThis, "navigator")?.set) {
  Object.defineProperty(globalThis, "navigator", {
    value: dom.window.navigator,
    configurable: true,
  });
}

const MARK_TYPES = new Set([
  "barY", "barX", "line", "lineY", "dot", "areaY", "ruleY", "ruleX", "text", "tickY", "tickX",
]);

const marks = (spec.marks ?? []).map((mark) => {
  if (!MARK_TYPES.has(mark.type)) {
    throw new Error(`unknown mark type '${mark.type}'; known: ${[...MARK_TYPES].join(", ")}`);
  }
  const { type, data, ...options } = mark;
  for (const key of ["fill", "stroke"]) {
    if (options[key]) options[key] = colour(options[key]);
  }
  return Plot[type](data ?? [], options);
});

const figure = Plot.plot({
  width: spec.width ?? 1200,
  height: spec.height ?? 520,
  marginLeft: spec.marginLeft ?? 80,
  marginBottom: spec.marginBottom ?? 60,
  style: {
    background: colour("surface.page"),
    color: colour("text.primary"),
    fontFamily: brand.fonts?.docx ?? "Open Sans, sans-serif",
    // Figure text is measured against the same floor the Python side enforces.
    fontSize: String(spec.fontSize ?? 16),
  },
  x: spec.x ?? {},
  y: spec.y ?? {},
  color: spec.color ?? {},
  marks,
  document: dom.window.document,
});

const svg = figure.tagName === "svg" ? figure : figure.querySelector("svg");
svg.setAttribute("xmlns", "http://www.w3.org/2000/svg");
if (spec.title) {
  const title = dom.window.document.createElementNS("http://www.w3.org/2000/svg", "title");
  title.textContent = spec.title;
  svg.insertBefore(title, svg.firstChild);
}

const markup = figure.outerHTML;
if (/https?:\/\//.test(markup.replace(/http:\/\/www\.w3\.org/g, ""))) {
  console.error("refusing to write: chart references an external URL");
  process.exit(1);
}

await mkdir(dirname(resolve(outPath)), { recursive: true });
await writeFile(resolve(outPath), markup, "utf8");

const smallest = [...markup.matchAll(/font-size:\s*([\d.]+)/g)].map((m) => Number(m[1]));
console.log(
  JSON.stringify(
    {
      output: outPath,
      marks: marks.length,
      smallestFontPx: smallest.length ? Math.min(...smallest) : null,
    },
    null,
    2
  )
);
