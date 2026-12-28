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


def destination(resolver, workspace, request):
    sid = resolver.session_id_from_env()
    root = Path(resolver.own_session_directory(workspace, sid)) if sid else None
    if (root is None or not root.is_absolute() or root.resolve() != root or not root.is_dir()
            or root.name != sid or root == Path(workspace).resolve()):
        raise ValueError('verified current-session directory required')
    directory = root / 'tasks' / resolver.task_slug(request['task_id'])
    file = directory / 'think-gate.json'
    if file.resolve() != file or not resolver.task_control_matches(workspace, str(file), request['task_id'], sid):
        raise ValueError('task directory does not belong to the current session and requested identity')
    if file.exists() or any(resolver.task_identity(gate['data']) == request['task_id'] for gate in resolver._session_thinks(workspace, sid)):
        raise ValueError('task gate already exists; inspect or update the existing record')
    return file, sid
