#!/usr/bin/env python3
"""Regression coverage for exact-source, retry-safe release versions."""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/ci/resolve-release-version.py"
SPEC = importlib.util.spec_from_file_location("resolve_release_version", SCRIPT)
assert SPEC and SPEC.loader
RESOLVER = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = RESOLVER
SPEC.loader.exec_module(RESOLVER)


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(["git", "-C", str(repo), *args], text=True, timeout=30).strip()


def commit(repo: Path, message: str) -> str:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="release-version-") as raw:
        base = Path(raw)
        repo = base / "source"
        subprocess.run(["git", "init", "-q", str(repo)], check=True, timeout=30)
        git(repo, "config", "user.name", "Release Version Test")
        git(repo, "config", "user.email", "release-version@example.test")

        version = repo / "VERSION"
        version.write_text("3.5.131\n")
        (repo / "source.txt").write_text("previous source\n")
        previous = commit(repo, "previous release")
        git(repo, "tag", "v3.5.131", previous)

        (repo / "source.txt").write_text("current source\n")
        source = commit(repo, "current source")
        assert RESOLVER.resolve(repo, source, "3.5.131") == "3.5.132"

        # A rerun for the same Main SHA must reuse its already-published tag.
        git(repo, "tag", "v3.5.132", source)
        assert RESOLVER.resolve(repo, source, "3.5.131") == "3.5.132"

        foreign = base / "foreign"
        subprocess.run(["git", "init", "-q", str(foreign)], check=True, timeout=30)
        git(foreign, "config", "user.name", "Foreign Repository")
        git(foreign, "config", "user.email", "foreign@example.test")
        (foreign / "source.txt").write_text("unrelated source\n")
        foreign_head = commit(foreign, "foreign head")
        git(foreign, "tag", "v9.8.7", foreign_head)
        with patch.dict(os.environ, {"GIT_DIR": str(foreign / ".git"),
                                    "GIT_WORK_TREE": str(foreign),
                                    "GIT_INDEX_FILE": str(base / "foreign-index")}):
            assert RESOLVER.resolve(repo, source, "3.5.131") == "3.5.132"

        git(repo, "tag", "v3.5.133", source)
        try:
            RESOLVER.resolve(repo, source, "3.5.131")
        except ValueError as exc:
            assert "multiple release tags" in str(exc), str(exc)
        else:
            raise AssertionError("ambiguous exact-source release identity was accepted")

    print("release_version_test: PASS")


if __name__ == "__main__":
    main()
