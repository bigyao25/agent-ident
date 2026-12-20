# SDK interface

Status: normative for format version 1 and the 0.x series of the Rust crate and the Python package.

Both SDKs implement [matching.md](matching.md), [resolution.md](resolution.md)
and [output.md](output.md) independently and are checked against the same
`fixtures/`. Neither SDK depends on the other. This document fixes the public
surface so that the two stay aligned; idiomatic naming differences are listed
explicitly.

## 1. Common behaviour

* **Input** is an ordered sequence of `(name, value)` pairs; values are bytes
  (or strings that are converted to bytes, see §3). Duplicates are preserved
  and counted. Mapping types that cannot hold duplicates are accepted for
  convenience; duplicates merged by the caller cannot be detected.
* **No failure on input.** Any header content yields a result. Invalid input
  only makes signals absent. No SDK function raises, returns an error or
  panics because of header content.
* **No I/O.** No network access, no logging, no global mutable state. Inputs
  are not retained after the call returns.
* **Data is built in.** Each release embeds exactly one ruleset. The ruleset
  version is exposed as a constant and equals the package version.
* **Determinism.** The result depends only on the header list and the
  embedded ruleset.
* **Candidate versions.** Resolution normalises every `Candidate.version` it
  receives with matching.md §6, including candidates constructed by the
  caller. An invalid version behaves as absent and never removes the
  candidate. Candidates whose versions normalise to the same string are not
  in conflict (resolution.md §3).

## 2. Rust (`agent-ident` crate)

Minimum supported Rust version: 1.85. No runtime dependencies. Optional
feature `serde` derives `Serialize` for result types, producing exactly the
JSON in output.md. Optional feature `custom-rules` (unstable) allows adding
rules on top of the built-in ruleset.

```rust
pub const RULESET_VERSION: &str;   // e.g. "0.4.0"
pub const FORMAT_VERSION: u32;     // 1

/// Convenience: extract, match and resolve in one call.
pub fn identify<I, N, V>(headers: I) -> Identification
where I: IntoIterator<Item = (N, V)>, N: AsRef<[u8]>, V: AsRef<[u8]>;

pub enum Header { UserAgent, Originator, XApp, StainlessLang, StainlessPackageVersion,
                  StainlessOs, StainlessArch, StainlessRuntime, StainlessRuntimeVersion }

pub struct Signals { /* validated, trimmed values */ }
impl Signals {
    pub fn from_headers<I, N, V>(headers: I) -> Signals;  // same bounds as identify
    pub fn get(&self, header: Header) -> Option<&str>;
    pub fn iter(&self) -> impl Iterator<Item = (Header, &str)>;  // canonical order
}

pub struct Engine;
impl Engine {
    pub fn builtin() -> &'static Engine;
    pub fn candidates(&self, signals: &Signals) -> Vec<Candidate>;  // sorted per matching.md §5
    pub fn resolve(&self, signals: &Signals, candidates: &[Candidate]) -> Identification;
    pub fn identify(&self, signals: &Signals) -> Identification;
}

pub struct Candidate { pub rule: &'static str, pub version: Option<String> }  // version may be raw; see §1
pub enum Status { Matched, Unknown }
pub enum Confidence { Medium, High }      // Ord: Medium < High
pub enum Dimension { App, Surface, Sdk, Http }

#[non_exhaustive]
pub struct Identification {
    pub status: Status,
    pub app: Option<App>,
    pub surface: Option<Surface>,
    pub sdk: Option<Sdk>,
    pub http: Option<Http>,
    pub environment: Option<Environment>,
    pub conflicts: Vec<Dimension>,        // fixed order, no duplicates
}
#[non_exhaustive] pub struct App { pub brand: &'static str, pub product: Option<&'static str>,
    pub category: Option<&'static str>, pub version: Option<String>,
    pub confidence: Confidence, pub rule: &'static str }
#[non_exhaustive] pub struct Surface { pub id: &'static str, pub confidence: Confidence, pub rule: &'static str }
#[non_exhaustive] pub struct Sdk { pub id: &'static str, pub language: Option<&'static str>,
    pub version: Option<String>, pub confidence: Confidence, pub rule: &'static str }
#[non_exhaustive] pub struct Http { pub id: &'static str, pub version: Option<String>,
    pub confidence: Confidence, pub rule: &'static str }
#[non_exhaustive] pub struct Environment { pub os: Option<&'static str>, pub arch: Option<&'static str>,
    pub runtime: Option<&'static str>, pub runtime_version: Option<String> }
```

* Header names are bytes so that callers can pass raw names; comparison is
  ASCII case-insensitive.
* `http::HeaderMap` users pass `map.iter().map(|(n, v)| (n.as_str(), v.as_bytes()))`;
  `HeaderMap::iter` yields every value of a repeated header, so duplicates are
  counted correctly.
* The ruleset is compiled into static tables generated from `data/` by
  `cargo xtask codegen`; generated files are committed and marked
  `@generated`.
* No `unsafe` code.

### 2.1 Unstable `custom-rules` API

Enabled by the `custom-rules` feature. It exists so that tests can inject
`fixtures/test_rules.jsonl` and so that downstream users can add private rules
on top of the built-in ruleset. It is **unstable**: it may change in any
0.x release, including patch releases, and is excluded from the semver
guarantees of the rest of the crate.

```rust
pub struct Product { pub id: &'static str, pub category: Option<&'static str>,
                     pub language: Option<&'static str>, pub stainless_lang: Option<&'static str> }
pub enum Condition { /* one variant per matching.md §4.1 operator */ }
pub enum Extractor { /* one variant per matching.md §4.3 extractor */ }
pub struct Rule { pub id: &'static str, pub dimension: Dimension, pub product: Product,
                  pub surface: Option<&'static str>, pub confidence: Confidence,
                  pub conditions: &'static [Condition], pub extractor: Option<Extractor> }

/// Implements Debug, Clone, PartialEq, Eq, Display ("<rule>: <reason>")
/// and std::error::Error.
pub struct RuleError { pub rule: &'static str, pub reason: &'static str }

impl Engine {
    pub fn rules(&self) -> &[Rule];
    pub fn from_rules(rules: Vec<Rule>) -> Result<Engine, RuleError>;
    pub fn with_rules(&self, extra: &[Rule]) -> Result<Engine, RuleError>;
}
```

`Engine::builtin()` is available without the feature and returns the shared
engine for the embedded ruleset.

* `from_rules` replaces the rule table; `with_rules` adds rules to an existing
  engine. Both MUST validate every rule against the structural constraints in
  matching.md §4.2 and the identifier rules in output.md §3 (including: rule
  ids unique and never `resolve.app.common_brand`; app product ids of the form
  `<brand>.<product>`; surface rules carry a surface id and no extractor;
  extractors compatible with the conditions) and return an error that names
  the offending rule instead of silently degrading at resolution time.
  Category, surface, language, generic-name and header-only-app checks use
  the embedded `vocab.json`.
* Validation stops at the first invalid rule. `RuleError.rule` is that rule's
  id and `RuleError.reason` is a short fixed English description; the reason
  text is not part of the stable contract.
* Custom rules cannot replace a built-in rule id with a different
  definition. All rules that name the same product id must carry identical
  product metadata.
* The license files packaged with the crate (`LICENSE-MIT`, `LICENSE-APACHE`,
  `LICENSE-CC0`) are copied from the repository root by
  `cargo xtask release-check --copy-licenses` and are not committed under
  `sdks/`.

## 3. Python (`agent-ident` distribution, `agent_ident` module)

Supports CPython 3.10+ and PyPy 3.10+. No runtime dependencies. Typed
(`py.typed`); passes `mypy --strict`.

```python
RULESET_VERSION: str          # e.g. "0.4.0"
FORMAT_VERSION: int           # 1

HeadersInput = Iterable[tuple[str | bytes, str | bytes]] | Mapping[str | bytes, str | bytes]

def identify(headers: HeadersInput) -> Identification: ...

class Signals:
    @classmethod
    def from_headers(cls, headers: HeadersInput) -> "Signals": ...
    def get(self, header: str) -> str | None: ...        # header name, any case
    def items(self) -> list[tuple[str, str]]: ...         # canonical order, lowercase names

def candidates(signals: Signals) -> list[Candidate]: ...
def resolve(signals: Signals, candidates: Sequence[Candidate]) -> Identification: ...

@dataclass(frozen=True)
class Candidate:  rule: str; version: str | None

@dataclass(frozen=True)
class Identification:
    status: Literal["matched", "unknown"]
    app: App | None; surface: Surface | None; sdk: Sdk | None; http: Http | None
    environment: Environment | None
    conflicts: tuple[str, ...]
    def to_dict(self) -> dict[str, Any]: ...   # exactly the output.md JSON

class DataError(Exception): ...   # raised on first data access if packaged data is corrupt
```

* A `str` value is converted to bytes with Latin-1 (`str.encode("latin-1")`);
  characters above U+00FF cannot be encoded and make that header absent, which
  matches the byte rule in matching.md §2.2. A `bytes` value is used as is.
* A value of any other type raises `TypeError`; this is the only exception
  raised for caller input.
* App, Surface, Sdk, Http and Environment are frozen dataclasses with the same
  fields as output.md; `confidence` is the string `"high"` or `"medium"`.
* The ruleset is read once, lazily, on the first call to `identify`,
  `candidates` or `resolve`, from the JSONL files shipped inside the package,
  and validated strictly (including matching.md §4.2). A file that fails
  validation raises `DataError` from that first call. Importing the package
  never reads the data.
* `Candidate.version` may be a raw version when a caller constructs a
  `Candidate` directly; `resolve` applies matching.md §6 before comparing
  versions (§1).

## 4. Test entry points

Each SDK provides a way to run a JSONL stream of `{"headers": …}` objects and
print one compact JSON result per line, used by the cross-implementation
differential test:

* Rust: `cargo run -p agent-ident --example identify < input.jsonl`
* Python: `python -m agent_ident._cli < input.jsonl` (private module, not
  part of the public API)

Both accept the same `headers` encoding as `fixtures/cases.jsonl` (including
`{"hex": …}` values) and print `{"expected": …, "candidates": […]}`.
