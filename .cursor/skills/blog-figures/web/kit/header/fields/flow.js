import { rng } from "../random.js";

/** Particle traces over a noise field. Continuous vector data. */
export function motifFlow(canvas, { seed, density }) {
  const ctx = canvas.getContext("2d");
  const r = rng(seed);
  const count = Math.round(160 + (density ?? 0.4) * 420);
  let dpr = 1;

  const particles = Array.from({ length: count }, () => ({
    x: r(), y: r(), age: r() * 120,
  }));

  function size() {
    dpr = Math.min(window.devicePixelRatio || 1, 2);
    canvas.width = Math.max(1, canvas.offsetWidth * dpr);
    canvas.height = Math.max(1, canvas.offsetHeight * dpr);
  }
  if (window.ResizeObserver) new ResizeObserver(size).observe(canvas);
  size();

  // A cheap curl-ish field: two out-of-phase sinusoids. Enough structure to read
  // as motion with a direction, without an fBm pass per particle per frame.
  const field = (x, y, t) => {
    const a = Math.sin((x + t * 0.03) * 6.1) + Math.cos((y - t * 0.02) * 4.7);
    const b = Math.cos((x - t * 0.025) * 5.3) + Math.sin((y + t * 0.031) * 6.9);
    return [b * 0.0016, -a * 0.0016];
  };

  // Advance each particle by its seeded age before the first draw. Without this
  // the opening frame is the raw scatter, and the opening frame is now both the
  // featured image and the reader's first frame. Deterministic: same PRNG, same
  // field, no clock.
  for (const p of particles) {
    for (let k = 0; k < p.age; k++) {
      const [vx, vy] = field(p.x, p.y, 0);
      p.x += vx;
      p.y += vy;
      if (p.x < 0 || p.x > 1 || p.y < 0 || p.y > 1) break;
    }
  }

  let last = 0;
  return {
    draw(t, pointer) {
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      const w = canvas.offsetWidth, h = canvas.offsetHeight;
      // Trails come from compositing over a translucent wash rather than from
      // storing history, so the cost is constant in the number of particles.
      ctx.globalCompositeOperation = "source-over";
      ctx.fillStyle = "rgba(0,0,0,0.06)";
      if (t <= last) ctx.clearRect(0, 0, w, h);
      ctx.fillRect(0, 0, w, h);
      last = t;

      ctx.globalCompositeOperation = "lighter";
      for (const p of particles) {
        const [vx, vy] = field(p.x, p.y, t);
        let dx = vx, dy = vy;
        if (pointer) {
          // `attract`: the pointer bends nearby traces toward it.
          const ax = pointer.x - p.x, ay = pointer.y - p.y;
          const d2 = ax * ax + ay * ay + 1e-4;
          const pull = Math.min(0.004, 0.00012 / d2) * pointer.weight;
          dx += ax * pull;
          dy += ay * pull;
        }
        p.x += dx;
        p.y += dy;
        p.age += 1;
        if (p.x < 0 || p.x > 1 || p.y < 0 || p.y > 1 || p.age > 240) {
          p.x = r(); p.y = r(); p.age = 0;
        }
        ctx.fillStyle = "rgba(255,255,255,0.5)";
        ctx.fillRect(p.x * w, p.y * h, 1.6, 1.6);
      }
      ctx.globalCompositeOperation = "source-over";
    },
  };
}
