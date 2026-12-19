"""Reference resolution policy (resolution.md)."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from ._model import (
    App,
    Candidate,
    Confidence,
    Environment,
    Http,
    Identification,
    Sdk,
    Status,
    Surface,
)
from ._signals import Signals
from ._version import normalize_version

if TYPE_CHECKING:
    from ._engine import Engine, ProductRecord, Rule

_CONFIDENCE_RANK: dict[str, int] = {"medium": 0, "high": 1}


def _best_confidence(candidates: Sequence[tuple[Rule, Candidate]]) -> Confidence:
    if any(rule.confidence == "medium" for rule, _candidate in candidates):
        return "medium"
    return "high"


def _merge_same_value(
    candidates: Sequence[tuple[Rule, Candidate]],
) -> tuple[Confidence, str, str | None, bool]:
    best_rule, _best_candidate = min(
        candidates,
        key=lambda item: (-_CONFIDENCE_RANK[item[0].confidence], item[0].rule_id),
    )
    versions: set[str] = set()
    for _rule, candidate in candidates:
        normalized = normalize_version(candidate.version)
        if normalized is not None:
            versions.add(normalized)
    conflicted = len(versions) > 1
    version: str | None = next(iter(versions)) if len(versions) == 1 else None
    return best_rule.confidence, best_rule.rule_id, version, conflicted


def _resolve_environment(engine: Engine, signals: Signals) -> Environment | None:
    environment = engine.vocab.environment

    def lookup(category: str, signal_key: str) -> str | None:
        raw = signals._get(signal_key)
        if raw is None:
            return None
        folded = raw.lower()
        for entry_id, aliases in environment[category].items():
            if any(alias.lower() == folded for alias in aliases):
                return entry_id
        return None

    os_id = lookup("os", "stainless_os")
    arch_id = lookup("arch", "stainless_arch")
    runtime_id = lookup("runtime", "stainless_runtime")
    runtime_version: str | None = None
    if runtime_id is not None:
        raw_runtime_version = signals._get("stainless_runtime_version")
        if raw_runtime_version is not None:
            if raw_runtime_version.startswith("v"):
                raw_runtime_version = raw_runtime_version[1:]
            runtime_version = normalize_version(raw_runtime_version)
    if os_id is None and arch_id is None and runtime_id is None:
        return None
    return Environment(
        os=os_id,
        arch=arch_id,
        runtime=runtime_id,
        runtime_version=runtime_version,
    )


def resolve(
    engine: Engine,
    signals: Signals,
    candidates: Sequence[Candidate],
) -> Identification:
    """Resolve a candidate multiset into one Identification."""
    by_dimension: dict[str, list[tuple[Rule, Candidate]]] = {
        "app": [],
        "surface": [],
        "sdk": [],
        "http": [],
    }
    for candidate in candidates:
        rule = engine.get_rule(candidate.rule)
        if rule is None:
            continue
        by_dimension[rule.dimension].append((rule, candidate))

    conflicts: set[str] = set()

    # App dimension.
    app: App | None = None
    app_items = by_dimension["app"]
    if app_items:
        product_ids = {rule.product_id for rule, _candidate in app_items}
        if len(product_ids) == 1:
            product = engine.get_product(next(iter(product_ids)))
            if (
                product is not None
                and product.kind == "app"
                and product.brand is not None
                and product.product is not None
                and product.category is not None
            ):
                confidence, rule_id, version, conflicted = _merge_same_value(app_items)
                app = App(
                    brand=product.brand,
                    product=product.product,
                    category=product.category,
                    version=version,
                    confidence=confidence,
                    rule=rule_id,
                )
                if conflicted:
                    conflicts.add("app")
            else:
                conflicts.add("app")
        else:
            brands = {
                product.brand
                for product_id in product_ids
                if (product := engine.get_product(product_id)) is not None
                and product.kind == "app"
                and product.brand is not None
            }
            if len(brands) == 1:
                app = App(
                    brand=next(iter(brands)),
                    product=None,
                    category=None,
                    version=None,
                    confidence=_best_confidence(app_items),
                    rule="resolve.app.common_brand",
                )
            conflicts.add("app")

    # Surface dimension.
    surface: Surface | None = None
    if app is not None and app.product is not None:
        resolved_product_id = f"{app.brand}.{app.product}"
        kept = [
            item for item in by_dimension["surface"] if item[0].product_id == resolved_product_id
        ]
        if kept:
            surface_ids = {
                rule.surface_value for rule, _candidate in kept if rule.surface_value is not None
            }
            if len(surface_ids) == 1:
                surface_id = next(iter(surface_ids))
                confidence, rule_id, _version, conflicted = _merge_same_value(kept)
                surface = Surface(id=surface_id, confidence=confidence, rule=rule_id)
                if conflicted:
                    conflicts.add("surface")
            else:
                conflicts.add("surface")

    # SDK dimension.
    sdk: Sdk | None = None
    sdk_items = by_dimension["sdk"]
    if sdk_items:
        sdk_ids = {rule.product_id for rule, _candidate in sdk_items}
        if len(sdk_ids) == 1:
            sdk_id = next(iter(sdk_ids))
            confidence, rule_id, version, conflicted = _merge_same_value(sdk_items)
            if conflicted:
                conflicts.add("sdk")
            product = engine.get_product(sdk_id)
            language = product.language if product is not None and product.kind == "sdk" else None
            sdk = Sdk(
                id=sdk_id,
                language=language,
                version=version,
                confidence=confidence,
                rule=rule_id,
            )
            sdk = _stainless_cross_check(engine, signals, sdk, conflicts)
        else:
            conflicts.add("sdk")

    # HTTP dimension.
    http: Http | None = None
    http_items = by_dimension["http"]
    if http_items:
        http_ids = {rule.product_id for rule, _candidate in http_items}
        if len(http_ids) == 1:
            http_id = next(iter(http_ids))
            confidence, rule_id, version, conflicted = _merge_same_value(http_items)
            if conflicted:
                conflicts.add("http")
            http = Http(id=http_id, version=version, confidence=confidence, rule=rule_id)
        else:
            conflicts.add("http")

    environment = _resolve_environment(engine, signals)
    status: Status = (
        "matched" if (app is not None or sdk is not None or http is not None) else "unknown"
    )
    ordered_conflicts = tuple(
        dimension for dimension in ("app", "surface", "sdk", "http") if dimension in conflicts
    )
    return Identification(
        status=status,
        app=app,
        surface=surface,
        sdk=sdk,
        http=http,
        environment=environment,
        conflicts=ordered_conflicts,
    )


def _stainless_cross_check(
    engine: Engine,
    signals: Signals,
    sdk: Sdk,
    conflicts: set[str],
) -> Sdk:
    product: ProductRecord | None = engine.get_product(sdk.id)
    if product is None or product.kind != "sdk" or product.stainless_lang is None:
        return sdk

    version = sdk.version
    confidence = sdk.confidence

    package_signal = signals._get("stainless_package_version")
    package_version = normalize_version(package_signal)
    if package_version is not None and version is not None and package_version != version:
        version = None
        conflicts.add("sdk")

    language_signal = signals._get("stainless_lang")
    if language_signal is not None and language_signal != product.stainless_lang:
        confidence = "medium"
        conflicts.add("sdk")

    if version == sdk.version and confidence == sdk.confidence:
        return sdk
    return Sdk(
        id=sdk.id,
        language=sdk.language,
        version=version,
        confidence=confidence,
        rule=sdk.rule,
    )
