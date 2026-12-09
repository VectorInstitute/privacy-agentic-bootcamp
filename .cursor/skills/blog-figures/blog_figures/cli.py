"""Command line interface."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

import yaml

from . import __version__
from .component.catalogue import WEB_ROOT
from .families import FAMILIES
from . import plugins, theme
from .manuscript import marker_ids as manuscript_marker_ids
from .manuscript import parse_markers, read_manuscript
from .pipeline import run
from .errors import ArtifactError
from .spec import SpecError, load_project, validate_project
from .theme import font_path

CONTENT_TEMPLATES: dict[str, dict] = {
    "decision-surface": {
        "title": "TODO short title",
        "axes": {
            "x": {"label": "TODO x axis", "values": ["TODO", "TODO"]},
            "y": {"label": "TODO y axis", "values": ["TODO", "TODO"]},
        },
        "cells": [
            {
                "x": "TODO",
                "y": "TODO",
                "recommendation": "TODO",
                "rationale": "TODO",
                "evidence": "",
            }
        ],
        "default": {"x": "TODO", "y": "TODO"},
    },
    "stage-flow": {
        "title": "TODO short title",
        "stages": [
            {"label": "TODO", "summary": "TODO", "detail": "TODO", "meta": ""},
            {"label": "TODO", "summary": "TODO", "detail": "TODO", "meta": ""},
        ],
    },
    "comparison-callback": {
        "title": "TODO short title",
        "measures": [
            {
                "label": "TODO",
                "before": {"label": "TODO", "value": 0, "display": ""},
                "after": {"label": "TODO", "value": 0, "display": ""},
                "delta": "",
            }
        ],
        "notes": [],
    },
    "scene": {
        "title": "TODO short title",
        "template": "overlap-continuum",
        "circles": {
            "a": {"label": "TODO", "short": "A", "sublabel": "", "fill": "accent.support"},
            "b": {"label": "TODO", "short": "B", "sublabel": "", "fill": "accent.primary"},
        },
        "stages": [
            {"label": "TODO", "overlap": 0.05, "caption": "TODO", "note": ""},
            {"label": "TODO", "overlap": 1.0, "caption": "TODO", "note": ""},
        ],
    },
}


def _web_doctor() -> list[tuple[str, bool, str]]:
    import json as _json
    import subprocess

    if not (WEB_ROOT / "node_modules").is_dir():
        return [("browser layer", False, f"not installed (cd {WEB_ROOT} && npm install)")]
    try:
        result = subprocess.run(
            ["node", "scripts/doctor.mjs"],
            cwd=WEB_ROOT,
            capture_output=True,
            text=True,
            timeout=120,
        )
        report = _json.loads(result.stdout or "{}")
    except Exception as error:  # pragma: no cover - environment dependent
        return [("browser layer", False, str(error))]
    rows = [("browser layer node", True, report.get("node", "?"))]
    rows += [
        (f"browser layer {c['name']}", bool(c["ok"]), str(c["detail"]))
        for c in report.get("checks", [])
    ]
    return rows


def _doctor() -> int:
    checks: list[tuple[str, bool, str]] = []

    print("checking the browser layer (Node, Playwright, Chromium; up to two minutes) ...",
          flush=True)
    checks.append(("node on PATH", shutil.which("node") is not None,
                   shutil.which("node") or "not found; install Node 20 or later"))
    checks.extend(_web_doctor())
    bundles = [WEB_ROOT / "kit" / "dist" / f"{name}.bundle.js" for name in ("kit", "header", "canvas", "choice")]
    missing = [b.name for b in bundles if not b.exists()]
    checks.append((
        "kit bundles built", not missing,
        "kit, header, canvas, choice" if not missing
        else f"missing {', '.join(missing)} (cd {WEB_ROOT} && node kit/build.mjs)",
    ))

    for module in ("PIL", "yaml", "docx", "mistune"):
        try:
            __import__(module)
            checks.append((f"python module {module}", True, "available"))
        except ImportError as error:  # pragma: no cover - environment dependent
            checks.append((f"python module {module}", False, str(error)))

    try:
        from PIL import features

        checks.append(("Pillow WebP support", features.check("webp"), "animated reductions"))
    except Exception as error:  # pragma: no cover - environment dependent
        checks.append(("Pillow WebP support", False, str(error)))

    regular = font_path()
    bold = font_path(bold=True)
    checks.append(("brand-compatible regular font", regular is not None, str(regular)))
    checks.append(("brand-compatible bold font", bold is not None, str(bold)))

    optional = {tool: shutil.which(tool) for tool in ("img2webp", "cwebp")}
    for tool, location in optional.items():
        checks.append((f"optional {tool}", True, location or "not installed (not required)"))

    print(f"blog-figures {__version__}")
    failures = 0
    for name, ok, detail in checks:
        marker = "ok  " if ok else "FAIL"
        if not ok:
            failures += 1
        print(f"  [{marker}] {name}: {detail}")
    if failures:
        print(f"\n{failures} required check(s) failed.")
    return 1 if failures else 0


def _plan(manuscript: Path, output: Path) -> int:
    text = read_manuscript(manuscript)
    markers = parse_markers(text)
    if not markers:
        print(f"no ARTIFACT markers found in {manuscript}", file=sys.stderr)
        return 1

    artifacts = []
    for marker in markers:
        form = marker.fields.get("form", "stage-flow")
        artifacts.append(
            {
                "id": marker.id,
                "form": form,
                "role": marker.fields.get("role", "support"),
                "status": marker.fields.get("status", "build"),
                "question": marker.fields.get("question", ""),
                "caption": marker.fields.get("caption", "TODO caption"),
                "alt": marker.fields.get("alt", "TODO alt text"),
                "evidence": {"status": "illustrative", "sources": []},
                "placement_note": marker.description,
                "content": CONTENT_TEMPLATES.get(form, {"title": "TODO"}),
            }
        )

    try:
        relative = manuscript.resolve().relative_to(output.resolve().parent).as_posix()
    except ValueError:
        relative = str(manuscript.resolve())

    payload = {
        "manuscript": relative,
        "publication": {
            "title": "TODO title",
            "date": "TODO date",
            "category": "AI Engineering",
            "byline": "",
        },
        "artifacts": artifacts,
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        yaml.safe_dump(payload, sort_keys=False, width=88, allow_unicode=True), encoding="utf-8"
    )
    print(f"wrote {output} with {len(artifacts)} artifact stub(s)")
    print("Fill in caption, alt, evidence, and content, then run `validate`.")
    return 0


def _load(spec_path: Path):
    project = load_project(spec_path)
    # The brand and any project-local templates have to be in place before
    # anything reads a token or resolves a template name.
    theme.load_brand(project.brand)
    theme.set_still_width(project.still_width)
    plugins.register(project.root)
    marker_ids: list[str] = []
    if project.manuscript_path.exists():
        marker_ids = manuscript_marker_ids(read_manuscript(project.manuscript_path))
    return project, marker_ids


def _validate(spec_path: Path) -> int:
    project, marker_ids = _load(spec_path)
    findings = validate_project(project, marker_ids)
    if not findings:
        print(
            f"ok: {len(project.artifacts)} artifact(s) validated against {project.manuscript_path.name}"
        )
        return 0
    print(f"{len(findings)} blocking finding(s):", file=sys.stderr)
    for finding in findings:
        print(f"  [{finding['scope']}] {finding['message']}", file=sys.stderr)
    return 1


def _report_summary(report, written) -> None:
    print(
        f"  qa report: {written['markdown']}  "
        f"({len(report.errors)} error(s), {len(report.warnings)} warning(s))"
    )
    if report.errors:
        print("  READ THE REPORT. Errors block publication.")


def _build(spec_path: Path, *, strict: bool = False) -> int:
    project, marker_ids = _load(spec_path)
    findings = validate_project(project, marker_ids)
    if findings:
        print(f"{len(findings)} blocking finding(s); nothing was built:", file=sys.stderr)
        for finding in findings:
            print(f"  [{finding['scope']}] {finding['message']}", file=sys.stderr)
        return 1

    outputs = run(project)
    print(f"blog-figures {__version__}")
    for name, path in outputs.items():
        print(f"  {name}: {path}")

    # `validate` checks the spec; QA checks what the spec rendered into, and only
    # it can see a still that came out 400px wide. The report is always written,
    # so the next step never reads a stale one; `--strict` decides the exit code.
    from .qa import collect, write_report

    report = collect(project)
    written = write_report(project, report)
    _report_summary(report, written)
    manifest = outputs["manifest"]
    print(f"Next: read the report and the contact sheet, then "
          f"`blog-handoff package {manifest}`.")
    if report.errors and strict:
        return 1
    return 0


#: The interaction ladder. Naming the rung before choosing the geometry is what
#: stops each article from growing a template named after its own figure.
LADDER = {
    0: ("nothing", "a settled fact, a measured result — most figures stop here"),
    1: ("attention", '"first ... then ... finally"'),
    2: ("a comparison", '"before and after", "A versus B"'),
    3: ("a continuous parameter", '"as one grows", "beyond a point", forces that trade'),
    4: ("their own situation", '"it depends on your corpus"'),
    5: ("an input", '"try a query like ..."'),
}


def _inspect(spec_path: Path | None) -> int:
    """Print everything a spec is allowed to say.

    Without this an agent writing a spec has to read the source to discover the
    vocabulary, which is how specs end up copied from whatever article came last.
    """
    from . import motion, plugins, theme
    from .families import FAMILIES

    local: list[str] = []
    if spec_path is not None:
        project, _ = _load(spec_path)
        local = plugins.register(project.root)

    print(f"blog-figures {__version__}   brand: {theme.ACTIVE_BRAND}")

    print()
    print("INTERACTION LADDER  (choose the rung from the claim, then draw the geometry)")
    for rung, (brings, signal) in LADDER.items():
        print(f"  {rung}  reader brings {brings:24} {signal}")

    print()
    print("FAMILIES")
    for name, family in sorted(FAMILIES.items()):
        modes = ["still"]
        if family.motion:
            modes.append("animation")
        if family.component is not None:
            modes.append("interactive")
        print(
            f"  {name:22} {'+'.join(modes):28} "
            f"authoritative: {family.authoritative:11} max rung: {family.max_rung}"
        )

    print()
    print("SCENE TEMPLATES")
    for name in sorted(motion.TEMPLATES):
        origin = "project" if name in local else "built-in"
        print(f"  {name:22} [{origin}]")
        keys = motion.template_keys(name)
        if keys:
            print(f"  {'':22} {keys}")
    print(f"  (or omit `template` and declare `actors` and `beats` directly)")

    print()
    print("MODELS  (form: component)")
    try:
        from .component.catalogue import marks as kit_marks
        from .component.catalogue import models as kit_models

        for name, model in sorted(kit_models().items()):
            print(f"  {name:22} {model['summary']}")
            print(f"  {'':22} in:  {', '.join(model['inputs'])}")
            print(f"  {'':22} out: {', '.join(model['outputs'])}")
        print()
        print("MARKS  (form: component)")
        for name, mark in sorted(kit_marks().items()):
            print(f"  {name:22} {mark['summary']}")
            print(f"  {'':22} {', '.join(mark['props'])}")
        print()
        print("BINDINGS")
        print(f"  {'drag':22} x | y — the reader drags the stage; one per component")
        print(f"  {'range':22} true — renders a slider")
        print(f"  {'keys':22} {{step, coarse}} — arrow-key increments")
        print()
        print("HEADER MOTIFS  (indexed by the shape of the seed data)")
        from .header import KNOWN_REACTIONS, _motifs

        catalogue = _motifs()
        for name, meta in sorted(catalogue["motifs"].items()):
            print(f"  {name:22} {meta['summary']}")
            print(f"  {'':22} use for {meta['shape']}")
        print()
        print("HEADER REACTIONS")
        for name in KNOWN_REACTIONS:
            print(f"  {name:22} {catalogue['reactions'].get(name, 'no pointer response')}")
        print()
        print("HEADER TARGETS")
        for name, needs in catalogue["shapes"].items():
            print(f"  {name:22} {needs}")
        for title, key in (("HEADER FORCES", "forces"), ("HEADER OVERLAYS", "overlays")):
            print()
            print(title)
            for name, meta in catalogue[key].items():
                print(f"  {name:22} {meta['summary']}")
                print(f"  {'':22} keys: {meta['keys']}")
    except Exception as error:  # pragma: no cover - environment dependent
        print(f"  (browser layer unavailable, so the kit vocabulary cannot be listed)")
        print(f"  {error}")

    print()
    print("ACTOR KINDS")
    for kind, props in motion.ACTOR_PROPS.items():
        print(f"  {kind:22} {props}")
    print(f"  {'every kind':22} layer (stage|rail|panel), panel {{hide,text,size,max_width}}")

    print()
    print(f"ANIMATES   {', '.join(motion.ANIMATABLE)}")
    print(f"EASINGS    {', '.join(motion.EASINGS)}")
    print(f"LIMITS     six beats max; panel text floor {motion.PANEL_MIN_TEXT_PX}px on the canvas")

    print()
    print("DESIGN TOKENS")
    for token_name in sorted(theme.TOKENS):
        print(f"  {token_name:22} {theme.TOKENS[token_name]}")
    return 0


def _capture_components(project, sheet_dir: Path) -> list[tuple[str, Path]]:
    """Screenshot every component.html in a real browser. Returns caption/path pairs."""
    import subprocess

    if not (WEB_ROOT / "node_modules").is_dir():
        return []
    captured: list[tuple[str, Path]] = []
    for artifact in project.artifacts:
        component = project.output_root / "artifacts" / artifact.id / "component.html"
        if not component.exists():
            continue
        shot = sheet_dir / f"{artifact.id}-component.png"
        shot.parent.mkdir(parents=True, exist_ok=True)
        result = subprocess.run(
            [
                "node", "scripts/capture.mjs",
                "--in", str(component.resolve()),
                "--out", str(shot.resolve()),
            ],
            cwd=WEB_ROOT,
            capture_output=True,
            text=True,
            timeout=180,
        )
        note = "as rendered in Chromium"
        if result.returncode:
            lines = (result.stdout or result.stderr).strip().splitlines()
            note = "PROBLEMS: " + (lines[-1][:90] if lines else f"exit {result.returncode}, no output")
        if shot.exists():
            captured.append((f"{artifact.id}  [component, {note}]", shot))
    return captured


def _render_qa(spec_path: Path) -> int:
    """One image showing every artifact as it will be embedded.

    The stills already exist in `output/artifacts/`, but reviewing them means
    opening N files. A single sheet is a thing an agent or a person will actually
    look at, which is the whole point of the step.
    """
    from PIL import Image, ImageDraw

    from .imaging import draw_text_block

    project, _ = _load(spec_path)
    sheet_dir = project.output_root / "qa"

    # Components are HTML that Pillow never sees. Without a browser pass, nothing
    # verifies they render at all, let alone that they stay off the network.
    captured = _capture_components(project, sheet_dir)

    stills: list[tuple[str, Path]] = []
    for artifact in project.artifacts:
        still = project.output_root / "artifacts" / artifact.id / "still.png"
        if still.exists():
            stills.append((f"{artifact.id}  [{artifact.form}/{artifact.role}]", still))
    if not stills:
        print("nothing to review; run `blog-figures build` first", file=sys.stderr)
        return 1

    stills.extend(captured)

    # The contact sheet is for a person. The report is for whatever is driving
    # the skill, which increasingly cannot read a PNG.
    from .qa import collect, write_report

    report = collect(project)
    written = write_report(project, report)

    width, pad, label_h = 900, 24, 34
    tiles = []
    for caption, path in stills:
        image = Image.open(path).convert("RGB")
        scaled = image.resize((width, max(1, round(image.height * width / image.width))))
        tiles.append((caption, scaled))

    height = pad + sum(label_h + tile.height + pad for _, tile in tiles)
    sheet = Image.new("RGB", (width + 2 * pad, height), (255, 255, 255))
    draw = ImageDraw.Draw(sheet)
    y = pad
    for caption, tile in tiles:
        draw_text_block(draw, caption, xy=(pad, y), max_width=width, size=20, bold=True)
        y += label_h
        sheet.paste(tile, (pad, y))
        draw.rectangle((pad, y, pad + width - 1, y + tile.height - 1), outline=(216, 216, 216))
        y += tile.height + pad

    sheet_dir.mkdir(parents=True, exist_ok=True)
    out = sheet_dir / "contact-sheet.png"
    sheet.save(out)
    print(f"blog-figures {__version__}")
    print(f"  contact sheet: {out}  ({len(tiles)} artifact(s))")
    print()
    print("READ this image before handing anything over.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="blog-figures",
        description="Design and build the figures and header for an existing manuscript.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("doctor", help="check the local environment")


    plan = subparsers.add_parser("plan", help="scaffold artifact specs from manuscript markers")
    plan.add_argument("--manuscript", required=True, type=Path)
    plan.add_argument("--out", required=True, type=Path)

    validate = subparsers.add_parser("validate", help="run blocking checks on a spec")
    validate.add_argument("spec", type=Path)

    inspect = subparsers.add_parser(
        "inspect", help="print the spec vocabulary: families, templates, actors, tokens"
    )
    inspect.add_argument("spec", type=Path, nargs="?", help="include this project's templates")

    subparsers.add_parser(
        "render-qa", help="build one contact sheet of every artifact still, for review"
    ).add_argument("spec", type=Path)

    build = subparsers.add_parser(
        "build", help="render every figure and the header, write the manifest, and run QA"
    )
    build.add_argument("spec", type=Path)
    build.add_argument(
        "--strict",
        action="store_true",
        help="exit non-zero when QA reports any error-level finding",
    )

    args = parser.parse_args(argv)

    try:
        if args.command == "doctor":
            return _doctor()
        if args.command == "plan":
            return _plan(args.manuscript, args.out)
        if args.command == "validate":
            return _validate(args.spec)
        if args.command == "build":
            return _build(args.spec, strict=getattr(args, "strict", False))
        if args.command == "inspect":
            return _inspect(args.spec)
        if args.command == "render-qa":
            return _render_qa(args.spec)
    except ArtifactError as error:
        label = "spec error" if isinstance(error, SpecError) else type(error).__name__
        print(f"{label}: {error}", file=sys.stderr)
        return 1
    except FileNotFoundError as error:
        print(f"missing file: {error.filename or error}", file=sys.stderr)
        print("  Fix: check the spec path and the files it names.", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
