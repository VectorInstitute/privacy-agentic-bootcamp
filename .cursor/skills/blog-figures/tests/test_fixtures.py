"""Both fixture projects build with a clean QA report.

The component fixture exercises the kit, its capture, the header, and the axe
pass; the regression fixture exercises every Pillow family and both choice
pages. A contrast or keyboard regression in any runtime fails here.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.browser

FIXTURES = Path(__file__).resolve().parent / "fixtures"

try:
    from blog_figures.component.catalogue import require_kit

    require_kit()
    KIT = True
except Exception:  # pragma: no cover - environment dependent
    KIT = False


@pytest.mark.skipif(not KIT, reason="browser layer / kit bundle not installed")
@pytest.mark.parametrize("name", ["component-project", "regression-project"])
def test_the_fixture_builds_with_a_clean_report(name, tmp_path):
    work = tmp_path / name
    shutil.copytree(FIXTURES / name, work, ignore=shutil.ignore_patterns("output"))
    result = subprocess.run(
        [sys.executable, "-m", "blog_figures.cli", "build", "--strict", "figures.yaml"],
        cwd=work, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "(0 error(s)" in result.stdout
