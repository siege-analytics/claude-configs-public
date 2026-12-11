#!/usr/bin/env python3
"""Resolve an idempotent release version for the exact Main commit."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import re
import subprocess

VERSION_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")
TAG_RE = re.compile(r"^v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")


def git_environment() -> dict[str, str]:
    """Prevent caller Git variables from redirecting this repository lookup."""
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env["GIT_NO_REPLACE_OBJECTS"] = "1"
    return env


def git(repo: Path, *args: str) -> str:
    return subprocess.check_output(
        ["git", "-C", str(repo), *args], text=True, timeout=15,
        env=git_environment(),
    ).strip()


def resolve(repo: Path, source: str, baseline: str) -> str:
    """Reuse one exact source release tag; otherwise choose the next free patch."""
    if not re.fullmatch(r"[0-9a-f]{40}", source):
        raise ValueError("source must be a full commit SHA")
    if not VERSION_RE.fullmatch(baseline):
        raise ValueError("baseline must be a plain semantic version")
    if git(repo, "rev-parse", "--verify", "--end-of-options", source + "^{commit}") != source:
        raise ValueError("source commit does not resolve exactly")

    existing = sorted(tag[1:] for tag in git(repo, "tag", "--points-at", source).splitlines()
                      if TAG_RE.fullmatch(tag))
    if len(existing) > 1:
        raise ValueError("source commit has multiple release tags: " + ", ".join(existing))
    if existing:
        return existing[0]

    major, minor, patch = (int(part) for part in baseline.split("."))
    while True:
        candidate = f"{major}.{minor}.{patch}"
        tag = f"v{candidate}"
        found = subprocess.run(
            ["git", "-C", str(repo), "show-ref", "--verify", "--quiet", f"refs/tags/{tag}"],
            env=git_environment(), timeout=15, check=False,
        )
        if found.returncode == 1:
            return candidate
        if found.returncode != 0:
            raise ValueError(f"cannot inspect existing release tag {tag}")
        patch += 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, help="exact Main commit SHA")
    parser.add_argument("--version-file", type=Path, default=Path("VERSION"))
    args = parser.parse_args()
    baseline = args.version_file.read_text().strip()
    print(resolve(Path.cwd(), args.source, baseline))
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise SystemExit(f"release version resolution failed: {error}")
