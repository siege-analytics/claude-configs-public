#!/usr/bin/env python3
"""Native-session Task bootstrap and read-only multi-line probes (#1866).

Defect A: the installed helper runs in the host's native Bash process, which has
the SDK session id but not the router hook's verified directory or workspace.
Defect B: a newline-separated diagnostic of independent reads was refused by the
Git guards and by task-mutation-guard. Real subprocesses and real hooks only.
"""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'hooks/lib'))
from task_actions import released_read_verdict  # noqa: E402

OWN, OTHER = 'own-session', 'other-session'
OWN_SDK = 'a1b2c3d4-0000-4000-8000-0000000000a1'
OTHER_SDK = 'a1b2c3d4-0000-4000-8000-0000000000b2'
UNKNOWN_SDK = 'a1b2c3d4-0000-4000-8000-0000000000c3'
TASK = 'example/target#1866'
GIT_ENV = {'GIT_CONFIG_GLOBAL': '/dev/null', 'GIT_CONFIG_NOSYSTEM': '1'}


def git(*args, cwd=None):
    subprocess.run(['git', *args], cwd=cwd, env={**os.environ, **GIT_ENV}, check=True, capture_output=True, timeout=60)


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='task-1866-')
        self.addCleanup(self.tmp.cleanup)
        self.base = Path(os.path.realpath(self.tmp.name))
        self.ws = self.base / 'ws'
        (self.ws / 'bin').mkdir(parents=True)
        shutil.copytree(ROOT / 'hooks/lib', self.ws / 'hooks/lib', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        shutil.copy2(ROOT / 'bin/new-task-gate.py', self.ws / 'bin/new-task-gate.py')
        self.repo = self.base / 'repo'
        git('init', '-q', '-b', 'main', str(self.repo))
        self.elsewhere = self.base / 'elsewhere'
        self.elsewhere.mkdir()
        self.session(OWN, OWN_SDK)
        self.session(OTHER, OTHER_SDK)

    def session(self, name, sdk, directory=None):
        directory = directory or self.ws / 'sessions' / name
        directory.mkdir(parents=True, exist_ok=True)
        (directory / 'session.jsonl').write_text(json.dumps({'id': name, 'sdkSessionId': sdk}) + '\n')
        return directory

    def clean_env(self, **extra):
        env = {'PATH': os.environ['PATH'], 'HOME': str(self.base / 'home'), **GIT_ENV}
        env.update(extra)
        return env

    def native(self, **extra):
        """A Craft-hosted native Bash environment: the workspace marker, no session directory."""
        return self.clean_env(**{'CRAFT_WORKSPACE_PATH': str(self.ws), **extra})

    def run_helper(self, env, repo=None, scope=None, task=TASK):
        command = [sys.executable, str(self.ws / 'bin/new-task-gate.py'), '--id', task,
                   '--repo', str(repo or self.repo), '--claim', 'Repair the native bootstrap']
        if scope:
            command += ['--scope', str(scope)]
        return subprocess.run(command, cwd=self.elsewhere, env=env, text=True, capture_output=True, timeout=60)

    def task_files(self):
        return sorted(str(p.relative_to(self.ws)) for p in (self.ws / 'sessions').glob('*/tasks/*/think-gate.json'))


class NativeBootstrap(Fixture):
    def test_native_process_with_only_the_host_sdk_id_creates_its_own_planned_task(self):
        result = self.run_helper(self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK))
        self.assertEqual(result.returncode, 0, result.stderr)
        files = self.task_files()
        self.assertEqual(len(files), 1, files)
        self.assertTrue(files[0].startswith('sessions/' + OWN + '/tasks/'), files)
        saved = json.loads((self.ws / files[0]).read_text())
        self.assertEqual((saved['status'], saved['sessionId'], saved['task_id'], saved['ticket']), ('planned', OWN, TASK, TASK))
        self.assertEqual(saved['repo_root'], str(self.repo))
        self.assertEqual(saved['scope_paths'], [str(self.repo)])
        self.assertEqual(result.stdout.strip(), str(self.ws / files[0]))
        # The other session is untouched, and a second run never overwrites.
        self.assertFalse((self.ws / 'sessions' / OTHER / 'tasks').exists())
        again = self.run_helper(self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK))
        self.assertEqual(again.returncode, 2)
        self.assertIn('already exists', again.stderr)
        self.assertEqual(self.task_files(), files)

    def test_native_process_with_a_matching_session_directory_still_works(self):
        env = self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK, CRAFT_SESSION_DIR=str(self.ws / 'sessions' / OWN))
        self.assertEqual(self.run_helper(env).returncode, 0)
        self.assertEqual(len(self.task_files()), 1)

    def test_without_any_host_session_binding_the_helper_still_fails_closed(self):
        for env in (self.clean_env(), self.clean_env(CRAFT_WORKSPACE_PATH=str(self.ws))):
            with self.subTest(env=sorted(env)):
                result = self.run_helper(env)
                self.assertEqual(result.returncode, 2)
                self.assertIn('verified current-session directory required', result.stderr)
        self.assertEqual(self.task_files(), [])

    def assertRefused(self, env, text=None, **kwargs):
        result = self.run_helper(env, **kwargs)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertEqual(result.stdout, '')
        if text:
            self.assertIn(text, result.stderr)
        self.assertEqual(self.task_files(), [])
        return result

    def test_spoofed_malformed_or_unknown_sdk_id_is_refused(self):
        for sdk in (UNKNOWN_SDK, 'not-a-uuid', OWN_SDK.upper(), OWN_SDK + '0', '../' + OWN):
            with self.subTest(sdk=sdk):
                self.assertRefused(self.native(CLAUDE_CODE_SESSION_ID=sdk, CRAFT_WORKSPACE_PATH=str(self.ws)))

    def test_foreign_sdk_id_cannot_redirect_a_named_own_session(self):
        # Own directory named by the host, another session's SDK id supplied.
        self.assertRefused(self.native(CLAUDE_CODE_SESSION_ID=OTHER_SDK, CRAFT_SESSION_DIR=str(self.ws / 'sessions' / OWN)),
                           'different session')
        # And the reverse: a foreign directory named, own SDK id supplied.
        self.assertRefused(self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK, CRAFT_SESSION_DIR=str(self.ws / 'sessions' / OTHER)),
                           'different session')
        self.assertRefused(self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK, CRAFT_AGENT_SESSION_DIR=str(self.ws / 'sessions' / OTHER)),
                           'different session')

    def test_a_conflicting_second_identity_variable_is_refused(self):
        for name in ('CRAFT_SESSION_ID', 'CRAFT_AGENT_SESSION_ID', 'CLAUDE_SESSION_ID', 'SESSION_ID'):
            with self.subTest(name=name):
                self.assertRefused(self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK, **{name: OTHER}), 'different session')

    def test_ambiguous_sdk_id_is_refused_rather_than_guessed(self):
        self.session('twin-session', OWN_SDK)
        self.assertRefused(self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK))

    def test_symlinked_or_misnamed_session_directories_never_match(self):
        shutil.rmtree(self.ws / 'sessions' / OWN)
        real = self.session('hidden-real', OWN_SDK, directory=self.base / 'elsewhere/real-session')
        (self.ws / 'sessions' / OWN).symlink_to(real)
        self.assertRefused(self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK))
        (self.ws / 'sessions' / OWN).unlink()
        self.session('renamed', OWN_SDK).joinpath('session.jsonl').write_text(json.dumps({'id': 'different', 'sdkSessionId': OWN_SDK}) + '\n')
        self.assertRefused(self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK))

    def test_a_declared_workspace_that_is_not_the_installed_one_is_refused(self):
        foreign = self.base / 'foreign-ws'
        self.session(OWN, OWN_SDK, directory=foreign / 'sessions' / OWN)
        for name in ('CRAFT_AGENT_WORKSPACE', 'CRAFT_WORKSPACE_PATH', 'CRAFT_WORKSPACE_DIR'):
            with self.subTest(name=name):
                self.assertRefused(self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK, **{name: str(foreign)}), 'installed scaffold')
        self.assertFalse((foreign / 'sessions' / OWN / 'tasks').exists())

    def test_disagreeing_workspace_variables_are_refused_without_an_installed_workspace(self):
        # A source checkout (no sessions/ beside the helper) trusts exactly one declared workspace.
        shutil.copytree(self.ws, self.base / 'src-ws', ignore=shutil.ignore_patterns('sessions'))
        other = self.base / 'src-ws-2'
        other.mkdir()
        env = self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK, CRAFT_AGENT_WORKSPACE=str(other), CRAFT_WORKSPACE_PATH=str(self.base / 'src-ws'))
        result = subprocess.run([sys.executable, str(self.base / 'src-ws/bin/new-task-gate.py'), '--id', TASK, '--repo', str(self.repo),
                                 '--claim', 'x'], cwd=self.elsewhere, env=env, text=True, capture_output=True, timeout=60)
        self.assertEqual(result.returncode, 2)
        self.assertIn('disagree', result.stderr)

    def test_repository_or_scope_inside_any_session_tree_is_refused(self):
        env = self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK)
        for session in (OTHER, OWN):
            nested = self.ws / 'sessions' / session / 'checkout'
            git('init', '-q', '-b', 'main', str(nested))
            with self.subTest(repo=session):
                self.assertRefused(env, 'sessions tree', repo=nested)
        inside = self.ws / 'sessions' / OTHER
        self.assertRefused(env, 'within the named repository', scope=inside)
        # A scope outside the repository is already refused by the shared parser.
        self.assertRefused(env, 'within the named repository', scope=self.elsewhere)

    def test_an_unmatched_sdk_id_never_falls_back_to_a_named_session_directory(self):
        # Review finding: an unregistered/ambiguous id must not leave a raw directory trusted.
        for name in ('CRAFT_SESSION_DIR', 'CRAFT_AGENT_SESSION_DIR', 'CLAUDE_SESSION_DIR'):
            for session in (OTHER, OWN):
                with self.subTest(name=name, session=session):
                    self.assertRefused(self.native(CLAUDE_CODE_SESSION_ID=UNKNOWN_SDK, **{name: str(self.ws / 'sessions' / session)}),
                                       'does not uniquely match')
        self.session('twin-session', OWN_SDK)
        self.assertRefused(self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK, CRAFT_SESSION_DIR=str(self.ws / 'sessions' / OTHER)))

    def test_the_binding_applies_to_any_session_variable_without_a_craft_marker(self):
        # Review finding: a CLAUDE_SESSION_DIR alone must not skip the SDK binding.
        for name in ('CLAUDE_SESSION_DIR', 'CRAFT_AGENT_SESSION_DIR'):
            with self.subTest(name=name):
                self.assertRefused(self.clean_env(CLAUDE_CODE_SESSION_ID=UNKNOWN_SDK, **{name: str(self.ws / 'sessions' / OTHER)}),
                                   'does not uniquely match')
                self.assertRefused(self.clean_env(CLAUDE_CODE_SESSION_ID=OWN_SDK, **{name: str(self.ws / 'sessions' / OTHER)}),
                                   'different session')
        self.assertRefused(self.clean_env(CLAUDE_CODE_SESSION_ID=OWN_SDK, SESSION_ID=OTHER), 'different session')

    def test_router_sealed_variables_cannot_redirect_a_bound_native_session(self):
        # Review finding: CCP_HOOK_INPUT_JSON made the resolver's import-time correction rewrite the bound directory.
        for session in (OWN, OTHER):
            anchors = self.ws / 'sessions' / session / 'meta/claude-turn-anchors.json'
            anchors.parent.mkdir(parents=True)
            anchors.write_text(json.dumps({'anchors': {'m1': {'sdkSessionId': OWN_SDK if session == OWN else OTHER_SDK}}}))
        for name, value in (('CCP_HOOK_INPUT_JSON', json.dumps({'session_id': OTHER_SDK})),
                            ('CCP_CRAFT_ROUTER_BOUND_SDK_ID', OTHER_SDK), ('CCP_CRAFT_ROUTER_SESSION_UNRESOLVED', '1')):
            with self.subTest(name=name):
                self.assertRefused(self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK, **{name: value}), 'router-sealed')
        self.assertEqual(self.run_helper(self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK)).returncode, 0)
        self.assertTrue(self.task_files()[0].startswith('sessions/' + OWN + '/'))

    def test_the_sdk_id_may_also_appear_in_native_session_id_variables(self):
        # Review finding: native hosts set CLAUDE_SESSION_ID/SESSION_ID to the same SDK id.
        env = self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK, CLAUDE_SESSION_ID=OWN_SDK, SESSION_ID=OWN_SDK)
        self.assertEqual(self.run_helper(env).returncode, 0)
        self.assertTrue(self.task_files()[0].startswith('sessions/' + OWN + '/'))

    def test_a_working_clone_in_the_own_session_data_directory_is_allowed(self):
        clone = self.ws / 'sessions' / OWN / 'data' / 'clone'
        git('init', '-q', '-b', 'main', str(clone))
        self.assertEqual(self.run_helper(self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK), repo=clone).returncode, 0)
        foreign = self.ws / 'sessions' / OTHER / 'data' / 'clone'
        git('init', '-q', '-b', 'main', str(foreign))
        result = self.run_helper(self.native(CLAUDE_CODE_SESSION_ID=OWN_SDK), repo=foreign, task='example/target#1867')
        self.assertEqual(result.returncode, 2)
        self.assertIn('sessions tree', result.stderr)
        self.assertEqual(len(self.task_files()), 1)

    def test_a_craft_host_marker_is_required_to_apply_the_sdk_binding(self):
        # Outside a Craft host (no CRAFT_* marker) nothing is bound: the existing path stands and fails closed.
        result = self.run_helper(self.clean_env(CLAUDE_CODE_SESSION_ID=OWN_SDK))
        self.assertEqual(result.returncode, 2)
        self.assertIn('verified current-session directory required', result.stderr)
        self.assertEqual(self.task_files(), [])

    def test_installed_copy_without_an_sdk_id_keeps_the_existing_environment_path(self):
        env = self.clean_env(CRAFT_SESSION_DIR=str(self.ws / 'sessions' / OWN), CRAFT_AGENT_WORKSPACE=str(self.ws))
        self.assertEqual(self.run_helper(env).returncode, 0)
        self.assertEqual(len(self.task_files()), 1)


class HookAdmission(Fixture):
    """The real PreToolUse hook, in the router's verified environment."""

    def hook(self, command):
        env = self.clean_env(CRAFT_SESSION_DIR=str(self.ws / 'sessions' / OWN), CRAFT_AGENT_WORKSPACE=str(self.ws))
        payload = {'session_id': OWN_SDK, 'hook_event_name': 'PreToolUse', 'tool_name': 'Bash', 'cwd': str(self.repo),
                   'tool_input': {'command': command}}
        return subprocess.run(['bash', str(ROOT / 'hooks/bash/task-mutation-guard.sh')], input=json.dumps(payload),
                              env=env, text=True, capture_output=True, timeout=120)

    def literal(self, *extra, repo=None):
        return shlex.join(['python3', str(ROOT / 'bin/new-task-gate.py'), '--id', TASK, '--repo', str(repo or self.repo),
                           '--claim', 'Repair', *extra])

    def test_hook_admits_the_literal_form_and_refuses_variations(self):
        self.assertEqual(self.hook(self.literal()).returncode, 0)
        nested = self.ws / 'sessions' / OTHER / 'checkout'
        git('init', '-q', '-b', 'main', str(nested))
        refused = self.hook(self.literal(repo=nested))
        self.assertEqual(refused.returncode, 2)
        self.assertIn('sessions tree', refused.stderr)
        helper = str(ROOT / 'bin/new-task-gate.py')
        for command in ('cd ' + str(self.repo) + ' && ' + self.literal(),
                        'CLAUDE_CODE_SESSION_ID=' + OTHER_SDK + ' ' + self.literal(),
                        'CRAFT_SESSION_DIR=' + str(self.ws / 'sessions' / OTHER) + ' ' + self.literal(),
                        'env CLAUDE_CODE_SESSION_ID=' + OTHER_SDK + ' ' + self.literal(),
                        'bash -c ' + shlex.quote(self.literal()),
                        'python3 -B ' + helper + ' --id ' + TASK + ' --repo ' + str(self.repo) + ' --claim Repair',
                        'python3.11 ' + helper + ' --id ' + TASK + ' --repo ' + str(self.repo) + ' --claim Repair',
                        'echo ready; ' + self.literal(),
                        'CRAFT_SESSION_DIR=' + str(self.ws / 'sessions' / OTHER) + ' ' + helper + ' --id ' + TASK + ' --repo ' + str(self.repo) + ' --claim Repair',
                        helper + ' --id ' + TASK + ' --repo ' + str(self.repo) + ' --claim Repair',
                        'cd ' + str(ROOT / 'bin') + ' && python3 ./new-task-gate.py --id ' + TASK + ' --repo ' + str(self.repo) + ' --claim Repair',
                        'env -u CLAUDE_CODE_SESSION_ID ' + self.literal(),
                        'sh -c ' + shlex.quote('bash -c ' + shlex.quote(self.literal())),
                        'python3 -m cProfile ' + helper + ' --id ' + TASK + ' --repo ' + str(self.repo) + ' --claim Repair',
                        'if true; then CRAFT_SESSION_DIR=/x ' + self.literal() + '; fi',
                        'for i in 1; do CRAFT_SESSION_DIR=/x ' + self.literal() + '; done',
                        'bash -lc ' + shlex.quote(self.literal()),
                        'sh -ec ' + shlex.quote(self.literal()),
                        'bash -o pipefail -c ' + shlex.quote(self.literal()),
                        'eval ' + shlex.quote(self.literal()),
                        'source ' + helper, '. ' + helper,
                        'uv run python3 ' + helper + ' --id ' + TASK + ' --repo ' + str(self.repo) + ' --claim Repair',
                        'pyenv exec python ' + helper + ' --id ' + TASK + ' --repo ' + str(self.repo) + ' --claim Repair',
                        'pypy3 ' + helper + ' --id ' + TASK + ' --repo ' + str(self.repo) + ' --claim Repair',
                        'bash <<EOF\n' + self.literal() + '\nEOF',
                        'sudo bash <<EOF\n' + self.literal() + '\nEOF', 'env X=1 bash <<EOF\n' + self.literal() + '\nEOF',
                        'cd /tmp && bash <<EOF\n' + self.literal() + '\nEOF', 'echo hi; sh <<EOF\n' + self.literal() + '\nEOF',
                        '(bash <<EOF\n' + self.literal() + '\nEOF', 'xargs sh <<EOF\n' + self.literal() + '\nEOF',
                        '/usr/bin/env bash <<EOF\n' + self.literal() + '\nEOF', 'timeout 5 bash <<EOF\n' + self.literal() + '\nEOF',
                        'echo <<< T\n' + self.literal() + '\nT',
                        'echo "<<EOF"\n' + self.literal() + '\nEOF', "echo '<<EOF'\n" + self.literal() + '\nEOF',
                        '# <<EOF\n' + self.literal() + '\nEOF', 'git commit -m "a <<EOF"\n' + self.literal() + '\nEOF',
                        'cat # <<EOF\n' + self.literal() + '\nEOF',
                        'cat=x bash <<EOF\n' + self.literal() + '\nEOF', 'tee=x sh <<EOF\n' + self.literal() + '\nEOF',
                        'cat \\<<EOF\n' + self.literal() + '\nEOF',
                        'bash -s \\\ncat <<EOF\n' + self.literal() + '\nEOF',
                        'git -c alias.x=!sh x <<EOF\n' + self.literal() + '\nEOF',
                        'cat <<EOF\n$(CRAFT_SESSION_DIR=/x ' + self.literal() + ')\nEOF',
                        'cat <<EOF\n`' + self.literal() + '`\nEOF',
                        'sh <<' + "'EOF'" + '\nCRAFT_SESSION_DIR=/x ' + self.literal() + '\nEOF',
                        '{ CRAFT_SESSION_DIR=/x ' + self.literal() + '; }',
                        'case x in x) CRAFT_SESSION_DIR=/x ' + self.literal() + ';; esac',
                        'bash -c -e ' + shlex.quote(self.literal()),
                        'env -S ' + shlex.quote(self.literal()),
                        'time -p ' + self.literal(),
                        'find . -maxdepth 0 -exec ' + self.literal() + ' \\;',
                        'nice -n 5 env FOO=1 ' + self.literal(),
                        'timeout 5 ' + self.literal(),
                        self.literal() + ' --session ' + OTHER,
                        self.literal() + ' ; touch x',
                        self.literal('--id', 'example/target#7')):
            with self.subTest(command=command):
                self.assertEqual(self.hook(command).returncode, 2)
        # Only executions are refused: reading, listing or staging the file is ordinary work.
        for command in ('cat ' + helper, 'rg -n new-task-gate ' + str(ROOT / 'skills/think'),
                        'git -C ' + str(self.repo) + ' add ' + helper, 'python3 -m py_compile ' + helper,
                        'git -C ' + str(self.repo) + ' commit --allow-empty -m ' + shlex.quote('docs: run python3 ' + helper + ' --id x'),
                        'python3 -V ' + str(ROOT / 'hooks/README.md'),
                        'time git -C ' + str(self.repo) + ' add ' + helper, 'env LC_ALL=C git -C ' + str(self.repo) + ' diff -- ' + helper,
                        'timeout 5 git -C ' + str(self.repo) + ' diff --stat ' + helper, 'nice cat ' + helper,
                        'command -v new-task-gate.py', 'xargs grep -l new-task-gate.py',
                        'python3 -m pytest ' + helper, 'python3 -m mypy ' + helper, 'python3 scripts/check_x.py ' + helper,
                        'bash -n ' + helper,
                        'git -C ' + str(self.repo) + ' commit --allow-empty -F - <<' + "'EOF'" + '\nDocument the helper\n\nSee python3 ' + helper + ' in the think skill.\nEOF',
                        'git -C ' + str(self.repo) + ' commit --allow-empty -m "$(cat <<' + "'EOF'" + '\nUse new-task-gate.py as documented\nEOF\n)"',
                        'for f in ' + helper + '; do ls $f; done'):
            with self.subTest(command=command):
                self.assertEqual(self.hook(command).returncode, 0, self.hook(command).stderr)
        # Documented fail-closed trade-off: heredoc bodies are never trusted as data (every
        # earlier attempt to strip them let a real command hide), so a body line that itself
        # starts with the helper at a command position is refused, with the same explanation.
        for command in ('git -C ' + str(self.repo) + ' commit --allow-empty -m "$(cat <<' + "'EOF'" + '\nnew-task-gate.py binds the session\nEOF\n)"',
                        'cat <<EOF > ' + str(self.base / 'notes.md') + '\npython3 ' + helper + ' --id x\nEOF'):
            with self.subTest(command=command):
                refused = self.hook(command)
                self.assertEqual(refused.returncode, 2)
                self.assertIn('literal command', refused.stderr)
        # An empty body, an unclosed earlier quote and an indented terminator cannot hide a real command.
        run = 'CRAFT_SESSION_DIR=/x ' + self.literal()
        for command in ('cat > f <<EOF\nEOF\n' + run + '\nEOF', "echo '\ncat <<EOF\n'; " + run + '\nEOF',
                        'cat <<EOF\n x\n EOF\n' + run + '\nEOF'):
            with self.subTest(command=command):
                self.assertEqual(self.hook(command).returncode, 2)


class MultilineProbe(Fixture):
    def setUp(self):
        super().setUp()
        snippet = json.loads((ROOT / 'hooks/settings-snippet.json').read_text())['hooks']['PreToolUse']
        self.hooks = [h['command'].replace('/path/to/claude-configs-public', str(ROOT))
                      for group in snippet if group.get('matcher') == 'Bash' for h in group['hooks']]
        git('-c', 'user.name=F', '-c', 'user.email=f@example.invalid', 'commit', '-q', '--allow-empty', '-m', 'seed', cwd=self.repo)

    def run_hooks(self, command):
        payload = json.dumps({'session_id': OWN_SDK, 'hook_event_name': 'PreToolUse', 'tool_name': 'Bash',
                              'cwd': str(self.repo), 'tool_input': {'command': command}})
        env = self.clean_env()
        def one(path):
            result = subprocess.run(['bash', path], input=payload, env=env, text=True, capture_output=True, timeout=120)
            return os.path.basename(path), result.returncode, result.stderr
        with ThreadPoolExecutor(8) as pool:
            return list(pool.map(one, self.hooks))

    def refusers(self, command):
        return {name: stderr for name, code, stderr in self.run_hooks(command) if code}

    def test_read_only_diagnostic_probes_pass_every_bash_guard(self):
        probes = [
            'cd %s\necho "== git"\ngit --version' % self.repo,
            'cd %s\ngit --version' % self.repo,
            'cd %s\ngit status --short' % self.repo,
            'echo "== auth"\ngh auth status 2>&1 | head -20\ngit --version',
            'cd %s\necho "== auth"\ngh auth status 2>&1 | head -20\ngit --version' % self.repo,
        ]
        for probe in probes:
            with self.subTest(probe=probe):
                self.assertEqual(self.refusers(probe), {})
                self.assertEqual(released_read_verdict(probe), 0)

    def test_mutating_multiline_commands_keep_their_independent_guards(self):
        repo = str(self.repo)
        cases = {
            'cd %s\ngit commit --allow-empty -m "no ticket"' % repo: {'branch-guard.sh', 'ticket-required.sh', 'destructive-guard.sh'},
            'cd %s\ngit push --force origin main' % repo: {'destructive-guard.sh', 'branch-guard.sh'},
            'cd %s\ngit status\ngit push origin main' % repo: {'branch-guard.sh', 'destructive-guard.sh'},
            'echo hi\ngh pr create --title x': {'task-mutation-guard.sh'},
            'echo hi\ngh issue close 1': {'task-mutation-guard.sh'},
            'cd %s\nrm -rf /' % repo: {'destructive-guard.sh'},
            'git --version\necho "$(gh auth token)"': {'task-mutation-guard.sh', 'destructive-guard.sh'},
        }
        for command, expected in cases.items():
            with self.subTest(command=command):
                refused = self.refusers(command)
                self.assertTrue(expected <= set(refused), (expected, sorted(refused)))
                self.assertNotEqual(released_read_verdict(command), 0)

    def test_token_printing_commands_are_never_proven_reads(self):
        for command in ('gh auth status -t', 'gh auth status --show-token', 'gh auth status --show', 'gh auth status -ht github.com',
                        'gh auth status --json hosts', 'gh auth status --template x', 'gh auth token', 'gh auth status --hostname',
                        'gh auth status --hostname=bad_host', 'gh auth status -h github.com extra',
                        'echo hi\ngh auth status -t', 'echo hi\ngh auth token',
                        'cd %s\ngh auth status --show-token\ngit --version' % self.repo):
            with self.subTest(command=command):
                self.assertNotEqual(released_read_verdict(command), 0)
        for command in ('echo hi\ngh auth token', 'echo hi\ngh auth status --show-token'):
            with self.subTest(command=command):
                self.assertIn('task-mutation-guard.sh', self.refusers(command))
        for command in ('gh auth status', 'gh auth status -a', 'gh auth status --hostname github.com',
                        'gh auth status -h github.com --no-refresh'):
            with self.subTest(command=command):
                self.assertEqual(released_read_verdict(command), 0)

    def test_probe_size_limits_are_exact(self):
        self.assertEqual(released_read_verdict('\n'.join(['echo ok'] * 32)), 0)
        self.assertNotEqual(released_read_verdict('\n'.join(['echo ok'] * 33)), 0)
        padded = '\n'.join(['echo ' + 'x' * 200] * 2)
        self.assertEqual(released_read_verdict(padded), 0)
        self.assertNotEqual(released_read_verdict('echo ok\necho ' + 'x' * 8200), 0)

    def test_a_line_that_needs_another_is_never_proven(self):
        for command in ('ls\nbash evil.sh', 'cd /tmp\nbash evil.sh', 'ls\n. ./evil.sh', 'echo "open\nclose"', 'echo a \\\nb',
                        'echo a\n# comment', 'for f in a b\ndo\n echo $f\ndone', 'ls\nredis-cli FLUSHALL',
                        'echo a\r\necho b', 'cat <<EOF\nx\nEOF', 'echo $(id)\necho b', 'echo a &\necho b',
                        'echo hi > out.txt\necho b', 'X=1\necho b', 'cd /tmp\ngit --version\n' * 17):
            with self.subTest(command=command):
                self.assertNotEqual(released_read_verdict(command), 0)


if __name__ == '__main__':
    unittest.main()
