# SDKs

| SDK | Path | Package | Status |
|---|---|---|---|
| Rust | [`rust/`](rust/) | `agent-ident` on crates.io | Published; `main` is the next development version |
| Python | [`python/`](python/) | `agent-ident` on PyPI | Published; `main` is the next development version |

## Parity policy

* Each SDK is an independent implementation of `../spec/`. An SDK must not be
  a binding of another SDK, and implementers work from the specification, not
  from another SDK's code.
* All SDKs embed the same `../data/` snapshot and pass every vector in
  `../fixtures/`.
* `cargo xtask diff` runs every SDK on the same generated inputs and fails on
  any difference.
* A release publishes all SDKs with the same version number.

## Adding a language

Create `sdks/<language>/`, implement `../spec/sdk.md` idiomatically, run the
shared fixtures, add the SDK to `cargo xtask diff`, and add a CI job.
