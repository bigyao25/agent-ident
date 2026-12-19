"""The packaged data must be a byte-identical copy of the repository's data/ directory."""

from __future__ import annotations

import json
from pathlib import Path

import agent_ident

PACKAGE_DATA = Path(agent_ident.__file__).parent / "_data"


def repo_root() -> Path:
    for parent in Path(__file__).resolve().parents:
        if (parent / "data" / "manifest.json").is_file():
            return parent
    raise RuntimeError("repository root not found")


def test_packaged_data_matches_repository() -> None:
    source = repo_root() / "data"
    names = sorted(p.name for p in source.iterdir() if p.is_file())
    assert names == sorted(p.name for p in PACKAGE_DATA.iterdir() if p.is_file())
    for name in names:
        assert (source / name).read_bytes() == (PACKAGE_DATA / name).read_bytes(), name


def test_ruleset_version_matches_manifest() -> None:
    manifest = json.loads((repo_root() / "data" / "manifest.json").read_text())
    assert manifest["ruleset_version"] == agent_ident.RULESET_VERSION
