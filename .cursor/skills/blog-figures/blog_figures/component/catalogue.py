"""The kit's vocabulary, read from the JavaScript that implements it.

`cli.py` already carries three hand-maintained mirrors of `motion.py`'s vocabulary
with a comment acknowledging they will drift. This module exists so the component
kit does not become a fourth: the models and marks are defined once, in
`web/kit/models.js` and `web/kit/marks.js`, and Python asks them what they are.

The call costs roughly 50ms and is cached for the process. When Node is missing,
every consumer gets a `KitUnavailable` naming the install command rather than a
confusing failure further down.
"""

from __future__ import annotations

from ..errors import ArtifactError

import json
import shutil
import subprocess
from functools import lru_cache
from pathlib import Path

WEB_ROOT = Path(__file__).resolve().parent.parent.parent / "web"
CATALOGUE_SCRIPT = WEB_ROOT / "kit" / "catalogue.mjs"
KIT_BUNDLE = WEB_ROOT / "kit" / "dist" / "kit.bundle.js"
CHOICE_BUNDLE = WEB_ROOT / "kit" / "dist" / "choice.bundle.js"


class KitUnavailable(ArtifactError, RuntimeError):
    """The browser layer is needed for this artifact and is not installed."""


def _install_hint() -> str:
    return (
        f"The component kit needs the browser layer.\n"
        f"  Fix: cd {WEB_ROOT} && npm install && node kit/build.mjs\n"
        f"  Then: blog-figures doctor"
    )


def require_kit() -> None:
    """Raise with the fix when the kit cannot be used."""
    if shutil.which("node") is None:
        raise KitUnavailable(f"node is not on PATH.\n{_install_hint()}")
    if not (WEB_ROOT / "node_modules").is_dir():
        raise KitUnavailable(f"web/node_modules is missing.\n{_install_hint()}")
    if not KIT_BUNDLE.exists():
        raise KitUnavailable(
            f"the kit bundle has not been built ({KIT_BUNDLE}).\n{_install_hint()}"
        )


@lru_cache(maxsize=1)
def catalogue() -> dict:
    """Models, marks, formats, and binding kinds, as the kit defines them."""
    require_kit()
    result = subprocess.run(
        ["node", str(CATALOGUE_SCRIPT)],
        cwd=WEB_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        raise KitUnavailable(
            f"could not read the kit vocabulary:\n{result.stderr.strip()}\n{_install_hint()}"
        )
    return json.loads(result.stdout)


def models() -> dict[str, dict]:
    return {m["name"]: m for m in catalogue()["models"]}


def marks() -> dict[str, dict]:
    return {m["name"]: m for m in catalogue()["marks"]}


def formats() -> list[str]:
    return list(catalogue()["formats"])


def kit_source() -> str:
    """The bundled runtime, for inlining into a component."""
    require_kit()
    return KIT_BUNDLE.read_text(encoding="utf-8")


def choice_source() -> str:
    """The bundled choice runtime, for decision-surface and stage-flow pages."""
    require_kit()
    if not CHOICE_BUNDLE.exists():
        raise KitUnavailable(
            f"the choice runtime is not built ({CHOICE_BUNDLE}).\n"
            f"  Fix: cd {WEB_ROOT} && node kit/build.mjs"
        )
    return CHOICE_BUNDLE.read_text(encoding="utf-8")
