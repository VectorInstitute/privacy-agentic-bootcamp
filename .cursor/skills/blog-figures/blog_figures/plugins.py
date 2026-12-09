"""Project-local scene templates.

A project that needs a figure this skill does not have should not have to edit
this skill. It drops a module in `templates/` next to its `artifacts.yaml`:

    # templates/frontier.py
    from blog_figures.motion import Actor, Beat, Staging

    TEMPLATE = "frontier"

    def build(content):
        ...
        return Staging(actors=actors, beats=beats, width=1200, stage_height=520)

and refers to it as `template: frontier` like any built-in.

This exists to make the skill root read-only in consumer projects. A template
that turns out to be general belongs upstream in the skill, through a review; a
template that is specific to one article belongs beside that article, where it
does not become everyone else's maintenance burden. The failure this prevents is
a shared package slowly filling with one-off figures named after whichever post
needed them.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any, Callable

#: Names the skill owns. A project template may not shadow one, because a spec
#: that means something different depending on where it is built is a trap.
from .motion import TEMPLATES
from .motion import SceneError, Staging

TEMPLATE_DIRNAME = "templates"

#: Snapshot taken at import, before any project registers. `TEMPLATES` itself
#: gains project entries, so checking against it would reject a project's own
#: templates the second time the same project registers.
BUILT_IN = frozenset(TEMPLATES)


def _load_module(path: Path):
    spec = importlib.util.spec_from_file_location(f"blog_figures_local_{path.stem}", path)
    if spec is None or spec.loader is None:
        raise SceneError(f"could not load template module {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def discover(project_root: Path) -> dict[str, Callable[[dict[str, Any]], Staging]]:
    """Templates defined under `<project root>/templates/*.py`."""
    directory = project_root / TEMPLATE_DIRNAME
    if not directory.is_dir():
        return {}

    found: dict[str, Callable[[dict[str, Any]], Staging]] = {}
    for path in sorted(directory.glob("*.py")):
        if path.name.startswith("_"):
            continue
        module = _load_module(path)
        name = getattr(module, "TEMPLATE", None)
        build = getattr(module, "build", None)
        if not name or not callable(build):
            raise SceneError(
                f"{path} defines no template; a template module needs a `TEMPLATE` name "
                "and a `build(content) -> Staging` function"
            )
        if name in BUILT_IN:
            raise SceneError(
                f"{path} defines template '{name}', which the skill already provides. "
                "Rename it, or propose a change to the built-in upstream"
            )
        if name in found:
            raise SceneError(f"two project templates are both named '{name}'")
        found[str(name)] = build
    return found


def register(project_root: Path) -> list[str]:
    """Make this project's templates resolvable by name. Returns their names.

    Safe to call more than once: templates from an earlier registration are
    dropped first, so one process can build several projects, or one project
    several times, without names leaking between them.
    """
    local = discover(project_root)
    for name in [name for name in TEMPLATES if name not in BUILT_IN]:
        del TEMPLATES[name]
    TEMPLATES.update(local)
    return sorted(local)
