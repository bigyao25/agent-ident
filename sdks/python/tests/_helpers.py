"""Shared helpers for the Python SDK tests."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agent_ident._engine import Engine, build_engine


def repo_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / "data" / "manifest.json").is_file():
            return parent
    raise RuntimeError("repository root not found")


def decode_headers(headers: list[list[Any]]) -> list[tuple[bytes, bytes]]:
    """Decode the fixture header encoding into raw byte pairs."""
    result: list[tuple[bytes, bytes]] = []
    for name, value in headers:
        name_bytes = name.encode("utf-8")
        if isinstance(value, dict):
            value_bytes = bytes.fromhex(value["hex"])
        else:
            value_bytes = value.encode("utf-8")
        result.append((name_bytes, value_bytes))
    return result


class FixtureSuite:
    def __init__(self) -> None:
        root = repo_root()
        self.root = root
        fixtures = root / "fixtures"
        self.cases: list[dict[str, Any]] = [
            json.loads(line)
            for line in (fixtures / "cases.jsonl").read_text(encoding="utf-8").splitlines()
            if line
        ]
        self.test_rules: dict[str, dict[str, Any]] = {
            record["rule_id"]: record
            for record in (
                json.loads(line)
                for line in (fixtures / "test_rules.jsonl").read_text(encoding="utf-8").splitlines()
                if line
            )
        }
        self.test_products: list[dict[str, Any]] = [
            json.loads(line)
            for line in (fixtures / "test_products.jsonl").read_text(encoding="utf-8").splitlines()
            if line
        ]
        self._engines: dict[tuple[str, ...], Engine] = {}

    def engine_for(self, test_rule_ids: list[str] | None) -> Engine:
        key = tuple(sorted(test_rule_ids or []))
        if key not in self._engines:
            extra_rules = [self.test_rules[rule_id] for rule_id in key]
            self._engines[key] = build_engine(
                extra_rules=extra_rules,
                extra_products=self.test_products if extra_rules else (),
            )
        return self._engines[key]
