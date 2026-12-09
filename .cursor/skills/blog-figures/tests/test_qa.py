"""The machine-readable QA report.

This is the surface a smaller model iterates against, so the tests are about
whether a finding is *actionable* from its text alone: does it name the subject,
give the measured value against the budget, quote the offending content, and say
what to do. A report that only says "alt text too short" sends the model back to
guessing.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from PIL import Image

from blog_figures.qa import MIN_ALT_CHARS, MIN_STILL_WIDTH, Report, collect, write_report
from blog_figures.spec import Artifact, Evidence, Project


def make_project(tmp_path: Path, artifacts: list[Artifact]) -> Project:
    manuscript = tmp_path / "draft.md"
    manuscript.write_text("# Draft\n")
    return Project(
        root=tmp_path,
        manuscript_path=manuscript,
        publication={"title": "T", "date": "2026-01-01"},
        artifacts=artifacts,
        # These tests render at logical size; the default 2000 would flag it.
        still_width=1200,
    )


def artifact(**overrides) -> Artifact:
    base = dict(
        id="fig",
        form="stage-flow",
        role="support",
        status="build",
        question="What are the stages?",
        caption="A caption.",
        alt="A" * 200,
        evidence=Evidence(status="illustrative"),
        content={"stages": [{"label": "One", "summary": "First"},
                            {"label": "Two", "summary": "Second"}]},
    )
    base.update(overrides)
    return Artifact(**base)


def place_still(project: Project, artifact_id: str, width: int = 1200, height: int = 600) -> None:
    target = project.output_root / "artifacts" / artifact_id
    target.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (width, height), (255, 255, 255)).save(target / "still.png")


# ------------------------------------------------------------------ structure


def test_a_missing_output_directory_says_to_build_first(tmp_path):
    project = make_project(tmp_path, [artifact()])
    report = collect(project, run_browser=False)
    assert report.errors
    assert "blog-figures build" in report.errors[0].message


def test_a_clean_project_reports_no_findings(tmp_path):
    project = make_project(tmp_path, [artifact()])
    place_still(project, "fig")
    report = collect(project, run_browser=False)
    assert report.findings == []


def test_planned_artifacts_are_listed_but_not_checked(tmp_path):
    """A planned artifact reserves a position and ships nothing; it cannot fail."""
    project = make_project(tmp_path, [artifact(status="planned", alt="")])
    project.output_root.mkdir(parents=True)
    report = collect(project, run_browser=False)
    assert report.findings == []
    assert report.artifacts == [{"id": "fig", "status": "planned"}]


# ------------------------------------------------------------------- findings


def test_a_missing_still_is_an_error_that_explains_why_it_matters(tmp_path):
    project = make_project(tmp_path, [artifact()])
    project.output_root.mkdir(parents=True)
    report = collect(project, run_browser=False)
    message = "\n".join(f.message for f in report.errors)
    assert "still" in message
    assert "DOCX" in message and "strips scripts" in message


def test_short_alt_text_quotes_it_and_names_the_budget(tmp_path):
    """The finding has to carry everything needed to rewrite the alt text."""
    project = make_project(tmp_path, [artifact(alt="Two circles.")])
    place_still(project, "fig")
    report = collect(project, run_browser=False)
    finding = next(f for f in report.findings if f.category == "alt")
    assert "12 characters" in finding.message
    assert str(MIN_ALT_CHARS) in finding.message
    assert '"Two circles."' in finding.message
    assert "What are the stages?" in finding.message, "echo the question it must answer"
    assert "Fix:" in finding.message


def test_missing_alt_text_is_an_error_not_a_warning(tmp_path):
    project = make_project(tmp_path, [artifact(alt="")])
    place_still(project, "fig")
    report = collect(project, run_browser=False)
    assert any(f.category == "alt" and f.level == "error" for f in report.findings)


def test_a_low_resolution_still_names_the_threshold(tmp_path):
    project = make_project(tmp_path, [artifact()])
    place_still(project, "fig", width=600)
    report = collect(project, run_browser=False)
    finding = next(f for f in report.findings if f.category == "resolution")
    assert "600px" in finding.message
    assert str(MIN_STILL_WIDTH) in finding.message
    assert finding.level == "warn"


def test_a_measured_claim_without_sources_is_an_error(tmp_path):
    project = make_project(
        tmp_path, [artifact(evidence=Evidence(status="measured", sources=[]))]
    )
    place_still(project, "fig")
    report = collect(project, run_browser=False)
    finding = next(f for f in report.findings if f.category == "evidence")
    assert finding.level == "error"
    assert "illustrative" in finding.message, "offer the honest alternative"


# --------------------------------------------------------------------- output


def test_the_report_is_written_in_both_forms(tmp_path):
    project = make_project(tmp_path, [artifact(alt="Short.")])
    place_still(project, "fig")
    report = collect(project, run_browser=False)
    written = write_report(project, report)

    assert written["markdown"].exists() and written["json"].exists()
    data = json.loads(written["json"].read_text())
    assert data["summary"]["warnings"] >= 1
    assert data["findings"][0]["category"] == "alt"

    markdown = written["markdown"].read_text()
    assert "# QA report" in markdown
    assert "Short." in markdown, "the offending content must survive into the Markdown"
    assert "| id | form |" in markdown


def test_a_clean_report_still_tells_the_reader_to_look(tmp_path):
    """Measurable-clean is not the same as right, and the report has to say so."""
    project = make_project(tmp_path, [artifact()])
    place_still(project, "fig")
    written = write_report(project, collect(project, run_browser=False))
    markdown = written["markdown"].read_text()
    assert "Clean." in markdown
    assert "measurably fine and still wrong" in markdown


def test_errors_and_warnings_are_separated(tmp_path):
    report = Report()
    report.add("error", "a", "alt", "bad")
    report.add("warn", "b", "resolution", "meh")
    assert len(report.errors) == 1 and len(report.warnings) == 1
