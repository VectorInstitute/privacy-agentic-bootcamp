"""Pages for the discrete-choice forms: `decision-surface` and `stage-flow`.

Python builds the payload and the tokens; `web/kit/choice.js` renders them. The
page inlines that bundle, so it fetches nothing.
"""

from __future__ import annotations

import html
import json

from ..families import (
    EVIDENCE_LABELS,
    _decision_axes,
    _decision_order,
    _slug,
    _stages,
    _title,
)
from ..spec import Artifact
from ..theme import PALETTE, TOKENS, ground_enabled, lattice_data_uri, readable_on, text_safe
from .catalogue import choice_source

_PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<style>
body{margin:0;}
.visually-hidden{position:absolute;width:1px;height:1px;margin:-1px;padding:0;
  overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap;border:0;}
</style>
</head>
<body>
<main>
<h1 class="visually-hidden">__TITLE__</h1>
<artifact-choice data-artifact-choice></artifact-choice>
</main>
<script type="application/json" id="artifact-data">__DATA__</script>
<script type="application/json" id="artifact-tokens">__TOKENS__</script>
<script>__RUNTIME__</script>
</body>
</html>
"""


def _json_for_script(value: object) -> str:
    """JSON that cannot close the script element it sits in."""
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def _payload(artifact: Artifact) -> dict:
    evidence_label = EVIDENCE_LABELS.get(artifact.evidence.status, artifact.evidence.status)
    if artifact.evidence.sources:
        evidence_label += " · " + "; ".join(artifact.evidence.sources)

    base = {
        "id": artifact.id,
        "title": _title(artifact),
        "eyebrow": "",
        "question": artifact.question,
        "evidenceLabel": evidence_label,
    }

    if artifact.form == "decision-surface":
        x_axis, y_axis = _decision_axes(artifact)
        options = []
        for cell in _decision_order(artifact):
            options.append(
                {
                    "id": f"{_slug(cell.get('y'))}--{_slug(cell.get('x'))}",
                    "row": str(cell.get("y")),
                    "column": str(cell.get("x")),
                    "axis": f"{cell.get('y')} · {cell.get('x')}",
                    "headline": str(cell.get("recommendation", "")),
                    "sub": "",
                    "label": f"{y_axis.get('label', '')}: {cell.get('y')} · "
                    f"{x_axis.get('label', '')}: {cell.get('x')}",
                    "body": str(cell.get("rationale", "")),
                    "evidence": str(cell.get("evidence", "")),
                }
            )
        default = artifact.content.get("default") or {}
        default_id = (
            f"{_slug(default.get('y'))}--{_slug(default.get('x'))}" if default else options[0]["id"]
        )
        base.update(
            {
                "layout": "grid",
                "rows": [str(v) for v in y_axis.get("values") or []],
                "columns": [str(v) for v in x_axis.get("values") or []],
                "options": options,
                "defaultState": default_id,
            }
        )
    else:
        options = []
        for index, stage in enumerate(_stages(artifact), start=1):
            options.append(
                {
                    "id": _slug(stage.get("label")),
                    "row": "",
                    "column": "",
                    "headline": f"{index}. {stage.get('label')}",
                    "sub": str(stage.get("meta", "")),
                    "label": str(stage.get("label", "")),
                    "body": str(stage.get("detail") or stage.get("summary", "")),
                    "evidence": "",
                }
            )
        base.update(
            {
                "layout": "stages",
                "rows": [],
                "columns": [],
                "options": options,
                "defaultState": options[0]["id"] if options else "",
            }
        )
    return base


def render_component(artifact: Artifact, text_alternative: str) -> str:
    """Return the self-contained HTML page for a decision-surface or stage-flow."""
    payload = _payload(artifact)
    payload["summary"] = text_alternative
    tokens = {
        "page": TOKENS["surface.page"],
        "card": TOKENS["surface.card"],
        "mutedBg": TOKENS["surface.muted"],
        "text": TOKENS["text.primary"],
        "muted": TOKENS["text.secondary"],
        "rule": TOKENS["line.rule"],
        "accent": TOKENS["accent.primary"],
        "accent2": TOKENS["accent.secondary"],
        # Text and text-bearing fills. The vivid accents are chosen for large
        # areas; as text on white the pink is 3.73:1 and white on the pink is the
        # same, both under the 4.5:1 floor for body-size type.
        "accentText": text_safe("accent.primary"),
        "accent2Text": text_safe("accent.secondary"),
        "focus": PALETTE["blue"],
        "groundA": TOKENS.get("ground.a", TOKENS["surface.page"]),
        "groundB": TOKENS.get("ground.b", TOKENS["surface.page"]),
        "lattice": lattice_data_uri(22) if ground_enabled() else "none",
        "selectedBg": TOKENS["surface.selected"],
        # The brand's inverse text is tried first; white on the brand pink is
        # 3.7:1, so a brand whose selected fill is that light gets dark text.
        "selectedText": readable_on(TOKENS["surface.selected"], TOKENS["text.inverse"]),
    }
    return (
        _PAGE.replace("__TITLE__", html.escape(payload["title"]))
        .replace("__DATA__", _json_for_script(payload))
        .replace("__TOKENS__", _json_for_script(tokens))
        .replace("__RUNTIME__", choice_source())
    )
