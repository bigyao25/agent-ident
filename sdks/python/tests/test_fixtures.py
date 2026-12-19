"""Run all shared test vectors against the Python implementation."""

from __future__ import annotations

import json
from typing import Any

import pytest
from _helpers import FixtureSuite, decode_headers

from agent_ident import Signals, candidates, identify

SUITE = FixtureSuite()
CASE_IDS = [case["id"] for case in SUITE.cases]


@pytest.mark.parametrize("case", SUITE.cases, ids=CASE_IDS)
def test_shared_fixture(case: dict[str, Any]) -> None:
    engine = SUITE.engine_for(case.get("test_rules"))
    signals = Signals.from_headers(decode_headers(case["headers"]))

    result = engine.identify(signals)
    result_dict = result.to_dict()
    assert result_dict == case["expected"], case["id"]
    assert result.status == case["expected"]["status"]
    assert result.conflicts == tuple(case["expected"].get("conflicts", ()))

    candidate_dicts = [candidate.to_dict() for candidate in engine.candidates(signals)]
    assert candidate_dicts == case["candidates"], case["id"]

    if "signals" in case:
        assert signals._as_signal_dict() == case["signals"], case["id"]

    compact = json.dumps(result_dict, ensure_ascii=False, separators=(",", ":"))
    assert len(compact.encode("utf-8")) <= 1536, case["id"]


def test_candidate_sorting_no_version_first() -> None:
    engine = SUITE.engine_for(None)
    codex_signals = Signals.from_headers(
        decode_headers([["User-Agent", "codex-tui/0.179.0"], ["originator", "codex-tui"]])
    )
    assert [(c.rule, c.version) for c in engine.candidates(codex_signals)] == [
        ("codex.codex.codex_tui", None),
        ("codex.codex.ua", "0.179.0"),
    ]
    curl_signals = Signals.from_headers(
        decode_headers([["User-Agent", "curl/1+a curl/bad curl/1+b"]])
    )
    assert [(c.rule, c.version) for c in engine.candidates(curl_signals)] == [
        ("http.curl.ua", None),
        ("http.curl.ua", "1"),
        ("http.curl.ua", "1"),
    ]


def test_public_api_matches_all_builtin_cases() -> None:
    builtin_cases = [case for case in SUITE.cases if not case.get("test_rules")]
    assert builtin_cases
    checked = 0
    for case in builtin_cases:
        headers = decode_headers(case["headers"])
        assert identify(headers).to_dict() == case["expected"], case["id"]
        signals = Signals.from_headers(headers)
        assert [candidate.to_dict() for candidate in candidates(signals)] == case["candidates"], (
            case["id"]
        )
        checked += 1
    assert checked == len(builtin_cases)


def test_all_cases_are_present() -> None:
    assert len(SUITE.cases) == len({case["id"] for case in SUITE.cases})
    assert len(SUITE.cases) > 0
