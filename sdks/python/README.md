# agent-ident (Python)

Identify AI coding agents, desktop clients, SDKs and HTTP libraries from HTTP
request headers. Pure Python, no dependencies, CPython 3.10+ and PyPy.

The [SDK specification](https://github.com/hy-ty/agent-ident/blob/main/spec/sdk.md)
describes the public API.

Results are for observability only. Headers can be forged; never use the
result for authentication, authorization, billing or rate limiting.

## Usage

```python
from agent_ident import candidates, identify, Signals, resolve

headers = [
    (
        "User-Agent",
        "opencode/latest/1.19.5/cli ai-sdk-provider-utils/4.0.58 bun/1.3.5",
    )
]
result = identify(headers)
print(result.to_dict())
# {
#   "status": "matched",
#   "app": {
#     "brand": "opencode",
#     "product": "opencode",
#     "category": "coding_agent",
#     "version": "1.19.5",
#     "confidence": "medium",
#     "rule": "opencode.opencode.ua_channel",
#   },
# }

signals = Signals.from_headers(headers)
matched = candidates(signals)
assert resolve(signals, matched) == result
```

`identify` accepts an iterable of `(name, value)` pairs (duplicates preserved)
or a mapping, with `str` or `bytes` names and values. `str` values are
converted to bytes using Latin-1; characters above U+00FF make that header
absent. Invalid value types raise `TypeError`.

The result is a frozen `Identification` dataclass whose `to_dict()` method
returns exactly the JSON value described by `spec/output.md`. The
`RULESET_VERSION` constant equals the package version and the embedded data
manifest.

## Development

From `sdks/python`:

```sh
python -m pytest
ruff check
ruff format --check
mypy --strict src
```

## License

Code: MIT OR Apache-2.0. Packaged ruleset: CC0-1.0.
