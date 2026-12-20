# Specification

These documents are normative for ruleset format version 1. They define the
observable behaviour of every SDK in `sdks/`, the ruleset data and the release
policy.

| Document | Content |
|---|---|
| [matching.md](matching.md) | Header extraction, User-Agent grammar, rule operators, version syntax, environment, candidates. |
| [resolution.md](resolution.md) | How candidates become one result: merging, conflicts, status. |
| [output.md](output.md) | Result shape, omission rules, identifiers, size bounds, confidence, intended use. |
| [sdk.md](sdk.md) | Public API of the Rust crate and the Python package. |
| [versioning.md](versioning.md) | Data files, version numbers, release and deprecation policy. |

The JSON Schemas in [`../schema/`](../schema/) define every data file. The
test vectors in [`../fixtures/`](../fixtures/) are the executable form of
these documents. Client-specific formats and rule notes are recorded in
[`data/rules.jsonl`](../data/rules.jsonl).
