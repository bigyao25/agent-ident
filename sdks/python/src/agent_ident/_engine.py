"""Embedded data loading, validation, matching and the engine entry points."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import cast

from ._model import Candidate, Confidence, Identification
from ._resolve import resolve as _resolve_candidates
from ._signals import Signals
from ._ua import ParsedUA, next_token, parse_user_agent, split_product
from ._version import FORMAT_VERSION, RULESET_VERSION, normalize_version


class DataError(Exception):
    """Raised when the packaged ruleset data fails strict validation."""


SUPPORTED_OPERATORS: frozenset[str] = frozenset(
    {
        "ua_product",
        "comment_eq",
        "comment_ne",
        "comment_fields",
        "comment_item",
        "ua_lead",
        "header_eq",
    }
)

_ID_RE = re.compile(r"[a-z][a-z0-9_]{0,63}")
_TARGET_PRODUCT_ID_RE = re.compile(r"[a-z][a-z0-9_]{0,63}(?:\.[a-z][a-z0-9_]{0,63})?")
_RULE_ID_RE = re.compile(r"[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*\.[a-z][a-z0-9_]*")
_SEMVER_RE = re.compile(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_PRINTABLE_RE = re.compile(r"[\x20-\x7e]+")
_LEAD_PHRASE_RE = re.compile(r"[\x21-\x7e](?:[\x20-\x7e]*[\x21-\x7e])?")
_SOURCE_ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
_EXAMPLE_ID_RE = re.compile(r"[a-z0-9][a-z0-9-]{0,79}")
_SHA256_RE = re.compile(r"sha256:[0-9a-f]{64}")

_RESERVED_RULE_ID = "resolve.app.common_brand"
_TEST_ONLY_SOURCE_ID = "test-only-fixture"
_DATA_FILE_NAMES = ("manifest.json", "vocab.json", "products.jsonl", "rules.jsonl", "sources.jsonl")
_PACKAGE_DATA_DIR = Path(__file__).resolve().parent / "_data"


@dataclass(frozen=True)
class Manifest:
    format_version: int
    ruleset_version: str
    operators: tuple[str, ...]
    version_syntax: str
    files: Mapping[str, str]
    released_at: str | None


@dataclass(frozen=True)
class Vocab:
    categories: tuple[str, ...]
    surfaces: tuple[str, ...]
    languages: tuple[str, ...]
    environment: Mapping[str, Mapping[str, tuple[str, ...]]]
    generic_names: frozenset[str]
    header_app_allowlist: frozenset[tuple[str, str]]


@dataclass(frozen=True)
class ProductRecord:
    id: str
    kind: str
    name: str
    brand: str | None
    product: str | None
    category: str | None
    language: str | None
    stainless_lang: str | None


@dataclass(frozen=True)
class SourceRecord:
    kind: str
    status: str


@dataclass(frozen=True)
class UaProductOp:
    names: frozenset[str]
    suffix_eq: str | None
    suffix_segments: int | None


@dataclass(frozen=True)
class CommentEq:
    value: str


@dataclass(frozen=True)
class CommentNe:
    value: str


@dataclass(frozen=True)
class CommentFields:
    prefix: tuple[str, ...]


@dataclass(frozen=True)
class CommentItem:
    name: str
    start: int


@dataclass(frozen=True)
class HeaderEq:
    signal_key: str
    values: tuple[str, ...]


CommentOp = CommentEq | CommentNe | CommentFields


@dataclass(frozen=True)
class Rule:
    rule_id: str
    dimension: str
    product_id: str
    surface_value: str | None
    confidence: Confidence
    ua_product: UaProductOp | None
    comment_ops: tuple[CommentOp, ...]
    comment_item: CommentItem | None
    ua_lead: str | None
    header_eqs: tuple[HeaderEq, ...]
    version_from: str
    version_index: int | None


class Engine:
    """An immutable ruleset and matching engine."""

    def __init__(
        self,
        rules: Sequence[Rule],
        products: Mapping[str, ProductRecord],
        vocab: Vocab,
    ) -> None:
        self.rules: tuple[Rule, ...] = tuple(rules)
        self.products: Mapping[str, ProductRecord] = dict(products)
        self.vocab = vocab
        rule_map: dict[str, Rule] = {}
        for rule in self.rules:
            if rule.rule_id in rule_map:
                raise DataError(f"duplicate rule_id: {rule.rule_id}")
            rule_map[rule.rule_id] = rule
        self._rules_by_id = rule_map

    def get_rule(self, rule_id: str) -> Rule | None:
        return self._rules_by_id.get(rule_id)

    def get_product(self, product_id: str) -> ProductRecord | None:
        return self.products.get(product_id)

    def candidates(self, signals: Signals) -> list[Candidate]:
        ua_signal = signals._get("user_agent")
        parsed = parse_user_agent(ua_signal) if ua_signal is not None else None
        result: list[Candidate] = []
        for rule in self.rules:
            result.extend(_match_rule(rule, signals, parsed))
        result.sort(key=_candidate_sort_key)
        return result

    def resolve(self, signals: Signals, candidates: Sequence[Candidate]) -> Identification:
        return _resolve_candidates(self, signals, candidates)

    def identify(self, signals: Signals) -> Identification:
        return self.resolve(signals, self.candidates(signals))


def _candidate_sort_key(candidate: Candidate) -> tuple[str, int, str]:
    if candidate.version is None:
        return (candidate.rule, 0, "")
    return (candidate.rule, 1, candidate.version)


def _header_eqs_match(header_eqs: Sequence[HeaderEq], signals: Signals) -> bool:
    for header_eq in header_eqs:
        value = signals._get(header_eq.signal_key)
        if value is None or value not in header_eq.values:
            return False
    return True


def _comment_fields(comment: str) -> list[str]:
    return [field.strip(" ") for field in comment.split(",")]


def _extract_raw_version(
    rule: Rule,
    parsed: ParsedUA | None,
    token_index: int,
    suffix: str,
    item_value: str | None,
) -> str | None:
    kind = rule.version_from
    if kind == "none":
        return None
    if kind == "suffix":
        return suffix
    if kind == "suffix_segment":
        index = rule.version_index
        if index is None:
            return None
        parts = suffix.split("/")
        if index < 1 or index > len(parts):
            return None
        return parts[index - 1]
    if kind == "next_token":
        if parsed is None:
            return None
        return next_token(parsed, token_index)
    if kind == "comment_item":
        return item_value
    if kind == "lead_suffix":
        if parsed is None or rule.ua_lead is None:
            return None
        ua = parsed.raw
        position = len(rule.ua_lead)
        if position < len(ua) and ua[position] == "/":
            end = position + 1
            while end < len(ua) and ua[end] not in " (":
                end += 1
            return ua[position + 1 : end]
        return None
    return None


def _match_rule(rule: Rule, signals: Signals, parsed: ParsedUA | None) -> list[Candidate]:
    if rule.ua_product is not None:
        if parsed is None:
            return []
        ua_product = rule.ua_product
        results: list[Candidate] = []
        for token_index, token in enumerate(parsed.tokens):
            product = split_product(token.text)
            if product is None:
                continue
            name, suffix = product
            if name not in ua_product.names:
                continue
            if ua_product.suffix_eq is not None and suffix != ua_product.suffix_eq:
                continue
            if ua_product.suffix_segments is not None:
                parts = suffix.split("/")
                if len(parts) != ua_product.suffix_segments or any(not part for part in parts):
                    continue
            if not _header_eqs_match(rule.header_eqs, signals):
                continue
            comment = token.comment
            trimmed_comment = comment.strip(" ") if comment is not None else None
            matches = True
            for comment_op in rule.comment_ops:
                if isinstance(comment_op, CommentEq):
                    if trimmed_comment is None or trimmed_comment != comment_op.value:
                        matches = False
                        break
                elif isinstance(comment_op, CommentNe):
                    if trimmed_comment is not None and trimmed_comment == comment_op.value:
                        matches = False
                        break
                else:
                    if comment is None:
                        matches = False
                        break
                    fields = _comment_fields(comment)
                    if len(fields) < len(comment_op.prefix) or any(
                        fields[index] != expected
                        for index, expected in enumerate(comment_op.prefix)
                    ):
                        matches = False
                        break
            if not matches:
                continue

            if rule.comment_item is not None:
                if comment is None:
                    continue
                item_op = rule.comment_item
                prefix = item_op.name + "/"
                items: list[str] = []
                for position, field in enumerate(_comment_fields(comment), start=1):
                    if position < item_op.start:
                        continue
                    if field.startswith(prefix) and len(field) > len(prefix):
                        items.append(field[len(prefix) :])
                if not items:
                    continue
                for item_value in items:
                    raw = _extract_raw_version(rule, parsed, token_index, suffix, item_value)
                    results.append(Candidate(rule=rule.rule_id, version=normalize_version(raw)))
            else:
                raw = _extract_raw_version(rule, parsed, token_index, suffix, None)
                results.append(Candidate(rule=rule.rule_id, version=normalize_version(raw)))
        return results

    if rule.ua_lead is not None:
        if parsed is None:
            return []
        ua = parsed.raw
        phrase = rule.ua_lead
        if not ua.startswith(phrase):
            return []
        next_position = len(phrase)
        if next_position < len(ua) and ua[next_position] not in " (/":
            return []
        if not _header_eqs_match(rule.header_eqs, signals):
            return []
        raw = _extract_raw_version(rule, parsed, -1, "", None)
        return [Candidate(rule=rule.rule_id, version=normalize_version(raw))]

    if not _header_eqs_match(rule.header_eqs, signals):
        return []
    return [Candidate(rule=rule.rule_id, version=None)]


# ---------------------------------------------------------------------------
# Data loading and validation


def _pairs_hook(pairs: list[tuple[object, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if not isinstance(key, str):
            raise DataError("JSON object key is not a string")
        if key in result:
            raise DataError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_nulls(value: object, path: str) -> None:
    if value is None:
        raise DataError(f"{path}: null values are not allowed")
    if isinstance(value, dict):
        for key, item in value.items():
            _reject_nulls(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _reject_nulls(item, f"{path}[{index}]")


def _reject_json_constant(value: str) -> object:
    raise DataError(f"non-standard JSON constant is not allowed: {value}")


def _decode_text(raw: bytes, name: str) -> str:
    if raw.startswith(b"\xef\xbb\xbf"):
        raise DataError(f"{name}: UTF-8 BOM is not allowed")
    if b"\r" in raw:
        raise DataError(f"{name}: CR line endings are not allowed")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise DataError(f"{name}: invalid UTF-8") from exc


def _parse_json(text: str, path: str) -> object:
    try:
        parsed = json.loads(
            text,
            object_pairs_hook=_pairs_hook,
            parse_constant=_reject_json_constant,
        )
    except json.JSONDecodeError as exc:
        raise DataError(f"{path}: invalid JSON: {exc}") from exc
    except DataError as exc:
        raise DataError(f"{path}: {exc}") from exc
    except RecursionError as exc:
        raise DataError(f"{path}: JSON nesting is too deep") from exc
    except ValueError as exc:
        raise DataError(f"{path}: invalid JSON: {exc}") from exc
    try:
        _reject_nulls(parsed, path)
    except RecursionError as exc:
        raise DataError(f"{path}: JSON nesting is too deep") from exc
    return cast(object, parsed)


def _load_json(raw: bytes, name: str) -> object:
    text = _decode_text(raw, name)
    return _parse_json(text, name)


def _load_jsonl(raw: bytes, name: str, primary_key: str) -> list[dict[str, object]]:
    if raw.startswith(b"\xef\xbb\xbf"):
        raise DataError(f"{name}: UTF-8 BOM is not allowed")
    if not raw:
        raise DataError(f"{name}: file is empty")
    if not raw.endswith(b"\n"):
        raise DataError(f"{name}: missing final LF")
    records: list[dict[str, object]] = []
    previous_key: bytes | None = None
    for line_number, raw_line in enumerate(raw[:-1].split(b"\n"), start=1):
        path = f"{name}:{line_number}"
        if b"\r" in raw_line:
            raise DataError(f"{path}: CR line endings are not allowed")
        try:
            line = raw_line.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise DataError(f"{path}: invalid UTF-8") from exc
        if line == "":
            raise DataError(f"{path}: blank line is not allowed")
        parsed = _parse_json(line, path)
        record = _expect_dict(parsed, path)
        key_value = record.get(primary_key)
        if not isinstance(key_value, str):
            raise DataError(f"{path}: primary key {primary_key!r} must be a string")
        try:
            key_bytes = key_value.encode("utf-8")
        except UnicodeEncodeError as exc:
            raise DataError(f"{path}: primary key is not valid Unicode") from exc
        if previous_key is not None and key_bytes <= previous_key:
            raise DataError(f"{path}: records are not sorted by {primary_key} without duplicates")
        previous_key = key_bytes
        records.append(record)
    return records


def _expect_dict(value: object, path: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise DataError(f"{path}: expected an object")
    result: dict[str, object] = {}
    for key, item in value.items():
        if not isinstance(key, str):
            raise DataError(f"{path}: object key is not a string")
        result[key] = item
    return result


def _expect_list(value: object, path: str) -> list[object]:
    if not isinstance(value, list):
        raise DataError(f"{path}: expected an array")
    return cast(list[object], value)


def _expect_str(value: object, path: str) -> str:
    if not isinstance(value, str):
        raise DataError(f"{path}: expected a string")
    return value


def _expect_int(value: object, path: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise DataError(f"{path}: expected an integer")
    return value


def _expect_pattern(value: object, pattern: re.Pattern[str], path: str, description: str) -> str:
    text = _expect_str(value, path)
    if pattern.fullmatch(text) is None:
        raise DataError(f"{path}: invalid {description}")
    return text


def _expect_nonempty_str(value: object, path: str) -> str:
    text = _expect_str(value, path)
    if not text:
        raise DataError(f"{path}: must not be empty")
    return text


def _check_keys(
    obj: Mapping[str, object],
    required: tuple[str, ...],
    optional: tuple[str, ...],
    path: str,
) -> None:
    keys = set(obj.keys())
    required_set = set(required)
    allowed = required_set | set(optional)
    missing = sorted(required_set - keys)
    if missing:
        raise DataError(f"{path}: missing required field(s): {', '.join(missing)}")
    unknown = sorted(keys - allowed)
    if unknown:
        raise DataError(f"{path}: unknown field(s): {', '.join(unknown)}")


def _validate_string_list(
    value: object,
    path: str,
    *,
    pattern: re.Pattern[str],
    description: str,
    unique: bool = True,
    min_items: int = 1,
) -> tuple[str, ...]:
    items = _expect_list(value, path)
    if len(items) < min_items:
        raise DataError(f"{path}: expected at least {min_items} item(s)")
    result: list[str] = []
    for index, item in enumerate(items):
        text = _expect_pattern(item, pattern, f"{path}[{index}]", description)
        result.append(text)
    if unique and len(set(result)) != len(result):
        raise DataError(f"{path}: items must be unique")
    return tuple(result)


def _validate_deprecated(value: object, path: str) -> str | None:
    obj = _expect_dict(value, path)
    _check_keys(obj, ("since",), ("replaced_by",), path)
    _expect_pattern(obj["since"], _SEMVER_RE, f"{path}.since", "semantic version")
    if "replaced_by" in obj:
        return _expect_nonempty_str(obj["replaced_by"], f"{path}.replaced_by")
    return None


def _validate_manifest(value: object, raws: Mapping[str, bytes]) -> Manifest:
    obj = _expect_dict(value, "manifest.json")
    _check_keys(
        obj,
        ("format_version", "ruleset_version", "operators", "version_syntax", "files"),
        ("released_at",),
        "manifest.json",
    )
    format_version = _expect_int(obj["format_version"], "manifest.json.format_version")
    if format_version != FORMAT_VERSION:
        raise DataError(
            f"manifest.json.format_version: unsupported format version {format_version}"
        )
    ruleset_version = _expect_pattern(
        obj["ruleset_version"], _SEMVER_RE, "manifest.json.ruleset_version", "semantic version"
    )
    if ruleset_version != RULESET_VERSION:
        raise DataError("manifest.json.ruleset_version does not match the package RULESET_VERSION")
    operators = _validate_string_list(
        obj["operators"],
        "manifest.json.operators",
        pattern=re.compile(r"[a-z_]+"),
        description="operator name",
    )
    for op in operators:
        if op not in SUPPORTED_OPERATORS:
            raise DataError(f"manifest.json.operators: unsupported operator {op!r}")
    version_syntax = _expect_str(obj["version_syntax"], "manifest.json.version_syntax")
    if version_syntax != "semverish_v1":
        raise DataError(f"manifest.json.version_syntax: unsupported syntax {version_syntax!r}")
    files_obj = _expect_dict(obj["files"], "manifest.json.files")
    expected_names = ("vocab.json", "products.jsonl", "rules.jsonl", "sources.jsonl")
    _check_keys(files_obj, expected_names, (), "manifest.json.files")
    files: dict[str, str] = {}
    for file_name in expected_names:
        digest = _expect_pattern(
            files_obj[file_name],
            _SHA256_RE,
            f"manifest.json.files.{file_name}",
            "sha256 digest",
        )
        files[file_name] = digest
        expected = "sha256:" + hashlib.sha256(raws[file_name]).hexdigest()
        if digest != expected:
            raise DataError(f"manifest.json.files.{file_name}: digest mismatch")
    released_at: str | None = None
    if "released_at" in obj:
        released_at = _expect_pattern(
            obj["released_at"], _DATE_RE, "manifest.json.released_at", "date"
        )
    return Manifest(
        format_version=format_version,
        ruleset_version=ruleset_version,
        operators=operators,
        version_syntax=version_syntax,
        files=files,
        released_at=released_at,
    )


def _validate_vocab(value: object) -> Vocab:
    obj = _expect_dict(value, "vocab.json")
    _check_keys(
        obj,
        (
            "categories",
            "surfaces",
            "languages",
            "environment",
            "generic_names",
            "header_app_allowlist",
        ),
        (),
        "vocab.json",
    )
    categories = _validate_string_list(
        obj["categories"],
        "vocab.json.categories",
        pattern=_ID_RE,
        description="id",
    )
    surfaces = _validate_string_list(
        obj["surfaces"],
        "vocab.json.surfaces",
        pattern=_ID_RE,
        description="id",
    )
    languages = _validate_string_list(
        obj["languages"],
        "vocab.json.languages",
        pattern=_ID_RE,
        description="id",
    )
    environment_obj = _expect_dict(obj["environment"], "vocab.json.environment")
    _check_keys(environment_obj, ("os", "arch", "runtime"), (), "vocab.json.environment")
    environment: dict[str, dict[str, tuple[str, ...]]] = {}
    for category in ("os", "arch", "runtime"):
        category_path = f"vocab.json.environment.{category}"
        category_obj = _expect_dict(environment_obj[category], category_path)
        if not category_obj:
            raise DataError(f"{category_path}: must not be empty")
        mapping: dict[str, tuple[str, ...]] = {}
        seen_aliases: set[str] = set()
        for entry_id, aliases_value in category_obj.items():
            if _ID_RE.fullmatch(entry_id) is None:
                raise DataError(f"{category_path}: invalid id {entry_id!r}")
            aliases = _validate_string_list(
                aliases_value,
                f"{category_path}.{entry_id}",
                pattern=_PRINTABLE_RE,
                description="printable ASCII alias",
            )
            for alias in aliases:
                folded = alias.lower()
                if folded in seen_aliases:
                    raise DataError(f"{category_path}: ambiguous alias {alias!r}")
                seen_aliases.add(folded)
            mapping[entry_id] = aliases
        environment[category] = mapping
    generic_names = _validate_string_list(
        obj["generic_names"],
        "vocab.json.generic_names",
        pattern=_PRINTABLE_RE,
        description="printable ASCII string",
    )
    allowlist_items = _expect_list(obj["header_app_allowlist"], "vocab.json.header_app_allowlist")
    allowlist: list[tuple[str, str]] = []
    for index, item in enumerate(allowlist_items):
        item_path = f"vocab.json.header_app_allowlist[{index}]"
        item_obj = _expect_dict(item, item_path)
        _check_keys(item_obj, ("header", "value"), (), item_path)
        header = _expect_str(item_obj["header"], f"{item_path}.header")
        if header not in ("originator", "x-app"):
            raise DataError(f"{item_path}.header: invalid header {header!r}")
        header_value = _expect_pattern(
            item_obj["value"],
            _PRINTABLE_RE,
            f"{item_path}.value",
            "printable ASCII value",
        )
        allowlist.append((header, header_value))
    if len(set(allowlist)) != len(allowlist):
        raise DataError("vocab.json.header_app_allowlist: items must be unique")
    return Vocab(
        categories=categories,
        surfaces=surfaces,
        languages=languages,
        environment=environment,
        generic_names=frozenset(generic_names),
        header_app_allowlist=frozenset(allowlist),
    )


def _validate_product(value: object, path: str, vocab: Vocab) -> tuple[ProductRecord, str | None]:
    obj = _expect_dict(value, path)
    if "id" not in obj or "kind" not in obj or "name" not in obj:
        raise DataError(f"{path}: missing required product field(s)")
    product_id = _expect_str(obj["id"], f"{path}.id")
    kind = _expect_str(obj["kind"], f"{path}.kind")
    name = _expect_nonempty_str(obj["name"], f"{path}.name")
    common_optional = ("vendor", "homepage", "notes", "deprecated")
    brand: str | None = None
    product: str | None = None
    category: str | None = None
    language: str | None = None
    stainless_lang: str | None = None
    if kind == "app":
        _check_keys(
            obj,
            ("id", "kind", "brand", "product", "category", "name"),
            common_optional,
            path,
        )
        if _TARGET_PRODUCT_ID_RE.fullmatch(product_id) is None or "." not in product_id:
            raise DataError(f"{path}.id: invalid app id")
        brand = _expect_pattern(obj["brand"], _ID_RE, f"{path}.brand", "id")
        product = _expect_pattern(obj["product"], _ID_RE, f"{path}.product", "id")
        if product_id != f"{brand}.{product}":
            raise DataError(f"{path}.id: must equal brand + '.' + product")
        category = _expect_pattern(obj["category"], _ID_RE, f"{path}.category", "id")
        if category not in vocab.categories:
            raise DataError(f"{path}.category: not listed in vocab.categories")
    elif kind == "sdk":
        _check_keys(
            obj,
            ("id", "kind", "name"),
            ("language", "stainless_lang", *common_optional),
            path,
        )
        _expect_pattern(product_id, _ID_RE, f"{path}.id", "id")
        if "language" in obj:
            language = _expect_pattern(obj["language"], _ID_RE, f"{path}.language", "id")
            if language not in vocab.languages:
                raise DataError(f"{path}.language: not listed in vocab.languages")
        if "stainless_lang" in obj:
            stainless_lang = _expect_pattern(
                obj["stainless_lang"],
                _PRINTABLE_RE,
                f"{path}.stainless_lang",
                "printable ASCII string",
            )
    elif kind == "http":
        _check_keys(obj, ("id", "kind", "name"), common_optional, path)
        _expect_pattern(product_id, _ID_RE, f"{path}.id", "id")
    else:
        raise DataError(f"{path}.kind: unknown product kind {kind!r}")
    if "vendor" in obj:
        _expect_nonempty_str(obj["vendor"], f"{path}.vendor")
    if "homepage" in obj:
        homepage = _expect_str(obj["homepage"], f"{path}.homepage")
        if not homepage.startswith("https://"):
            raise DataError(f"{path}.homepage: must start with https://")
    if "notes" in obj:
        _expect_nonempty_str(obj["notes"], f"{path}.notes")
    replaced_by: str | None = None
    if "deprecated" in obj:
        replaced_by = _validate_deprecated(obj["deprecated"], f"{path}.deprecated")
    return (
        ProductRecord(
            id=product_id,
            kind=kind,
            name=name,
            brand=brand,
            product=product,
            category=category,
            language=language,
            stainless_lang=stainless_lang,
        ),
        replaced_by,
    )


def _validate_rule(
    value: object,
    path: str,
    vocab: Vocab,
    products: Mapping[str, ProductRecord],
    sources: Mapping[str, SourceRecord],
    *,
    require_test_only_source: bool = False,
) -> tuple[Rule, frozenset[str], str | None]:
    obj = _expect_dict(value, path)
    _check_keys(
        obj,
        (
            "rule_id",
            "target",
            "match",
            "confidence",
            "source_ids",
            "example_ids",
            "since",
        ),
        ("version", "notes", "deprecated", "verified_at"),
        path,
    )
    rule_id = _expect_str(obj["rule_id"], f"{path}.rule_id")
    if _RULE_ID_RE.fullmatch(rule_id) is None or len(rule_id) > 64:
        raise DataError(f"{path}.rule_id: invalid rule id")
    if rule_id == _RESERVED_RULE_ID:
        raise DataError(f"{path}.rule_id: reserved rule id")

    target = _expect_dict(obj["target"], f"{path}.target")
    if "dimension" not in target or "product_id" not in target:
        raise DataError(f"{path}.target: missing required field(s)")
    dimension = _expect_str(target["dimension"], f"{path}.target.dimension")
    if dimension not in ("app", "surface", "sdk", "http"):
        raise DataError(f"{path}.target.dimension: invalid dimension {dimension!r}")
    if dimension == "surface":
        _check_keys(target, ("dimension", "product_id", "value"), (), f"{path}.target")
    else:
        _check_keys(target, ("dimension", "product_id"), (), f"{path}.target")
    product_id = _expect_pattern(
        target["product_id"],
        _TARGET_PRODUCT_ID_RE,
        f"{path}.target.product_id",
        "product id",
    )
    product = products.get(product_id)
    if product is None:
        raise DataError(f"{path}.target.product_id: unknown product {product_id!r}")
    surface_value: str | None = None
    if dimension == "surface":
        surface_value = _expect_pattern(
            target["value"], _ID_RE, f"{path}.target.value", "surface id"
        )
        if surface_value not in vocab.surfaces:
            raise DataError(f"{path}.target.value: not listed in vocab.surfaces")
        if product.kind != "app":
            raise DataError(f"{path}.target.product_id: surface target must be an app product")
    elif dimension == "app":
        if product.kind != "app":
            raise DataError(f"{path}.target.product_id: app target must be an app product")
    elif dimension == "sdk":
        if product.kind != "sdk":
            raise DataError(f"{path}.target.product_id: sdk target must be an sdk product")
    elif product.kind != "http":
        raise DataError(f"{path}.target.product_id: http target must be an http product")

    if dimension == "surface" and "version" in obj:
        raise DataError(f"{path}.version: surface rules must not carry a version")

    match_items = _expect_list(obj["match"], f"{path}.match")
    if not match_items:
        raise DataError(f"{path}.match: must not be empty")
    ua_product: UaProductOp | None = None
    ua_lead: str | None = None
    comment_ops: list[CommentOp] = []
    comment_item: CommentItem | None = None
    header_eqs: list[HeaderEq] = []
    used_ops: set[str] = set()
    for index, match_value in enumerate(match_items):
        op_path = f"{path}.match[{index}]"
        op_obj = _expect_dict(match_value, op_path)
        op = _expect_str(op_obj.get("op"), f"{op_path}.op")
        if op not in SUPPORTED_OPERATORS:
            raise DataError(f"{op_path}.op: unknown operator {op!r}")
        used_ops.add(op)
        if op == "ua_product":
            _check_keys(op_obj, ("op", "names"), ("suffix_eq", "suffix_segments"), op_path)
            names = _validate_string_list(
                op_obj["names"],
                f"{op_path}.names",
                pattern=_PRINTABLE_RE,
                description="printable ASCII name",
            )
            for name in names:
                if name in vocab.generic_names:
                    raise DataError(f"{op_path}.names: generic name {name!r} is not allowed")
            suffix_eq: str | None = None
            suffix_segments: int | None = None
            if "suffix_eq" in op_obj:
                suffix_eq = _expect_pattern(
                    op_obj["suffix_eq"],
                    _PRINTABLE_RE,
                    f"{op_path}.suffix_eq",
                    "printable ASCII string",
                )
            if "suffix_segments" in op_obj:
                suffix_segments = _expect_int(
                    op_obj["suffix_segments"], f"{op_path}.suffix_segments"
                )
                if suffix_segments < 1 or suffix_segments > 16:
                    raise DataError(f"{op_path}.suffix_segments: must be between 1 and 16")
            if suffix_eq is not None and suffix_segments is not None:
                raise DataError(
                    f"{op_path}: suffix_eq and suffix_segments must not both be present"
                )
            if ua_product is not None:
                raise DataError(f"{path}.match: ua_product may appear at most once")
            ua_product = UaProductOp(
                names=frozenset(names), suffix_eq=suffix_eq, suffix_segments=suffix_segments
            )
        elif op in ("comment_eq", "comment_ne"):
            _check_keys(op_obj, ("op", "value"), (), op_path)
            comment_value = _expect_pattern(
                op_obj["value"], _PRINTABLE_RE, f"{op_path}.value", "printable ASCII string"
            )
            if op == "comment_eq":
                comment_ops.append(CommentEq(value=comment_value))
            else:
                comment_ops.append(CommentNe(value=comment_value))
        elif op == "comment_fields":
            _check_keys(op_obj, ("op", "prefix"), (), op_path)
            prefix = _validate_string_list(
                op_obj["prefix"],
                f"{op_path}.prefix",
                pattern=_PRINTABLE_RE,
                description="printable ASCII field",
                unique=False,
            )
            comment_ops.append(CommentFields(prefix=prefix))
        elif op == "comment_item":
            _check_keys(op_obj, ("op", "name", "from"), (), op_path)
            item_name = _expect_pattern(
                op_obj["name"], _PRINTABLE_RE, f"{op_path}.name", "printable ASCII name"
            )
            start = _expect_int(op_obj["from"], f"{op_path}.from")
            if start < 1 or start > 64:
                raise DataError(f"{op_path}.from: must be between 1 and 64")
            if comment_item is not None:
                raise DataError(f"{path}.match: comment_item may appear at most once")
            comment_item = CommentItem(name=item_name, start=start)
        elif op == "ua_lead":
            _check_keys(op_obj, ("op", "phrase"), (), op_path)
            phrase = _expect_pattern(
                op_obj["phrase"], _LEAD_PHRASE_RE, f"{op_path}.phrase", "leading phrase"
            )
            if ua_lead is not None:
                raise DataError(f"{path}.match: ua_lead may appear at most once")
            ua_lead = phrase
        else:
            _check_keys(op_obj, ("op", "header", "values"), (), op_path)
            header = _expect_str(op_obj["header"], f"{op_path}.header")
            if header not in ("originator", "x-app"):
                raise DataError(f"{op_path}.header: invalid header {header!r}")
            values = _validate_string_list(
                op_obj["values"],
                f"{op_path}.values",
                pattern=_PRINTABLE_RE,
                description="printable ASCII value",
            )
            header_eqs.append(
                HeaderEq(
                    signal_key="originator" if header == "originator" else "x_app", values=values
                )
            )

    if ua_product is None and ua_lead is None and not header_eqs:
        raise DataError(f"{path}.match: missing anchor operator")
    if ua_product is not None and ua_lead is not None:
        raise DataError(f"{path}.match: ua_product and ua_lead must not be combined")
    if (comment_ops or comment_item is not None) and ua_product is None:
        raise DataError(f"{path}.match: comment operators require ua_product")
    if ua_product is None and ua_lead is None:
        # Header-only rule.
        if dimension in ("sdk", "http"):
            raise DataError(f"{path}: header-only rule must not target {dimension}")
        if dimension == "app":
            for header_eq in header_eqs:
                header_name = "originator" if header_eq.signal_key == "originator" else "x-app"
                for value in header_eq.values:
                    if (header_name, value) not in vocab.header_app_allowlist:
                        raise DataError(f"{path}: header-only app rule value is not allowlisted")

    version_from = "none"
    version_index: int | None = None
    if "version" in obj:
        version_obj = _expect_dict(obj["version"], f"{path}.version")
        if "from" not in version_obj:
            raise DataError(f"{path}.version: missing required field 'from'")
        version_kind = _expect_str(version_obj["from"], f"{path}.version.from")
        if version_kind == "suffix_segment":
            _check_keys(version_obj, ("from", "index"), (), f"{path}.version")
            version_index = _expect_int(version_obj["index"], f"{path}.version.index")
            if version_index < 1 or version_index > 16:
                raise DataError(f"{path}.version.index: must be between 1 and 16")
            if (
                ua_product is None
                or ua_product.suffix_segments is None
                or ua_product.suffix_segments < version_index
            ):
                raise DataError(
                    f"{path}.version: suffix_segment requires ua_product.suffix_segments >= index"
                )
            version_from = version_kind
        elif version_kind in ("suffix", "next_token", "comment_item", "lead_suffix"):
            _check_keys(version_obj, ("from",), (), f"{path}.version")
            if version_kind == "suffix":
                if ua_product is None or ua_product.suffix_eq is not None:
                    raise DataError(f"{path}.version: suffix is incompatible with the operators")
            elif version_kind == "next_token":
                if ua_product is None or ua_product.suffix_eq is None:
                    raise DataError(f"{path}.version: next_token requires ua_product.suffix_eq")
            elif version_kind == "comment_item":
                if comment_item is None:
                    raise DataError(f"{path}.version: comment_item requires a comment_item")
            elif ua_lead is None:
                raise DataError(f"{path}.version: lead_suffix requires ua_lead")
            version_from = version_kind
        else:
            raise DataError(f"{path}.version.from: unknown extractor {version_kind!r}")

    confidence = _expect_str(obj["confidence"], f"{path}.confidence")
    if confidence not in ("high", "medium"):
        raise DataError(f"{path}.confidence: invalid confidence {confidence!r}")
    source_ids = _validate_string_list(
        obj["source_ids"],
        f"{path}.source_ids",
        pattern=_SOURCE_ID_RE,
        description="source id",
    )
    if require_test_only_source and source_ids != (_TEST_ONLY_SOURCE_ID,):
        raise DataError(
            f"{path} ({rule_id}): test-only extra rule must cite only "
            f"{_TEST_ONLY_SOURCE_ID!r}, got {list(source_ids)!r}"
        )
    missing_sources = [source_id for source_id in source_ids if source_id not in sources]
    if missing_sources:
        raise DataError(f"{path}.source_ids: unknown source id(s): {', '.join(missing_sources)}")
    if _TEST_ONLY_SOURCE_ID in source_ids and source_ids != (_TEST_ONLY_SOURCE_ID,):
        raise DataError(f"{path}.source_ids: {_TEST_ONLY_SOURCE_ID} must be the only source id")
    if all(sources[source_id].kind == "lead" for source_id in source_ids):
        raise DataError(f"{path}.source_ids: at least one non-lead source is required")
    verified = any(
        source_id != _TEST_ONLY_SOURCE_ID
        and sources[source_id].kind != "lead"
        and sources[source_id].status == "verified"
        for source_id in source_ids
    )
    _validate_string_list(
        obj["example_ids"],
        f"{path}.example_ids",
        pattern=_EXAMPLE_ID_RE,
        description="example id",
    )
    _expect_pattern(obj["since"], _SEMVER_RE, f"{path}.since", "semantic version")
    if "verified_at" in obj:
        _expect_pattern(obj["verified_at"], _DATE_RE, f"{path}.verified_at", "date")
    if ("verified_at" in obj) != verified:
        raise DataError(
            f"{path}.verified_at: must be present exactly when a non-lead source is verified"
        )
    if "notes" in obj:
        _expect_nonempty_str(obj["notes"], f"{path}.notes")
    replaced_by: str | None = None
    if "deprecated" in obj:
        replaced_by = _validate_deprecated(obj["deprecated"], f"{path}.deprecated")

    rule = Rule(
        rule_id=rule_id,
        dimension=dimension,
        product_id=product_id,
        surface_value=surface_value,
        confidence=cast(Confidence, confidence),
        ua_product=ua_product,
        comment_ops=tuple(comment_ops),
        comment_item=comment_item,
        ua_lead=ua_lead,
        header_eqs=tuple(header_eqs),
        version_from=version_from,
        version_index=version_index,
    )
    return rule, frozenset(used_ops), replaced_by


def _validate_source(value: object, path: str) -> tuple[str, SourceRecord]:
    obj = _expect_dict(value, path)
    _check_keys(
        obj,
        ("source_id", "kind", "license", "reuse_basis", "method", "status"),
        (
            "url",
            "revision",
            "path",
            "client_version",
            "verified_at",
            "notes",
        ),
        path,
    )
    source_id = _expect_pattern(obj["source_id"], _SOURCE_ID_RE, f"{path}.source_id", "source id")
    if source_id == _TEST_ONLY_SOURCE_ID:
        raise DataError(f"{path}.source_id: reserved source id")
    kind = _expect_str(obj["kind"], f"{path}.kind")
    if kind not in ("source_code", "vendor_docs", "self_capture", "lead"):
        raise DataError(f"{path}.kind: invalid source kind {kind!r}")
    if "url" in obj:
        url = _expect_str(obj["url"], f"{path}.url")
        if not url.startswith("https://"):
            raise DataError(f"{path}.url: must start with https://")
    if kind in ("source_code", "vendor_docs") and "url" not in obj:
        raise DataError(f"{path}.url: required for {kind}")
    for field in ("revision", "path", "client_version", "license", "notes"):
        if field in obj:
            _expect_nonempty_str(obj[field], f"{path}.{field}")
    reuse_basis = _expect_str(obj["reuse_basis"], f"{path}.reuse_basis")
    if reuse_basis not in ("fact_only", "own_work", "lead_only"):
        raise DataError(f"{path}.reuse_basis: invalid reuse basis {reuse_basis!r}")
    method = _expect_str(obj["method"], f"{path}.method")
    if method not in ("code_review", "loopback_capture", "docs", "lead"):
        raise DataError(f"{path}.method: invalid method {method!r}")
    status = _expect_str(obj["status"], f"{path}.status")
    if status not in ("verified", "pending"):
        raise DataError(f"{path}.status: invalid status {status!r}")
    if "verified_at" in obj:
        _expect_pattern(obj["verified_at"], _DATE_RE, f"{path}.verified_at", "date")
    if status == "verified" and "verified_at" not in obj:
        raise DataError(f"{path}.verified_at: required when status is verified")
    if status == "pending" and "verified_at" in obj:
        raise DataError(f"{path}.verified_at: must be omitted when status is pending")
    return source_id, SourceRecord(kind=kind, status=status)


def _read_data_files(data_dir: Path) -> dict[str, bytes]:
    raws: dict[str, bytes] = {}
    for name in _DATA_FILE_NAMES:
        try:
            raws[name] = (data_dir / name).read_bytes()
        except OSError as exc:
            raise DataError(f"cannot read packaged data file {name}: {exc}") from exc
    return raws


def _load_data(
    data_dir: Path,
) -> tuple[Manifest, Vocab, dict[str, ProductRecord], tuple[Rule, ...], dict[str, SourceRecord]]:
    raws = _read_data_files(data_dir)
    manifest = _validate_manifest(_load_json(raws["manifest.json"], "manifest.json"), raws)
    vocab = _validate_vocab(_load_json(raws["vocab.json"], "vocab.json"))

    products: dict[str, ProductRecord] = {}
    deprecated_products: list[tuple[str, str]] = []
    for index, record in enumerate(_load_jsonl(raws["products.jsonl"], "products.jsonl", "id")):
        product, replaced_by = _validate_product(record, f"products.jsonl:{index + 1}", vocab)
        if product.id in products:
            raise DataError(f"products.jsonl: duplicate id {product.id!r}")
        products[product.id] = product
        if replaced_by is not None:
            deprecated_products.append((product.id, replaced_by))
    for product_id, replaced_by in deprecated_products:
        if replaced_by not in products:
            raise DataError(
                f"products.jsonl: {product_id}: deprecated.replaced_by "
                f"unknown product {replaced_by!r}"
            )

    sources: dict[str, SourceRecord] = {}
    for index, record in enumerate(
        _load_jsonl(raws["sources.jsonl"], "sources.jsonl", "source_id")
    ):
        source_id, source = _validate_source(record, f"sources.jsonl:{index + 1}")
        if source_id in sources:
            raise DataError(f"sources.jsonl: duplicate source_id {source_id!r}")
        sources[source_id] = source

    rules: list[Rule] = []
    rule_ids: set[str] = set()
    deprecated_rules: list[tuple[str, str]] = []
    used_operators: set[str] = set()
    for index, record in enumerate(_load_jsonl(raws["rules.jsonl"], "rules.jsonl", "rule_id")):
        rule, rule_ops, replaced_by = _validate_rule(
            record, f"rules.jsonl:{index + 1}", vocab, products, sources
        )
        if rule.rule_id in rule_ids:
            raise DataError(f"rules.jsonl: duplicate rule_id {rule.rule_id!r}")
        rule_ids.add(rule.rule_id)
        if replaced_by is not None:
            deprecated_rules.append((rule.rule_id, replaced_by))
        used_operators.update(rule_ops)
        rules.append(rule)
    for rule_id, replaced_by in deprecated_rules:
        if replaced_by not in rule_ids:
            raise DataError(
                f"rules.jsonl: {rule_id}: deprecated.replaced_by unknown rule {replaced_by!r}"
            )
    manifest_operators = set(manifest.operators)
    if used_operators != manifest_operators:
        missing = sorted(used_operators - manifest_operators)
        unused = sorted(manifest_operators - used_operators)
        raise DataError(
            "manifest.json.operators differs from rules.jsonl operators "
            f"(missing: {missing}, unused: {unused})"
        )

    rules.sort(key=lambda rule: rule.rule_id.encode("utf-8"))
    return manifest, vocab, products, tuple(rules), sources


def build_engine(
    *,
    extra_rules: Sequence[Mapping[str, object]] = (),
    extra_products: Sequence[Mapping[str, object]] = (),
    data_dir: Path | None = None,
) -> Engine:
    """Build an engine from packaged data plus optional test-only overlays."""
    _, vocab, base_products, base_rules, _ = _load_data(data_dir or _PACKAGE_DATA_DIR)
    products = dict(base_products)
    deprecated_products: list[tuple[str, str]] = []
    for index, raw_record in enumerate(extra_products):
        record = _expect_dict(raw_record, f"extra_products[{index}]")
        product, replaced_by = _validate_product(record, f"extra_products[{index}]", vocab)
        if product.id in products:
            raise DataError(f"duplicate product id {product.id!r}")
        products[product.id] = product
        if replaced_by is not None:
            deprecated_products.append((product.id, replaced_by))
    for product_id, replaced_by in deprecated_products:
        if replaced_by not in products:
            raise DataError(
                f"extra_products: {product_id}: deprecated.replaced_by "
                f"unknown product {replaced_by!r}"
            )

    rules = list(base_rules)
    rule_ids = {rule.rule_id for rule in rules}
    extra_sources = {
        _TEST_ONLY_SOURCE_ID: SourceRecord(kind="test_only", status="test_only"),
    }
    deprecated_rules: list[tuple[str, str]] = []
    for index, raw_record in enumerate(extra_rules):
        record = _expect_dict(raw_record, f"extra_rules[{index}]")
        rule, _rule_ops, replaced_by = _validate_rule(
            record,
            f"extra_rules[{index}]",
            vocab,
            products,
            extra_sources,
            require_test_only_source=True,
        )
        if rule.rule_id in rule_ids:
            raise DataError(f"duplicate rule_id {rule.rule_id!r}")
        rule_ids.add(rule.rule_id)
        if replaced_by is not None:
            deprecated_rules.append((rule.rule_id, replaced_by))
        rules.append(rule)
    for rule_id, replaced_by in deprecated_rules:
        if replaced_by not in rule_ids:
            raise DataError(
                f"extra_rules: {rule_id}: deprecated.replaced_by unknown rule {replaced_by!r}"
            )
    rules.sort(key=lambda rule: rule.rule_id.encode("utf-8"))
    return Engine(rules=rules, products=products, vocab=vocab)


@lru_cache(maxsize=1)
def get_builtin_engine() -> Engine:
    return build_engine()
