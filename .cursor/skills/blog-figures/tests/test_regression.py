"""Byte-level regression against the in-skill fixture project.

`fixtures/regression-project` has one figure per Pillow-rendered path: a decision
surface, a stage flow, a comparison callback, and two scene templates. Its built
output is hashed into `golden/regression-fixture.json`. A diff means a change
moved pixels; if that was intended, re-record with

    uv run python tests/test_regression.py --record

and say in the commit message what visibly changed and why.

Rendered text depends on the installed font, so the golden file records which
font it was made with and the byte checks skip on a machine that resolves a
different one. The reproducibility check runs everywhere.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

SKILL_ROOT = Path(__file__).resolve().parent.parent
FIXTURE = SKILL_ROOT / "tests" / "fixtures" / "regression-project"
GOLDEN = SKILL_ROOT / "tests" / "golden" / "regression-fixture.json"
HASHED_SUFFIXES = {".png", ".svg", ".webp", ".txt"}


def _font() -> str:
    from blog_figures.theme import font_path

    path = font_path()
    return path.name if path else "default"


def _build(workdir: Path) -> Path:
    shutil.copytree(FIXTURE, workdir, ignore=shutil.ignore_patterns("output"))
    result = subprocess.run(
        [sys.executable, "-m", "blog_figures.cli", "build", "figures.yaml"],
        cwd=workdir, capture_output=True, text=True,
    )
    assert result.returncode == 0, f"build failed:\n{result.stdout}\n{result.stderr}"
    return workdir / "output" / "artifacts"


def _digest(root: Path) -> dict[str, str]:
    return {
        path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file() and path.suffix in HASHED_SUFFIXES
    }


@pytest.fixture(scope="module")
def built(tmp_path_factory) -> dict[str, str]:
    return _digest(_build(tmp_path_factory.mktemp("regression") / "project"))


def test_the_output_matches_the_golden_hashes(built):
    golden = json.loads(GOLDEN.read_text())
    if golden["font"] != _font():
        pytest.skip(f"golden made with {golden['font']}, this machine resolves {_font()}")
    missing = sorted(set(golden["assets"]) - set(built))
    changed = sorted(n for n, h in golden["assets"].items() if n in built and built[n] != h)
    assert not missing, f"assets that no longer build: {missing}"
    assert not changed, f"{len(changed)} asset(s) changed: {changed}. See this module's docstring."


def test_the_build_is_reproducible(built, tmp_path):
    """An unseeded random or a capture race shows up here and nowhere else."""
    assert _digest(_build(tmp_path / "again")) == built


if __name__ == "__main__" and "--record" in sys.argv:
    import tempfile

    with tempfile.TemporaryDirectory() as tmp:
        assets = _digest(_build(Path(tmp) / "project"))
    GOLDEN.parent.mkdir(exist_ok=True)
    GOLDEN.write_text(json.dumps({"font": _font(), "assets": assets}, indent=2) + "\n")
    print(f"recorded {len(assets)} assets with font {_font()}")
