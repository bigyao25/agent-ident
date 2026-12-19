"""Rule-order and candidate-order independence."""

from __future__ import annotations

import random

from _helpers import FixtureSuite, decode_headers

from agent_ident import Signals
from agent_ident._engine import Engine


def test_rule_table_shuffle_independence() -> None:
    suite = FixtureSuite()
    rule_keys = {tuple(sorted(case.get("test_rules") or [])) for case in suite.cases}

    for seed in range(30):
        shuffled_engines: dict[tuple[str, ...], Engine] = {}
        for key in rule_keys:
            engine = suite.engine_for(list(key))
            rules = list(engine.rules)
            random.Random(seed).shuffle(rules)
            shuffled_engines[key] = Engine(
                rules=rules, products=engine.products, vocab=engine.vocab
            )

        for case in suite.cases:
            key = tuple(sorted(case.get("test_rules") or []))
            engine = shuffled_engines[key]
            signals = Signals.from_headers(decode_headers(case["headers"]))
            assert engine.identify(signals).to_dict() == case["expected"], (seed, case["id"])
            assert [candidate.to_dict() for candidate in engine.candidates(signals)] == case[
                "candidates"
            ], (seed, case["id"])


def test_candidate_input_order_independence() -> None:
    suite = FixtureSuite()
    for case in suite.cases:
        if len(case["candidates"]) < 2:
            continue
        engine = suite.engine_for(case.get("test_rules"))
        signals = Signals.from_headers(decode_headers(case["headers"]))
        candidates = engine.candidates(signals)
        expected = case["expected"]
        assert engine.resolve(signals, list(reversed(candidates))).to_dict() == expected
        rng = random.Random(case["id"])
        for _ in range(10):
            shuffled = list(candidates)
            rng.shuffle(shuffled)
            assert engine.resolve(signals, shuffled).to_dict() == expected
