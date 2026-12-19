"""Identify AI coding agents, desktop clients, SDKs and HTTP libraries from request headers.

The behaviour is specified in the repository's ``spec/`` directory. Results are
intended for observability only: request headers can be forged, so never use
them for authentication, authorization, billing or rate limiting.
"""

from __future__ import annotations

from collections.abc import Sequence

from ._engine import DataError, get_builtin_engine
from ._model import (
    App,
    Candidate,
    Environment,
    Http,
    Identification,
    Sdk,
    Surface,
)
from ._signals import HeadersInput, Signals
from ._version import FORMAT_VERSION, RULESET_VERSION

__all__ = [
    "FORMAT_VERSION",
    "RULESET_VERSION",
    "App",
    "Candidate",
    "DataError",
    "Environment",
    "HeadersInput",
    "Http",
    "Identification",
    "Sdk",
    "Signals",
    "Surface",
    "candidates",
    "identify",
    "resolve",
]


def identify(headers: HeadersInput) -> Identification:
    """Extract signals, match rules and resolve them in one call."""
    signals = Signals.from_headers(headers)
    return get_builtin_engine().identify(signals)


def candidates(signals: Signals) -> list[Candidate]:
    """Return the sorted candidate multiset for validated signals."""
    return get_builtin_engine().candidates(signals)


def resolve(signals: Signals, candidates: Sequence[Candidate]) -> Identification:
    """Resolve a candidate list for validated signals."""
    return get_builtin_engine().resolve(signals, candidates)
