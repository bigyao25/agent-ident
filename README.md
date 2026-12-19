# agent-ident

Identify the AI coding agents, desktop clients, SDKs and HTTP libraries that
call LLM APIs, from HTTP request headers, as low-cardinality stable ids for
gateways, proxies and observability tools.

```text
User-Agent: opencode/latest/1.19.5/cli ai-sdk-provider-utils/4.0.58 bun/1.3.5
→ {"status":"matched","app":{"brand":"opencode","product":"opencode","category":"coding_agent",
   "version":"1.19.5","confidence":"medium","rule":"opencode.opencode.ua_channel"}}
```

> **Status:** 0.1.0 is under development. The specification, data and test
> vectors are in place; the SDKs are being implemented.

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
can be accepted.

## License

Code is licensed under either of [Apache License 2.0](LICENSE-APACHE) or
[MIT](LICENSE-MIT) at your option. The specification, schemas, data and test
vectors are dedicated to the public domain under [CC0-1.0](LICENSES/CC0-1.0.txt).
See [NOTICE](NOTICE).
