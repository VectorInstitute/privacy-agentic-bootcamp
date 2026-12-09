"""Machine-readable QA.

`render-qa` has always produced a contact sheet, and `SKILL.md` step 9 says to
read it. That works when the agent driving the skill can look at a PNG and judge
it. It does not work when the harness has to carry more of the judgement, which
is the situation with a smaller on-prem model in the loop.

So the loop closes on text. `report.md` is written for the driving model and
`report.json` for anything programmatic; the contact sheet stays, for humans.

Every finding follows the house formula, the one the vector-slides validators
established: category, subject, the measured value against the budget with the
target computed rather than left as an exercise, the offending content quoted,
and named ways to fix it. A finding that does not say what to do is a finding
that turns into guesswork.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path

from PIL import Image

from .families import FAMILIES, effective_docx_pt, legibility_findings
from .spec import Project

REPORT_VERSION = 1

#: A figure's alt text has to answer the figure's own question. Below this it is
#: a label rather than an alternative, and a screen-reader user gets nothing.
MIN_ALT_CHARS = 80

#: Stills are dropped into the review DOCX at ~6.2 inches. Under this width the
#: figure is being upscaled there, which looks like a rendering fault.
MIN_STILL_WIDTH = 1000


@dataclass
class Finding:
    level: str  # error | warn | info
    scope: str
    category: str
    message: str

    def line(self) -> str:
        return f"[{self.category}] {self.scope}: {self.message}"


@dataclass
class Report:
    version: int = REPORT_VERSION
    project: str = ""
    findings: list[Finding] = field(default_factory=list)
    artifacts: list[dict] = field(default_factory=list)

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.level == "error"]

    @property
    def warnings(self) -> list[Finding]:
        return [f for f in self.findings if f.level == "warn"]

    def add(self, level: str, scope: str, category: str, message: str) -> None:
        self.findings.append(Finding(level, scope, category, message))


def _run_node(script: str, args: list[str], cwd: Path) -> dict | None:
    try:
        result = subprocess.run(
            ["node", f"scripts/{script}", *args],
            cwd=cwd, capture_output=True, text=True, timeout=300,
        )
        return json.loads(result.stdout or "{}")
    except (json.JSONDecodeError, OSError, subprocess.TimeoutExpired):
        return None


def collect(project: Project, *, run_browser: bool = True) -> Report:
    """Inspect everything `build` produced and report what is wrong with it."""
    from .component.catalogue import WEB_ROOT

    report = Report(project=str(project.root))
    output = project.output_root

    if not output.exists():
        report.add(
            "error", "project", "build",
            f"no output directory at {output}. Fix: run `blog-figures build` first.",
        )
        return report

    for artifact in project.artifacts:
        scope = artifact.id
        if artifact.status == "planned":
            report.artifacts.append({"id": artifact.id, "status": "planned"})
            continue

        entry: dict = {"id": artifact.id, "form": artifact.form, "status": artifact.status}
        target = output / "artifacts" / artifact.id

        # --- the still, which is what survives everywhere else --------------
        still = target / "still.png"
        if artifact.status == "external":
            declared = (artifact.content.get("assets") or {}).get("still")
            still = project.root / str(declared) if declared else still
        if not still.exists():
            report.add(
                "error", scope, "asset",
                f"no still.png was produced. Every artifact reduces to a still; it is what "
                f"the DOCX, the PDF, and a CMS that strips scripts all fall back to. "
                f"Fix: re-run build and read the error it printed for this artifact.",
            )
        else:
            with Image.open(still) as image:
                entry["still"] = {"width": image.width, "height": image.height}
                if image.width < MIN_STILL_WIDTH:
                    report.add(
                        "warn", scope, "resolution",
                        f"the still is {image.width}px wide; below {MIN_STILL_WIDTH}px it is "
                        f"upscaled in the review document, which reads as a rendering fault. "
                        f"Fix: raise the canvas width, or drop a panel so each is larger.",
                    )
                elif image.width < round(project.still_width * 0.95):
                    report.add(
                        "warn", scope, "resolution",
                        f"the still is {image.width}px wide and the spec asks for "
                        f"{project.still_width}px (still_width), so click-to-expand shows "
                        f"less detail than intended. Fix: check how this family sizes its "
                        f"canvas.",
                    )

        # --- text alternative ------------------------------------------------
        alt = (artifact.alt or "").strip()
        if not alt:
            report.add(
                "error", scope, "alt",
                "no alt text. Fix: describe what the figure shows, well enough that the "
                "artifact's own question is answered without seeing it.",
            )
        elif len(alt) < MIN_ALT_CHARS:
            report.add(
                "warn", scope, "alt",
                f"alt text is {len(alt)} characters, under the {MIN_ALT_CHARS} it takes to "
                f'answer "{artifact.question or "the figure\'s question"}". '
                f"Quoted: \"{alt}\". "
                f"Fix: say what the figure shows and what it means, not just what it is.",
            )
        entry["alt_chars"] = len(alt)

        # --- evidence --------------------------------------------------------
        if artifact.evidence.status in ("measured", "sourced") and not artifact.evidence.sources:
            report.add(
                "error", scope, "evidence",
                f"evidence.status is '{artifact.evidence.status}' with no sources. A figure "
                f"that claims measurement has to say where the numbers came from. "
                f"Fix: list evidence.sources, or set status to 'illustrative'.",
            )

        # --- family-declared legibility ---------------------------------------
        family = FAMILIES.get(artifact.form)
        if family is not None and artifact.status == "build":
            for problem in family.validate(artifact):
                report.add("error", scope, "spec", problem)

        # --- the component, driven in a real browser --------------------------
        component = target / "component.html"
        if component.exists():
            entry["component"] = True
            if run_browser and (WEB_ROOT / "node_modules").is_dir():
                a11y = _run_node("a11y.mjs", ["--in", str(component.resolve())], WEB_ROOT)
                if a11y is None:
                    report.add(
                        "warn", scope, "a11y",
                        "the accessibility pass could not run. "
                        f"Fix: cd {WEB_ROOT} && npm install, then re-run render-qa.",
                    )
                else:
                    entry["a11y"] = {
                        "violations": len(a11y.get("violations", [])),
                        "focusables": a11y.get("focusables"),
                    }
                    for violation in a11y.get("violations", []):
                        level = "error" if violation.get("impact") in ("critical", "serious") else "warn"
                        nodes = "; ".join(violation.get("nodes", [])[:2])
                        report.add(
                            level, scope, "a11y",
                            f"{violation['id']} ({violation.get('impact')}): "
                            f"{violation.get('help')}. Offending markup: {nodes}. "
                            f"Fix: see https://dequeuniversity.com/rules/axe/4.10/"
                            f"{violation['id']}",
                        )
                    for problem in a11y.get("problems", []):
                        report.add("error", scope, "keyboard", problem)

        report.artifacts.append(entry)

    # --- the header ---------------------------------------------------------
    header_dir = output / "header"
    if header_dir.exists():
        if not (header_dir / "poster.png").exists():
            report.add(
                "error", "header", "asset",
                "no poster.png, so a reader with prefers-reduced-motion gets nothing. "
                "Fix: re-run build.",
            )

    return report


def write_report(project: Project, report: Report) -> dict[str, Path]:
    """Write report.json and report.md. The Markdown is the one to read."""
    qa_dir = project.output_root / "qa"
    qa_dir.mkdir(parents=True, exist_ok=True)

    json_path = qa_dir / "report.json"
    json_path.write_text(
        json.dumps(
            {
                "version": report.version,
                "project": report.project,
                "summary": {
                    "errors": len(report.errors),
                    "warnings": len(report.warnings),
                    "artifacts": len(report.artifacts),
                },
                "findings": [asdict(f) for f in report.findings],
                "artifacts": report.artifacts,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )

    lines = ["# QA report", ""]
    if not report.findings:
        lines += [
            f"**Clean.** {len(report.artifacts)} artifact(s) checked, nothing to fix.",
            "",
            "Read `contact-sheet.png` before sending anything onward: this report checks "
            "what can be measured, and a figure can be measurably fine and still wrong.",
            "",
        ]
    else:
        lines += [
            f"**{len(report.errors)} error(s), {len(report.warnings)} warning(s)** "
            f"across {len(report.artifacts)} artifact(s).",
            "",
            "Fix every error before shipping. Each finding names what is wrong, what the "
            "budget is, and how to fix it.",
            "",
        ]
        for level, title in (("error", "Errors"), ("warn", "Warnings")):
            group = [f for f in report.findings if f.level == level]
            if not group:
                continue
            lines += [f"## {title}", ""]
            for finding in group:
                lines += [f"- **{finding.scope}** [{finding.category}]", ""]
                for part in finding.message.split("\n"):
                    lines.append(f"  {part.strip()}")
                lines.append("")

    lines += ["## Artifacts", "", "| id | form | still | alt chars | component |",
              "| --- | --- | --- | --- | --- |"]
    for entry in report.artifacts:
        still = entry.get("still")
        size = f"{still['width']}x{still['height']}" if still else "-"
        lines.append(
            f"| {entry['id']} | {entry.get('form', '-')} | {size} | "
            f"{entry.get('alt_chars', '-')} | {'yes' if entry.get('component') else 'no'} |"
        )
    lines.append("")

    md_path = qa_dir / "report.md"
    md_path.write_text("\n".join(lines), encoding="utf-8")
    return {"json": json_path, "markdown": md_path}


__all__ = ["Finding", "Report", "collect", "write_report", "MIN_ALT_CHARS", "MIN_STILL_WIDTH"]
