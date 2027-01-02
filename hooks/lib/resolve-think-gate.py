#!/usr/bin/env python3
"""Resolve gate signal files — shared by all hooks.

Authoritative mutation signals live under sessions/<id>/tasks/<slug>/.
Legacy session-level signals remain readable as one task; workspace-root
singletons never authorize mutations. One diagnostic-only unknown-session
think read requires an exact canonical repo match. Artifact identities match
full ticket/task ids, never issue-number substrings.

Usage:
    # Find think-gate for a specific repo (default, backward compat)
    python3 resolve-think-gate.py --workspace /path/to/workspace --repo-root /path/to/repo

    # Find investigate-gate for a specific repo
    python3 resolve-think-gate.py --workspace /path --repo-root /path --gate-name investigate-gate

    # Resolve multiple gate types at once (returns name-to-path map)
    python3 resolve-think-gate.py --workspace /path --repo-root /path \
        --resolve-many investigate-gate,junior-senior-gate,artifacts-posted-gate,review-gate

    # List all active think-gates (resolver hooks)
    python3 resolve-think-gate.py --workspace /path/to/workspace --all

Output (JSON):
    Single gate:  {"path": "/path/to/<gate-name>-<slug>.json", "data": {...}}
    --all:        [{"path": "...", "data": {...}}, ...]
    --resolve-many: {"investigate-gate": "/path/or/null", ...}
    Not found:    null / []

Ref: #494 (repo-scoped think-gate), #578 (all gate types)
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
sys.dont_write_bytecode, sys.pycache_prefix = True, os.devnull  # Installed package bytes are checked (#1943).
import glob
import stat
import subprocess
from task_actions import (action, canonical, github_ticket_reference, gh_merge_refusal, unparseable_merge_refusal,
                          UNPARSEABLE_MERGE_REFUSAL, protected_action_hint, SSH_ALLOWLIST, SSH_DEFAULT_ALLOWLIST)
from session_anchor import correct_environ as _correct_session_environ

# A mis-tagged CRAFT_SESSION_DIR must not decide whose gates apply (#1099). Fix
# it in this process's environment before anything reads it; children inherit.
for _note in _correct_session_environ():
    print(f"[resolve-think-gate] {_note}", file=sys.stderr)
from typing import Optional


def repo_slug(repo_root: str) -> str:
    """Derive a filesystem-safe slug from a repo root path."""
    base = os.path.basename(repo_root.rstrip("/"))
    return re.sub(r"[^a-zA-Z0-9_-]", "_", base)


def _safe_session_id(value: str) -> str:
    # Identity must be preserved, never collapsed into a shared sanitized name.
    value = value.strip()
    if value.strip('_').upper() in {'SESSION_ID', 'SESSION_PATH', 'CRAFT_SESSION_ID', 'CRAFT_SESSION_DIR',
            'CRAFT_AGENT_SESSION_ID', 'CRAFT_AGENT_SESSION_DIR', 'CLAUDE_SESSION_ID',
            'CLAUDE_SESSION_DIR', 'CLAUDE_CODE_SESSION_ID', 'CLAUDE_SIGNAL_DIR',
            'CRAFT_SIGNAL_DIR', 'CRAFT_AGENT_SIGNAL_DIR'}:
        return ''
    return value if value not in {'.', '..'} and re.fullmatch(r'[a-zA-Z0-9_.-]+', value) else ''


def _craft_session_value(obj) -> str:
    """Craft transcript identity precedes SDK/native session UUID fields."""
    if not isinstance(obj, dict):
        return ""
    transcript = obj.get("transcript_path") or obj.get("transcriptPath")
    if isinstance(transcript, str):
        match = re.search(r"/sessions/([^/]+)/", transcript)
        if match:
            return match.group(1)
    for key in ("craftSessionId", "craft_session_id"):
        value = obj.get(key)
        if isinstance(value, str) and value.strip():
            return value
    for key in ("session", "conversation", "metadata"):
        value = _craft_session_value(obj.get(key))
        if value:
            return value
    return ""


def _find_session_value(obj) -> str:
    """Do not mistake a generic SDK UUID for a Craft directory identity."""
    craft = _craft_session_value(obj)
    if craft:
        return craft
    if isinstance(obj, dict):
        for key in ("sessionId", "session_id", "sessionID", "id"):
            value = obj.get(key)
            if isinstance(value, str) and value.strip() and not re.fullmatch(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}", value):
                return value
        for key in ("session", "conversation", "metadata"):
            value = _find_session_value(obj.get(key))
            if value:
                return value
    return ""


def host_binding_present() -> bool:
    # Invalid host identity is not an unbound native terminal invocation.
    if any(os.environ.get(name, '').strip() for name in (
        'CRAFT_SESSION_DIR', 'CRAFT_AGENT_SESSION_DIR', 'CLAUDE_SESSION_DIR',
        'CRAFT_SESSION_ID', 'CRAFT_AGENT_SESSION_ID', 'CLAUDE_SESSION_ID',
        'SESSION_ID', 'CLAUDE_CODE_SESSION_ID', 'CLAUDE_SIGNAL_DIR',
        'CRAFT_SIGNAL_DIR', 'CRAFT_AGENT_SIGNAL_DIR')):
        return True
    raw_payload = os.environ.get('CCP_HOOK_INPUT_JSON', '').strip()
    try:
        payload = json.loads(raw_payload or '{}')
    except (ValueError, TypeError):
        return True
    if raw_payload and not isinstance(payload, dict):
        return True
    def bound(obj):
        if not isinstance(obj, dict):
            return False
        if 'tool_input' in obj or obj.get('tool_name'):
            return True
        if any(obj.get(key) for key in ('craftSessionId', 'craft_session_id',
               'sessionId', 'session_id', 'sessionID', 'id', 'transcript_path', 'transcriptPath')):
            return True
        return any(bound(obj.get(key)) for key in ('session', 'conversation', 'metadata'))
    return bound(payload)


def _session_directory_id(names) -> str:
    for name in names:
        directory = os.environ.get(name, "").strip()
        if directory:
            value = os.path.basename(os.path.normpath(directory))
            if value not in {".", ".."}:
                return _safe_session_id(value)
    return ""


def session_id_from_env() -> str:
    """Craft directory > Craft id > Craft transcript > native explicit id."""
    if os.environ.get("CCP_CRAFT_ROUTER_SESSION_UNRESOLVED") == "1":
        return ""
    # An unexpanded host template is not a session identity or scratch root.
    # Never sanitize it into a shared id, even if another identity is present.
    for name in ('CRAFT_SESSION_DIR', 'CRAFT_AGENT_SESSION_DIR', 'CLAUDE_SESSION_DIR'):
        directory = os.environ.get(name, '').strip()
        if directory and (not os.path.isabs(directory) or not _safe_session_id(os.path.basename(os.path.normpath(directory))) or
                          re.search(r'\{\{|\}\}|\$\{|\$[A-Za-z_]|%[A-Za-z_][^%]*%', directory)):
            return ''
    directory_id = _session_directory_id(("CRAFT_SESSION_DIR", "CRAFT_AGENT_SESSION_DIR"))
    if directory_id:
        return directory_id
    for name in ("CRAFT_SESSION_ID", "CRAFT_AGENT_SESSION_ID"):
        value = os.environ.get(name, "").strip()
        if value:
            return _safe_session_id(value)
    try:
        payload = json.loads(os.environ.get("CCP_HOOK_INPUT_JSON", "{}"))
    except Exception:
        payload = {}
    craft = _craft_session_value(payload)
    if craft:
        return _safe_session_id(craft)
    directory_id = _session_directory_id(("CLAUDE_SESSION_DIR",))
    if directory_id:
        return directory_id
    for name in ("CLAUDE_SESSION_ID", "CLAUDE_CODE_SESSION_ID", "SESSION_ID"):
        value = os.environ.get(name, "").strip()
        if value:
            return _safe_session_id(value)
    value = _find_session_value(payload)
    return _safe_session_id(value) if value else ""


SESSION_UNRESOLVED = ("Session id unresolved; gates under sessions/<id>/ are not visible. "
                      "Repair the hook host's CRAFT_SESSION_DIR to the absolute actual session directory "
                      "(native: CLAUDE_SESSION_ID or CLAUDE_CODE_SESSION_ID). "
                      "Then Write <actual-session-directory>/tasks/<task-slug>/think-gate.json; never use a shared root. "
                      "An SDK UUID or ordinary Claude transcript path alone is not a Craft directory id.")


def session_unresolved_message() -> str:
    names = ('CRAFT_SESSION_DIR', 'CRAFT_AGENT_SESSION_DIR', 'CLAUDE_SESSION_DIR',
             'CRAFT_SESSION_ID', 'CRAFT_AGENT_SESSION_ID', 'CLAUDE_SESSION_ID',
             'CLAUDE_CODE_SESSION_ID', 'SESSION_ID')
    present = [name for name in names if os.environ.get(name, '').strip()]
    return SESSION_UNRESOLVED + (' Present bindings to check: ' + ', '.join(present) + '.' if present else ' No supported environment session binding was supplied.')


def session_dirs(workspace: str, session_id: str = "") -> "list[str]":
    """Candidate session-scoped signal directories, highest priority first."""
    dirs: list[str] = []
    # CRAFT_SESSION_DIR is the var Craft actually sets (#697). The
    # CRAFT_AGENT_ prefixed names never resolve at runtime; kept for
    # backward compat with any explicit exporter.
    for name in ("CLAUDE_SIGNAL_DIR", "CRAFT_SIGNAL_DIR", "CRAFT_AGENT_SIGNAL_DIR", "CRAFT_SESSION_DIR", "CRAFT_AGENT_SESSION_DIR", "CLAUDE_SESSION_DIR"):
        value = os.environ.get(name, "").strip()
        if value:
            dirs.append(value)
    sid = session_id or session_id_from_env()
    if sid:
        dirs.append(os.path.join(workspace, "sessions", sid))
        dirs.append(os.path.join(workspace, "session-signals", sid))
    # Deduplicate while preserving order.
    out: list[str] = []
    seen = set()
    for d in dirs:
        if d not in seen:
            out.append(d)
            seen.add(d)
    return out


_METADATA_GIT_REDIRECT_ENV = frozenset({
    "GIT_DIR", "GIT_COMMON_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE",
    "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES", "GIT_NAMESPACE",
    "GIT_CONFIG", "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT",
})


def _metadata_git_redirect(name: str) -> bool:
    return name in _METADATA_GIT_REDIRECT_ENV or name.startswith(("GIT_CONFIG_KEY_", "GIT_CONFIG_VALUE_"))


def _task_merge_git_redirect() -> bool:
    redirects = {key for key in os.environ if _metadata_git_redirect(key)}
    if not redirects:
        return False
    # Craft's authenticated GitHub integration supplies one fixed gh credential
    # helper. Keep it for the actual gh execution; the physical Git identity
    # reads below still discard every injected Git config entry.
    return not (redirects == {"GIT_CONFIG_COUNT", "GIT_CONFIG_KEY_0", "GIT_CONFIG_VALUE_0"}
                and os.environ.get("GIT_CONFIG_COUNT") == "1"
                and os.environ.get("GIT_CONFIG_KEY_0") == "credential.https://github.com.helper"
                and os.environ.get("GIT_CONFIG_VALUE_0") == "!gh auth git-credential")


def _metadata_git_environment() -> dict[str, str]:
    """Observe the granted physical repository, not a caller's Git target.

    Same location/config isolation as the canary's private-repository reads;
    ordinary Git action classification deliberately retains its ambient env.
    """
    environment = {key: value for key, value in os.environ.items() if not _metadata_git_redirect(key)}
    environment["GIT_NO_REPLACE_OBJECTS"] = "1"
    return environment


def _git_origin(path: str, *, git_environment: Optional[dict] = None) -> str:
    try:
        if git_environment is not None:
            # Keep global trust/auth settings, but only repository-owned origin
            # values supply authority. Explicit includes inherit local/worktree
            # ownership. Local values precede worktree values in Git's order.
            for scope in ("--local", "--worktree"):
                result = subprocess.run(
                    ["git", "-C", path, "config", scope, "--includes", "--null",
                     "--get-all", "remote.origin.url"],
                    text=True, capture_output=True, timeout=3, env=git_environment)
                if result.returncode == 1:  # No key: try worktree-only config.
                    continue
                if result.returncode != 0:
                    return ""
                # Git fetch/gh use the first URL, not --get's last value.
                first = result.stdout.split("\0", 1)[0]
                if not first or first != first.strip() or any(ord(c) < 32 or ord(c) == 127 for c in first):
                    return ""
                return first
            return ""
        return subprocess.check_output(
            ["git", "-C", path, "config", "--get", "remote.origin.url"],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=3, env=git_environment,
        ).strip()
    except Exception:
        return ""


def _nearest_directory(path: str) -> str:
    """The canonical nearest existing directory at or above path, or ''."""
    directory = canonical(path)
    while not os.path.isdir(directory):
        parent = os.path.dirname(directory)
        if parent == directory:
            return ""
        directory = parent
    return directory


def _toplevel(directory: str, *, git_environment: Optional[dict] = None) -> str:
    """The git toplevel for directory, or '' when the lookup fails. No failed
    lookup (any exit status, timeout, launch failure or signal) proves that a
    repository is absent, so only a non-empty result may be reused."""
    try:
        return canonical(subprocess.check_output(
            ["git", "-C", directory, "rev-parse", "--show-toplevel"],
            text=True, stderr=subprocess.DEVNULL, timeout=3, env=git_environment).strip())
    except Exception:
        return ""


def _target_repo(path: str, *, git_environment: Optional[dict] = None) -> str:
    directory = _nearest_directory(path)
    return _toplevel(directory, git_environment=git_environment) if directory else ""


def _entry_present(directory: str, name: str) -> bool:
    try:
        os.lstat(os.path.join(directory, name))
        return True
    except (FileNotFoundError, NotADirectoryError):
        return False
    except OSError:
        return True


def _git_entry_above(path: str) -> bool:
    """Whether a Git layout exists at or above path (filesystem only, #1281).

    A `.git` entry, or a Git directory itself (bare repository or `.git`
    internals: HEAD, objects and refs), makes an empty toplevel a failed
    lookup, not a non-Git target. A stat error other than absence counts as
    present so it cannot reopen the skip.
    """
    directory = canonical(path)
    while True:
        if _entry_present(directory, ".git") or all(
                _entry_present(directory, name) for name in ("HEAD", "objects", "refs")):
            return True
        parent = os.path.dirname(directory)
        if parent == directory:
            return False
        directory = parent


def _scope_diagnostic(gate: dict, expected_repo: str, *, git_environment: Optional[dict] = None) -> str:
    declared = str(gate["data"].get("repo_root", ""))
    return (f"Task gate scope rejected: {gate['path']} declares repo_root={declared} "
            f"(origin={_git_origin(declared, git_environment=git_environment) or '<none>'}); expected target repo={expected_repo} "
            f"(origin={_git_origin(expected_repo, git_environment=git_environment) or '<none>'}). "
            "Set repo_root to the task's TARGET repository, not the session CWD/workspace repository.")


def _origin_to_slug(url: str) -> str:
    """Normalize a git remote URL to an 'org/repo' slug, or '' if not parseable.

    Handles the common forms:
      git@github.com:org/repo.git       -> org/repo
      https://github.com/org/repo.git   -> org/repo
      ssh://git@github.com/org/repo      -> org/repo
    """
    if not url:
        return ""
    u = url.strip()
    if u.endswith(".git"):
        u = u[:-4]
    # scp-like: git@host:org/repo
    m = re.search(r"[:/]([^/:]+/[^/:]+)$", u)
    return m.group(1) if m else ""


def resolve_project(repo_root: str, workspace: str = "") -> str:
    """Map the current repo to a project slug, or 'umbrella' if none matches.

    #873 P3 (defect D2). The skills/rules layer already scopes by project via
    projects/<slug>/PROJECT.md (repo: field, build-validated unique). This gives
    the GATE layer the same notion: a gate file can be scoped per project, and
    umbrella (Siege general) gates apply only when no project matches.

    Matching is by git origin slug (org/repo) of repo_root against each
    PROJECT.md's `repo:` field -- the same key the build uses for uniqueness.
    Falls back to 'umbrella' on no/ambiguous match, never raising.
    """
    manifest = project_manifest(repo_root, workspace)
    return os.path.basename(os.path.dirname(manifest)) if manifest else "umbrella"


def project_manifest(repo_root: str, workspace: str = "", *, strict_identity: bool = False) -> str:
    """Select the descriptor for this repository, never an unrelated overlay."""
    if strict_identity:
        observed = subprocess.run(['git', '-C', repo_root, 'config', '--null', '--get-all', 'remote.origin.url'],
                                  capture_output=True, text=True, timeout=3,
                                  env=_metadata_git_environment())
        if observed.returncode not in (0, 1):
            observed.check_returncode()
        # Fetch uses the first configured URL, not --get's final value.
        origin_url = observed.stdout.split('\0', 1)[0].strip() if observed.returncode == 0 else ''
    else:
        origin_url = _git_origin(repo_root)
    origin = _origin_to_slug(origin_url)
    if not origin:
        return ""
    search_roots = []
    if workspace:
        search_roots.append(os.path.join(workspace, "projects"))
    # the repo's own projects/ dir (source checkouts), deduped
    repo_projects = os.path.join(repo_root, "projects")
    if repo_projects not in search_roots:
        search_roots.append(repo_projects)
    for proot in search_roots:
        if not os.path.isdir(proot):
            continue
        for manifest in sorted(glob.glob(os.path.join(proot, "*", "PROJECT.md"))):
            repo_field = _project_repo_field(manifest)
            if repo_field and repo_field == origin:
                return manifest
    return ""


def _project_repo_field(manifest_path: str) -> str:
    """Read the `repo:` value from a PROJECT.md YAML frontmatter, or '' on miss.

    A deliberately tiny frontmatter reader: PROJECT.md frontmatter is flat
    key: value, so a line scan between the --- fences avoids a yaml dependency
    in a hook-path library.
    """
    try:
        with open(manifest_path, encoding="utf-8") as f:
            text = f.read(4096)
    except Exception:
        return ""
    if not text.startswith("---"):
        return ""
    end = text.find("\n---", 3)
    front = text[3:end] if end != -1 else text[3:]
    for line in front.splitlines():
        m = re.match(r"\s*repo:\s*(\S+)\s*$", line)
        if m:
            return m.group(1).strip().strip("'\"")
    return ""


def _same_repo(gate_repo: str, repo_root: str, *, git_environment: Optional[dict] = None) -> bool:
    if not gate_repo:
        return True
    if not repo_root:
        return False
    try:
        if os.path.realpath(gate_repo) == os.path.realpath(repo_root):
            return True
    except (OSError, TypeError, ValueError) as exc:
        print(f"[resolve-think-gate] Cannot compare repository identity: {exc}", file=sys.stderr)
        return False
    gate_origin = _git_origin(gate_repo, git_environment=git_environment)
    repo_origin = _git_origin(repo_root, git_environment=git_environment)
    return bool(gate_origin and repo_origin and gate_origin == repo_origin)


def _gate_matches_scope(loaded: dict, repo_root: str, session_id: str) -> bool:
    data = loaded.get("data", {})
    gate_session = str(data.get("session", "")).strip()
    gate_session_id = str(data.get("sessionId", "")).strip()
    if session_id:
        if gate_session and gate_session != session_id:
            return False
        if gate_session_id and gate_session_id != session_id:
            return False
    gate_repo = str(data.get("repo_root", "")).strip()
    if gate_repo and not _same_repo(gate_repo, repo_root):
        print(_scope_diagnostic(loaded, repo_root), file=sys.stderr)
        return False
    return True


def _artifact_matches_strict_scope(loaded: dict, repo_root: str, session_id: str) -> bool:
    """Artifact gates must be explicitly scoped; generic artifacts do not authorize mutation."""
    data = loaded.get("data", {})
    if not str(data.get("repo_root", "")).strip():
        return False
    if session_id and not (str(data.get("session", "")).strip() or str(data.get("sessionId", "")).strip()):
        return False
    return _gate_matches_scope(loaded, repo_root, session_id)


def task_identity(data: dict) -> str:
    """Select an exact Task independently of its referenced issue; retain legacy ids."""
    return str(data.get("task_id") or data.get("ticket") or data.get("task") or "").strip()


def task_slug(identity: str) -> str:
    # Hash suffix makes sanitization collision-safe, including explicit ids.
    import hashlib
    stem = re.sub(r"[^a-zA-Z0-9_.-]+", "-", identity).strip(".-")[:80] or "task"
    return stem + "-" + hashlib.sha256(identity.encode()).hexdigest()[:12]


def task_binding() -> str:
    return os.environ.get("CCP_TASK_ID", "").strip()


# Explicit main-role PR bases keep the release-route proof even without a Task.
MAIN_ROLE_BASES = frozenset({'main', 'master', 'prod', 'production', 'trunk', 'stable', 'release'})


INACTIVE_TASK_STATES = frozenset({'disposed', 'complete', 'completed', 'done', 'done-awaiting-pr', 'parked', 'paused', 'on-hold'})


def _inventory_record(path: str) -> dict:
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('invalid Task inventory file')
        raw = stream.read(1024 * 1024 + 1)
    if len(raw) > 1024 * 1024:
        raise ValueError('oversized Task inventory file')
    record = json.loads(raw)
    if not isinstance(record, dict):
        raise ValueError('invalid Task inventory record')
    return record


def _task_records(sd: str, names: "list[str]") -> "list[tuple[str, bool]] | None":
    """(path, is_legacy) for each Task record in one session directory.

    None when the directory holds an entry that cannot be inspected safely.
    """
    if os.path.islink(sd):
        return None
    gates = [(os.path.join(sd, name), True) for name in names
             if name.startswith('think-gate') and name.endswith('.json')]
    if 'tasks' in names:
        tasks = os.path.join(sd, 'tasks')
        if os.path.islink(tasks):
            return None
        with os.scandir(tasks) as entries:
            for entry in entries:
                # Finder writes this file; a Task record is always a directory.
                if entry.name == '.DS_Store' and entry.is_file(follow_symlinks=False):
                    continue
                if entry.is_symlink() or not entry.is_dir(follow_symlinks=False):
                    return None
                if entry.name == '.canonical':
                    continue
                gates.append((os.path.join(entry.path, 'think-gate.json'), False))
    return gates


def _other_tasks_inspectable(workspace: str, target: str) -> bool:
    """True when every Task record except ``target`` can be read and identified.

    The target itself may be malformed: repairing it is the point of the write.
    """
    sid = session_id_from_env()
    if not sid:
        return False
    try:
        for sd in session_dirs(workspace, sid):
            if canonical(sd) == canonical(workspace):
                continue
            try:
                names = os.listdir(sd)
            except FileNotFoundError:
                if os.path.lexists(sd):
                    return False
                continue
            records = _task_records(sd, names)
            if records is None:
                return False
            for path, _legacy in records:
                if canonical(path) == canonical(target):
                    continue
                data = _inventory_record(path)
                if not _gate_matches_session({'data': data}, sid) or not task_identity(data):
                    return False
    except (OSError, TypeError, ValueError):
        return False
    return True


def session_task_unbound(workspace: str, command: str = "") -> bool:
    """True only when no Task is selected for this action.

    No CCP_TASK_ID in the environment or the command text, and no active Task
    in this session's own task directories. Mutation guards are task-specific
    (#1913): an unbound session has no Task scope to enforce, so a shell shape
    a guard merely cannot parse is not by itself grounds to block. Guards still
    block violations they positively identify.
    """
    if task_binding() or 'CCP_TASK_ID' in (command or ""):
        return False
    sid = session_id_from_env()
    if not sid:
        return False  # Unknown identity cannot show that no Task exists.
    # A fresh native session may have no signal directory yet. Once a directory
    # or Task record exists, inspection must succeed before this exception applies.
    explicit_craft_dirs = {os.environ.get(name, '').strip() for name in ('CRAFT_SESSION_DIR', 'CRAFT_AGENT_SESSION_DIR')}
    dirs = [sd for sd in session_dirs(workspace, sid) if canonical(sd) != canonical(workspace)]
    try:
        for sd in dirs:
            try:
                names = os.listdir(sd)
            except FileNotFoundError:
                if sd in explicit_craft_dirs or os.path.lexists(sd):
                    return False
                continue
            gates = _task_records(sd, names)
            if gates is None:
                return False
            for path, legacy in gates:
                data = _inventory_record(path)
                gate = {'data': data}
                if not _gate_matches_session(gate, sid):
                    return False
                identity = task_identity(gate['data'])
                if not identity:
                    return False
                if str(data.get('status', '')).lower() in INACTIVE_TASK_STATES:
                    continue
                if legacy:
                    claims = [_canonical_claim(d, sid, identity) for d in dirs
                              if _canonical_seen(d, sid, identity, workspace)]
                    expected = {'task_id': identity, 'sessionId': sid}
                    if claims and all(path == canonical(path) and _inventory_record(path) == expected
                                      for path in claims):
                        continue
                return False
    except (OSError, TypeError, ValueError):
        return False
    return True


def _gate_matches_ticket(loaded: dict, current_ticket: str, *, require_explicit: bool = False) -> bool:
    identity = task_identity(loaded.get("data", {}))
    return identity == current_ticket if current_ticket else not require_explicit


def _within(path: str, scope: str) -> bool:
    try:
        return os.path.commonpath([canonical(path), canonical(scope)]) == canonical(scope)
    except (ValueError, TypeError):
        return False


def _scopes(loaded: dict) -> list[str]:
    d = loaded["data"]
    paths = d.get("scope_paths")
    if paths is None:
        paths = [d.get("repo_root")] if d.get("repo_root") else []
    if not isinstance(paths, list) or any(not isinstance(p, str) or not os.path.isabs(p) for p in paths):
        return []
    return [canonical(p) for p in paths]


def _canonical_claim(sd: str, sid: str, identity: str) -> str:
    import hashlib
    key = hashlib.sha256((sid + '\0' + identity).encode()).hexdigest()
    return os.path.join(canonical(sd), 'tasks', '.canonical', key + '.json')


def _canonical_seen(sd: str, sid: str, identity: str, workspace: str) -> bool:
    if not identity or canonical(sd) == canonical(workspace):
        return False
    path = _canonical_claim(sd, sid, identity)
    if not _within(canonical(os.path.dirname(path)), canonical(sd)):
        return True  # An invalid migration namespace cannot lend legacy authority.
    return os.path.lexists(path)


def _remember_canonical(sd: str, sid: str, identity: str, workspace: str) -> None:
    """Atomic, per-(session,task) denial-only migration claim; never a gate."""
    import tempfile
    path = _canonical_claim(sd, sid, identity)
    parent = canonical(os.path.dirname(path))
    if canonical(sd) == canonical(workspace) or not _within(parent, canonical(sd)):
        raise ValueError('canonical claim path escapes current session')
    expected = {'task_id': identity, 'sessionId': sid}
    if os.path.lexists(path):
        if os.path.islink(path):
            raise ValueError('reserved canonical claim is a symlink: ' + path)
        existing = _load(path)
        if not existing or existing['data'] != expected:
            raise ValueError('repair invalid reserved canonical claim: ' + path)
        return
    os.makedirs(parent, exist_ok=True)
    fd, temp = tempfile.mkstemp(dir=parent, prefix='.claim-')
    try:
        with os.fdopen(fd, 'w') as stream:
            json.dump(expected, stream)
        try:
            os.link(temp, path)  # exclusive atomic publish; never replace user data
        except FileExistsError:
            if os.path.islink(path):
                raise ValueError('reserved canonical claim is a symlink: ' + path)
            existing = _load(path)
            if not existing or existing['data'] != expected:
                raise ValueError('repair invalid reserved canonical claim: ' + path)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def _canonical_retirement_aliases(data: dict) -> set[str]:
    identity = task_identity(data)
    return {identity, str(data.get('ticket') or identity).strip()}


def _remember_managed_paths(workspace: str, paths: list[str]) -> None:
    sid = session_id_from_env()
    for sd in session_dirs(workspace, sid):
        for path in paths:
            think = canonical(os.path.join(os.path.dirname(path), 'think-gate.json'))
            if os.path.dirname(os.path.dirname(think)) != canonical(os.path.join(sd, 'tasks')):
                continue
            loaded = _load(think)
            if loaded and _gate_matches_session(loaded, sid) and task_identity(loaded['data']):
                for alias in _canonical_retirement_aliases(loaded['data']):
                    _remember_canonical(sd, sid, alias, workspace)


def _session_thinks(workspace: str, session_id: str = "") -> list[dict]:
    sid = session_id or session_id_from_env()
    if not sid:
        print(session_unresolved_message(), file=sys.stderr)
        return []
    result, seen, canonical_ids = [], set(), set()
    for sd in session_dirs(workspace, sid):
        if canonical(sd) == canonical(workspace):
            continue
        for path in sorted(glob.glob(os.path.join(sd, "tasks", "*", "think-gate.json"))):
            if not _within(canonical(path), canonical(sd)):
                continue
            loaded = _load(path)
            if loaded and _gate_matches_session(loaded, sid) and task_identity(loaded["data"]):
                identity = task_identity(loaded["data"])
                key = canonical(path)
                if key not in seen:
                    # Ticket-only legacy aliases stay retired after canonical
                    # migration; this does not collapse distinct canonical Tasks.
                    aliases = _canonical_retirement_aliases(loaded["data"])
                    canonical_ids.update(aliases)
                    try:
                        for alias in aliases:
                            _remember_canonical(sd, sid, alias, workspace)
                    except (OSError, ValueError) as exc:
                        print(f'Canonical retirement record unavailable for {identity}: {exc}', file=sys.stderr)
                    result.append(loaded)
                    seen.add(key)
    for sd in session_dirs(workspace, sid):
        if canonical(sd) == canonical(workspace):
            continue
        for path in sorted(glob.glob(os.path.join(sd, "think-gate*.json"))):
            if not _within(canonical(path), canonical(sd)):
                continue
            loaded = _load(path)
            if (loaded and _gate_matches_session(loaded, sid)
                    and task_identity(loaded["data"]) not in canonical_ids
                    and not any(_canonical_seen(d, sid, task_identity(loaded['data']), workspace)
                                for d in session_dirs(workspace, sid))
                    and canonical(path) not in seen):
                result.append(loaded)
                seen.add(canonical(path))
    # Per-task canonical claims survive individual gate cleanup. Other legacy
    # tasks remain independent; no session-wide namespace switch is used.
    return [g for g in result if str(g['data'].get('status', '')).lower() not in INACTIVE_TASK_STATES]


def _gate_matches_session(loaded: dict, session_id: str) -> bool:
    return all(not loaded["data"].get(k) or str(loaded["data"][k]) == session_id
               for k in ("session", "sessionId")) if session_id else True


def task_bootstrap_help(workspace: str, session_id: str = "") -> str:
    """Explain an own-task bootstrap without requiring a ticket or hash tool."""
    sid = session_id or session_id_from_env()
    if not sid:
        return "Restore the host session binding first; never create shared workspace-root gates."
    directory = own_session_directory(workspace, sid)
    if not os.path.isabs(directory) or os.path.basename(os.path.normpath(directory)) != sid:
        directory = os.path.join(workspace, 'sessions', sid)
    return (f"Create {directory}/tasks/<task-slug>/think-gate.json. "
            "For a new Task, choose a stable non-hidden task_id equal to the directory slug, or use task_slug(full-ticket). "
            "Bind that exact identity in the host before Write, or prefix a literal Bash mkdir/printf write with CCP_TASK_ID='<identity>' when the host cannot bind Write. "
            "Set task_id (or the full ticket), sessionId, target repo_root, scope_paths and status for this task. "
            "Own-session task gate JSON and plans can be bootstrapped without another gate. "
            "Keep this Task gate in its own session/task directory. Never overwrite root signals or another Task. "
            "Preparation is ordinary reading and checking; review evidence is checked at publication. No posted rank or preparation companion grants edit authority; see [skill:think].")


def select_task(workspace: str, paths: list[str], binding: str = "", session_id: str = "",
                *, git_environment: Optional[dict] = None) -> dict:
    """Resolve targets against only an applicable task gate.

    Resolve the selected task for readers and for bound mutations.
    Mutation dispatch decides separately whether the current action has a task
    binding; read-only callers may still discover a unique task by target.
    """
    if not (session_id or session_id_from_env()):
        return {"gate": None, "error": session_unresolved_message()}
    candidates = _session_thinks(workspace, session_id)
    binding = binding or task_binding()
    if binding:
        candidates = [g for g in candidates if task_identity(g["data"]) == binding]
    # Long literal operand lists must not cost git subprocesses per target.
    # Within this one resolution, a toplevel depends only on the canonical
    # nearest existing directory and an identity verdict only on its exact
    # repository pair, so each is asked once. Only a successful toplevel is
    # reused; a failed lookup is never cached as an identity.
    toplevels: dict[str, str] = {}
    identities: dict[tuple[str, str], bool] = {}

    def expected_repo_of(path: str) -> str:
        directory = _nearest_directory(path)
        if not directory:
            return ""
        if directory not in toplevels:
            toplevel = _toplevel(directory, git_environment=git_environment)
            if not toplevel:
                return toplevel
            toplevels[directory] = toplevel
        return toplevels[directory]

    def same_repo(declared: str, expected: str) -> bool:
        if (declared, expected) not in identities:
            identities[(declared, expected)] = _same_repo(declared, expected, git_environment=git_environment)
        return identities[(declared, expected)]

    selected = []
    for path in paths:
        scores = []
        rejected = []
        expected_repo = expected_repo_of(path)
        # Failed observations inside Git layouts must deny immediately; only
        # successful toplevels are cached, so failure never spreads to siblings.
        unresolved = not expected_repo and _git_entry_above(path)
        for gate in candidates:
            declared = str(gate["data"].get("repo_root", ""))
            if declared and (expected_repo or unresolved) and not same_repo(declared, expected_repo):
                rejected.append(gate)  # Diagnosed only if this target ends unowned.
                continue
            matching = [len(p.split(os.sep)) for p in _scopes(gate) if _within(path, p)]
            if matching:
                scores.append((max(matching), gate))
        if not scores:
            diagnostics = [
                _scope_diagnostic(gate, expected_repo, git_environment=git_environment) if expected_repo else
                f"Task gate scope rejected: {gate['path']} declares repo_root={gate['data'].get('repo_root', '')}; "
                f"target repository is unresolved for {path} (git rev-parse failed while a .git entry or Git directory exists at or above it)."
                for gate in rejected]
            reason = "Task scope rejected: this action is outside the selected task's scope.\n" if binding else "Unscoped mutation: open a task gate with scope_paths for this action.\n"
            if binding and len(candidates) == 1:
                guidance = ("Check scope_paths on the existing Task. If empty or invalid, correct the record when authorized. "
                            "Use an owned destination. For verbose tests, keep a scoped log and return a short summary. "
                            "Small results can stay on stdout.")
            else:
                guidance = task_bootstrap_help(workspace, session_id)
            return {"gate": None, "error": "\n".join([reason.rstrip(), "Unowned target: " + path, guidance, *diagnostics])}
        best = max(s for s, _ in scores)
        winners = [g for score, g in scores if score == best]
        if len(winners) != 1:
            return {"gate": None, "error": "Ambiguous task ownership: " + ", ".join(sorted(task_identity(g["data"]) for g in winners))}
        selected.append(winners[0])
    if not selected:
        return {"gate": None, "error": "Unscoped mutation: open a task gate with scope_paths for this action.\n" + task_bootstrap_help(workspace, session_id)}
    if len({canonical(g["path"]) for g in selected}) != 1:
        return {"gate": None, "error": "Mutation spans multiple tasks; split the action into task-scoped calls."}
    return {"gate": selected[0], "error": ""}


def _artifact_for(think: dict, name: str, workspace: str, session_id: str = "") -> Optional[dict]:
    identity = task_identity(think["data"])
    if not identity:
        return None
    directory = os.path.dirname(think["path"])
    # Canonical task files are the sole authority. A legacy session think file
    # can consume newly written task artifacts, then its own legacy siblings.
    dirs = [directory]
    if os.path.basename(os.path.dirname(directory)) != "tasks":
        dirs.insert(0, os.path.join(directory, "tasks", task_slug(identity)))
    for d in dirs:
        paths = [os.path.join(d, name + ".json")]
        if d == directory and os.path.basename(think["path"]) != "think-gate.json":
            suffix = os.path.basename(think["path"])[len("think-gate"):-5]
            paths.insert(0, os.path.join(d, name + suffix + ".json"))
        for path in paths:
            if canonical(os.path.dirname(path)) != canonical(d):
                continue
            if os.path.dirname(canonical(path)) != canonical(d):
                continue
            loaded = _load(path)
            if loaded and _gate_matches_session(loaded, session_id or session_id_from_env()) and _gate_matches_ticket(loaded, identity, require_explicit=True):
                # Explicit foreign repo metadata cannot satisfy this task either.
                repo = loaded["data"].get("repo_root")
                expected_repo = think["data"].get("repo_root")
                if repo and expected_repo and not _same_repo(repo, expected_repo):
                    print(_scope_diagnostic(loaded, expected_repo), file=sys.stderr)
                    continue
                if repo and not expected_repo and not any(_same_repo(repo, _target_repo(p) or p) for p in _scopes(think)):
                    print(_scope_diagnostic(loaded, ", ".join(_scopes(think))), file=sys.stderr)
                    continue
                return loaded
    return None


def write_directory(think: dict, workspace: str, session_id: str = "") -> str:
    """Only session/task dirs may receive writes; root legacy is read-only."""
    identity = task_identity(think["data"])
    if not identity:
        return ""
    path = canonical(think["path"])
    for sd in session_dirs(workspace, session_id):
        sd = canonical(sd)
        if not _within(path, sd) or sd == canonical(workspace):
            continue
        directory = os.path.dirname(path)
        if os.path.basename(os.path.dirname(directory)) == "tasks":
            return directory
        if directory == sd:
            return os.path.join(sd, "tasks", task_slug(identity))
    return ""


def find_gate_for_repo(workspace: str, repo_root: str, gate_name: str = "think-gate", env_override: str = "", session_id: str = "") -> Optional[dict]:
    paths = [repo_root]
    try:
        payload = json.loads(os.environ.get("CCP_HOOK_INPUT_JSON", "{}"))
        if not isinstance(payload, dict):
            return None
        if payload.get("cwd"):
            ti = payload.get("tool_input") or {}
            if not isinstance(ti, dict):
                return None
            shape = action(ti.get("command", ""), payload["cwd"]) if ti.get("command") else {"paths": [repo_root or payload["cwd"]]}
            # A proven read has no mutation targets; select the task by the repo
            # instead of sending an empty target list through mutation selection.
            paths = shape.get("paths") or [repo_root or payload["cwd"]]
    except (ValueError, TypeError):
        return None
    selection = select_task(workspace, paths, session_id=session_id)
    found = selection["gate"]
    if found:
        if env_override and canonical(env_override) != canonical(found["path"]):
            return None
        return found if gate_name == "think-gate" else _artifact_for(found, gate_name, workspace, session_id)
    # Sole root legacy read: UNKNOWN session, exact canonical repo match.
    # Diagnostic consumers only: resolve_action never uses this path.
    if gate_name == "think-gate" and not (session_id or session_id_from_env() or session_dirs(workspace) or host_binding_present()):
        legacy = _load(os.path.join(workspace, gate_name + ".json"))
        if legacy and legacy["data"].get("repo_root") and canonical(legacy["data"]["repo_root"]) == canonical(repo_root):
            return legacy
    # Native pre-push (no session identity): the pre-#1051 workspace or repository
    # test-gate.json is the evidence a terminal push supplies (#1092 review).
    if gate_name == "test-gate" and not (session_id or session_id_from_env() or host_binding_present()):
        for root in dict.fromkeys(p for p in (workspace, repo_root) if p):
            legacy = _load(os.path.join(root, "test-gate.json"))
            if legacy:
                return legacy
    if selection.get("error") and ("scope rejected" in selection["error"] or not selection["error"].startswith("Unscoped mutation:")):
        print(selection["error"], file=sys.stderr)
    return None


def find_session_gate(workspace: str, gate_name: str = "think-gate", session_id: str = "") -> Optional[dict]:
    if not (session_id or session_id_from_env()):
        print(session_unresolved_message(), file=sys.stderr)
        return None
    gates = _session_thinks(workspace, session_id)
    binding = task_binding()
    if binding:
        gates = [g for g in gates if task_identity(g["data"]) == binding]
    if len(gates) != 1:
        if len(gates) > 1:
            print("Ambiguous task ownership: " + ", ".join(sorted(task_identity(g["data"]) for g in gates)), file=sys.stderr)
        return None
    return gates[0] if gate_name == "think-gate" else _artifact_for(gates[0], gate_name, workspace, session_id)


def resolve_many_session(workspace: str, gate_names: list[str], session_id: str = "") -> dict:
    think = find_session_gate(workspace, session_id=session_id)
    return {n: (g["path"] if (g := _artifact_for(think, n, workspace, session_id)) else None) if think else None for n in gate_names}


def find_think_gate_for_repo(workspace: str, repo_root: str, env_override: str = "") -> Optional[dict]:
    return find_gate_for_repo(workspace, repo_root, "think-gate", env_override)


def find_all_gates(workspace: str, gate_name: str = "think-gate", session_id: str = "") -> list[dict]:
    gates = _session_thinks(workspace, session_id)
    if gate_name == "think-gate":
        return gates
    return [g for tg in gates if (g := _artifact_for(tg, gate_name, workspace, session_id))]


def find_all_think_gates(workspace: str) -> list[dict]:
    return find_all_gates(workspace)


def resolve_many(workspace: str, repo_root: str, gate_names: list[str], session_id: str = "") -> dict:
    selection = select_task(workspace, [repo_root], session_id=session_id)
    think = selection["gate"]
    if selection.get("error") and ("scope rejected" in selection["error"] or not selection["error"].startswith("Unscoped mutation:")):
        print(selection["error"], file=sys.stderr)
    return {n: (g["path"] if (g := _artifact_for(think, n, workspace, session_id)) else None) if think else None for n in gate_names}


def _candidate_paths(workspace: str, repo_root: str, gate_name: str, session_id: str = "") -> list[str]:
    return [g["path"]] if (g := find_gate_for_repo(workspace, repo_root, gate_name, session_id=session_id)) else []


def own_session_directory(workspace: str, session_id: str = '') -> str:
    sid = session_id or session_id_from_env()
    if not sid:
        return ''
    return next((os.environ.get(k) for k in ('CRAFT_SESSION_DIR', 'CRAFT_AGENT_SESSION_DIR', 'CLAUDE_SESSION_DIR')
                 if os.environ.get(k)), os.path.join(workspace, 'sessions', sid))


def own_session_data_root(workspace: str) -> str:
    """The host-bound current session's own data/ directory, or '' (#1152).

    Used only to floor untracked scratch targets at Tier A. A symlinked data/
    directory, an unbound session or a directory not named for the session id
    yields '' so classification stays unchanged.
    """
    sid = session_id_from_env()
    if not sid:
        return ''
    root = canonical(own_session_directory(workspace, sid))
    if root == canonical(workspace) or os.path.basename(root) != sid:
        return ''
    data = os.path.join(root, 'data')
    return data if canonical(data) == data else ''


def own_session_path(workspace: str, path: str, directory: bool = False, removal: bool = False) -> bool:
    """Narrow lifecycle exception, not task/repository implementation authority.

    Only the host-resolved current session owns these paths. Canonicalization
    rejects descendant symlinks into another session/repository.
    """
    sid = session_id_from_env()
    if not sid:
        return False
    sd = own_session_directory(workspace, sid)
    root = canonical(sd)
    target = canonical(path)
    if root == canonical(workspace) or not _within(target, root) or target == root:
        return False
    if _within(target, canonical(os.path.join(root, 'tasks', '.canonical'))):
        return False  # Reserved per-task migration claims are not lifecycle files.
    if not removal:
        # A file with another name elsewhere is not scratch (#1100): canonical
        # paths see symlinks, not hardlinks, and a write here changes both.
        try:
            st = os.stat(target)
        except FileNotFoundError:
            st = None  # Creating a new lifecycle file has no existing hardlink alias.
        except OSError as exc:
            print(f"[resolve-think-gate] Cannot inspect lifecycle target: {exc}", file=sys.stderr)
            return False
        if st is not None and not os.path.isdir(target) and st.st_nlink > 1:
            return False
    parts = os.path.relpath(target, root).split(os.sep)
    if parts[0] in {'plans', 'data'}:
        return len(parts) > 1 or directory
    if parts[0] != 'tasks':
        return False
    if directory:
        return len(parts) <= 2 and not (removal and len(parts) == 1)
    return len(parts) >= 3 and not os.path.isdir(target) and bool(re.fullmatch(r'[A-Za-z0-9_.-]+-gate\.json', parts[-1]))


def task_control_path(workspace: str, path: str) -> bool:
    """Whether a path targets per-task control metadata under a session tree."""
    parts = os.path.relpath(canonical(path), canonical(workspace)).split(os.sep)
    return (parts[-1].endswith('-gate.json')
            and ('tasks' in parts or len(parts) == 1))


def task_control_matches(workspace: str, path: str, binding: str, session_id: str = '') -> bool:
    """Bind task lifecycle-file writes to the task named by the current turn."""
    sid = session_id or session_id_from_env()
    if not binding or not sid or not _safe_session_id(sid):
        return False
    session_directory = own_session_directory(workspace, sid)
    if not session_directory:
        return False
    session_root = canonical(session_directory)
    target = canonical(path)
    if (session_root == canonical(workspace) or os.path.basename(session_root) != sid
            or not _within(target, session_root)):
        return False
    if os.path.isfile(path):
        with open(path, encoding='utf-8') as stream:
            identity = task_identity(json.load(stream))
        return identity == binding
    slug = os.path.basename(os.path.dirname(path))
    return slug in {binding, task_slug(binding)}


def session_tree_path(workspace: str, path: str) -> bool:
    """Whether a target is inside a Craft session tree, not ordinary project data."""
    parts = os.path.relpath(canonical(path), canonical(workspace)).split(os.sep)
    return len(parts) > 1 and parts[0] == 'sessions'


def _admits(result: dict) -> bool:
    """Whether task-mutation-guard.sh would allow this resolution (its lines 99-108).

    Like the shell, an `error` does not cancel read_only, an early-allow flag
    or a gate: only admitting results matter here.
    """
    early = ((result.get('metadata_only') or result.get('remote_contact_only') or result.get('investigation'))
             and not result.get('metadata_posts'))
    return bool(result.get('task_gate_absent') or result.get('read_only') or early or result.get('self_management') or result.get('remote_only_authorized')
                or result.get('operator_host_policy_authorized')
                or result.get('scanner_execution_authorized') or result.get('gate'))


def _latest_user_ssh_hosts_command(workspace: str, request: dict) -> bool:
    """Bind host-list CRUD to the exact most-recent direct user command."""
    def unique_pairs(pairs):
        values = {}
        for key, value in pairs:
            if key in values:
                raise ValueError("duplicate transcript field")
            values[key] = value
        return values

    sid = session_id_from_env()
    root = canonical(workspace)
    if not sid or not _safe_session_id(sid):
        return False
    directory = own_session_directory(root, sid)
    expected = os.path.join(root, "sessions", sid)
    if directory != expected or os.path.realpath(directory) != expected:
        return False
    path = os.path.join(directory, "session.jsonl")
    if os.path.realpath(path) != path:
        return False
    last_user = None
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
        with os.fdopen(fd, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 128 * 1024 * 1024:
                return False
            header = stream.readline(32769)
            if len(header) > 32768 or not header.endswith(b"\n"):
                return False
            try:
                identity = json.loads(header.decode("utf-8"), object_pairs_hook=unique_pairs)
            except (UnicodeDecodeError, ValueError):
                return False
            if not isinstance(identity, dict) or identity.get("id") != sid:
                return False
            for raw in stream:
                if len(raw) > 16 * 1024 * 1024 or not raw.endswith(b"\n"):
                    return False
                try:
                    event = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_pairs)
                except (UnicodeDecodeError, ValueError):
                    return False
                if isinstance(event, dict) and event.get("type") == "user":
                    last_user = event.get("content")
    except OSError:
        return False
    if not isinstance(last_user, str) or not last_user.startswith("/ssh-hosts "):
        return False
    try:
        words = last_user.strip().split()
        if words[0] != "/ssh-hosts":
            return False
        from ssh_host_policy import parse_cli
        operation, hosts = parse_cli(words[1:])
    except ValueError:
        return False
    return (operation == request.get("operation") and hosts == request.get("hosts")
            and operation in {"add", "remove", "replace"})


def resolve_action(workspace: str, payload: dict) -> dict:
    """Only the exact pinned admin merge can reach the ordinary task gate.

    It receives no queue exemption. Unsupported spellings fail closed before
    task resolution; the caller still needs an active task scoped to the repo.
    """
    command = (payload.get("tool_input") or {}).get("command", "")
    refusal = ''
    if isinstance(command, str) and command:
        try:
            if '--admin' in command:
                import importlib.util
                queue_path = os.path.join(os.path.dirname(__file__), 'github-merge-queue.py')
                spec = importlib.util.spec_from_file_location('merge_queue_admin_probe', queue_path)
                queue = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(queue)
                if queue.parse_admin_override(command) is None:
                    refusal = gh_merge_refusal(command) or ''
            else:
                refusal = gh_merge_refusal(command) or ''
        except Exception:  # A predicate fault fails closed for merge/admin text only.
            refusal = unparseable_merge_refusal(command) or ''
    denied = {'read_only': False, 'paths': [], 'gate': None, 'error': 'Pinned merge denied: pinned merge queue: ' + refusal}
    if refusal and refusal != UNPARSEABLE_MERGE_REFUSAL:
        return denied
    result = _resolve_action(workspace, payload)
    # Unresolved GH publication text keeps any more specific refusal of
    # the ordinary path (which refuses shell expansion itself); never admitted.
    return denied if refusal and _admits(result) else result


def _resolve_action(workspace: str, payload: dict) -> dict:
    ti = payload.get("tool_input") or {}
    command = ti.get("command", "")
    cwd = payload.get("cwd") or os.getcwd()
    if isinstance(command, str) and re.match(r'^\s*gh\s+(?:pr\s+merge|api\s+graphql)(?:\s|$)', command):
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location('merge_queue', os.path.join(os.path.dirname(__file__), 'github-merge-queue.py'))
            queue = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(queue)
            target = queue.parse(command)
            if target is not None and target.get('form') == 'admin':
                if not queue.verify_admin_checkout(target, cwd):
                    return {'read_only': False, 'paths': [], 'gate': None,
                            'error': 'Pinned admin merge denied: resolved GitHub repository must match this task checkout origin; GH_REPO/GH_HOST overrides are unsupported.'}
                # A proved admin target keeps flowing through ordinary task
                # authorization below; it never enters the queue exemption.
            elif target is not None:
                verified = queue.verify(target, cwd)
                if verified is not None:
                    queue.audit(verified, session_id_from_env(), own_session_directory(workspace))
                    return {'read_only': False, 'paths': [], 'remote_only_authorized': True,
                            'queue_enqueue': verified, 'error': ''}
        except (OSError, ValueError, TypeError, KeyError, ImportError, SyntaxError,
                subprocess.SubprocessError) as exc:
            label = 'Queue enqueue denied: ' if re.match(r'^\s*gh\s+api\s', command) else 'Pinned merge denied: '
            usage = ('. Check the current PR head, then use: gh pr merge NUMBER --repo OWNER/REPO --merge '
                     '--match-head-commit FULL_HEAD_SHA' if label.startswith('Pinned') else '')
            return {'read_only': False, 'paths': [], 'gate': None, 'error': label + str(exc) + usage}
    if command and ('GH_HOST' in command or 'GH_REPO' in command):
        from github_metadata_comment import redirects_metadata
        if redirects_metadata(command):
            return {'gate': None, 'error': 'Inline GitHub routing overrides are unsupported for remote metadata writes.'}
    shape = action(command, cwd) if command else {"read_only": False, "paths": [canonical(ti.get("file_path") or ti.get("notebook_path") or ti.get("path") or cwd, cwd)]}
    if shape.get('task_gate_bootstrap_error'):
        return {**shape, 'gate': None, 'error': 'Planned Task bootstrap: ' + shape['task_gate_bootstrap_error']}
    if shape.get('task_gate_bootstrap'):
        from task_gate_bootstrap import destination
        try:
            from types import SimpleNamespace
            resolver_context = SimpleNamespace(**globals())
            file, _ = destination(resolver_context, workspace, shape['task_gate_bootstrap'])
            return {**shape, 'paths': [str(file)], 'self_management': True, 'error': ''}
        except (OSError, ValueError, KeyError) as error:
            return {**shape, 'gate': None, 'error': 'Planned Task bootstrap: ' + str(error)}
    host_policy_request = shape.get("ssh_host_policy_command")
    if host_policy_request and host_policy_request.get("operation") != "list":
        if not _latest_user_ssh_hosts_command(workspace, host_policy_request):
            return {**shape, "gate": None, "error": "Host-list changes need a matching direct operator command as the latest user message: /ssh-hosts add HOST, /ssh-hosts remove HOST, or /ssh-hosts replace [HOST ...]."}
        return {**shape, "gate": None, "error": "", "operator_host_policy_authorized": True}
    # Direct file writes cannot stand in for the operator-authorized host-list
    # command. Inspect the exact active and packaged policy paths, regardless
    # of whether a task happens to be selected for ordinary file work.
    host_policy_paths = {canonical(SSH_ALLOWLIST), canonical(SSH_DEFAULT_ALLOWLIST),
                         canonical(os.path.join(workspace, '.claude', 'ssh-host-allowlist.json')),
                         canonical(os.path.join(os.path.expanduser('~'), '.claude', 'ssh-host-allowlist.json'))}
    if not shape.get('read_only') and any(canonical(path) in host_policy_paths for path in shape['paths']):
        return {**shape, 'gate': None, 'error': 'SSH host-list changes require the operator-authorized ssh-hosts command.'}
    from github_pr_policy import policy_path
    pr_policy = canonical(str(policy_path()))
    protected_subtrees = shape.get('directory_removals', []) + shape.get('file_removals', []) + shape.get('subtree_writes', [])
    if (not shape.get('read_only') and (pr_policy in {canonical(path) for path in shape['paths']}
            or any(_within(pr_policy, canonical(path)) for path in protected_subtrees))):
        return {**shape, 'gate': None, 'error': 'GitHub PR authority policy is operator-installed; ordinary Task writes cannot change it.'}
    if shape.get('unmodeled_github_mutations'):
        return {**shape, 'gate': None,
                'error': 'GitHub mutation requires a supported Task-scoped route or an explicit direct-operator authorization marker. '
                         'To assign or label, use: gh issue|pr edit NUMBER --repo OWNER/REPO with only '
                         '--add-assignee, --remove-assignee, --add-label or --remove-label and literal values.'}
    if not shape.get("metadata_posts") and (shape["read_only"] or shape.get('investigation') or shape.get("metadata_only") or shape.get("remote_contact_only")):
        return shape  # No gate lookup for recognized reads/approved diagnostics/allowlisted ssh (#1160).
    if shape.get('task_mutations'):
        if (len(shape['task_mutations']) != 1 or shape.get('paths')
                or shape.get('remote_actions') or shape.get('review_actions')
                or shape.get('metadata_posts') or shape.get('remote_repos')):
            return {**shape, 'gate': None,
                    'error': 'Split issue state changes from local or other remote mutations.'}
        if shape['task_mutations'][0].get('resource') == 'pr':
            return {**shape, **select_pr_task_mutation(workspace, shape, command, cwd)}
        return {**shape, **select_issue_task_mutation(workspace, shape)}
    if shape.get("error"):
        # Scope checking is opt-in. Failure to model ordinary unbound local
        # syntax confers no authority on this guard. Refuse explicit bindings
        # and positively identified actions with their own protection requests.
        def protected_path(word):
            # Literal Task/session metadata retains its own scope constraint.
            if not word or word.startswith('-'):
                return False
            target = canonical(word, cwd)
            return (target in host_policy_paths or task_control_path(workspace, target) or
                    session_tree_path(workspace, target) and not (own_session_path(workspace, target) or
                    own_session_path(workspace, target, directory=True)))
        if (not task_binding() and not shape.get('binding') and
                not any(protected_path(path) for path in shape['paths'] if path != canonical(cwd)) and
                not protected_action_hint(command, protected_path, path_variables={'HOME': os.path.expanduser('~'), 'PWD': cwd})):
            return {**shape, 'gate': None, 'error': '', 'task_gate_absent': True}
        return {**shape, "gate": None, "error": "Cannot resolve action: " + shape["error"]}
    post_selected = None
    if shape.get('metadata_posts'):
        if (shape.get('remote_actions') or shape.get('review_actions')
                or shape.get('remote_hosts') or shape.get('task_mutations')):
            return {**shape, 'gate': None, 'error': 'Split metadata posts from separately granted remote operations.'}
        bodies = {canonical(target['body_path']) for target in shape['metadata_posts']
                  if target.get('resource') == 'pr' and target.get('operation') == 'create'}
        if bodies & {canonical(path) for path in shape['paths']}:
            return {**shape, 'gate': None, 'error': 'A proposal body file cannot be written by the same command.'}
        post_selected = select_metadata_post_task(workspace, shape)
        if not post_selected.get('gate'):
            return {**shape, **post_selected}
        if not shape['paths']:
            # Reporting evidence is not implementation. This existing remote
            # authorization flag is set only after own-Task/target proof above.
            return {**shape, **post_selected, 'remote_only_authorized': True}
        if shape['paths']:
            local = select_task(workspace, shape['paths'], shape.get('binding') or task_binding())
            if not local.get('gate') or canonical(local['gate']['path']) != canonical(post_selected['gate']['path']):
                return {**shape, 'gate': None, 'error': 'Metadata posts and local mutations require the same own Task.'}
    if shape.get('review_actions'):
        if shape.get('remote_actions'):
            return {**shape, 'gate': None, 'error': 'Split review and project remote operations; each has its own grant.'}
        remote = select_review_task(workspace, shape, cwd, command)
        if not remote.get('gate') or not shape['paths']:
            return {**shape, **remote, 'remote_only_authorized': bool(remote.get('gate')) and not shape['paths']}
        local = select_task(workspace, shape['paths'], shape.get('binding') or task_binding())
        if not local.get('gate') or canonical(local['gate']['path']) != canonical(remote['gate']['path']):
            return {**shape, 'gate': None, 'error': 'Review and local mutations must belong to the same own task; split this action.'}
    if shape.get('remote_actions'):
        remote = select_project_task(workspace, shape)
        if not remote.get('gate') or not shape['paths']:
            return {**shape, **remote, 'remote_only_authorized': bool(remote.get('gate')) and not shape['paths']}
        # Remote permission never replaces local ownership or implementation gates.
        local = select_task(workspace, shape['paths'], shape.get('binding') or task_binding())
        if not local.get('gate') or canonical(local['gate']['path']) != canonical(remote['gate']['path']):
            return {**shape, 'gate': None, 'error': local.get('error') or 'Local and remote mutations belong to different tasks; split the action.'}
    binding = shape.get("binding") or task_binding()
    if shape.get("binding") and task_binding() and shape["binding"] != task_binding():
        return {**shape, "gate": None, "error": "Conflicting explicit task bindings."}
    control_targets = [path for path in shape['paths'] if task_control_path(workspace, path)]
    # A session owns its own Task files (#1913): with no explicit binding it may
    # update any existing Task file under its own sessions/<id>/tasks/. New
    # Tasks keep the bootstrap route, a binding still restricts writes to the
    # named Task, and other sessions' files stay closed.
    def own_existing_task_file(path):
        # Only a Task's own think-gate.json, and only when it is this
        # session's sole active Task (or the session has none active, as when
        # reopening a parked one). Receipts such as test-gate.json stay bound.
        if (binding or os.path.basename(path) != 'think-gate.json' or not os.path.isfile(path)
                or not own_session_path(workspace, path)):
            return False
        # A record that cannot be read may be another active Task.
        if not _other_tasks_inspectable(workspace, path):
            return False
        active = _session_thinks(workspace)
        return not active or len(active) == 1 and canonical(active[0]['path']) == canonical(path)
    if any(not (task_control_matches(workspace, path, binding, session_id_from_env())
                or own_existing_task_file(path))
           for path in control_targets):
        return {**shape, 'gate': None,
                'error': 'Task control files require the matching explicit Task identity and valid session.\n' + task_bootstrap_help(workspace)}
    managed_shape = shape.get('self_managed_shape', not command)
    if managed_shape:
        directories = shape.get('directory_paths', [])
        remaining = [p for p in shape['paths'] if not own_session_path(workspace, p, p in directories, p in shape.get('directory_removals', []) or p in shape.get('file_removals', []))]
        if not remaining:
            try:
                _remember_managed_paths(workspace, shape['paths'])
            except (OSError, ValueError) as exc:
                return {**shape, 'gate': None, 'error': 'Cannot preserve per-task canonical retirement: ' + str(exc)}
            return {**shape, 'self_management': True}
        shape['paths'] = remaining
    if shape.get('scanner_execution'):
        # This named diagnostic selects data through exact repo_root binding;
        # its bounded Git metadata effects are not repository-wide edit grants.
        requested = shape['scanner_execution']['gate']
        candidates = [gate for gate in _session_thinks(workspace)
                      if canonical(gate['path']) == requested
                      and (not binding or task_identity(gate['data']) == binding)]
        selected = {'gate': candidates[0], 'error': ''} if len(candidates) == 1 else {
            'gate': None, 'error': 'Scanner requires its exact existing own-session Task and binding.'}
    else:
        # Without an explicit Task binding, no task-level gate is applicable.
        # Keep other action-specific guards in force; one Task must never
        # authorize or block unrelated work in the session.
        if ((shape.get('remote_repos') and not shape.get('metadata_only'))
                or shape.get('remote_actions') or shape.get('task_mutations')
                or shape.get('review_actions') or shape.get('metadata_posts')
                or shape.get('test_receipt_output')) and not binding:
            return {**shape, 'gate': None,
                    'error': 'This external mutation requires an explicit task binding and its task-specific authorization.'}
        if not binding and any(task_control_path(workspace, path) and not own_existing_task_file(path)
                               for path in shape['paths']):
            return {**shape, 'gate': None,
                    'error': 'Task control files require a valid current session and explicit Task identity.'}
        if not binding and any(session_tree_path(workspace, path)
                               and not own_session_path(workspace, path, directory=(
                                   path == own_session_data_root(workspace) and os.path.isdir(path)))
                               for path in shape['paths']):
            return {**shape, 'gate': None,
                    'error': 'Cross-session paths require the owning session and Task binding.'}
        if not binding and not post_selected:
            return {**shape, 'gate': None, 'error': '', 'task_gate_absent': True}
        selected = post_selected or select_task(workspace, shape['paths'], binding)
    result = {**shape, **selected}
    if result["gate"]:
        tg = result["gate"]
        if shape.get('scanner_execution'):
            from task_actions import scanner_owned_plan
            try:
                scanner_owned_plan(shape['scanner_execution'], canonical(tg['path']), tg['data'],
                                   canonical(own_session_directory(workspace)))
            except (OSError,ValueError) as error:
                return {**result,'gate':None,'error':'Scanner authority denied: '+str(error)}
            result['scanner_execution_authorized'] = True
        if shape.get("test_receipt_output"):
            expected_gate = canonical(tg["path"])
            requested_gate = shape["test_receipt_gate"]
            output = shape["test_receipt_output"]
            expected_output = os.path.join(os.path.dirname(expected_gate), "test-gate.json")
            valid = (tg["data"].get("status") == "implementing"
                     and os.path.basename(expected_gate) == "think-gate.json"
                     and requested_gate == expected_gate == os.path.abspath(tg["path"])
                     and canonical(requested_gate) == requested_gate
                     and output == expected_output and canonical(output) == output
                     and own_session_path(workspace, requested_gate)
                     and own_session_path(workspace, output)
                     and bool(tg["data"].get("repo_root"))
                     and canonical(tg["data"]["repo_root"]) == shape["test_receipt_repo"])
            if not valid:
                return {**result, "gate": None, "error": "Test execution requires the selected own-task implementing think gate and its exact adjacent test-gate.json receipt; repair task/output ownership before rerunning."}
        result["session_dir"] = own_session_directory(workspace)
        result["artifacts"] = {}  # Compatibility field; preparation companions do not authorize edits.
        result["task"] = task_identity(tg["data"])
        result["tier"] = task_tier(tg["data"], shape["paths"], command, cwd,
                                   scratch_root=own_session_data_root(workspace))
    return result


def _authorized_backport_proposal(data: dict, target: dict, root: str, git_environment: dict) -> bool:
    """Validate the existing exact release grant for one main-targeted proposal.

    Branch names only select this validation path. The grant remains on the
    current own Task and is checked against the literal repository, destination
    head, source ref and immutable source commit. Passing opens a review venue;
    it grants no merge, deploy or release action.
    """
    grant = data.get('branch_source_authorization')
    keys = {'kind', 'source_ref', 'source_commit', 'destination_branch', 'user_grant_reference'}
    if not isinstance(grant, dict) or set(grant) != keys:
        return False
    if (grant.get('kind') != 'release-backport'
            or target.get('base') != 'main'
            or not isinstance(target.get('head'), str)
            or not target['head'].startswith('release-backport/')
            or grant.get('destination_branch') != target['head']):
        return False
    role = str(data.get('role', '')).lower()
    if re.search(r'read.only|review.only', role) or role in {'reviewer', 'comment-only'}:
        return False
    reference = grant.get('user_grant_reference')
    if not isinstance(reference, str) or not reference.strip() or any(ord(char) < 32 for char in reference):
        return False
    commit = grant.get('source_commit')
    if not isinstance(commit, str) or not re.fullmatch(r'(?:[0-9a-f]{40}|[0-9a-f]{64})', commit):
        return False
    source_ref = grant.get('source_ref')
    if not isinstance(source_ref, str) or not source_ref or source_ref.startswith('-'):
        return False
    # The approved main target may be the fetched origin tip in a linked worktree.
    # Keep bare names tag-only and resolve the full selected ref against its pinned SHA.
    if source_ref == 'refs/remotes/origin/main' or source_ref.startswith(('refs/tags/', 'refs/heads/')):
        resolved_ref = source_ref
    elif re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._/-]*', source_ref):
        resolved_ref = 'refs/tags/' + source_ref
    else:
        return False
    try:
        valid = subprocess.run(['git', '-C', root, 'check-ref-format', resolved_ref],
                               capture_output=True, timeout=3, env=git_environment)
        if valid.returncode:
            return False
        named_object = subprocess.run(['git', '-C', root, 'show-ref', '--verify', '--hash', resolved_ref],
                                      capture_output=True, text=True, timeout=3, env=git_environment)
        object_id = named_object.stdout.strip()
        if named_object.returncode or (resolved_ref == 'refs/remotes/origin/main' and object_id != commit):
            return False
        resolved = subprocess.run(['git', '-C', root, 'rev-parse', '--verify', '--quiet', '--end-of-options',
                                   object_id + '^{commit}'],
                                  capture_output=True, text=True, timeout=3, env=git_environment)
    except (OSError, subprocess.SubprocessError):
        return False
    return resolved.returncode == 0 and resolved.stdout.strip() == commit


def safe_proposal_body(body: str) -> bool:
    """Validate a bounded local text file before a proposal can publish it."""
    sensitive = r'(?:\.env(?:$|\.)|credentials\.json|service-account.*\.json|\.(?:pem|key|p12|pfx)$|id_rsa|id_ed25519|token\.json|\.secrets?$|^\.(?:git|ssh|aws|gnupg)$)'
    if (not os.path.isabs(body) or os.path.abspath(body) != canonical(body)
            or any(re.search(sensitive, part, re.I) for part in body.split(os.sep))):
        return False
    try:
        fd = os.open(body, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024 * 1024:
                return False
            content = stream.read(1024 * 1024 + 1)
        content.decode('utf-8')
        return len(content) <= 1024 * 1024 and b'\0' not in content
    except (OSError, ValueError, UnicodeError):
        return False


def unbound_file_proposal(workspace: str, command: str, cwd: str) -> bool:
    """Prove one gh develop proposal with a quoted literal cat body, without executing it."""
    from task_actions import github_pr_proposal
    if not os.path.isabs(cwd) or '\n' in command or '\r' in command:
        return False
    try:
        # Require actual whitespace around the single quoted operand. All
        # remaining source must consist of literal, unquoted shell words.
        body = re.compile(r'(?<!\S)--body[ \t]+"\$\(cat ([A-Za-z0-9_][A-Za-z0-9_./-]*)\)"(?=[ \t]|$)')
        literal, count = body.subn(lambda match: '--body-file ' + match[1], command)
        if count != 1 or not re.fullmatch(r'[A-Za-z0-9_./:=, \t-]+', literal):
            return False
        words = literal.split()
        proposal = github_pr_proposal(words, cwd)
        if not proposal or proposal['base'] != 'develop':
            return False
        selection = select_metadata_post_task(workspace, {'paths': [], 'metadata_posts': [proposal]})
        return bool(selection.get('task_gate_absent'))
    except (OSError, ValueError, TypeError):
        return False


def select_metadata_post_task(workspace: str, shape: dict) -> dict:
    """Bind descriptive remote posts to existing own-Task repository authority.

    Repository paths below prove already declared scope; they are not invented
    filesystem mutation targets. A non-Git Task can post only its canonical
    issue's literal text or scoped private text report. Reports grant no code rights.
    """
    def deny(message):
        return {'gate': None, 'error': 'GitHub metadata target scope: ' + message}
    if not session_id_from_env():
        return deny('verified current-session identity required')
    binding = shape.get('binding') or task_binding()
    if shape.get('binding') and task_binding() and binding != task_binding():
        return deny('conflicting explicit Task bindings')
    if (os.environ.get('GH_HOST') or 'github.com').casefold() != 'github.com':
        return deny('ambient GitHub host override is unproven')
    if os.environ.get('GH_REPO') and any(not target['repository'] for target in shape['metadata_posts']):
        return deny('implicit repository under GH_REPO is unproven; use a literal --repo or canonical URL')
    command_environment = dict(os.environ)
    inspection_environment = _metadata_git_environment()
    cache = {}
    def repository(root):
        if root not in cache:
            from urllib.parse import urlsplit
            raw = _git_origin(root, git_environment=inspection_environment)
            scp = re.fullmatch(r'git@github\.com:([^?#]+)', raw, re.I)
            if scp:
                path = scp[1]
            else:
                try:
                    url = urlsplit(raw)
                    if url.scheme not in {'https', 'ssh'} or (url.hostname or '').casefold() != 'github.com' or url.query or url.fragment:
                        cache[root] = ''; return ''
                    path = url.path.lstrip('/')
                except ValueError:
                    cache[root] = ''; return ''
            path = re.sub(r'\.git$', '', path)
            cache[root] = path.casefold() if re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', path) and not any(x in {'.', '..'} for x in path.split('/')) else ''
        return cache[root]
    def implicit_repository(cwd):
        # Observe gh's actual command cwd/environment, not a sanitized
        # authority root or a configured core.worktree's apparent toplevel.
        root = canonical(cwd)
        try:
            remotes = subprocess.check_output(['git', '-C', root, 'remote'],
                text=True, stderr=subprocess.DEVNULL, timeout=3, env=command_environment).splitlines()
            resolved = subprocess.run(['git', '-C', root, 'config', '--get-regexp',
                r'^remote\..*\.gh-resolved$'], capture_output=True, timeout=3, env=command_environment)
            # gh can prefer upstream/github or an explicitly resolved default.
            # Resolve such targets explicitly instead of borrowing origin.
            if remotes != ['origin'] or resolved.returncode != 1:
                return ''
            effective = subprocess.check_output(['git', '-C', root, 'remote',
                'get-url', 'origin'], text=True,
                stderr=subprocess.DEVNULL, timeout=3, env=command_environment).splitlines()
            if len(effective) != 1:
                return ''
            from urllib.parse import urlsplit
            raw = effective[0]
            if not raw or raw != raw.strip() or any(ord(c) < 32 or ord(c) == 127 for c in raw):
                return ''
            scp = re.fullmatch(r'git@github\.com:([^?#]+)', raw, re.I)
            if scp:
                path = scp[1]
            else:
                url = urlsplit(raw)
                if url.scheme not in {'https', 'ssh'} or (url.hostname or '').casefold() != 'github.com' or url.query or url.fragment:
                    return ''
                path = url.path.lstrip('/')
            path = re.sub(r'\.git$', '', path)
            slug = path.casefold() if re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', path) and not any(x in {'.', '..'} for x in path.split('/')) else ''
            return slug
        except (OSError, subprocess.SubprocessError, ValueError):
            return ''

    if (not binding and not shape.get('paths')
            and not any(target.get('resource') == 'pr' and target.get('operation') == 'create'
                        and target.get('base') in MAIN_ROLE_BASES for target in shape['metadata_posts'])
            and session_task_unbound(workspace)):
        for target in shape['metadata_posts']:
            if target.get('operation') != 'create' or target.get('resource') != 'pr':
                continue
            body = target.get('body_path', '')
            # An unbound proposal may use its proven checkout or its own session
            # data folder. Never substitute the process cwd for a verified root.
            command_dir = target.get('cwd', '')
            root = _toplevel(command_dir, git_environment=_metadata_git_environment()) if command_dir else ''
            private = own_session_data_root(workspace)
            destination = target['repository'] or implicit_repository(command_dir)
            checkout_body = root and destination and repository(root) == destination and _within(body, root)
            session_body = private and _within(body, private) and own_session_path(workspace, body, directory=True)
            if not destination or not (checkout_body or session_body) or not safe_proposal_body(body):
                return deny('a proposal requires a safe text body in its checkout or own session data')
        # Mutation guards are task-specific (#1913). With no selected Task in
        # this session there is no scope to enforce, so a remote-only post
        # takes the same outcome as unbound local work. A main-role proposal
        # keeps its release-route proof.
        return {'gate': None, 'error': '', 'task_gate_absent': True}

    owners = []
    for gate in _session_thinks(workspace):
        data = gate['data']; identity = task_identity(data)
        if binding and identity != binding:
            continue
        allowed = set()
        proposal_roots = {}
        verified_scope = False
        for scope in _scopes(gate):
            root = _target_repo(scope, git_environment=inspection_environment)
            if not root:
                continue
            proof = select_task(workspace, [scope], identity, git_environment=inspection_environment)
            if proof.get('gate') and canonical(proof['gate']['path']) == canonical(gate['path']):
                verified_scope = True
                slug = repository(root)
                if slug:
                    allowed.add(slug)
                    if canonical(data.get('repo_root') or '') == root:
                        proposal_roots.setdefault(slug, set()).add(root)
        ticket = re.fullmatch(r'([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#([1-9][0-9]*)',
                              str(data.get('ticket') or identity))
        matched = True
        for target in shape['metadata_posts']:
            actual = target['repository'] or implicit_repository(target['cwd'])
            if target.get('resource') == 'pr' and target.get('operation') == 'create':
                if data.get('status') != 'implementing' or not verified_scope:
                    matched = False; break
                roots = proposal_roots.get(actual, set())
                source_roots = []
                for root in roots:
                    try:
                        branch = subprocess.check_output(['git', '-C', root, 'symbolic-ref', '--short', 'HEAD'],
                            env=inspection_environment, text=True, stderr=subprocess.DEVNULL, timeout=3).strip()
                        if branch == target['head']:
                            subprocess.check_output(['git', '-C', root, 'rev-parse', '--verify', 'HEAD^{commit}'],
                                env=inspection_environment, stderr=subprocess.DEVNULL, timeout=3)
                            source_roots.append(root)
                    except (OSError, subprocess.SubprocessError):
                        continue
                if (target.get('base') == 'main' and target.get('head', '').startswith('release-backport/')
                        and (len(source_roots) != 1
                             or not _authorized_backport_proposal(data, target, source_roots[0], inspection_environment))):
                    matched = False; break
                body = target['body_path']
                private = own_session_data_root(workspace)
                if len(source_roots) != 1 or not (any(_within(body, root) for root in source_roots)
                        or private and _within(body, private) and own_session_path(workspace, body, directory=True)):
                    matched = False; break
                if not safe_proposal_body(body):
                    matched = False; break
                continue
            own_ticket = bool(ticket and target['resource'] == 'issue' and target['operation'] == 'comment'
                              and actual == ticket[1].casefold() and target['selector'] == ticket[2]
                              and (verified_scope or target['repository']))
            if own_ticket and not verified_scope:
                # Exact-ticket reporting grants no general external file read.
                private = own_session_data_root(workspace)
                source, body = target.get('body_source'), target.get('body_path', '')
                witnesses = [body] if source == 'file' else _scopes(gate)
                own_ticket = False
                for witness in witnesses:
                    path = canonical(witness)
                    if not private or not _within(path, private) or not own_session_path(workspace, path, directory=True):
                        continue
                    proof = select_task(workspace, [path], identity, git_environment=inspection_environment)
                    if not proof.get('gate') or canonical(proof['gate']['path']) != canonical(gate['path']):
                        continue
                    if source == 'literal':
                        own_ticket = True; break  # No external body operand.
                    # Match the established no-sensitive-files basename policy,
                    # including credential directories, without guessing prose.
                    sensitive = r'(?:\.env(?:$|\.)|credentials\.json|service-account.*\.json|\.(?:pem|key|p12|pfx)$|id_rsa|id_ed25519|token\.json|\.secrets?$|^\.(?:ssh|aws|gnupg)$)'
                    if any(re.search(sensitive, part, re.I) for part in path.split(os.sep)):
                        continue
                    # A private report operand must retain physical provenance
                    # under data/, including each of its directory operands.
                    # System aliases above data/ (such as /var on macOS) are
                    # outside this Task boundary and do not change ownership.
                    parent, linked = os.sep, False
                    for part in body.split(os.sep)[1:-1]:
                        prefix = os.path.join(parent, part)
                        if os.path.islink(prefix) and (_within(canonical(parent), private) or _within(canonical(prefix), private)):
                            linked = True; break
                        parent = prefix
                    if linked:
                        continue
                    try:
                        if not stat.S_ISREG(os.lstat(body).st_mode):
                            continue  # A symlink is not the report operand.
                        fd = os.open(body, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
                        with os.fdopen(fd, 'rb') as stream:
                            info = os.fstat(stream.fileno())
                            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 1024 * 1024:
                                continue
                            content = stream.read(1024 * 1024 + 1)
                        if len(content) > 1024 * 1024 or b'\0' in content:
                            continue
                        content.decode('utf-8')
                    except (OSError, ValueError, UnicodeError):
                        continue
                    own_ticket = True; break
            if not actual or not (verified_scope and actual in allowed or own_ticket):
                matched = False; break
        if matched:
            owners.append(gate)
    if len(owners) != 1:
        return deny('one unambiguous own Task with actual repository scope or its canonical ticket is required; non-Git canonical issue reports require a literal --repo/canonical URL and a literal body or scoped own-session data text body file; do not borrow cwd for another remote repository')
    return {'gate': owners[0], 'error': ''}


def select_review_task(workspace: str, shape: dict, cwd: str, command: str = '') -> dict:
    """A review write uses the existing own-task grant, never cwd authority."""
    def deny(message):
        return {'gate': None, 'error': 'GitHub review scope: ' + message}
    if not session_id_from_env(): return deny('verified current-session identity required')
    binding = shape.get('binding') or task_binding()
    if shape.get('binding') and task_binding() and binding != task_binding():
        return deny('conflicting explicit task bindings')
    if (os.environ.get('GH_HOST') or 'github.com') != 'github.com' or os.environ.get('GH_REPO'):
        return deny('ambient GitHub host/repository override unsupported')
    if len(shape['review_actions']) != 1:
        return deny('one bounded review operation per invocation required')
    target = shape['review_actions'][0]
    approval = target['kind'] == 'approve-pr'
    if (not approval and not binding and not shape.get('paths')
            and not any(shape.get(key) for key in ('remote_hosts', 'remote_repos', 'remote_actions',
                                                    'metadata_posts', 'task_mutations'))
            and session_task_unbound(workspace)):
        # Task-specific scope (#1913): no Task in this session means no review
        # grant to enforce. Approval keeps its operator-installed actor grant.
        return {'gate': None, 'error': '', 'task_gate_absent': True}
    if approval and (not binding or shape.get('paths') or shape.get('remote_repos') or shape.get('remote_hosts')
                     or shape.get('metadata_posts') or shape.get('task_mutations')):
        return deny('approval needs one literal action and explicit own Task binding')
    if approval:
        from task_actions import github_pr_approval, shell_tokens
        try:
            tokens = shell_tokens(command)
            if (tokens and tokens[0][0].startswith('CCP_TASK_ID=') and not any(tokens[0][1:])
                    and tokens[0][0].split('=', 1)[1] == binding):
                tokens = tokens[1:]
            if ('\\' in command or not tokens or any(op or globs for _, op, globs in tokens)
                    or github_pr_approval([word for word, _, _ in tokens]) != target):
                return deny('approval must be a single literal gh command; ambient or inline actor changes are unsupported')
        except ValueError:
            return deny('approval must be a single literal gh command')
    query = ('query($id:ID!){node(id:$id){... on PullRequestReviewThread{'
             'id __typename viewerCanResolve isResolved pullRequest{number body headRefOid '
             'repository{nameWithOwner} closingIssuesReferences(first:100){nodes{number repository{nameWithOwner}}}}}}}')
    try:
        import importlib.util
        import time
        spec = importlib.util.spec_from_file_location('review_reader', os.path.join(os.path.dirname(__file__), 'craft-settings-router.py'))
        runner = importlib.util.module_from_spec(spec); spec.loader.exec_module(runner)
        deadline = time.monotonic() + 3.0

        def read(arguments):
            remaining = deadline - time.monotonic()
            if remaining <= 0: raise ValueError('review identity read deadline exhausted')
            code, output, _ = runner.execute_hook(shlex.join(['gh'] + arguments), b'', dict(os.environ), remaining)
            if code or len(output.encode()) > 65536: raise ValueError('bounded review identity lookup failed')
            return json.loads(output)

        if target['kind'] == 'resolve-review-thread':
            node = read(['api', 'graphql', '-f', 'query=' + query, '-f', 'id=' + target['thread_id']])['data']['node']
            if (not isinstance(node, dict) or node.get('__typename') != 'PullRequestReviewThread'
                    or node.get('id') != target['thread_id'] or node.get('viewerCanResolve') is not True):
                return deny('thread identity or current resolution permission does not match')
            pr = node['pullRequest']
        elif approval:
            repository, number = target['repository'], target['number']
            owner, name = repository.split('/')
            approval_query = ('query($owner:String!,$name:String!,$pr:Int!){viewer{login} repository(owner:$owner,name:$name){pullRequest(number:$pr){number body headRefOid state isDraft author{login} repository{nameWithOwner} closingIssuesReferences(first:100){nodes{number repository{nameWithOwner}}}}}}')
            response = read(['api', 'graphql', '-f', 'query=' + approval_query, '-f', 'owner=' + owner, '-f', 'name=' + name, '-F', 'pr=' + str(number)])
            if response.get('errors'):
                return deny('GitHub approval identity lookup returned errors')
            info = response['data']
            pr = info['repository']['pullRequest']
            actor = info['viewer']['login']
            author = pr['author']['login']
            from github_pr_policy import operator_pr_grant
            if (pr.get('state') != 'OPEN' or pr.get('isDraft') is not False
                    or pr.get('headRefOid') != target['head'] or actor.casefold() == author.casefold()
                    or not operator_pr_grant(repository, actor, author)):
                return deny('approval requires an open ready PR, exact current head, distinct review actor and operator-installed repo/actor/author grant')
        else:
            repository, number = target['repository'], target['number']
            comment = read(['api', 'repos/' + repository + '/pulls/comments/' + str(target['comment_id'])])
            if not isinstance(comment, dict) or type(comment.get('id')) is not int or comment['id'] != target['comment_id']:
                return deny('actual review comment identity differs')
            url = comment.get('pull_request_url')
            link = re.fullmatch(r'https://api\.github\.com/repos/([^/]+/[^/]+)/pulls/([1-9][0-9]*)', url) if isinstance(url, str) else None
            if not link or link[1].casefold() != repository.casefold() or int(link[2]) != number:
                return deny('actual review comment does not belong to the declared repository/PR')
            owner, name = repository.split('/')
            query = ('query($owner:String!,$name:String!,$pr:Int!){repository(owner:$owner,name:$name){pullRequest(number:$pr){'
                     'number body headRefOid repository{nameWithOwner} closingIssuesReferences(first:100){nodes{number repository{nameWithOwner}}}}}}')
            pr = read(['api', 'graphql', '-f', 'query=' + query, '-f', 'owner=' + owner,
                       '-f', 'name=' + name, '-F', 'pr=' + str(number)])['data']['repository']['pullRequest']
        if not isinstance(pr, dict): return deny('missing PR identity')
        repository = pr['repository']['nameWithOwner']
        if (not isinstance(repository, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+', repository)
                or type(pr['number']) is not int or pr['number'] < 1):
            return deny('invalid thread repository/PR identity')
        if target['kind'] in {'reply-review-comment', 'approve-pr'} and (repository.casefold() != target['repository'].casefold() or pr['number'] != target['number']):
            return deny('actual PR identity differs from the reply target')
        tickets = {repository.lower() + '#' + str(pr['number'])}
        links = pr.get('closingIssuesReferences', {})
        if not isinstance(links, dict) or not isinstance(links.get('nodes'), list) or len(links['nodes']) > 100:
            return deny('invalid bounded linked-ticket evidence')
        for issue in links['nodes']:
            if not isinstance(issue, dict) or not isinstance(issue.get('repository'), dict):
                return deny('malformed linked-ticket identity')
            owner = issue['repository'].get('nameWithOwner')
            if (not isinstance(owner, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+', owner)
                    or type(issue.get('number')) is not int or issue['number'] < 1):
                return deny('malformed linked-ticket identity')
            tickets.add(owner.lower() + '#' + str(issue['number']))
        body = pr.get('body')
        if body is None: body = ''
        if not isinstance(body, str): return deny('uninspectable actual PR body')
        owners = []
        for gate in _session_thinks(workspace):
            data = gate['data']; value = data.get('ticket') or data.get('task_id', '')
            match = re.fullmatch(r'([A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+)#([1-9][0-9]*)', value) if isinstance(value, str) else None
            if not match: continue
            if value.lower() not in tickets and not github_ticket_reference(body, int(match[2]), match[1],
                                                                            kind='reference', source_repo=repository):
                continue
            alias = data.get('task_id', '')
            if isinstance(alias, str) and re.fullmatch(r'[^/\s]+/[^#\s]+#[1-9][0-9]*', alias) and alias.lower() != value.lower():
                return deny('conflicting canonical ticket/task_id')
            if not binding or task_identity(data) == binding: owners.append(gate)
        if len(owners) != 1: return deny('one unambiguous own task bound to this PR or its linked ticket required')
        gate = owners[0]; data = gate['data']; role = str(data.get('role', '')).lower()
        if approval:
            if (data.get('status') not in {'reviewing', 'verifying', 'implementing'}
                    or role not in {'reviewer', 'review-only'}
                    or not isinstance(data.get('authorized_by'), str) or not data['authorized_by'].strip()
                    or data.get('review_head') != target['head']):
                return deny('approval needs the explicit authorized review Task with its exact review_head')
            return {'gate': gate, 'review_target': {'repository': repository, 'number': pr['number'],
                                                   'operation': 'approve-pr', 'head': target['head']}, 'error': ''}
        if re.search(r'read.only|review.only', role) or role == 'reviewer':
            return deny('read-only/review-only assignment cannot post or resolve without its existing comment-only grant')
        status = data.get('status')
        if status != 'implementing' and not (status in {'reviewing', 'verifying'} and role == 'comment-only'
                                               and isinstance(data.get('authorized_by'), str) and data['authorized_by'].strip()):
            return deny('existing author or explicit comment-only review grant required; planned/read-only work is insufficient')
        return {'gate': gate, 'review_target': {'repository': repository, 'number': pr['number'],
                                               'operation': target['kind']}, 'error': ''}
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ImportError) as error:
        return deny('cannot verify actual thread/PR/task binding: ' + str(error))


def project_policy() -> list:
    """Fixed installed policy, owned and delivered with the hook source."""
    path = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'github-project-policy.json'))
    if canonical(path) != path:
        raise ValueError('standing policy must be a regular installed file, not a symlink')
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('duplicate standing policy key: ' + key)
            result[key] = value
        return result
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    with os.fdopen(fd, encoding='utf-8') as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size > 65536:
            raise ValueError('standing policy must be a bounded regular installed file')
        data = json.loads(source.read(65537), object_pairs_hook=unique)
    if not isinstance(data, dict) or set(data) != {'schema_version', 'grants'} or type(data['schema_version']) is not int or data['schema_version'] != 1 or not isinstance(data['grants'], list):
        raise ValueError('invalid GitHub project standing policy schema')
    fields = {'host', 'owner', 'project', 'operation', 'issue_owner', 'issue_binding', 'authority_source'}
    seen = set()
    for grant in data['grants']:
        extra = {'field_name', 'field_type', 'values'} if isinstance(grant, dict) and grant.get('operation') == 'item-edit' else set()
        declared = isinstance(grant, dict) and grant.get('issue_binding') == 'current-task-or-declared-targets'
        if declared:
            extra |= {'declared_issue_repositories'}
        if not isinstance(grant, dict) or set(grant) != fields | extra:
            raise ValueError('invalid GitHub project standing grant fields')
        if (grant['host'] != 'github.com' or grant['operation'] not in {'item-add', 'item-edit'}
                or grant['issue_binding'] not in {'current-task-ticket', 'current-task-or-declared-targets'}
                or type(grant['project']) is not int or grant['project'] < 1
                or any(not isinstance(grant[k], str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]*', grant[k]) for k in ('owner', 'issue_owner'))
                or not isinstance(grant['authority_source'], str) or not grant['authority_source'].strip()):
            raise ValueError('invalid GitHub project standing grant values')
        if declared:
            repositories = grant['declared_issue_repositories']
            if (grant['operation'] != 'item-add' or not isinstance(repositories, list) or not repositories
                    or any(not isinstance(repo, str) or not re.fullmatch(re.escape(grant['issue_owner']) + r'/[A-Za-z0-9_.-]+', repo, re.I) for repo in repositories)
                    or len({repo.lower() for repo in repositories}) != len(repositories)):
                raise ValueError('declared project targets require an item-add repository allowlist')
        if grant['operation'] == 'item-edit' and (grant['field_name'] != 'Status' or grant['field_type'] != 'SINGLE_SELECT'
                      or not isinstance(grant['values'], list) or not grant['values']
                      or any(v not in ('In Progress', 'In Review', 'Done') for v in grant['values'])
                      or len(set(grant['values'])) != len(grant['values'])):
            raise ValueError('item-edit grant is limited to Status In Progress/In Review/Done')
        key = (grant['host'], grant['owner'].lower(), grant['project'], grant['issue_owner'].lower(), grant['operation'])
        if key in seen:
            raise ValueError('ambiguous duplicate GitHub project standing grants')
        seen.add(key)
    return data['grants']


def select_project_task(workspace: str, shape: dict) -> dict:
    """Installed policy narrows to one own Task and its exact issue/board target."""
    def deny(message):
        return {'gate': None, 'error': 'GitHub project remote scope: ' + message}
    if not session_id_from_env():
        return deny('restore the current-session task identity; filesystem scope cannot supply remote authority.')
    binding = shape.get('binding') or task_binding()
    if shape.get('binding') and task_binding() and shape['binding'] != task_binding():
        return deny('conflicting explicit task bindings.')
    if (os.environ.get('GH_HOST') or 'github.com').lower() != 'github.com' or os.environ.get('GH_REPO'):
        return deny('ambient GH_HOST/GH_REPO overrides do not match the literal scoped operation.')
    try:
        grants = project_policy()
    except (OSError, ValueError, TypeError) as exc:
        return deny('cannot validate installed standing policy: ' + str(exc))
    if any(t['operation'] == 'item-edit' for t in shape['remote_actions']) and len(shape['remote_actions']) != 1:
        return deny('split Status edits from other remote mutations; one bounded live lookup per invocation.')
    selected = []
    for target in shape['remote_actions']:
        if target['operation'] == 'item-edit':
            if not any(g['operation'] == 'item-edit' for g in grants):
                return deny('installed standing policy has no Status item-edit grant.')
            try:
                import importlib.util
                spec = importlib.util.spec_from_file_location('github_status', os.path.join(os.path.dirname(__file__), 'github-project-status.py'))
                module = importlib.util.module_from_spec(spec)
                sys.dont_write_bytecode = True
                spec.loader.exec_module(module)
                target = module.verify(target, grants)
            except (OSError, ValueError, TypeError) as error:
                return deny('cannot verify live Status membership: ' + str(error))
        matching = [g for g in grants if g['host'] == target['host'] and g['operation'] == target['operation']
                    and g['project'] == target['project'] and g['owner'].lower() == target['owner'].lower()
                    and g['issue_owner'].lower() == target['issue_owner'].lower()]
        if not matching:
            return deny('installed standing policy does not grant this owner/project/issue-owner operation; task fields cannot grant it.')
        ticket = f"{target['issue_owner']}/{target['repository']}#{target['issue']}".lower()
        owners = []
        for gate in _session_thinks(workspace):
            value = gate['data'].get('ticket') or gate['data'].get('task_id', '')
            if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+#[1-9][0-9]*', value):
                continue
            if binding and task_identity(gate['data']) != binding:
                continue
            own_ticket = value.lower() == ticket
            declared_target = False
            repository = target['issue_owner'] + '/' + target['repository']
            if (binding and target['operation'] == 'item-add'
                    and any(g['issue_binding'] == 'current-task-or-declared-targets'
                            and repository.lower() in {r.lower() for r in g['declared_issue_repositories']} for g in matching)):
                claims = gate['data'].get('github_project_targets', [])
                if isinstance(claims, list):
                    expected = dict(owner=target['owner'], project=target['project'], repository=repository,
                                    issue=target['issue'], operation='item-add')
                    for claim in claims:
                        if (isinstance(claim, dict) and set(claim) == set(expected)
                                and type(claim['project']) is int and type(claim['issue']) is int
                                and claim == expected):
                            declared_target = True
            if own_ticket or declared_target:
                alias = gate['data'].get('task_id', '')
                if (isinstance(alias, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+#[1-9][0-9]*', alias)
                        and alias.lower() != value.lower()):
                    return deny('conflicting canonical issue in ticket and task_id; repair the owning task identity.')
                owners.append(gate)
        if len(owners) != 1:
            return deny('requires one unambiguous current-session task with canonical ticket or task_id=' + ticket + '; a parent, slug or local scope is insufficient.')
        gate = owners[0]
        if gate['data'].get('status') != 'implementing':
            return deny('the owning task must be implementing; no remote authority from another lifecycle status.')
        selected.append(gate)
    if len({canonical(g['path']) for g in selected}) != 1:
        return deny('remote mutations span different tasks; split the action.')
    return {'gate': selected[0], 'error': '', 'task': task_identity(selected[0]['data'])}


TIER_ORDER = {"A": 0, "B": 1, "C": 2}


def _git_lines(repo: str, *args: str, clean_env: bool = False) -> Optional[list]:
    """Return Git lines, or None when Git cannot establish the requested listing.

    clean_env applies the established physical-inspection scrub (#1152): an
    ambient GIT_DIR/GIT_WORK_TREE or config injection cannot answer for a
    different repository, while global/system safe.directory trust is kept.
    The default (None) keeps ordinary Git action semantics unchanged."""
    env = _metadata_git_environment() if clean_env else None
    try:
        out = subprocess.run(["git", "-C", repo, *args], capture_output=True, text=True, timeout=10, env=env)
    except (OSError, subprocess.SubprocessError):
        return None
    return [l for l in out.stdout.split("\0" if "-z" in args else "\n") if l] if out.returncode == 0 else None


def _lone_git_commit(command: str) -> bool:
    """A single `git [-C dir] commit ...` with no other shell command. Quoted
    text (a `fix(hooks): a -> b` message) is not an operator (#1092 review)."""
    if not command:
        return False
    from task_actions import shell_tokens, UnknownShape
    try:
        tokens = shell_tokens(command)
    except UnknownShape:
        return False
    if any(is_op for _, is_op, _ in tokens):
        return False
    words = [t for t, _, _ in tokens]
    i = 1
    while i + 1 < len(words) and words[i] in {"-C", "-c"}:
        i += 2
    return bool(words) and words[0] == "git" and i < len(words) and words[i] == "commit"


def _named_git_add_targets(command: str, cwd: str, repo_root: str) -> Optional[list]:
    """Risk targets for a lone, explicit named-file staging operation.

    This never selects task ownership. Unproved shapes retain the ordinary
    repository-wide risk calculation, including directories and missing files.
    """
    from task_actions import shell_tokens, UnknownShape
    from git_command import prefix
    try:
        tokens = shell_tokens(command)
        if any(operator or globs for _, operator, globs in tokens):
            return None
        words = [word for word, _, _ in tokens]
        if words and words[0].startswith('CCP_TASK_ID='):
            words = words[1:]
        if not words or words[0] != 'git':
            return None
        # Restrict dispatch before reusing the shared normalizer: aliases and
        # configuration overrides are not part of this named-file exception.
        rest = words[1:]
        while rest and rest[0].startswith('-'):
            if rest[0] == '-C' and len(rest) > 1:
                rest = rest[2:]
            elif rest[0].startswith('-C') and len(rest[0]) > 2:
                rest = rest[1:]
            elif rest[0] in {'--no-pager', '--no-optional-locks'}:
                rest = rest[1:]
            else:
                return None
        if not rest or rest[0] != 'add':
            return None
        operation = prefix(words, cwd)
        if not operation or operation['config'] or operation['args'][0] != 'add':
            return None
        targets, terminated = [], False
        allowed = {'-f', '--force', '-v', '--verbose', '-u', '--update', '-A', '--all'}
        for word in operation['args'][1:]:
            if not terminated and word == '--':
                terminated = True
                continue
            if not terminated and word.startswith('-'):
                if word not in allowed:
                    return None
                continue
            if not word or word.startswith(':') or any(c in word for c in '*?[\n\r\0'):
                return None
            lexical = os.path.abspath(os.path.join(operation['cwd'], word))
            target = canonical(word, operation['cwd'])
            if (target != lexical or not _within(target, repo_root)
                    or not stat.S_ISREG(os.lstat(target).st_mode)):
                return None
            targets.append(os.path.relpath(target, repo_root).replace(os.sep, '/'))
        return sorted(set(targets)) if targets else None
    except (UnknownShape, OSError, subprocess.SubprocessError):
        return None


def _pytest_execution_targets(command: str, cwd: str, repo_root: str) -> Optional[list]:
    """Risk view for bounded task-owned test execution, not a reader certificate.

    Local remote-tracking refs are a checkout risk heuristic, not a server
    freshness proof or an authority grant. Existing Git metadata trust applies.
    """
    from task_actions import shell_tokens, UnknownShape, _options
    try:
        tokens = shell_tokens(command)
    except UnknownShape:
        return None
    while tokens and tokens[0][0].startswith('CCP_TASK_ID=') and not tokens[0][1] and not tokens[0][2]:
        tokens.pop(0)
    effective = canonical(cwd)
    if (len(tokens) >= 3 and tokens[0][0] == 'cd' and tokens[2][0] == '&&'
            and tokens[2][1] and not tokens[1][1] and not tokens[1][2]
            and not tokens[1][0].startswith('-')):
        effective = canonical(tokens[1][0], effective)
        tokens = tokens[3:]
    if not tokens or any(operator or glob for _, operator, glob in tokens):
        return None
    args = [word for word, _, _ in tokens]
    if args[0] == 'pytest':
        arguments = args[1:]
    elif args[:3] == ['python3', '-m', 'pytest'] or args[:3] == ['python', '-m', 'pytest']:
        arguments = args[3:]
    else:
        return None
    if effective != repo_root or os.environ.get('PYTEST_ADDOPTS') or os.environ.get('PYTEST_PLUGINS'):
        return None
    flags = set('-q -qq -v -vv -x -s --collect-only --disable-warnings --strict-markers --strict-config --no-header --no-summary'.split())
    values = set('-k -m --maxfail --tb --color'.split())
    if not _options(arguments, flags=flags, values=values):
        return None
    selectors, literal, index = [], False, 0
    while index < len(arguments):
        word = arguments[index]
        if not literal and word == '--':
            literal = True
        elif not literal and word.startswith('-'):
            if word.partition('=')[0] in values and '=' not in word:
                index += 1
        else:
            selector = word.split('::', 1)[0]
            path = canonical(selector, effective)
            if not _within(path, repo_root) or not os.path.exists(path) or os.path.islink(os.path.join(effective, selector)):
                return None
            relative = os.path.relpath(path, repo_root).replace(os.sep, '/')
            if os.path.isdir(path):
                listed = _git_lines(repo_root, 'ls-files', '--cached', '--others', '-z', '--', relative)
                if listed is None:
                    raise ValueError('cannot list explicit test selector')
                selectors.extend(listed)
            else:
                selectors.append(relative)
        index += 1
    bases = []
    for ref in ('refs/remotes/origin/main', 'refs/remotes/origin/develop'):
        existing = _git_lines(repo_root, 'rev-parse', '--verify', ref)
        if existing is None:
            continue
        common = _git_lines(repo_root, 'merge-base', ref, 'HEAD')
        if common is None or len(common) != 1:
            raise ValueError('cannot resolve protected test-execution baseline')
        bases.append(common[0])
    if not bases:
        raise ValueError('test execution has no canonical remote main/develop baseline')
    base = bases[0]
    for candidate in bases[1:]:
        if _git_lines(repo_root, 'merge-base', '--is-ancestor', base, candidate) is not None:
            base = candidate
        elif _git_lines(repo_root, 'merge-base', '--is-ancestor', candidate, base) is None:
            raise ValueError('test execution has incomparable protected baselines')
    changed = []
    for arguments in (
            ('diff', '--no-ext-diff', '--no-textconv', '--name-only', '-z', '--no-renames', base, 'HEAD'),
            ('diff', '--no-ext-diff', '--no-textconv', '--cached', '--name-only', '-z', '--no-renames'),
            ('diff', '--no-ext-diff', '--no-textconv', '--name-only', '-z', '--no-renames'),
            ('ls-files', '--others', '--exclude-standard', '-z')):
        paths = _git_lines(repo_root, *arguments)
        if paths is None:
            raise ValueError('cannot enumerate changed test-execution paths')
        changed.extend(paths)
    return sorted(set(changed + selectors))


def _worktree_materialization_targets(command: str, cwd: str, repo_root: str) -> Optional[list]:
    """Risk of a bounded new checkout, not authority to create it or its branch.

    Task selection still owns every source/destination path, and the operation
    guard still owns develop provenance. Unchanged source-tree files are not
    authored changes merely because Git materializes them in an assigned path.
    """
    from task_actions import shell_tokens, UnknownShape
    from git_command import prefix
    try:
        tokens = shell_tokens(command)
        if tokens and tokens[0][0].startswith('CCP_TASK_ID=') and not tokens[0][1] and not tokens[0][2]:
            tokens = tokens[1:]
        if not tokens or any(operator or glob for _, operator, glob in tokens):
            return None
        words = [word for word, _, _ in tokens]
        if words[0] != 'git':
            return None
        rest = words[1:]
        while rest and rest[0].startswith('-'):
            if rest[0] == '-C' and len(rest) > 1:
                rest = rest[2:]
            elif rest[0].startswith('-C') and len(rest[0]) > 2:
                rest = rest[1:]
            elif rest[0] in {'--no-pager', '--no-optional-locks'}:
                rest = rest[1:]
            else:
                return None
        if rest[:2] != ['worktree', 'add']:
            return None
        operation = prefix(words, cwd)
        if not operation or operation['config'] or operation['args'][:2] != ['worktree', 'add']:
            return None
        operands, branch, detached, literal = [], None, False, False
        options = iter(operation['args'][2:])
        for word in options:
            if not literal and word == '--':
                literal = True
            elif not literal and word == '-b':
                if branch is not None:
                    return None
                branch = next(options, '')
                if not branch or branch.startswith('-'):
                    return None
            elif not literal and word in {'--detach', '-d'}:
                detached = True
            elif not literal and word in {'-q', '--quiet', '--no-checkout'}:
                continue
            elif not literal and word.startswith('-'):
                return None  # No force/reset, configuration or unknown options.
            else:
                operands.append(word)
        if len(operands) != 2 or branch and detached:
            return None
        source_root = _git_lines(operation['cwd'], 'rev-parse', '--show-toplevel')
        if source_root is None:
            raise ValueError('cannot resolve worktree materialization repository')
        if source_root != [repo_root]:
            return None
        destination = canonical(operands[0], operation['cwd'])
        if os.path.lexists(destination):
            return None  # Existing destinations retain conservative assessment.
        source = operands[1]
        if source.startswith('-'):
            return None
        head = _git_lines(repo_root, 'rev-parse', '--verify', source + '^{commit}')
        if head is None or len(head) != 1:
            raise ValueError('cannot resolve worktree materialization source')
        # Offline known develop is sufficient; no network or new permission is
        # introduced by this risk view. Missing Git evidence is never empty risk.
        baseline_ref = None
        for ref in ('refs/remotes/origin/develop', 'refs/heads/develop'):
            if _git_lines(repo_root, 'rev-parse', '--verify', ref + '^{commit}'):
                baseline_ref = ref
                break
        if baseline_ref is None:
            raise ValueError('worktree materialization has no proven develop baseline')
        changed = []
        current = _git_lines(repo_root, 'rev-parse', '--verify', 'HEAD^{commit}')
        if current is None or len(current) != 1:
            raise ValueError('cannot resolve current worktree revision')
        for revision in set(head + current):
            baseline = _git_lines(repo_root, 'merge-base', baseline_ref, revision)
            if baseline is None or len(baseline) != 1:
                raise ValueError('worktree materialization has no comparable develop baseline')
            listed = _git_lines(repo_root, 'diff', '--no-ext-diff', '--no-textconv',
                                '--name-only', '-z', '--no-renames', baseline[0], revision)
            if listed is None:
                raise ValueError('cannot enumerate committed worktree materialization changes')
            changed.extend(listed)
        for arguments in (
                ('diff', '--no-ext-diff', '--no-textconv', '--cached', '--name-only', '-z', '--no-renames'),
                ('diff', '--no-ext-diff', '--no-textconv', '--name-only', '-z', '--no-renames'),
                ('ls-files', '--others', '--exclude-standard', '-z')):
            listed = _git_lines(repo_root, *arguments)
            if listed is None:
                raise ValueError('cannot enumerate worktree materialization changes')
            changed.extend(listed)
        if _within(destination, repo_root):
            # A newly created checkout *inside* a critical directory is still a
            # critical target, independent of the checked-out files' contents.
            changed.append(os.path.relpath(destination, repo_root).replace(os.sep, '/') + '/__any__')
        return sorted(set(changed))
    except (UnknownShape, OSError, subprocess.SubprocessError):
        return None


def _outside_git(path: str) -> bool:
    """True only when Git positively reports that `path` (or its nearest existing
    ancestor) lies outside every repository (#1152). Any other outcome is False,
    so classification keeps its strict result: ownership errors, filesystem-
    boundary stops, a missing git executable and inherited GIT_* overrides never
    count as proof."""
    probe = os.path.realpath(path)
    # Any .git entry (directory or gitdir file, even a dangling one) on the path
    # or above it means "not proven outside Git": a dangling `gitdir:` file makes
    # Git print "not a git repository: (null)" for a path inside a repository.
    walk = probe
    while True:
        if os.path.lexists(os.path.join(walk, ".git")):
            return False
        parent = os.path.dirname(walk)
        if parent == walk:
            break
        walk = parent
    while not os.path.isdir(probe):
        parent = os.path.dirname(probe)
        if parent == probe:
            return False
        probe = parent
    # The established copied inspection environment (location/config-injection
    # overrides removed, global/system safe.directory trust kept), with stable
    # diagnostics. Discovery limits cannot fake the result: the .git ancestor
    # walk above already refuses any path under a discoverable repository.
    env = _metadata_git_environment()
    env["LC_ALL"] = "C"
    try:
        out = subprocess.run(["git", "-C", probe, "rev-parse", "--git-dir"],
                             capture_output=True, text=True, timeout=10, env=env)
    except (OSError, subprocess.SubprocessError):
        return False
    # Only Git's discovery message counts, never other "not a git repository" forms.
    return (out.returncode == 128
            and "not a git repository (or any of the parent directories)" in out.stderr
            and "filesystem boundary" not in out.stderr)


_NESTED_GIT_WALK_LIMIT = 20000


def _nested_git(path: str, root: str) -> bool:
    """True when a .git entry sits between `path` and `root` (inclusive) or,
    for a directory target, anywhere beneath it (#1152). Such content belongs
    to a nested repository and needs its own clone-rooted gate. A walk that
    cannot finish within the bound counts as nested."""
    probe = os.path.realpath(path)
    stop = os.path.realpath(root)
    walk = probe
    while True:
        if os.path.lexists(os.path.join(walk, ".git")):
            return True
        if walk == stop or os.path.dirname(walk) == walk:
            break
        walk = os.path.dirname(walk)
    if os.path.isdir(probe) and not os.path.islink(probe):
        seen = 0
        for _dir, dirs, files in os.walk(probe):
            seen += len(dirs) + len(files)
            if ".git" in dirs or ".git" in files or seen > _NESTED_GIT_WALK_LIMIT:
                return True
    return False


def select_issue_task_mutation(workspace: str, shape: dict) -> dict:
    """Authorize issue close/reopen only for the explicitly bound issue Task."""
    def deny(message):
        return {'gate': None, 'error': 'GitHub issue Task scope: ' + message}
    if not session_id_from_env():
        return deny('verified current-session identity required.')
    binding = shape.get('binding') or task_binding()
    if shape.get('binding') and task_binding() and shape['binding'] != task_binding():
        return deny('conflicting explicit Task bindings.')
    if ((os.environ.get('GH_HOST') or 'github.com').casefold() != 'github.com'
            or os.environ.get('GH_REPO')):
        return deny('ambient GH_HOST/GH_REPO overrides are not supported for issue state changes.')
    mutations = shape.get('task_mutations', [])
    if len(mutations) != 1:
        return deny('one literal issue state change per invocation is required.')
    if not binding and session_task_unbound(workspace):
        # Task-specific scope (#1913): no Task in this session, nothing to bind.
        return {'gate': None, 'error': '', 'task_gate_absent': True}
    if not binding:
        return deny('select the exact issue Task before changing its state.')
    target = mutations[0]
    owners = [gate for gate in _session_thinks(workspace)
              if task_identity(gate['data']) == binding]
    if len(owners) != 1:
        return deny('one unambiguous current-session Task is required.')
    gate = owners[0]
    data = gate['data']
    ticket = data.get('ticket') or data.get('task_id', '')
    match = re.fullmatch(r'([A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+)#([1-9][0-9]*)', ticket) if isinstance(ticket, str) else None
    if not match or int(match[2]) != target['issue']:
        return deny('the issue number must match the bound Task ticket.')
    if target.get('repository') and target['repository'] != match[1].casefold():
        return deny('the explicit repository must match the bound Task ticket.')
    if data.get('status') != 'implementing':
        return deny('the bound Task must be implementing.')
    role = str(data.get('role', '')).casefold()
    if re.search(r'read.only|review.only', role) or role in {'reviewer', 'comment-only'}:
        return deny('the bound Task role does not authorize issue state changes.')
    return {'gate': gate, 'error': '', 'remote_only_authorized': True,
            'task_mutation': {'repository': match[1].casefold(), 'issue': target['issue'],
                              'operation': target['operation']}}


def select_pr_task_mutation(workspace: str, shape: dict, command: str = '', cwd: str = '') -> dict:
    """Route PR lifecycle and merge writes through the selected Task."""
    def deny(message):
        return {'gate': None, 'error': 'GitHub PR Task scope: ' + message}
    if not session_id_from_env():
        return deny('verified current-session identity required.')
    binding = shape.get('binding') or task_binding()
    if shape.get('binding') and task_binding() and shape['binding'] != task_binding():
        return deny('conflicting explicit Task bindings.')
    if (os.environ.get('GH_HOST') or 'github.com').casefold() != 'github.com' or os.environ.get('GH_REPO'):
        return deny('ambient GH_HOST/GH_REPO overrides are unsupported.')
    mutations = shape.get('task_mutations', [])
    if len(mutations) != 1:
        return deny('one literal PR operation is required.')
    target = mutations[0]
    # The typed parser owns option normalization, including clustered aliases.
    deletes_branch = target.get('delete_branch', False)
    if (target['operation'] != 'merge' and not deletes_branch
            and not binding and session_task_unbound(workspace)):
        # Task-specific scope (#1913): marking ready, closing or reopening a
        # PR from a session with no Task has no Task scope to enforce. Merges
        # keep the queue or head-pinned Task route: that proof binds the
        # reviewed head and refuses --admin outside a Task worktree.
        return {'gate': None, 'error': '', 'task_gate_absent': True}
    if target['operation'] == 'merge' and not binding and session_task_unbound(workspace):
        # No Task: fresh GitHub state for the pinned head is the authority (#1943).
        try:
            import importlib.util
            spec = importlib.util.spec_from_file_location('merge_queue_ready', os.path.join(os.path.dirname(__file__), 'github-merge-queue.py'))
            queue = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(queue)
            return {'gate': None, 'error': '', 'remote_only_authorized': True,
                    'ready_merge': queue.ready_merge(queue.parse(command), cwd or os.getcwd())}
        except (OSError, ValueError, TypeError, KeyError, AttributeError, IndexError, ImportError, SyntaxError,
                subprocess.SubprocessError) as error:
            return deny(str(error) + '. When that is resolved, use: gh pr merge ' + str(target['issue'])
                        + ' --repo OWNER/REPO --merge --match-head-commit FULL_HEAD_SHA')
    if not binding:
        return deny('select the exact Task before changing a pull request.')
    owners = [gate for gate in _session_thinks(workspace)
              if task_identity(gate['data']) == binding]
    if len(owners) != 1:
        return deny('one unambiguous current-session Task is required.')
    gate = owners[0]
    data = gate['data']
    # Marking ready and merging follow implementation; a Task already in its
    # verifying phase still owns its PR (#1913).
    if data.get('status') not in {'implementing', 'verifying'}:
        return deny('the selected Task must be implementing or verifying.')
    role = str(data.get('role', '')).casefold()
    if re.search(r'read.only|review.only', role) or role in {'reviewer', 'observer', 'comment-only'}:
        return deny('the selected Task role does not authorize PR state changes.')
    if target['operation'] in {'ready', 'close'}:
        helper = os.path.join(os.path.dirname(__file__), 'github-mechanical-completion.py')
        try:
            proof = subprocess.run([sys.executable, helper, command, cwd or os.getcwd()],
                                   capture_output=True, text=True, timeout=10)
        except (OSError, subprocess.SubprocessError) as error:
            return deny('mechanical PR relationship proof could not run: ' + str(error))
        if proof.returncode:
            reason = (proof.stderr or proof.stdout or 'mechanical PR relationship proof failed').strip()
            return deny(reason[:800])
    root = data.get('repo_root')
    if not isinstance(root, str) or not os.path.isabs(root):
        return deny('the selected Task needs its exact repository root.')
    prefixed_merge = target['operation'] == 'merge' and re.match(r'^\s*cd\s', command)
    if prefixed_merge and _task_merge_git_redirect():
        return deny('ambient Git repository/config redirects are unsupported for literal Task worktree merges.')
    git_environment = _metadata_git_environment() if prefixed_merge else None
    origin = _git_origin(canonical(root), git_environment=git_environment)
    match = re.search(r'(?:github\.com[:/])([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?$', origin, re.I)
    if not match:
        return deny('the selected Task repository origin is not a canonical GitHub repository.')
    repository = match[1].casefold()
    if target['operation'] not in {'ready', 'close'}:
        effective_cwd = canonical(cwd or os.getcwd())
        if prefixed_merge:
            try:
                import importlib.util
                spec = importlib.util.spec_from_file_location('merge_queue_task_cwd', os.path.join(os.path.dirname(__file__), 'github-merge-queue.py'))
                queue = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(queue)
                pinned = queue.parse(command)
                prefix = pinned.get('task_cwd') if pinned else None
                if not prefix:
                    return deny('unsupported pinned merge command after cd. Expected: cd <worktree> && '
                                'CCP_TASK_ID=<task> gh pr merge <number> --repo <owner/repo> '
                                '--merge --match-head-commit <full-head-sha>.')
                if prefix != canonical(prefix) or prefix != canonical(root):
                    return deny('literal pinned merge cd must select the exact physical bound Task worktree.')
                if _toplevel(prefix, git_environment=git_environment) != prefix:
                    return deny('literal pinned merge cd is not the bound Git worktree root.')
                effective_cwd = prefix
            except (OSError, ValueError, TypeError, KeyError, ImportError, SyntaxError, subprocess.SubprocessError):
                return deny('literal pinned merge Task worktree proof failed.')
        cwd_origin = _git_origin(effective_cwd, git_environment=git_environment)
        cwd_match = re.search(r'(?:github\.com[:/])([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?$', cwd_origin, re.I)
        if not cwd_match or cwd_match[1].casefold() != repository:
            return deny('the current checkout does not resolve to the selected Task repository.')
    if (target['operation'] not in {'ready', 'close'}
            and target.get('repository') and target['repository'].casefold() != repository):
        return deny('the PR repository does not match the selected Task repository.')
    return {'gate': gate, 'error': '', 'remote_only_authorized': True,
            'task_mutation': {'repository': repository, 'issue': target['issue'],
                              'operation': target['operation']}}


def task_tier(gate: dict, paths: list, command: str = "", cwd: str = "", *, scratch_root: str = "") -> dict:
    """Effective review tier for this mutation (#1086): the higher of the gate's
    declared `tier` and the floor bin/review-risk.py computes for the targets.

    A target the shape analysis records as a directory or the repository
    toplevel (tree-wide commands: rm -r, cp -r, git apply/merge/pull/reset,
    scripts) is classified by the tracked files under it plus a probe path
    inside it, so `rm -rf hooks/bash` is C wherever hooks/bash holds Tier C
    files. A lone `git commit` is classified by the staged and modified files
    it can record. A lone explicit named-file git add uses those files for
    risk while retaining repository ownership. A declared lower tier never
    wins; a missing classifier,
    policy, repo_root or git listing fails closed to C. Bounded root pytest
    uses its branch/working delta and selectors, with at least B; normal task
    ownership and scope requirements still apply."""
    declared = str(gate.get("tier") or gate.get("review_tier") or "").strip().upper()
    declared = declared if declared in TIER_ORDER else ""
    root = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
    floor, reasons = "C", []
    try:
        import importlib.util
        spec = importlib.util.spec_from_file_location("review_risk", os.path.join(root, "bin", "review-risk.py"))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        with open(os.path.join(root, "catalog", "review-risk-policy.json")) as fh:
            policy = json.load(fh)
        repo_root = os.path.realpath(gate["repo_root"]) if gate.get("repo_root") else ""
        if not repo_root:
            raise ValueError("gate has no repo_root")
        rel = []
        worktree_targets = _worktree_materialization_targets(command, cwd or repo_root, repo_root)
        pytest_targets = (_pytest_execution_targets(command, cwd or repo_root, repo_root)
                          if any(os.path.realpath(p) == repo_root for p in paths) else None)
        # A lone commit records only staged/modified files: its other operands
        # (message words such as "docs: a/b") are not targets. Only when the
        # repository itself is a target, so the staged set is what gets classified.
        lone_commit = _lone_git_commit(command) and any(os.path.realpath(p) == repo_root for p in paths)
        named_add = _named_git_add_targets(command, cwd or repo_root, repo_root)
        scratch = []
        # #1152: the cwd that the action parser substitutes for writes it cannot
        # model is "unknown writes", never scratch content. Derived here from the
        # same command so the caller seam stays unchanged; if it cannot be
        # derived, no target gets the scratch floor.
        fallback = set()
        if scratch_root:
            try:
                fallback_shape = action(command, cwd) if command else {}
                fallback = (None if fallback_shape.get("error") else
                            {os.path.realpath(x) for x in fallback_shape.get("fallback_paths", [])})
            except Exception:
                fallback = None
        for p in paths:
            if worktree_targets is not None:
                continue  # All paths already passed own-Task scope selection.
            rp = os.path.realpath(p)
            if lone_commit and rp != repo_root:
                continue
            if not (rp == repo_root or rp.startswith(repo_root + os.sep)):
                raise ValueError("target outside the gate's repo_root")
            r = "" if rp == repo_root else os.path.relpath(rp, repo_root).replace(os.sep, "/")
            if r and scratch_root and _within(rp, scratch_root) and not _within(repo_root, scratch_root):
                # #1152: an explicit, untracked target in the host-bound
                # session's own data/ is scratch (Tier A). Tracked files, clones
                # (whose repo_root lies inside data/) and multiply-linked files
                # keep normal classification. A cwd fallback ("unknown writes")
                # and a path whose own policy class is C are classified normally
                # from the proven-empty listing: never floored, and never
                # escalated just because a non-Git directory cannot be listed.
                # Outside every Git repository nothing can be tracked, but only a
                # positive "not a git repository" for both repo_root and the
                # target proves it; any other listing failure stays strict. The
                # result does not depend on whether the directory exists yet.
                tracked = _git_lines(repo_root, "ls-files", "-z", "--", r, clean_env=True)
                if tracked is None and _outside_git(repo_root) and _outside_git(rp):
                    tracked = []
                if tracked is None:
                    raise ValueError("cannot list files under " + r)
                linked = os.path.lexists(rp) and not os.path.isdir(rp) and os.stat(rp).st_nlink > 1
                if not tracked and not linked:
                    probe = [r, r + "/__any__"]
                    if (fallback is None or rp in fallback or _nested_git(rp, scratch_root)
                            or module.classify(policy, probe)["computed_tier"] == "C"):
                        rel.extend(probe)
                    else:
                        scratch.append(r)
                    continue
            if r == "" and named_add is not None:
                rel.extend(named_add)
            elif r == "" and pytest_targets is not None:
                rel.extend(pytest_targets)
            elif r == "" and lone_commit:
                staged = _git_lines(repo_root, "diff", "--cached", "--name-only", "-z")
                modified = _git_lines(repo_root, "diff", "--name-only", "-z")
                if staged is None or modified is None:
                    raise ValueError("cannot enumerate commit targets")
                rel.extend((staged + modified) or ["(empty commit)"])
            elif r == "" or os.path.isdir(rp):
                files = _git_lines(repo_root, "ls-files", "-z", "--", r or ".")
                if files is None:
                    raise ValueError("cannot list files under " + (r or "the repository"))
                rel.extend(files + [(r + "/" if r else "") + "__any__"])
            else:
                rel.append(r)
        if worktree_targets is not None:
            rel.extend(worktree_targets)
        verdict = module.classify(policy, sorted(set(rel)))
        floor, reasons = verdict["computed_tier"], [x for x in verdict["reasons"] if x.startswith(verdict["computed_tier"])]
        if scratch and floor == "A":
            reasons += [f"A:{s}:own-session data scratch" for s in sorted(set(scratch))]
        if pytest_targets is not None and TIER_ORDER[floor] < TIER_ORDER['B']:
            floor, reasons = 'B', ['B:task-owned test execution']
        if worktree_targets is not None and TIER_ORDER[floor] < TIER_ORDER['B']:
            floor, reasons = 'B', ['B:task-owned worktree materialization']
    except Exception as exc:
        floor, reasons = "C", [f"C:{exc}; failing closed" if isinstance(exc, ValueError)
                               else f"C:review-risk classifier unavailable ({type(exc).__name__}); failing closed"]
    effective = declared if declared and TIER_ORDER[declared] > TIER_ORDER[floor] else floor
    return {"effective": effective, "declared": declared, "floor": floor, "reasons": reasons[:6]}


def _load(path: str) -> Optional[dict]:
    """Return a gate object, or None for missing, unreadable or malformed input."""
    try:
        if not os.path.isfile(path):
            return None
        with open(path) as f:
            data = json.load(f)
        return {"path": path, "data": data} if isinstance(data, dict) else None
    except (OSError, ValueError, TypeError):
        return None


def main():
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--workspace", required=True)
    parser.add_argument("--action-json", action="store_true", help="Classify hook input and resolve task mutation authority")
    parser.add_argument("--write-dir", action="store_true", help="Resolve canonical task write directory")
    parser.add_argument("--repo-root", default="")
    parser.add_argument("--all", action="store_true")
    parser.add_argument("--env-override", default="")
    parser.add_argument("--gate-name", default="think-gate")
    parser.add_argument("--session-id", default="")
    parser.add_argument("--session-value", action="store_true", help="Print resolved runtime session identity without gate lookup")
    parser.add_argument("--session-known", action="store_true", help="Return 1 if a current session id is resolvable, else 0")
    parser.add_argument("--unbound-file-proposal", metavar="CWD", help="Check a standalone develop proposal with a literal quoted file body")
    parser.add_argument("--task-unbound", action="store_true", help="Read a command on stdin; print 1 when no Task is selected for it, else 0 (#1913)")
    parser.add_argument("--session-gate", action="store_true", help="Resolve <gate-name>.json from the current session's own signal dir only, no repo binding (#926)")
    parser.add_argument("--session-scoped", action="store_true", help="With --resolve-many: resolve from the session dir only; no --repo-root required (#926)")
    parser.add_argument("--project", action="store_true", help="Print the project slug for --repo-root (or 'umbrella')")
    parser.add_argument("--project-manifest", action="store_true", help="Print the matching project's descriptor path, or an empty line")
    parser.add_argument(
        "--resolve-many", default="",
        help="Comma-separated gate names; returns name-to-path map",
    )
    args = parser.parse_args()

    if args.session_value:
        print(args.session_id or session_id_from_env())
        return
    if args.action_json:
        try:
            payload = json.loads(os.environ.get("CCP_HOOK_INPUT_JSON", "{}"))
            print(json.dumps(resolve_action(args.workspace, payload)))
        except Exception:
            print(json.dumps({"read_only": False, "gate": None, "error": "Task/action resolution failed closed."}))
        return
    if args.write_dir:
        think = find_gate_for_repo(args.workspace, args.repo_root, session_id=args.session_id) if args.repo_root else find_session_gate(args.workspace, session_id=args.session_id)
        print(write_directory(think, args.workspace, args.session_id) if think else "")
        return
    if args.unbound_file_proposal is not None:
        print("1" if unbound_file_proposal(args.workspace, sys.stdin.read(), args.unbound_file_proposal) else "0")
        return
    if args.task_unbound:
        try:
            print("1" if session_task_unbound(args.workspace, sys.stdin.read()) else "0")
        except Exception:
            print("0")  # Unknown Task presence keeps each guard's strict path.
        return
    if args.session_known:
        print("1" if (args.session_id or session_id_from_env()) else "0")
        return

    if args.project:
        print(resolve_project(args.repo_root, args.workspace))
        return
    if args.project_manifest:
        try:
            print(project_manifest(args.repo_root, args.workspace, strict_identity=True))
        except (OSError, subprocess.SubprocessError):
            parser.exit(2, 'Project descriptor lookup failed; repair repository identity or Git metadata.\n')
        return

    if args.session_gate:
        result = find_session_gate(args.workspace, args.gate_name, args.session_id)
        if result and args.env_override and canonical(args.env_override) != canonical(result["path"]):
            result = None
        print(json.dumps(result))
        return

    if args.resolve_many:
        names = [n.strip() for n in args.resolve_many.split(",") if n.strip()]
        if args.session_scoped:
            result = resolve_many_session(args.workspace, names, args.session_id)
            print(json.dumps(result))
            return
        if not args.repo_root:
            print(json.dumps({}))
            return
        result = resolve_many(args.workspace, args.repo_root, names, args.session_id)
        print(json.dumps(result))
    elif args.all:
        results = find_all_gates(args.workspace, args.gate_name, args.session_id)
        print(json.dumps(results))
    elif args.repo_root:
        result = find_gate_for_repo(
            args.workspace, args.repo_root, args.gate_name, args.env_override, args.session_id,
        )
        print(json.dumps(result))
    else:
        print(json.dumps(None))


if __name__ == "__main__":
    main()
