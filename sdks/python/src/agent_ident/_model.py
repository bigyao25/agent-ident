"""Public result and candidate data structures."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

Confidence = Literal["high", "medium"]
Status = Literal["matched", "unknown"]


@dataclass(frozen=True)
class Candidate:
    """A rule match and its optional version.

    Matching produces normalised versions. A caller constructing a candidate
    directly may pass a raw version; resolution normalises it and ignores
    invalid versions without dropping the candidate.
    """

    rule: str
    version: str | None = None

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"rule": self.rule}
        if self.version is not None:
            result["version"] = self.version
        return result


@dataclass(frozen=True)
class App:
    brand: str
    product: str | None
    category: str | None
    version: str | None
    confidence: Confidence
    rule: str

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"brand": self.brand}
        if self.product is not None:
            result["product"] = self.product
        if self.category is not None:
            result["category"] = self.category
        if self.version is not None:
            result["version"] = self.version
        result["confidence"] = self.confidence
        result["rule"] = self.rule
        return result


@dataclass(frozen=True)
class Surface:
    id: str
    confidence: Confidence
    rule: str

    def to_dict(self) -> dict[str, Any]:
        return {"id": self.id, "confidence": self.confidence, "rule": self.rule}


@dataclass(frozen=True)
class Sdk:
    id: str
    language: str | None
    version: str | None
    confidence: Confidence
    rule: str

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"id": self.id}
        if self.language is not None:
            result["language"] = self.language
        if self.version is not None:
            result["version"] = self.version
        result["confidence"] = self.confidence
        result["rule"] = self.rule
        return result


@dataclass(frozen=True)
class Http:
    id: str
    version: str | None
    confidence: Confidence
    rule: str

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"id": self.id}
        if self.version is not None:
            result["version"] = self.version
        result["confidence"] = self.confidence
        result["rule"] = self.rule
        return result


@dataclass(frozen=True)
class Environment:
    os: str | None
    arch: str | None
    runtime: str | None
    runtime_version: str | None

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {}
        if self.os is not None:
            result["os"] = self.os
        if self.arch is not None:
            result["arch"] = self.arch
        if self.runtime is not None:
            result["runtime"] = self.runtime
        if self.runtime_version is not None:
            result["runtime_version"] = self.runtime_version
        return result


@dataclass(frozen=True)
class Identification:
    status: Status
    app: App | None = None
    surface: Surface | None = None
    sdk: Sdk | None = None
    http: Http | None = None
    environment: Environment | None = None
    conflicts: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {"status": self.status}
        if self.app is not None:
            result["app"] = self.app.to_dict()
        if self.surface is not None:
            result["surface"] = self.surface.to_dict()
        if self.sdk is not None:
            result["sdk"] = self.sdk.to_dict()
        if self.http is not None:
            result["http"] = self.http.to_dict()
        if self.environment is not None:
            environment = self.environment.to_dict()
            if environment:
                result["environment"] = environment
        if self.conflicts:
            result["conflicts"] = list(self.conflicts)
        return result
