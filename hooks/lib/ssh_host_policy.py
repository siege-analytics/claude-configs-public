"""Safe read/write helpers for the per-workspace SSH destination policy."""
from __future__ import annotations

import json
import fcntl
import os
import re
import secrets
import stat
from contextlib import contextmanager

_LIBRARY_DIR = os.path.dirname(os.path.realpath(__file__))
_WORKSPACE_ROOT = os.path.dirname(os.path.dirname(_LIBRARY_DIR))
ALLOWLIST = os.path.join(_WORKSPACE_ROOT, ".claude", "ssh-host-allowlist.json")
DEFAULT_ALLOWLIST = os.path.join(_LIBRARY_DIR, "ssh-host-allowlist.json")
HOST_LABEL = r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?"
HOST_RE = re.compile(HOST_LABEL + r"(?:\." + HOST_LABEL + r")*")
MAX_BYTES = 4096


def valid_host(value: str) -> bool:
    return isinstance(value, str) and len(value) <= 253 and bool(HOST_RE.fullmatch(value))


def parse_cli(args: list[str]) -> tuple[str, list[str]]:
    if not args or args[0] not in {"list", "add", "remove", "replace"}:
        raise ValueError("usage: ssh-hosts list | add HOST | remove HOST | replace [HOST ...]")
    operation, hosts = args[0], args[1:]
    if operation == "list" and hosts or operation in {"add", "remove"} and len(hosts) != 1:
        raise ValueError("usage: ssh-hosts list | add HOST | remove HOST | replace [HOST ...]")
    if any(not valid_host(host) for host in hosts):
        raise ValueError("hosts must be exact DNS names; wildcards, paths, and URI forms are not allowed")
    normalized = [host.lower() for host in hosts]
    if len(normalized) != len(set(normalized)):
        raise ValueError("a host may appear only once")
    return operation, normalized


def read_hosts(path: str = ALLOWLIST, *, missing_ok: bool = False) -> list[str]:
    directory = os.path.dirname(path)
    if os.path.realpath(directory) != directory:
        raise ValueError("SSH host policy directory is a symlink; refusing to read or change it")
    if os.path.islink(path):
        raise ValueError("SSH host policy is a symlink; refusing to read or change it")
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
    except FileNotFoundError:
        if path == ALLOWLIST:
            return read_hosts(DEFAULT_ALLOWLIST, missing_ok=missing_ok)
        if missing_ok:
            return []
        raise ValueError("SSH host policy is missing")
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_BYTES:
            raise ValueError("SSH host policy must be a singly linked regular file no larger than 4096 bytes")
        raw = os.read(fd, MAX_BYTES + 1)
    finally:
        os.close(fd)
    if len(raw) > MAX_BYTES:
        raise ValueError("SSH host policy exceeds 4096 bytes")
    try:
        pairs = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique_pairs)
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as error:
        raise ValueError("SSH host policy is not valid JSON") from error
    if not isinstance(pairs, dict) or set(pairs) != {"hosts"}:
        raise ValueError('SSH host policy must contain exactly {"hosts": [...]}')
    hosts = pairs["hosts"]
    if not isinstance(hosts, list) or any(not valid_host(host) for host in hosts):
        raise ValueError("SSH host policy contains an invalid host")
    normalized = [host.lower() for host in hosts]
    if len(normalized) != len(set(normalized)):
        raise ValueError("SSH host policy contains duplicate hosts")
    return normalized


def _unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


@contextmanager
def _policy_lock(path: str):
    lock_path = path + ".lock"
    directory = os.path.dirname(lock_path)
    if os.path.realpath(directory) != directory:
        raise ValueError("SSH host policy directory is a symlink")
    try:
        os.mkdir(directory, 0o700)
    except FileExistsError:
        pass
    if not os.path.isdir(directory) or os.path.realpath(directory) != directory:
        raise ValueError("SSH host policy directory is not a physical directory")
    if os.path.islink(lock_path):
        raise ValueError("SSH host policy lock is a symlink")
    fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_NONBLOCK
                 | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0), 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("SSH host policy lock must be a singly linked regular file")
        os.fchmod(fd, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield
    finally:
        os.close(fd)


def _write_hosts(hosts: list[str], path: str = ALLOWLIST) -> None:
    directory = os.path.dirname(path)
    if os.path.realpath(directory) != directory or not os.path.isdir(directory):
        raise ValueError("SSH host policy directory is not a physical directory")
    if os.path.islink(path):
        raise ValueError("SSH host policy is a symlink; refusing to replace it")
    try:
        current = os.stat(path, follow_symlinks=False)
    except FileNotFoundError:
        current = None
    if current is not None and (not stat.S_ISREG(current.st_mode) or current.st_nlink != 1):
        raise ValueError("SSH host policy must be a singly linked regular file")
    data = (json.dumps({"hosts": sorted(hosts)}, separators=(",", ":")) + "\n").encode()
    if len(data) > MAX_BYTES:
        raise ValueError("SSH host policy exceeds 4096 bytes")
    temporary = os.path.join(directory, ".ssh-host-policy-" + secrets.token_hex(12))
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0), 0o600)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        # Recheck the target immediately before replacement so a link or hard
        # link introduced after the first check is never followed or clobbered.
        if os.path.islink(path):
            raise ValueError("SSH host policy became a symlink; refusing to replace it")
        try:
            latest = os.stat(path, follow_symlinks=False)
        except FileNotFoundError:
            latest = None
        if latest is not None and (not stat.S_ISREG(latest.st_mode) or latest.st_nlink != 1):
            raise ValueError("SSH host policy changed to a non-regular or multiply linked file")
        os.replace(temporary, path)
        dir_fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            os.fsync(dir_fd)
        finally:
            os.close(dir_fd)
    finally:
        try:
            os.unlink(temporary)
        except FileNotFoundError:
            pass


def apply(operation: str, requested: list[str], path: str = ALLOWLIST) -> list[str]:
    with _policy_lock(path):
        current = set(read_hosts(path, missing_ok=operation in {"add", "replace"}))
        if operation == "add":
            current.update(requested)
        elif operation == "remove":
            current.difference_update(requested)
        elif operation == "replace":
            current = set(requested)
        else:
            raise ValueError("list is read-only")
        result = sorted(current)
        _write_hosts(result, path)
        return result
