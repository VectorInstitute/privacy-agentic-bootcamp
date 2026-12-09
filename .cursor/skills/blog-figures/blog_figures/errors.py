"""The one exception type the CLI reports without a traceback.

Every failure the skill can explain subclasses `ArtifactError` and carries its
own "Fix:" line. The CLI prints the message and exits non-zero; anything else is
a bug and keeps its traceback.
"""

from __future__ import annotations


class ArtifactError(Exception):
    """A failure with an explanation the author can act on."""
