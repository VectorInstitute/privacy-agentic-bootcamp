"""Artifact and project specifications, plus blocking validation."""

from __future__ import annotations

from .errors import ArtifactError

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

ROLES = ("anchor", "support", "transition")
STATUSES = ("build", "planned", "external")
EVIDENCE_STATUSES = ("measured", "sourced", "illustrative")


class SpecError(ArtifactError):
    """Raised when a specification cannot be loaded at all."""


@dataclass
class Evidence:
    status: str
    sources: list[str] = field(default_factory=list)
    note: str = ""


@dataclass
class Artifact:
    id: str
    form: str
    role: str
    status: str
    question: str
    caption: str
    alt: str
    evidence: Evidence
    content: dict[str, Any] = field(default_factory=dict)
    #: None means "whatever the family does by default". Only the families that
    #: have a transformation to show animate at all.
    animate: bool | None = None
    #: A scene may be driven by the reader instead of a clock. One primary
    #: modality per artifact: this replaces the animation, it does not join it.
    interactive: bool = False
    placement_note: str = ""
    #: The project this artifact was loaded from. A canvas figure resolves its
    #: module and its data file relative to this, and the capture needs it too.
    #: Carried on the artifact rather than threaded through six call sites, and
    #: rather than held as module state, which would make one project per process
    #: an invariant in a second place.
    project_root: Path | None = None


@dataclass
class Project:
    root: Path
    manuscript_path: Path
    publication: dict[str, Any]
    artifacts: list[Artifact]
    #: Brand token set. `None` uses BLOG_FIGURES_BRAND, then the default.
    brand: str | None = None
    #: The generative header block, raw. Interpreted by `header.load_header`,
    #: which owns its vocabulary, rather than here: a header is not an artifact
    #: and has no manuscript marker to reconcile against.
    header: dict[str, Any] = field(default_factory=dict)
    #: Device width of every still, in pixels. Layout is fixed in logical
    #: pixels, so this changes resolution, never composition.
    still_width: int = 2000

    #: Where built assets land. Overridden when the same spec is built more than
    #: once, so design variants can sit side by side instead of overwriting each
    #: other.
    output_dir: str = "output"

    @property
    def output_root(self) -> Path:
        return self.root / self.output_dir

    def by_id(self, artifact_id: str) -> Artifact | None:
        for artifact in self.artifacts:
            if artifact.id == artifact_id:
                return artifact
        return None


def _publication(raw: dict[str, Any]) -> dict[str, Any]:
    """Front matter, with every value coerced to a string.

    YAML resolves an unquoted `date: 2026-01-15` to a `datetime.date`, which then
    reaches `json.dump` in the manifest and raises. The catalogue documents that
    exact form, so the documented spelling was the one that crashed; every shipped
    spec happened to use a prose date and missed it.

    Coercing here rather than at each consumer keeps the rule in one place: front
    matter is text that gets printed, not data that gets computed with.
    """
    return {key: ("" if value is None else str(value)) for key, value in raw.items()}


def _artifact_from_mapping(raw: dict[str, Any], index: int, root: Path | None = None) -> Artifact:
    if not isinstance(raw, dict):
        raise SpecError(f"artifacts[{index}] must be a mapping")
    missing = [key for key in ("id", "form") if not raw.get(key)]
    if missing:
        raise SpecError(f"artifacts[{index}] is missing required keys: {', '.join(missing)}")
    evidence_raw = raw.get("evidence") or {}
    evidence = Evidence(
        status=str(evidence_raw.get("status", "illustrative")),
        sources=[str(item) for item in evidence_raw.get("sources", [])],
        note=str(evidence_raw.get("note", "")),
    )
    return Artifact(
        id=str(raw["id"]),
        form=str(raw["form"]),
        role=str(raw.get("role", "support")),
        status=str(raw.get("status", "build")),
        question=str(raw.get("question", "")).strip(),
        caption=str(raw.get("caption", "")).strip(),
        alt=str(raw.get("alt", "")).strip(),
        evidence=evidence,
        content=raw.get("content") or {},
        animate=None if raw.get("animate") is None else bool(raw["animate"]),
        interactive=bool(raw.get("interactive", False)),
        placement_note=str(raw.get("placement_note", "")).strip(),
        project_root=root,
    )


def load_project(spec_path: Path) -> Project:
    if not spec_path.exists():
        raise SpecError(f"spec not found: {spec_path}")
    raw = yaml.safe_load(spec_path.read_text(encoding="utf-8")) or {}
    if not isinstance(raw, dict):
        raise SpecError(f"{spec_path} must contain a YAML mapping")

    root = spec_path.parent
    manuscript_value = str(raw.get("manuscript", "manuscript.md"))
    manuscript_path = Path(manuscript_value)
    if not manuscript_path.is_absolute():
        manuscript_path = root / manuscript_path

    artifacts = [
        _artifact_from_mapping(item, index, root)
        for index, item in enumerate(raw.get("artifacts") or [])
    ]
    if "export" in raw:
        raise SpecError(
            "`export` is retired: review documents are written by blog-handoff from the "
            "asset manifest. Fix: delete the key."
        )
    still_width = raw.get("still_width", 2000)
    if not isinstance(still_width, int) or not 600 <= still_width <= 4000:
        raise SpecError(f"still_width must be an integer from 600 to 4000, got {still_width!r}")
    return Project(
        root=root,
        manuscript_path=manuscript_path,
        publication=_publication(raw.get("publication") or {}),
        artifacts=artifacts,
        brand=raw.get("brand"),
        header=raw.get("header") or {},
        still_width=still_width,
    )


def _is_todo(value: str) -> bool:
    return value.strip().upper().startswith("TODO")


def _strings(value: Any, path: str):
    """Yield (dotted path, string) for every string inside a nested spec value."""
    if isinstance(value, str):
        yield path, value
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from _strings(item, f"{path}.{key}" if path else str(key))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            yield from _strings(item, f"{path}[{index}]")


def validate_project(project: Project, marker_ids: list[str]) -> list[dict[str, str]]:
    """Return blocking findings. An empty list means the project is publishable."""
    from .families import FAMILIES, validate_content

    findings: list[dict[str, str]] = []

    def fail(scope: str, message: str) -> None:
        findings.append({"scope": scope, "message": message})

    if not project.manuscript_path.exists():
        fail("manuscript", f"manuscript not found: {project.manuscript_path}")

    for key in ("title", "date"):
        if not project.publication.get(key):
            fail("publication", f"publication.{key} is required")

    # `plan` scaffolds with TODO strings. They are non-empty, so the required-field
    # checks pass them, and a build would print "TODO caption" under a figure.
    for path, value in _strings(project.publication, "publication"):
        if _is_todo(value):
            fail("publication", f"{path} is still a placeholder: {value!r}")
    for artifact in project.artifacts:
        for path, value in _strings(
            {"caption": artifact.caption, "alt": artifact.alt, "question": artifact.question,
             "content": artifact.content},
            "",
        ):
            if _is_todo(value):
                fail(f"artifact:{artifact.id}", f"{path} is still a placeholder: {value!r}")

    if project.header:
        from .header import HeaderError, load_header

        try:
            load_header(project.header, project.publication)
        except HeaderError as error:
            fail("header", str(error))

    seen: set[str] = set()
    for artifact in project.artifacts:
        scope = f"artifact:{artifact.id}"
        if artifact.id in seen:
            fail(scope, "duplicate artifact id")
        seen.add(artifact.id)

        if artifact.form not in FAMILIES and artifact.status != "planned":
            fail(scope, f"unknown form '{artifact.form}'; known forms: {', '.join(FAMILIES)}")
        if artifact.role not in ROLES:
            fail(scope, f"role must be one of {', '.join(ROLES)}")
        if artifact.status not in STATUSES:
            fail(scope, f"status must be one of {', '.join(STATUSES)}")
        if not artifact.question:
            fail(scope, "question is required: state the reader question the artifact answers")
        if not artifact.caption:
            fail(scope, "caption is required")
        if artifact.status != "planned" and not artifact.alt:
            fail(scope, "alt text is required for any artifact that ships an asset")

        if artifact.evidence.status not in EVIDENCE_STATUSES:
            fail(scope, f"evidence.status must be one of {', '.join(EVIDENCE_STATUSES)}")
        elif artifact.evidence.status in ("measured", "sourced") and not artifact.evidence.sources:
            fail(
                scope, f"evidence.status '{artifact.evidence.status}' requires at least one source"
            )

        if artifact.form in FAMILIES and artifact.status == "build":
            if artifact.animate and not FAMILIES[artifact.form].motion:
                fail(
                    scope,
                    f"form '{artifact.form}' has no transformation to animate; stepping a "
                    "highlight through a static layout is the still played slowly. Ship the "
                    "still plus the interactive component, or move the idea to form 'scene'",
                )
            findings.extend(
                {"scope": scope, "message": message} for message in validate_content(artifact)
            )

    spec_ids = {artifact.id for artifact in project.artifacts}
    for marker_id in marker_ids:
        if marker_id not in spec_ids:
            fail("manuscript", f"manuscript marker '{marker_id}' has no artifact spec")
    for artifact in project.artifacts:
        if artifact.id not in marker_ids and artifact.status != "planned":
            fail(
                f"artifact:{artifact.id}",
                "spec has no matching ARTIFACT marker in the manuscript",
            )
    return findings
