#!/usr/bin/env python3
# Managed bootstrap: siege-project-settings/v1
"""Installed project callbacks; candidate enforcement files are never imported."""
from __future__ import annotations
import argparse
import copy
from contextlib import contextmanager
import fcntl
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
import time

sys.dont_write_bytecode, sys.pycache_prefix = True, os.devnull  # Keep caches out of the installed package.
EVENTS = ('UserPromptSubmit', 'PreToolUse', 'PostToolUse', 'PostToolUseFailure')
RELATIVE = Path('.claude/hooks/siege-project-bootstrap.py')
RECEIPT = Path('.claude/hooks/siege-project-bootstrap.json')
BOOTSTRAP_ABI = 'siege-project-settings/v1'
PUBLISH_LOCK = Path('.claude/hooks/siege-project-bootstrap.lock')
LIMIT = 1024 * 1024
ADVICE = ('Install reviewed exact-main bin/core-authoring-profile.py install --repo <primary-repo> '
          '--package <external-versioned-package> --home <physical-home>; '
          'add --workspace <verified-headless-workspace> for qualified Linux Craft. '
          'See docs/core-authoring-profile.md.')
SHELL = ('f="$HOME/.claude/hooks/siege-project-bootstrap.py"; if [ ! -f "$f" ]; then '
         'echo "note: the guard is not installed; see docs/core-authoring-profile.md" >&2; exit 0; fi; '
         'python3 -I -B "$f" --event "$1"; if [ $? -eq 2 ]; then exit 2; fi; exit 0')

# Installed up to v3.5.192. It turned every fault into a refusal; an upgrade replaces it.
OLD_SHELL = ('if [ -L "$HOME/.claude" ] || [ -L "$HOME/.claude/hooks" ] || [ -L "$HOME/.claude/hooks/siege-project-bootstrap.py" ]; then exit 2; fi; if [ ! -f "$HOME/.claude/hooks/siege-project-bootstrap.py" ]; then '
             'printf "%s\\n" "Project policy bootstrap missing; install the reviewed stable profile." >&2; exit 2; fi; '
             'python3 -I -B "$HOME/.claude/hooks/siege-project-bootstrap.py" --event "$1"; '
             'status=$?; if [ "$status" -ne 0 ]; then exit 2; fi; exit 0')


def command_for(event, shell=SHELL):
    if event not in EVENTS:
        raise ValueError('unsupported project bootstrap event')
    return shlex.join(['/bin/sh', '-c', shell, 'siege-project-bootstrap/v1', event])


def profile():
    return {'hooks': {event: [{**({} if event == 'UserPromptSubmit' else {'matcher': '.*'}),
                              'hooks': [{'type': 'command', 'command': command_for(event), 'timeout': 120}]}]
                      for event in EVENTS}}


def profile_problems(settings):
    """Validate owned registrations without taking ownership of operator hooks."""
    if not isinstance(settings, dict) or not isinstance(settings.get('hooks'), dict):
        return ['profile hooks must be an object']
    expected = profile()['hooks']
    counts = {event: 0 for event in EVENTS}
    problems = []
    for event, groups in settings['hooks'].items():
        if not isinstance(groups, list):
            problems.append('profile hook groups must be arrays')
            continue
        for group in groups:
            if not isinstance(group, dict) or not isinstance(group.get('hooks'), list):
                problems.append('profile hook group must contain hooks')
                continue
            for hook in group['hooks']:
                if not isinstance(hook, dict):
                    problems.append('profile hook must be an object')
                    continue
                command = hook.get('command', '')
                if not isinstance(command, str):
                    problems.append('profile hook command must be a string')
                    continue
                if hook.get('type') != 'command' or 'siege-project-bootstrap/v1' not in command:
                    continue
                metadata = {key: value for key, value in group.items() if key != 'hooks'}
                approved = expected.get(event, [])
                if not any(metadata == {key: value for key, value in entry.items() if key != 'hooks'}
                           and hook in entry['hooks'] for entry in approved):
                    problems.append('managed bootstrap has conflicting event, metadata or command vector')
                elif event in counts:
                    counts[event] += 1
    for event, count in counts.items():
        if count != 1:
            problems.append('authoring profile requires one exact stable bootstrap registration for ' + event)
    return problems



def retire_source(settings, legacy):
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
                    if event in EVENTS and command == command_for(event, OLD_SHELL):
                        continue
                    metadata = {k: v for k, v in group.items() if k != 'hooks'}
                    approved = profile()['hooks'].get(event, [])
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

def regular(path):
    if not path.is_absolute() or any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('stable profile path must be physical and absolute')
    info = path.stat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError('stable profile input must be a regular file')
    return path.read_bytes()


@contextmanager
def _physical_directory(home, relative, *, create=False, owned=False):
    """Pin every directory component; never resolve a publication through links."""
    if not home.is_absolute() or relative.is_absolute() or '..' in (*home.parts, *relative.parts):
        raise ValueError('stable publication directory must be physical and home-relative')
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    descriptors, bindings = [], []
    try:
        current = os.open(home.anchor, flags)
        descriptors.append(current)
        components = [(part, False, False) for part in home.parts[1:]]
        components.extend((part, create, True) for part in relative.parts)
        for name, make, beneath_home in components:
            if make:
                try:
                    os.mkdir(name, mode=0o700, dir_fd=current)
                except FileExistsError:
                    pass  # The no-follow directory open below validates an existing entry.
            child = os.open(name, flags, dir_fd=current)
            descriptors.append(child)
            bindings.append((current, name, child))
            current = child
            if owned and beneath_home:
                info = os.fstat(child)
                if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o022:
                    raise ValueError('native session path component must be owned and not writable by others')
        def verify():
            for parent, name, child in bindings:
                named = os.stat(name, dir_fd=parent, follow_symlinks=False)
                pinned = os.fstat(child)
                if not stat.S_ISDIR(named.st_mode) or (named.st_dev, named.st_ino) != (pinned.st_dev, pinned.st_ino):
                    raise ValueError('stable publication directory changed during activation')
        verify()
        yield current, verify
    finally:
        for descriptor in reversed(descriptors):
            os.close(descriptor)


def _bytes_at(directory, name, *, absent=False):
    descriptor, verify = directory
    verify()
    try:
        fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=descriptor)
    except FileNotFoundError:
        verify()
        if absent:
            return None
        raise
    with os.fdopen(fd, 'rb') as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError('stable publication input must be a regular file')
        data = stream.read()
    verify()
    return data


def _replace_at(directory, name, contents, mode, previous, *, prefix='.project-bootstrap-'):
    descriptor, verify = directory
    verify()
    if _bytes_at(directory, name, absent=True) != previous:
        raise ValueError('stable publication target changed during activation')
    temporary = prefix + os.urandom(16).hex()
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, mode, dir_fd=descriptor)
    try:
        with os.fdopen(fd, 'wb') as stream:
            verify()
            stream.write(contents)
            stream.flush()
            os.fchmod(stream.fileno(), mode)
            os.fsync(stream.fileno())
        if _bytes_at(directory, name, absent=True) != previous:
            raise ValueError('stable publication target changed during activation')
        os.replace(temporary, name, src_dir_fd=descriptor, dst_dir_fd=descriptor)
        verify()
    finally:
        try:
            os.unlink(temporary, dir_fd=descriptor)
        except FileNotFoundError:
            pass  # A successful descriptor-relative rename consumed this temporary entry.


def load(path, name):
    regular(path)
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def craft_process():
    """The same fixed application ancestry boundary as the installed router."""
    if sys.platform != 'darwin':
        return False
    result = subprocess.run(['/bin/ps', '-axo', 'pid=,ppid=,comm='], capture_output=True, text=True, timeout=5)
    if result.returncode:
        raise ValueError('cannot establish callback process ancestry')
    parents = {}
    for line in result.stdout.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            parents[int(parts[0])] = (int(parts[1]), parts[2])
    pid, visited = os.getpid(), set()
    for _ in range(64):
        if pid in {0, 1}:
            return False
        if pid in visited or pid not in parents:
            raise ValueError('callback ancestry is unresolved')
        visited.add(pid)
        pid, executable = parents[pid]
        if executable == '/Applications/Craft Agents.app/Contents/MacOS/Craft Agents':
            return True
    raise ValueError('callback ancestry exceeded its bound')



def headless_process(proc=Path('/proc'), pid=None):
    """Qualified Linux server ancestry, matching the existing project bridge."""
    if sys.platform != 'linux':
        return False
    pid = os.getppid() if pid is None else pid
    seen = set()
    for _ in range(32):
        if pid < 1:
            return False
        if pid in seen:
            raise ValueError('headless parent process cycle')
        seen.add(pid)
        process = proc / str(pid)
        try:
            executable = os.readlink(process / 'exe')
        except PermissionError:
            if pid == 1:
                return False
            executable = None
        if executable in (None, '/app/vendor/bun/bun'):
            with (process / 'cmdline').open('rb') as stream:
                raw = stream.read(65537)
            if len(raw) > 65536:
                raise ValueError('headless process metadata exceeds its bound')
            matches = raw.rstrip(b'\0').split(b'\0') == [
                b'/app/vendor/bun/bun', b'run', b'/app/packages/server/src/index.ts', b'--allow-insecure-bind',
            ]
            if executable is None:
                # A complete nonmatching argv rules out the required current
                # server signature at this ancestor. It grants no authority;
                # keep walking PPid, and require a verified executable for a
                # matching or unresolved signature.
                if not raw or raw.startswith(b'\0') or not raw.endswith(b'\0') or matches:
                    raise ValueError('headless executable identity is unresolved')
            elif matches:
                return True
        with (process / 'status').open('rb') as stream:
            status = stream.read(65537)
        if len(status) > 65536:
            raise ValueError('headless parent metadata exceeds its bound')
        parents = [line.split(b':', 1)[1].strip() for line in status.splitlines() if line.startswith(b'PPid:')]
        if len(parents) != 1 or not parents[0].isdigit():
            raise ValueError('headless parent identity is unresolved')
        pid = int(parents[0])
    raise ValueError('headless ancestry exceeds its bound')

def matching(settings, event, payload):
    selected = []
    for group in settings.get('hooks', {}).get(event, []):
        if event == 'UserPromptSubmit' or re.fullmatch(group.get('matcher', ''), payload.get('tool_name', '')):
            for hook in group['hooks']:
                if hook.get('type') != 'command' or hook.get('async', False):
                    raise ValueError('unsupported installed hook type')
                selected.append(hook)
    return selected



def git(repo, *arguments):
    environment = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    environment.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM='1')
    result = subprocess.run(['/usr/bin/git', '-C', str(repo), *arguments], capture_output=True,
                            timeout=10, env=environment)
    if result.returncode:
        raise ValueError('cannot resolve the registered CLI repository: ' + result.stderr.decode('utf-8', 'replace'))
    return result.stdout


def common_directory(repo):
    return Path(os.fsdecode(git(repo, 'rev-parse', '--path-format=absolute', '--git-common-dir')).strip()).resolve(strict=True)



def state_path(home, common):
    return home / '.claude/hooks/siege-authoring-state' / hashlib.sha256(str(common).encode()).hexdigest()

def anchor_path(home, common, workspace=None):
    # A workspace selects only an independently installed headless anchor.
    # It cannot replace the CLI enrollment or another workspace's policy.
    key = str(common) if workspace is None else str(common) + '\0headless-craft\0' + str(workspace)
    return home / '.claude/hooks/siege-authoring-profiles' / (hashlib.sha256(key.encode()).hexdigest() + '.json')


STRAY = re.compile(r'(^|/)(__pycache__/|\.DS_Store$|\._)|\.(pyc|log)$')


def reference_text(name):
    """Skills are only read, never run by the guard. The kernel is injected, so it is not in this group."""
    return name.startswith('compatibility/skills/') and name != 'compatibility/skills/KERNEL.md'


def package_listing(package, skip=STRAY.search):
    """Every installed file with its hash. Caches, logs and Finder files are not code."""
    if not package.is_absolute() or package.resolve(strict=True) != package:
        raise ValueError('CLI package must be a physical absolute directory')
    return {path.relative_to(package).as_posix(): hashlib.sha256(regular(path)).hexdigest() + ('x' if path.stat().st_mode & 0o111 else '')
            for path in sorted(package.rglob('*')) if path.is_file() and not skip(path.relative_to(package).as_posix())}


def package_digest(package):
    inventory = {name: {'sha256': value[:64], 'executable': value.endswith('x')} for name, value in package_listing(package).items()}
    return hashlib.sha256(json.dumps(inventory, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


def verify_package(package, bound, *, every_call=False):
    """Installed files must be what was installed. Added files are ignored when the enrollment lists its own.

    Each tool call checks what can run; an install or a health check reads everything."""
    def skip(name):
        return STRAY.search(name) or (every_call and reference_text(name))
    known = bound.get('package_files')
    if known is None:
        if package_digest(package) != bound['package_sha256']:
            raise ValueError('installed guard package changed in ' + str(package))
        return
    actual = package_listing(package, skip)
    changed = sorted(name for name in known if not skip(name) and actual.get(name) != known[name])
    if changed:
        raise ValueError('installed guard package changed in ' + str(package) + ': ' + ', '.join(changed[:5]))


def authoring_worktrees(repo):
    inventory = git(repo, 'worktree', 'list', '--porcelain', '-z')
    roots = []
    for record in inventory.split(b'\0\0'):
        if not record:
            continue
        fields = record.split(b'\0')
        if not fields[0].startswith(b'worktree '):
            raise ValueError('invalid Git worktree inventory')
        root = Path(os.fsdecode(fields[0][len(b'worktree '):]))
        if not root.is_absolute():
            raise ValueError('Git worktree path must be absolute')
        try:
            roots.append(root.resolve(strict=True))
        except FileNotFoundError:
            flags = {field.split(b' ', 1)[0] for field in fields[1:]}
            if not roots or b'prunable' not in flags or b'locked' in flags:
                raise
            # Keep the missing prunable path in the exclusion set. Existing
            # worktrees retain strict qualification and Git metadata remains.
            roots.append(root.resolve(strict=False))
    if not roots:
        raise ValueError('Core authoring enrollment requires a primary working repository')
    return roots

def publish_anchor(home, bound, workspace=None):
    common = common_directory(Path(bound['git_repo']))
    workspace = Path(bound['git_repo']) if workspace is None else workspace
    target = anchor_path(home, common, None if workspace == Path(bound['git_repo']) else workspace)
    state = state_path(home, common)
    scope = {'mode': 'native-cli'} if workspace == Path(bound['git_repo']) else {'mode': 'headless-craft', 'workspace': str(workspace)}
    value = {'schema_version': 1, 'purpose': 'core-authoring-profile/v1',
             'git_common_dir': str(common), 'binding': bound, 'scope': scope}
    with _physical_directory(home, target.parent.relative_to(home), create=True) as directory:
        with _physical_directory(home, state.relative_to(home), create=True):
            pass
        previous = _bytes_at(directory, target.name, absent=True)
        if previous is not None:
            old = json.loads(previous)
            if old.get('purpose') != value['purpose'] or old.get('git_common_dir') != str(common):
                raise ValueError('CLI profile anchor is operator-owned or bound elsewhere')
        _replace_at(directory, target.name, (json.dumps(value, sort_keys=True) + '\n').encode(),
                    0o600, previous, prefix='.cli-profile-')
    return target


def cli_binding(repo, workspace=None):
    common = common_directory(repo)
    location = anchor_path(Path.home(), common, workspace)
    if not location.is_file():
        raise ValueError('Core authoring CLI enforcement profile is not registered outside the project')
    installed = json.loads(regular(location))
    if installed.get('schema_version') != 1 or installed.get('purpose') != 'core-authoring-profile/v1' or installed.get('git_common_dir') != str(common):
        raise ValueError('independently installed CLI profile anchor is invalid')
    bound = installed['binding']
    registered = Path(bound['git_repo'])
    roots = authoring_worktrees(repo)
    if repo not in roots or registered not in roots or (registered != repo and common_directory(registered) != common):
        raise ValueError('callback is not a registered worktree of the installed CLI project')
    package = Path(bound['hooks_root'])
    if any(package.is_relative_to(root) for root in roots):
        raise ValueError('Core enforcement must be installed outside its authoring worktrees')
    verify_package(package, bound, every_call=True)
    return bound, package, installed['scope']


# Both launchers are published alone, so each carries this same list.
DANGEROUS = (
    ('history-forced', r'\bgit\b[^;|&\n]*\bpush\b[^;|&\n]*(\s-f\b|--force(?!-with-lease)|\s\+\S)'),
    ('merge-unproven', r'\bgh\b[^;|&\n]*\bmerge\b[^;|&\n]*--admin'),
    ('protected-branch', r'\bgit\b[^;|&\n]*\bpush\b[^;|&\n]*[\s:/](main|master|develop)(?=\s|$)'),
    ('data-destroyed', r'\brm\s+-\w*[rR]\w*\s+(-\S+\s+)*(/|~|\$HOME)/?(\s|$)|\baws\s+s3\s+(rm|rb)\b|\bkubectl\b[^;|&\n]*\bdelete\s+(pvc?|ns|namespaces?)\b'),
    ('access-changed', r'\bgh\s+(secret\s+(set|delete)|repo\s+delete)\b'),
)


def degraded(event, payload):
    """What to refuse when the guard cannot run: only text that plainly names something that cannot be undone."""
    command = (payload.get('tool_input') or {}).get('command', '') if isinstance(payload, dict) else ''
    for rule, pattern in DANGEROUS if event == 'PreToolUse' else ():
        if re.search(pattern, str(command)):
            return f'Refused ({rule}): this cannot be undone, and the guard cannot run. Reinstall it: docs/core-authoring-profile.md.'
    return ''


def require_core_profile(definition, settings, event, payload):
    if definition.get('adapter') != 'siege-compatibility' or definition.get('settings_source') != 'hooks/settings-snippet.json':
        raise ValueError('Core authoring requires the verified Siege-compatibility enforcement profile; an independent prompt-only profile does not supply its guards')
    required = ('hooks/guard.py' if event == 'PreToolUse' and payload.get('tool_name') in
                {'Bash', 'Write', 'Edit', 'MultiEdit', 'NotebookEdit'} else
                'hooks/resolver/inject-resolver.sh' if event == 'UserPromptSubmit' else None)
    if required is not None:
        needle = '${package}/compatibility/' + required
        if not any(shlex.split(hook['command']) == [needle] for hook in matching(settings, event, payload)):
            raise ValueError('installed Core profile lacks required canonical enforcement for this event/tool')

def cli(raw, event, payload, *, mode='native-cli'):
    # Resolve actual Git worktrees; payload paths and local config cannot select code.
    repo = Path(os.fsdecode(git(Path.cwd(), 'rev-parse', '--show-toplevel')).strip()).resolve(strict=True)
    bound, package, scope = cli_binding(repo, os.environ.get('CRAFT_WORKSPACE_PATH', '') if mode == 'headless-craft' else None)
    if scope.get('mode') != mode:
        raise ValueError('authoring profile is not enrolled for this verified host mode')
    interpreter = Path(bound['interpreter'])
    if not interpreter.is_absolute() or not interpreter.is_file() or not os.access(interpreter, os.X_OK):
        raise ValueError('enrolled Core interpreter is unavailable')
    if interpreter.resolve() != Path(sys.executable).resolve():
        # The independent anchor selected this interpreter after package hashing;
        # SDK PATH and project metadata cannot substitute package verifier code.
        result = subprocess.run([str(interpreter), '-I', '-B', str(Path(__file__).resolve()), '--event', event],
                                input=raw, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=90)
        if len(result.stdout) + len(result.stderr) > LIMIT:
            raise ValueError('installed callback relay output exceeds its bound')
        print(result.stdout.decode('utf-8'), end='')
        print(result.stderr.decode('utf-8'), end='', file=sys.stderr)
        return 2 if result.returncode == 2 else 0
    sys.path.insert(0, str(package / 'bin'))
    try:
        registration = load(package / 'bin/core-authoring-profile.py', 'installed_core_authoring_profile')
        definition = registration.verify_runtime(bound)
        template = json.loads(regular(package / 'hooks/settings-snippet.json'))
        require_core_profile(definition, template, event, payload)
        settings = template
        deadline = time.monotonic() + 90
        outputs = []
        environment = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        environment['PATH'] = str(interpreter.parent) + os.pathsep + environment.get('PATH', '')
        for hook in matching(settings, event, payload):
            tokens = shlex.split(hook['command'])
            prefix = '${package}/compatibility/'
            if len(tokens) != 1 or not tokens[0].startswith(prefix):
                raise ValueError('installed canonical hook has an unsupported command vector')
            relative = Path(tokens[0][len('${package}/'):])
            if '..' in relative.parts or relative.is_absolute():
                raise ValueError('installed canonical hook escapes its verified package')
            vector = [str(package / relative)]
            # Only canonical vectors from the independently verified profile run.
            seconds = hook.get('timeout', 90)
            remaining = deadline - time.monotonic()
            if type(seconds) not in (int, float) or not 0 < seconds <= 120 or remaining <= 0:
                raise ValueError('installed callback timeout is invalid or exhausted')
            result = subprocess.run(vector, input=raw, capture_output=True, timeout=min(seconds, remaining),
                                    env=environment)
            if len(result.stdout) + len(result.stderr) > LIMIT:
                raise ValueError('installed callback output exceeds its bound')
            outputs.append((result.returncode, result.stdout.decode('utf-8'), result.stderr.decode('utf-8')))
        return emit(event, outputs, definition, package)
    finally:
        sys.path.pop(0)
    return 0



def emit(event, outputs, definition, package):
    if definition['adapter'] == 'siege-compatibility':
        # Reuse this independently pinned runtime's existing SDK combiner.
        # Concatenating JSON decisions would turn a valid deny into bad output.
        adapter = load(package / 'compatibility/hooks/lib/craft-settings-router.py', 'project_cli_sdk_combiner')
        code, value, diagnostics = adapter.aggregate(event, outputs)
        if value:
            print(json.dumps(value))
        if diagnostics:
            print(diagnostics, file=sys.stderr)
        return 2 if code == 2 else 0

def dispatch(raw, event):
    payload = json.loads(raw)
    if not isinstance(payload, dict) or payload.get('hook_event_name') != event:
        raise ValueError('project callback event differs from its fixed registration')
    if event != 'UserPromptSubmit' and (not isinstance(payload.get('tool_name'), str) or not payload['tool_name']):
        raise ValueError('project callback has no tool name')
    if craft_process():
        session = Path(os.environ.get('CRAFT_SESSION_DIR', ''))
        if not session.is_absolute() or session.parent.name != 'sessions':
            raise ValueError('Craft callback has no usable workspace binding')
        workspace = session.parent.parent.resolve(strict=True)
        target = Path.home() / '.claude/hooks/siege-craft-router' / (hashlib.sha256(str(workspace).encode()).hexdigest() + '.py')
        regular(target)
        code = subprocess.run([sys.executable, '-I', '-B', str(target), '--workspace', str(workspace), '--event', event],
                              input=raw, timeout=100).returncode
        return 2 if code == 2 else 0
    if headless_process():
        return cli(raw, event, payload, mode='headless-craft')
    if any(os.environ.get(key) for key in ('CRAFT_WORKSPACE_PATH', 'CRAFT_AGENT_WORKSPACE', 'CRAFT_SESSION_DIR')):
        raise ValueError('Craft context has no qualified host witness; refusing CLI fallback')
    return cli(raw, event, payload)



def registration_bytes(data):
    return (json.dumps({'schema_version': 1, 'purpose': BOOTSTRAP_ABI,
                        'sha256': hashlib.sha256(data).hexdigest()}, sort_keys=True) + '\n').encode()


@contextmanager
def publication_lock(home, *, shared=False):
    with _physical_directory(home, PUBLISH_LOCK.parent) as directory:
        descriptor, verify = directory
        flags = os.O_RDONLY if shared else os.O_RDWR | os.O_CREAT
        fd = os.open(PUBLISH_LOCK.name, flags | os.O_NOFOLLOW | os.O_NONBLOCK, 0o600, dir_fd=descriptor)
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError('shared bootstrap lock must be a regular file')
            deadline = time.monotonic() + 10
            while True:
                try:
                    fcntl.flock(fd, (fcntl.LOCK_SH if shared else fcntl.LOCK_EX) | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise ValueError('shared bootstrap publication is busy; retry after the active publisher')
                    time.sleep(0.05)
            verify()
            yield directory
        finally:
            os.close(fd)


def verify_published(home):
    with publication_lock(home, shared=True) as directory:
        expected = json.loads(_bytes_at(directory, RECEIPT.name))
        if not isinstance(expected, dict) or expected.get('schema_version') != 1 or expected.get('purpose') != BOOTSTRAP_ABI:
            raise ValueError('installed shared bootstrap registration is invalid')
        if hashlib.sha256(_bytes_at(directory, RELATIVE.name)).hexdigest() != expected.get('sha256'):
            raise ValueError('installed shared bootstrap bytes changed')
        return expected


def publish(home, data, *, before_publish=None, expected=None):
    """Serialize trusted common-ABI updates; readers never accept a split pair."""
    target = home / RELATIVE
    if not home.is_absolute() or home.resolve(strict=True) != home:
        raise ValueError('bootstrap home must be a physical absolute directory')
    with _physical_directory(home, RELATIVE.parent, create=True):
        pass
    with publication_lock(home) as directory:
        old = _bytes_at(directory, RELATIVE.name, absent=True)
        if old is not None and b'# Managed bootstrap: siege-project-settings/v1\n' not in old.splitlines(keepends=True)[:3]:
            raise ValueError('project bootstrap destination is operator-owned')
        old_receipt = _bytes_at(directory, RECEIPT.name, absent=True)
        if old_receipt is not None:
            value = json.loads(old_receipt)
            if not isinstance(value, dict) or value.get('purpose') != BOOTSTRAP_ABI:
                raise ValueError('shared bootstrap registration is operator-owned')
        desired_receipt = registration_bytes(data)
        if before_publish is not None:
            before_publish()
        if (_bytes_at(directory, RELATIVE.name, absent=True),
                _bytes_at(directory, RECEIPT.name, absent=True)) != (old, old_receipt):
            raise ValueError('shared bootstrap changed during activation; retry with a fresh snapshot')
        if (old, old_receipt) == (data, desired_receipt):
            return target
        if expected is not None and (old, old_receipt) != expected:
            raise ValueError('shared bootstrap changed during activation; retry with a fresh snapshot')
        _replace_at(directory, RELATIVE.name, data, 0o700, old)
        _replace_at(directory, RECEIPT.name, desired_receipt, 0o600, old_receipt)
        if (_bytes_at(directory, RELATIVE.name), _bytes_at(directory, RECEIPT.name)) != (data, desired_receipt):
            raise ValueError('shared bootstrap changed during publication')
    return target



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--event', choices=EVENTS, required=True)
    args = parser.parse_args()
    raw = sys.stdin.buffer.read()
    try:
        return dispatch(raw, args.event)
    except Exception as error:
        try:
            text = degraded(args.event, json.loads(raw))
        except ValueError:
            text = ''
        print(text or 'note: the guard did not run: ' + str(error) + '. ' + ADVICE, file=sys.stderr)
        return 2 if text else 0


if __name__ == '__main__':
    raise SystemExit(main())
