/**
 * The choice runtime: the reader picks one of a closed set of options and a
 * panel explains it. Used by `decision-surface` (options on a two-axis grid) and
 * `stage-flow` (options in order).
 *
 * The kit's `mount` is for continuous parameters; this is its discrete
 * counterpart. Both publish the same capture contract, so the still pipeline,
 * the QA pass, and an embedding page treat them identically.
 *
 * The view is a custom element with an open shadow root, so a host stylesheet
 * cannot restyle it.
 */

import { publishHeight } from "./embed.js";

function css(t) {
  return `
    :host { display: block; container-type: inline-size; padding: 1.1rem;
      border-radius: 14px; overflow: hidden;
      font-family: "Open Sans", Lato, "Noto Sans", Helvetica, Arial, sans-serif;
      color: ${t.text};
      /* Flat, for the same reason the stills are: a corner-to-corner gradient
         re-colours identical elements by position and collides with the very
         accents the figure encodes with. */
      background-image: ${t.lattice === "none" ? "none" : `url("${t.lattice}")`};
      background-color: ${t.page}; }
    * { box-sizing: border-box; }
    .grid { display: grid; gap: .45rem; }
    .rowlabel { font-size: .72rem; font-weight: 700; letter-spacing: .06em;
      text-transform: uppercase; color: ${t.muted}; align-self: center; }
    .collabel { font-size: .72rem; font-weight: 700; letter-spacing: .06em;
      text-transform: uppercase; color: ${t.muted}; padding-left: .8rem; }
    /* Flat tiles, not bordered boxes. The selection carries the colour; the
       resting state is a quiet surface one step off the ground. */
    button.cell { text-align: left; font: inherit; cursor: pointer;
      border: 1px solid transparent; border-radius: 10px; padding: .65rem .8rem;
      background: ${t.mutedBg}; color: ${t.text}; min-height: 3.8rem; }
    button.cell:hover { border-color: ${t.accent}; }
    button.cell[aria-pressed="true"] { background: ${t.selectedBg}; color: ${t.selectedText};
      border-color: ${t.selectedBg}; }
    button.cell:focus-visible { outline: 3px solid ${t.focus}; outline-offset: 2px; }
    .cell .headline { font-weight: 700; font-size: .92rem; }
    .cell .sub { font-size: .78rem; color: ${t.muted}; margin-top: .25rem; }
    .cell .axis { display: none; font-size: .72rem; font-weight: 700;
      letter-spacing: .04em; text-transform: uppercase; color: ${t.muted}; }
    /* Same colour as the headline. At 12.5px this is small text and needs
       4.5:1; hierarchy comes from size and weight, never from fading. */
    button.cell[aria-pressed="true"] .sub,
    button.cell[aria-pressed="true"] .axis { color: ${t.selectedText}; }
    .stages { display: flex; flex-wrap: wrap; gap: .5rem; }
    .stages button.cell { flex: 1 1 12rem; }
    .panel { margin-top: .8rem; background: ${t.mutedBg};
      border-radius: 10px; padding: 1rem 1.1rem; }
    .panel h2 { margin: 0 0 .4rem; font-size: .95rem; color: ${t.accent2Text}; }
    .panel p { margin: 0 0 .5rem; font-size: .95rem; line-height: 1.5; }
    .panel .evidence { font-size: .82rem; color: ${t.muted}; margin: 0; }
    footer { margin-top: .9rem; font-size: .78rem; color: ${t.muted}; }
    @container (max-width: 640px) { .grid { grid-template-columns: 1fr !important; }
      .rowlabel, .collabel { display: none; } .cell .axis { display: block; } }
    @media (prefers-reduced-motion: reduce) { * { transition: none !important;
      animation: none !important; } }
  `;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

export function mountChoice(host, data, tokens) {
  const shadow = host.attachShadow({ mode: "open" });
  const style = document.createElement("style");
  style.textContent = css(tokens);

  const root = el("div", "artifact");
  const buttons = [];
  let current = null;

  const cell = (option) => {
    const button = el("button", "cell");
    button.type = "button";
    button.dataset.stateId = option.id;
    button.setAttribute("aria-pressed", "false");
    if (option.axis) button.append(el("span", "axis", option.axis), el("br"));
    button.append(el("span", "headline", option.headline));
    if (option.sub) button.append(el("br"), el("span", "sub", option.sub));
    button.addEventListener("click", () => select(option.id));
    button.addEventListener("keydown", (event) => onKey(event, option.id));
    buttons.push(button);
    return button;
  };
  const spacer = () => {
    const node = el("div");
    node.setAttribute("aria-hidden", "true");
    return node;
  };

  if (data.layout === "grid") {
    const grid = el("div", "grid");
    grid.style.gridTemplateColumns =
      `minmax(0,7rem) repeat(${data.columns.length}, minmax(0,1fr))`;
    grid.append(spacer());
    for (const column of data.columns) grid.append(el("div", "collabel", column));
    for (const row of data.rows) {
      grid.append(el("div", "rowlabel", row));
      for (const column of data.columns) {
        const option = data.options.find((o) => o.row === row && o.column === column);
        grid.append(option ? cell(option) : spacer());
      }
    }
    root.append(grid);
  } else {
    const stages = el("div", "stages");
    for (const option of data.options) stages.append(cell(option));
    root.append(stages);
  }

  const panel = el("div", "panel");
  panel.setAttribute("role", "region");
  panel.setAttribute("aria-live", "polite");
  root.append(panel, el("footer", "", data.evidenceLabel));
  shadow.append(style, root);

  function onKey(event, id) {
    const forward = event.key === "ArrowRight" || event.key === "ArrowDown";
    const back = event.key === "ArrowLeft" || event.key === "ArrowUp";
    if (!forward && !back) return;
    event.preventDefault();
    const ids = data.options.map((o) => o.id);
    select(ids[(ids.indexOf(id) + (forward ? 1 : -1) + ids.length) % ids.length]);
  }

  function select(id, { focus = true } = {}) {
    const option = data.options.find((o) => o.id === id) || data.options[0];
    current = option.id;
    for (const button of buttons) {
      const active = button.dataset.stateId === option.id;
      button.setAttribute("aria-pressed", active ? "true" : "false");
      if (active && focus) button.focus();
    }
    panel.replaceChildren(el("h2", "", option.label), el("p", "", option.body));
    if (option.evidence) panel.append(el("p", "evidence", option.evidence));
    return true;
  }

  select(data.defaultState || data.options[0].id, { focus: false });

  // The capture contract `kit.js` publishes, so `capture.mjs` and `samples.mjs`
  // can drive this runtime without knowing which one built the page.
  const api = {
    setArtifactState: (id) => (data.options.some((o) => o.id === id) ? select(id, { focus: false }) : false),
    resumeArtifact: () => {},
    artifactSamples: () => data.options.map((o) => ({ id: o.id, label: o.label })),
    artifactReadout: () => {
      const option = data.options.find((o) => o.id === current);
      return option ? { selected: option.label } : {};
    },
    // Describes the current state, as the kit's does; the whole-figure text
    // alternative travels separately as `data.summary`.
    artifactSummary: () => {
      const option = data.options.find((o) => o.id === current);
      return option ? `${option.label}. ${option.body}` : data.summary;
    },
  };
  Object.assign(window, api);
  host.dispatchEvent(new CustomEvent("artifact-ready", { bubbles: true }));
  publishHeight();
  return api;
}

if (typeof document !== "undefined") {
  const boot = () => {
    const host = document.querySelector("[data-artifact-choice]");
    const data = document.getElementById("artifact-data");
    const tokens = document.getElementById("artifact-tokens");
    if (host && data && tokens) {
      mountChoice(host, JSON.parse(data.textContent), JSON.parse(tokens.textContent));
    }
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();
}
