/**
 * Bundle one project-local figure module into an inlinable IIFE.
 *
 * A project supplies `<project>/components/<name>.js` and refers to it as
 * `render: {module: <name>}`. It may import from the kit as `@kit/pointer.js`,
 * which is the point: a project figure gets the same pointer feel as the header
 * without copying it, and without encoding where the skill is installed.
 *
 * The bundle registers itself as `window.__artifactModules[<name>]`, which is
 * what `canvas-host.js` looks up. Same network rule as every other bundle: a
 * reference to any host fails the build here rather than in a browser later.
 *
 * Usage: node kit/build-module.mjs --in <module.js> --name <name> --out <file>
 * Emits JSON: {ok, name, bytes, sha256, out}
 */

import { build } from "esbuild";
import { createHash } from "node:crypto";
import { writeFileSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const KIT = dirname(fileURLToPath(import.meta.url));

const args = process.argv.slice(2);
const flag = (n) => {
  const i = args.indexOf(`--${n}`);
  return i >= 0 ? args[i + 1] : null;
};

const input = flag("in");
const name = flag("name");
const out = flag("out");
if (!input || !name || !out) {
  console.error("usage: build-module.mjs --in <module.js> --name <name> --out <file>");
  process.exit(64);
}

const global = "__artifactModule_" + name.replace(/[^A-Za-z0-9_]/g, "_");

let code;
try {
  const result = await build({
    entryPoints: [resolve(input)],
    bundle: true,
    // A project module lives outside the skill, so it cannot reach the kit by a
    // relative path. `@kit/` is the stable name for it, which also means a
    // project file never encodes where the skill happens to be installed.
    alias: { "@kit": KIT },
    format: "iife",
    globalName: global,
    target: ["es2020"],
    minify: true,
    legalComments: "none",
    sourcemap: false,
    write: false,
    logLevel: "silent",
  });
  code = result.outputFiles[0].text;
} catch (error) {
  console.log(JSON.stringify({ ok: false, name, error: error.message }));
  process.exit(1);
}

const offenders = [...code.matchAll(/https?:\/\/[^\s"'`)]+/g)]
  .map((m) => m[0])
  .filter((u) => !u.startsWith("http://www.w3.org/"));
if (offenders.length) {
  console.log(
    JSON.stringify({
      ok: false,
      name,
      error:
        `the module references ${offenders.length} external host(s): ` +
        `${[...new Set(offenders)].slice(0, 3).join(", ")}. ` +
        `A figure that fetches breaks in any CMS that blocks it. ` +
        `Fix: inline the dependency, or import it from the kit.`,
    })
  );
  process.exit(1);
}

// The module must export `create`. Checked here so the failure names the file
// rather than surfacing as "factory is not a function" inside a browser.
if (!/\bcreate\b/.test(code)) {
  console.log(
    JSON.stringify({
      ok: false,
      name,
      error: `${input} exports no \`create\`. Fix: export function create(host, ctx).`,
    })
  );
  process.exit(1);
}

const wrapped =
  `${code}\n` +
  `window.__artifactModules=window.__artifactModules||{};` +
  `window.__artifactModules[${JSON.stringify(name)}]=${global}.create;\n`;

mkdirSync(dirname(resolve(out)), { recursive: true });
writeFileSync(resolve(out), wrapped, "utf8");
console.log(
  JSON.stringify({
    ok: true,
    name,
    bytes: wrapped.length,
    sha256: createHash("sha256").update(wrapped).digest("hex"),
    out: resolve(out),
  })
);
