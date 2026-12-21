# agent-ident

[![CI](https://github.com/hy-ty/agent-ident/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/hy-ty/agent-ident/actions/workflows/ci.yml)
[![crates.io](https://img.shields.io/crates/v/agent-ident.svg)](https://crates.io/crates/agent-ident)
[![docs.rs](https://docs.rs/agent-ident/badge.svg)](https://docs.rs/agent-ident)
[![PyPI](https://img.shields.io/pypi/v/agent-ident.svg)](https://pypi.org/project/agent-ident/)

Identify the AI coding agents, desktop clients, SDKs and HTTP libraries that
call LLM APIs, from HTTP request headers, as low-cardinality stable ids for
gateways, proxies and observability tools.

## What it does

* Reads at most nine request headers (`User-Agent`, `originator`, `x-app` and
  six `x-stainless-*` headers) and never looks at anything else.
* Reports up to four independent dimensions: the **app** (for example Codex,
  OpenCode, Cline, Qwen Code), its **surface** (cli, headless, desktop,
  ide), the **sdk** (for example OpenAI Python, Anthropic JS) and the **http**
  library (curl, axios, reqwest, …), plus the platform **environment** when an
  SDK reports it.
* Never guesses. A request that only shows a generic SDK reports only the
  SDK. Unknown values are never turned into new ids.

## Install

Rust (1.85 or later):

```sh
cargo add agent-ident
```

Python (CPython 3.10+ or PyPy 3.10+):

```sh
pip install agent-ident
```

## Quick start

### Rust

The example below prints JSON, so enable the optional `serde` feature and add
`serde_json`:

```sh
cargo add agent-ident --features serde
cargo add serde_json
```

```rust
use agent_ident::identify;

fn main() {
    let result = identify([("User-Agent", "curl/8.7.1")]);
    println!("{}", serde_json::to_string(&result).unwrap());
}
```

### Python

```python
import json
from agent_ident import identify

result = identify([("User-Agent", "curl/8.7.1")])
print(json.dumps(result.to_dict(), separators=(",", ":")))
```

Both examples print the same JSON object:

```json
{"status":"matched","http":{"id":"curl","version":"8.7.1","confidence":"medium","rule":"http.curl.ua"}}
```

The full result shape is defined in [`spec/output.md`](spec/output.md). The
Python result objects also expose the same fields as typed dataclasses; the
Rust result types implement `Serialize` when the `serde` feature is enabled.

## Supported clients

The ruleset is data-driven. The current snapshot covers 47 products listed in
[`data/products.jsonl`](data/products.jsonl) (ids, metadata and the
authoritative list):

| Kind | Count | Products |
|---|---|---|
| App | 27 | Antigravity CLI, AnythingLLM, Chatbox, Cherry Studio, Claude Code, Cline, Codex, Continue, Crush, DeepSeek Harness, Gemini CLI, GitHub Copilot Chat, Grok Build, Hermes Agent, Jan, Kilo Code, Kimi CLI, Kimi Code, Kode, LobeChat, oh-my-pi, OpenClaw, OpenCode, pi, Qwen Code, Roo Code, Zed |
| SDK | 10 | Anthropic Go, Anthropic Java, Anthropic JS/TS, Anthropic Python, Claude Agent SDK, Google Gen AI SDK, OpenAI Go, OpenAI Java, OpenAI JS/TS, OpenAI Python |
| HTTP library | 10 | aiohttp, axios, Bun fetch, curl, Go net/http, HTTPX, Java HttpClient, Postman, Requests, reqwest |

This list is not a claim of complete coverage: clients are added when there is
public, verifiable header evidence (see [`CONTRIBUTING.md`](CONTRIBUTING.md)).

## Not for security decisions

Request headers are supplied by the client and can be forged or rewritten by
proxies. **Use the result for observability and statistics only.** Do not
use it for authentication, authorization, billing, rate limiting or any
security decision.

Known limitations:

* Some tools reuse another client's User-Agent. Without a distinct signal the
  result names the client whose format was sent.
* Clients that let a provider library set its own User-Agent (for example some
  OpenCode provider plugins) are reported by that library only.
* If your framework merges repeated headers into one value, duplicate
  detection cannot work.

## Custom rules (Rust, unstable)

The Rust crate has an optional `custom-rules` feature for adding private rules
on top of the built-in ruleset. It is **unstable**: the API and its validation
may change in any 0.x release, including patch releases, and rule data must be
static (`&'static` strings and slices). Python does not currently provide a
public custom-rules API.

Enable the feature with `cargo add agent-ident --features custom-rules`. See
[`sdks/rust/README.md`](sdks/rust/README.md#custom-rules-unstable) for a
complete, runnable example using `Engine::builtin().with_rules(...)`, and
<https://docs.rs/agent-ident> for the API reference (built with all features).

## Versioning and stability

The Rust crate, Python package and embedded ruleset share one version number.
[`spec/versioning.md`](spec/versioning.md) defines the data format and release
policy. During the 0.x series:

* any change in output for any input, or an incompatible API change, bumps the
  minor version;
* documentation, packaging or evidence changes that leave every result
  identical bump the patch version;
* the unstable `custom-rules` API may change in any 0.x release, including
  patch releases.

Pin the minor series you test against, for example `agent-ident = "~0.4"` in
`Cargo.toml` or `agent-ident~=0.4.1` in `requirements.txt`, and review
[`CHANGELOG.md`](CHANGELOG.md) before upgrading.

## Status

The crates.io and PyPI badges at the top show the latest published release;
`main` is the next development version and may contain unreleased changes
listed in [`CHANGELOG.md`](CHANGELOG.md). The Rust and Python SDKs implement the
same specification independently and are verified against shared test vectors;
see [`sdks/README.md`](sdks/README.md).

## Documentation

* [`sdks/README.md`](sdks/README.md) — SDK status, parity policy and adding a language
* [`spec/`](spec/) — normative specification, including [`spec/sdk.md`](spec/sdk.md)
* [`sdks/rust/README.md`](sdks/rust/README.md) and [`sdks/python/README.md`](sdks/python/README.md) — SDK guides
* [`CHANGELOG.md`](CHANGELOG.md) — release history and unreleased changes
* [`CONTRIBUTING.md`](CONTRIBUTING.md) — evidence and contribution rules
* [`AGENTS.md`](AGENTS.md) — guidance for AI coding agents and contributors
* [`SECURITY.md`](SECURITY.md) — vulnerability and sensitive-data reporting

## Repository layout

| Path | Content | License |
|---|---|---|
| `spec/` | Normative specification | CC0-1.0 |
| `schema/` | JSON Schemas for every data file | CC0-1.0 |
| `data/` | The ruleset: products, rules, evidence sources, vocabulary | CC0-1.0 |
| `fixtures/` | Shared test vectors run by every SDK | CC0-1.0 |
| `sdks/rust/` | Rust crate `agent-ident` | MIT OR Apache-2.0 |
| `sdks/python/` | Python package `agent-ident` | MIT OR Apache-2.0 |
| `xtask/` | Maintenance commands (`cargo xtask …`) | MIT OR Apache-2.0 |

## Privacy

The libraries make no network requests, write no logs and keep no copy of the
headers they are given.

## Contributing

New clients, false-positive reports and format changes are welcome. Read
[CONTRIBUTING.md](CONTRIBUTING.md) first: every rule needs a public,
pinned source and test vectors, and no traffic captured from private systems
can be accepted. Report security or sensitive-data issues privately as
described in [SECURITY.md](SECURITY.md).

## License

Code is licensed under either of [Apache License 2.0](LICENSE-APACHE) or
[MIT](LICENSE-MIT) at your option. The specification, schemas, data and test
vectors are dedicated to the public domain under [CC0-1.0](LICENSES/CC0-1.0.txt).
See [NOTICE](NOTICE).
