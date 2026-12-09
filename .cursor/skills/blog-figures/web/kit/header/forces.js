/**
 * Forces: restoring rules applied to a Life field after every generation.
 *
 * The rule always runs unmodified; a force only corrects toward a goal, so the
 * field keeps moving while the composition survives. Each force is
 * `make(config, env) -> step(state)`, where `env` gives the force its targets and
 * the placed score, and `state` is the grid after one generation.
 */

import { homeostasis, membrane } from "./life.js";

export const FORCES = {
  membrane: {
    summary:
      "Holds a wall of live cells on each target's boundary and keeps the inside sparse. " +
      "The rule eats the wall and the force regrows it, so the shape undulates and heals.",
    keys: "of (target indices, default all), band, wallGrow, wallThin, interiorDensity, interiorRate, outsidePrune",
    make(config, env) {
      const of = config.of ?? null;
      return (state) => {
        const all = env.targetsInCells(state.seconds);
        const targets = of ? of.map((i) => all[i]).filter(Boolean) : all;
        membrane(state.live, state.age, state.cols, state.rows, targets, config, env.random);
      };
    },
  },
  homeostasis: {
    summary:
      "Heals damaged objects from the score and prunes stray ash, so the composition " +
      "returns toward what was placed.",
    keys: "needs field.score",
    make(config, env) {
      return (state) => {
        if (env.genome.length) {
          homeostasis(state.live, state.age, state.cols, state.rows, env.genome, config, env.random);
        }
      };
    },
  },
};
