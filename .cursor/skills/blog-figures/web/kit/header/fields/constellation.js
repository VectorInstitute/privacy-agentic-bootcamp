import { forceSimulation, forceManyBody, forceLink, forceCenter, forceCollide } from "d3-force";
import { rng } from "../random.js";

/** A force-laid node-link field. Relational data. */
export function motifConstellation(canvas, { seed, density, nodes: seedNodes, edges: seedEdges }) {
  const ctx = canvas.getContext("2d");
  const r = rng(seed);
  let dpr = 1;

  const n = seedNodes?.length ?? Math.round(18 + (density ?? 0.4) * 34);
  const nodes = (seedNodes ?? Array.from({ length: n }, (_, i) => ({ id: i }))).map((d, i) => ({
    ...d,
    id: d.id ?? i,
    x: r() * 900,
    y: r() * 500,
  }));
  const byId = new Map(nodes.map((d) => [d.id, d]));
  const links =
    seedEdges?.filter((e) => byId.has(e[0]) && byId.has(e[1])).map(([a, b]) => ({ source: a, target: b })) ??
    Array.from({ length: Math.round(n * 1.4) }, () => ({
      source: nodes[Math.floor(r() * n)].id,
      target: nodes[Math.floor(r() * n)].id,
    })).filter((l) => l.source !== l.target);

  const sim = forceSimulation(nodes)
    .force("charge", forceManyBody().strength(-70))
    .force("link", forceLink(links).id((d) => d.id).distance(78).strength(0.35))
    .force("centre", forceCenter(450, 250))
    .force("collide", forceCollide(14))
    .stop();
  // Ticked to a settled layout up front: an unsettled graph reads as noise, and
  // a header must be legible in its first frame.
  for (let i = 0; i < 220; i++) sim.tick();

  function size() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.max(1, canvas.offsetWidth * dpr);
    canvas.height = Math.max(1, canvas.offsetHeight * dpr);
  }
  if (window.ResizeObserver) new ResizeObserver(size).observe(canvas);
  size();

  return {
    draw(t, pointer) {
      const w = canvas.offsetWidth, h = canvas.offsetHeight;
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, w, h);
      const sx = w / 900, sy = h / 500;
      const px = pointer ? pointer.x * 900 : null;
      const py = pointer ? pointer.y * 500 : null;

      const drift = (d, i) =>
        // A slow per-node orbit keeps the field alive without re-running forces.
        [
          d.x + Math.sin(t * 0.25 + i) * 5,
          d.y + Math.cos(t * 0.21 + i * 1.7) * 5,
        ];

      ctx.lineWidth = 1.4;
      ctx.strokeStyle = "rgba(255,255,255,0.55)";
      for (const l of links) {
        const a = typeof l.source === "object" ? l.source : byId.get(l.source);
        const b = typeof l.target === "object" ? l.target : byId.get(l.target);
        if (!a || !b) continue;
        const [ax, ay] = drift(a, a.index ?? 0);
        const [bx, by] = drift(b, b.index ?? 0);
        ctx.beginPath();
        ctx.moveTo(ax * sx, ay * sy);
        ctx.lineTo(bx * sx, by * sy);
        ctx.stroke();
      }
      for (const [i, d] of nodes.entries()) {
        const [x, y] = drift(d, i);
        let radius = 3.4;
        if (px !== null) {
          // `illuminate`: nodes near the pointer swell, which reads as the field
          // noticing the reader rather than as a control being operated.
          const dd = Math.hypot(x - px, y - py);
          radius += 5 * pointer.weight * Math.exp(-(dd * dd) / 6000);
        }
        ctx.beginPath();
        ctx.arc(x * sx, y * sy, radius, 0, Math.PI * 2);
        ctx.fillStyle = "rgba(255,255,255,0.95)";
        ctx.fill();
      }
    },
  };
}
