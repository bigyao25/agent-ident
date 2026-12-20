# agent-ident (Rust)

Identify AI coding agents, desktop clients, SDKs and HTTP libraries from HTTP
request headers. The crate embeds the ruleset from this repository's `data/`
directory and implements the specification in `spec/`.

Requires Rust 1.85 or later. The default build has no runtime dependencies.
Pass raw header pairs to preserve repeated names and invalid bytes.

## Add the dependency

```toml
[dependencies]
agent-ident = "~0.3"
```

Or run `cargo add agent-ident` to select the latest published release, then pin
the minor series your project tests against.

```rust
use agent_ident::{identify, Status};

let result = identify([("User-Agent", "curl/8.7.1+build")]);
assert_eq!(result.status, Status::Matched);
assert_eq!(result.http.and_then(|h| h.version).as_deref(), Some("8.7.1"));
```

## JSON output with serde

Enable the optional `serde` feature and add `serde_json`:

```toml
[dependencies]
agent-ident = { version = "~0.3", features = ["serde"] }
serde_json = "1"
```

```rust
use agent_ident::identify;

fn main() {
    let result = identify([("User-Agent", "curl/8.7.1")]);
    println!("{}", serde_json::to_string(&result).unwrap());
}
```

This prints the JSON defined in `spec/output.md`:

```json
{"status":"matched","http":{"id":"curl","version":"8.7.1","confidence":"medium","rule":"http.curl.ua"}}
```

## Custom rules (unstable)

The optional `custom-rules` feature adds private rules on top of the built-in
ruleset through `Engine::builtin().with_rules`. It is **unstable**: the API and
its validation may change in any 0.x release, including patch releases, and it
is excluded from the semver guarantees of the rest of the crate. Rule data must
be static (`&'static` strings and slices). Both `Engine::from_rules` and
`Engine::with_rules` return `RuleError` for an invalid rule table. Python does
not currently provide a public custom-rules API.

```toml
[dependencies]
agent-ident = { version = "~0.3", features = ["custom-rules"] }
```

```rust
use agent_ident::{
    Condition, Confidence, Dimension, Engine, Extractor, Product, Rule, Signals,
};

static RULES: &[Rule] = &[Rule {
    id: "acme.agent.ua",
    dimension: Dimension::App,
    product: Product {
        id: "acme.agent",
        category: Some("coding_agent"),
        language: None,
        stainless_lang: None,
    },
    surface: None,
    confidence: Confidence::High,
    conditions: &[Condition::Product(&["acme-agent"], None, None)],
    extractor: Some(Extractor::Suffix),
}];

fn main() -> Result<(), Box<dyn std::error::Error>> {
    let engine = Engine::builtin().with_rules(RULES)?;
    let signals = Signals::from_headers([("User-Agent", "acme-agent/1.2.3")]);
    let app = engine.identify(&signals).app.expect("matched custom app");
    assert_eq!(app.brand, "acme");
    assert_eq!(app.product, Some("agent"));
    assert_eq!(app.version.as_deref(), Some("1.2.3"));
    Ok(())
}
```

See <https://docs.rs/agent-ident> and `spec/sdk.md` §2.1 for the rule,
condition and extractor definitions.

## Safety

Results are for observability only. Headers can be forged; never use the
result for authentication, authorization, billing or rate limiting.

## License

Code: MIT OR Apache-2.0. Embedded ruleset: CC0-1.0.
