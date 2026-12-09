"""Validation for `form: component`.

Every message here follows the house formula, which the vector-slides validators
established and which exists because a driving model has to act on the text
alone: name the category and the subject, give the measured value against the
budget, compute the target rather than making the reader derive it, quote the
offending content, and end with named ways to fix it.

An unknown name always ends with the full legal set. Inventing a model or a mark
is the single most likely failure when a smaller model writes a spec, and
"unknown model 'overlap'" without the list is a dead end.
"""

from __future__ import annotations

from typing import Any

from ..spec import Artifact
from .catalogue import KitUnavailable, formats, marks, models

#: Ceiling on parameters. Past this the panel stops being scannable and the
#: figure is really several figures. Chosen to match the readout budget.
#: Mark properties whose strings are content or an enum, never a name to look up
#: in scope. Without this the validator reads a label's own text as a reference
#: and rejects every literal caption, which is how a correct spec gets told to
#: rename the word "middle" to a model output.
#: Props whose strings are words, not names to look up in scope. `labels` is
#: here for the same reason `label` is: an axis with named stops carries its
#: stop names in it, and resolving them as parameters reports every one as an
#: unknown reference.
LITERAL_PROPS = frozenset({
    "text", "anchor", "weight", "label", "labels", "orient", "curve", "token",
    "stroke",
})

MAX_PARAMS = 4
#: Ceiling on readouts, for the same reason.
MAX_READOUTS = 5
#: Reduction samples. Two is the minimum that shows a change; past six the small
#: multiples grid drops below the panel legibility floor the scene family enforces.
MIN_SAMPLES = 2
MAX_SAMPLES = 6


def _known(names) -> str:
    return ", ".join(sorted(names))


def validate_component(artifact: Artifact) -> list[str]:
    content = artifact.content or {}
    problems: list[str] = []

    # A canvas figure hands rendering to a module, so params, model, marks and
    # samples do not apply. What it must still have is a stage and its own
    # declared frames, which the module supplies at runtime; the checks that
    # matter for it run in `canvas.py` and in the capture.
    if content.get("render"):
        return _validate_canvas(artifact)

    try:
        model_catalogue = models()
        mark_catalogue = marks()
        known_formats = formats()
    except KitUnavailable as exc:
        return [
            f"[kit] '{artifact.id}' is a component and the kit is unavailable.\n{exc}"
        ]

    stage = content.get("stage") or {}
    for axis in ("width", "height"):
        if not isinstance(stage.get(axis), (int, float)) or stage.get(axis, 0) <= 0:
            problems.append(
                f"[stage] '{artifact.id}' needs content.stage.{axis} as a positive number "
                f"(got {stage.get(axis)!r}). "
                f"Fix: set stage: {{width: 620, height: 360}} and lay the marks out in "
                f"those coordinates."
            )

    # --- parameters ----------------------------------------------------------
    params = content.get("params") or []
    if not params:
        problems.append(
            f"[params] '{artifact.id}' declares no parameters, so the reader brings "
            f"nothing and the figure is a still played with extra steps. "
            f"Fix: declare a parameter the reader varies, or change the form to one of "
            f"the still families."
        )
    if len(params) > MAX_PARAMS:
        problems.append(
            f"[params] '{artifact.id}' declares {len(params)} parameters; the budget is "
            f"{MAX_PARAMS}. Fix: drop {len(params) - MAX_PARAMS}, fold two into one "
            f"derived control, or split this into two figures."
        )

    param_ids: set[str] = set()
    for index, param in enumerate(params):
        where = f"content.params[{index}]"
        pid = param.get("id")
        if not pid:
            problems.append(f"[params] {where} has no id. Fix: give it a short lowercase name.")
            continue
        if pid in param_ids:
            problems.append(
                f"[params] '{pid}' is declared twice. Fix: rename one; ids address state."
            )
        param_ids.add(pid)
        if not param.get("label"):
            problems.append(
                f"[params] {where} ('{pid}') has no label, so its control is unnamed for "
                f"a screen reader. Fix: add label:."
            )
        lo, hi = param.get("min"), param.get("max")
        if not isinstance(lo, (int, float)) or not isinstance(hi, (int, float)):
            problems.append(
                f"[params] '{pid}' needs numeric min and max (got {lo!r}, {hi!r}). "
                f"Fix: state the range the reader may reach."
            )
        elif lo >= hi:
            problems.append(
                f"[params] '{pid}' has min {lo} >= max {hi}, so the control cannot move. "
                f"Fix: swap them, or widen the range."
            )
        else:
            start = param.get("value", lo)
            if not lo <= start <= hi:
                problems.append(
                    f"[params] '{pid}' starts at {start}, outside its range {lo} to {hi}. "
                    f"Fix: set value: between them, or widen min/max to include it."
                )
        bind = param.get("bind") or {}
        if bind.get("drag") not in (None, "x", "y"):
            problems.append(
                f"[params] '{pid}' binds drag: {bind['drag']!r}; known: x, y. "
                f"Fix: pick the axis the reader moves along."
            )
        if not bind:
            problems.append(
                f"[params] '{pid}' has no bind, so nothing operates it. "
                f"Fix: add bind: {{range: true}} for a slider, or bind: {{drag: x}} to "
                f"let the reader move it on the stage."
            )

    drag_params = [p for p in params if (p.get("bind") or {}).get("drag")]
    if len(drag_params) > 1:
        names = ", ".join(str(p.get("id")) for p in drag_params)
        problems.append(
            f"[params] {len(drag_params)} parameters bind drag ({names}); the stage can "
            f"only track one pointer. Fix: keep one dragged parameter and give the others "
            f"bind: {{range: true}}."
        )

    # --- derived -------------------------------------------------------------
    # A piecewise map from one parameter to another quantity. Validated here so
    # a bad table fails the build rather than producing NaN geometry that only
    # shows up as a mark drawn off-canvas.
    derived_names: list[str] = []
    for index, entry in enumerate(content.get("derived") or []):
        where = f"content.derived[{index}]"
        did, src = entry.get("id"), entry.get("from")
        if not did:
            problems.append(f"[derived] {where} has no id, so nothing can reference it.")
            continue
        derived_names.append(str(did))
        if src not in param_ids:
            problems.append(
                f"[derived] {where} ('{did}') reads '{src}', which is not a parameter; "
                f"declared: {_known(param_ids) or 'none'}. Fix: name a parameter."
            )
        stops = entry.get("stops")
        if not isinstance(stops, list) or len(stops) < 2:
            problems.append(
                f"[derived] {where} ('{did}') needs at least two stops to interpolate "
                f"between. Fix: stops: [[0, 40], [1, 120]]."
            )
            continue
        xs = []
        for stop in stops:
            if not (isinstance(stop, (list, tuple)) and len(stop) == 2):
                problems.append(f"[derived] {where} ('{did}') stops must be [x, y] pairs.")
                break
            xs.append(stop[0])
        else:
            if xs != sorted(xs):
                problems.append(
                    f"[derived] {where} ('{did}') stops are not sorted by x: {xs}. "
                    f"Interpolation walks them in order, so an out-of-order table "
                    f"silently returns the wrong value. Fix: sort ascending."
                )

    # --- model ---------------------------------------------------------------
    model = content.get("model") or {}
    use = model.get("use")
    if not use and not model.get("module"):
        problems.append(
            f"[model] '{artifact.id}' declares no model, so the parameters derive nothing. "
            f"Fix: pick one of {_known(model_catalogue)}, or point model.module at a "
            f"project-local JS module."
        )
    elif use:
        if use not in model_catalogue:
            problems.append(
                f"[model] unknown model '{use}'; available: {_known(model_catalogue)}. "
                f"Fix: use one of those, or write model.module for a bespoke relation."
            )
        else:
            declared = model_catalogue[use]
            given = model.get("with") or {}
            missing = [k for k in declared["inputs"] if k not in given]
            if missing:
                help_text = "; ".join(
                    f"{k}: {declared['input_help'][k]}" for k in missing
                )
                problems.append(
                    f"[model] '{use}' needs {_known(declared['inputs'])}; "
                    f"content.model.with is missing {_known(missing)} ({help_text}). "
                    f"Fix: bind each to a parameter id or a constant."
                )
            extra = [k for k in given if k not in declared["inputs"]]
            if extra:
                problems.append(
                    f"[model] '{use}' does not take {_known(extra)}; it takes "
                    f"{_known(declared['inputs'])}. Fix: remove the extra keys, or "
                    f"choose a model that uses them."
                )
            # Derived values are legal model inputs: that is the point of them.
            bindable = param_ids | set(derived_names)
            for key, bound in given.items():
                if isinstance(bound, str) and bound not in bindable:
                    problems.append(
                        f"[model] with.{key} refers to '{bound}', which is neither a "
                        f"parameter nor a derived value; declared: "
                        f"{_known(bindable) or 'none'}. "
                        f"Fix: name one of those, or give a number."
                    )

    scope = set(param_ids) | set(derived_names)
    if use in model_catalogue:
        scope |= set(model_catalogue[use]["outputs"])

    # --- readouts ------------------------------------------------------------
    readouts = content.get("readout") or []
    if not readouts:
        problems.append(
            f"[readout] '{artifact.id}' has no readout, so the figure never says what it "
            f"now reads. Geometry answers what moved; a readout answers what it means. "
            f"Fix: add at least one readout over a model output."
        )
    if len(readouts) > MAX_READOUTS:
        problems.append(
            f"[readout] '{artifact.id}' has {len(readouts)} readouts; the budget is "
            f"{MAX_READOUTS}. Fix: drop {len(readouts) - MAX_READOUTS}, or move the "
            f"detail into the caption."
        )
    leads = [r for r in readouts if r.get("lead")]
    if len(leads) > 1:
        problems.append(
            f"[readout] {len(leads)} readouts are marked lead:; only one can be the "
            f"headline. Fix: keep the one that answers the figure's question."
        )
    for index, readout in enumerate(readouts):
        where = f"content.readout[{index}]"
        if not readout.get("id"):
            problems.append(f"[readout] {where} has no id. Fix: give it a short name.")
        if not readout.get("label"):
            problems.append(f"[readout] {where} has no label. Fix: name what it reports.")
        source = readout.get("of")
        if source is None:
            problems.append(
                f"[readout] {where} has no `of`, so it reports nothing. "
                f"Fix: name a value; available: {_known(scope) or 'none'}."
            )
        elif isinstance(source, str) and source not in scope:
            problems.append(
                f"[readout] {where} reports '{source}', which is neither a parameter nor "
                f"a model output; available: {_known(scope) or 'none'}. "
                f"Fix: name one of those."
            )
        fmt = readout.get("format")
        if fmt and fmt not in known_formats:
            problems.append(
                f"[readout] {where} uses format '{fmt}'; known: {_known(known_formats)}. "
                f"Fix: pick one, or drop the key for the default."
            )
        bands = readout.get("bands")
        if bands is not None:
            if not isinstance(bands, list) or len(bands) < 2:
                problems.append(
                    f"[readout] {where} declares bands but fewer than two, so the label "
                    f"never changes. Fix: give at least two [limit, name] pairs."
                )
            else:
                limits = [b[0] for b in bands if isinstance(b, (list, tuple)) and b]
                if limits != sorted(limits):
                    problems.append(
                        f"[readout] {where} band limits are out of order ({limits}); the "
                        f"first band whose limit exceeds the value wins, so an unsorted "
                        f"list makes later bands unreachable. Fix: sort ascending."
                    )

    # --- marks ---------------------------------------------------------------
    draw = content.get("draw") or []
    if not draw:
        problems.append(
            f"[draw] '{artifact.id}' draws nothing. "
            f"Fix: add marks; available: {_known(mark_catalogue)}."
        )
    for index, mark in enumerate(draw):
        where = f"content.draw[{index}]"
        name = mark.get("mark")
        if name not in mark_catalogue:
            problems.append(
                f"[draw] {where} uses mark '{name}'; available: {_known(mark_catalogue)}. "
                f"Fix: pick one, or point draw.module at a project-local JS module."
            )
            continue
        for key, val in mark.items():
            if key in ("mark", "of") or key in LITERAL_PROPS:
                continue
            for ref in _string_refs(val):
                if ref not in scope and not _looks_literal(ref):
                    problems.append(
                        f"[draw] {where} ({name}) refers to '{ref}' in {key}, which is "
                        f"neither a parameter nor a model output; available: "
                        f"{_known(scope) or 'none'}. Fix: name one of those, or give a "
                        f"number."
                    )
        if name == "intersection":
            refs = mark.get("of") or []
            if len(refs) != 2:
                problems.append(
                    f"[draw] {where} (intersection) needs `of: [i, j]` naming two circle "
                    f"marks by index; got {refs!r}. Fix: give the two indices."
                )
            else:
                for ref in refs:
                    if not isinstance(ref, int) or not 0 <= ref < len(draw):
                        problems.append(
                            f"[draw] {where} (intersection) references mark {ref!r}, which "
                            f"is out of range 0..{len(draw) - 1}. Fix: use the index of a "
                            f"circle mark in content.draw."
                        )
                    elif draw[ref].get("mark") != "circle":
                        problems.append(
                            f"[draw] {where} (intersection) references mark {ref}, which is "
                            f"a '{draw[ref].get('mark')}'. Fix: intersection only works "
                            f"over two circle marks."
                        )

    if any((p.get("bind") or {}).get("drag") for p in params):
        if not any(m.get("mark") == "handle" for m in draw):
            problems.append(
                f"[draw] '{artifact.id}' has a dragged parameter but no handle mark, so "
                f"nothing on the stage looks grabbable. "
                f"Fix: add {{mark: handle, at: [...]}} at the drag point."
            )

    # --- reduction samples ---------------------------------------------------
    samples = content.get("samples") or []
    if len(samples) < MIN_SAMPLES:
        problems.append(
            f"[samples] '{artifact.id}' declares {len(samples)} reduction sample(s); at "
            f"least {MIN_SAMPLES} are needed, because the still is small multiples of "
            f"this component and one panel shows no change. "
            f"Fix: list the positions worth showing, most-different first."
        )
    if len(samples) > MAX_SAMPLES:
        problems.append(
            f"[samples] '{artifact.id}' declares {len(samples)} samples; the budget is "
            f"{MAX_SAMPLES}, past which panel text drops below the legibility floor. "
            f"Fix: drop {len(samples) - MAX_SAMPLES}."
        )
    for index, sample in enumerate(samples):
        assignments = sample.get("set", sample)
        unknown = [k for k in assignments if k not in param_ids and k not in ("id", "label")]
        if unknown:
            problems.append(
                f"[samples] content.samples[{index}] sets {_known(unknown)}, which are not "
                f"parameters; declared: {_known(param_ids) or 'none'}. "
                f"Fix: set parameter ids only."
            )

    return problems


def _string_refs(value: Any) -> list[str]:
    """Names a mark property might resolve against scope."""
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        out: list[str] = []
        for item in value:
            out.extend(_string_refs(item))
        return out
    if isinstance(value, dict) and "ref" in value:
        return _string_refs(value["ref"])
    return []


def _looks_literal(ref: str) -> bool:
    """Token names, format names, and free text are not scope references."""
    return (
        "." in ref  # design tokens: accent.primary, text.secondary
        or " " in ref  # prose, such as a label's text
        or ref.isupper()  # set labels like RETRIEVAL
        or "{" in ref  # an interpolation template, checked at render time
    )


def _validate_canvas(artifact: Artifact) -> list[str]:
    """Checks for a module-backed canvas figure.

    Deliberately thin. The module owns its own rendering, so the spec has little
    to be wrong about; what can be wrong (a missing module, an unresolvable data
    file, a module that reaches the network, a module with no `create`) is caught
    at bundle time by `canvas.py` and `build-module.mjs`, where the error can name
    the file. Repeating those here would mean two places to keep in agreement.
    """
    content = artifact.content or {}
    render = content.get("render") or {}
    problems: list[str] = []

    if not isinstance(render, dict) or not str(render.get("module") or "").strip():
        problems.append(
            f"[render] '{artifact.id}' declares content.render with no module. "
            f"Fix: render: {{module: <name>}}, naming a file in <project>/components/."
        )

    stage = content.get("stage") or {}
    for axis in ("width", "height"):
        if not isinstance(stage.get(axis), (int, float)) or stage.get(axis, 0) <= 0:
            problems.append(
                f"[stage] '{artifact.id}' needs content.stage.{axis} as a positive number "
                f"(got {stage.get(axis)!r}). The stage sets the figure's aspect ratio, "
                f"which is a design decision rather than whatever the container gives it. "
                f"Fix: set stage: {{width: 900, height: 520}}."
            )

    if content.get("params") or content.get("draw"):
        problems.append(
            f"[render] '{artifact.id}' declares content.render together with params or "
            f"draw. A figure is one or the other: declared marks, or a module that "
            f"renders itself.\n"
            f"  Fix: drop content.render to use the declarative kit, or drop params "
            f"and draw and let the module own the figure."
        )

    return problems
