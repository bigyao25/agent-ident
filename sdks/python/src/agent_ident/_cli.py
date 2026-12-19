"""Private JSONL stdin/stdout entry point used by differential tests."""

from __future__ import annotations

import json
import sys
from typing import Any, cast

from ._engine import Engine, get_builtin_engine
from ._signals import Signals


def _decode_headers(value: object) -> list[tuple[bytes, bytes]]:
    if not isinstance(value, list):
        raise TypeError("headers must be a list of pairs")
    result: list[tuple[bytes, bytes]] = []
    for raw_pair in value:
        if not isinstance(raw_pair, list) or len(raw_pair) != 2:
            raise TypeError("each header must be a two-element list")
        raw_name, raw_value = raw_pair
        if not isinstance(raw_name, str):
            raise TypeError("header name must be a string")
        name = raw_name.encode("utf-8")
        if isinstance(raw_value, str):
            header_value = raw_value.encode("utf-8")
        elif isinstance(raw_value, dict):
            hex_value = raw_value.get("hex")
            if not isinstance(hex_value, str):
                raise TypeError("header object must contain a hex string")
            header_value = bytes.fromhex(hex_value)
        else:
            raise TypeError('header value must be a string or {"hex": ...}')
        result.append((name, header_value))
    return result


def main() -> None:
    engine: Engine = get_builtin_engine()
    for line in sys.stdin.buffer:
        if not line.strip():
            continue
        obj = cast(object, json.loads(line.decode("utf-8")))
        if not isinstance(obj, dict) or "headers" not in obj:
            raise ValueError("input line must be an object with a headers field")
        signals = Signals.from_headers(_decode_headers(obj["headers"]))
        result = engine.identify(signals)
        payload: dict[str, Any] = {
            "expected": result.to_dict(),
            "candidates": [candidate.to_dict() for candidate in engine.candidates(signals)],
        }
        sys.stdout.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
