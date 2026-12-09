"""The component family: figures the reader drives with a continuous parameter.

This is rung 3 and above on the interaction ladder. Where the other component
paths pre-bake a set of states and tween between them, this one runs a model on
every input event, so every position between the author's samples is reachable.

The reduction (still, small multiples, text alternative) is captured from the
built component at declared sample points rather than re-rendered from the spec,
which is why the browser layer is required here and optional everywhere else.
"""

from .catalogue import KitUnavailable, catalogue, kit_source, marks, models, require_kit
from .emit import build_payload, render_kit_component
from .schema import validate_component

__all__ = [
    "KitUnavailable",
    "build_payload",
    "catalogue",
    "kit_source",
    "marks",
    "models",
    "render_kit_component",
    "require_kit",
    "validate_component",
]
