/**
 * Targets: the shapes a header composition is organised around.
 *
 * Forces pull the field toward them and overlays draw relative to them; neither
 * knows what a target means in the article. Positions are fractions of the
 * field's width and height, and a radius is a fraction of its shorter side, so a
 * composition keeps its shape at any banner size.
 *
 *   {shape: circle, at: [x, y], r,
 *    travel: {by: [dx, dy], period},   // optional: walks by `by` and back, once per period (s)
 *    pulse: amount}                     // optional: radius breathes by ±amount; negative is antiphase
 *
 * Only circles exist because the membrane force measures distance to a circle.
 * A new shape needs a signed distance here and in `life.js`.
 */

export const SHAPES = { circle: "a centre `at: [x, y]` and a radius `r`" };

/** Targets in canvas pixels at time `t` (seconds). */
export function resolveTargets(targets, w, h, t) {
  const short = Math.min(w, h);
  return (targets ?? []).map((target) => {
    const [x0, y0] = target.at ?? [0.5, 0.5];
    const travel = target.travel;
    // Starts at half swing, so a target with travel sits mid-walk at t=0.
    const swing = travel ? Math.sin((t / (travel.period ?? 30)) * Math.PI * 2) * 0.5 + 0.5 : 0;
    const [dx, dy] = travel?.by ?? [0, 0];
    const pulse = 1 + (target.pulse ?? 0) * Math.sin(t * 0.6);
    return {
      x: (x0 + dx * swing) * w,
      y: (y0 + dy * swing) * h,
      r: (target.r ?? 0.25) * short * pulse,
    };
  });
}
