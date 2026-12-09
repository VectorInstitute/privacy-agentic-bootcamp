/**
 * Run axe against a built component and report what it finds.
 *
 * Two things this catches that nothing else does: contrast failures in the
 * component's own chrome, and controls that carry no accessible name. Both are
 * invisible in a screenshot and both are the kind of defect that ships.
 *
 * Also checks keyboard reachability directly, because axe cannot: it walks the
 * tab order and reports whether every declared control was reached. A figure
 * whose slider is unreachable by keyboard passes every static check.
 *
 * Usage: node scripts/a11y.mjs --in <component.html>
 * Emits JSON: {ok, violations: [...], focusables: n, reachedControls: n, problems}
 */

import { chromium } from "playwright";
import AxeBuilder from "@axe-core/playwright";
import { resolve } from "node:path";

const args = process.argv.slice(2);
const flag = (n, d = null) => {
  const i = args.indexOf(`--${n}`);
  return i >= 0 ? args[i + 1] : d;
};

const input = flag("in");
if (!input) {
  console.error("usage: a11y.mjs --in <component.html>");
  process.exit(64);
}

const problems = [];
let violations = [];
let focusables = 0;
let reachedControls = 0;
let declaredControls = 0;

const browser = await chromium.launch({ args: ["--use-angle=swiftshader", "--enable-unsafe-swiftshader"] });
// AxeBuilder requires a page from an explicit context, not browser.newPage().
const context = await browser.newContext({ viewport: { width: 1200, height: 900 } });
const page = await context.newPage();
page.on("pageerror", (e) => problems.push(`page error: ${e.message}`));

try {
  await page.goto(`file://${resolve(input)}`, { waitUntil: "load" });
  await page.evaluate(() => document.fonts && document.fonts.ready);
  await page.waitForTimeout(300);

  // No rules are disabled. Contrast over a generative ground is measured on
  // captured pixels instead of here, but that is a separate check rather than a
  // suppression: axe still gets to judge the component's own chrome.
  const results = await new AxeBuilder({ page }).analyze();

  violations = results.violations.map((v) => ({
    id: v.id,
    impact: v.impact,
    help: v.help,
    nodes: v.nodes.slice(0, 3).map((n) => n.html.slice(0, 160)),
  }));

  // Keyboard reachability: tab through and count what receives focus, against
  // what the component declared. axe cannot see this.
  // Both reads pierce open shadow roots: the choice runtime renders into one,
  // and `document.querySelectorAll` would count none of its cells.
  const counts = await page.evaluate(() => {
    const deepAll = (root, selector, out = []) => {
      for (const el of root.querySelectorAll("*")) {
        if (el.matches(selector)) out.push(el);
        if (el.shadowRoot) deepAll(el.shadowRoot, selector, out);
      }
      return out;
    };
    const selector =
      'a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])';
    const focusable = deepAll(document, selector).filter((el) => !el.hasAttribute("disabled"));
    const controls = deepAll(
      document, '.ad-control input, .ad-stage[tabindex], .opts button, [aria-pressed]'
    );
    return { focusable: focusable.length, controls: controls.length };
  });
  focusables = counts.focusable;
  declaredControls = counts.controls;

  const reached = new Set();
  for (let i = 0; i < focusables + 2; i++) {
    await page.keyboard.press("Tab");
    const id = await page.evaluate(() => {
      let el = document.activeElement;
      while (el && el.shadowRoot && el.shadowRoot.activeElement) el = el.shadowRoot.activeElement;
      if (!el || el === document.body) return null;
      return el.id || el.dataset.stateId || el.className || el.tagName;
    });
    if (id) reached.add(id);
  }
  reachedControls = reached.size;

  if (declaredControls > 0 && reachedControls === 0) {
    problems.push(
      `the component declares ${declaredControls} control(s) but tabbing reached none, ` +
        `so a keyboard reader cannot operate it. ` +
        `Fix: give the stage tabindex="0", or render the controls as real inputs.`
    );
  }
} catch (error) {
  problems.push(error.message.split("\n")[0]);
} finally {
  await browser.close();
}

const serious = violations.filter((v) => v.impact === "critical" || v.impact === "serious");
console.log(
  JSON.stringify(
    { ok: problems.length === 0 && serious.length === 0, violations, focusables,
      reachedControls, declaredControls, problems },
    null,
    2
  )
);
process.exit(problems.length || serious.length ? 1 : 0);
