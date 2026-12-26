"""Validate the installed helper's literal, planned-task-only invocation."""
from pathlib import Path
import os
import re
import subprocess


def parse_words(words):
    if len(words) < 2:
        return None
    helper = str(Path(__file__).resolve().parents[2] / 'bin/new-task-gate.py')
    if words[:2] != ['python3', helper]:
        return None
    args = words[2:]
    fields, scope = {}, []
    if len(args) % 2:
        raise ValueError('new-task-gate requires literal option/value pairs')
    for flag, value in zip(args[::2], args[1::2]):
        if flag == '--scope' and value not in scope:
            scope.append(value)
        elif flag in {'--id', '--repo', '--claim'} and flag not in fields:
            fields[flag] = value
        else:
            raise ValueError('unsupported or duplicate new-task-gate option')
    if set(fields) != {'--id', '--repo', '--claim'}:
        raise ValueError('new-task-gate requires --id, --repo and --claim')
    identity, repo, claim = (fields[name] for name in ('--id', '--repo', '--claim'))
    if not identity or identity != identity.strip() or len(identity) > 256 or re.search(r'[\x00-\x1f\x7f]', identity) or not claim.strip() or len(claim) > 4096:
        raise ValueError('invalid task id or claim')
    if not os.path.isabs(repo) or os.path.realpath(repo) != repo or not Path(repo).is_dir():
        raise ValueError('task repository must be an existing canonical absolute path')
    result = subprocess.run(['git', '-C', repo, 'rev-parse', '--show-toplevel'], text=True, capture_output=True, timeout=3)
    if result.returncode or result.stdout.strip() != repo:
        raise ValueError('task repository must be its Git worktree root')
    scope = scope or [repo]
    if any(not os.path.isabs(path) or os.path.realpath(path) != path or os.path.commonpath([path, repo]) != repo for path in scope):
        raise ValueError('task scope must use canonical absolute paths within the named repository')
    return {'task_id': identity, 'repo_root': repo, 'claim': claim, 'scope_paths': scope}


WORKSPACE_ENV = ('CRAFT_AGENT_WORKSPACE', 'CRAFT_WORKSPACE_PATH', 'CRAFT_WORKSPACE_DIR')
SESSION_DIR_ENV = ('CRAFT_SESSION_DIR', 'CRAFT_AGENT_SESSION_DIR', 'CLAUDE_SESSION_DIR')
SESSION_ID_ENV = ('CRAFT_SESSION_ID', 'CRAFT_AGENT_SESSION_ID', 'CLAUDE_SESSION_ID', 'SESSION_ID')
BINDING_ENV = WORKSPACE_ENV + SESSION_DIR_ENV + SESSION_ID_ENV
# Set only inside the router's sealed hook environment, where they redirect which
# session the resolver trusts. A native process never legitimately carries them.
ROUTER_SEALED_ENV = ('CCP_HOOK_INPUT_JSON', 'CCP_CRAFT_ROUTER_BOUND_SDK_ID', 'CCP_CRAFT_ROUTER_SESSION_UNRESOLVED')


def is_session_workspace(root) -> bool:
    """A Craft workspace: sessions/ beside the scaffold holds real session headers."""
    try:
        with os.scandir(Path(root) / 'sessions') as entries:
            return any((Path(entry.path) / 'session.jsonl').is_file() for _, entry in zip(range(2048), entries) if entry.is_dir(follow_symlinks=False))
    except OSError:
        return False


def bind_native_session(environ=None):
    """Give a Craft-hosted native Bash process the session binding the hook verified.

    The PreToolUse router verifies the session from the hook payload and seals
    its own environment; the Bash tool process the helper later runs in gets
    neither CRAFT_AGENT_WORKSPACE nor a corrected CRAFT_SESSION_DIR, only the
    host's SDK id (CLAUDE_CODE_SESSION_ID). In a Craft host with that id, the
    one session whose strict header or anchors name it is the current session,
    in the one workspace this scaffold is installed in, and nothing else may
    contradict it: an unmatched or ambiguous id, a different named directory,
    id or workspace, or any router-sealed variable is refused. The id fills in a
    missing directory but never overrides a named one. Without an SDK id or a
    Craft host marker nothing is bound and the existing environment path stands.
    Returns the verified session directory, or None when nothing was bound.
    """
    environ = os.environ if environ is None else environ
    sdk = (environ.get('CLAUDE_CODE_SESSION_ID') or '').strip()
    if not sdk or not any((environ.get(name) or '').strip() for name in BINDING_ENV):
        return None
    from session_anchor import UUID_RE, sdk_session_directory
    if not UUID_RE.fullmatch(sdk):
        raise ValueError('host SDK session id is malformed')
    if any(environ.get(name) for name in ROUTER_SEALED_ENV):
        raise ValueError('router-sealed identity variables cannot bind a native process')
    installed = Path(__file__).resolve().parents[2]
    declared = {os.path.realpath(environ[name]) for name in WORKSPACE_ENV if (environ.get(name) or '').strip()}
    if is_session_workspace(installed):
        workspace = str(installed)
        if declared - {workspace}:
            raise ValueError('host workspace binding disagrees with the installed scaffold workspace')
    elif len(declared) == 1:
        workspace = next(iter(declared))
    elif declared:
        raise ValueError('host workspace variables disagree')
    else:
        return None
    claims = [os.path.basename(os.path.normpath(environ[var])) for var in SESSION_DIR_ENV if (environ.get(var) or '').strip()]
    claims += [environ[var].strip() for var in SESSION_ID_ENV if (environ.get(var) or '').strip()]
    verified = sdk_session_directory(workspace, sdk)
    if not verified:
        if claims:
            raise ValueError('host SDK session id does not uniquely match a session in the workspace')
        return None
    name = os.path.basename(verified)
    if any(claim not in {name, sdk} for claim in claims):
        raise ValueError('native session environment names a different session than the host SDK binding')
    environ['CRAFT_AGENT_WORKSPACE'] = workspace
    environ['CRAFT_SESSION_DIR'] = verified
    return verified


def destination(resolver, workspace, request):
    sid = resolver.session_id_from_env()
    root = Path(resolver.own_session_directory(workspace, sid)) if sid else None
    if (root is None or not root.is_absolute() or root.resolve() != root or not root.is_dir()
            or root.name != sid or root == Path(workspace).resolve()):
        raise ValueError('verified current-session directory required')
    # A task never owns repository or scope paths inside the session tree (other
    # sessions' files, or its own tasks/meta records); only this session's own
    # data/ scratch may hold a working clone.
    sessions, scratch = str(root.parent), str(root / 'data')
    if any(os.path.commonpath([path, sessions]) == sessions and os.path.commonpath([path, scratch]) != scratch
           for path in [request['repo_root'], *request['scope_paths']]):
        raise ValueError('task repository and scope must not be inside the sessions tree')
    directory = root / 'tasks' / resolver.task_slug(request['task_id'])
    file = directory / 'think-gate.json'
    if file.resolve() != file or not resolver.task_control_matches(workspace, str(file), request['task_id'], sid):
        raise ValueError('task directory does not belong to the current session and requested identity')
    if file.exists() or any(resolver.task_identity(gate['data']) == request['task_id'] for gate in resolver._session_thinks(workspace, sid)):
        raise ValueError('task gate already exists; inspect or update the existing record')
    return file, sid
