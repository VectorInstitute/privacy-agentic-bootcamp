"""Build pipeline: spec and manuscript in, figure assets and the asset manifest out."""

from __future__ import annotations

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from . import __version__
from .families import FAMILIES
from .imaging import contact_sheet, save_motion, save_png
from .component.choice import render_component
from .manuscript import Figure, parse_markers, read_manuscript
from .spec import Artifact, Project

#: 2: paths are relative to the manifest's own directory, the header is listed,
#: and review documents are no longer this skill's output.
MANIFEST_VERSION = 2


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(131072), b""):
            digest.update(block)
    return digest.hexdigest()


def _artifact_dir(project: Project, artifact: Artifact) -> Path:
    return project.output_root / "artifacts" / artifact.id


def _relative(project: Project, path: Path) -> Path:
    try:
        return path.relative_to(project.root)
    except ValueError:
        return path


def _storyboard(frames: list, *, count: int = 8) -> list:
    """Evenly spaced frames for the QA contact sheet; a tweened scene has hundreds."""
    if len(frames) <= count:
        return frames
    step = (len(frames) - 1) / (count - 1)
    return [frames[round(index * step)] for index in range(count)]


def build_artifacts(project: Project, manuscript_text: str) -> dict[str, Figure]:
    """Render every buildable artifact and return figures in document order."""
    figures: dict[str, Figure] = {}
    number = 0
    for marker in parse_markers(manuscript_text):
        artifact = project.by_id(marker.id)
        if artifact is None:
            continue
        if artifact.status != "planned":
            number += 1
        figure = Figure(number=number if artifact.status != "planned" else 0, artifact=artifact)
        family = FAMILIES.get(artifact.form)

        # Only a built artifact has content the family can read; an external
        # one carries asset paths and nothing else.
        if family is not None and artifact.status == "build":
            figure.states = family.states(artifact)
            figure.text_alternative = family.text_alternative(artifact)

        if artifact.status == "build" and family is not None:
            target = _artifact_dir(project, artifact)
            still = save_png(family.still(artifact), target / "still.png")
            figure.assets["still"] = _relative(project, still)

            wants_motion = family.motion and artifact.animate is not False
            if wants_motion and family.svg is not None:
                vector = target / "animation.svg"
                vector.write_text(family.svg(artifact), encoding="utf-8")
                figure.assets["vector"] = _relative(project, vector)
            if wants_motion and family.frames is not None:
                frames = family.frames(artifact)
                if frames:
                    animation = save_motion(frames, target / "animation.webp")
                    figure.assets["animation"] = _relative(project, animation)
                    sheet = contact_sheet(_storyboard(frames))
                    save_png(sheet, project.output_root / "qa" / f"{artifact.id}-frames.png")

            if artifact.form == "scene" and artifact.interactive:
                from . import motion
                from .families import _scene
                from .scene_component import render_scene_component

                component = target / "component.html"
                component.write_text(
                    render_scene_component(
                        artifact, _scene(artifact), artifact.alt or figure.text_alternative
                    ),
                    encoding="utf-8",
                )
                figure.assets["component"] = _relative(project, component)
            elif family.component == "choice":
                component = target / "component.html"
                component.write_text(
                    render_component(artifact, figure.text_alternative), encoding="utf-8"
                )
                figure.assets["component"] = _relative(project, component)
            elif family.component == "kit":
                component = target / "component.html"
                # A component either declares marks or hands rendering to a
                # project module. Both produce the same capture contract, so
                # everything downstream is identical; what differs is whether the
                # figure's claim is a parameter or a form.
                if (artifact.content or {}).get("render"):
                    from .component.canvas import render_canvas_figure

                    html = render_canvas_figure(
                        artifact, artifact.alt or figure.text_alternative, project.root
                    )
                else:
                    from .component.emit import render_kit_component

                    html = render_kit_component(
                        artifact, artifact.alt or figure.text_alternative
                    )
                component.write_text(html, encoding="utf-8")
                figure.assets["component"] = _relative(project, component)

            alt_file = target / "text-alternative.txt"
            alt_file.write_text(figure.text_alternative + "\n", encoding="utf-8")
            figure.assets["text"] = _relative(project, alt_file)

        elif artifact.status == "external":
            for kind, value in (artifact.content.get("assets") or {}).items():
                figure.assets[kind] = Path(str(value))
            text = figure.assets.get("text")
            if text and (project.root / text).exists():
                figure.text_alternative = (project.root / text).read_text(encoding="utf-8").strip()
            else:
                figure.text_alternative = artifact.alt

        figures[artifact.id] = figure
    return figures


def _authoritative(artifact: Artifact, assets: dict) -> str:
    """Which asset the reader is meant to meet first, degraded to what actually shipped."""
    family = FAMILIES.get(artifact.form)
    preferred = family.authoritative if family else "still"
    if preferred == "animation" and not ({"vector", "animation"} & set(assets)):
        return "component" if artifact.interactive and "component" in assets else "still"
    if preferred == "component" and "component" not in assets:
        return "still"
    return preferred


def _from_manifest(manifest_dir: Path, path: Path) -> str:
    return Path(os.path.relpath(path.resolve(), manifest_dir.resolve())).as_posix()


def _asset(manifest_dir: Path, path: Path) -> dict:
    return {
        "path": _from_manifest(manifest_dir, path),
        "sha256": sha256(path) if path.exists() else None,
        "bytes": path.stat().st_size if path.exists() else None,
    }


def write_manifest(
    project: Project, figures: dict[str, Figure], header: dict[str, Path] | None = None
) -> Path:
    """Write `asset-manifest.json`, the contract `blog-handoff` packages from.

    Every path is relative to the manifest's directory, so the output tree can be
    moved or shared as a unit. `schemas/asset-manifest.v2.json` describes it.
    """
    manifest_dir = project.output_root
    manifest_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    for figure in sorted(figures.values(), key=lambda item: (item.number == 0, item.number)):
        artifact = figure.artifact
        assets = {
            kind: _asset(manifest_dir, project.root / relative)
            for kind, relative in figure.assets.items()
        }
        entries.append(
            {
                "id": artifact.id,
                "figure": figure.number or None,
                "form": artifact.form,
                "role": artifact.role,
                "status": artifact.status,
                "question": artifact.question,
                "caption": artifact.caption,
                "alt": artifact.alt,
                "placement_note": artifact.placement_note,
                "evidence": {
                    "status": artifact.evidence.status,
                    "sources": artifact.evidence.sources,
                    "note": artifact.evidence.note,
                },
                "states": figure.states,
                "authoritative": _authoritative(artifact, assets),
                "assets": assets,
            }
        )

    manifest = {
        "manifest_version": MANIFEST_VERSION,
        "generator": f"blog-figures {__version__}",
        "generated": datetime.now(UTC).isoformat(),
        "publication": project.publication,
        "manuscript": _asset(manifest_dir, project.manuscript_path),
        "header": (
            {"assets": {kind: _asset(manifest_dir, path) for kind, path in header.items()}}
            if header else None
        ),
        "artifacts": entries,
    }
    path = manifest_dir / "asset-manifest.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return path


def build_header_asset(project: Project) -> dict[str, Path]:
    """Build the post's generative header, when it declares one.

    Runs before the artifacts because it is the first thing a reviewer sees, and
    because a capture or placement failure is the one most likely to send the
    spec back.
    """
    from .header import build_header, load_header

    header = load_header(project.header, project.publication)
    if header is None:
        return {}
    built = build_header(header, project.output_root / "header")
    return {
        "html": built.html,
        "poster": built.poster,
        "poster_webp": built.poster.with_suffix(".webp"),
        "text": built.text,
    }


def run(project: Project) -> dict[str, Path]:
    manuscript_text = read_manuscript(project.manuscript_path)
    header_assets = build_header_asset(project)
    figures = build_artifacts(project, manuscript_text)
    manifest = write_manifest(project, figures, header_assets)
    return {**{f"header.{k}": v for k, v in header_assets.items()}, "manifest": manifest}
