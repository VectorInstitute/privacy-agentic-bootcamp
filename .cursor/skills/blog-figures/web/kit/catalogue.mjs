/**
 * Print the kit's vocabulary as JSON.
 *
 * The Python validator and `blog-figures inspect` both need to know which
 * models and marks exist, what inputs each takes, and what each produces. That
 * knowledge lives in models.js and marks.js. Restating it in Python would create
 * a fourth hand-maintained mirror of a JS source, and cli.py already carries
 * three of those with a comment acknowledging the drift risk.
 *
 * So Python asks the source. This runs in about 50ms and the result is cached.
 */

import { modelCatalogue, MODELS } from "./models.js";
import { markCatalogue } from "./marks.js";

const models = modelCatalogue().map((m) => ({
  ...m,
  input_help: MODELS[m.name].inputs,
  output_help: MODELS[m.name].outputs,
}));

console.log(
  JSON.stringify(
    {
      models,
      marks: markCatalogue(),
      formats: ["percent", "number", "integer", "seconds", "ratio"],
      bindings: {
        drag: "x | y — the reader drags the stage to set this parameter",
        range: "true — renders a slider in the panel",
        keys: "{step, coarse} — arrow-key increment, and the shift-held increment",
      },
    },
    null,
    2
  )
);
