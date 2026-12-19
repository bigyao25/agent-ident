# Contributing

Thanks for helping keep the ruleset accurate. Please read this whole page
before opening a pull request.

## Ground rules

1. **Public, pinned evidence only.** Every rule cites at least one entry in
   `data/sources.jsonl` that is the client's own public source code, its
   vendor documentation, or a capture you made yourself against an endpoint
   you control. Link to a specific commit or tag, not a branch.
2. **No private traffic.** Never paste requests or logs from production
   systems, employers, customers or any system you do not own. Never include
   credentials, cookies, organization/session/device ids, prompts, internal
   host names or paths, or ticket numbers — not even redacted.
3. **Write it yourself.** Do not copy rules, regular expressions, ordering or
   test data from other rule sets. Use them only as hints to find primary
   evidence. Record such hints as `kind: "lead"` sources if useful; a lead
   never supports a rule on its own.
4. **No guessing.** If a client only sends a generic SDK User-Agent, it cannot
   be identified, and no rule should pretend otherwise.
5. **UTF-8 text only.** The repository does not accept binary files, including
   images and archives. `cargo xtask scan-public` rejects files containing
   NUL bytes or invalid UTF-8. Use the JSON hex representation in fixtures
   for raw header bytes.

## Adding or changing a rule

1. Add or update the product in `data/products.jsonl` (ids are lowercase,
   `^[a-z][a-z0-9_]{0,63}$`, and are never reused).
2. Add the evidence to `data/sources.jsonl`.
3. Add the rule to `data/rules.jsonl` (see `spec/matching.md` §4).
4. Add at least one non-synthetic positive case (with a pinned, verified
   source) and at least one synthetic near-miss negative to
   `fixtures/cases.jsonl`. A near-miss negative contains one of the rule's
   anchor literals (a `ua_product` name, the `ua_lead` phrase or a
   `header_eq` value) in the header that anchor reads, but does not produce
   the rule as a candidate. See `fixtures/README.md` and
   `spec/versioning.md` §1.7.
5. Run:

   ```sh
   cargo xtask validate --write-manifest
   cargo xtask codegen
   cargo xtask sync-python
   cargo test --workspace
   (cd sdks/python && pytest)
   ```

6. In the pull request, list every existing case whose result changes.

Confidence is `medium` unless the evidence shows the signal is unique to one
value within the verified versions **and** the fixtures contain a near-miss
negative from the same family (`spec/output.md` §6).

## Code changes

* Specification first: a behaviour change starts as a change to `spec/` and
  `fixtures/`, then every SDK follows.
* Rust: `cargo fmt --all`, `cargo clippy --workspace --all-targets -- -D warnings`.
* Python: `ruff check`, `ruff format`, `mypy --strict src`.

## Sign-off

Contributions are accepted under the repository licenses (code: MIT OR
Apache-2.0; data, fixtures, schemas and spec: CC0-1.0). Sign off every commit
(`git commit -s`) to certify the
[Developer Certificate of Origin](https://developercertificate.org/), i.e.
that you have the right to submit the material under these terms.
