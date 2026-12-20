"""Public API, types, bounds, README example and CLI checks."""

from __future__ import annotations

import copy
import dataclasses
import hashlib
import json
import os
import shutil
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pytest
from _helpers import FixtureSuite, decode_headers

import agent_ident
from agent_ident import (
    FORMAT_VERSION,
    RULESET_VERSION,
    App,
    Candidate,
    DataError,
    Environment,
    Http,
    Identification,
    Sdk,
    Signals,
    Surface,
    candidates,
    identify,
    resolve,
)
from agent_ident._engine import build_engine


def test_version_constants() -> None:
    assert FORMAT_VERSION == 1
    assert RULESET_VERSION == agent_ident.RULESET_VERSION
    assert RULESET_VERSION.count(".") == 2


def test_readme_example() -> None:
    headers = [
        (
            "User-Agent",
            "opencode/latest/1.19.5/cli ai-sdk-provider-utils/4.0.58 bun/1.3.5",
        )
    ]
    result = identify(headers)
    assert result.to_dict() == {
        "status": "matched",
        "app": {
            "brand": "opencode",
            "product": "opencode",
            "category": "coding_agent",
            "version": "1.19.5",
            "confidence": "medium",
            "rule": "opencode.opencode.ua_channel",
        },
    }
    readme = Path(agent_ident.__file__).resolve().parents[2] / "README.md"
    assert "opencode/latest/1.19.5/cli ai-sdk-provider-utils/4.0.58 bun/1.3.5" in readme.read_text(
        encoding="utf-8"
    )
    signals = Signals.from_headers(headers)
    matched = candidates(signals)
    assert resolve(signals, matched) == result


def test_identification_types_and_immutability() -> None:
    result = identify([("User-Agent", "curl/8.7.1")])
    assert dataclasses.is_dataclass(result)
    assert result.status == "matched"
    assert isinstance(result.http, Http)
    assert result.http.id == "curl"
    assert result.http.version == "8.7.1"
    assert result.http.confidence == "medium"
    assert result.http.rule == "http.curl.ua"
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.status = "unknown"
    candidate = Candidate(rule="http.curl.ua", version="8.7.1")
    with pytest.raises(dataclasses.FrozenInstanceError):
        candidate.version = None
    assert candidate.to_dict() == {"rule": "http.curl.ua", "version": "8.7.1"}
    assert Candidate(rule="x").to_dict() == {"rule": "x"}


def test_header_input_forms() -> None:
    expected = identify([("User-Agent", "curl/8.7.1")]).to_dict()
    assert identify([(b"user-agent", b"curl/8.7.1")]).to_dict() == expected
    assert identify({b"USER-AGENT": b"curl/8.7.1"}).to_dict() == expected
    assert identify({"User-Agent": "curl/8.7.1"}).to_dict() == expected
    assert identify(pair for pair in [("User-Agent", "curl/8.7.1")]).to_dict() == expected


def test_str_conversion_and_unencodable_values() -> None:
    assert identify([("User-Agent", "curl/8.7.1")]).status == "matched"
    assert identify([("User-Agent", "curl/8.7.1 \u00e9")]).to_dict() == {"status": "unknown"}
    assert identify([("User-Agent", "curl/8.7.1 \u0100")]).to_dict() == {"status": "unknown"}
    for value in (b"", b"   ", b"\x00", b"\xff", "é", "x" * 513, "curl/8.7.1\x00"):
        assert identify([("User-Agent", value)]).to_dict() == {"status": "unknown"}


def test_invalid_value_type_raises_type_error() -> None:
    for bad in (123, None, ["x"], 1.5, object()):
        with pytest.raises(TypeError):
            identify([("User-Agent", bad)])  # type: ignore[list-item]
        with pytest.raises(TypeError):
            identify({"User-Agent": bad})  # type: ignore[dict-item]
    with pytest.raises(TypeError):
        identify([(123, "curl/8.7.1")])  # type: ignore[list-item]


def test_signals_api() -> None:
    headers = [
        ("X-Stainless-Runtime-Version", "v22.12.0"),
        ("X-Stainless-Runtime", "node"),
        ("X-Stainless-Arch", "arm64"),
        ("X-Stainless-OS", "MacOS"),
        ("X-Stainless-Package-Version", "1.0.0"),
        ("X-Stainless-Lang", "python"),
        ("X-App", "cli"),
        ("ORIGINATOR", "my-agent"),
        ("user-agent", "MyCustomClient/1.0"),
    ]
    signals = Signals.from_headers(headers)
    assert signals.get("user-agent") == "MyCustomClient/1.0"
    assert signals.get("USER-AGENT") == "MyCustomClient/1.0"
    assert signals.get(" x-app ") is None
    assert signals.get("x-app") == "cli"
    assert signals.get("x-missing") is None
    assert signals.items() == [
        ("user-agent", "MyCustomClient/1.0"),
        ("originator", "my-agent"),
        ("x-app", "cli"),
        ("x-stainless-lang", "python"),
        ("x-stainless-package-version", "1.0.0"),
        ("x-stainless-os", "MacOS"),
        ("x-stainless-arch", "arm64"),
        ("x-stainless-runtime", "node"),
        ("x-stainless-runtime-version", "v22.12.0"),
    ]
    assert Signals.from_headers([("User-Agent", "   ")]).items() == []
    assert Signals.from_headers([]).items() == []


def test_candidates_and_resolve_public_api() -> None:
    headers = [("User-Agent", "OpenAI/JS 5.12.0 Anthropic/JS 0.60.0")]
    signals = Signals.from_headers(headers)
    matched = candidates(signals)
    assert [candidate.to_dict() for candidate in matched] == [
        {"rule": "anthropic.js.ua", "version": "0.60.0"},
        {"rule": "openai.js.ua", "version": "5.12.0"},
    ]
    resolved = resolve(signals, matched)
    assert resolved.to_dict() == {"status": "unknown", "conflicts": ["sdk"]}
    assert resolve(signals, list(reversed(matched))).to_dict() == resolved.to_dict()
    assert resolve(signals, []).to_dict() == {"status": "unknown"}
    assert identify(headers).to_dict() == resolved.to_dict()


def test_direct_resolve_normalises_candidate_versions() -> None:
    signals = Signals.from_headers([])
    invalid = resolve(signals, [Candidate(rule="http.curl.ua", version="x" * 2000)])
    assert invalid.to_dict() == {
        "status": "matched",
        "http": {"id": "curl", "confidence": "medium", "rule": "http.curl.ua"},
    }
    compact = json.dumps(invalid.to_dict(), ensure_ascii=False, separators=(",", ":"))
    assert len(compact.encode("utf-8")) <= 1536
    assert invalid.http is not None and invalid.http.version is None
    assert invalid.conflicts == ()

    equivalent = resolve(
        signals,
        [
            Candidate(rule="http.curl.ua", version="8.7.1+build.1"),
            Candidate(rule="http.curl.ua", version="8.7.1+build.2"),
        ],
    )
    assert equivalent.to_dict() == {
        "status": "matched",
        "http": {
            "id": "curl",
            "version": "8.7.1",
            "confidence": "medium",
            "rule": "http.curl.ua",
        },
    }
    assert equivalent.conflicts == ()

    mixed = resolve(
        signals,
        [
            Candidate(rule="http.curl.ua", version="8.7.1+meta"),
            Candidate(rule="http.curl.ua", version="not-a-version"),
        ],
    )
    assert mixed.http is not None and mixed.http.version == "8.7.1"
    assert mixed.conflicts == ()

    distinct = resolve(
        signals,
        [
            Candidate(rule="http.curl.ua", version="8.7.1"),
            Candidate(rule="http.curl.ua", version="8.7.2"),
        ],
    )
    assert distinct.http is not None and distinct.http.version is None
    assert distinct.conflicts == ("http",)


def test_environment_and_omission_rules() -> None:
    result = identify(
        [
            ("User-Agent", "OpenAI/JS 5.12.0"),
            ("x-stainless-lang", "js"),
            ("x-stainless-package-version", "5.12.0"),
            ("x-stainless-os", "Linux"),
            ("x-stainless-runtime", "node"),
            ("x-stainless-runtime-version", "v22.12.0"),
        ]
    )
    assert result.to_dict()["environment"] == {
        "os": "linux",
        "runtime": "node",
        "runtime_version": "22.12.0",
    }
    assert result.environment is not None
    assert result.environment.arch is None
    product_app = identify(
        [
            (
                "User-Agent",
                "codex-tui/0.178.0-alpha.5 (Mac OS 27.2.1; arm64) "
                "xterm-256color (codex-tui; 0.178.0-alpha.5)",
            ),
            ("originator", "codex-tui"),
        ]
    )
    assert product_app.to_dict() == {
        "status": "matched",
        "app": {
            "brand": "codex",
            "product": "codex",
            "category": "coding_agent",
            "version": "0.178.0-alpha.5",
            "confidence": "medium",
            "rule": "codex.codex.ua",
        },
        "surface": {"id": "cli", "confidence": "medium", "rule": "codex.codex.codex_tui"},
    }
    env_only = identify([("x-stainless-os", "Windows")])
    assert env_only.to_dict() == {"status": "unknown", "environment": {"os": "windows"}}
    assert env_only.app is None and env_only.sdk is None


def _assert_no_nulls_or_empty(value: Any) -> None:
    assert value is not None
    if isinstance(value, dict):
        if isinstance(value.get("environment"), dict):
            assert value["environment"]
        for key, item in value.items():
            if key in ("conflicts",):
                assert item
            _assert_no_nulls_or_empty(item)
    elif isinstance(value, list):
        assert value
        for item in value:
            _assert_no_nulls_or_empty(item)
    else:
        assert value != ""


def test_to_dict_has_no_nulls_or_empty_values() -> None:
    result = identify(
        [
            ("User-Agent", "OpenAI/Python 3.72.0"),
            ("x-stainless-os", "MacOS"),
        ]
    )
    as_dict = result.to_dict()
    _assert_no_nulls_or_empty(as_dict)
    json.dumps(as_dict)


def test_serialized_size_bound() -> None:
    worst = Identification(
        status="matched",
        app=App(
            brand="a" * 64,
            product="b" * 64,
            category="c" * 64,
            version="1" * 32,
            confidence="high",
            rule="d" * 32 + "." + "e" * 31,
        ),
        surface=Surface(id="s" * 64, confidence="high", rule="f" * 32 + "." + "g" * 31),
        sdk=Sdk(
            id="i" * 64,
            language="l" * 64,
            version="2" * 32,
            confidence="high",
            rule="h" * 32 + "." + "j" * 31,
        ),
        http=Http(id="k" * 64, version="3" * 32, confidence="high", rule="m" * 64),
        environment=Environment(
            os="o" * 64, arch="p" * 64, runtime="q" * 64, runtime_version="4" * 32
        ),
        conflicts=("app", "surface", "sdk", "http"),
    )
    compact = json.dumps(worst.to_dict(), ensure_ascii=False, separators=(",", ":"))
    assert len(compact.encode("utf-8")) <= 1536


def _copy_package_data(tmp_path: Path) -> Path:
    source = Path(agent_ident.__file__).resolve().parent / "_data"
    destination = tmp_path / "data"
    shutil.copytree(source, destination)
    return destination


def _rewrite_data_bytes(data_dir: Path, file_name: str, content: bytes) -> None:
    (data_dir / file_name).write_bytes(content)
    manifest_path = data_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"][file_name] = "sha256:" + hashlib.sha256(content).hexdigest()
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _rewrite_data_file(data_dir: Path, file_name: str, content: str) -> None:
    _rewrite_data_bytes(data_dir, file_name, content.encode("utf-8"))


def test_data_validation_errors(tmp_path: Path) -> None:
    data_dir = _copy_package_data(tmp_path / "good")
    assert build_engine(data_dir=data_dir).identify(Signals.from_headers([])).status == "unknown"

    bad_manifest = _copy_package_data(tmp_path / "bad-json")
    (bad_manifest / "manifest.json").write_text('{"broken":', encoding="utf-8", newline="\n")
    with pytest.raises(DataError):
        build_engine(data_dir=bad_manifest)

    bad_digest = _copy_package_data(tmp_path / "bad-digest")
    vocab_path = bad_digest / "vocab.json"
    vocab_path.write_bytes(vocab_path.read_bytes() + b" ")
    with pytest.raises(DataError):
        build_engine(data_dir=bad_digest)

    bad_rule = _copy_package_data(tmp_path / "bad-rule")
    rules_path = bad_rule / "rules.jsonl"
    lines = rules_path.read_text(encoding="utf-8").splitlines()
    first_rule = json.loads(lines[0])
    first_rule["match"].append({"op": "ua_product", "names": ["fixture-dup"]})
    lines[0] = json.dumps(first_rule, separators=(",", ":"))
    rules_path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    manifest_path = bad_rule / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["files"]["rules.jsonl"] = (
        "sha256:" + hashlib.sha256(rules_path.read_bytes()).hexdigest()
    )
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    with pytest.raises(DataError):
        build_engine(data_dir=bad_rule)

    bad_reference = _copy_package_data(tmp_path / "bad-reference")
    reference_rules = bad_reference / "rules.jsonl"
    reference_lines = reference_rules.read_text(encoding="utf-8").splitlines()
    reference_rule = json.loads(reference_lines[0])
    reference_rule["source_ids"] = ["missing-source"]
    reference_lines[0] = json.dumps(reference_rule, separators=(",", ":"))
    reference_rules.write_text("\n".join(reference_lines) + "\n", encoding="utf-8", newline="\n")
    reference_manifest_path = bad_reference / "manifest.json"
    reference_manifest = json.loads(reference_manifest_path.read_text(encoding="utf-8"))
    reference_manifest["files"]["rules.jsonl"] = (
        "sha256:" + hashlib.sha256(reference_rules.read_bytes()).hexdigest()
    )
    reference_manifest_path.write_text(
        json.dumps(reference_manifest, indent=2) + "\n", encoding="utf-8", newline="\n"
    )
    with pytest.raises(DataError):
        build_engine(data_dir=bad_reference)


def _make_rule_pending(data_dir: Path) -> tuple[str, str]:
    """Turn a verified single-rule source into a pending one with a pending rule."""
    rules_path = data_dir / "rules.jsonl"
    rules = [json.loads(line) for line in rules_path.read_text(encoding="utf-8").splitlines()]
    usage = Counter(source_id for record in rules for source_id in record["source_ids"])
    target = next(
        record
        for record in rules
        if len(record["source_ids"]) == 1 and usage[record["source_ids"][0]] == 1
    )
    rule_id = target["rule_id"]
    source_id = target["source_ids"][0]
    assert "verified_at" in target
    del target["verified_at"]
    _rewrite_data_file(
        data_dir,
        "rules.jsonl",
        "\n".join(json.dumps(record, separators=(",", ":")) for record in rules) + "\n",
    )

    sources_path = data_dir / "sources.jsonl"
    sources = [json.loads(line) for line in sources_path.read_text(encoding="utf-8").splitlines()]
    source = next(record for record in sources if record["source_id"] == source_id)
    assert source["status"] == "verified"
    source["status"] = "pending"
    del source["verified_at"]
    _rewrite_data_file(
        data_dir,
        "sources.jsonl",
        "\n".join(json.dumps(record, separators=(",", ":")) for record in sources) + "\n",
    )
    return rule_id, source_id


def test_rule_verified_at_matches_source_status(tmp_path: Path) -> None:
    good = _copy_package_data(tmp_path / "pending-rule-without-date")
    rule_id, _ = _make_rule_pending(good)
    assert build_engine(data_dir=good).get_rule(rule_id) is not None

    pending_with_date = _copy_package_data(tmp_path / "pending-rule-with-date")
    dated_rule_id, _ = _make_rule_pending(pending_with_date)
    rules_path = pending_with_date / "rules.jsonl"
    lines = rules_path.read_text(encoding="utf-8").splitlines()
    pending_index = next(
        index for index, line in enumerate(lines) if json.loads(line)["rule_id"] == dated_rule_id
    )
    dated_rule = json.loads(lines[pending_index])
    assert "verified_at" not in dated_rule
    dated_rule["verified_at"] = "2026-12-19"
    lines[pending_index] = json.dumps(dated_rule, separators=(",", ":"))
    _rewrite_data_file(pending_with_date, "rules.jsonl", "\n".join(lines) + "\n")
    with pytest.raises(DataError, match="verified_at"):
        build_engine(data_dir=pending_with_date)

    verified_without_date = _copy_package_data(tmp_path / "verified-rule-without-date")
    verified_rules_path = verified_without_date / "rules.jsonl"
    verified_lines = verified_rules_path.read_text(encoding="utf-8").splitlines()
    verified_rule = json.loads(verified_lines[0])
    assert "verified_at" in verified_rule
    del verified_rule["verified_at"]
    verified_lines[0] = json.dumps(verified_rule, separators=(",", ":"))
    _rewrite_data_file(verified_without_date, "rules.jsonl", "\n".join(verified_lines) + "\n")
    with pytest.raises(DataError, match="verified_at"):
        build_engine(data_dir=verified_without_date)


def test_pending_source_with_verified_at_is_rejected(tmp_path: Path) -> None:
    data_dir = _copy_package_data(tmp_path / "pending-source-with-date")
    _, source_id = _make_rule_pending(data_dir)
    sources_path = data_dir / "sources.jsonl"
    lines = sources_path.read_text(encoding="utf-8").splitlines()
    for index, line in enumerate(lines):
        record = json.loads(line)
        if record["source_id"] == source_id:
            assert record["status"] == "pending"
            assert "verified_at" not in record
            record["verified_at"] = "2026-12-19"
            lines[index] = json.dumps(record, separators=(",", ":"))
            break
    else:
        raise AssertionError(f"source {source_id} not found")
    _rewrite_data_file(data_dir, "sources.jsonl", "\n".join(lines) + "\n")
    with pytest.raises(DataError, match="verified_at"):
        build_engine(data_dir=data_dir)


def test_builtin_rule_rejects_test_only_source(tmp_path: Path) -> None:
    data_dir = _copy_package_data(tmp_path / "builtin-test-source")
    rules_path = data_dir / "rules.jsonl"
    lines = rules_path.read_text(encoding="utf-8").splitlines()
    record = json.loads(lines[0])
    record["source_ids"] = ["test-only-fixture"]
    record.pop("verified_at", None)
    lines[0] = json.dumps(record, separators=(",", ":"))
    _rewrite_data_file(data_dir, "rules.jsonl", "\n".join(lines) + "\n")
    with pytest.raises(DataError, match="test-only-fixture"):
        build_engine(data_dir=data_dir)


def test_extra_rules_accept_test_only_fixture() -> None:
    suite = FixtureSuite()
    record = suite.test_rules["fixture.alt.ua"]
    engine = build_engine(
        extra_rules=[record],
        extra_products=suite.test_products,
    )
    assert engine.get_rule("fixture.alt.ua") is not None
    assert engine.get_product("codex.fixture_alt") is not None
    assert [
        candidate.to_dict()
        for candidate in engine.candidates(
            Signals.from_headers([("User-Agent", "fixture-alt/1.0")])
        )
    ] == [{"rule": "fixture.alt.ua", "version": "1.0"}]

    dated = dict(record)
    dated["verified_at"] = "2026-12-19"
    with pytest.raises(DataError, match="verified_at"):
        build_engine(extra_rules=[dated], extra_products=suite.test_products)

    mixed = dict(record)
    mixed["rule_id"] = "fixture.alt.mixed"
    mixed["source_ids"] = ["test-only-fixture", "curl-src"]
    with pytest.raises(DataError, match=r"fixture\.alt\.mixed.*test-only-fixture"):
        build_engine(extra_rules=[mixed], extra_products=suite.test_products)


def test_extra_rules_reject_builtin_sources() -> None:
    data_dir = Path(agent_ident.__file__).resolve().parent / "_data"
    first_rule = json.loads((data_dir / "rules.jsonl").read_text(encoding="utf-8").splitlines()[0])
    record = copy.deepcopy(first_rule)
    record["rule_id"] = "fixture.test.extra"
    assert "verified_at" in record
    assert record["source_ids"] != ["test-only-fixture"]
    with pytest.raises(DataError, match=r"fixture\.test\.extra.*test-only-fixture"):
        build_engine(extra_rules=[record])


def test_fixture_alt_ua_loads() -> None:
    suite = FixtureSuite()
    engine = suite.engine_for(["fixture.alt.ua"])
    rule = engine.get_rule("fixture.alt.ua")
    assert rule is not None
    assert rule.product_id == "codex.fixture_alt"


@pytest.mark.parametrize("rule_id", ["fixture.alt.agent_sdk", "fixture.alt.cli"])
def test_test_only_rules_require_test_only_products(rule_id: str) -> None:
    suite = FixtureSuite()
    with pytest.raises(DataError, match="unknown product"):
        build_engine(extra_rules=[suite.test_rules[rule_id]])
    engine = build_engine(
        extra_rules=[suite.test_rules[rule_id]],
        extra_products=suite.test_products,
    )
    assert engine.get_rule(rule_id) is not None


def _comment_item_rule(suite: FixtureSuite, from_value: int) -> dict[str, Any]:
    record = copy.deepcopy(suite.test_rules["fixture.alt.agent_sdk"])
    for op in record["match"]:
        if op["op"] == "comment_item":
            op["from"] = from_value
            break
    else:
        raise AssertionError("fixture rule has no comment_item operator")
    return record


@pytest.mark.parametrize("from_value", [0, 65])
def test_comment_item_from_bound_is_enforced(from_value: int) -> None:
    suite = FixtureSuite()
    record = _comment_item_rule(suite, from_value)
    with pytest.raises(DataError, match=r"\.from: must be between 1 and 64"):
        build_engine(extra_rules=[record], extra_products=suite.test_products)


@pytest.mark.parametrize("from_value", [1, 64])
def test_comment_item_from_bound_accepts_endpoints(from_value: int) -> None:
    suite = FixtureSuite()
    record = _comment_item_rule(suite, from_value)
    engine = build_engine(extra_rules=[record], extra_products=suite.test_products)
    assert engine.get_rule("fixture.alt.agent_sdk") is not None


def test_surface_rule_version_is_rejected(tmp_path: Path) -> None:
    data_dir = _copy_package_data(tmp_path / "surface-version")
    rules_path = data_dir / "rules.jsonl"
    lines = rules_path.read_text(encoding="utf-8").splitlines()
    rule_record: dict[str, Any] | None = None
    for index, line in enumerate(lines):
        record = json.loads(line)
        if record["rule_id"] == "codex.codex.codex_tui":
            rule_record = record
            mutated = dict(record)
            mutated["version"] = {"from": "suffix"}
            lines[index] = json.dumps(mutated, separators=(",", ":"))
            break
    assert rule_record is not None
    _rewrite_data_file(data_dir, "rules.jsonl", "\n".join(lines) + "\n")
    with pytest.raises(DataError, match="surface rules must not carry a version"):
        build_engine(data_dir=data_dir)

    extra = dict(rule_record)
    extra["rule_id"] = "codex.codex.codex_tui_versioned"
    extra["version"] = {"from": "suffix"}
    with pytest.raises(DataError, match="surface rules must not carry a version"):
        build_engine(extra_rules=[extra])


@pytest.mark.parametrize(
    "os_entries",
    [
        pytest.param(
            {"android": ["Android", "Linux"], "linux": ["LINUX"]},
            id="android-first",
        ),
        pytest.param(
            {"linux": ["LINUX"], "android": ["Android", "Linux"]},
            id="linux-first",
        ),
    ],
)
def test_environment_alias_collision_is_rejected(
    tmp_path: Path, os_entries: dict[str, list[str]]
) -> None:
    data_dir = _copy_package_data(tmp_path / "alias-collision")
    vocab_path = data_dir / "vocab.json"
    vocab = json.loads(vocab_path.read_text(encoding="utf-8"))
    vocab["environment"]["os"] = os_entries
    _rewrite_data_file(data_dir, "vocab.json", json.dumps(vocab, indent=2) + "\n")
    with pytest.raises(DataError, match="ambiguous alias"):
        build_engine(data_dir=data_dir)


def test_corrupt_json_snapshots_raise_data_error(tmp_path: Path) -> None:
    huge_int = _copy_package_data(tmp_path / "huge-int")
    (huge_int / "manifest.json").write_text("1" * 5000, encoding="utf-8", newline="\n")
    with pytest.raises(DataError, match=r"manifest\.json"):
        build_engine(data_dir=huge_int)

    deep_nesting = _copy_package_data(tmp_path / "deep-nesting")
    (deep_nesting / "manifest.json").write_text(
        "[" * 1500 + "]" * 1500, encoding="utf-8", newline="\n"
    )
    with pytest.raises(DataError, match=r"manifest\.json"):
        build_engine(data_dir=deep_nesting)

    huge_int_jsonl = _copy_package_data(tmp_path / "huge-int-jsonl")
    _rewrite_data_file(huge_int_jsonl, "products.jsonl", "1" * 5000 + "\n")
    with pytest.raises(DataError, match=r"products\.jsonl:1"):
        build_engine(data_dir=huge_int_jsonl)

    deep_nesting_jsonl = _copy_package_data(tmp_path / "deep-nesting-jsonl")
    _rewrite_data_file(deep_nesting_jsonl, "rules.jsonl", "[" * 1500 + "]" * 1500 + "\n")
    with pytest.raises(DataError, match=r"rules\.jsonl:1"):
        build_engine(data_dir=deep_nesting_jsonl)


def test_jsonl_requires_final_lf(tmp_path: Path) -> None:
    data_dir = _copy_package_data(tmp_path / "no-final-lf")
    products = (data_dir / "products.jsonl").read_text(encoding="utf-8")
    assert products.endswith("\n")
    _rewrite_data_file(data_dir, "products.jsonl", products[:-1])
    with pytest.raises(DataError, match=r"missing final LF"):
        build_engine(data_dir=data_dir)


@pytest.mark.parametrize(
    ("second_line", "message"),
    [
        pytest.param(b'{"id":"\xff"}\n', "invalid UTF-8", id="invalid-utf8"),
        pytest.param(b'{"id":"x"}\r\n', "CR line endings", id="carriage-return"),
    ],
)
def test_jsonl_decode_errors_include_line_number(
    tmp_path: Path, second_line: bytes, message: str
) -> None:
    data_dir = _copy_package_data(tmp_path / "bad-bytes")
    first_line = (data_dir / "products.jsonl").read_bytes().split(b"\n", 1)[0] + b"\n"
    _rewrite_data_bytes(data_dir, "products.jsonl", first_line + second_line)
    with pytest.raises(DataError, match=rf"products\.jsonl:2:.*{message}"):
        build_engine(data_dir=data_dir)


def test_deprecated_replaced_by_references_are_validated(tmp_path: Path) -> None:
    product_dir = _copy_package_data(tmp_path / "missing-product")
    products_path = product_dir / "products.jsonl"
    product_lines = products_path.read_text(encoding="utf-8").splitlines()
    product = json.loads(product_lines[0])
    product["deprecated"] = {"since": "0.1.0", "replaced_by": "missing.product"}
    product_lines[0] = json.dumps(product, separators=(",", ":"))
    _rewrite_data_file(product_dir, "products.jsonl", "\n".join(product_lines) + "\n")
    with pytest.raises(DataError, match=r"unknown product 'missing\.product'"):
        build_engine(data_dir=product_dir)

    rule_dir = _copy_package_data(tmp_path / "missing-rule")
    rules_path = rule_dir / "rules.jsonl"
    rule_lines = rules_path.read_text(encoding="utf-8").splitlines()
    rule = json.loads(rule_lines[0])
    rule["deprecated"] = {"since": "0.1.0", "replaced_by": "missing.rule.id"}
    rule_lines[0] = json.dumps(rule, separators=(",", ":"))
    _rewrite_data_file(rule_dir, "rules.jsonl", "\n".join(rule_lines) + "\n")
    with pytest.raises(DataError, match=r"unknown rule 'missing\.rule\.id'"):
        build_engine(data_dir=rule_dir)


def test_deprecated_replaced_by_allows_forward_references(tmp_path: Path) -> None:
    data_dir = _copy_package_data(tmp_path / "forward-refs")
    products_path = data_dir / "products.jsonl"
    product_lines = products_path.read_text(encoding="utf-8").splitlines()
    first_product = json.loads(product_lines[0])
    second_product = json.loads(product_lines[1])
    first_product["deprecated"] = {
        "since": "0.1.0",
        "replaced_by": second_product["id"],
    }
    product_lines[0] = json.dumps(first_product, separators=(",", ":"))
    _rewrite_data_file(data_dir, "products.jsonl", "\n".join(product_lines) + "\n")

    rules_path = data_dir / "rules.jsonl"
    rule_lines = rules_path.read_text(encoding="utf-8").splitlines()
    first_rule = json.loads(rule_lines[0])
    second_rule = json.loads(rule_lines[1])
    first_rule["deprecated"] = {
        "since": "0.1.0",
        "replaced_by": second_rule["rule_id"],
    }
    rule_lines[0] = json.dumps(first_rule, separators=(",", ":"))
    _rewrite_data_file(data_dir, "rules.jsonl", "\n".join(rule_lines) + "\n")

    engine = build_engine(data_dir=data_dir)
    assert engine.get_product(first_product["id"]) is not None
    assert engine.get_rule(first_rule["rule_id"]) is not None


def test_manifest_operators_must_match_rules(tmp_path: Path) -> None:
    unused_dir = _copy_package_data(tmp_path / "unused-operator")
    rules_path = unused_dir / "rules.jsonl"
    lines = [
        line
        for line in rules_path.read_text(encoding="utf-8").splitlines()
        if not any(op["op"] == "comment_ne" for op in json.loads(line)["match"])
    ]
    _rewrite_data_file(unused_dir, "rules.jsonl", "\n".join(lines) + "\n")
    with pytest.raises(DataError, match=r"manifest\.json\.operators differs"):
        build_engine(data_dir=unused_dir)

    missing_dir = _copy_package_data(tmp_path / "missing-operator")
    manifest_path = missing_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["operators"] = [op for op in manifest["operators"] if op != "ua_product"]
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    with pytest.raises(DataError, match=r"manifest\.json\.operators differs"):
        build_engine(data_dir=missing_dir)


def test_extra_rules_use_their_own_operator_contract(tmp_path: Path) -> None:
    comment_ops = {"comment_fields", "comment_item"}
    data_dir = _copy_package_data(tmp_path / "without-comment-operators")
    rules_path = data_dir / "rules.jsonl"
    lines = [
        line
        for line in rules_path.read_text(encoding="utf-8").splitlines()
        if not any(op["op"] in comment_ops for op in json.loads(line)["match"])
    ]
    _rewrite_data_file(data_dir, "rules.jsonl", "\n".join(lines) + "\n")
    manifest_path = data_dir / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["operators"] = [op for op in manifest["operators"] if op not in comment_ops]
    manifest_path.write_text(
        json.dumps(manifest, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )

    suite = FixtureSuite()
    engine = build_engine(
        data_dir=data_dir,
        extra_rules=[
            suite.test_rules["fixture.alt.agent_sdk"],
            suite.test_rules["fixture.alt.cli"],
            suite.test_rules["fixture.alt.ua"],
        ],
        extra_products=suite.test_products,
    )
    for rule_id in ("fixture.alt.agent_sdk", "fixture.alt.cli", "fixture.alt.ua"):
        assert engine.get_rule(rule_id) is not None
    signals = Signals.from_headers(
        [("User-Agent", "fixture-alt/1.0 (external, cli, agent-sdk/1.2)")]
    )
    assert [candidate.to_dict() for candidate in engine.candidates(signals)] == [
        {"rule": "fixture.alt.agent_sdk", "version": "1.2"},
        {"rule": "fixture.alt.cli"},
        {"rule": "fixture.alt.ua", "version": "1.0"},
    ]


def test_cli_jsonl_entry_point() -> None:
    suite = FixtureSuite()
    selected_ids = [
        "codex-tui-interactive",
        "openai-python-full-env",
        "extract-control-byte",
        "empty-request",
    ]
    cases_by_id = {case["id"]: case for case in suite.cases}
    cases = [cases_by_id[case_id] for case_id in selected_ids]
    payload = "\n".join(json.dumps({"headers": case["headers"]}) for case in cases) + "\n"
    source_root = str(Path(agent_ident.__file__).resolve().parent.parent)
    env = os.environ.copy()
    existing = env.get("PYTHONPATH")
    env["PYTHONPATH"] = source_root if not existing else source_root + os.pathsep + existing
    completed = subprocess.run(
        [sys.executable, "-m", "agent_ident._cli"],
        input=payload,
        capture_output=True,
        text=True,
        env=env,
        check=True,
    )
    output_lines = completed.stdout.splitlines()
    assert len(output_lines) == len(cases)
    for case, line in zip(cases, output_lines, strict=True):
        parsed = json.loads(line)
        assert line == json.dumps(parsed, ensure_ascii=False, separators=(",", ":"))
        assert parsed == {"expected": case["expected"], "candidates": case["candidates"]}


def test_fixture_decoder_matches_public_api() -> None:
    suite = FixtureSuite()
    for case in suite.cases[:10]:
        if case.get("test_rules"):
            continue
        headers = decode_headers(case["headers"])
        assert identify(headers).to_dict() == case["expected"]
