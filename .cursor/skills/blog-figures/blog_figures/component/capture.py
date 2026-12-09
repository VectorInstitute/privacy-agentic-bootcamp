"""Capture a component's reduction from the component itself.

`family.still` is a synchronous pure-ish function everywhere else in this
codebase, so the capture is hidden behind that signature: emit the component to a
temporary directory, drive it in Chromium at its declared samples, and compose
the panels into the same small-multiples grid the scene family produces.

The result is cached per artifact for the process, because `build` and
`render-qa` both ask for the still and a browser round trip costs a few seconds.
"""

from __future__ import annotations

from ..errors import ArtifactError

import json
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .. import theme
from ..spec import Artifact
from .catalogue import WEB_ROOT, KitUnavailable, require_kit
from .emit import render_kit_component


class CaptureError(ArtifactError, RuntimeError):
    """The component did not survive a real browser."""


@dataclass
class Sample:
    id: str
    label: str
    image: Image.Image
    readout: dict
    summary: str


#: The still and the text alternative both need the captures, so one build asks
#: twice. The key covers everything that changes the pixels: an id alone let a
#: second variant reuse the first variant's screenshots in the other brand.
_CACHE: dict[tuple, list[Sample]] = {}


def _cache_key(artifact: Artifact, alt: str) -> tuple:
    content = json.dumps(artifact.content or {}, sort_keys=True, default=str)
    return (theme.ACTIVE_BRAND, str(artifact.project_root), artifact.id, alt, content)


def capture_samples(artifact: Artifact, alt: str = "") -> list[Sample]:
    """Screenshot the component at each declared sample, with its readout."""
    key = _cache_key(artifact, alt)
    if key in _CACHE:
        return _CACHE[key]

    require_kit()
    with tempfile.TemporaryDirectory(prefix="blog-figures-") as tmp:
        workdir = Path(tmp)
        component = workdir / "component.html"
        # Same two paths as the pipeline: declared marks, or a project module
        # that renders itself. Both publish the capture contract, so everything
        # after this line is identical.
        if (artifact.content or {}).get("render"):
            from .canvas import render_canvas_figure

            markup = render_canvas_figure(artifact, alt, artifact.project_root or Path.cwd())
        else:
            markup = render_kit_component(artifact, alt)
        component.write_text(markup, encoding="utf-8")
        shots = workdir / "shots"

        result = subprocess.run(
            [
                "node",
                "scripts/samples.mjs",
                "--in", str(component),
                "--outdir", str(shots),
            ],
            cwd=WEB_ROOT,
            capture_output=True,
            text=True,
            timeout=300,
        )
        try:
            report = json.loads(result.stdout or "{}")
        except json.JSONDecodeError:
            raise CaptureError(
                f"[capture] '{artifact.id}' produced no readable report.\n"
                f"  stderr: {result.stderr.strip()[:400]}\n"
                f"  Fix: run `node scripts/samples.mjs --in <component.html> "
                f"--outdir /tmp/shots` from {WEB_ROOT} and read the error."
            ) from None

        if not report.get("ok"):
            problems = "\n".join(f"    {p}" for p in report.get("problems", []))
            raise CaptureError(
                f"[capture] '{artifact.id}' failed in a real browser:\n{problems}\n"
                f"  Fix: open the component in a browser and reproduce, or run the "
                f"samples script directly from {WEB_ROOT}."
            )

        samples = [
            Sample(
                id=entry["id"],
                label=entry["label"],
                # Loaded through copy() so the image survives the temp directory.
                image=Image.open(entry["file"]).convert("RGB").copy(),
                readout=entry.get("readout") or {},
                summary=entry.get("summary") or "",
            )
            for entry in report.get("samples", [])
        ]

    if not samples:
        raise CaptureError(
            f"[capture] '{artifact.id}' declared samples but none were captured. "
            f"Fix: check content.samples sets parameter ids that exist."
        )
    _CACHE[key] = samples
    return samples


def clear_cache() -> None:
    _CACHE.clear()


__all__ = ["CaptureError", "Sample", "capture_samples", "clear_cache", "KitUnavailable"]
