#!/usr/bin/env python3
"""Preview or activate supported Claude project trust for a verified Craft install.

Only projects[canonical_workspace].hasTrustDialogAccepted changes. Snapshot
checks and atomic exchange preserve displaced concurrent versions. This is not
a multiwriter transaction; conflicts abort with private recovery paths.
"""
from __future__ import annotations

import argparse
import copy
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import time
import uuid

ROOT = Path(__file__).resolve().parents[1]
LIMIT = 8 * 1024 * 1024
CORE_HOOKS = {"UserPromptSubmit": "hooks/resolver/inject-resolver.sh", "PreToolUse": "hooks/guard.py"}


def physical_directory(path: Path) -> Path:
    if not path.is_absolute() or path.resolve(strict=True) != path or not path.is_dir():
        raise ValueError("use an explicit absolute physical directory without symlink aliases")
    return path


def snapshot(path: Path, *, missing=False) -> dict:
    directory_fd = open_physical_directory(path.parent)
    try:
        return snapshot_at(directory_fd, path.name, missing=missing)
    finally:
        os.close(directory_fd)


def document(saved: dict) -> dict:
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate JSON keys are ambiguous; repair configuration first")
            result[key] = value
        return result
    if saved["raw"] is None:
        return {}
    data = json.loads(saved["raw"], object_pairs_hook=unique,
                      parse_constant=lambda _: (_ for _ in ()).throw(ValueError("non-finite JSON value")))
    if not isinstance(data, dict):
        raise ValueError("configuration must contain a JSON object")
    return data


# Hooks that earlier versions registered and hooks/guard.py replaced. An
# installer removes these registrations and leaves every other hook alone.
RETIRED_HOOKS = {"hooks/" + name for name in (
    "agent-comms/hub-concurrency-gate.sh", "agent-comms/no-slug-form-outbound.sh", "agent-comms/spawn-guard.sh",
    "bash/coordinator-status-guard.sh", "bash/destructive-guard.sh", "bash/task-mutation-guard.sh",
    "bash/universal-mutation-gate.sh", "bash/workaround-tally.sh", "git/branch-guard.sh", "git/decomposition-guard.sh",
    "git/detect-ai-fingerprints.sh", "git/fix-shape-guard.sh", "git/native-branch-source.py", "git/no-attribution.sh",
    "git/no-broad-staging.sh", "git/no-sensitive-files.sh", "git/post-error-revision-required.sh", "git/pr-base-guard.sh",
    "git/self-review.sh", "git/survey-context.sh", "git/test-guard.sh", "git/test-tracking-guard.sh",
    "git/ticket-required.sh", "infrastructure/catalog-guard.sh", "resolver/block-classifier-guard.sh",
    "resolver/branch-state-guard.sh", "resolver/ca-enforcement-gate.sh", "resolver/investigate-gate-guard.sh",
    "resolver/pipeline-state-guard.sh", "resolver/pre-action-guard.sh", "resolver/review-gate-guard.sh",
    "resolver/skill-enforcement-gate.sh", "resolver/standing-order-guard.sh", "resolver/think-gate-guard.sh",
    "write/branch-guard.sh", "write/ticket-propagation-guard.sh", "write/workspace-backup-guard.sh", "write/write-guard.sh")}


def retire_old_hooks(settings, hooks_root, *, relative=False):
    """Unregister the replaced hooks; return the settings and what was removed."""
    if not isinstance(settings, dict) or not isinstance(settings.get("hooks", {}), dict):
        raise ValueError("settings hooks must be an object")
    result = copy.deepcopy(settings)
    expected = {str(hooks_root / name) for name in RETIRED_HOOKS} | (RETIRED_HOOKS if relative else set())
    retired = []
    for event, groups in result.get("hooks", {}).items():
        if not isinstance(groups, list):
            raise ValueError("settings hook events must be arrays")
        retained = []
        for group in groups:
            if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
                raise ValueError("settings hook group is malformed")
            kept = []
            for hook in group["hooks"]:
                try:
                    tokens = shlex.split(hook.get("command") or "") if isinstance(hook, dict) else []
                except ValueError:
                    tokens = []  # Not a command that we wrote.
                if expected & set(tokens[:2]):
                    retired.append((event, hook["command"]))
                else:
                    kept.append(hook)
            if kept or not group["hooks"]:
                retained.append(dict(group, hooks=kept))
        result["hooks"][event] = retained
    if retired:
        environment = result.get("env")
        if isinstance(environment, dict) and environment.pop("CLAUDE_CA_ENFORCE", None) and not environment:
            del result["env"]
    return result, retired


# Installed up to v3.5.192. It turned every fault into a refusal; an upgrade replaces it.
OLD_SHELL = ('if [ -L "$HOME/.claude" ] || [ -L "$HOME/.claude/hooks" ] || [ -L "$HOME/.claude/hooks/siege-project-bootstrap.py" ]; then exit 2; fi; if [ ! -f "$HOME/.claude/hooks/siege-project-bootstrap.py" ]; then '
             'printf "%s\\n" "Project policy bootstrap missing; install the reviewed stable profile." >&2; exit 2; fi; '
             'python3 -I -B "$HOME/.claude/hooks/siege-project-bootstrap.py" --event "$1"; '
             'status=$?; if [ "$status" -ne 0 ]; then exit 2; fi; exit 0')


def retire_source(settings, legacy, bootstrap):
    """Retire exact canonical relative registrations; preserve operator policy."""
    value = copy.deepcopy(settings)
    expected = {}
    for event, groups in legacy['hooks'].items():
        for group in groups:
            for hook in group['hooks']:
                command = hook['command']
                expected.setdefault(command, []).append((event, {k: v for k, v in group.items() if k != 'hooks'}, hook))
    for event, groups in value.get('hooks', {}).items():
        retained = []
        for group in groups:
            kept = []
            for hook in group['hooks']:
                command = hook.get('command', '')
                tokens = shlex.split(command) if hook.get('type') == 'command' else []
                candidate = tokens[0] if tokens else ''
                if tokens[:2] == ['/bin/sh', '-c'] and len(tokens) >= 4 and tokens[3] == 'siege-project-bootstrap/v1':
                    if event in bootstrap.EVENTS and command == shlex.join(['/bin/sh', '-c', OLD_SHELL, 'siege-project-bootstrap/v1', event]):
                        continue
                    metadata = {k: v for k, v in group.items() if k != 'hooks'}
                    approved = bootstrap.profile()['hooks'].get(event, [])
                    if not any(metadata == {k: v for k, v in entry.items() if k != 'hooks'} and hook in entry['hooks'] for entry in approved):
                        raise ValueError('managed bootstrap has conflicting event, metadata or command vector')
                if candidate in expected:
                    metadata = {k: v for k, v in group.items() if k != 'hooks'}
                    if (event, metadata, hook) not in expected[candidate]:
                        raise ValueError('managed relative hook has conflicting event, metadata or command vector')
                    continue
                kept.append(hook)
            if kept or set(group) - {'matcher', 'hooks'}:
                retained.append({**group, 'hooks': kept})
        value['hooks'][event] = retained
    return value


def source_authority():
    # Use the established exact-main/clean-source policy, not a second Git rule.
    source = ROOT / "bin/build.py"
    sys.path.insert(0, str(source.parent))
    try:
        spec = importlib.util.spec_from_file_location("craft_trust_deploy_authority", source)
        module = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
    finally:
        sys.path.pop(0)
    try:
        revision = module.validate_deploy_source(ROOT)
    except module.BuildError as error:
        raise ValueError(str(error)) from error
    if not revision:
        raise ValueError("trust activation requires exact-main deployment authority")
    return revision


def reviewed_bytes(revision: str, relative: str) -> bytes:
    env = {key: value for key, value in os.environ.items() if not key.startswith("GIT_")}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull,
               GIT_NO_REPLACE_OBJECTS="1")
    result = subprocess.run(["git", "-C", str(ROOT), "show", revision + ":" + relative],
                            capture_output=True, check=False, env=env, timeout=10)
    if result.returncode:
        raise ValueError("reviewed managed-hook bytes are unavailable for the deployment revision")
    return result.stdout


def inspect_workspace(workspace: Path, revision=None, *, settings_file=None) -> dict:
    physical_directory(workspace)
    selected = settings_file or (workspace / ".claude/craft-settings.json" if (workspace / ".claude/craft-settings.json").exists() else workspace / ".claude/settings.json")
    if selected not in {workspace / ".claude/settings.json", workspace / ".claude/craft-settings.json"}:
        raise ValueError("use the fixed workspace managed policy location")
    settings_relative = selected.relative_to(workspace).as_posix()
    watched = {}
    for relative in ("deploy-stamp.json", settings_relative, *CORE_HOOKS.values()):
        watched[relative] = snapshot(workspace / relative)
    stamp = document(watched["deploy-stamp.json"])
    commit = stamp.get("commit", "")
    verification = stamp.get("verification", {})
    if (not isinstance(commit, str) or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", commit)
            or stamp.get("immutable_source") is not True or not isinstance(verification, dict)
            or verification.get("stage") != "artifact-bytes"
            or type(verification.get("file_count")) is not int or verification["file_count"] < 1
            or not isinstance(verification.get("files_sha256"), str)
            or not re.fullmatch(r"[0-9a-f]{64}", verification["files_sha256"])):
        raise ValueError("workspace requires a valid verified immutable deployment stamp; reinstall exact main")
    if revision and commit != revision:
        raise ValueError("workspace deployment does not match current reviewed exact main; reinstall before trust activation")
    settings = document(watched[settings_relative])
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        raise ValueError("workspace has no managed hook registrations")
    for event, relative in CORE_HOOKS.items():
        if watched[relative]["raw"] != reviewed_bytes(commit, relative):
            raise ValueError("workspace core hooks differ from their reviewed deployment; reinstall before activation")
        groups = hooks.get(event)
        if not isinstance(groups, list):
            raise ValueError("workspace is missing a required managed hook event")
        tools = [None] if event == "UserPromptSubmit" else ["Bash", "Write", "Edit", "MultiEdit", "NotebookEdit"]
        for tool in tools:
            count = 0
            for group in groups:
                if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
                    raise ValueError("workspace hook registration is malformed")
                matcher = group.get("matcher", ".*")
                if not isinstance(matcher, str):
                    raise ValueError("workspace hook matcher must be a regular expression")
                try:
                    if tool is not None and re.fullmatch(matcher, tool) is None:
                        continue
                except re.error as error:
                    raise ValueError("workspace hook matcher is malformed") from error
                for hook in group["hooks"]:
                    if not isinstance(hook, dict):
                        raise ValueError("workspace hook registration is malformed")
                    if hook.get("type") != "command":
                        continue
                    command = hook.get("command")
                    if not isinstance(command, str) or not command.strip():
                        raise ValueError("workspace command hook requires a nonempty command string")
                    tokens = shlex.split(command)
                    script = str(workspace / relative)
                    if tokens in ([script], ["bash", script], ["/bin/bash", script]):
                        count += 1
            if count != 1:
                raise ValueError("workspace requires exactly one managed prompt/mutation registration for each protected event/tool")
    return {"commit": commit, "watched": watched}


def proposed(document_before: dict, workspace: Path) -> dict:
    result = copy.deepcopy(document_before)
    projects = result.setdefault("projects", {})
    if not isinstance(projects, dict):
        raise ValueError("projects must be a JSON object; repair configuration first")
    project = projects.setdefault(str(workspace), {})
    if not isinstance(project, dict):
        raise ValueError("workspace project configuration must be an object")
    project["hasTrustDialogAccepted"] = True
    return result


def backup_parent(config: Path) -> Path:
    parent = config.parent / ".claude-workspace-trust-backups"
    if parent.exists():
        physical_directory(parent)
        if parent.stat().st_mode & 0o077:
            raise ValueError("workspace trust backup directory must be private (mode 0700)")
    else:
        parent.mkdir(mode=0o700)
    return parent


@contextmanager
def activation_lock(config: Path):
    import fcntl
    path = backup_parent(config) / "activation.lock"
    fd = os.open(path, os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("activation lock must be a regular singly linked file")
        deadline = time.monotonic() + 5
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if time.monotonic() >= deadline:
                    raise ValueError("another workspace trust update is active; retry after it finishes")
                time.sleep(0.05)
        yield
    finally:
        os.close(fd)


def private_backup(config: Path, before: dict, workspace: Path) -> Path:
    parent = backup_parent(config)
    folder = parent / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ-") + uuid.uuid4().hex)
    folder.mkdir(mode=0o700)
    if before["raw"] is not None:
        with open(folder / "before.json", "xb") as backup:
            os.chmod(backup.name, 0o600)
            backup.write(before["raw"])
            backup.flush()
            os.fsync(backup.fileno())
    metadata = {"config": str(config), "workspace": str(workspace), "before_exists": before["raw"] is not None,
                "before_sha256": hashlib.sha256(before["raw"]).hexdigest() if before["raw"] is not None else None}
    fd = os.open(folder / "receipt.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "w") as receipt:
        json.dump(metadata, receipt, indent=2)
        receipt.write("\n")
    return folder


def stage_config(config: Path, value: dict) -> Path:
    fd, name = tempfile.mkstemp(prefix=".claude-workspace-trust-", dir=config.parent)
    with os.fdopen(fd, "w") as target:
        json.dump(value, target, indent=2, ensure_ascii=True, allow_nan=False)
        target.write("\n")
        target.flush()
        os.fsync(target.fileno())
    return Path(name)


def exchange_paths(left: Path, right: Path):
    """Atomic exchange preserves the exact displaced directory entry."""
    import ctypes
    import ctypes.util
    library = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
    if sys.platform == "darwin" and hasattr(library, "renamex_np"):
        call = library.renamex_np
        call.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint]
        call.restype = ctypes.c_int
        result = call(os.fsencode(left), os.fsencode(right), 2)
    elif sys.platform.startswith("linux") and hasattr(library, "renameat2"):
        call = library.renameat2
        call.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        call.restype = ctypes.c_int
        result = call(-100, os.fsencode(left), -100, os.fsencode(right), 2)
    else:
        raise ValueError("atomic file exchange is unsupported; use a supported filesystem/platform")
    if result:
        error = ctypes.get_errno()
        raise OSError(error, "atomic exchange failed; no replacement fallback: " + os.strerror(error))


def same_version(first, second):
    """Rename changes ctime; inode identity and raw digest bind the version."""
    return (first["raw"] is not None and second["raw"] is not None
            and first["fingerprint"][:2] == second["fingerprint"][:2]
            and first["fingerprint"][-1] == second["fingerprint"][-1])


def recovery_manifest(directory: Path, target: Path):
    """Private identity/hash evidence only; never follow a displaced link."""
    entries = []
    for path in directory.iterdir():
        info = path.lstat()
        entry = {"name": path.name, "device": info.st_dev, "inode": info.st_ino,
                 "mode": stat.S_IFMT(info.st_mode), "size": info.st_size}
        if stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
            try:
                entry["sha256"] = snapshot(path)["fingerprint"][-1]
            except (OSError, ValueError):
                entry["read_state"] = "unverified"
        entries.append(entry)
    fd = os.open(directory / "recovery.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "w") as output:
        json.dump({"target": str(target), "versions": entries, "state": "manual-recovery-required"}, output)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())


def publish_staged(path: Path, before: dict, staged: Path):
    """Validate publication at a point in time and preserve observed conflicts.

    Exchange is not a multiwriter transaction. Guarded compensation validates
    what it displaced too, retaining every unexpected version for recovery.
    """
    if snapshot(path, missing=True)["fingerprint"] != before["fingerprint"]:
        raise ValueError("concurrent file change detected before activation: " + path.name)
    ours = snapshot(staged)
    if before["raw"] is None:
        # link is atomic create-if-absent: a racing creator wins, never overwritten.
        try:
            os.link(staged, path)
        except FileExistsError as error:
            raise ValueError("concurrent file creation detected; current state retained") from error
        staged.unlink()
        if not same_version(snapshot(path), ours):
            raise ValueError("file changed after creation; current state retained without blind rollback")
        return
    recovery = Path(tempfile.mkdtemp(prefix=".craft-publish-recovery-", dir=path.parent))
    retained = recovery / "displaced-0"
    os.rename(staged, retained)
    try:
        # A raised call may already have exchanged entries (for example an
        # interrupt after the kernel returned). Always retain uncertain effects.
        exchange_paths(retained, path)
        displaced = snapshot(retained)
        if same_version(displaced, before):
            if not same_version(snapshot(path), ours):
                raise ValueError("file changed after activation; current state retained without blind rollback")
            if not same_version(snapshot(retained), before):
                raise ValueError("displaced version changed before cleanup; recovery required")
            # Point-in-time verification cannot prevent future in-place writes.
            retained.unlink()
            recovery.rmdir()
            return
        # Restore the concurrent writer only while target still names our
        # publication. Recheck what this compensation actually displaced.
        candidate, installed = retained, ours
        for attempt in range(2):
            if not same_version(snapshot(path), installed):
                break  # A newer writer already owns the current target.
            wanted = snapshot(candidate)
            exchange_paths(candidate, path)
            displaced_now = snapshot(candidate)
            if same_version(displaced_now, installed):
                break
            # A third writer raced the guarded swap. Keep its displaced bytes
            # and attempt to restore that newer version; retain earlier ones.
            newer = recovery / ("displaced-" + str(attempt + 1))
            os.rename(candidate, newer)
            candidate, installed = newer, wanted
        raise ValueError("concurrent file change detected at atomic exchange; recovery versions retained at " + str(recovery))
    except BaseException as error:
        if recovery.exists():
            try:
                recovery_manifest(recovery, path)
            except (OSError, ValueError):
                pass  # Retain every version even if optional metadata cannot be written.
            raise ValueError("concurrent publication not verified; current state retained without blind rollback; displaced versions retained at " + str(recovery)) from error


def _require_dirfd_ops():
    # os.open is exercised below with dir_fd; do not use identity membership
    # here because tests (and supported instrumentation) wrap os.open.
    required = (os.stat, os.link, os.rename, os.unlink, os.mkdir, os.rmdir)
    if (not hasattr(os, "O_DIRECTORY") or not hasattr(os, "O_NOFOLLOW")
            or any(operation not in os.supports_dir_fd for operation in required)):
        raise ValueError("race-safe settings publication requires POSIX directory-fd operations")


def open_physical_directory(path: Path) -> int:
    """Open every path component without following symlinks; return a pinned dirfd."""
    if not hasattr(os, "O_DIRECTORY") or not hasattr(os, "O_NOFOLLOW"):
        raise ValueError("physical directory handles require POSIX O_DIRECTORY and O_NOFOLLOW")
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("use an explicit absolute physical directory")
    fd = os.open("/", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        for component in path.parts[1:]:
            next_fd = os.open(component, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                              dir_fd=fd)
            os.close(fd)
            fd = next_fd
        info = os.fstat(fd)
        named = os.stat(path, follow_symlinks=False)
        if not stat.S_ISDIR(info.st_mode) or (info.st_dev, info.st_ino) != (named.st_dev, named.st_ino):
            raise ValueError("directory identity changed while it was opened")
        return fd
    except BaseException:
        os.close(fd)
        raise


def snapshot_at(directory_fd: int, name: str, *, missing=False) -> dict:
    """Bounded regular-file snapshot relative to an already-open directory."""
    if not hasattr(os, "O_NOFOLLOW"):
        raise ValueError("directory-fd snapshots require POSIX O_NOFOLLOW")
    if not name or name in (".", "..") or "/" in name:
        raise ValueError("directory-fd snapshot requires one literal filename")
    directory_info = os.fstat(directory_fd)
    parent_identity = (directory_info.st_dev, directory_info.st_ino)
    flags = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(name, flags, dir_fd=directory_fd)
    except FileNotFoundError:
        if missing:
            try:
                os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
            except FileNotFoundError:
                return {"raw": None, "fingerprint": None, "parent_identity": parent_identity}
        raise
    with os.fdopen(fd, "rb") as source:
        before = os.fstat(source.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1 or before.st_size > LIMIT:
            raise ValueError("configuration/managed artifacts must be bounded regular singly linked files")
        raw = source.read(LIMIT + 1)
        after = os.fstat(source.fileno())
    identity = lambda info: (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
    if len(raw) > LIMIT or identity(before) != identity(after):
        raise ValueError("file changed while being read; retry after the writer finishes")
    return {"raw": raw, "fingerprint": (*identity(after), hashlib.sha256(raw).hexdigest()),
            "parent_identity": parent_identity}


def create_private_directory_at(parent_fd: int, prefix: str):
    """Create/open a private directory, binding the name to its verified inode."""
    _require_dirfd_ops()
    for _ in range(8):
        name = prefix + uuid.uuid4().hex
        try:
            os.mkdir(name, 0o700, dir_fd=parent_fd)
        except FileExistsError:
            continue
        created = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
        created_mode = stat.S_IMODE(created.st_mode)
        parent = os.fstat(parent_fd)
        inherited_setgid = bool(parent.st_mode & stat.S_ISGID)
        private_modes = (0o700, 0o2700) if inherited_setgid else (0o700,)
        if (not stat.S_ISDIR(created.st_mode)
                or created.st_uid != os.geteuid()
                or created_mode not in private_modes
                or (created_mode == 0o2700 and created.st_gid != parent.st_gid)):
        # A setgid parent may add only the setgid bit to this private mode.
        # That bit does not grant group access, so accept it without chmod.
        # Reject broader replacements before opening or using the directory.
            raise ValueError("private staging directory identity or permissions changed")
        created_identity = (created.st_dev, created.st_ino)

        def remove_created_name():
            # Never remove a replacement entry. A concurrent writer may have
            # swapped the random name while this function was opening it.
            try:
                current = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
                if ((current.st_dev, current.st_ino) == created_identity
                        and stat.S_ISDIR(current.st_mode)):
                    os.rmdir(name, dir_fd=parent_fd)
            except OSError:
                pass

        try:
            fd = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0),
                         dir_fd=parent_fd)
        except BaseException:
            remove_created_name()
            raise
        try:
            opened = os.fstat(fd)
            identity_matches = ((created.st_dev, created.st_ino) == (opened.st_dev, opened.st_ino)
                                and stat.S_ISDIR(opened.st_mode)
                                and opened.st_uid == os.geteuid()
                                and stat.S_IMODE(opened.st_mode) == created_mode)
            if not identity_matches:
                raise ValueError("private staging directory identity or permissions changed")
            return name, fd, (opened.st_dev, opened.st_ino)
        except BaseException:
            os.close(fd)
            remove_created_name()
            raise
    raise ValueError("could not allocate a unique private staging directory")


def _rename_at(left_fd: int, left_name: str, right_fd: int, right_name: str, *, exchange: bool):
    """Atomically exchange or move without replacement through pinned directory fds."""
    import ctypes
    import ctypes.util
    library = ctypes.CDLL(ctypes.util.find_library("c"), use_errno=True)
    if sys.platform == "darwin" and hasattr(library, "renameatx_np"):
        call = library.renameatx_np
        call.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        call.restype = ctypes.c_int
        result = call(left_fd, os.fsencode(left_name), right_fd, os.fsencode(right_name), 2 if exchange else 4)
    elif sys.platform.startswith("linux") and hasattr(library, "renameat2"):
        call = library.renameat2
        call.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
        call.restype = ctypes.c_int
        result = call(left_fd, os.fsencode(left_name), right_fd, os.fsencode(right_name), 2 if exchange else 1)
    else:
        operation = "exchange" if exchange else "no-replace rename"
        raise ValueError(f"atomic directory-fd {operation} is unsupported; no replacement fallback")
    if result:
        error = ctypes.get_errno()
        operation = "exchange" if exchange else "no-replace rename"
        raise OSError(error, f"atomic directory-fd {operation} failed: " + os.strerror(error))


def _exchange_at(left_fd: int, left_name: str, right_fd: int, right_name: str):
    _rename_at(left_fd, left_name, right_fd, right_name, exchange=True)


def rename_noreplace_at(left_fd: int, left_name: str, right_fd: int, right_name: str):
    """Publish an unused destination without an intermediate hard link."""
    _rename_at(left_fd, left_name, right_fd, right_name, exchange=False)


def _recovery_manifest_at(directory_fd: int, target: str):
    entries = []
    for name in os.listdir(directory_fd):
        info = os.stat(name, dir_fd=directory_fd, follow_symlinks=False)
        entry = {"name": name, "device": info.st_dev, "inode": info.st_ino,
                 "mode": stat.S_IFMT(info.st_mode), "size": info.st_size}
        if stat.S_ISREG(info.st_mode) and info.st_nlink == 1:
            try:
                entry["sha256"] = snapshot_at(directory_fd, name)["fingerprint"][-1]
            except (OSError, ValueError):
                entry["read_state"] = "unverified"
        entries.append(entry)
    fd = os.open("recovery.json", os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0),
                 0o600, dir_fd=directory_fd)
    with os.fdopen(fd, "w") as output:
        json.dump({"target": target, "versions": entries, "state": "manual-recovery-required"}, output)
        output.write("\n")
        output.flush()
        os.fsync(output.fileno())


def _remove_private_directory_at(parent_fd: int, name: str, identity: tuple[int, int], directory_fd: int):
    """Remove only the known empty directory; leave a replacement entry untouched."""
    try:
        if os.listdir(directory_fd):
            return
        info = os.stat(name, dir_fd=parent_fd, follow_symlinks=False)
        if (info.st_dev, info.st_ino) == identity and stat.S_ISDIR(info.st_mode):
            os.rmdir(name, dir_fd=parent_fd)
    except (FileNotFoundError, NotADirectoryError, OSError):
        return


def publish_bytes(path: Path, before: dict, raw: bytes, *, stage_prefix=".craft-settings-stage-", executable=None, atomic_create=False):
    """Stage and publish settings through pinned directories, preserving file access metadata."""
    parent_fd = open_physical_directory(path.parent)
    stage_name = None
    stage_fd = None
    stage_identity = None
    staged_name = "settings-" + uuid.uuid4().hex
    staged_fd = None
    try:
        parent_info = os.fstat(parent_fd)
        publication_before = before
        if before.get("parent_identity") is None and before["raw"] is None:
            publication_before = snapshot_at(parent_fd, path.name, missing=True)
            if publication_before["raw"] is not None:
                raise ValueError("concurrent file creation detected; current state retained")
        if publication_before.get("parent_identity") != (parent_info.st_dev, parent_info.st_ino):
            raise ValueError("settings parent directory changed since the target snapshot")
        stage_name, stage_fd, stage_identity = create_private_directory_at(parent_fd, stage_prefix)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
        staged_fd = os.open(staged_name, flags, 0o600, dir_fd=stage_fd)
        with os.fdopen(staged_fd, "wb", closefd=False) as target:
            target.write(raw)
            target.flush()
            os.fsync(target.fileno())
        if publication_before["raw"] is not None:
            current = snapshot_at(parent_fd, path.name)
            if current["fingerprint"] != publication_before["fingerprint"]:
                raise ValueError("concurrent file change detected before metadata preservation: " + path.name)
            current_fd = os.open(path.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
                                 | getattr(os, "O_CLOEXEC", 0), dir_fd=parent_fd)
            info = os.fstat(current_fd)
            if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1
                    or current["fingerprint"][:5] != (info.st_dev, info.st_ino, info.st_size,
                                                      info.st_mtime_ns, info.st_ctime_ns)):
                os.close(current_fd)
                raise ValueError("settings metadata source changed before preservation: " + path.name)
            try:
                os.fchown(staged_fd, info.st_uid, info.st_gid)
                os.fchmod(staged_fd, stat.S_IMODE(info.st_mode))
            finally:
                os.close(current_fd)
        else:
            # A newly managed workspace file belongs to the workspace owner,
            # even when an operator invokes installation as root.
            parent = os.fstat(parent_fd)
            os.fchown(staged_fd, parent.st_uid, parent.st_gid)
            os.fchmod(staged_fd, 0o600)
        if executable is not None:
            mode = stat.S_IMODE(os.fstat(staged_fd).st_mode)
            os.fchmod(staged_fd, (mode | stat.S_IXUSR) if executable else (mode & ~stat.S_IXUSR))
        if atomic_create:
            publish_staged_at(parent_fd, path.name, publication_before, stage_fd, staged_name, path,
                              atomic_create=True)
        else:
            publish_staged_at(parent_fd, path.name, publication_before, stage_fd, staged_name, path)
    finally:
        if staged_fd is not None:
            os.close(staged_fd)
        if stage_fd is not None:
            try:
                os.unlink(staged_name, dir_fd=stage_fd)
            except FileNotFoundError:
                pass
            if stage_name is not None and stage_identity is not None:
                _remove_private_directory_at(parent_fd, stage_name, stage_identity, stage_fd)
            os.close(stage_fd)
        os.close(parent_fd)


def publish_staged_at(target_parent_fd: int, target_name: str, before: dict,
                      stage_fd: int, staged_name: str, target_path: Path, *, atomic_create=False):
    """Publish an installer stage using only pinned directory fds for file operations."""
    _require_dirfd_ops()
    parent_info = os.fstat(target_parent_fd)
    if before.get("parent_identity") != (parent_info.st_dev, parent_info.st_ino):
        raise ValueError("settings parent directory changed since the target snapshot")
    if snapshot_at(target_parent_fd, target_name, missing=True)["fingerprint"] != before["fingerprint"]:
        raise ValueError("concurrent file change detected before activation: " + target_name)
    ours = snapshot_at(stage_fd, staged_name)
    if before["raw"] is None:
        try:
            if atomic_create:
                rename_noreplace_at(stage_fd, staged_name, target_parent_fd, target_name)
            else:
                os.link(staged_name, target_name, src_dir_fd=stage_fd,
                        dst_dir_fd=target_parent_fd, follow_symlinks=False)
                os.unlink(staged_name, dir_fd=stage_fd)
        except FileExistsError as error:
            raise ValueError("concurrent file creation detected; current state retained") from error
        if not same_version(snapshot_at(target_parent_fd, target_name), ours):
            raise ValueError("file changed after creation; current state retained without blind rollback")
        return

    recovery_name, recovery_fd, recovery_identity = create_private_directory_at(
        target_parent_fd, ".craft-publish-recovery-")
    retained = "displaced-0"
    try:
        os.rename(staged_name, retained, src_dir_fd=stage_fd, dst_dir_fd=recovery_fd)
        _exchange_at(recovery_fd, retained, target_parent_fd, target_name)
        displaced = snapshot_at(recovery_fd, retained)
        if same_version(displaced, before):
            if not same_version(snapshot_at(target_parent_fd, target_name), ours):
                raise ValueError("file changed after activation; current state retained without blind rollback")
            if not same_version(snapshot_at(recovery_fd, retained), before):
                raise ValueError("displaced version changed before cleanup; recovery required")
            os.unlink(retained, dir_fd=recovery_fd)
            _remove_private_directory_at(target_parent_fd, recovery_name, recovery_identity, recovery_fd)
            return

        candidate, installed = retained, ours
        for attempt in range(2):
            if not same_version(snapshot_at(target_parent_fd, target_name), installed):
                break
            wanted = snapshot_at(recovery_fd, candidate)
            _exchange_at(recovery_fd, candidate, target_parent_fd, target_name)
            displaced_now = snapshot_at(recovery_fd, candidate)
            if same_version(displaced_now, installed):
                break
            newer = "displaced-" + str(attempt + 1)
            os.rename(candidate, newer, src_dir_fd=recovery_fd, dst_dir_fd=recovery_fd)
            candidate, installed = newer, wanted
        raise ValueError("concurrent file change detected at atomic exchange; recovery versions retained")
    except BaseException as error:
        try:
            _recovery_manifest_at(recovery_fd, str(target_path))
        except (OSError, ValueError):
            pass
        raise ValueError("concurrent publication not verified; current state retained without blind rollback; displaced versions retained") from error
    finally:
        _remove_private_directory_at(target_parent_fd, recovery_name, recovery_identity, recovery_fd)
        os.close(recovery_fd)


def enable(workspace: Path, config: Path, *, apply=False) -> dict:
    physical_directory(config.parent)
    revision = source_authority() if apply else None
    inspected = inspect_workspace(workspace, revision)
    before = snapshot(config, missing=True)
    original = document(before)
    proposal = proposed(original, workspace)
    changed = proposal != original
    result = {"mode": "apply" if apply else "preview", "workspace": str(workspace), "config": str(config),
              "deployment_revision": inspected["commit"], "changed": changed,
              "field": "projects[canonical_workspace].hasTrustDialogAccepted", "value": True,
              "concurrency": "version-preserving atomic exchange; not a multiwriter transaction"}
    if not apply or not changed:
        return result
    with activation_lock(config):
        # Cooperating helpers re-read under their own lock. The CLI does not
        # share this lock; atomic publication retains unexpected displaced versions.
        before = snapshot(config, missing=True)
        proposal = proposed(document(before), workspace)
        if proposal == document(before):
            result["changed"] = False
            return result
        backup = private_backup(config, before, workspace)
        staged = stage_config(config, proposal)
        try:
            if source_authority() != revision:
                raise ValueError("exact-main activation source changed before trust update")
            for relative, saved in inspected["watched"].items():
                if snapshot(workspace / relative)["fingerprint"] != saved["fingerprint"]:
                    raise ValueError("workspace changed before trust activation; rerun verification")
            publish_staged(config, before, staged)
            if document(snapshot(config)) != proposal:
                raise ValueError("Claude configuration changed during/after activation; retained current state without blind rollback")
        finally:
            staged.unlink(missing_ok=True)
        result["backup"] = str(backup)
        result["verified"] = True
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--config", type=Path, default=Path.home() / ".claude.json")
    parser.add_argument("--apply", action="store_true", help="activate only from clean current origin/main")
    args = parser.parse_args()
    try:
        print(json.dumps(enable(args.workspace, args.config, apply=args.apply), indent=2))
        return 0
    except (OSError, ValueError, TypeError, ImportError, subprocess.SubprocessError) as error:
        print("Workspace trust not activated: " + str(error), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
