# Specification

| Document | Content |
|---|---|
| [matching.md](matching.md) | Header extraction, User-Agent grammar, rule operators, version syntax, environment, candidates. |
| [resolution.md](resolution.md) | How candidates become one result: merging, conflicts, status. |
| [output.md](output.md) | Result shape, omission rules, identifiers, size bounds, confidence, intended use. |
| [sdk.md](sdk.md) | Public API of the Rust crate and the Python package. |
| [versioning.md](versioning.md) | Data files, version numbers, release and deprecation policy. |

The JSON Schemas in [`../schema/`](../schema/) define every data file. The
test vectors in [`../fixtures/`](../fixtures/) are the executable form of
these documents.

## Rule notes for multi-format clients

Some clients have changed their User-Agent format over time. The ruleset
covers each published format with its own rule so that versions are never
taken from the wrong segment:

| Client | Format | Rule | Version taken from |
|---|---|---|---|
| OpenCode | `opencode/<version>` (up to 0.15) | `opencode.opencode.ua` | suffix |
| OpenCode | `opencode/<channel>/<version>` (1.0) | `opencode.opencode.ua_channel_v1` | segment 2 |
| OpenCode | `opencode/<channel>/<version>/<client>` (1.2 and later) | `opencode.opencode.ua_channel` | segment 2 |
| Codex desktop app | `Codex Desktop/<engine version> (…) … (Codex Desktop; <app version>)` | `codex.codex.desktop_ua` | text after `Codex Desktop/` (the bundled engine version) |
| Codex desktop app | fallback User-Agent `Codex Desktop` | `codex.codex.desktop_ua` | none |
| Codex desktop app | `originator: Codex Desktop` with any User-Agent | `codex.codex.desktop_origin` (app), `codex.codex.desktop` (surface `desktop`) | none |

The OpenCode channel (`latest`, `beta`, `dev`, …) and client segments are not
reported. `originator: Codex Desktop` is the only header value allowed to
identify an app on its own (`vocab.json` `header_app_allowlist`); every other
originator value only refines a surface when the matching User-Agent token is
also present.
