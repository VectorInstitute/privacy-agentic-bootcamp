/**
 * Overlays: quiet marks drawn on the field canvas, under the living cells.
 *
 * An overlay is a ground mark, never a label: nothing here draws text. Each is
 * `draw(ctx, config, env)`, where `env` holds the canvas size, the time, the
 * targets in pixels, and (on the lattice) the live grid.
 */

import { colonies } from "./life.js";

const white = (alpha) => `rgba(255,255,255,${alpha})`;

export const OVERLAYS = {
  lens: {
    summary: "Fills the intersection of two targets at a low alpha.",
    keys: "of: [i, j], opacity",
    draw(ctx, config, env) {
      const [i, j] = config.of ?? [0, 1];
      const a = env.targets[i], b = env.targets[j];
      const opacity = config.opacity ?? 0.05;
      if (!a || !b || opacity <= 0) return;
      ctx.save();
      ctx.beginPath(); ctx.arc(a.x, a.y, a.r, 0, Math.PI * 2); ctx.clip();
      ctx.beginPath(); ctx.arc(b.x, b.y, b.r, 0, Math.PI * 2);
      ctx.fillStyle = white(opacity);
      ctx.fill();
      ctx.restore();
    },
  },
  axis: {
    summary:
      "A horizontal rule with evenly spaced ticks, and an optional marker that follows a target's x.",
    keys: "at (y), from, to, ticks, opacity, track (target index), marker",
    draw(ctx, config, env) {
      const y = (config.at ?? 0.78) * env.h;
      const x0 = (config.from ?? 0.3) * env.w, x1 = (config.to ?? 0.92) * env.w;
      const opacity = config.opacity ?? 0.22;
      ctx.lineWidth = 1;
      ctx.strokeStyle = white(opacity);
      ctx.beginPath(); ctx.moveTo(x0, y); ctx.lineTo(x1, y); ctx.stroke();
      const count = Math.max(2, config.ticks ?? 4);
      ctx.strokeStyle = white(opacity * 1.7);
      for (let i = 0; i < count; i++) {
        const x = x0 + ((x1 - x0) * i) / (count - 1);
        ctx.beginPath(); ctx.moveTo(x, y - 5); ctx.lineTo(x, y + 5); ctx.stroke();
      }
      const tracked = config.track === undefined ? null : env.targets[config.track];
      if (tracked && tracked.x >= x0 && tracked.x <= x1) {
        ctx.fillStyle = white(config.marker ?? 0.85);
        ctx.beginPath(); ctx.arc(tracked.x, y, 3.5, 0, Math.PI * 2); ctx.fill();
      }
    },
  },
  links: {
    summary:
      "Treats each colony of live cells as a node and links it to its nearest neighbours. " +
      "Lattice only; the graph rewires as the rule runs.",
    keys: "within (cells), degree, opacity, width, minSize",
    lattice: true,
    draw(ctx, config, env) {
      if (!env.live) return;
      const { live, cols, rows, w, h } = env;
      const sx = w / cols, sy = h / rows;
      const nodes = colonies(live, cols, rows, { minSize: config.minSize ?? 3 });
      const within = config.within ?? 12;
      const degree = config.degree ?? 3;
      const base = config.opacity ?? 0.24;
      ctx.lineWidth = config.width ?? 1;
      for (const a of nodes) {
        // Nearest few only: linking everything in range is a hairball at the
        // densities Life spends most of its time at.
        const near = nodes
          .filter((b) => b !== a)
          .map((b) => ({ b, d: Math.hypot(a.x - b.x, a.y - b.y) }))
          .filter((e) => e.d <= within)
          .sort((p, q) => p.d - q.d)
          .slice(0, degree);
        for (const { b, d } of near) {
          const fade = Math.sqrt(Math.max(0, 1 - d / within));
          ctx.strokeStyle = `rgba(255,255,255,${(base * fade).toFixed(3)})`;
          ctx.beginPath();
          ctx.moveTo((a.x + 0.5) * sx, (a.y + 0.5) * sy);
          ctx.lineTo((b.x + 0.5) * sx, (b.y + 0.5) * sy);
          ctx.stroke();
        }
      }
      const dot = Math.max(1.2, Math.min(3, sx * 0.16));
      ctx.fillStyle = white(0.55);
      for (const a of nodes) {
        ctx.beginPath();
        ctx.arc((a.x + 0.5) * sx, (a.y + 0.5) * sy, dot, 0, 6.28318);
        ctx.fill();
      }
    },
  },
};

/** Draw every overlay in order. Unknown names were rejected at build time. */
export function drawOverlays(ctx, overlays, env) {
  for (const config of overlays ?? []) OVERLAYS[config.mark]?.draw(ctx, config, env);
}
