#!/usr/bin/env bash
# Merge hook settings without replacing project customization. Register native
# Git hooks only for a no-option direct clone or an explicit --git-repo root.
set -euo pipefail
REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
for argument in "$@"; do
    if [[ "$argument" == "--selected" ]]; then
        exec python3 -B "$REPO_ROOT/bin/selected_registration.py" install "$@"
    fi
done
exec python3 - "$REPO_ROOT" "$@" <<'PY'
import argparse
import copy
import json
import importlib.util
import os
from pathlib import Path
import shlex
import subprocess
import sys

root = Path(sys.argv[1]).resolve()
trust_spec = importlib.util.spec_from_file_location('craft_workspace_trust', root / 'bin/craft-workspace-trust.py')
trust = importlib.util.module_from_spec(trust_spec)
trust_spec.loader.exec_module(trust)
parser = argparse.ArgumentParser(description='Merge project hook settings; register native hooks only in an explicit consumer or a no-option direct clone.')
parser.add_argument('--workspace', type=Path)
parser.add_argument('--hooks-root', type=Path)
parser.add_argument('--target-file', type=Path)
parser.add_argument('--git-repo', type=Path, help='exact consumer worktree root for native registration')
parser.add_argument('--relative', action='store_true', help='generate relative tool settings only, without implicit Git registration')
args = parser.parse_args(sys.argv[2:])

def git(repo, *argv, optional=False, operator_config=False):
    environment = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    if operator_config:
        if argv != ('config', '--get', 'core.hooksPath'):
            raise ValueError('operator configuration is only used to preserve effective native hooks')
        if os.environ.get('GIT_CONFIG'):
            raise ValueError('ambiguous GIT_CONFIG selection; use explicit GIT_CONFIG_GLOBAL or GIT_CONFIG_SYSTEM before native registration')
        for key in ('GIT_CONFIG_GLOBAL', 'GIT_CONFIG_SYSTEM', 'GIT_CONFIG_NOSYSTEM'):
            if key in os.environ:
                environment[key] = os.environ[key]
    else:
        environment.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
    result = subprocess.run(['/usr/bin/git', '-C', str(repo), *argv], text=True, capture_output=True,
                            env=environment, timeout=10)
    if result.returncode and (not optional or (operator_config and result.returncode != 1)):
        raise ValueError(result.stderr.strip() or 'Git command failed')
    return result.stdout.strip() if result.returncode == 0 else None

def command_tokens(command, event):
    if not isinstance(command, str):
        raise ValueError(f'invalid existing hook command in {event}')
    try:
        tokens = shlex.split(command)
    except ValueError as exc:
        raise ValueError(f'invalid existing hook command in {event}: {exc}') from exc
    if not tokens:
        raise ValueError(f'empty existing hook command in {event}')
    return tokens


def managed_native_command(command, event, hooks_root, native_names):
    tokens = command_tokens(command, event)
    executable = Path(tokens[0])
    # A familiar filename is not ownership: foreign operator commands may use
    # the same hooks/git layout. Relative spellings and aliases are managed
    # only when they resolve inside this installation's native directory.
    candidate = executable if executable.is_absolute() else hooks_root / executable
    resolved = candidate.resolve(strict=False)
    native_root = (hooks_root / 'hooks/git').resolve(strict=True)
    try:
        relative = resolved.relative_to(native_root)
    except ValueError:
        return False
    return len(relative.parts) == 1 and relative.name in native_names


def merge_settings(existing, incoming, hooks_root):
    if not isinstance(existing, dict):
        raise ValueError('settings must be an object')
    result = copy.deepcopy(existing)
    groups = result.setdefault('hooks', {})
    if not isinstance(groups, dict):
        raise ValueError('settings hooks must be an object')
    native_names = {path.name for path in (hooks_root / 'hooks/git').iterdir()
                    if path.is_file() and path.name.startswith('pre-push-')}
    retired = []
    for event, current in groups.items():
        if not isinstance(current, list):
            raise ValueError(f'settings hooks.{event} must be an array')
        retained_groups = []
        for group in current:
            if not isinstance(group, dict) or not isinstance(group.get('hooks'), list):
                raise ValueError(f'invalid hook group in {event}')
            retained_hooks = []
            for hook in group['hooks']:
                if not isinstance(hook, dict):
                    raise ValueError(f'invalid hook in {event}')
                if hook.get('type') != 'command':
                    retained_hooks.append(hook)
                    continue
                command = hook.get('command', '')
                if managed_native_command(command, event, hooks_root, native_names):
                    retired.append((event, command))
                else:
                    retained_hooks.append(hook)
            if retained_hooks:
                retained_groups.append(dict(group, hooks=retained_hooks))
        groups[event] = retained_groups
    for event, additions in incoming['hooks'].items():
        current = groups.setdefault(event, [])
        if not isinstance(current, list):
            raise ValueError(f'settings hooks.{event} must be an array')
        for addition in additions:
            metadata = {k: v for k, v in addition.items() if k != 'hooks'}
            for hook in addition['hooks']:
                command = hook['command']
                basename = Path(shlex.split(command)[0]).name
                present = False
                for group in current:
                    if not isinstance(group, dict) or not isinstance(group.get('hooks'), list):
                        raise ValueError(f'invalid hook group in {event}')
                    for prior in group['hooks']:
                        if not isinstance(prior, dict):
                            raise ValueError(f'invalid hook in {event}')
                        if prior.get('type') != 'command':
                            continue
                        prior_command = prior.get('command', '')
                        tokens = command_tokens(prior_command, event)
                        if Path(tokens[0]).name != basename:
                            continue
                        prior_metadata = {k: v for k, v in group.items() if k != 'hooks'}
                        if prior_metadata != metadata:
                            continue
                        if prior != hook:
                            raise ValueError(f'conflicting existing {event} hook {basename}; reconcile it explicitly before installation')
                        present = True
                if not present:
                    match = next((g for g in current if {k: v for k, v in g.items() if k != 'hooks'} == metadata), None)
                    if match is None:
                        match = dict(metadata, hooks=[])
                        current.append(match)
                    match['hooks'].append(hook)
    return result, retired

try:
    if args.relative and (args.workspace or args.hooks_root):
        raise ValueError('--relative is incompatible with --hooks-root and --workspace')
    hooks_root = (args.hooks_root or root).resolve(strict=True)
    target = args.target_file or (args.workspace / '.claude/settings.json' if args.workspace else root / ('.claude/settings.json' if args.relative else '.claude/settings.local.json'))
    target = target.absolute()
    if target.is_symlink():
        raise ValueError('settings target must not be a symlink')
    snippet = json.loads((hooks_root / 'hooks/settings-snippet.json').read_text())
    snippet.pop('_comment_', None)
    placeholder = '/path/to/claude-configs-public/'
    for entries in snippet['hooks'].values():
        for group in entries:
            for hook in group['hooks']:
                command = hook['command']
                if not command.startswith(placeholder):
                    raise ValueError('unsupported snippet command')
                relative = command[len(placeholder):]
                script = hooks_root / relative
                if not script.is_file() or not os.access(script, os.X_OK):
                    raise ValueError(f'hook missing or not executable: {script}')
                hook['command'] = shlex.quote(relative if args.relative else str(script))
    legacy_relative = copy.deepcopy(snippet)
    for groups in legacy_relative['hooks'].values():
        for group in groups:
            for hook in group['hooks']:
                tokens = shlex.split(hook['command'])
                candidate = Path(tokens[0])
                hook['command'] = shlex.quote(candidate.relative_to(hooks_root).as_posix() if candidate.is_absolute() else str(candidate))
    bootstrap = None
    profile_source = root / 'bin/project-settings-bootstrap.py'
    source_profile = root / '.claude/settings.json'
    if profile_source.is_file() and source_profile.is_file() and hooks_root == root and args.workspace is None:
        authoring_repo = args.git_repo.resolve(strict=True) if args.git_repo is not None else root
        actual_root = git(authoring_repo, 'rev-parse', '--show-toplevel', optional=True)
        source_common = git(root, 'rev-parse', '--path-format=absolute', '--git-common-dir', optional=True)
        target_common = git(authoring_repo, 'rev-parse', '--path-format=absolute', '--git-common-dir', optional=True)
        authoring_target = (actual_root and source_common and target_common
                            and Path(actual_root).resolve() == authoring_repo
                            and Path(source_common).resolve() == Path(target_common).resolve()
                            and target.resolve() in {
                                root / '.claude/settings.json', root / '.claude/settings.local.json',
                                authoring_repo / '.claude/settings.json', authoring_repo / '.claude/settings.local.json'})
        source_value = json.loads(source_profile.read_text())
        prepared_active = any(
            shlex.split(hook.get('command', ''))[3:4] == ['siege-project-bootstrap/v1']
            for groups in source_value.get('hooks', {}).values() for group in groups for hook in group.get('hooks', [])
            if hook.get('type') == 'command')
        if prepared_active and authoring_target:
            spec = importlib.util.spec_from_file_location('source_project_bootstrap', profile_source)
            bootstrap = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(bootstrap)
            if bootstrap.profile_problems(source_value):
                raise ValueError('active authoring profile has conflicting managed commands')
            snippet = bootstrap.profile()
    existing = json.loads(target.read_text()) if target.exists() else {}
    existing_before = copy.deepcopy(existing)
    if bootstrap is not None and snippet == bootstrap.profile():
        existing = bootstrap.retire_source(existing, legacy_relative)
        legacy_absolute = copy.deepcopy(legacy_relative)
        for groups in legacy_absolute['hooks'].values():
            for group in groups:
                for hook in group['hooks']:
                    hook['command'] = shlex.quote(str(hooks_root / shlex.split(hook['command'])[0]))
        existing = bootstrap.retire_source(existing, legacy_absolute)
    settings_relative = args.relative or target.parent.parent.resolve() == hooks_root
    existing, retired_legacy = trust.retire_legacy_mutation_gate(existing, hooks_root, relative=settings_relative)
    merged, retired = merge_settings(existing, snippet, hooks_root)
    if trust.retire_legacy_mutation_gate(merged, hooks_root, relative=settings_relative)[1]:
        raise ValueError('obsolete managed mutation-gate registration remains after install')
    repo = args.git_repo or (root if not sys.argv[2:] else None)
    hooks_value = None
    previous_local = None
    if repo is not None:
        repo = repo.resolve(strict=True)
        top = git(repo, 'rev-parse', '--show-toplevel')
        if Path(top).resolve() != repo:
            raise ValueError('--git-repo must name an exact Git worktree root')
        native = hooks_root / '.githooks'
        for relative in ('.githooks/commit-msg', '.githooks/pre-push', 'hooks/git/pre-push-self-review.sh', 'hooks/git/branch-guard.sh', 'hooks/git/test-guard.sh', 'bin/review-risk.py', 'catalog/review-risk-policy.json'):
            path = hooks_root / relative
            if not path.is_file() or (relative.endswith('.sh') or relative.startswith('.githooks/')) and not os.access(path, os.X_OK):
                raise ValueError(f'native dependency missing or not executable: {path}')
        configured = git(repo, 'config', '--get', 'core.hooksPath', optional=True, operator_config=True)
        if configured and (repo / configured).resolve() != native.resolve():
            raise ValueError(f'existing core.hooksPath {configured!r} differs; reconcile native registration explicitly')
        if not configured:
            default_hooks = Path(git(repo, 'rev-parse', '--git-path', 'hooks'))
            if not default_hooks.is_absolute():
                default_hooks = repo / default_hooks
            if any(p.is_file() and os.access(p, os.X_OK) and not p.name.endswith('.sample') for p in default_hooks.glob('*')):
                raise ValueError('existing executable Git hooks would be displaced; reconcile them explicitly')
        hooks_value = '.githooks' if repo == hooks_root else str(native)
        previous_local = git(repo, 'config', '--local', '--get', 'core.hooksPath', optional=True)

    # All settings, target, registration and dependency validation precedes writes.
    target.parent.mkdir(parents=True, exist_ok=True)
    before = trust.snapshot(target, missing=True)
    if trust.document(before) != existing_before:
        raise ValueError('settings changed during installation; rerun after the writer finishes')
    registered = False
    try:
        if repo is not None:
            git(repo, 'config', '--local', 'core.hooksPath', hooks_value)
            registered = True
        trust.publish_bytes(target, before, (json.dumps(merged, indent=2) + '\n').encode(),
                            stage_prefix='.siege-hooks-stage-')
    except BaseException:
        if registered:
            if previous_local is None:
                git(repo, 'config', '--local', '--unset-all', 'core.hooksPath')
            else:
                git(repo, 'config', '--local', 'core.hooksPath', previous_local)
        raise
    print(f'Merged hook settings into: {target}')
    for event, command in retired:
        print(f'Retired native Git hook from Claude {event}: {command}')
    for event, command in retired_legacy:
        print(f'Retired obsolete mutation gate from Claude {event}: {command}')
    if repo is not None:
        print(f'Configured native Git hooks in {repo}: {hooks_value}')
        print('Local hooks are bypassable feedback; protected acceptance is separate.')
    else:
        print('Native Git hooks not registered. Use --git-repo <exact-consumer-root> to register them.')
except (OSError, ValueError, KeyError, TypeError) as error:
    print(f'ERROR: {error}', file=sys.stderr)
    sys.exit(1)
PY
