/**
 * A vocabulary of Conway's Life objects, and a deterministic way to place them.
 *
 * Why this exists at all: Life is an eraser. Anything that is not a still life,
 * an oscillator, or a spaceship decays into the same generic ash (blocks,
 * beehives, blinkers, a stray glider) within roughly 20 to 40 generations,
 * whatever was seeded. So a header field seeded with a *picture* of the article
 * is gone before anyone reads the headline, and every article's banner converges
 * to the same soup.
 *
 * The way through is to seed BEHAVIOURS rather than pictures. Life's stable
 * vocabulary is small and every element in it has a behaviour that persists
 * indefinitely: still lifes sit unchanged, oscillators breathe on a fixed
 * period, spaceships travel forever, and a gun keeps producing. An article maps
 * onto those, and the composition still reads the same way after ten thousand
 * generations.
 *
 * That is also the axis that generalises, which is the same reason the
 * interaction ladder replaced a catalogue of figure shapes: the next article's
 * subject is unknown, but "settled", "breathing", "travelling", and "producing"
 * is a closed list.
 *
 * Coordinates are [x, y] cell offsets from an object's top-left corner.
 */

// ------------------------------------------------------------------- vocabulary

/** Never changes. Absorbs nothing, produces nothing, stays exactly where it is. */
const STILL_LIFES = {
  block: [[0, 0], [1, 0], [0, 1], [1, 1]],
  tub: [[1, 0], [0, 1], [2, 1], [1, 2]],
  boat: [[0, 0], [1, 0], [0, 1], [2, 1], [1, 2]],
  beehive: [[1, 0], [2, 0], [0, 1], [3, 1], [1, 2], [2, 2]],
  loaf: [[1, 0], [2, 0], [0, 1], [3, 1], [1, 2], [3, 2], [2, 3]],
};

/** Returns to itself on a fixed period. Alive without going anywhere. */
const OSCILLATORS = {
  blinker: [[0, 0], [1, 0], [2, 0]],
  toad: [[1, 0], [2, 0], [3, 0], [0, 1], [1, 1], [2, 1]],
  beacon: [[0, 0], [1, 0], [0, 1], [1, 1], [2, 2], [3, 2], [2, 3], [3, 3]],
  pulsar: (() => {
    const cells = [];
    const bars = [2, 3, 4, 8, 9, 10];
    const posts = [0, 5, 7, 12];
    for (const y of [0, 5, 7, 12]) for (const x of bars) cells.push([x, y]);
    for (const y of [2, 3, 4, 8, 9, 10]) for (const x of posts) cells.push([x, y]);
    return cells;
  })(),
};

/** Travels forever in one direction. This is what carries anything across a field. */
const SPACESHIPS = {
  // Travels down-right. Rotations give the other three diagonals.
  glider: [[1, 0], [2, 1], [0, 2], [1, 2], [2, 2]],
  // Travels right, orthogonally, and four times faster than a glider.
  lwss: [[1, 0], [2, 0], [3, 0], [4, 0], [0, 1], [4, 1], [4, 2], [0, 3], [3, 3]],
};

/** Emits a glider every 30 generations, indefinitely. The only object here that
 *  makes the field grow rather than settle, which is why it stands for anything
 *  the article describes as ongoing rather than finished. */
const GUNS = {
  gun: [
    [24, 0],
    [22, 1], [24, 1],
    [12, 2], [13, 2], [20, 2], [21, 2], [34, 2], [35, 2],
    [11, 3], [15, 3], [20, 3], [21, 3], [34, 3], [35, 3],
    [0, 4], [1, 4], [10, 4], [16, 4], [20, 4], [21, 4],
    [0, 5], [1, 5], [10, 5], [14, 5], [16, 5], [17, 5], [22, 5], [24, 5],
    [10, 6], [16, 6], [24, 6],
    [11, 7], [15, 7],
    [12, 8], [13, 8],
  ],
};

/** What each kind means, in the only terms that survive the rule. */
export const BEHAVIOURS = {
  still: "sits unchanged; a settled thing",
  oscillator: "returns to itself on a fixed period; alive but going nowhere",
  spaceship: "travels forever in one direction",
  gun: "keeps producing, indefinitely",
};

export const OBJECTS = {};
for (const [name, cells] of Object.entries(STILL_LIFES)) {
  OBJECTS[name] = { cells, behaviour: "still" };
}
for (const [name, cells] of Object.entries(OSCILLATORS)) {
  OBJECTS[name] = { cells, behaviour: "oscillator" };
}
for (const [name, cells] of Object.entries(SPACESHIPS)) {
  OBJECTS[name] = { cells, behaviour: "spaceship" };
}
for (const [name, cells] of Object.entries(GUNS)) {
  OBJECTS[name] = { cells, behaviour: "gun" };
}

// ---------------------------------------------------------------- orientation

const extent = (cells) => [
  Math.max(...cells.map((c) => c[0])) + 1,
  Math.max(...cells.map((c) => c[1])) + 1,
];

/** Rotate a quarter turn clockwise within the object's own bounding box. */
function rotate(cells, quarters) {
  let out = cells;
  for (let q = 0; q < ((quarters % 4) + 4) % 4; q++) {
    const [, h] = extent(out);
    out = out.map(([x, y]) => [h - 1 - y, x]);
  }
  return out;
}

/** Headings a spaceship can be given, as quarter-turns from its base form. */
const HEADINGS = { se: 0, sw: 1, nw: 2, ne: 3, right: 0, down: 1, left: 2, up: 3 };

export function oriented(name, heading) {
  const object = OBJECTS[name];
  if (!object) return null;
  if (!heading) return object.cells;
  const quarters = HEADINGS[heading];
  return quarters === undefined ? object.cells : rotate(object.cells, quarters);
}

// ------------------------------------------------------------------ placement

/** Where in the field an entry may be placed. Fractions of the field, so a score
 *  is resolution independent and the same spec reads the same on any canvas. */
const REGIONS = {
  all: [0, 0, 1, 1],
  left: [0, 0, 0.45, 1],
  right: [0.55, 0, 1, 1],
  top: [0, 0, 1, 0.45],
  bottom: [0, 0.55, 1, 1],
  centre: [0.3, 0.25, 0.7, 0.75],
};

export const ARRANGEMENTS = {
  scatter: "seeded positions inside a region",
  disc: "seeded positions inside a circle, loosely, so it reads as a cloud",
  pack: "a regular lattice inside a circle, so it reads as one dense body",
  line: "evenly spaced between two points",
  at: "one object, at one point",
};

/**
 * Lattice points inside a circle, ordered from the centre outward.
 *
 * `disc` scatters and reads as a cloud, which is right for a population and
 * wrong for a body. A settled thing wants to look settled: evenly pitched, edge
 * clearly bounded. Ordering from the centre means a count too small for the
 * circle thins the rim rather than punching a hole in the middle.
 */
function packedSpots(cx, cy, radius, pitch) {
  const spots = [];
  const reach = Math.ceil(radius / pitch);
  for (let gy = -reach; gy <= reach; gy++) {
    for (let gx = -reach; gx <= reach; gx++) {
      // Odd rows offset by half a pitch: a hexagonal lattice packs denser than a
      // square one and its boundary reads as a circle rather than as a square
      // with the corners cut off.
      const ox = (gx + (gy % 2 ? 0.5 : 0)) * pitch;
      const oy = gy * pitch * 0.866;
      const d = Math.hypot(ox, oy);
      if (d > radius) continue;
      spots.push({ x: Math.round(cx + ox), y: Math.round(cy + oy), d });
    }
  }
  return spots.sort((a, b) => a.d - b.d);
}

/**
 * Resolve one score into concrete cell coordinates on a cols x rows grid.
 *
 * Placement is rejection sampling against an occupancy mask with a margin.
 * The margin is the whole point: two Life objects placed within a cell or two of
 * each other annihilate each other inside the first few generations, so a score
 * that looked right in the spec produces an empty field. Anything that cannot be
 * placed is reported rather than dropped silently.
 */
export function placeScore(score, { cols, rows, random }) {
  const occupied = new Uint8Array(cols * rows);
  const margin = score.margin ?? 2;
  const placed = [];
  const skipped = [];

  const fits = (cells, ox, oy) => {
    for (const [cx, cy] of cells) {
      const x = ox + cx;
      const y = oy + cy;
      if (x < 0 || y < 0 || x >= cols || y >= rows) return false;
      if (occupied[y * cols + x]) return false;
    }
    return true;
  };

  const claim = (cells, ox, oy) => {
    for (const [cx, cy] of cells) {
      for (let dy = -margin; dy <= margin; dy++) {
        for (let dx = -margin; dx <= margin; dx++) {
          const x = ox + cx + dx;
          const y = oy + cy + dy;
          if (x >= 0 && y >= 0 && x < cols && y < rows) occupied[y * cols + x] = 1;
        }
      }
    }
  };

  for (const entry of score.population ?? []) {
    const cells = oriented(entry.object, entry.heading);
    if (!cells) {
      skipped.push({ entry, reason: `unknown object '${entry.object}'` });
      continue;
    }
    const [w, h] = extent(cells);
    // Only a bare `at` with no arrangement means a single object; a disc names
    // its centre the same way and still wants its whole count.
    const count = entry.arrange ? Math.max(1, entry.count ?? 1) : 1;

    // `pack` is laid out once for the whole entry rather than proposed per
    // object, because every position depends on all the others.
    const packed =
      entry.arrange === "pack"
        ? packedSpots(
            (entry.at ?? [0.5, 0.5])[0] * cols,
            (entry.at ?? [0.5, 0.5])[1] * rows,
            (entry.radius ?? 0.2) * Math.min(cols, rows),
            entry.pitch ?? Math.max(w, h) + margin * 2
          )
        : null;

    for (let i = 0; i < count; i++) {
      if (packed && i >= packed.length) {
        skipped.push({ entry, reason: `the circle holds ${packed.length} at this pitch` });
        continue;
      }
      const spot = packed
        ? { x: packed[i].x - Math.round(w / 2), y: packed[i].y - Math.round(h / 2) }
        : proposeSpot(entry, i, count, { cols, rows, w, h, random });
      // A few tries, then give up on this one rather than pack objects so tightly
      // that they destroy each other.
      let ox = null;
      let oy = null;
      for (let attempt = 0; attempt < (spot.jitter ? 40 : 1); attempt++) {
        const jx = spot.jitter ? Math.round((random() - 0.5) * spot.jitter) : 0;
        const jy = spot.jitter ? Math.round((random() - 0.5) * spot.jitter) : 0;
        const tx = clamp(spot.x + jx, 0, cols - w);
        const ty = clamp(spot.y + jy, 0, rows - h);
        if (fits(cells, tx, ty)) {
          ox = tx;
          oy = ty;
          break;
        }
      }
      if (ox === null) {
        skipped.push({ entry, reason: "no room after 40 attempts" });
        continue;
      }
      claim(cells, ox, oy);
      placed.push({ entry, cells, x: ox, y: oy });
    }
  }

  return { placed, skipped };
}

function proposeSpot(entry, i, count, { cols, rows, w, h, random }) {
  // `arrange` is tested before `at`, and the order matters: a disc names its
  // centre with `at`, so testing `at` first read that centre as a literal
  // placement and stacked the whole population on one cell.
  if (entry.arrange === "line" && entry.from && entry.to) {
    const k = count === 1 ? 0 : i / (count - 1);
    return {
      x: Math.round((entry.from[0] + (entry.to[0] - entry.from[0]) * k) * cols - w / 2),
      y: Math.round((entry.from[1] + (entry.to[1] - entry.from[1]) * k) * rows - h / 2),
      jitter: entry.jitter ?? 4,
    };
  }
  if (entry.arrange === "disc") {
    const [cx, cy] = entry.at ?? entry.centre ?? [0.5, 0.5];
    const radius = entry.radius ?? 0.2;
    // sqrt on the radius keeps the population evenly dense rather than piled at
    // the centre, which is what makes a disc read as a body instead of a blob.
    const r = Math.sqrt(random()) * radius;
    const a = random() * Math.PI * 2;
    const shorter = Math.min(cols, rows);
    return {
      x: Math.round((cx + (r * Math.cos(a) * shorter) / cols) * cols - w / 2),
      y: Math.round((cy + (r * Math.sin(a) * shorter) / rows) * rows - h / 2),
      jitter: 3,
    };
  }
  if (entry.at) {
    return { x: Math.round(entry.at[0] * cols - w / 2), y: Math.round(entry.at[1] * rows - h / 2) };
  }
  const [x0, y0, x1, y1] = REGIONS[entry.region ?? "all"] ?? REGIONS.all;
  return {
    x: Math.round((x0 + random() * (x1 - x0)) * cols - w / 2),
    y: Math.round((y0 + random() * (y1 - y0)) * rows - h / 2),
    jitter: 6,
  };
}

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));

// ------------------------------------------------------------------ the rule

/**
 * One generation of B3/S23. Unmodified: the honesty of "the institute's own
 * lattice, alive" is the reason this motif beats a generic particle field, and a
 * custom rule would spend it.
 *
 * The field is bounded, not a torus, and that is load-bearing rather than a
 * simplification. On a torus a gun's own output wraps the edge and comes back
 * into the gun, which destroys it within a couple of hundred generations. The
 * first build of this motif did exactly that: the composition was ash by the
 * opening frame. Bounded, spaceships leave and the gun runs forever.
 */
export function step(cells, cols, rows, next) {
  for (let y = 0; y < rows; y++) {
    const mid = y * cols;
    const hasUp = y > 0;
    const hasDown = y < rows - 1;
    const up = mid - cols;
    const down = mid + cols;
    for (let x = 0; x < cols; x++) {
      const hasL = x > 0;
      const hasR = x < cols - 1;
      let n = 0;
      if (hasUp) {
        if (hasL) n += cells[up + x - 1];
        n += cells[up + x];
        if (hasR) n += cells[up + x + 1];
      }
      if (hasL) n += cells[mid + x - 1];
      if (hasR) n += cells[mid + x + 1];
      if (hasDown) {
        if (hasL) n += cells[down + x - 1];
        n += cells[down + x];
        if (hasR) n += cells[down + x + 1];
      }
      const alive = cells[mid + x];
      next[mid + x] = alive ? (n === 2 || n === 3 ? 1 : 0) : n === 3 ? 1 : 0;
    }
  }
  return next;
}

// --------------------------------------------------------------- homeostasis

/**
 * Homeostatic regeneration: a Life field that keeps returning to its scored
 * composition while still running unmodified B3/S23.
 *
 * The problem this solves: Life is an eraser. A gun's glider stream eats into
 * still-life circles, oscillators drift apart from collisions, and ash accumulates
 * around impact sites. After a minute or two of live running the composition that
 * was carefully placed is gone — the two circles become organic clusters, the graph
 * nodes scatter, and every article's banner converges to the same soup.
 *
 * The solution is biological homeostasis, not rule modification. The B3/S23 rule
 * stays exactly as Conway wrote it — that honesty is why the motif works at all.
 * What changes is the lifecycle around the rule:
 *
 *   **Healing (grafting):** Damaged objects from the original score are re-grafted
 *   into the field. Each object has a staggered phase so repairs trickle in one at
 *   a time rather than resetting the whole field. A graft stamps the object's exact
 *   cell pattern and clears a guard ring around it, which reads as tissue clearing
 *   space before regrowth. The age ramp gives grafts a soft visual fade-in.
 *
 *   **Turnover (apoptosis):** Live cells that sit outside every genome object's
 *   footprint and have been stable for a long time are pruned with low probability.
 *   This prevents indefinite ash accumulation while letting gliders pass through
 *   (a glider's cells are never stable long enough to be pruned). The result is a
 *   carrying capacity: the field holds roughly its initial population plus whatever
 *   the gun produces, and nothing more.
 *
 * Together these make the field read as a self-assembling organism: it wanders,
 *   gets damaged, heals, sheds dead material, and always returns toward the shape
 *   that was written for the article. The composition is an attractor basin, not
 *   a fixed state.
 *
 * All randomness comes from the caller's PRNG so captures remain deterministic.
 */

/** Behaviours whose objects can be healed — things that have a stable form. */
export const HEALABLE = new Set(["still", "oscillator", "gun"]);

/**
 * Run one generation of homeostatic maintenance on the field.
 *
 * This is called once per Life generation, after the B3/S23 step. It mutates
 * `live` and `age` in place.
 *
 * @param {Uint8Array} live - The current live cell grid (mutated)
 * @param {Float32Array} age - The cell age grid (mutated)
 * @param {number} cols - Grid width
 * @param {number} rows - Grid height
 * @param {Array} genome - Placed objects from placeScore (the target pattern)
 * @param {object} config - Homeostasis parameters
 * @param {function} random - Deterministic PRNG
 */
export function homeostasis(live, age, cols, rows, genome, config, random) {
  const {
    /** Base probability per damaged object per generation.
     *  Scaled by damage level: a half-destroyed object heals at ~2x base rate.
     *  At base=0.04 with typical damage from glider hits, expected time-to-heal
     *  is ~20-50 generations (4-10 seconds at rate 5). */
    healProb = 0.04,

    /** Chebyshev radius of the guard ring cleared around a graft site.
     *  Must be < placement margin (typically ≥2) so we don't clear neighbors. */
    guardRing = 1,

    /** Probability per outside-stable cell per generation of apoptosis.
     *  At p=0.0003, expected half-life ≈ 2300 gens — very gentle pruning
     *  that only catches ancient ash. */
    turnoverProb = 0.0003,

    /** How many generations a cell must be alive without changing to count as
     *  "stable" for turnover purposes. Blinkers flip every gen so they never
     *  reach this threshold; only true still-lifes and settled ash do. */
    stabilityThreshold = 60,
  } = config;

  const len = cols * rows;

  // --- Phase 1: Heal damaged genome objects ---

  if (genome && genome.length > 0) {
    for (let i = 0; i < genome.length; i++) {
      const obj = genome[i];
      const behaviour = OBJECTS[obj.entry.object]?.behaviour;
      if (!HEALABLE.has(behaviour)) continue;

      // Check health: fraction of object's cells currently alive
      let aliveCount = 0;
      let totalCount = 0;
      for (const [cx, cy] of obj.cells) {
        const x = obj.x + cx;
        const y = obj.y + cy;
        totalCount++;
        if (x >= 0 && y >= 0 && x < cols && y < rows && live[y * cols + x]) {
          aliveCount++;
        }
      }

      // Skip healthy objects (>90% intact)
      if (totalCount > 0 && aliveCount >= totalCount * 0.9) continue;

      // Damage-scaled probability: the more destroyed an object is, the more
      // urgently it needs healing. A fully dead object heals at 3x base rate.
      const damage = totalCount > 0 ? 1 - aliveCount / totalCount : 1;
      const scaledProb = healProb * (1 + damage * 2);

      if (random() > scaledProb) continue;

      // Graft: stamp the object's exact pattern
      for (const [cx, cy] of obj.cells) {
        const x = obj.x + cx;
        const y = obj.y + cy;
        if (x >= 0 && y < rows && y >= 0 && x < cols) {
          live[y * cols + x] = 1;
          age[y * cols + x] = 1; // full brightness immediately (ramps up via advance)
        }
      }

      // Clear guard ring: kill cells in Chebyshev radius `guardRing` around
      // the object's bounding box. This prevents immediate re-destruction by
      // adjacent debris and reads as the tissue clearing space before regrowth.
      if (guardRing > 0) {
        const [w, h] = extent(obj.cells);
        const ox0 = obj.x - guardRing;
        const oy0 = obj.y - guardRing;
        const ox1 = obj.x + w + guardRing;
        const oy1 = obj.y + h + guardRing;
        for (let gy = Math.max(0, oy0); gy <= Math.min(rows - 1, oy1); gy++) {
          for (let gx = Math.max(0, ox0); gx <= Math.min(cols - 1, ox1); gx++) {
            // Skip cells inside the object footprint (we just set those)
            const inside = obj.cells.some(
              ([cx, cy]) => gx === obj.x + cx && gy === obj.y + cy
            );
            if (inside) continue;
            // Also skip cells inside other genome objects' footprints
            const inOtherGenome = genome.some((other, oi) => {
              if (oi === i) return false;
              return other.cells.some(
                ([cx, cy]) => gx === other.x + cx && gy === other.y + cy
              );
            });
            if (inOtherGenome) continue;
            live[gy * cols + gx] = 0;
            // Don't reset age here — let natural decay fade the trace
          }
        }
      }
    }
  }

  // --- Phase 2: Apoptosis (turnover) of stable outside cells ---
  // This prevents ash from accumulating indefinitely. Cells that are:
  //   (a) alive, (b) not part of any genome object, (c) stable (age near max),
  // get killed with low probability. Gliders and oscillators never reach the
  // stability threshold because their cells change state frequently.

  if (genome && genome.length > 0 && turnoverProb > 0) {
    // Build a quick-lookup set of all genome footprint cells
    const genomeCells = new Set();
    for (const obj of genome) {
      for (const [cx, cy] of obj.cells) {
        const x = obj.x + cx;
        const y = obj.y + cy;
        if (x >= 0 && y >= 0 && x < cols && y < rows) {
          genomeCells.add(y * cols + x);
        }
      }
    }

    // Sample rather than scan every cell: pick ~0.5% of cells to check.
    // For a typical 5000-cell grid that's ~25 checks per generation — cheap.
    const sampleCount = Math.max(10, Math.floor(len * 0.005));
    for (let s = 0; s < sampleCount; s++) {
      const idx = Math.floor(random() * len);
      if (!live[idx]) continue;
      if (genomeCells.has(idx)) continue;
      // Check stability: age must be high (cell has been alive a long time
      // without dying). Oscillators flip so their age bounces; only still-lifes
      // and settled ash sustain high age.
      if (age[idx] < stabilityThreshold) continue;
      // Probabilistic death
      if (random() < turnoverProb) {
        live[idx] = 0;
        // Don't reset age — natural decay handles the fade-out
      }
    }
  }
}

// --------------------------------------------------------------- the graph read

/**
 * Connected components of live cells, as centroids.
 *
 * This is what gives the field its relational reading. The colonies are the
 * nodes: a cluster of live cells is one entity, and clusters near each other are
 * drawn linked. Because Life keeps merging and splitting colonies, the graph
 * rewires itself as it runs, which is the behaviour a knowledge graph under
 * ingestion actually has. Eight-connected, so diagonal neighbours count, matching
 * the neighbourhood the rule itself uses.
 */
export function colonies(cells, cols, rows, { minSize = 2 } = {}) {
  const seen = new Uint8Array(cols * rows);
  const out = [];
  const stack = [];
  for (let start = 0; start < cells.length; start++) {
    if (!cells[start] || seen[start]) continue;
    stack.length = 0;
    stack.push(start);
    seen[start] = 1;
    let sx = 0;
    let sy = 0;
    let n = 0;
    while (stack.length) {
      const i = stack.pop();
      const x = i % cols;
      const y = (i - x) / cols;
      sx += x;
      sy += y;
      n += 1;
      for (let dy = -1; dy <= 1; dy++) {
        for (let dx = -1; dx <= 1; dx++) {
          if (!dx && !dy) continue;
          const nx = x + dx;
          const ny = y + dy;
          // Deliberately not wrapped: a colony that straddles the seam would
          // otherwise get a centroid in the middle of the field, and the link
          // drawn to it would cross the whole banner.
          if (nx < 0 || ny < 0 || nx >= cols || ny >= rows) continue;
          const j = ny * cols + nx;
          if (cells[j] && !seen[j]) {
            seen[j] = 1;
            stack.push(j);
          }
        }
      }
    }
    if (n >= minSize) out.push({ x: sx / n, y: sy / n, size: n });
  }
  return out;
}

/**
 * Membranes: a shape that persists in Life without ever being drawn.
 *
 * The problem this solves. B3/S23 destroys any figure you seed into it, so the
 * usual way to keep a shape on screen is to stop trusting the rule: draw the
 * outline yourself and clip the field to it. That reads as exactly what it is,
 * a picture with some noise inside, and the rule stops being the reason
 * anything moves.
 *
 * A membrane is the other approach. Nothing is drawn. Every generation runs
 * unmodified Life, and then a restoring force is applied against a target: the
 * boundary band is repopulated where it has thinned, the outside is pruned, and
 * the interior is kept at a target density. The wall is therefore always being
 * eaten by the rule and always growing back, which is what makes it undulate
 * instead of sitting still, and it is legible as a circle for the same reason a
 * soap film is legible as a sphere: the restoring force wins on average.
 *
 * It follows for free that a cursor writing into the field is healed: damage is
 * just another deviation from the target. The reader can tear a hole in the
 * wall and watch it close.
 *
 * `targets` are circles in cell coordinates, `{cx, cy, r}`. Anything that can
 * report a signed distance would work the same way; circles are what the header
 * needs and the arithmetic stays cheap enough to run every generation.
 *
 * @param {Uint8Array} live
 * @param {Float32Array} age
 * @param {Array<{cx:number, cy:number, r:number}>} targets
 */
export function membrane(live, age, cols, rows, targets, config, random) {
  const {
    /** Half-width of the wall, in cells. */
    band = 1.6,
    /** Chance per generation that a gap in the wall is filled. Higher heals
     *  faster and looks more rigid; lower lets the rule chew visible bays. */
    wallGrow = 0.30,
    /** Chance a wall cell is let go, so the boundary keeps moving. */
    wallThin = 0.03,
    /** Target share of interior cells that are alive. The interior is what the
     *  colony graph is drawn from, so this sets how dense that graph looks. */
    interiorDensity = 0.10,
    /** Chance per generation of correcting an interior cell toward that share. */
    interiorRate = 0.05,
    /** Chance an outside cell is pruned. Ash thrown clear of a wall by the rule
     *  would otherwise accumulate as a halo. */
    outsidePrune = 0.22,
  } = config ?? {};

  if (!targets || targets.length === 0) return;

  // One pass, so the cost is O(cells x targets) per generation.
  for (let y = 0; y < rows; y++) {
    for (let x = 0; x < cols; x++) {
      // Signed distance to the nearest wall, negative inside any target.
      let nearest = Infinity;
      let inside = false;
      for (let t = 0; t < targets.length; t++) {
        const { cx, cy, r } = targets[t];
        const d = Math.hypot(x - cx, y - cy) - r;
        if (d < 0) inside = true;
        if (Math.abs(d) < Math.abs(nearest)) nearest = d;
      }
      const i = y * cols + x;
      const onWall = Math.abs(nearest) <= band;

      if (onWall) {
        if (!live[i]) {
          if (random() < wallGrow) { live[i] = 1; age[i] = Math.max(age[i], 0.5); }
        } else if (random() < wallThin) {
          live[i] = 0;
        }
      } else if (inside) {
        const alive = live[i] === 1;
        if (random() < interiorRate) {
          const want = random() < interiorDensity;
          if (want && !alive) { live[i] = 1; age[i] = Math.max(age[i], 0.4); }
          else if (!want && alive) live[i] = 0;
        }
      } else if (live[i] && random() < outsidePrune) {
        // The whole 3x3, not the one cell. A block pruned one cell at a time
        // heals itself: the missing cell has three live neighbours and B3
        // rebirths it next generation, so still lifes outside the membrane
        // were immortal and collected in the corners. Taking the
        // neighbourhood out collapses them. Only where the stamp cannot
        // touch a wall, so pruning never nicks the membrane itself.
        if (nearest > band + 1.5) {
          for (let dy = -1; dy <= 1; dy++) {
            for (let dx = -1; dx <= 1; dx++) {
              const nx = x + dx, ny = y + dy;
              if (nx >= 0 && ny >= 0 && nx < cols && ny < rows) live[ny * cols + nx] = 0;
            }
          }
        } else {
          live[i] = 0;
        }
      }
    }
  }
}
