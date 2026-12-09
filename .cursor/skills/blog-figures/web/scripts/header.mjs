/**
 * Capture the header's named frames at the requested size.
 *
 * The opening frame is the poster and the first frame the live header draws, so
 * it has to be reproducible: the header seeds its PRNG and renders a named frame
 * rather than whatever the clock says, and this script asks for it by name.
 *
 * When the banner carries a headline, the script also reports its bounding box
 * and a text-free frame, so the Python side can measure contrast against the
 * pixels that were drawn.
 *
 * Usage:
 *   node scripts/header.mjs --in <header.html> --outdir <dir>
 *                           [--width 2000] [--height 857]
 * Emits JSON: {ok, frames: [{name, file}], headline: {x,y,w,h}, problems}
 */

import { chromium } from "playwright";
import { mkdirSync } from "node:fs";
import { resolve, join } from "node:path";

const args = process.argv.slice(2);
const flag = (n, d = null) => {
  const i = args.indexOf(`--${n}`);
  return i >= 0 ? args[i + 1] : d;
};

const input = flag("in");
const outdir = flag("outdir");
if (!input || !outdir) {
  console.error("usage: header.mjs --in <header.html> --outdir <dir>");
  process.exit(64);
}
const width = Number(flag("width", "2000"));
const height = Number(flag("height", "857"));
mkdirSync(outdir, { recursive: true });

const problems = [];
const frames = [];
let headline = null;
let fieldReport = null;

const browser = await chromium.launch({
  // The backend choice here is load-bearing. --use-gl=swiftshader brings the GL
  // context up but renders nothing roughly two launches in three in this
  // container, which produced a blank grey banner that still looked like a
  // successful build. Measured over three launches each: --use-angle=swiftshader
  // 3/3, default 3/3, --use-gl=swiftshader 1/3.
  args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"],
});

const page = await browser.newPage({
  viewport: { width, height },
  deviceScaleFactor: 1,
});
page.on("console", (m) => {
  if (m.type() === "error") problems.push(`console error: ${m.text()}`);
});
page.on("pageerror", (e) => problems.push(`page error: ${e.message}`));
page.on("request", (r) => {
  const url = r.url();
  if (!url.startsWith("file:") && !url.startsWith("data:")) {
    problems.push(`external request: ${url}`);
  }
});

try {
  await page.goto(`file://${resolve(input)}`, { waitUntil: "load" });
  await page.evaluate(() => document.fonts && document.fonts.ready);
  await page.waitForFunction(() => typeof window.setArtifactState === "function", {
    timeout: 10000,
  });
  // The header fills the viewport so the poster is exactly the requested size
  // rather than a crop of a taller page.
  await page.addStyleTag({
    content: `.hdr{min-height:${height}px !important;height:${height}px !important;}`,
  });

  // Live headers render the ground at reduced backing resolution to hold
  // 60fps; a capture must not. Pinning the opening frame switches the ground
  // to full quality before the size check below, which expects full backing.
  await page.evaluate(() => window.setArtifactState("frame:opening"));

  // The ground's grain is a function of the drawing-buffer size, which is set by
  // an async ResizeObserver. Capturing before it settles produces a different
  // image on every build even with a seeded PRNG, so wait for the size to hold
  // steady across two frames.
  await page.waitForFunction(
    () => {
      const canvases = [...document.querySelectorAll("[data-ground], [data-field]")];
      if (!canvases.length) return false;
      // Both layers matter. The ground's grain is a function of its drawing-buffer
      // size, and the field scales its layout from its CSS box, so either one
      // resizing after a draw changes the image.
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      const ready = canvases.every(
        (c) =>
          c.width > 0 &&
          Math.abs(c.width - c.offsetWidth * dpr) <= 1 &&
          Math.abs(c.height - c.offsetHeight * dpr) <= 1
      );
      if (!ready) return false;
      const key = canvases.map((c) => `${c.width}x${c.height}`).join("|");
      const settled = window.__adLastSize === key;
      window.__adLastSize = key;
      return settled;
    },
    { timeout: 10000, polling: "raf" }
  );

  // WebGL under SwiftShader fails to come up perhaps one launch in four in this
  // container. When it does, the ground silently degrades to a flat CSS gradient
  // and the header ships as a blank grey banner that looks like a successful
  // build. Reload once, then fail loudly rather than produce that.
  let groundOk = await page.evaluate(() => window.artifactGroundOk && window.artifactGroundOk());
  if (!groundOk) {
    await page.reload({ waitUntil: "load" });
    await page.waitForFunction(() => typeof window.artifactGroundOk === "function", {
      timeout: 10000,
    });
    groundOk = await page.evaluate(() => window.artifactGroundOk());
  }
  if (!groundOk) {
    problems.push(
      "the WebGL ground did not initialise, so the header would ship as a flat " +
        "gradient with no shader and no field. " +
        "Fix: re-run the build; if it keeps failing, check that Chromium can reach " +
        "a GL backend (scripts/header.mjs launches with --use-angle=swiftshader)."
    );
    throw new Error("webgl ground unavailable");
  }

  const target = await page.$("[data-header]");
  fieldReport = await page.evaluate(() =>
    window.artifactFieldReport ? window.artifactFieldReport() : null
  );
  const declared = await page.evaluate(() => window.artifactSamples());

  for (const frame of declared) {
    const ok = await page.evaluate((id) => window.setArtifactState(id), frame.id);
    if (!ok) {
      problems.push(`setArtifactState('${frame.id}') returned false`);
      continue;
    }
    // Two rafs: one to run the draw, one to be sure it has been composited.
    await page.evaluate(
      () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))
    );
    const file = join(outdir, `${frame.label}.png`);
    await target.screenshot({ path: file });
    frames.push({ name: frame.label, id: frame.id, file });
  }

  // Contrast has to be measured against the ground *behind* the headline, so a
  // text-free frame is captured at the same opening moment. Measuring the
  // headline's own box with the text present just finds the white glyphs and
  // reports 1:1, which says nothing about legibility.
  await page.evaluate(() => window.setArtifactState("frame:opening"));
  await page.evaluate(
    () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))
  );
  headline = await page.evaluate(() => {
    const el = document.querySelector(".hdr__title");
    if (!el) return null;
    const b = el.getBoundingClientRect();
    return { x: Math.round(b.x), y: Math.round(b.y), w: Math.round(b.width), h: Math.round(b.height) };
  });
  if (headline) {
    await page.evaluate(() => {
      const inner = document.querySelector("[data-inner]");
      if (inner) inner.style.visibility = "hidden";
    });
    await page.evaluate(
      () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)))
    );
    const groundFile = join(outdir, "opening-untitled.png");
    await target.screenshot({ path: groundFile });
    frames.push({ name: "opening-untitled", id: "frame:opening", file: groundFile });
  }
} catch (error) {
  problems.push(error.message.split("\n")[0]);
} finally {
  await browser.close();
}

console.log(
  JSON.stringify({ ok: problems.length === 0, frames, headline, field: fieldReport, problems }, null, 2)
);
process.exit(problems.length ? 1 : 0);
