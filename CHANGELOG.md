# Changelog

All notable changes are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
`spec/versioning.md`. Each release has the sections Rules, Behavior changes,
API and Evidence.

## [Unreleased]

### Rules

### Behavior changes

### API

### Evidence

## [0.3.1] - 2026-12-21

This patch release contains documentation, specification, packaging and
tooling changes only: refreshed public documentation (README, Rust SDK README
and docs.rs `all-features` builds), trimmed `spec/` files and added
`AGENTS.md`, updated Python package metadata, fixed the Nightly fuzz target,
cleaned up release workflow defaults, and updated `xtask`'s `base64`
dependency to 0.23.1. Rules, fixtures, output and APIs are unchanged.

### Rules

- All 54 rules are unchanged.

### Behavior changes

- Matching and resolution are unchanged. All 250 fixtures and their expected
  results are identical to 0.3.0; no fixture was added, removed or changed.

### API

- The Rust and Python APIs are unchanged. Both SDKs report ruleset version
  `0.3.1`.
- The Rust `custom-rules` feature remains unstable (`spec/sdk.md` §2.1).

### Evidence

- The same 51 verified sources support this release.

## [0.3.0] - 2026-12-20

### Rules

- Added Claude Code (app `claude.code`, category `coding_agent`) with three
  surfaces and the Claude Agent SDK (sdk `claude_agent_sdk`): five rules, all
  anchored on the `claude-cli` User-Agent product. The ruleset now has 54
  rules over 21 apps, 10 SDKs and 10 HTTP libraries.
  - `claude.code.ua` (medium): app, version from the product suffix (the
    engine version).
  - `claude.code.cli` (high): surface `cli` for comments starting
    `external, cli`.
  - `claude.code.sdk_cli` (medium): surface `headless` for comments starting
    `external, sdk-cli`.
  - `claude.code.claude_desktop_3p` (high): surface `desktop` for comments
    starting `external, claude-desktop-3p`.
  - `claude.agent_sdk.ua` (high): sdk, version from an `agent-sdk/<version>`
    field at position three or later; no language is reported.
- Built-in rules use the `comment_fields` and `comment_item` operators again,
  so `data/manifest.json` lists them.

### Behavior changes

- Requests whose User-Agent contains a `claude-cli/<version>` product token
  were `unknown` and are now `matched` with app `claude.code`. A surface is
  reported only for the three entry points above. Other entry points,
  including `claude-desktop` and `local-agent`, report no surface.
- All 222 existing fixtures keep their results. 28 fixtures were added: four
  captured positives and 24 synthetic boundary, conflict and near-miss cases.
  - Captured positives: `claude-cli-surface-cli`, `claude-cli-surface-sdk-cli`,
    `claude-cli-agent-sdk-py`, `claude-cli-surface-desktop-3p`.
  - Synthetic: `claude-cli-no-comment`, `claude-cli-unregistered-entry`,
    `claude-cli-plain-desktop-no-surface`, `claude-cli-entry-wrong-position`,
    `claude-cli-not-external`, `claude-cli-missing-external`,
    `claude-cli-entry-case-sensitive`, `claude-cli-desktop-3p-without-sdk`,
    `claude-cli-agent-sdk-field-two`, `claude-cli-agent-sdk-empty`,
    `claude-cli-agent-sdk-version-conflict`, `claude-cli-unknown-version`,
    `claude-cli-repeated-token`, `claude-cli-adjacent-comments`,
    `claude-cli-version-conflict`, `claude-cli-surface-conflict`,
    `claude-codex-two-brands-with-sdk`, `claude-electron-startup`,
    `near-claude-prefix`, `near-claude-suffix`, `near-claude-case`,
    `near-claude-in-comment`, `near-claude-code-token`, `near-claude-router`.

### API

- The Rust and Python APIs are unchanged.

### Evidence

- New verified source `maintainer-loopback-2026-12`: a maintainer loopback
  capture of Claude Code 2.1.353 (interactive and `-p`), the Claude Agent SDK
  for Python 0.2.200 and Claude for Mac 19.39161.4 in third-party gateway
  mode. 51 sources, all verified.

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
