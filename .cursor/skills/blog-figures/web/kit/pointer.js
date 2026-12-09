/**
 * The pointer follower, shared by the header and by canvas figures.
 *
 * Extracted rather than duplicated because the *feel* is the thing being
 * shared, and two copies drift. Three properties, each of which was wrong in the
 * first version of the header and each of which a reader notices immediately:
 *
 *   Amplitude. Bind a response directly to cursor position and small movements
 *   produce large changes, which reads as a storm rather than as a response.
 *   Callers scale by a small constant and by `weight`.
 *
 *   Continuity on entry. Jumping to the cursor on the first `pointermove` snaps
 *   the instant the cursor crosses the edge. The follower starts from wherever
 *   it already is.
 *
 *   Continuity on exit. Resetting on `pointerleave` yanks everything back to
 *   centre in one frame. Only the presence weight decays; the aim point is held,
 *   so the figure eases back from where it was.
 */

export const POINTER_TAU = 0.42; // seconds to close ~63% of the gap to the cursor
export const PRESENCE_TAU = 0.55; // seconds for the response to fade in and back out

/** An aim point and a presence weight, both exponentially smoothed on real time. */
export function makeSmoother({
  tau = POINTER_TAU, presence = PRESENCE_TAU, idleAfter = Infinity,
} = {}) {
  let x = 0.5, y = 0.5, w = 0;
  let tx = 0.5, ty = 0.5, tw = 0;
  // Seconds without movement before presence lets go, for responses that keep
  // acting while the cursor is merely parked.
  let lastAim = -Infinity;
  const now = () => (typeof performance !== "undefined" ? performance.now() : 0);
  return {
    aim(px, py) {
      tx = px;
      ty = py;
      tw = 1;
      lastAim = now();
    },
    release() {
      tw = 0; // the aim point is deliberately kept, so nothing snaps back
    },
    reset() {
      x = tx = 0.5;
      y = ty = 0.5;
      w = tw = 0;
    },
    advance(dt) {
      const kp = 1 - Math.exp(-dt / tau);
      const kw = 1 - Math.exp(-dt / presence);
      x += (tx - x) * kp;
      y += (ty - y) * kp;
      const idle = (now() - lastAim) / 1000 > idleAfter;
      w += ((idle ? 0 : tw) - w) * kw;
      return w > 0.002 ? { x, y, weight: w } : null;
    },
  };
}

/**
 * Wire an element to a smoother and run a draw loop, honouring reduced motion.
 *
 * `draw(t, pointer, dt)` is called with seconds since mount. Under
 * `prefers-reduced-motion` it is called exactly once, at the settled time, and
 * the pointer is never delivered: a reader who has asked for no motion has asked
 * for no motion, including the kind that follows their cursor.
 *
 * Returns `{ pin(t), resume(), reduced }`. `pin` renders one frame with no
 * pointer and stops the loop, which is what makes a captured still reproducible.
 */
export function animate(element, draw, { settled = 0, reduced = null } = {}) {
  const noMotion =
    reduced !== null
      ? reduced
      : typeof matchMedia === "function" &&
        matchMedia("(prefers-reduced-motion: reduce)").matches;

  const smoother = makeSmoother();
  if (!noMotion) {
    element.addEventListener("pointermove", (event) => {
      const box = element.getBoundingClientRect();
      smoother.aim(
        (event.clientX - box.left) / box.width,
        (event.clientY - box.top) / box.height
      );
    });
    element.addEventListener("pointerleave", () => smoother.release());
  }

  let pinned = false;
  const api = {
    reduced: noMotion,
    pin(t) {
      pinned = true;
      smoother.reset();
      draw(t, null, 0);
    },
    resume() {
      pinned = false;
    },
  };

  if (noMotion) {
    draw(settled, null, 0);
    return api;
  }

  let start = null;
  let previous = null;
  const frame = (now) => {
    if (start === null) start = now;
    // Clamped: a backgrounded tab hands back a multi-second dt on return, which
    // would teleport the smoother and produce exactly the snap this replaced.
    const dt = previous === null ? 0 : Math.min(0.05, (now - previous) / 1000);
    previous = now;
    if (!pinned) draw((now - start) / 1000, smoother.advance(dt), dt);
    requestAnimationFrame(frame);
  };
  requestAnimationFrame(frame);
  return api;
}

/** Size a canvas to its CSS box at device resolution. Returns [w, h] in CSS px. */
export function fitCanvas(canvas, context) {
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = canvas.offsetWidth;
  const h = canvas.offsetHeight;
  canvas.width = Math.max(1, Math.round(w * dpr));
  canvas.height = Math.max(1, Math.round(h * dpr));
  if (context) context.setTransform(dpr, 0, 0, dpr, 0, 0);
  return [w, h];
}
