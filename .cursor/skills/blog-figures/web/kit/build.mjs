/**
 * Bundle the component kit into one self-contained IIFE.
 *
 * The output is inlined into every built component, so it must reach the network
 * for nothing: no CDN, no dynamic import, no source map URL. `capture.mjs` fails
 * a component that makes any request, which is the check that keeps this honest.
 *
 * Only the d3 modules the marks actually import are pulled in, not the d3
 * umbrella. That is the difference between roughly 30 kB and roughly 85 kB
 * gzipped, and the umbrella's extra surface buys a figure nothing.
 *
 * Usage:  node kit/build.mjs [--out <path>] [--check]
 *         --check verifies the bundle is current without writing, for `doctor`.
 */

import { build } from "esbuild";
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync, existsSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
// One bundle per runtime, so each page carries only what it runs. The header pulls in d3-force and a WebGL
// ground that a figure never needs, and a component page should not carry them.
const BUNDLES = {
  kit: { entry: resolve(HERE, "kit.js"), out: resolve(HERE, "dist", "kit.bundle.js") },
  header: {
    entry: resolve(HERE, "header", "header.js"),
    out: resolve(HERE, "dist", "header.bundle.js"),
  },
  // The host for module-backed canvas figures. Separate from `kit` because a
  // declarative component has no use for it and vice versa, and each page should
  // carry only the one it runs.
  canvas: {
    entry: resolve(HERE, "canvas-host.js"),
    out: resolve(HERE, "dist", "canvas.bundle.js"),
  },
  // Discrete choices: decision-surface and stage-flow.
  choice: {
    entry: resolve(HERE, "choice.js"),
    out: resolve(HERE, "dist", "choice.bundle.js"),
  },
};

const args = process.argv.slice(2);
const checkOnly = args.includes("--check");
const onlyIndex = args.indexOf("--only");
const only = onlyIndex >= 0 ? args[onlyIndex + 1] : null;

const report = [];
let failed = false;

for (const [name, { entry, out }] of Object.entries(BUNDLES)) {
  if (only && only !== name) continue;
  const result = await build({
    entryPoints: [entry],
    bundle: true,
    format: "iife",
    globalName: {header: "ArtifactHeader", canvas: "ArtifactCanvas", choice: "ArtifactChoice"}[name] || "ArtifactKit",
    target: ["es2020"],
    minify: true,
    legalComments: "none",
    sourcemap: false,
    write: false,
    logLevel: "silent",
  });
  const code = result.outputFiles[0].text;

  // A bundle that reaches the network defeats the whole delivery model, so this
  // is checked here rather than discovered later in a browser.
  const offenders = [...code.matchAll(/https?:\/\/[^\s"'`)]+/g)]
    .map((m) => m[0])
    .filter((url) => !url.startsWith("http://www.w3.org/"));
  if (offenders.length) {
    console.error(
      `${name}: bundle references external hosts, which will fail capture and break ` +
        `in a CMS:\n` +
        offenders.map((u) => `  ${u}`).join("\n") +
        `\n  Fix: inline the asset, or drop the dependency that pulls it in.`
    );
    process.exit(1);
  }

  const digest = createHash("sha256").update(code).digest("hex");

  if (checkOnly) {
    const current = existsSync(out) ? readFileSync(out, "utf8") : "";
    const stale = createHash("sha256").update(current).digest("hex") !== digest;
    if (stale) failed = true;
    report.push({ name, ok: !stale, bytes: code.length, sha256: digest, out });
    continue;
  }

  mkdirSync(dirname(out), { recursive: true });
  writeFileSync(out, code, "utf8");
  report.push({ name, ok: true, bytes: code.length, sha256: digest, out });
}

console.log(JSON.stringify({ ok: !failed, bundles: report }, null, 2));
process.exit(failed ? 1 : 0);
