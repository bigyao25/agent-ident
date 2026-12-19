# Release procedure

One release publishes the data snapshot, the Rust crate and the Python package
with the same version number (`spec/versioning.md`).

## Repository setup (once)

- Confirm the `agent-ident` names on crates.io and PyPI are owned by the
  publishing account.
- Create two protected GitHub environments, `crates-io` and `pypi`, each with
  required reviewers. Only repository administrators may run the release
  workflow.
- Configure **Trusted Publishing** (no long-lived tokens):
  - crates.io: crate settings → Trusted Publishing → add GitHub repository
    `bigyao25/agent-ident`, workflow `release.yml`, environment `crates-io`.
    For the very first publish, crates.io requires the crate to exist: either
    publish 0.1.0 once from a maintainer machine with a short-lived,
    publish-only token that is revoked immediately afterwards, or use the
    pending-publisher flow if available.
  - PyPI: project settings (or "pending publisher" for a new project) → add
    GitHub publisher `bigyao25/agent-ident`, workflow `release.yml`,
    environment `pypi`.
- Never store registry tokens in the repository or in repository secrets.

## Prepare a release

1. Update the version in `sdks/rust/Cargo.toml`, `sdks/python/pyproject.toml`,
   the Python `RULESET_VERSION`, and `data/manifest.json` (`ruleset_version`,
   `released_at`). Run `cargo xtask validate --write-manifest`,
   `cargo xtask codegen` and `cargo xtask sync-python`.
2. Move the `Unreleased` section of `CHANGELOG.md` to the new version with
   today's date. List every fixture whose result changed.
3. Validate locally:

   ```sh
   cargo xtask release-check --version <version>
   cargo test --workspace --locked
   (cd sdks/python && python -m pytest)
   cargo xtask diff --inputs 50000
   ```

4. Merge to the default branch and wait for [CI](workflows/ci.yml) and
   [Security](workflows/security.yml) to pass for the release commit.

## Publish

1. As a repository administrator, run
   [Validate or Publish Release](workflows/release.yml) from the default
   branch with `version=<version>` and `dry_run=true`. This runs the full CI,
   the release checks, `cargo publish --dry-run` and builds the Python
   distributions without publishing.
2. Review the result, then run the workflow again for the same commit with
   `dry_run=false` and approve the `crates-io` and `pypi` environments.
3. The workflow then creates the tag `v<version>` and a GitHub Release.
   Verify the crate on crates.io and docs.rs, and install the Python package
   in a clean virtual environment.

If the Python package is not ready, run with `publish_pypi=false` and publish
it within a week with a patch release (`spec/versioning.md` §3).

## Recover a partial publication

1. Check both registries for the exact version and all expected artifacts,
   even if a job timed out. Never retry an upload that already succeeded.
   If only some Python artifacts arrived, stop and review them manually.
2. If one package is completely absent, confirm the default branch still
   points to the original release commit. Any existing version tag must
   point directly to that commit and no newer version may exist. Otherwise
   stop and prepare a new version. Never move the tag.
3. Dispatch the same version with only the missing package enabled. For
   example, after crates.io succeeds and PyPI fails, set
   `publish_crate=false` and `publish_pypi=true`. Run with `dry_run=true`
   first, then repeat with `dry_run=false` on the same commit. Single-package
   runs pass `--resume` to allow the matching tag during release checks.
4. Verify both package links on the GitHub Release. The workflow appends
   missing links for successful jobs and preserves existing notes. If the
   release was absent or an edit failed, manually reconcile the notes with
   the verified registry URLs. If only the notes need repair, edit them
   directly without running another publication.

## Start the next development cycle

Once all intended packages are published and verified, promptly bump the
package and ruleset versions together, set `released_at` back to `null` in
the manifest, and start an unreleased changelog section. Regenerate the
manifest and SDK data as described above. In a full clone, a normal
`cargo xtask release-check` rejects the just-published version while its
release date and matching tag are present. Reserve `--resume` for partial
publication recovery before advancing the branch.

## Rollback and withdrawal

Published versions cannot be replaced on either registry.

- **Wrong data or behaviour:** fix forward. Publish a new patch or minor
  release according to `spec/versioning.md`, and describe the problem in the
  changelog.
- **Crate must not be used:** `cargo yank --version <version> agent-ident`
  (requires an owner's token on a maintainer machine). Yanking prevents new
  lockfiles from selecting the version; it does not delete it.
- **Python package must not be used:** yank the release in the PyPI web UI.
- **Sensitive data published by mistake:** treat as an incident. Yank both
  packages, remove the content from the repository history if no forks exist,
  publish a corrected release, and follow `SECURITY.md`.
- Never move or delete a published tag; create a new version instead.
