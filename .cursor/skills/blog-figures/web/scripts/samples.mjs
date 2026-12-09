/**
 * Drive a built component through its declared sample points, capturing a PNG and
 * the readout at each.
 *
 * This is what makes the reduction honest. The still and the small multiples are
 * screenshots of the component itself, so they cannot drift from it. The previous
 * arrangement rendered frames from the same spec the component was built from,
 * which meant two renderers of one description that were free to disagree, and
 * a contact sheet whose job was to catch that by eye.
 *
 * One browser launch covers every sample: launching per sample cost about a
 * second each and bought nothing.
 *
 * Usage:
 *   node scripts/samples.mjs --in <component.html> --outdir <dir> [--width 1200]
 *                            [--reduced-motion] [--settle 300]
 * Emits JSON on stdout: {ok, samples: [{id, label, file, readout, summary}], problems}
 */

import { chromium } from "playwright";
import { mkdirSync } from "node:fs";
import { resolve, join } from "node:path";

const args = process.argv.slice(2);
const flag = (name, fallback = null) => {
  const i = args.indexOf(`--${name}`);
  return i >= 0 ? args[i + 1] : fallback;
};
const has = (name) => args.includes(`--${name}`);

const input = flag("in");
const outdir = flag("outdir");
if (!input || !outdir) {
  console.error("usage: samples.mjs --in <component.html> --outdir <dir>");
  process.exit(64);
}

const width = Number(flag("width", "1200"));
const settle = Number(flag("settle", "300"));
mkdirSync(outdir, { recursive: true });

const problems = [];
const browser = await chromium.launch();
const page = await browser.newPage({
  viewport: { width, height: 900 },
  deviceScaleFactor: 2,
  reducedMotion: has("reduced-motion") ? "reduce" : "no-preference",
});

page.on("console", (m) => {
  if (m.type() === "error") problems.push(`console error: ${m.text()}`);
});
page.on("pageerror", (e) => problems.push(`page error: ${e.message}`));
// A component that reaches the network breaks in a CMS that blocks it, and
// breaks the self-contained guarantee. Treated as a hard failure, matching
// capture.mjs.
page.on("request", (request) => {
  const url = request.url();
  if (!url.startsWith("file:") && !url.startsWith("data:")) {
    problems.push(`external request: ${url}`);
  }
});

const samples = [];
try {
  await page.goto(`file://${resolve(input)}`, { waitUntil: "load" });
  // A still cannot be dragged or focused, so the instruction that says how to
  // is noise in it. The cue renders only where a reader can act on it.
  await page.addStyleTag({ content: ".ad-cue{display:none !important}" });
  await page.evaluate(() => document.fonts && document.fonts.ready);
  await page.waitForFunction(() => typeof window.artifactSamples === "function", {
    timeout: 10000,
  });

  const declared = await page.evaluate(() => window.artifactSamples());
  if (!declared.length) problems.push("component declares no reduction samples");

  const target =
    (await page.$("[data-artifact-reduce]")) ??
    (await page.$("[data-artifact]")) ??
    (await page.$("body"));

  for (const [index, sample] of declared.entries()) {
    const applied = await page.evaluate((id) => window.setArtifactState(id), sample.id);
    if (!applied) {
      problems.push(`setArtifactState('${sample.id}') returned false`);
      continue;
    }
    await page.waitForTimeout(settle);
    const file = join(outdir, `sample-${String(index).padStart(2, "0")}.png`);
    await target.screenshot({ path: file });
    const [readout, summary] = await page.evaluate(() => [
      window.artifactReadout(),
      window.artifactSummary(),
    ]);
    samples.push({ ...sample, file, readout, summary });
  }

  // A reduction where panels read the same is a still shown several times. Both
  // shapes of that are caught: every panel identical (the model ignores its
  // parameters), and any two panels identical (the samples are bunched inside one
  // band, so a panel is spent saying nothing new).
  const summaries = new Set(samples.map((s) => s.summary));
  if (samples.length > 1 && summaries.size === 1) {
    problems.push(
      `all ${samples.length} samples produce the same readout ("${samples[0].summary}"), ` +
        `so the small multiples would be one panel repeated. ` +
        `Fix: spread the samples further across the parameter range, or check that the ` +
        `model actually depends on the parameter the samples vary.`
    );
  } else {
    const seen = new Map();
    for (const [index, sample] of samples.entries()) {
      if (seen.has(sample.summary)) {
        problems.push(
          `samples ${seen.get(sample.summary)} ('${samples[seen.get(sample.summary)].label}') ` +
            `and ${index} ('${sample.label}') both read "${sample.summary}", so one panel of ` +
            `the small multiples adds nothing. ` +
            `Fix: move one sample further along the parameter range, drop it, or widen the ` +
            `readout bands so the two positions land in different ones.`
        );
      } else {
        seen.set(sample.summary, index);
      }
    }
  }
} catch (error) {
  problems.push(error.message.split("\n")[0]);
} finally {
  await browser.close();
}

console.log(JSON.stringify({ ok: problems.length === 0, samples, problems }, null, 2));
process.exit(problems.length ? 1 : 0);
