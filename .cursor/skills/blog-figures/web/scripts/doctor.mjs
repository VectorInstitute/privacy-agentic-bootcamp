/**
 * Environment check for the browser layer. Prints one JSON object; the Python
 * `doctor` merges it into its own report so there is a single place to look.
 */
import { chromium } from "playwright";

const report = { node: process.version, ok: true, checks: [] };
function check(name, ok, detail) {
  report.checks.push({ name, ok, detail });
  if (!ok) report.ok = false;
}

try {
  const { version } = await import("playwright/package.json", { with: { type: "json" } })
    .then((m) => m.default)
    .catch(() => ({ version: "unknown" }));
  check("playwright", true, version);
} catch (error) {
  check("playwright", false, error.message);
}

try {
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.setContent("<svg xmlns='http://www.w3.org/2000/svg'><circle r='4'/></svg>");
  await page.screenshot();
  const fonts = await page.evaluate(() =>
    document.fonts ? Array.from(document.fonts).length : -1
  );
  await browser.close();
  check("chromium launch and capture", true, `document.fonts entries: ${fonts}`);
} catch (error) {
  check("chromium launch and capture", false, `${error.message.split("\n")[0]} (npx playwright install chromium)`);
}

try {
  await import("@observablehq/plot");
  await import("jsdom");
  check("observable plot + jsdom", true, "chart rendering available");
} catch (error) {
  check("observable plot + jsdom", false, error.message);
}

// esbuild is checked by actually building, not by importing. Its platform binary
// arrives through a postinstall script, and npm can block postinstall scripts
// while leaving the package importable, so a successful `import` proves nothing.
try {
  const esbuild = await import("esbuild");
  esbuild.buildSync({
    stdin: { contents: "export const ok = 1;" },
    write: false,
    bundle: true,
    format: "iife",
  });
  check("esbuild", true, `${esbuild.version} (bundles the component kit)`);
} catch (error) {
  check(
    "esbuild",
    false,
    `${error.message.split("\n")[0]} — run: cd web && npm install && npm rebuild esbuild`
  );
}

try {
  const axe = await import("@axe-core/playwright");
  check("axe-core", typeof axe.default === "function", "accessibility checks available");
} catch (error) {
  check("axe-core", false, `${error.message.split("\n")[0]} — run: cd web && npm install`);
}

console.log(JSON.stringify(report, null, 2));
process.exit(report.ok ? 0 : 1);
