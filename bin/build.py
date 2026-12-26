#!/usr/bin/env python3
"""Build dist/nested/ and dist/flat/ from skills/ source.

Resolves [skill:slug] and [rule:slug] tokens to layout-appropriate paths.
Generates RESOLVER.md from RESOLVER.template.md for each layout.
Generates dist/RULES_BUNDLE.md and dist/RULES_BUNDLE.json for non-hook runtimes.
Validates that every token references an existing skill/rule.
Validates project manifests: required frontmatter, repo uniqueness, status lifecycle.

Usage:
    python bin/build.py            # build both layouts + rules bundle
    python bin/build.py --check    # validate tokens only, no repository output
    python bin/build.py --dist DIR # build into an isolated output root
"""
from __future__ import annotations

import argparse
import importlib.util
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import types
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# Load the sibling validator lazily by absolute path. Tier C discovery tests
# import a deliberately isolated copy of build.py to inspect pure discovery
# functions; that copy does not contain runtime siblings and must remain
# importable until a contract-dependent build function is actually called.
GATE_CONTRACT_SOURCE = Path("catalog/gate-contracts.json")
_GATE_CONTRACT = None
_EFFECTIVE_POLICY = None


def _gate_contract_module():
    global _GATE_CONTRACT
    if _GATE_CONTRACT is None:
        spec = importlib.util.spec_from_file_location(
            "gate_contract", Path(__file__).resolve().with_name("gate_contract.py")
        )
        if spec is None or spec.loader is None:
            raise ImportError("cannot load bin/gate_contract.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _GATE_CONTRACT = module
    return _GATE_CONTRACT


def load_contract(*args, **kwargs):
    return _gate_contract_module().load_contract(*args, **kwargs)


def load_fixtures(*args, **kwargs):
    return _gate_contract_module().load_fixtures(*args, **kwargs)


def contract_digest(*args, **kwargs):
    return _gate_contract_module().contract_digest(*args, **kwargs)


def _effective_policy_module():
    global _EFFECTIVE_POLICY
    if _EFFECTIVE_POLICY is None:
        spec = importlib.util.spec_from_file_location(
            "effective_policy", Path(__file__).resolve().with_name("effective_policy.py")
        )
        if spec is None or spec.loader is None:
            raise ImportError("cannot load bin/effective_policy.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _EFFECTIVE_POLICY = module
    return _EFFECTIVE_POLICY


_FRONTMATTER_VALIDATION = None


def _frontmatter_validation_module():
    global _FRONTMATTER_VALIDATION
    if _FRONTMATTER_VALIDATION is None:
        spec = importlib.util.spec_from_file_location(
            "frontmatter_validation", Path(__file__).resolve().with_name("frontmatter_validation.py")
        )
        if spec is None or spec.loader is None:
            raise ImportError("cannot load bin/frontmatter_validation.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _FRONTMATTER_VALIDATION = module
    return _FRONTMATTER_VALIDATION


def load_effective_policy_inputs(*args, **kwargs):
    return _effective_policy_module().load_inputs(*args, **kwargs)


def effective_policy_digest(*args, **kwargs):
    return _effective_policy_module().digest(*args, **kwargs)


REPO_ROOT = Path(__file__).resolve().parent.parent
SOURCE_SKILLS = REPO_ROOT / "skills"
SOURCE_PROJECTS = REPO_ROOT / "projects"
SOURCE_SOLUTIONS = REPO_ROOT / "solutions"


def source_commit(repo_root: Path = REPO_ROOT) -> str:
    """Return an abbreviation-independent source revision for generated artifacts."""
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=repo_root, text=True, timeout=120
        ).strip()
    except Exception:
        return "unknown"
DIST = REPO_ROOT / "dist"

CRAFT_WORKSPACE = Path.home() / ".craft-agent" / "workspaces" / "my-workspace"

# Frontmatter keys that Craft Agent misinterprets (e.g. as a hide signal).
# Stripped during --deploy. Matches electinfo_claude_skills/scripts/build.py.
CRAFT_INCOMPATIBLE_KEYS = {"disable-model-invocation", "argument-hint"}

# Separator joining project slug and skill/rule slug in the prefix-flatten convention.
# Project skill `hostile-review` in project `siege-utilities` becomes flat slug
# `siege-utilities--hostile-review`. Project rules file becomes `<project>--rules`
# (rendered to `_<project>--rules.md` at the flat skills root).
PROJECT_SEP = "--"

# Categories that hold leaf skills (not the meta-router itself)
SKILL_CATEGORIES = (
    "coding",
    "git-workflow",
    "planning",
    "session",
    "analysis",
    "infrastructure",
    "maintenance",
    "documentation",
    "thinking",
    "meta",
    "shelves",
    "testing",
)

# Top-level files that travel with each layout
ROOT_FILES = (
    "README.md",
    "LICENSE",
    "THIRD_PARTY_NOTICES.md",
    "CHANGELOG.md",
    "CONTRIBUTING.md",
)

# Rules files at skills/ root. Slug may contain the project separator (e.g.
# `siege-utilities--rules` for a flattened project rules file).
RULE_PATTERN = re.compile(r"^_(?P<slug>[a-z][a-z0-9-]*)-rules\.md$")

# Token patterns. Slugs may contain `--` to address prefix-flattened project content.
SKILL_TOKEN = re.compile(r"\[skill:(?P<slug>[a-z0-9-]+)\]")
RULE_TOKEN = re.compile(r"\[rule:(?P<slug>[a-z0-9-]+)\]")


class BuildError(Exception):
    pass


def _deploy_module(path: Path, name: str):
    """Load a deployment dependency from its explicit source location."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise BuildError(f"cannot load deployment dependency: {path.name}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _deploy_source_files(repo_root: Path, revision: str):
    """Read the accepted source directly from immutable Git objects."""
    if not isinstance(revision, str) or not re.fullmatch(r"[0-9a-f]{40}", revision):
        raise BuildError("deployment revision must be an exact commit ID")
    try:
        # Bootstrap the reader from the accepted object, not its potentially
        # modified checkout copy. This reader has only standard-library imports.
        accepted_reader = subprocess.check_output(
            ["git", "-C", str(repo_root), "show", revision + ":bin/source_snapshot.py"],
            stderr=subprocess.PIPE, timeout=15, env=_deploy_git_environment(),
        )
        snapshot = types.ModuleType("accepted_deploy_source_snapshot")
        exec(compile(accepted_reader, "accepted-source_snapshot.py", "exec"), snapshot.__dict__)
        return snapshot.git_files(repo_root, revision)
    except (OSError, ValueError, ImportError, SyntaxError, subprocess.SubprocessError) as exc:
        raise BuildError("cannot read immutable deployment source") from exc


def _deploy_git_environment() -> dict[str, str]:
    """Keep explicit repository roots and accepted object IDs authoritative."""
    environment = {key: value for key, value in os.environ.items() if key not in (
        "GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
        "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE",
    )}
    environment["GIT_NO_REPLACE_OBJECTS"] = "1"
    return environment


def _matches_deploy_file(path: Path, data: bytes, executable: bool | None = None) -> bool:
    """Compare bounded regular-file bytes/mode without following a leaf link."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size != len(data):
                return False
            if executable is not None and bool(info.st_mode & stat.S_IXUSR) != executable:
                return False
            return stream.read(len(data) + 1) == data
    except OSError:  # noqa: writing-code-7 library mismatch predicate; callers reject unreadable or unsafe deployment files
        return False


def _validate_deploy_inputs(repo_root: Path, revision: str) -> None:
    """Reject tracked edits even when index flags or core.fileMode hide them."""
    files = _deploy_source_files(repo_root, revision)
    changed = [name for name, (data, executable) in files.items()
               if not _matches_deploy_file(repo_root / name, data, executable)]
    # A staged addition is absent from HEAD but can still enter source discovery.
    indexed = subprocess.check_output(
        ["git", "-C", str(repo_root), "ls-files", "-z"], timeout=15,
        env=_deploy_git_environment(),
    ).decode().split("\0")
    changed.extend(name for name in indexed if name and name not in files)
    staged = subprocess.run(
        ["git", "-C", str(repo_root), "diff", "--cached", "--quiet", "--no-ext-diff",
         "--no-textconv", revision, "--"], timeout=15, env=_deploy_git_environment(),
    )
    if staged.returncode not in (0, 1):
        raise BuildError("cannot verify staged deployment inputs")
    if staged.returncode:
        changed.append("<staged changes>")
    if changed:
        shown = ", ".join(repr(name) for name in sorted(set(changed))[:5])
        raise BuildError(f"merge-then-deploy refused: tracked deployment inputs differ from {revision[:12]}: {shown}. Use a clean exact-main source.")


def validate_deploy_source(repo_root: Path) -> str | None:
    """Require merge-then-deploy installs to use the exact remote main SHA.

    Policy activation is sticky once the marker appears in repository history:
    deleting the marker in a later checkout cannot silently restore legacy
    deployment. Remote main is authoritative when reachable, and active-policy
    repositories fail closed when it is not.
    """
    def show_model(revision: str) -> str:
        try:
            return subprocess.check_output(
                ["git", "-C", str(repo_root), "show", f"{revision}:.claude/deploy-model"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=5,
                env=_deploy_git_environment(),
            ).strip()
        except (OSError, subprocess.SubprocessError):
            return ""

    try:
        head = subprocess.check_output(
            ["git", "-C", str(repo_root), "rev-parse", "HEAD"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
            env=_deploy_git_environment(),
        ).strip()
        marker_history = subprocess.check_output(
            ["git", "-C", str(repo_root), "log", "-1", "--format=%H", "--all", "--", ".claude/deploy-model"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
            env=_deploy_git_environment(),
        ).strip()
    except (OSError, subprocess.SubprocessError) as exc:
        raise BuildError("cannot inspect repository deployment policy") from exc

    try:
        remote_line = subprocess.check_output(
            ["git", "-C", str(repo_root), "ls-remote", "--exit-code", "origin", "refs/heads/main"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=15,
            env=_deploy_git_environment(),
        ).strip()
        remote_main = remote_line.split()[0]
        if subprocess.run(
            ["git", "-C", str(repo_root), "cat-file", "-e", f"{remote_main}^{{commit}}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=5,
            env=_deploy_git_environment(),
        ).returncode != 0:
            subprocess.run(
                ["git", "-C", str(repo_root), "fetch", "--quiet", "origin", "refs/heads/main"],
                check=True,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=30,
                env=_deploy_git_environment(),
            )
        remote_model = show_model(remote_main)
        remote_marker_history = subprocess.check_output(
            ["git", "-C", str(repo_root), "log", "-1", "--format=%H", remote_main, "--", ".claude/deploy-model"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=5,
            env=_deploy_git_environment(),
        ).strip()
    except (OSError, subprocess.SubprocessError, IndexError) as exc:
        raise BuildError(
            "deployment requires a reachable origin/main; remote policy verification failed closed"
        ) from exc

    # Installers commonly download an exact-main source as a shallow clone.
    # Recover full repository history before deciding whether the sticky
    # deployment marker exists. Otherwise a depth-1 tip after marker removal
    # could appear legacy and return before the exact-main ancestry check.
    # This same history also lets the immutable builder prove that the selected
    # effective-policy revision is an ancestor. Never infer absence or
    # ancestry from a shallow boundary or from another remote.
    try:
        shallow = subprocess.check_output(
            ["git", "-C", str(repo_root), "rev-parse", "--is-shallow-repository"],
            text=True, stderr=subprocess.DEVNULL, timeout=5,
            env=_deploy_git_environment(),
        ).strip()
        if shallow == "true":
            subprocess.run(
                ["git", "-C", str(repo_root), "fetch", "--quiet", "--no-tags",
                 "--no-auto-maintenance", "--unshallow", "origin", "refs/heads/main"],
                check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                timeout=60, env=_deploy_git_environment(),
            )
            recovered_head = subprocess.check_output(
                ["git", "-C", str(repo_root), "rev-parse", "FETCH_HEAD"],
                text=True, stderr=subprocess.DEVNULL, timeout=5,
                env=_deploy_git_environment(),
            ).strip()
            still_shallow = subprocess.check_output(
                ["git", "-C", str(repo_root), "rev-parse", "--is-shallow-repository"],
                text=True, stderr=subprocess.DEVNULL, timeout=5,
                env=_deploy_git_environment(),
            ).strip()
            if recovered_head != remote_main or still_shallow != "false":
                raise BuildError("could not recover full ancestry for the pinned origin/main revision")
            marker_history = subprocess.check_output(
                ["git", "-C", str(repo_root), "log", "-1", "--format=%H", "--all", "--", ".claude/deploy-model"],
                text=True, stderr=subprocess.DEVNULL, timeout=10,
                env=_deploy_git_environment(),
            ).strip()
            head_model = show_model("HEAD")
            remote_model = show_model(remote_main)
            remote_marker_history = subprocess.check_output(
                ["git", "-C", str(repo_root), "log", "-1", "--format=%H", remote_main, "--", ".claude/deploy-model"],
                text=True, stderr=subprocess.DEVNULL, timeout=10,
                env=_deploy_git_environment(),
            ).strip()
    except (OSError, subprocess.SubprocessError) as exc:
        raise BuildError("cannot recover repository policy history from the pinned origin/main") from exc
    head_model = show_model("HEAD")
    policy_known = (
        head_model == "merge-then-deploy"
        or bool(marker_history)
        or remote_model == "merge-then-deploy"
        or bool(remote_marker_history)
    )
    if not policy_known:
        return None
    if head != remote_main:
        raise BuildError(
            "merge-then-deploy refused: checkout HEAD "
            f"{head[:12]} is not current origin/main {remote_main[:12]}. "
            "Merge develop into main, fetch origin, and install that exact main revision."
        )
    _validate_deploy_inputs(repo_root, head)
    return head


def _mounted_managed_roots(target: Path) -> bool:
    roots = {target / name for name in ("skills", "hooks")}
    if any(root.is_mount() for root in roots):
        return True
    # Linux bind mounts may share their parent's device and evade is_mount().
    mountinfo = Path("/proc/self/mountinfo")
    if mountinfo.is_file():
        for line in mountinfo.read_text().splitlines():
            fields = line.split()
            if len(fields) < 5:
                continue
            mount = Path(re.sub(r"\\([0-7]{3})", lambda match: chr(int(match[1], 8)), fields[4]))
            if any(mount == root or root in mount.parents for root in roots):
                return True
    return False


def _validate_deploy_target(repo_root: Path, target: Path) -> Path:
    """Refuse overlapping, mounted, or consumer-owned deployment targets."""
    source = repo_root.resolve()
    destination = target.expanduser().absolute()
    resolved = destination.resolve()
    if destination.is_symlink() or not destination.is_dir():
        raise BuildError("deployment target must be an existing physical directory")
    if resolved == source or source in resolved.parents or resolved in source.parents:
        raise BuildError("deployment source and target must not overlap")
    if _mounted_managed_roots(resolved):
        raise BuildError("managed deployment root is mounted; use the owning consumer installer")
    receipt = resolved / "composition.json"
    if receipt.is_file() or receipt.is_symlink():
        raise BuildError("composed workspace requires its owning consumer installer")
    stamp = resolved / "deploy-stamp.json"
    if stamp.is_file() and not stamp.is_symlink():
        try:
            metadata = json.loads(stamp.read_text())
        except (OSError, ValueError) as exc:
            raise BuildError("existing deployment receipt unreadable; recover the owning installer receipt") from exc
        if isinstance(metadata, dict) and ("consumer_commit" in metadata or any(
                key.endswith("_commit") and key != "source_commit"
                and key.removesuffix("_commit") + "_branch" in metadata for key in metadata)):
            raise BuildError("consumer-owned workspace requires its owning consumer installer")
    return resolved


def _validate_deploy_output(repo_root: Path, target: Path, output: Path) -> Path:
    """Exact deployment exposes only its conventional generated dist copy."""
    source = repo_root.resolve()
    destination = target.resolve()
    candidate = output.absolute()
    resolved = candidate.resolve()
    if candidate.is_symlink() or resolved != source / "dist":
        raise BuildError("exact-main deployment output must be the physical source/dist directory")
    if resolved == destination or resolved in destination.parents or destination in resolved.parents:
        raise BuildError("deployment output and target must not overlap")
    return resolved


def _deployed_generation_files(builder) -> dict[str, tuple[bytes, bool | None]]:
    """Describe managed artifact bytes from the frozen build, excluding settings."""
    expected = {}
    for directory in ("skills", "hooks"):
        for path in (builder.DIST / "flat" / directory).rglob("*"):
            if path.is_file():
                relative = Path(directory) / path.relative_to(builder.DIST / "flat" / directory)
                data = path.read_bytes()
                if directory == "skills" and path.suffix.lower() == ".md":
                    data = builder.strip_craft_incompatible_keys(data.decode()).encode()
                expected[relative.as_posix()] = (data, bool(path.stat().st_mode & stat.S_IXUSR))
    for name, source in (
        ("RULES_BUNDLE.md", builder.DIST / "RULES_BUNDLE.md"),
        ("KERNEL.md", builder.DIST / "flat/skills/KERNEL.md"),
        ("enforcement-manifest.json", builder.DIST / "craft-agent/enforcement-manifest.json"),
        ("hooks/enforcement-manifest.json", builder.DIST / "craft-agent/enforcement-manifest.json"),
    ):
        expected[name] = (source.read_bytes(), None)
    resolver = builder.REPO_ROOT / "RESOLVER.md"
    if resolver.is_file():
        expected["RESOLVER.md"] = (builder.strip_craft_incompatible_keys(resolver.read_text()).encode(), None)
    for relative in ("bin/resolve-load-set.py", "catalog/resolver-manifest.json",
                     "bin/review-risk.py", "bin/prepare-task-branch.py", "bin/new-task-gate.py", "catalog/review-risk-policy.json"):
        source = builder.DIST / "craft-agent" / relative
        expected[relative] = (source.read_bytes(), bool(source.stat().st_mode & stat.S_IXUSR))
    for source in (builder.DIST / "craft-agent/.githooks").iterdir():
        if source.is_file():
            expected[".githooks/" + source.name] = (source.read_bytes(), True)
    return expected


def _validate_deploy_paths(target: Path, paths) -> None:
    """Keep managed writes inside the physical target, including their parents."""
    for name in (*paths, ".claude/settings.json", ".claude/craft-settings.json", "deploy-stamp.json"):
        current = target
        parts = Path(name).parts
        for index, part in enumerate(parts):
            current = current / part
            try:
                info = current.lstat()
            except FileNotFoundError:
                break
            if stat.S_ISLNK(info.st_mode):
                raise BuildError(f"managed deployment path must not be a symlink: {name}")
            if index < len(parts) - 1:
                if not stat.S_ISDIR(info.st_mode):
                    raise BuildError(f"managed deployment parent must be a directory: {name}")
                continue
            if not stat.S_ISREG(info.st_mode):
                raise BuildError(f"managed deployment file must be regular: {name}")
            if info.st_nlink > 1:
                raise BuildError(f"managed deployment file must not have hardlink aliases: {name}")


def _verify_deployed_generation(builder, target: Path) -> dict:
    """Verify copied managed bytes; this is not host invocation evidence."""
    expected = _deployed_generation_files(builder)
    _validate_deploy_paths(target, expected)
    changed = [name for name, (data, executable) in expected.items()
               if not _matches_deploy_file(target / name, data, executable)]
    mount = target / "CLAUDE.md"
    kernel = expected["KERNEL.md"][0]
    if mount.is_symlink():
        if mount.readlink() != Path("KERNEL.md"):
            changed.append("CLAUDE.md")
    elif not _matches_deploy_file(mount, kernel):
        changed.append("CLAUDE.md")
    if changed:
        raise BuildError("deployed artifact verification failed: " + ", ".join(sorted(changed)[:5]))
    hashes = {name: hashlib.sha256(data).hexdigest() for name, (data, _) in sorted(expected.items())}
    return {"stage": "artifact-bytes", "file_count": len(hashes),
            "files_sha256": hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()}


@contextmanager
def frozen_deploy_build(repo_root: Path, revision: str, layout: str):
    """Build a private immutable Git snapshot for an accepted deployment revision."""
    files = _deploy_source_files(repo_root, revision)
    if any(name == "dist" or name.startswith("dist/") for name in files):
        raise BuildError("tracked source must not occupy the generated dist directory")
    with tempfile.TemporaryDirectory(prefix="exact-main-deploy-") as raw:
        private = Path(raw).resolve()
        source = private / "source"
        source.mkdir()
        for name, (data, executable) in files.items():
            path = source / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            path.chmod(0o755 if executable else 0o644)
        # Give the frozen builder the accepted Git objects without checking
        # mutable source files out or running clean/smudge filters.
        environment = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
        environment.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull,
                           GIT_CONFIG_SYSTEM=os.devnull, GIT_NO_REPLACE_OBJECTS="1")
        for command in (
            ["git", "init", "-q", str(source)],
            ["git", "-C", str(source), "-c", "core.hooksPath=" + os.devnull,
             "fetch", "-q", "--no-tags", "--no-auto-maintenance", str(repo_root.resolve()), revision],
            ["git", "-C", str(source), "update-ref", "HEAD", revision],
        ):
            subprocess.run(command, env=environment, check=True, timeout=60)
        output = private / "dist"
        release_version = _release_version_for_revision(repo_root, revision)
        build_command = [sys.executable, str(source / "bin/build.py"), "--layout",
                         "both" if layout == "nested" else layout, "--dist", str(output)]
        if release_version:
            # The immutable source has no tags; carry only a release tag
            # already resolved against the accepted outer Git revision.
            build_command.extend(["--resolved-release-version", release_version])
        subprocess.run(
            build_command,
            cwd=source, env=environment, check=True,
            timeout=120,
        )
        yield source, output


def deploy_exact_revision(repo_root: Path, revision: str, target: Path, layout: str,
                          *, output_root: Path | None = None) -> None:
    """Build/activate a private accepted snapshot, then verify before stamping."""
    destination = _validate_deploy_target(repo_root, target)
    generated = _validate_deploy_output(repo_root, destination, output_root or repo_root / "dist")
    if validate_deploy_source(repo_root) != revision:
        raise BuildError("accepted main revision changed before snapshot building")
    attempted = False
    stamp_path = destination / "deploy-stamp.json"
    try:
        with frozen_deploy_build(repo_root, revision, layout) as (source, output):
            # Preserve the conventional output consumed by the installer. This
            # path was constrained before building and is never activation input.
            _validate_deploy_output(repo_root, destination, generated)
            if generated.exists():
                shutil.rmtree(generated)
            shutil.copytree(output, generated)
            if validate_deploy_source(repo_root) != revision:
                raise BuildError("accepted main revision changed before activation")
            builder = _deploy_module(source / "bin/build.py", "immutable_deploy_builder")
            builder.DIST = output
            _validate_deploy_target(repo_root, destination)
            _validate_deploy_paths(destination, _deployed_generation_files(builder))
            attempted = True
            # Invalidate authority before the first write: even an interrupted
            # compatibility copy must not leave an old stamp over mixed bytes.
            stamp_path.unlink(missing_ok=True)
            builder.deploy_to_workspace(destination, write_stamp=False)
            verified = _verify_deployed_generation(builder, destination)
            if validate_deploy_source(repo_root) != revision:
                raise BuildError("accepted main revision changed during activation")
            stamp = {"commit": revision, "timestamp": builder.build_time().isoformat(),
                     "repo_root": str(repo_root.resolve()), "verification": verified,
                     "immutable_source": True}
            if stamp_path.is_symlink():
                raise BuildError("deploy stamp must not be a symlink")
            with tempfile.NamedTemporaryFile(mode="w", dir=destination, prefix=".deploy-stamp-", delete=False) as saved:
                json.dump(stamp, saved, indent=2)
                saved.write("\n")
                temporary_stamp = Path(saved.name)
            os.replace(temporary_stamp, stamp_path)
    except (OSError, ValueError, subprocess.SubprocessError, BuildError) as exc:
        if attempted:
            stamp_path.unlink(missing_ok=True)
        raise BuildError(f"exact-main deployment failed: {exc}") from exc


# Track unknown slug references for warnings (per build run)
UNKNOWN_SKILLS: dict[str, set[str]] = {}
UNKNOWN_RULES: dict[str, set[str]] = {}


# ---------------------------------------------------------------------------
# Project manifest — parsed from PROJECT.md frontmatter
# ---------------------------------------------------------------------------

@dataclass
class ProjectManifest:
    """Parsed and validated PROJECT.md frontmatter for a single project."""
    slug: str
    name: str
    description: str
    repo: str
    owners: list[str]
    scope: list[str] = field(default_factory=list)
    status: str = "active"
    retired_at: Optional[str] = None
    successor: Optional[str] = None
    source_path: Path = field(default_factory=lambda: Path("."))

    VALID_STATUSES = ("active", "archived", "retired")
    REQUIRED_FIELDS = ("name", "description", "repo", "owners")


def _parse_yaml_frontmatter(content: str) -> dict[str, str | list[str]]:
    """Minimal YAML frontmatter parser — handles the fields we care about.

    Not a full YAML parser. Handles scalar values and simple list values
    (lines starting with '  - '). Good enough for PROJECT.md validation
    without pulling in PyYAML as a build dependency.
    """
    if not content.startswith("---\n"):
        return {}
    end = content.find("\n---\n", 4)
    if end == -1:
        return {}
    fm_block = content[4:end]

    result: dict[str, str | list[str]] = {}
    current_key: Optional[str] = None
    current_list: Optional[list[str]] = None

    for line in fm_block.splitlines():
        list_match = re.match(r"^\s+-\s+(.+)$", line)
        if list_match and current_key is not None and current_list is not None:
            val = list_match.group(1).strip().strip('"').strip("'")
            current_list.append(val)
            continue

        kv_match = re.match(r"^([a-z_-]+):\s*(.*)$", line)
        if kv_match:
            if current_key and current_list is not None:
                result[current_key] = current_list
            key = kv_match.group(1)
            val = kv_match.group(2).strip().strip('"').strip("'")
            if val:
                result[key] = val
                current_key = key
                current_list = None
            else:
                current_key = key
                current_list = []
            continue

    if current_key and current_list is not None:
        result[current_key] = current_list

    return result


def parse_project_manifest(project_dir: Path) -> Optional[ProjectManifest]:
    """Parse and validate a PROJECT.md, returning a ProjectManifest or raising BuildError."""
    project_md = project_dir / "PROJECT.md"
    if not project_md.exists():
        return None

    content = project_md.read_text()
    fm = _parse_yaml_frontmatter(content)
    slug = project_dir.name

    missing = [f for f in ProjectManifest.REQUIRED_FIELDS if f not in fm]
    if missing:
        raise BuildError(
            f"PROJECT.md for '{slug}' is missing required frontmatter fields: {missing}\n"
            f"  File: {project_md.relative_to(REPO_ROOT)}"
        )

    owners = fm["owners"]
    if isinstance(owners, str):
        owners = [owners]

    scope = fm.get("scope", [])
    if isinstance(scope, str):
        scope = [scope]

    status = str(fm.get("status", "active")).lower()
    if status not in ProjectManifest.VALID_STATUSES:
        raise BuildError(
            f"PROJECT.md for '{slug}' has invalid status: '{status}'. "
            f"Must be one of: {ProjectManifest.VALID_STATUSES}\n"
            f"  File: {project_md.relative_to(REPO_ROOT)}"
        )

    return ProjectManifest(
        slug=slug,
        name=str(fm["name"]),
        description=str(fm["description"]),
        repo=str(fm["repo"]),
        owners=owners,
        scope=scope,
        status=status,
        retired_at=str(fm["retired_at"]) if "retired_at" in fm else None,
        successor=str(fm["successor"]) if "successor" in fm else None,
        source_path=project_md,
    )


def validate_project_manifests(projects_root: Path) -> dict[str, ProjectManifest]:
    """Parse all PROJECT.md files, enforce cross-project invariants.

    Returns {slug: manifest} for active projects only.
    Raises BuildError on: missing required fields, invalid status, duplicate repo.
    Prints warnings for: archived/retired projects (excluded from build output).
    """
    if not projects_root.exists():
        return {}

    all_manifests: dict[str, ProjectManifest] = {}
    active_manifests: dict[str, ProjectManifest] = {}

    for project_dir in sorted(projects_root.iterdir()):
        if not project_dir.is_dir():
            continue
        manifest = parse_project_manifest(project_dir)
        if manifest is None:
            continue
        all_manifests[manifest.slug] = manifest

    # Enforce repo uniqueness across ALL projects (including archived).
    repos_seen: dict[str, str] = {}
    for slug, m in all_manifests.items():
        if m.repo in repos_seen:
            raise BuildError(
                f"Duplicate repo claim: projects '{repos_seen[m.repo]}' and '{slug}' "
                f"both declare repo: {m.repo}. Each repo may belong to at most one project."
            )
        repos_seen[m.repo] = slug

    # Partition by status.
    for slug, m in all_manifests.items():
        if m.status == "active":
            active_manifests[slug] = m
        elif m.status == "archived":
            print(f"  [skip] Project '{slug}' is archived — excluded from build output")
        elif m.status == "retired":
            print(f"  [skip] Project '{slug}' is retired — excluded from build output")
            if not m.successor:
                print(f"  [warn] Retired project '{slug}' has no successor: field")

    return active_manifests


# ---------------------------------------------------------------------------
# Solutions catalog validation (#421)
# ---------------------------------------------------------------------------

VALID_CATEGORIES = (
    "conventions",
    "data-integrity",
    "packaging-truth",
    "pipeline-operations",
    "spatial-domain",
    "architecture-patterns",
    "security-issues",
    "performance-issues",
)

VALID_SEVERITIES = ("S1", "S2", "S3", "enhancement")

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate_solutions(solutions_root: Path) -> int:
    """Validate YAML frontmatter of all solutions/*.md files (excluding README.md).

    Returns the number of valid entries. Raises BuildError on validation failures.
    """
    if not solutions_root.exists():
        return 0

    errors: list[str] = []
    count = 0

    for entry in sorted(solutions_root.iterdir()):
        if not entry.is_file() or entry.suffix.lower() != ".md":
            continue
        if entry.name.lower() == "readme.md":
            continue

        content = entry.read_text()
        fm = _parse_yaml_frontmatter(content)
        rel = entry.relative_to(REPO_ROOT)

        if not fm:
            errors.append(f"{rel}: missing or unparseable YAML frontmatter")
            continue

        for field in ("title", "category", "date", "severity"):
            if field not in fm or not fm[field]:
                errors.append(f"{rel}: missing required field '{field}'")

        if "category" in fm:
            cat = str(fm["category"])
            if cat not in VALID_CATEGORIES:
                errors.append(
                    f"{rel}: invalid category '{cat}'. "
                    f"Must be one of: {', '.join(VALID_CATEGORIES)}"
                )

        if "severity" in fm:
            sev = str(fm["severity"])
            if sev not in VALID_SEVERITIES:
                errors.append(
                    f"{rel}: invalid severity '{sev}'. "
                    f"Must be one of: {', '.join(VALID_SEVERITIES)}"
                )

        if "date" in fm:
            date_val = str(fm["date"])
            if not _DATE_RE.match(date_val):
                errors.append(f"{rel}: invalid date format '{date_val}'. Must be YYYY-MM-DD")

        count += 1

    if errors:
        raise BuildError(
            "Solutions catalog validation failed:\n  " + "\n  ".join(errors)
        )

    return count


# ---------------------------------------------------------------------------
# Skill and rule discovery
# ---------------------------------------------------------------------------

def find_skills(source: Path) -> dict[str, Path]:
    """Walk source/, return {slug: source_dir_relative_to_skills} for every SKILL.md.

    Includes both leaf skills AND routers (skills that have child SKILL.md files). The
    distinction matters at runtime (routers dispatch; leaves act) but not at build time
    (both need slug-token resolution). Slugs must be globally unique.

    Shelf-class skills under `skills/shelves/<slug>/` are namespaced as
    `shelves--<slug>` so they can coexist with a top-level skill of the same
    name (e.g. `django` top-level vs the `shelves/django` shelf). Token
    references resolve by their full namespaced slug.
    """
    skills: dict[str, Path] = {}
    for skill_md in source.rglob("SKILL.md"):
        skill_dir = skill_md.parent
        rel = skill_dir.relative_to(source)
        slug = skill_dir.name
        if PROJECT_SEP in slug:
            continue
        # Shelves-class skills get the `shelves--` namespace prefix to prevent
        # collision with top-level skills of the same directory name.
        if len(rel.parts) > 1 and rel.parts[0] == "shelves":
            slug = f"shelves{PROJECT_SEP}{slug}"
        if slug in skills:
            raise BuildError(
                f"Slug collision on '{slug}':\n"
                f"  {skills[slug]}\n"
                f"  {rel}\n"
                f"Slugs must be globally unique across categories."
            )
        skills[slug] = rel
    return skills


def validate_packaged_frontmatter(sources: list[tuple[str, Path, str]]) -> int:
    """Real-YAML validate every packaged skill/rule header before any output (#1046).

    ``sources`` holds (kind, absolute path, display path) with kind "skill" or
    "rule". All failures are collected so one build reports every bad header.
    A missing PyYAML fails closed through the same BuildError path.
    """
    try:
        validator = _frontmatter_validation_module()
    except (ImportError, OSError) as e:
        raise BuildError(f"frontmatter validator unavailable: {e}") from None
    errors: list[str] = []
    for kind, path, display in sources:
        try:
            validator.validate_file(path, kind=kind, source=display)
        except validator.FrontmatterDependencyError as e:
            raise BuildError(str(e)) from None
        except validator.FrontmatterError as e:
            errors.append(str(e))
    if errors:
        raise BuildError("Frontmatter validation failed:\n  " + "\n  ".join(errors))
    return len(sources)


def packaged_frontmatter_sources(
    skills_src: dict[str, Path], rules_src: dict[str, Path],
    project_skills_src: dict[str, Path], project_rules_src: dict[str, Path],
) -> list[tuple[str, Path, str]]:
    """Every SKILL.md and rule file a layout will package, as validator input."""
    sources: list[tuple[str, Path, str]] = []
    for rel in skills_src.values():
        path = SOURCE_SKILLS / rel / "SKILL.md"
        sources.append(("skill", path, path.relative_to(REPO_ROOT).as_posix()))
    for rel in rules_src.values():
        path = SOURCE_SKILLS / rel
        sources.append(("rule", path, path.relative_to(REPO_ROOT).as_posix()))
    for rel in project_skills_src.values():
        sources.append(("skill", REPO_ROOT / rel / "SKILL.md", (rel / "SKILL.md").as_posix()))
    for rel in project_rules_src.values():
        sources.append(("rule", REPO_ROOT / rel, rel.as_posix()))
    return sorted(sources, key=lambda source: source[2])


def is_router(skill_relpath: Path, all_skill_paths: dict[str, Path]) -> bool:
    """Return True if this skill has child SKILL.md descendants (i.e., it's a router)."""
    for other_path in all_skill_paths.values():
        if other_path != skill_relpath and skill_relpath in other_path.parents:
            return True
    return False


def validate_flat_skill_paths(skill_out_paths: dict[str, str], skills_src: dict[str, Path]) -> None:
    """Ensure Craft Agent flat layout exposes bare skill slugs at skills/<slug>/.

    Craft Agent's host resolver matches slash-command/bare skill names against
    top-level skill directories. A nested leaf like skills/coding/code-review/
    is unreachable there even when its SKILL.md frontmatter name is code-review.
    Routers and shelves keep their documented paths; all other general skills
    must be available as top-level slug directories in the flat layout.
    """

    errors: list[str] = []
    for slug, src in sorted(skills_src.items()):
        out = skill_out_paths.get(slug)
        if out is None:
            errors.append(f"{slug}: missing output path")
            continue
        if src.parts and src.parts[0] == "shelves":
            continue
        if is_router(src, skills_src):
            continue
        if Path(out) != Path(slug):
            errors.append(f"{slug}: expected flat top-level path '{slug}', got '{out}'")

    if errors:
        raise BuildError(
            "Flat skill layout validation failed; Craft Agent resolves bare slugs "
            "against top-level skills/<slug>/ directories:\n  " + "\n  ".join(errors)
        )


def find_rules(source: Path) -> dict[str, Path]:
    """Return {slug: source_path_relative_to_skills} for every _*-rules.md file at skills root."""
    rules: dict[str, Path] = {}
    for rule_path in source.iterdir():
        if not rule_path.is_file():
            continue
        m = RULE_PATTERN.match(rule_path.name)
        if not m:
            continue
        rules[m.group("slug")] = rule_path.relative_to(source)
    return rules


def find_project_skills(
    projects_root: Path, active_projects: dict[str, ProjectManifest],
) -> tuple[dict[str, Path], dict[str, str]]:
    """Walk projects/<project>/skills/<skill>/SKILL.md for active projects only.

    Returns (skills_dict, provenance_dict) where:
      - skills_dict: {prefixed_slug: src_path_relative_to_repo}
      - provenance_dict: {prefixed_slug: project_slug}
    """
    skills: dict[str, Path] = {}
    provenance: dict[str, str] = {}
    if not projects_root.exists():
        return skills, provenance
    for project_dir in sorted(projects_root.iterdir()):
        if not project_dir.is_dir():
            continue
        project_slug = project_dir.name
        if project_slug not in active_projects:
            continue
        if PROJECT_SEP in project_slug:
            raise BuildError(
                f"Project slug must not contain the project separator '{PROJECT_SEP}': {project_slug}"
            )
        project_skills_dir = project_dir / "skills"
        if not project_skills_dir.exists():
            continue
        for skill_md in project_skills_dir.rglob("SKILL.md"):
            skill_slug = skill_md.parent.name
            if PROJECT_SEP in skill_slug:
                raise BuildError(
                    f"Skill slug must not contain the project separator '{PROJECT_SEP}': "
                    f"{skill_md.parent.relative_to(REPO_ROOT)}"
                )
            prefixed = f"{project_slug}{PROJECT_SEP}{skill_slug}"
            if prefixed in skills:
                raise BuildError(
                    f"Project skill collision on '{prefixed}':\n"
                    f"  {skills[prefixed]}\n"
                    f"  {skill_md.parent.relative_to(REPO_ROOT)}"
                )
            skills[prefixed] = skill_md.parent.relative_to(REPO_ROOT)
            provenance[prefixed] = project_slug
    return skills, provenance


def find_project_rules(
    projects_root: Path, active_projects: dict[str, ProjectManifest],
) -> tuple[dict[str, Path], dict[str, str]]:
    """Walk projects/<project>/_rules.md for active projects only.

    Returns (rules_dict, provenance_dict) where:
      - rules_dict: {prefixed_slug: src_path_relative_to_repo}
      - provenance_dict: {prefixed_slug: project_slug}
    """
    rules: dict[str, Path] = {}
    provenance: dict[str, str] = {}
    if not projects_root.exists():
        return rules, provenance
    for project_dir in sorted(projects_root.iterdir()):
        if not project_dir.is_dir():
            continue
        if project_dir.name not in active_projects:
            continue
        rules_path = project_dir / "_rules.md"
        if not rules_path.exists():
            continue
        prefixed = f"{project_dir.name}{PROJECT_SEP}rules"
        rules[prefixed] = rules_path.relative_to(REPO_ROOT)
        provenance[prefixed] = project_dir.name
    return rules, provenance


# ---------------------------------------------------------------------------
# Frontmatter injection
# ---------------------------------------------------------------------------

def inject_project_frontmatter(content: str, project_slug: str) -> str:
    """Add `project: <slug>` to YAML frontmatter of a SKILL.md, idempotently.

    If no frontmatter exists, do nothing (the SKILL.md is malformed; build will surface
    that elsewhere). If `project:` already present, leave as-is.
    """
    if not content.startswith("---\n"):
        return content
    end = content.find("\n---\n", 4)
    if end == -1:
        return content
    frontmatter = content[4:end]
    if re.search(r"(?m)^project:\s*", frontmatter):
        return content
    new_frontmatter = frontmatter.rstrip() + f"\nproject: {project_slug}\n"
    return "---\n" + new_frontmatter + content[end + 1:]


# ---------------------------------------------------------------------------
# Token resolution
# ---------------------------------------------------------------------------

def resolve_tokens(content: str, layout: str, skill_paths: dict[str, str], rule_paths: dict[str, str], from_path: Path, composition=None) -> str:
    """Expand [skill:slug] and [rule:slug] tokens to layout-appropriate Markdown links.

    `from_path` is the SKILL.md (or .md) file's path relative to skills/, used to compute
    relative links to the target.
    """
    def link_to(target_relpath: str) -> str:
        # Compute relative path from from_path's directory to target
        from_dir = from_path.parent
        target = Path(target_relpath)
        # `..` chain from from_dir to skills/ root, then down to target
        depth = len(from_dir.parts)
        prefix = "../" * depth if depth else ""
        return prefix + target_relpath

    def replace_skill(match: re.Match[str]) -> str:
        slug = match.group("slug")
        if composition is not None:
            return ", ".join(
                f"[`{item['slug']}`]({link_to(item['load_path'].removeprefix('skills/'))})"
                for item in composition.resolve([slug])["selected"]
            )
        if slug not in skill_paths:
            UNKNOWN_SKILLS.setdefault(str(from_path), set()).add(slug)
            return f"`{slug}` (planned)"
        target = skill_paths[slug] + "/SKILL.md"
        return f"[`{slug}`]({link_to(target)})"

    def replace_rule(match: re.Match[str]) -> str:
        slug = match.group("slug")
        if slug not in rule_paths:
            UNKNOWN_RULES.setdefault(str(from_path), set()).add(slug)
            return f"`_{slug}-rules.md` (planned)"
        return f"[`{slug}`]({link_to(rule_paths[slug])})"

    content = SKILL_TOKEN.sub(replace_skill, content)
    content = RULE_TOKEN.sub(replace_rule, content)
    return content


def write_resolved(src_file: Path, dst_file: Path, layout: str, skill_paths: dict[str, str], rule_paths: dict[str, str], rel_to_skills: Path) -> None:
    """Read source markdown file, resolve tokens, write to destination."""
    content = src_file.read_text()
    resolved = resolve_tokens(content, layout, skill_paths, rule_paths, rel_to_skills)
    dst_file.parent.mkdir(parents=True, exist_ok=True)
    dst_file.write_text(resolved)


# ---------------------------------------------------------------------------
# Directory copy helpers
# ---------------------------------------------------------------------------

def copy_skill_dir(
    src_dir: Path,
    dst_dir: Path,
    layout: str,
    skill_paths: dict[str, str],
    rule_paths: dict[str, str],
    output_skill_relpath: str,
) -> None:
    """Copy a skill directory's own content, resolving tokens in markdown files.

    Skips subdirectories that contain a SKILL.md (those are other skills with their own
    copy step in the build loop). This is what lets routers and leaves coexist without
    duplicating leaves under the router's destination tree.
    """
    if dst_dir.exists():
        shutil.rmtree(dst_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)

    def is_other_skill_dir(path: Path) -> bool:
        if not path.is_dir():
            return False
        return (path / "SKILL.md").exists()

    for src in src_dir.rglob("*"):
        rel = src.relative_to(src_dir)
        skip = False
        for ancestor in rel.parents:
            if ancestor == Path("."):
                continue
            if is_other_skill_dir(src_dir / ancestor):
                skip = True
                break
        if skip:
            continue
        if src.is_dir() and src != src_dir and is_other_skill_dir(src):
            continue

        dst = dst_dir / rel
        if src.is_dir():
            dst.mkdir(parents=True, exist_ok=True)
            continue
        if src.suffix.lower() == ".md":
            output_rel = Path(output_skill_relpath) / rel
            write_resolved(src, dst, layout, skill_paths, rule_paths, output_rel)
        else:
            shutil.copy2(src, dst)


def copy_project_skill_dir(
    src_dir: Path,
    dst_dir: Path,
    layout: str,
    skill_paths: dict[str, str],
    rule_paths: dict[str, str],
    output_skill_relpath: str,
    project_slug: str,
) -> None:
    """Like copy_skill_dir, but injects `project: <slug>` frontmatter into the SKILL.md.

    Project skills never have nested child skills, so we don't replicate the
    is-other-skill-dir filtering. If a project skill ever contains a nested SKILL.md
    that's a design break — surface it loudly.
    """
    if dst_dir.exists():
        shutil.rmtree(dst_dir)
    dst_dir.mkdir(parents=True, exist_ok=True)
    for src in src_dir.rglob("*"):
        rel = src.relative_to(src_dir)
        if src.is_dir():
            (dst_dir / rel).mkdir(parents=True, exist_ok=True)
            continue
        if src.name == "SKILL.md" and src.parent != src_dir:
            raise BuildError(
                f"Nested SKILL.md inside a project skill is not supported: {src.relative_to(REPO_ROOT)}"
            )
        dst = dst_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if src.suffix.lower() == ".md":
            content = src.read_text()
            if src.name == "SKILL.md":
                content = inject_project_frontmatter(content, project_slug)
            output_rel = Path(output_skill_relpath) / rel
            resolved = resolve_tokens(content, layout, skill_paths, rule_paths, output_rel)
            dst.write_text(resolved)
        else:
            shutil.copy2(src, dst)


# ---------------------------------------------------------------------------
# Layout builder
# ---------------------------------------------------------------------------

def build_layout(
    layout: str,
    skills_src: dict[str, Path],
    rules_src: dict[str, Path],
    project_skills_src: dict[str, Path],
    project_rules_src: dict[str, Path],
    skill_provenance: dict[str, str],
    active_projects: dict[str, ProjectManifest],
) -> dict[str, str]:
    """Build a single layout. Returns {slug: output-path-from-dist-root} for skills.

    Project skills (under projects/<project>/skills/<skill>/) are prefix-flattened
    to skills/<project>--<skill>/ in BOTH layouts — projects don't have categories,
    so there's no "nested" project layout. Project rules become _<project>--rules.md
    at the flat skills root. PROJECT.md files travel to dist/<layout>/projects/<project>/.
    Only active projects are published.
    """
    out_root = DIST / layout / "skills"
    if out_root.exists():
        shutil.rmtree(out_root)
    out_root.mkdir(parents=True, exist_ok=True)

    # Compute output paths per layout
    if layout == "nested":
        skill_out_paths = {slug: str(src) for slug, src in skills_src.items()}
    elif layout == "flat":
        skill_out_paths = {}
        for slug, src in skills_src.items():
            if src.parts and src.parts[0] == "shelves":
                skill_out_paths[slug] = str(src)
            elif is_router(src, skills_src):
                skill_out_paths[slug] = str(src)
            else:
                skill_out_paths[slug] = slug
    else:
        raise BuildError(f"Unknown layout: {layout}")

    if layout == "flat":
        validate_flat_skill_paths(skill_out_paths, skills_src)

    # Project skills: always flat-named (<project>--<skill>) in both layouts.
    for prefixed_slug in project_skills_src:
        if prefixed_slug in skill_out_paths:
            raise BuildError(
                f"Project skill slug collides with general skill slug: '{prefixed_slug}'. "
                f"Choose a different skill name within the project."
            )
        skill_out_paths[prefixed_slug] = prefixed_slug

    rule_out_paths = {slug: str(src) for slug, src in rules_src.items()}
    for prefixed_slug in project_rules_src:
        if prefixed_slug in rule_out_paths:
            raise BuildError(
                f"Project rule slug collides with general rule slug: '{prefixed_slug}'."
            )
        rule_out_paths[prefixed_slug] = f"_{prefixed_slug}.md"

    # Copy general skills with token resolution
    for slug, src_rel in skills_src.items():
        src_dir = SOURCE_SKILLS / src_rel
        dst_dir = out_root / skill_out_paths[slug]
        copy_skill_dir(src_dir, dst_dir, layout, skill_out_paths, rule_out_paths, skill_out_paths[slug])

    # Copy project skills with token resolution + frontmatter injection
    for prefixed_slug, src_rel in project_skills_src.items():
        project_slug = skill_provenance[prefixed_slug]
        src_dir = REPO_ROOT / src_rel
        dst_dir = out_root / skill_out_paths[prefixed_slug]
        copy_project_skill_dir(
            src_dir, dst_dir, layout, skill_out_paths, rule_out_paths,
            skill_out_paths[prefixed_slug], project_slug,
        )

    # Copy general rules with token resolution
    for slug, rule_rel in rules_src.items():
        src = SOURCE_SKILLS / rule_rel
        dst = out_root / rule_rel
        write_resolved(src, dst, layout, skill_out_paths, rule_out_paths, rule_rel)

    # Copy project rules with token resolution
    for prefixed_slug, src_rel in project_rules_src.items():
        src = REPO_ROOT / src_rel
        dst = out_root / rule_out_paths[prefixed_slug]
        write_resolved(src, dst, layout, skill_out_paths, rule_out_paths, Path(rule_out_paths[prefixed_slug]))

    # Copy PROJECT.md for active projects only.
    for slug, manifest in active_projects.items():
        project_md = SOURCE_PROJECTS / slug / "PROJECT.md"
        if not project_md.exists():
            continue
        dst = DIST / layout / "projects" / slug / "PROJECT.md"
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(project_md, dst)

    # Generate RESOLVER.md from RESOLVER.template.md
    template = SOURCE_SKILLS / "RESOLVER.template.md"
    if template.exists():
        write_resolved(template, out_root / "RESOLVER.md", layout, skill_out_paths, rule_out_paths, Path("RESOLVER.md"))

    # Copy the candidate kernel, entry-point, and matrix files at skills/ root.
    for fname in ("KERNEL.md", "RULES.md", "_coverage.md"):
        src = SOURCE_SKILLS / fname
        if src.exists():
            write_resolved(src, out_root / fname, layout, skill_out_paths, rule_out_paths, Path(fname))

    # Copy top-level repo files
    for fname in ROOT_FILES:
        src = REPO_ROOT / fname
        if src.exists():
            shutil.copy2(src, DIST / layout / fname)

    # Copy hooks/ unchanged (same in both layouts)
    src_hooks = REPO_ROOT / "hooks"
    dst_hooks = DIST / layout / "hooks"
    if src_hooks.exists():
        if dst_hooks.exists():
            shutil.rmtree(dst_hooks)
        shutil.copytree(src_hooks, dst_hooks)

    return skill_out_paths


def write_build_info(
    layout: str,
    skills_src: dict[str, Path],
    skill_out_paths: dict[str, str],
    active_projects: dict[str, ProjectManifest],
) -> None:
    """Write dist/<layout>/build-info.json."""
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            text=True,
            timeout=120,
            env=_deploy_git_environment(),
        ).strip()
    except Exception:
        commit = "unknown"

    release_version = VERSION_OVERRIDE
    if release_version is None and commit != "unknown":
        release_version = _release_version_for_revision(REPO_ROOT, commit)

    info = {
        "layout": layout,
        "source_commit": commit,
        "release_version": release_version,
        "built_at": build_time().isoformat(),
        "skill_count": len(skills_src),
        "slugs": sorted(skills_src.keys()),
        "active_projects": {
            slug: {"repo": m.repo, "status": m.status}
            for slug, m in active_projects.items()
        },
    }
    (DIST / layout / "build-info.json").write_text(json.dumps(info, indent=2) + "\n")


# ---------------------------------------------------------------------------
# Rules bundle (runtime-agnostic)
# ---------------------------------------------------------------------------

def _strip_frontmatter(content: str) -> str:
    """Remove YAML frontmatter (--- ... ---) from markdown content."""
    if not content.startswith("---\n"):
        return content
    end = content.find("\n---\n", 4)
    if end == -1:
        return content
    return content[end + 5:].lstrip("\n")


VERSION_OVERRIDE: str | None = None
RELEASE_TAG_RE = re.compile(r"^v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")


def _release_version_for_revision(repo_root: Path, revision: str) -> str | None:
    """Return the unique SemVer release tag naming this exact revision."""
    try:
        tags = subprocess.check_output(
            ["git", "-C", str(repo_root), "tag", "--points-at", revision],
            text=True, timeout=10, env=_deploy_git_environment(),
        ).splitlines()
    except (OSError, subprocess.SubprocessError):
        return None
    versions = sorted(tag[1:] for tag in tags if RELEASE_TAG_RE.fullmatch(tag))
    if len(versions) > 1:
        raise BuildError(
            f"deployment source {revision[:12]} has multiple release tags: "
            + ", ".join(versions)
        )
    return versions[0] if versions else None


def _get_version() -> str:
    """Prefer the exact release tag; otherwise report the VERSION baseline."""
    if VERSION_OVERRIDE:
        return VERSION_OVERRIDE
    try:
        head = subprocess.check_output(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
            text=True, timeout=5, env=_deploy_git_environment(),
        ).strip()
        tagged = _release_version_for_revision(REPO_ROOT, head)
        if tagged:
            return tagged
    except (OSError, subprocess.SubprocessError, BuildError):
        pass
    version_file = REPO_ROOT / "VERSION"
    if version_file.exists():
        return version_file.read_text().strip()
    return "dev"


def build_rules_bundle(
    rules_src: dict[str, Path],
    project_rules_src: Optional[dict[str, Path]] = None,
    rule_provenance: Optional[dict[str, str]] = None,
) -> None:
    """Concatenate RULES.md + general _*-rules.md + project _rules.md into a bundle.

    `rules_src` carries the general rule cohort discovered by `find_rules`
    (paths relative to SOURCE_SKILLS). `project_rules_src` and
    `rule_provenance` carry the active-project rule files discovered by
    `find_project_rules` (paths relative to REPO_ROOT; provenance maps each
    prefixed key like `siege-utilities--rules` to its project slug).

    Both project params default to None so consumers calling the bundle
    without project awareness (older callsites, wrapper repos that don't
    use the `projects/` convention) keep working unchanged.

    Layout of the bundle:
      banner -> RULES.md entry -> general rules (sorted) ->
      optional `## Project rules` section -> per-project rule sections (sorted).

    Emits:
      dist/RULES_BUNDLE.md  -- for system-prompt mounting
      dist/RULES_BUNDLE.json -- for selective injection / staleness hashing
    """
    DIST.mkdir(parents=True, exist_ok=True)

    project_rules_src = project_rules_src or {}
    rule_provenance = rule_provenance or {}

    version = _get_version()
    commit = source_commit(REPO_ROOT)
    built_at = build_time().isoformat()

    # Read RULES.md (entry point)
    rules_entry = SOURCE_SKILLS / "RULES.md"
    entry_content = ""
    if rules_entry.exists():
        entry_content = _strip_frontmatter(rules_entry.read_text())

    # Read each general rule (path is relative to SOURCE_SKILLS).
    general_contents: dict[str, str] = {}
    for slug in sorted(rules_src.keys()):
        src_path = SOURCE_SKILLS / rules_src[slug]
        if src_path.exists():
            general_contents[slug] = _strip_frontmatter(src_path.read_text())

    # Read each project rule (path is relative to REPO_ROOT).
    project_contents: dict[str, str] = {}
    for prefixed_slug in sorted(project_rules_src.keys()):
        src_path = REPO_ROOT / project_rules_src[prefixed_slug]
        if src_path.exists():
            project_contents[prefixed_slug] = _strip_frontmatter(src_path.read_text())

    # Provenance: every key marked as 'general' or '<project-slug>'. Consumers
    # who want to filter to one cohort (e.g. drop project rules for a session
    # that isn't working in any project's domain) read this dict.
    provenance: dict[str, str] = {slug: "general" for slug in general_contents}
    for prefixed_slug in project_contents:
        provenance[prefixed_slug] = rule_provenance.get(prefixed_slug, "unknown-project")

    # ---- Markdown bundle ----

    project_note = ""
    if project_contents:
        project_summary = ", ".join(sorted({rule_provenance.get(k, "?") for k in project_contents}))
        project_note = (
            f"\nIncludes project-namespaced rules for active project(s): "
            f"**{project_summary}**. Project rules apply only when the session is\n"
            f"working in that project's domain; treat them as scoped extensions of\n"
            f"the general cohort, not always-on rules across every project.\n"
        )

    banner = (
        f"# Rules Bundle\n"
        f"\n"
        f"**Version:** {version} | **Commit:** {commit} | **Built:** {built_at}\n"
        f"\n"
        f"This is a compatibility reference bundle produced by the source build.\n"
        f"The four consumer packages use their compact kernel and task-selected\n"
        f"skills; they do not include this root bundle.\n"
        f"\n"
        f"Loading this text establishes neither hook registration nor enforcement.\n"
        f"Use the exact host/backend acceptance procedure before claiming runtime\n"
        f"delivery, and avoid injecting this full bundle alongside the kernel.\n"
        f"{project_note}"
        f"\n"
        f"Source: siege-analytics/claude-configs-public @ {commit}\n"
        f"\n"
        f"---\n"
    )

    sections = [banner]

    if entry_content:
        sections.append(f"\n{entry_content}\n")

    for slug in sorted(general_contents.keys()):
        sections.append(f"\n---\n\n## `_{slug}-rules`\n\n{general_contents[slug]}\n")

    if project_contents:
        sections.append(
            "\n---\n\n## Project rules\n\n"
            "The rule files below ship with active projects. Each applies only\n"
            "when the session is working in that project's domain (e.g. editing\n"
            "code in the project's repo, running its CI, deploying its\n"
            "artifacts). When working outside any project's domain, treat these\n"
            "sections as reference rather than active discipline.\n"
        )
        for prefixed_slug in sorted(project_contents.keys()):
            project = rule_provenance.get(prefixed_slug, "unknown-project")
            sections.append(
                f"\n---\n\n### `{prefixed_slug}` (project: `{project}`)\n\n"
                f"{project_contents[prefixed_slug]}\n"
            )

    md_bundle = "".join(sections)
    (DIST / "RULES_BUNDLE.md").write_text(md_bundle)

    # ---- JSON bundle ----

    merged_rules: dict[str, str] = {**general_contents, **project_contents}
    json_bundle = {
        "version": version,
        "source_commit": commit,
        "built_at": built_at,
        "rule_count": len(merged_rules),
        "general_rule_count": len(general_contents),
        "project_rule_count": len(project_contents),
        "rules": merged_rules,
        "provenance": provenance,
    }
    if entry_content:
        json_bundle["entry_point"] = entry_content

    (DIST / "RULES_BUNDLE.json").write_text(json.dumps(json_bundle, indent=2) + "\n")

    project_suffix = f" (+{len(project_contents)} project)" if project_contents else ""
    print(
        f"  Rules bundle: {len(general_contents)} general{project_suffix} rules, "
        f"{len(md_bundle)} chars"
    )
    print(f"  -> dist/RULES_BUNDLE.md")
    print(f"  -> dist/RULES_BUNDLE.json")


# ---------------------------------------------------------------------------
# Craft Agent enforcement artifact
# ---------------------------------------------------------------------------

# Gate definitions: maps gate ID → hook script, enforcement surface, blocking condition.
# This is the single source of truth; the generated manifest + settings derive from it.
#
# Scoping fields (#873 P0, defect D6). These make gate identity data rather than
# hardcoded strings, so later stages (P1 runtime policy, P4 task-relevance) read
# the manifest instead of editing every script:
#   action_class    -- what class of action the gate governs. Used by P4
#                      gate_applies(); a gate is advisory for actions outside its
#                      class. One of: design | investigation | mutation |
#                      branch-state | skill-read | test-evidence.
#   runtime_policy   -- per-runtime enforcement mode (#873 P1, defect D5). The
#                      SAME hook is advisory in claude-code but fatal in craft
#                      (continue:false honored as a hard halt). "advisory" = narrate
#                      only; "block" = hard-stop. A gate must not be "block" in a
#                      runtime that treats the block as terminal-without-recovery.
#                      Keys: craft | claude-code | codex-cli | unknown.
#   block_signals    -- the stdout patterns ca-enforcement-gate.sh treats as a
#                      block, lifted out of that script's hardcoded BLOCK_PATTERNS
#                      so the manifest is the single source of truth.
# These fields are ADDITIVE in P0: the manifest carries them but no hook reads
# them yet. P1/P4 wire them in. This keeps P0 a pure, inert infrastructure change.
CA_ENFORCEMENT_GATES = [
    {
        "id": "think-gate",
        "rule_source": "_definition-of-done-rules.md",
        "hook": "hooks/resolver/think-gate-guard.sh",
        "surface": "UserPromptSubmit",
        "blocking": True,
        "condition": "Stale, expired, or scope-mismatched design signal; missing design note is advisory until mutation gates",
        "action_class": "design",
        "runtime_policy": {"craft": "advisory", "claude-code": "block", "codex-cli": "block", "unknown": "block"},
        "block_signals": ["STALE DESIGN", "SCOPE MISMATCH", "EXPIRED SIGNAL"],
    },
    {
        "id": "investigate-gate",
        "rule_source": "_definition-of-done-rules.md",
        "hook": "hooks/resolver/investigate-gate-guard.sh",
        "surface": "UserPromptSubmit",
        "blocking": True,
        "condition": "Think gate exists but no investigation artifact",
        "action_class": "investigation",
        "runtime_policy": {"craft": "advisory", "claude-code": "block", "codex-cli": "block", "unknown": "block"},
        "block_signals": ["STALE INVESTIGATION"],
    },
    {
        "id": "self-review",
        "rule_source": "_definition-of-done-rules.md",
        "hook": "hooks/git/pre-push-self-review.sh",
        "surface": "native-git-pre-push",
        "blocking": True,
        "condition": "Any new non-merge commit lacks required review evidence",
        "action_class": "mutation",
        "runtime_policy": {"craft": "block", "claude-code": "block", "codex-cli": "block", "unknown": "block"},
        "block_signals": [],
    },
    {
        "id": "branch-guard",
        "rule_source": "_writing-code-rules.md",
        "hook": "hooks/git/branch-guard.sh",
        "surface": "native-git-pre-push",
        "blocking": True,
        "condition": "Commit to protected branch",
        "action_class": "branch-state",
        "runtime_policy": {"craft": "block", "claude-code": "block", "codex-cli": "block", "unknown": "block"},
        "block_signals": [],
    },
    {
        "id": "test-guard",
        "rule_source": "_testing-frameworks-rules.md",
        "hook": "hooks/git/test-guard.sh",
        "surface": "native-git-pre-push",
        "blocking": True,
        "condition": "Push without test evidence (opt-in via testing: in PROJECT.md)",
        "action_class": "test-evidence",
        "runtime_policy": {"craft": "block", "claude-code": "block", "codex-cli": "block", "unknown": "block"},
        "block_signals": [],
    },
    {
        "id": "skill-enforcement-gate",
        "rule_source": "_definition-of-done-rules.md",
        "hook": "hooks/resolver/skill-enforcement-gate.sh",
        "surface": "UserPromptSubmit",
        "blocking": True,
        "condition": "SKILL.md not Read when think-gate status=implementing",
        "action_class": "skill-read",
        "runtime_policy": {"craft": "advisory", "claude-code": "block", "codex-cli": "block", "unknown": "block"},
        "block_signals": ["BLOCKED: knowledge-base consultation required"],
    },
]


def build_ca_enforcement() -> None:
    """Generate Craft Agent enforcement artifacts.

    Emits:
      dist/craft-agent/enforcement-manifest.json  -- gate definitions for auditability
      dist/craft-agent/settings-enforcement.json   -- hook settings fragment for merge
      dist/craft-agent/.githooks/{commit-msg,pre-push} -- native git boundaries
    """
    ca_dist = DIST / "craft-agent"
    ca_dist.mkdir(parents=True, exist_ok=True)

    contract = load_contract(REPO_ROOT)
    contract_sha256 = contract_digest(contract)
    _, effective_policy, effective_policy_selection = load_effective_policy_inputs(REPO_ROOT)
    effective_policy_sha256 = effective_policy_digest(effective_policy)
    version = _get_version()
    commit = source_commit(REPO_ROOT)

    # 1. Enforcement manifest — documents which gates block and why.
    manifest = {
        "version": version,
        "source_commit": commit,
        "built_at": build_time().isoformat(),
        "gate_contract_source": GATE_CONTRACT_SOURCE.as_posix(),
        "gate_contract_sha256": contract_sha256,
        "gate_contract": contract,
        "effective_policy_source": (
            f"git:{effective_policy_selection['policy_revision']}:"
            f"{effective_policy_selection['policy_path']}"
        ),
        "effective_policy_sha256": effective_policy_sha256,
        "effective_policy": effective_policy,
        "effective_policy_selection": effective_policy_selection,
        "effective_policy_evidence_state": "configured",
        "gates": CA_ENFORCEMENT_GATES,
    }
    manifest_text = json.dumps(manifest, indent=2) + "\n"
    (ca_dist / "enforcement-manifest.json").write_text(manifest_text)
    # The manifest is colocated into each CONSUMER PACKAGE's hooks/ dir by
    # build_consumer_packages() (that function copies hooks subdir-by-subdir, so
    # a root-level file would be dropped -- #892 FU1 review). It is deliberately
    # NOT written into the source hooks/ tree: that would commit a generated file
    # and the repo-dev resolver path (hooks/../../dist/craft-agent/) already
    # covers running from the checkout.

    # 2. Settings enforcement fragment — the CA enforcement wrapper as a
    #    UserPromptSubmit hook.  The installer merges this into the workspace's
    #    .claude/settings.json.
    settings_fragment = {
        "_comment_": (
            "Generated by build.py for Craft Agent enforcement (#409). "
            "The ca-enforcement-gate.sh wrapper converts advisory gate output "
            "into blocking continue:false signals.  Merge into workspace "
            ".claude/settings.json — do not replace the full file."
        ),
        "_gate_contract": {
            "schema_version": contract["schema_version"],
            "contract_version": contract["contract_version"],
            "source": GATE_CONTRACT_SOURCE.as_posix(),
            "sha256": contract_sha256,
            "evidence_state": "configured",
        },
        "hooks": {
            "UserPromptSubmit": [
                {
                    "hooks": [
                        {
                            "type": "command",
                            "command": "/path/to/hooks/resolver/ca-enforcement-gate.sh",
                            "timeout": 15,
                        }
                    ]
                }
            ]
        },
        "env": {
            "CLAUDE_CA_ENFORCE": "1"
        },
    }
    (ca_dist / "settings-enforcement.json").write_text(
        json.dumps(settings_fragment, indent=2) + "\n"
    )

    # 3. Native git hooks. Both boundaries have canonical, reviewed source
    # files and are copied byte-for-byte. Range review uses the native protocol.
    # Retained legacy dispatch is configured evidence only; it does not establish
    # native branch/test semantics. Their migration remains separately gated.
    githooks_dir = ca_dist / ".githooks"
    githooks_dir.mkdir(parents=True, exist_ok=True)
    for hook_name in ("commit-msg", "pre-push"):
        hook_source = REPO_ROOT / ".githooks" / hook_name
        if not hook_source.is_file() or not hook_source.stat().st_mode & 0o111:
            raise BuildError(
                f"gate contract registered .githooks/{hook_name} is missing or not executable"
            )
        shutil.copy2(hook_source, githooks_dir / hook_name)

    push_gates = [g for g in CA_ENFORCEMENT_GATES if g["surface"] == "native-git-pre-push"]
    if [g["hook"] for g in push_gates] != [
        "hooks/git/pre-push-self-review.sh", "hooks/git/branch-guard.sh", "hooks/git/test-guard.sh",
    ]:
        raise BuildError("native pre-push dispatch disagrees with its reviewed registration")

    print(f"  CA enforcement: {len(CA_ENFORCEMENT_GATES)} gates")
    print(f"    {sum(1 for g in CA_ENFORCEMENT_GATES if g['surface'] == 'UserPromptSubmit')} UserPromptSubmit (continue:false)")
    print(f"    {len(push_gates)} native git pre-push")
    print(f"  -> dist/craft-agent/enforcement-manifest.json")
    print(f"  -> dist/craft-agent/settings-enforcement.json")
    print(f"  -> dist/craft-agent/.githooks/commit-msg")
    print(f"  -> dist/craft-agent/.githooks/pre-push")


# ---------------------------------------------------------------------------
# Consumer packages (claude-code, craft-agent)
# ---------------------------------------------------------------------------

# Matchers that only exist in Craft Agent (MCP session tools).
# Filtered from the claude-code settings snippet.
CA_ONLY_MATCHERS = {
    "mcp__session__send_agent_message",
    "mcp__session__spawn_session",
    "mcp__session__browser_tool",
}


def _filter_settings_for_claude_code(settings: dict) -> dict:
    """Remove CA-only matchers from a settings snippet for Claude Code."""
    import copy
    filtered = copy.deepcopy(settings)
    hooks = filtered.get("hooks", {})
    for event_name, groups in list(hooks.items()):
        if not isinstance(groups, list):
            continue
        hooks[event_name] = [
            g for g in groups
            if g.get("matcher", "") not in CA_ONLY_MATCHERS
        ]
        if not hooks[event_name]:
            del hooks[event_name]
    return filtered


def build_resolver_runtime_manifest(layout: str = "flat") -> dict:
    """Create resolver metadata with paths for one installed skill layout."""
    if layout not in ("nested", "flat"):
        raise BuildError(f"Unknown resolver runtime layout: {layout}")
    manifest = json.loads((REPO_ROOT / "catalog" / "resolver-manifest.json").read_text())
    inventory = json.loads((REPO_ROOT / "catalog" / "skills-inventory.json").read_text())
    known = {}
    known_by_source = {}
    output_prefix = f"dist/{layout}/skills/"
    package_root = Path("dist") / layout
    for item in sorted(inventory["items"], key=lambda value: value["slug"]):
        layout_outputs = [
            Path(value) for value in item["generated_outputs"]
            if str(value).startswith(output_prefix)
        ]
        if len(layout_outputs) != 1:
            raise BuildError(
                f"resolver source {item['slug']} must have exactly one {layout} generated output"
            )
        package_path = layout_outputs[0].relative_to(package_root)
        if package_path.suffix.lower() != ".md":
            package_path /= "SKILL.md"
        metadata = {
            "slug": item["slug"],
            "kind": item["kind"],
            "source_path": item["source_path"],
            "package_path": package_path.as_posix(),
            "characters": item["characters"],
            "estimated_tokens": item["estimated_tokens"],
        }
        known[item["slug"]] = metadata
        known_by_source[item["source_path"]] = metadata
    manifest["known"] = known
    manifest["known_by_source"] = known_by_source
    # Preserve the historical flat intermediate for tooling that inspects dist/.
    if layout == "flat":
        (DIST / "resolver-manifest.json").write_text(
            json.dumps(manifest, indent=2, sort_keys=True) + "\n"
        )
    return manifest


def write_package_resolver_manifest(pkg_dir: Path, layout: str = "flat") -> None:
    """Write layout-correct resolver metadata from final generated skill bytes."""
    manifest = build_resolver_runtime_manifest(layout)
    for source, metadata in manifest["known_by_source"].items():
        generated = pkg_dir / metadata["package_path"]
        if not generated.is_file():
            raise BuildError(f"package resolver metadata has no generated source for {source}: {generated}")
        characters = len(generated.read_text())
        metadata["characters"] = characters
        metadata["estimated_tokens"] = (characters + 3) // 4
    for slug, winner in manifest["known"].items():
        refreshed = manifest["known_by_source"][winner["source_path"]]
        if refreshed["slug"] != slug:
            raise BuildError(f"package resolver identity mismatch: {slug}")
        winner["characters"] = refreshed["characters"]
        winner["estimated_tokens"] = refreshed["estimated_tokens"]
    catalog = pkg_dir / "catalog"
    catalog.mkdir(parents=True, exist_ok=True)
    (catalog / "resolver-manifest.json").write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n"
    )


def install_hook_runtime(pkg_dir: Path, layout: str, include_validator: bool = False) -> None:
    """Install all scripts and catalogs required by shipped hooks."""
    bin_dir = pkg_dir / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    script_names = ["resolve-load-set.py", "review-risk.py", "prepare-task-branch.py", "new-task-gate.py", "project-settings-bootstrap.py"]
    if include_validator:
        script_names.insert(0, "validate-hooks.py")
    for script_name in script_names:
        shutil.copy2(REPO_ROOT / "bin" / script_name, bin_dir / script_name)
    write_package_resolver_manifest(pkg_dir, layout)
    shutil.copy2(
        REPO_ROOT / "catalog" / "review-risk-policy.json",
        pkg_dir / "catalog" / "review-risk-policy.json",
    )


def write_package_documentation(pkg_dir: Path, form: str) -> None:
    """Describe this output's shipped contract, not the source checkout's tools."""
    if form not in ('nested', 'flat', 'claude-code', 'craft-agent'):
        raise BuildError(f'Unknown package documentation form: {form}')
    source_commit = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=REPO_ROOT, text=True, timeout=120).strip()
    upstream = f'https://github.com/siege-analytics/claude-configs-public/tree/{source_commit}'
    metadata = 'build-info.json' if form in ('nested', 'flat') else 'package.json'
    paths = [metadata, 'skills/KERNEL.md', 'catalog/resolver-manifest.json',
             'catalog/review-risk-policy.json', 'bin/resolve-load-set.py',
             'bin/review-risk.py', 'bin/prepare-task-branch.py', 'bin/new-task-gate.py', 'hooks/settings-snippet.json',
             'hooks/resolver/inject-resolver.sh', 'CHANGELOG.md', 'LICENSE',
             'THIRD_PARTY_NOTICES.md']
    if form in ('claude-code', 'craft-agent'):
        paths.append('bin/validate-hooks.py')
    if form == 'craft-agent':
        paths.extend(['settings-enforcement.json', 'enforcement-manifest.json',
                      '.githooks/commit-msg', '.githooks/pre-push',
                      'automations-snippet.json', 'standing-order-watchdog.json',
                      'mission-continuation.cjs'])
    for name in paths:
        if not (pkg_dir / name).is_file():
            raise BuildError(f'{form} documentation requires missing package file: {name}')
    kind = ('Nested skill layout' if form == 'nested' else 'Flat skill layout')
    if form in ('claude-code', 'craft-agent'):
        kind += ' with runtime-specific hook configuration and a package validator'
    lines = [f'# Siege {form} package', '', kind + '.', '',
             f'Source revision: `{source_commit}`. Consumer tag: `vX.Y.Z-{form}`.',
             'Use the release manifest and its exact archive digest to select a version.',
             '', '## Included files', '',
             *[f'- [{name}]({name})' for name in paths], '',
             'The skill tree and resolver catalog form one unit. Keep the package directory',
             'structure intact when extracting or copying it to a new consumer location.',
             'Each resolver result reports the actual package-relative load path.', '',
             '## Package-local diagnostics', '',
             'From this package root, with Python 3, run these read-only diagnostics:', '',
             '```sh',
             'python3 bin/resolve-load-set.py --prompt "review this Python diff" --repo other/repo',
             'python3 bin/review-risk.py --paths README.md',
             '```', '',
             'The first command reports selected content; the second classifies a sample',
             'path. Neither command grants permission or proves host hook registration.']
    if form in ('claude-code', 'craft-agent'):
        lines.extend(['', 'Validate the packaged hook configuration:', '', '```sh',
                      'python3 bin/validate-hooks.py .', '```', '',
                      'This checks configuration and files, not actual host invocation.'])
    lines.extend(['', '## Integration boundary', '',
                  'The runtime prompt hook reads `skills/KERNEL.md` and loads selected skills',
                  'on demand. This output does not ship root `RESOLVER.md` or',
                  '`RULES_BUNDLE.*`, and does not require them for that prompt path.',
                  'Do not mount a global compatibility bundle alongside the compact kernel.', '',
                  'Hook snippets are unregistered configuration with path placeholders.',
                  'Extracting this archive does not install an enforcement stack. The source',
                  'installer, wiring tools, drift tooling and generation-management tools',
                  'are not part of this package. Use the separately reviewed source workflow',
                  'for host-specific registration and upgrade; preserve existing operator',
                  'settings and project declarations there. Never replace a live workspace',
                  'with an unchecked copy of a new archive.', '',
                  'The presence of a hook, manifest, procedure or model label establishes',
                  'no live capability. Verify the exact host/backend, registered path and',
                  'allowed/denied behavior before calling enforcement live. A required',
                  'unsupported capability remains a failed acceptance condition.'])
    if form == 'craft-agent':
        lines.extend(['', 'The Craft-specific fragments and native Git hook files listed above are',
                      'configuration candidates. Native hooks require explicit registration in',
                      'each target repository; local hook bypass is not server-side protection.'])
    lines.extend(['', f'[Source integration and development documentation]({upstream}/README.md).',
                  f'[Report or review changes in the source repository]({upstream}/CONTRIBUTING.md).', ''])
    (pkg_dir / 'README.md').write_text('\n'.join(lines))
    (pkg_dir / 'CONTRIBUTING.md').write_text(
        '# Contributing\n\nThis is a generated consumer package. Submit source changes through the\n'
        f'[source contribution guide]({upstream}/CONTRIBUTING.md), then rebuild and\n'
        'select a newly reviewed immutable release. See [this package contract](README.md)\n'
        'for included files and local diagnostics.\n'
    )


def build_consumer_packages() -> None:
    """Build dist/claude-code/ and dist/craft-agent/ consumer packages.

    Each package is self-contained: hooks/, lib/, settings-snippet.json,
    skills/ (flat layout), and validate-hooks.py. The craft-agent package
    additionally includes enforcement artifacts from build_ca_enforcement()
    plus Craft-native automation/reference snippets.

    The claude-code package filters CA-only matchers from settings-snippet.json
    (tools like mcp__session__* don't exist in Claude Code).
    """
    snippet_path = REPO_ROOT / "hooks" / "settings-snippet.json"
    settings = json.loads(snippet_path.read_text())

    version = _get_version()
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT, text=True,
            timeout=120,
        ).strip()
    except Exception:
        commit = "unknown"

    for target in ("claude-code", "craft-agent"):
        pkg_dir = DIST / target
        pkg_dir.mkdir(parents=True, exist_ok=True)

        # Copy hooks (shell scripts + lib helpers)
        src_hooks = REPO_ROOT / "hooks"
        dst_hooks = pkg_dir / "hooks"
        if dst_hooks.exists():
            shutil.rmtree(dst_hooks)
        dst_hooks.mkdir()

        for subdir in ("bash", "git", "write", "resolver", "infrastructure", "agent-comms", "lib"):
            src_sub = src_hooks / subdir
            if not src_sub.exists():
                continue
            dst_sub = dst_hooks / subdir
            dst_sub.mkdir(parents=True, exist_ok=True)
            for f in src_sub.iterdir():
                if f.is_file() and not f.name.startswith(".") and " " not in f.name:
                    shutil.copy2(f, dst_sub / f.name)

        # Copy _test/ for hook validation
        test_src = src_hooks / "_test"
        if test_src.exists():
            shutil.copytree(test_src, dst_hooks / "_test", dirs_exist_ok=True)

        # Write settings snippet (filtered for claude-code)
        if target == "claude-code":
            pkg_settings = _filter_settings_for_claude_code(settings)
        else:
            pkg_settings = settings
        (pkg_dir / "hooks" / "settings-snippet.json").write_text(
            json.dumps(pkg_settings, indent=2) + "\n"
        )

        # Colocate the enforcement manifest inside EACH package's hooks/ dir
        # (#892 FU1 review findings #1/#2). build_consumer_packages copies hooks
        # subdir-by-subdir, so a file at the hooks/ root is NOT carried along; we
        # must write it here explicitly. gate-registry.sh resolves the manifest
        # at hooks/../enforcement-manifest.json relative to its own location, so
        # this colocated copy is found in the deployed package -- WITHOUT the
        # parent-directory walk-up that let a foreign manifest be picked up.
        src_manifest = DIST / "craft-agent" / "enforcement-manifest.json"
        if src_manifest.exists():
            shutil.copy2(src_manifest, pkg_dir / "hooks" / "enforcement-manifest.json")

        # Copy skills from flat layout
        flat_skills = DIST / "flat" / "skills"
        if flat_skills.exists():
            dst_skills = pkg_dir / "skills"
            if dst_skills.exists():
                shutil.rmtree(dst_skills)
            shutil.copytree(flat_skills, dst_skills)
            if target == "craft-agent":
                missing_top_level = [
                    slug for slug in ("code-review", "qml-component-review")
                    if not (dst_skills / slug / "SKILL.md").exists()
                ]
                if missing_top_level:
                    raise BuildError(
                        "Craft Agent package is missing top-level flat skill(s): "
                        + ", ".join(missing_top_level)
                    )
                # Strip Craft-incompatible keys from skills
                for md_file in dst_skills.rglob("*.md"):
                    original = md_file.read_text()
                    processed = strip_craft_incompatible_keys(original)
                    if processed != original:
                        md_file.write_text(processed)

        # Copy Craft Agent automation/reference artifacts.
        if target == "craft-agent":
            ca_artifact_dir = REPO_ROOT / "craft-agent"
            for artifact_name in ("automations-snippet.json", "standing-order-watchdog.json", "mission-continuation.cjs"):
                artifact_src = ca_artifact_dir / artifact_name
                if artifact_src.exists():
                    shutil.copy2(artifact_src, pkg_dir / artifact_name)

        # Copy validators plus all hook runtime dependencies. Dedicated
        # consumer packages use the flat skill tree copied above.
        install_hook_runtime(pkg_dir, "flat", include_validator=True)

        # Write package manifest
        pkg_manifest = {
            "package": target,
            "version": version,
            "source_commit": commit,
            "built_at": build_time().isoformat(),
        }
        (pkg_dir / "package.json").write_text(
            json.dumps(pkg_manifest, indent=2) + "\n"
        )

        # Copy root files
        for root_file in ROOT_FILES:
            src = REPO_ROOT / root_file
            if src.exists():
                shutil.copy2(src, pkg_dir / root_file)

        hook_count = sum(1 for _ in dst_hooks.rglob("*.sh"))
        print(f"  {target}: {hook_count} hook scripts, settings-snippet.json")

    print(f"  -> dist/claude-code/")
    print(f"  -> dist/craft-agent/")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def strip_craft_incompatible_keys(text: str) -> str:
    """Remove frontmatter keys that Craft Agent misinterprets.

    Matches electinfo_claude_skills/scripts/build.py pattern.
    """
    lines = text.splitlines(keepends=True)
    if not lines or lines[0].strip() != "---":
        return text
    result = [lines[0]]
    closed = False
    for line in lines[1:]:
        if not closed:
            if line.strip() == "---":
                closed = True
                result.append(line)
                continue
            key = line.split(":")[0].strip() if ":" in line else ""
            if key in CRAFT_INCOMPATIBLE_KEYS:
                continue
        result.append(line)
    return "".join(result)


def _merge_ca_enforcement_settings(src: Path, dst: Path) -> None:
    """Merge CA enforcement hook into existing .claude/settings.json.

    Adds the ca-enforcement-gate.sh UserPromptSubmit entry and the
    CLAUDE_CA_ENFORCE env var.  Preserves all operator-owned settings.
    If the enforcement hook is already present (by command path match),
    it is replaced with the build-generated version.
    """
    try:
        existing = json.loads(dst.read_text())
    except FileNotFoundError:
        existing = {}
    except json.JSONDecodeError as exc:
        raise BuildError(f"invalid existing enforcement settings; refusing to overwrite {dst}: {exc}") from exc

    generated = json.loads(src.read_text())

    if "hooks" not in existing:
        existing["hooks"] = {}
    if "UserPromptSubmit" not in existing["hooks"]:
        existing["hooks"]["UserPromptSubmit"] = []

    # The generated fragment has one UserPromptSubmit entry with the
    # enforcement wrapper.  Resolve the path placeholder.
    ws_root = dst.parent.parent  # .claude/settings.json → workspace root
    gen_hooks = generated.get("hooks", {}).get("UserPromptSubmit", [])
    for entry in gen_hooks:
        for hook in entry.get("hooks", []):
            if "command" in hook:
                resolved = hook["command"].replace(
                    "/path/to", str(ws_root)
                )
                if resolved.endswith("ca-enforcement-gate.sh"):
                    resolved = shlex.quote(resolved)
                hook["command"] = resolved

    # Retirement requires the exact generated command identity, not a basename
    # substring that could belong to an unrelated operator hook.
    managed_commands = {
        tuple(shlex.split(hook["command"]))
        for group in gen_hooks for hook in group.get("hooks", [])
        if hook.get("type") == "command" and isinstance(hook.get("command"), str)
    }

    def owned_wrapper(hook: object) -> bool:
        if not isinstance(hook, dict) or hook.get("type") != "command" or not isinstance(hook.get("command"), str):
            return False
        try:
            tokens = tuple(shlex.split(hook["command"]))
        except ValueError:
            tokens = ()  # An unparseable operator command establishes no ownership.
        return tokens in managed_commands

    retained = []
    for group in existing["hooks"]["UserPromptSubmit"]:
        if isinstance(group, dict) and isinstance(group.get("hooks"), list):
            original = group["hooks"]
            group["hooks"] = [hook for hook in original if not owned_wrapper(hook)]
            if original and not group["hooks"]:
                continue
        retained.append(group)
    existing["hooks"]["UserPromptSubmit"] = retained + gen_hooks

    # Set the enforcement env var.
    if "env" not in existing:
        existing["env"] = {}
    existing["env"]["CLAUDE_CA_ENFORCE"] = "1"

    dst.write_text(json.dumps(existing, indent=2) + "\n")
    print(f"  Merged CA enforcement into {dst}")


def _legacy_owned_artifacts() -> list[dict]:
    """Bound retirement authority to observed legacy dispatcher bytes."""
    manifest = json.loads((REPO_ROOT / "catalog/legacy-owned-artifacts.json").read_text())
    artifacts = manifest.get("artifacts")
    if manifest.get("schema_version") != 1 or not isinstance(artifacts, list):
        raise BuildError("invalid legacy-owned artifact manifest")
    for item in artifacts:
        if (not isinstance(item, dict)
                or item.get("relative_path") != "skills/RESOLVER.md"
                or type(item.get("size_bytes")) is not int or item["size_bytes"] < 0
                or not re.fullmatch(r"[0-9a-f]{64}", str(item.get("sha256", "")))
                or not isinstance(item.get("provenance"), dict)
                or item["provenance"].get("kind") != "observed-legacy-installation-artifact"):
            raise BuildError("invalid legacy-owned artifact entry")
    return artifacts


def _retire_legacy_owned_artifacts(workspace: Path, artifacts: list[dict]) -> None:
    for item in artifacts:
        path = workspace / item["relative_path"]
        # Unknown files, aliases, and operator modifications retain ownership.
        if path.parent.is_symlink():
            continue
        try:
            info = path.lstat()
        except FileNotFoundError:
            info = None  # An absent legacy artifact needs no retirement.
        if info is None or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            continue
        if info.st_size == item["size_bytes"] and hashlib.sha256(path.read_bytes()).hexdigest() == item["sha256"]:
            path.unlink()


def deploy_to_workspace(craft_workspace: Path = CRAFT_WORKSPACE, *, write_stamp: bool = True) -> None:
    """Sync flat layout to the Craft Agent workspace.

    Copies dist/flat/skills/ → ~/.craft-agent/workspaces/my-workspace/skills/,
    dist/flat/hooks/ → ~/.craft-agent/workspaces/my-workspace/hooks/,
    and RESOLVER.md → ~/.craft-agent/workspaces/my-workspace/RESOLVER.md.
    Strips Craft-incompatible frontmatter keys from .md files during copy.
    """
    ws_skills = craft_workspace / "skills"
    flat_skills = DIST / "flat" / "skills"
    if not flat_skills.exists():
        raise BuildError("dist/flat/skills/ does not exist — run build first")
    if not craft_workspace.exists():
        print(f"  Workspace not found at {craft_workspace}, skipping deploy")
        return
    legacy_artifacts = _legacy_owned_artifacts()
    # Refresh exact incoming managed files; preserve all unclaimed paths,
    # including operator files inside a managed skill directory. Obsolete paths
    # remain unless their exact bytes have explicit legacy ownership evidence.
    src_hooks = DIST / "flat" / "hooks"
    _validate_deploy_paths(craft_workspace, [
        *(
            str(Path("skills") / path.relative_to(flat_skills))
            for path in flat_skills.rglob("*") if path.is_file()
        ),
        *(
            str(Path("hooks") / path.relative_to(src_hooks))
            for path in src_hooks.rglob("*") if path.is_file()
        ),
    ])
    _retire_legacy_owned_artifacts(craft_workspace, legacy_artifacts)

    stripped_count = 0
    for src_path in flat_skills.rglob("*"):
        rel = src_path.relative_to(flat_skills)
        dst_path = ws_skills / rel
        if src_path.is_dir():
            dst_path.mkdir(parents=True, exist_ok=True)
            continue
        dst_path.parent.mkdir(parents=True, exist_ok=True)
        if src_path.suffix.lower() == ".md":
            original = src_path.read_text()
            processed = strip_craft_incompatible_keys(original)
            dst_path.write_text(processed)
            if processed != original:
                stripped_count += 1
        else:
            shutil.copy2(src_path, dst_path)

    resolver_src = REPO_ROOT / "RESOLVER.md"
    if resolver_src.exists():
        original = resolver_src.read_text()
        (craft_workspace / "RESOLVER.md").write_text(
            strip_craft_incompatible_keys(original)
        )

    # Overlay shipped hooks without deleting operator-owned workspace files.
    # Removed package files remain until an exact-ownership retirement entry is
    # approved; the install path must never treat the whole directory as ours.
    ws_hooks = craft_workspace / "hooks"
    if src_hooks.exists():
        ws_hooks.mkdir(parents=True, exist_ok=True)
        for src_path in src_hooks.rglob("*"):
            relative = src_path.relative_to(src_hooks)
            dst_path = ws_hooks / relative
            if src_path.is_dir():
                dst_path.mkdir(parents=True, exist_ok=True)
            elif src_path.is_file():
                dst_path.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src_path, dst_path)
        hooks_count = sum(1 for _ in ws_hooks.rglob("*.sh"))
        print(f"  Synced {hooks_count} hook script(s) to {ws_hooks}/")

    # Keep the full rules bundle as an on-demand compatibility artifact, but
    # auto-mount only the compact kernel. Existing installer-owned bundle
    # symlinks are migrated; operator-owned files/symlinks remain untouched.
    bundle_md = DIST / "RULES_BUNDLE.md"
    if not bundle_md.exists():
        raise BuildError("dist/RULES_BUNDLE.md missing — compatibility rollback unavailable")
    shutil.copy2(bundle_md, craft_workspace / "RULES_BUNDLE.md")
    print(f"  Copied RULES_BUNDLE.md to {craft_workspace}/ (on-demand compatibility)")
    kernel_md = DIST / "flat" / "skills" / "KERNEL.md"
    if not kernel_md.exists():
        raise BuildError("dist/flat/skills/KERNEL.md missing — refusing ungoverned deployment")
    else:
        shutil.copy2(kernel_md, craft_workspace / "KERNEL.md")
        print(f"  Copied KERNEL.md to {craft_workspace}/")
        claudemd_dst = craft_workspace / "CLAUDE.md"
        if claudemd_dst.is_symlink():
            target = claudemd_dst.readlink()
            if target in (Path("RULES_BUNDLE.md"), Path("KERNEL.md")):
                claudemd_dst.unlink()
                claudemd_dst.symlink_to("KERNEL.md")
                print("  Symlinked CLAUDE.md -> KERNEL.md (progressive auto-mount)")
            else:
                print(f"  [warn] {claudemd_dst} points at {target}; not overwriting operator-owned CLAUDE.md.")
        elif not claudemd_dst.exists():
            claudemd_dst.symlink_to("KERNEL.md")
            print("  Symlinked CLAUDE.md -> KERNEL.md (progressive auto-mount)")
        else:
            print(
                f"  [warn] {claudemd_dst} exists as a regular file; not overwriting.\n"
                f"         Kernel-only verification requires byte-identical KERNEL.md content; "
                f"replace it explicitly or rename it and re-run --deploy."
            )

    # Deploy CA enforcement artifacts.
    ca_dist = DIST / "craft-agent"
    if ca_dist.exists():
        # Copy enforcement manifest for auditability.
        manifest_src = ca_dist / "enforcement-manifest.json"
        if manifest_src.exists():
            shutil.copy2(manifest_src, craft_workspace / "enforcement-manifest.json")
            # gate-registry.sh resolves only these trusted colocated bytes in
            # installed layouts. The root copy is retained for audit clients.
            shutil.copy2(manifest_src, craft_workspace / "hooks" / "enforcement-manifest.json")

        # Install selector and review-policy runtimes used by prompt/native hooks.
        # Hooks execute relative to the workspace root after deployment, so
        # packaging these only inside dist/craft-agent is insufficient.
        for rel in (
            Path("bin/resolve-load-set.py"),
            Path("catalog/resolver-manifest.json"),
            Path("bin/review-risk.py"),
            Path("bin/prepare-task-branch.py"),
            Path("bin/new-task-gate.py"),
            Path("catalog/review-risk-policy.json"),
        ):
            src = ca_dist / rel
            if src.exists():
                dst = craft_workspace / rel
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(src, dst)

        # Install native git hooks (.githooks/pre-push).
        githooks_src = ca_dist / ".githooks"
        ws_githooks = craft_workspace / ".githooks"
        if githooks_src.exists():
            ws_githooks.mkdir(parents=True, exist_ok=True)
            for hook_file in githooks_src.iterdir():
                dst = ws_githooks / hook_file.name
                shutil.copy2(hook_file, dst)
                dst.chmod(0o755)
            print(f"  Installed {sum(1 for _ in githooks_src.iterdir())} native git hook(s) to {ws_githooks}/")

        # A router receipt selects the non-autoload policy filename. Its
        # presence is routing only; the bootstrap helper verifies its authority.
        # Never re-add a managed wrapper to SDK-autoload project settings after
        # scoped registration, even if the receipt itself needs repair.
        settings_src = ca_dist / "settings-enforcement.json"
        receipt = craft_workspace / ".claude" / "craft-hook-registration.json"
        settings_name = "craft-settings.json" if receipt.exists() or receipt.is_symlink() else "settings.json"
        settings_dst = craft_workspace / ".claude" / settings_name
        if settings_src.exists() and settings_dst.exists():
            _merge_ca_enforcement_settings(settings_src, settings_dst)

    # Write deploy-stamp.json so the pre-push hook can verify deployment
    # happened after the last commit touching hooks/skills/rules (#489).
    try:
        head_commit = subprocess.check_output(
            ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
            text=True, timeout=5,
        ).strip()
    except Exception:
        head_commit = "unknown"
    stamp = {
        "commit": head_commit,
        "timestamp": build_time().isoformat(),
        "repo_root": str(REPO_ROOT),
    }
    stamp_path = craft_workspace / "deploy-stamp.json"
    if write_stamp:
        stamp_path.write_text(json.dumps(stamp, indent=2) + "\n")

    print(f"  Deployed to {craft_workspace}/ ({stripped_count} files stripped)")


BUILD_EPOCH = None


def build_time():
    """Use a supplied source epoch for reproducible exports; normal builds use now."""
    return datetime.now(timezone.utc) if BUILD_EPOCH is None else datetime.fromtimestamp(BUILD_EPOCH, timezone.utc)


def main() -> int:
    global DIST, BUILD_EPOCH, VERSION_OVERRIDE
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-date-epoch", type=int, help="reproducible export timestamp from the selected source commit")
    parser.add_argument("--resolved-release-version", help=argparse.SUPPRESS)
    parser.add_argument("--check", action="store_true", help="Validate tokens; do not write output")
    parser.add_argument("--layout", choices=("nested", "flat", "both"), default="both")
    parser.add_argument("--deploy", action="store_true", help="After building, sync flat layout to Craft Agent workspace")
    parser.add_argument("--craft-workspace", type=Path, default=CRAFT_WORKSPACE, help="Target Craft Agent workspace path for --deploy (default: %(default)s)")
    parser.add_argument("--dist", type=Path, help="Build into this isolated output root instead of repository dist/")
    parser.add_argument("--selection", type=Path, help="versioned selected build input; registration requires independent pins")
    parser.add_argument("--source", type=Path, default=REPO_ROOT, help="local Git source for selected components")
    parser.add_argument("--policy-root", type=Path, help="independently registered policy repository")
    parser.add_argument("--policy-inputs", type=Path, help="independent policy registration source")
    parser.add_argument("--policy-inputs-sha256", help="independent host/repository policy pin")
    parser.add_argument("--registration-inputs", type=Path, help="independent local registration definition")
    parser.add_argument("--registration-inputs-sha256", help="independent registration pin")
    args = parser.parse_args()
    if args.resolved_release_version:
        if not re.fullmatch(r"(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)", args.resolved_release_version):
            parser.error("--resolved-release-version must be a plain semantic version")
        VERSION_OVERRIDE = args.resolved_release_version

    if args.source_date_epoch is not None:
        if args.source_date_epoch < 0 or args.deploy or args.selection:
            parser.error("source-date-epoch requires a nonnegative local compatibility export")
        BUILD_EPOCH = args.source_date_epoch

    if args.selection:
        try:
            if args.deploy or not args.dist or args.layout != "both":
                raise BuildError("selected builds require --dist, both layouts and no deployment")
            if args.policy_root is None or args.policy_inputs is None or args.policy_inputs_sha256 is None:
                raise BuildError("selected builds require independent policy root, source and digest")
            spec = importlib.util.spec_from_file_location("package_selection", REPO_ROOT / "bin/package_selection.py")
            selected = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(selected)
            receipt = selected.build(args.source, args.dist, selected.effective.read_json(args.selection),
                                     policy_root=args.policy_root, policy_source=args.policy_inputs,
                                     policy_sha256=args.policy_inputs_sha256, check=args.check,
                                     registration_source=args.registration_inputs,
                                     registration_sha256=args.registration_inputs_sha256)
            print(json.dumps(receipt, sort_keys=True))
            return 0
        except (BuildError, OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError) as error:
            print(json.dumps({"state": "error", "diagnostic": str(error), "authorization_effect": "none"}), file=sys.stderr)
            return 1
    if args.source != REPO_ROOT or any(value is not None for value in
                                      (args.policy_root, args.policy_inputs, args.policy_inputs_sha256,
                                       args.registration_inputs, args.registration_inputs_sha256)):
        parser.error("explicit source/policy arguments require --selection")

    if args.dist:
        if args.deploy:
            print("BUILD ERROR: --dist cannot be combined with --deploy", file=sys.stderr)
            return 1
        DIST = args.dist.resolve()

    if args.deploy:
        try:
            _validate_deploy_target(REPO_ROOT, args.craft_workspace)
            deploy_source = validate_deploy_source(REPO_ROOT)
        except BuildError as e:
            print(f"BUILD ERROR: {e}", file=sys.stderr)
            return 1
        if deploy_source:
            print(f"Deploy source verified: current origin/main {deploy_source}")
            if args.check:
                print("BUILD ERROR: --check cannot be combined with exact-main deployment", file=sys.stderr)
                return 1
            try:
                deploy_exact_revision(REPO_ROOT, deploy_source, args.craft_workspace, args.layout,
                                      output_root=DIST)
            except BuildError as exc:
                print(f"BUILD ERROR: {exc}", file=sys.stderr)
                return 1
            return 0

    # Phase 0: Validate the bounded gate/capability source and fixtures. This is
    # structural/configured evidence only; live host proof is intentionally not
    # inferred by the build.
    print("Validating gate contracts...")
    try:
        gate_contract = load_contract(REPO_ROOT)
        gate_fixtures = load_fixtures(REPO_ROOT, gate_contract)
        _, effective_policy, effective_policy_selection = load_effective_policy_inputs(REPO_ROOT)
    except ValueError as e:
        print(f"BUILD ERROR: gate/effective policy: {e}", file=sys.stderr)
        return 1
    print(
        f"  {len(gate_contract['policy_fields'])} policy field(s), "
        f"{len(gate_contract['capabilities'])} capability declaration(s), "
        f"{len(gate_fixtures)} synthetic fixture(s), "
        f"{len(effective_policy['projects'])} effective project policy(s), "
        f"selected at {effective_policy_selection['policy_revision'][:12]}"
    )

    # Phase 1: Validate project manifests (repo uniqueness, required fields, status).
    print("Validating project manifests...")
    try:
        active_projects = validate_project_manifests(SOURCE_PROJECTS)
    except BuildError as e:
        print(f"BUILD ERROR: {e}", file=sys.stderr)
        return 1
    print(f"  {len(active_projects)} active project(s)")

    # Phase 1b: Validate solutions catalog (#421).
    print("Validating solutions catalog...")
    try:
        solutions_count = validate_solutions(SOURCE_SOLUTIONS)
    except BuildError as e:
        print(f"BUILD ERROR: {e}", file=sys.stderr)
        return 1
    print(f"  {solutions_count} solution(s) validated")

    # Phase 2: Discover general skills and rules.
    print(f"Source: {SOURCE_SKILLS}")
    skills_src = find_skills(SOURCE_SKILLS)
    rules_src = find_rules(SOURCE_SKILLS)

    # Phase 3: Discover project skills and rules (active projects only).
    project_skills_src, skill_provenance = find_project_skills(SOURCE_PROJECTS, active_projects)
    project_rules_src, rule_provenance = find_project_rules(SOURCE_PROJECTS, active_projects)
    print(
        f"Discovered {len(skills_src)} leaf skills, {len(rules_src)} rules, "
        f"{len(project_skills_src)} project skills, {len(project_rules_src)} project rules"
    )

    # Phase 3b: Real-YAML frontmatter validation of every packaged skill and
    # rule header, before any layout is written or deployed (#1046).
    print("Validating packaged frontmatter...")
    try:
        validated = validate_packaged_frontmatter(packaged_frontmatter_sources(
            skills_src, rules_src, project_skills_src, project_rules_src,
        ))
    except BuildError as e:
        print(f"BUILD ERROR: {e}", file=sys.stderr)
        return 1
    print(f"  {validated} skill/rule header(s) validated")

    # Phase 4: Early collision check.
    overlap = set(skills_src) & set(project_skills_src)
    if overlap:
        print(f"BUILD ERROR: project skill slug collides with general skill: {sorted(overlap)}", file=sys.stderr)
        return 1
    overlap = set(rules_src) & set(project_rules_src)
    if overlap:
        print(f"BUILD ERROR: project rule slug collides with general rule: {sorted(overlap)}", file=sys.stderr)
        return 1

    if args.check:
        import tempfile
        DIST = Path(tempfile.mkdtemp(prefix="claude-configs-build-check-"))
        try:
            for layout in ("nested", "flat"):
                build_layout(
                    layout, skills_src, rules_src,
                    project_skills_src, project_rules_src,
                    skill_provenance, active_projects,
                )
                install_hook_runtime(DIST / layout, layout)
            warn_unknown()
            print("Build check complete.")
            return 0
        except BuildError as e:
            print(f"BUILD ERROR: {e}", file=sys.stderr)
            return 1
        finally:
            shutil.rmtree(DIST, ignore_errors=True)

    layouts = ("nested", "flat") if args.layout == "both" else (args.layout,)
    for layout in layouts:
        print(f"\nBuilding {layout}...")
        skill_out_paths = build_layout(
            layout, skills_src, rules_src,
            project_skills_src, project_rules_src,
            skill_provenance, active_projects,
        )
        write_build_info(layout, {**skills_src, **project_skills_src}, skill_out_paths, active_projects)
        print(f"  → dist/{layout}/")

    warn_unknown()

    print("\nBuilding rules bundle...")
    build_rules_bundle(rules_src, project_rules_src, rule_provenance)

    print("\nBuilding CA enforcement artifacts...")
    build_ca_enforcement()

    print("\nBuilding resolver runtime manifests and hook dependencies...")
    build_resolver_runtime_manifest()
    for layout in layouts:
        install_hook_runtime(DIST / layout, layout)

    print("\nBuilding consumer packages...")
    build_consumer_packages()

    print("\nWriting consumer package contracts...")
    for form in (*layouts, "claude-code", "craft-agent"):
        write_package_documentation(DIST / form, form)

    print("\nBuilding synthetic project compositions...")
    spec = importlib.util.spec_from_file_location("compose_project", REPO_ROOT / "bin/compose-project.py")
    composer = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(composer)
    composition_root = DIST / "composition-examples"
    if composition_root.exists():
        shutil.rmtree(composition_root)
    for project in ("strict-release", "synthetic-trunk"):
        composer.package(
            REPO_ROOT / "examples/composition", composition_root / project,
            "github.example.invalid/synthetic-org/" + project,
        )

    print("\nScoring skill quality...")
    all_skill_slugs = set(skills_src) | set(project_skills_src)
    all_rule_slugs = set(rules_src) | set(project_rules_src)
    quality_scores = score_skill_quality(skills_src, all_skill_slugs, all_rule_slugs, SOURCE_SKILLS)
    low_count = report_skill_quality(quality_scores)
    if low_count:
        print(f"  WARNING: {low_count} skill(s) scored D or F")

    print(f"\nDone. Output: {DIST}/")

    if args.deploy:
        print("\nDeploying to Craft Agent workspace...")
        if "flat" not in layouts:
            print("  Building flat layout for deploy...")
            build_layout(
                "flat", skills_src, rules_src,
                project_skills_src, project_rules_src,
                skill_provenance, active_projects,
            )
        # Close the build-time race: main may have advanced after the initial
        # source check but before workspace mutation.
        try:
            validate_deploy_source(REPO_ROOT)
            _validate_deploy_target(REPO_ROOT, args.craft_workspace)
        except BuildError as e:
            print(f"BUILD ERROR: {e}", file=sys.stderr)
            return 1
        craft_workspace = args.craft_workspace.expanduser()
        deploy_to_workspace(craft_workspace)
        try:
            validate_deploy_source(REPO_ROOT)
        except BuildError as e:
            # The copy may have completed, but it is not accepted as a valid
            # deployment if main moved during mutation. Remove the authority
            # stamp so drift/pre-push checks fail closed until main is reinstalled.
            (craft_workspace / "deploy-stamp.json").unlink(missing_ok=True)
            print(f"BUILD ERROR: main changed during deployment; deploy stamp invalidated: {e}", file=sys.stderr)
            return 1

    return 0


@dataclass
class SkillScore:
    slug: str
    structure: float = 0.0
    cross_refs: float = 0.0
    provenance: float = 0.0
    completeness: float = 0.0

    @property
    def total(self) -> float:
        return (self.structure + self.cross_refs + self.provenance + self.completeness) / 4

    @property
    def grade(self) -> str:
        t = self.total
        if t >= 90:
            return "A"
        if t >= 80:
            return "B"
        if t >= 70:
            return "C"
        if t >= 60:
            return "D"
        return "F"


def score_skill_quality(
    skills_src: dict[str, Path],
    known_skills: set[str],
    known_rules: set[str],
    source: Path,
) -> list[SkillScore]:
    """Score each skill on structure, cross-references, provenance, completeness."""
    scores: list[SkillScore] = []
    for slug, rel in sorted(skills_src.items()):
        skill_path = source / rel / "SKILL.md"
        if not skill_path.exists():
            continue
        text = skill_path.read_text(encoding="utf-8", errors="replace")
        lines = text.splitlines()
        sc = SkillScore(slug=slug)

        # Structure (25%): frontmatter, sections, line count
        has_frontmatter = text.startswith("---")
        fm_fields = 0
        if has_frontmatter:
            fm_end = text.find("---", 3)
            if fm_end > 0:
                fm_block = text[3:fm_end]
                for key in ("name:", "description:"):
                    if key in fm_block:
                        fm_fields += 1
        section_count = sum(1 for ln in lines if ln.startswith("## "))
        line_count = len(lines)
        structure = 0.0
        if has_frontmatter:
            structure += 30
        structure += min(fm_fields * 15, 30)
        structure += min(section_count * 5, 20)
        if 20 <= line_count <= 500:
            structure += 20
        elif line_count > 500:
            structure += 10
        sc.structure = min(structure, 100)

        # Cross-references (25%): [skill:X] and [rule:X] tokens resolve
        skill_refs = SKILL_TOKEN.findall(text)
        rule_refs = RULE_TOKEN.findall(text)
        total_refs = len(skill_refs) + len(rule_refs)
        if total_refs == 0:
            sc.cross_refs = 50
        else:
            resolved = sum(1 for s in skill_refs if s in known_skills)
            resolved += sum(1 for r in rule_refs if r in known_rules)
            sc.cross_refs = (resolved / total_refs) * 100

        # Provenance (25%): citations of incidents, sessions, PRs, issues
        provenance_patterns = [
            r"#\d{2,}",
            r"PR\s*#\d+",
            r"session\s+\d{6}",
            r"incident",
            r"Ref:",
        ]
        prov_hits = sum(
            1 for pat in provenance_patterns
            if re.search(pat, text, re.IGNORECASE)
        )
        sc.provenance = min(prov_hits * 20, 100)

        # Completeness (25%): enforcement, override, cross-references section
        completeness_markers = [
            "## Override",
            "## Cross-reference",
            "Enforcement:",
            "Enforced-by:",
            "## Attribution",
        ]
        comp_hits = sum(1 for m in completeness_markers if m in text)
        sc.completeness = min(comp_hits * 20, 100)

        scores.append(sc)
    return scores


def report_skill_quality(scores: list[SkillScore]) -> int:
    """Print quality report and return count of D/F grades."""
    if not scores:
        return 0
    low_grades = [s for s in scores if s.grade in ("D", "F")]
    if low_grades:
        print("\n--- Skill quality warnings ---")
        for s in sorted(low_grades, key=lambda x: x.total):
            print(
                f"  {s.slug}: {s.grade} ({s.total:.0f}%) "
                f"[struct={s.structure:.0f} xref={s.cross_refs:.0f} "
                f"prov={s.provenance:.0f} comp={s.completeness:.0f}]"
            )
    graded = {}
    for s in scores:
        graded.setdefault(s.grade, []).append(s.slug)
    grade_summary = ", ".join(
        f"{g}: {len(slugs)}" for g, slugs in sorted(graded.items())
    )
    print(f"  Skill quality: {grade_summary}")
    return len(low_grades)


def warn_unknown() -> None:
    """Print a summary of unknown slugs (forward-looking references)."""
    if UNKNOWN_SKILLS or UNKNOWN_RULES:
        print("\n--- Forward-looking references (placeholders, not errors) ---")
        for path, slugs in sorted(UNKNOWN_SKILLS.items()):
            for slug in sorted(slugs):
                print(f"  {path}: [skill:{slug}]")
        for path, slugs in sorted(UNKNOWN_RULES.items()):
            for slug in sorted(slugs):
                print(f"  {path}: [rule:{slug}]")


if __name__ == "__main__":
    sys.exit(main())
