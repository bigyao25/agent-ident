## Summary

<!-- What changes and why. -->

## Evidence

<!-- For rule changes: link each source with a pinned commit or tag. -->

- [ ] Every new or changed rule cites a public, pinned source (or my own loopback capture) in `data/sources.jsonl`.
- [ ] I did not copy rules, regular expressions, ordering or test data from another rule set.

## Fixtures

- [ ] Added at least one real (non-synthetic, verified-source) positive case and one synthetic near-miss negative per new rule (`spec/versioning.md` §1.7).
- [ ] Listed below every existing case whose result changes (added, removed, changed, lower confidence):

## Privacy

- [ ] No requests or logs from production, employer, customer or other systems I do not own.
- [ ] No credentials, cookies, organization/session/device ids, prompts, internal host names or paths, or ticket numbers.

## Checks

- [ ] `cargo xtask validate`, `cargo xtask codegen --check`, `cargo xtask sync-python --check`
- [ ] `cargo test --workspace` and `pytest` in `sdks/python`
- [ ] Commits are signed off (`git commit -s`)
