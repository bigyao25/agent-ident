"""Version constants and version normalisation (semverish_v1)."""

from __future__ import annotations

import re

RULESET_VERSION: str = "0.3.0"
"""Version of the embedded ruleset. Always equal to the package version."""

FORMAT_VERSION: int = 1
"""Data format and matching semantics version implemented by this package."""

_MAX_NORMALISED_VERSION_BYTES = 32

_VERSION_RE = re.compile(
    r"[0-9]{1,9}(?:\.[0-9]{1,9}){0,3}"
    r"(?:-[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)?"
    r"(?:\+[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)?"
)


def normalize_version(raw: str | None) -> str | None:
    """Validate and normalise a raw version per matching.md section 6.

    Build metadata is removed. Returns ``None`` if the raw value does not
    match the grammar or if the normalised value is longer than 32 bytes.
    """
    if raw is None:
        return None
    if _VERSION_RE.fullmatch(raw) is None:
        return None
    normalised = raw.split("+", 1)[0]
    if len(normalised.encode("ascii")) > _MAX_NORMALISED_VERSION_BYTES:
        return None
    return normalised
