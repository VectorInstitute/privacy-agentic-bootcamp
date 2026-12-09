"""The command line as an agent meets it: exit codes and messages, never tracebacks.

An agent driving the skill reads stderr and the exit status. A traceback or a
zero exit on failure sends it down the wrong path, so these tests pin both.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from blog_figures import theme
from blog_figures.cli import main

DRAFT = """# Fixture

Some prose.

<!-- ARTIFACT: before-after
role: support
form: comparison-callback
-->

More prose.
"""

SPEC = """manuscript: draft.md
publication:
  title: {title}
  date: 2026-10-06
artifacts:
  - id: before-after
    form: comparison-callback
    role: support
    status: build
    question: What changed?
    caption: {caption}
    alt: >-
      Two bars per measure, before and after. Accuracy rises from forty to
      fifty-five percent once the second index is added.
    evidence: {{status: illustrative}}
    content:
      title: What the second index changed
      measures:
        - label: Answer accuracy
          before: {{label: Baseline, value: 40, display: 40%}}
          after: {{label: With structure, value: 55, display: 55%}}
"""


@pytest.fixture(autouse=True)
def _restore_brand():
    yield
    theme.load_brand(theme.DEFAULT_BRAND)
    theme.set_still_width(None)


def _project(tmp_path: Path, *, title="CLI fixture", caption="Accuracy before and after.",
             extra="") -> Path:
    (tmp_path / "draft.md").write_text(DRAFT, encoding="utf-8")
    spec = tmp_path / "artifacts.yaml"
    spec.write_text(SPEC.format(title=title, caption=caption) + extra, encoding="utf-8")
    return spec


def test_validate_passes_a_clean_spec(tmp_path, capsys):
    assert main(["validate", str(_project(tmp_path))]) == 0
    assert "ok: 1 artifact" in capsys.readouterr().out


def test_validate_rejects_the_placeholders_plan_writes(tmp_path, capsys):
    spec = _project(tmp_path, title="TODO title", caption="TODO caption")
    assert main(["validate", str(spec)]) == 1
    err = capsys.readouterr().err
    assert "publication.title is still a placeholder" in err
    assert "caption is still a placeholder" in err


def test_an_unknown_brand_is_a_message_not_a_traceback(tmp_path, capsys):
    spec = _project(tmp_path, extra="brand: no-such-brand\n")
    assert main(["validate", str(spec)]) == 1
    err = capsys.readouterr().err
    assert "BrandError: unknown brand 'no-such-brand'" in err
    assert "Traceback" not in err


def test_build_writes_the_qa_report_without_strict(tmp_path, capsys):
    spec = _project(tmp_path)
    assert main(["build", str(spec)]) == 0
    assert (tmp_path / "output" / "qa" / "report.md").exists()
    assert "qa report:" in capsys.readouterr().out


def test_build_writes_a_v2_manifest_with_paths_relative_to_itself(tmp_path):
    import json

    assert main(["build", str(_project(tmp_path))]) == 0
    manifest_path = tmp_path / "output" / "asset-manifest.json"
    manifest = json.loads(manifest_path.read_text())
    assert manifest["manifest_version"] == 2
    still = manifest["artifacts"][0]["assets"]["still"]["path"]
    assert (manifest_path.parent / still).exists()
    assert (manifest_path.parent / manifest["manuscript"]["path"]).exists()


def test_the_retired_export_key_says_where_it_went(tmp_path, capsys):
    spec = _project(tmp_path, extra="export: [docx]\n")
    assert main(["validate", str(spec)]) == 1
    assert "blog-handoff" in capsys.readouterr().err


def test_the_manifest_carries_every_key_the_schema_requires(tmp_path):
    """blog-handoff reads this file; the schema is the contract between them."""
    import json

    schema = json.loads(
        (Path(__file__).resolve().parent.parent / "schemas" / "asset-manifest.v2.json").read_text()
    )
    assert main(["build", str(_project(tmp_path))]) == 0
    manifest = json.loads((tmp_path / "output" / "asset-manifest.json").read_text())
    assert set(schema["required"]) <= set(manifest)
    entry_schema = schema["properties"]["artifacts"]["items"]
    kinds = set(entry_schema["properties"]["assets"]["propertyNames"]["enum"])
    for entry in manifest["artifacts"]:
        assert set(entry_schema["required"]) <= set(entry)
        assert set(entry["assets"]) <= kinds, entry["assets"].keys()


def test_an_external_artifact_builds_and_passes_qa(tmp_path):
    """External figures carry asset paths and no content; neither the family nor
    QA may read them as if they were built here."""
    from PIL import Image

    (tmp_path / "figs").mkdir()
    Image.new("RGB", (2000, 1000), "grey").save(tmp_path / "figs" / "chart.png")
    (tmp_path / "draft.md").write_text(
        DRAFT.replace("before-after", "chart").replace("comparison-callback", "scene"),
        encoding="utf-8",
    )
    spec = tmp_path / "artifacts.yaml"
    spec.write_text(
        SPEC.format(title="External fixture", caption="A chart made elsewhere.")
        .split("artifacts:")[0]
        + "artifacts:\n"
        "  - id: chart\n    form: scene\n    role: support\n    status: external\n"
        "    question: What does the chart show?\n    caption: A chart made elsewhere.\n"
        "    alt: >-\n      A grey rectangle standing in for a chart rendered by another tool,"
        " wide enough to count.\n"
        "    evidence: {status: illustrative}\n"
        "    content: {assets: {still: figs/chart.png}}\n",
        encoding="utf-8",
    )
    assert main(["build", "--strict", str(spec)]) == 0
    import json

    manifest = json.loads((tmp_path / "output" / "asset-manifest.json").read_text())
    assert manifest["artifacts"][0]["assets"]["still"]["path"].endswith("figs/chart.png")
