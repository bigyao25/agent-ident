# agent-ident (Rust)

Identify AI coding agents, desktop clients, SDKs and HTTP libraries from HTTP
request headers. The crate embeds the ruleset from this repository's `data/`
directory and implements the specification in `spec/`.

Requires Rust 1.85 or later. The default build has no runtime dependencies.
Pass raw header pairs to preserve repeated names and invalid bytes.

```rust
use agent_ident::{identify, Status};

let result = identify([("User-Agent", "curl/8.7.1+build")]);
assert_eq!(result.status, Status::Matched);
assert_eq!(result.http.and_then(|h| h.version).as_deref(), Some("8.7.1"));
```

Enable `serde` to serialize results. The unstable `custom-rules` feature
provides `Engine::rules`, `Engine::from_rules` and `Engine::with_rules`.
Both constructors return a validation error for invalid rule tables.

Results are for observability only. Headers can be forged; never use the
result for authentication, authorization, billing or rate limiting.

## License

Code: MIT OR Apache-2.0. Embedded ruleset: CC0-1.0.
