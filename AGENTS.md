# AGENTS.md

Instructions for AI coding agents and contributors working in this repository.
Read `CONTRIBUTING.md`, `spec/`, and `.github/RELEASING.md` before changing
rules, SDK behaviour or releases.

## Project layout

| Path | Purpose |
|---|---|
| `spec/` | Normative behaviour, data format and release policy |
| `schema/` | JSON Schemas for every data file and the result shape |
| `data/` | Authoritative ruleset: products, rules, sources, vocabulary and manifest |
| `fixtures/` | Shared test vectors (`cases.jsonl`) and test-only rules/products |
| `sdks/rust/` | Rust crate `agent-ident` (MSRV 1.85) |
| `sdks/python/` | Python package `agent-ident` (CPython/PyPy 3.10+) |
| `xtask/` | Maintenance commands (`cargo xtask ...`) |
| `.github/workflows/` | CI, Security, Nightly and release automation |

The Rust and Python SDKs are independent implementations of `spec/`. They must
produce identical output for the same headers and embed the same `data/`
snapshot.

## Core data flow

1. Edit `data/` and `fixtures/cases.jsonl`. `data/` is the source of truth for
   the built-in ruleset.
2. Run `cargo xtask validate --write-manifest` to validate the data and
   rewrite `data/manifest.json` (`operators` and file digests).
3. Run `cargo xtask codegen` to regenerate the Rust static tables in
   `sdks/rust/src/generated/` and the test-only rules in
   `sdks/rust/tests/common/extra.rs`.
4. Run `cargo xtask sync-python` to copy `data/` into
   `sdks/python/src/agent_ident/_data/`.

Never hand-edit generated files: `sdks/rust/src/generated/**`,
`sdks/rust/tests/common/extra.rs` and `sdks/python/src/agent_ident/_data/**`.
Change the source in `data/` or `xtask/`, regenerate, and commit the result.
`cargo xtask codegen --check` and `cargo xtask sync-python --check` must pass.

## Validation

Run the checks relevant to your change; CI runs this set across the supported
toolchains and platforms.

```sh
cargo fmt --all --check
cargo clippy --workspace --all-targets --all-features --locked -- -D warnings
cargo xtask validate
cargo xtask codegen --check
cargo xtask sync-python --check
cargo xtask scan-public
cargo test --workspace --locked
cargo test --workspace --all-features --locked
RUSTUP_TOOLCHAIN=1.85.0 cargo test --workspace --all-features --locked
RUSTDOCFLAGS='-D warnings' cargo doc -p agent-ident --no-deps --all-features --locked
cargo xtask release-check
```

Python checks, from `sdks/python` (use a virtual environment with `pytest`,
`ruff` and `mypy` installed):

```sh
python -m pytest -q
ruff check .
ruff format --check .
mypy --strict src
```

For rule or fixture changes also run the differential check:

```sh
cargo xtask diff --inputs 50000
```

Compliance checks run in CI: `reuse lint` and
`cargo deny --all-features --locked check` (plus the fuzz crate manifest in
`sdks/rust/fuzz`). `cargo xtask validate` runs the Rust fixture and
order-independence tests; Python `pytest` runs the same fixtures.

## Change rules

- **Specification first.** A behaviour change starts in `spec/` and
  `fixtures/`, then every SDK follows. Do not let one SDK diverge from the
  spec, fixtures or the other SDK.
- **Evidence only.** Every rule needs a public, pinned, non-lead source (a
  specific commit or tag, vendor docs, or a verified loopback self-capture),
  at least one non-synthetic verified positive case and at least one synthetic
  near-miss negative. Follow `CONTRIBUTING.md`, `fixtures/README.md` and
  `spec/versioning.md` §1.7.
- **No private data.** Never include production traffic, logs from private
  systems, credentials, cookies, organization/session/device ids, prompts,
  internal host names or paths, or ticket numbers — not even redacted. Do not
  copy rules or test data from other rule sets; use them only as leads.
- **No guessing.** If a client only sends a generic SDK User-Agent, it cannot
  be identified and no rule should claim otherwise.
- **Custom rules.** The Rust crate's optional `custom-rules` feature is
  unstable: its API and validation may change in any 0.x release, including
  patch releases. Python has no public custom-rules API. Downstream custom
  rules are added on top of the built-in ruleset; shipped rules belong in
  `data/`.
- **Keep SDKs in sync.** A data, behavior, API or packaging change must update
  both SDKs, shared fixtures, generated files and the `CHANGELOG.md`
  `Unreleased` section. List every fixture whose result changes.
- **Public content only.** Keep code, docs, tracked files, branch names,
  commits and pull requests free of internal paths, private infrastructure,
  task or review references and personal environment details. Do not add AI
  agent attribution to commits or pull requests.
- **Text only.** All tracked files must be UTF-8 text without NUL bytes;
  binary files are rejected. Use the `{"hex": "..."}` fixture encoding for
  raw header bytes. `cargo xtask scan-public` checks tracked files and
  untracked non-ignored files; CI also scans commit metadata.
- **Licensing.** New files must satisfy `reuse lint`. Update `REUSE.toml`
  when a new path is not covered by an existing entry.

## Versioning and releases

- The Rust crate, Python package, `RULESET_VERSION` constants,
  `data/manifest.json` and generated Rust tables share one version number.
  The embedded data copies under `sdks/python/src/agent_ident/_data/` must
  match `data/`.
- `spec/versioning.md` defines the bump policy. During 0.x, any output or
  incompatible API change is a minor bump; documentation, packaging or
  evidence-only changes with identical output are a patch bump.
- Releases are cut by maintainers from the default branch through the release
  workflow (`dry_run=true` first), with synchronized version bumps, manifest
  `released_at`, changelog entry and `cargo xtask release-check --version V`.
  Never move or delete an existing tag, and do not publish unless explicitly
  asked. See `.github/RELEASING.md` for the full procedure.
- After a release, update the package, ruleset and manifest versions for the
  next development cycle and regenerate code/data copies.

## Commits and branches

- Sign off every commit (`git commit -s`); the DCO is required.
- Use concise conventional messages (`feat:`, `fix:`, `docs:`, `chore:`).
  Keep commits focused and include regenerated files with the source change
  that requires them.
- Use descriptive branch names without internal identifiers.
- Do not commit `.env` files, credentials, build output, `target/`, caches or
  local editor configuration.
