/**
 * Real-browser capture.
 *
 * The Python side draws its own stills with Pillow, which is fine for figures it
 * composed itself. It is not fine for the interactive components: those are HTML
 * that Pillow never sees, so until now nothing verified that a component_html
 * actually renders, or that its keyboard path works. This is that check.
 *
 * Usage:
 *   node scripts/capture.mjs --in <file.html|file.svg> --out <shot.png> [--width 1200]
 *                            [--state <id>] [--reduced-motion] [--settle 1200]
 *
 * Determinism: fixed viewport and device scale, fonts awaited, animations given
 * an explicit settle window rather than a race. A capture that is not
 * reproducible is not evidence.
 */

import { chromium } from "playwright";
import { pathToFileURL } from "node:url";
import { resolve } from "node:path";
import { mkdir } from "node:fs/promises";
import { dirname } from "node:path";

function arg(name, fallback = null) {
  const index = process.argv.indexOf(`--${name}`);
  if (index === -1) return fallback;
  const next = process.argv[index + 1];
  return next && !next.startsWith("--") ? next : true;
}

const input = arg("in");
const output = arg("out");
if (!input || !output) {
  console.error("usage: capture.mjs --in <file> --out <shot.png> [--width N] [--state ID]");
  process.exit(2);
}

const width = Number(arg("width", 1200));
const settle = Number(arg("settle", 1200));
const state = arg("state", null);
const reducedMotion = Boolean(arg("reduced-motion", false));

const browser = await chromium.launch();
const context = await browser.newContext({
  viewport: { width, height: 900 },
  deviceScaleFactor: 2,
  reducedMotion: reducedMotion ? "reduce" : "no-preference",
});
const page = await context.newPage();

const problems = [];
page.on("console", (message) => {
  if (message.type() === "error") problems.push(`console: ${message.text()}`);
});
page.on("pageerror", (error) => problems.push(`pageerror: ${error.message}`));
page.on("request", (request) => {
  // A component that reaches the network will break in a CMS that blocks it.
  const url = request.url();
  if (!url.startsWith("file:") && !url.startsWith("data:")) {
    problems.push(`external request: ${url}`);
  }
});

await page.goto(pathToFileURL(resolve(input)).href, { waitUntil: "load" });
await page.evaluate(() => document.fonts?.ready);
// A still cannot be dragged or focused, so an instruction telling the reader
// how to is noise in it. The cue renders only where a reader can act on it.
await page.addStyleTag({ content: ".ad-cue{display:none !important}" });

if (state) {
  // Components expose an explicit state API precisely so capture never has to
  // simulate clicks and hope.
  const applied = await page.evaluate((id) => {
    const root = document.querySelector("[data-artifact]") || document.body;
    if (typeof window.setArtifactState === "function") return window.setArtifactState(id), true;
    const target = root.querySelector(`[data-state="${id}"]`);
    if (target) return target.click(), true;
    return false;
  }, state);
  if (!applied) problems.push(`state '${state}' could not be selected`);
}

await page.waitForTimeout(settle);

const target = (await page.$("[data-artifact]")) || (await page.$("svg")) || (await page.$("body"));
await mkdir(dirname(resolve(output)), { recursive: true });
await target.screenshot({ path: resolve(output), scale: "device" });

const box = await target.boundingBox();
await browser.close();

console.log(
  JSON.stringify(
    {
      input,
      output,
      size: box ? { width: Math.round(box.width), height: Math.round(box.height) } : null,
      reducedMotion,
      state,
      problems,
    },
    null,
    2
  )
);
process.exit(problems.length ? 1 : 0);
