"""ARTIFACT markers in the manuscript, and the figures built for them.

This skill reads the manuscript and never writes it. Replacing markers with
numbered figures is `blog-handoff`'s job.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from .spec import Artifact

MARKER_PATTERN = re.compile(
    r"^[ \t]*<!--[ \t]*ARTIFACT:[ \t]*(?P<id>[A-Za-z0-9][A-Za-z0-9_-]*)[ \t]*\n"
    r"(?P<body>.*?)^[ \t]*-->[ \t]*$",
    re.DOTALL | re.MULTILINE,
)

FIELD_PATTERN = re.compile(r"^(role|form|question|status|caption|alt)[ \t]*:[ \t]*(.*)$")


@dataclass
class Marker:
    id: str
    fields: dict[str, str]
    description: str
    start: int
    end: int


@dataclass
class Figure:
    number: int
    artifact: Artifact
    assets: dict[str, Path] = field(default_factory=dict)
    states: list[dict[str, str]] = field(default_factory=list)
    text_alternative: str = ""

    @property
    def label(self) -> str:
        return f"Figure {self.number}" if self.number else "Planned artifact"


def parse_markers(text: str) -> list[Marker]:
    markers: list[Marker] = []
    for match in MARKER_PATTERN.finditer(text):
        fields: dict[str, str] = {}
        description_lines: list[str] = []
        pending_key: str | None = None
        for raw_line in match.group("body").splitlines():
            line = raw_line.strip()
            field_match = FIELD_PATTERN.match(line)
            if field_match:
                pending_key = field_match.group(1)
                fields[pending_key] = field_match.group(2).strip()
                continue
            if pending_key and line and not description_lines:
                # continuation of a wrapped field value
                fields[pending_key] = f"{fields[pending_key]} {line}".strip()
                continue
            pending_key = None
            if line:
                description_lines.append(line)
        markers.append(
            Marker(
                id=match.group("id"),
                fields=fields,
                description=" ".join(description_lines).strip(),
                start=match.start(),
                end=match.end(),
            )
        )
    return markers


def marker_ids(text: str) -> list[str]:
    return [marker.id for marker in parse_markers(text)]


def read_manuscript(path: Path) -> str:
    return path.read_text(encoding="utf-8")
