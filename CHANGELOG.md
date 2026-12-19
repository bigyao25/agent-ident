# Changelog

All notable changes are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
`spec/versioning.md`. Each release has the sections Rules, Behavior changes,
API and Evidence.

## [Unreleased]

## [0.2.0] - 2026-12-20

The repository moved from `bigyao25/agent-ident` to
[hy-ty/agent-ident](https://github.com/hy-ty/agent-ident). Both packages,
the JSON Schema identifiers and the documentation now use the new URLs.

### Rules

- All 49 rules are unchanged.

### Behavior changes

- Matching and resolution are unchanged. All 222 fixtures and their expected
  results are identical to 0.1.0.

### API

- The Rust and Python APIs are unchanged. Both SDKs report ruleset version
  `0.2.0`.

### Evidence

- The same 50 verified sources support this release.

## [0.1.0] - 2026-12-19

### Rules

- Initial ruleset: 49 rules over 20 apps, 9 SDKs and 10 HTTP libraries,
  including OpenCode (all three published User-Agent formats) and the Codex
  desktop app.

### Behavior changes

- None: this is the first release, so there is no earlier output to compare
  against. Every result is defined by the 222 vectors in
  `fixtures/cases.jsonl`.

### API

- Initial Rust and Python SDK interfaces (`spec/sdk.md`). The Rust
  `custom-rules` API is unstable (`spec/sdk.md` §2.1).

### Evidence

- All 50 sources are public client source code pinned to a commit and
  marked `verified`. There are no pending sources.
- Rules for clients whose header format has no public source yet (closed-source
  clients that need a recorded capture) are not part of this release. They
  will be added once verified capture evidence is available.
- The full-format Codex desktop vector is a synthetic placeholder until it is
  replaced by a capture; the Codex desktop rules are supported by verified
  source-code evidence and non-synthetic examples.
