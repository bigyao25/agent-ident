# Changelog

All notable changes are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow
`spec/versioning.md`. Each release has the sections Rules, Behavior changes,
API and Evidence.

## [Unreleased]

## [0.4.1] - 2026-12-21

This release is the first since 0.3.1 and adds six coding-agent client rules,
42 new fixtures and 14 verified sources: 47 products, 60 rules, 65 sources and
292 fixtures.

### Rules

- Added DeepSeek Harness (app `deepseek.dsh`, category `coding_agent`),
  Gemini CLI (`google.gemini_cli`), Kimi Code (`kimi.kimi_code`), oh-my-pi
  (`omp.omp`) and Grok Build (`xai.grok_build`): five rules, all anchored on
  the `user-agent` header, the only allow-listed header these clients send on
  model requests. Added Antigravity CLI (app `google.antigravity_cli`,
  category `coding_agent`): one rule anchored on the `user-agent` header;
  Antigravity CLI sent only `User-Agent` among allow-listed headers on the
  captured control-plane requests. The ruleset now has 60 rules over 27 apps,
  10 SDKs and 10 HTTP libraries.
  - `deepseek.dsh.ua` (medium): product `deepseek-harness`, version from the
    single-segment product suffix; an attached `(+<url>)` comment and a
    trailing `dsh-profile/<profile>` token are ignored.
  - `google.antigravity_cli.ua` (medium): product `antigravity`; suffix has
    two segments, observed only as `cli/<version>`, and any two-segment suffix
    matches with its second segment reported as the version. The
    semicolon-separated metadata comment is ignored. The capture covers
    signed-in control-plane requests; no model inference endpoint was reached.
  - `google.gemini_cli.ua` (medium): product tokens `GeminiCLI` and the
    enumerated `GeminiCLI-<clientName>` forms (`tui`, `cli-command`,
    `a2a-server`, `acp` and `acp-<ide>` for the detected IDEs); suffix is
    `<version>/<model>`, version from the first segment. VS Code traffic sends
    `CloudCodeVSCode` and is not matched. Versions longer than 32 bytes are
    omitted by the normal version rule.
  - `kimi.kimi_code.ua` (medium): product `kimi-code-cli`, version from the
    suffix; an optional `(web)` comment is ignored. The older `KimiCLI`
    product remains on `kimi.kimi_cli`.
  - `omp.omp.ua` (medium): product `omp`, version from the suffix. The fork
    sends its own token and does not match the `pi` rule.
  - `xai.grok_build.ua` (medium): product `grok-shell`, version from the
    suffix; an origin product may precede the `grok-shell` token in the same
    User-Agent. `x-grok-client-identifier` is outside the allow-list and is
    not used.
- The new rules use only the existing `ua_product` operator, so
  `manifest.operators` and the allow-list are unchanged.

### Behavior changes

- Requests whose User-Agent contains one of the six product tokens above
  were `unknown` and are now `matched` with the corresponding app. All 250
  existing fixtures keep their results. 42 fixtures were added: eleven
  non-synthetic positives documented by the pinned or captured sources and 31
  synthetic boundary, variant and near-miss cases.
  - Added positives (non-synthetic): `antigravity-cli-ua`, `dsh-ua`,
    `dsh-profile-desktop`, `dsh-profile-escaped`, `omp-ua`, `gemini-cli-tui`,
    `gemini-cli-acp-cursor`, `gemini-cli-a2a-server`, `kimi-code-ua`,
    `grok-build-ua`, `grok-build-voice-ua`.
  - Added synthetic variants and boundary cases:
    `antigravity-cli-version-variant`, `antigravity-unobserved-channel`,
    `omp-identity-comment`, `omp-pi-distinct`, `gemini-cli-short-version`,
    `kimi-code-web-suffix`, `grok-build-origin-prefixed`.
  - Added synthetic negatives: `near-antigravity-gemini-acp-token`,
    `near-antigravity-gemini-short`, `near-antigravity-single-suffix`,
    `near-antigravity-case`, `near-antigravity-extra-suffix-segment`,
    `near-antigravity-in-comment`, `near-antigravity-prefixed`,
    `near-antigravity-generic-genai-sdk`, `near-dsh-snapshot-token`,
    `near-dsh-bare-name`, `near-dsh-extra-suffix-segment`,
    `near-omp-prefixed`, `near-omp-extra-suffix-segment`,
    `near-gemini-missing-model`, `near-gemini-acp-vscode-token`,
    `near-gemini-empty-model-segment`, `gemini-cloudcode-vscode-proxy`,
    `near-kimi-code-suffixed`, `near-kimi-code-extra-suffix-segment`,
    `near-kimi-code-msh-headers-only`, `near-grok-shell-suffixed`,
    `near-grok-shell-missing-slash`, `near-grok-shell-in-comment`,
    `near-grok-pager-token`.

### API

- The Rust and Python APIs are unchanged. Both SDKs report ruleset version
  `0.4.1`.
- The Rust `custom-rules` feature remains unstable (`spec/sdk.md` §2.1).

### Evidence

- Added 13 verified `source_code` sources pinned to public commits and
  checked by code review on 2026-12-21:
  - DeepSeek Harness: `dsh-attribution-src`, `dsh-profile-src`,
    `dsh-streaming-doc`.
  - Gemini CLI: `gemini-content-generator-src`, `gemini-cli-config-src`,
    `gemini-detect-ide-src`, `gemini-a2a-config-src`.
  - Kimi Code: `kimi-code-app-src`, `kimi-code-identity-src`.
  - oh-my-pi: `omp-dirs-src`, `omp-inference-headers-src`.
  - Grok Build: `grok-build-client-src`, `grok-build-pager-src`.
- Added verified self-capture source `maintainer-loopback-2026-12-antigravity`:
  headers recorded on 2026-12-21 by a maintainer running the official
  Antigravity CLI 1.6.1 signed in with a Google OAuth consumer account
  against a self-controlled loopback endpoint that returned HTTP 400 and
  forwarded nothing. The CLI sent 9 control-plane requests; the only
  allow-listed header was `User-Agent`, identical on all 9 requests. No model
  inference endpoint was reached.
- 65 sources, all verified.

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
