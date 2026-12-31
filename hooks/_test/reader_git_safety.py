#!/usr/bin/env python3
"""Synthetic real-effects controls for #1122 and P0.9; never user remotes."""
import json
import importlib.util
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import unittest

import task_keyed_gates as fixture

ROOT = Path(__file__).resolve().parents[2]


class Safety(unittest.TestCase):
    def setUp(self):
        self.g = fixture.Gates(methodName="runTest")
        self.g.setUp()
        self.addCleanup(self.g.tearDown)
        self.repo = self.g.repo
        self.env = dict(self.g.env, GIT_CONFIG_GLOBAL="/dev/null", GIT_CONFIG_NOSYSTEM="1",
                        GIT_AUTHOR_NAME="Fixture", GIT_AUTHOR_EMAIL="fixture@example.org",
                        GIT_COMMITTER_NAME="Fixture", GIT_COMMITTER_EMAIL="fixture@example.org")
        home = self.g.ws / 'home'
        home.mkdir()
        self.env['HOME'] = str(home)
        self.git("checkout", "-q", "-B", "main")
        self.git("commit", "-q", "--allow-empty", "-m", "seed")
        self.git("remote", "add", "origin", "https://github.com/siege-analytics/synthetic.git")

    def test_git_version_is_read_only_without_a_repository_root(self):
        import task_actions
        command = "git --version"
        self.assertTrue(task_actions.reader(shlex.split(command)))
        self.assertTrue(task_actions._released_read_classifier().git_ok(["--version"]))
        self.g.assertGate(0, command, cwd=self.g.ws, env=self.env)
        result = subprocess.run(command, shell=True, cwd=self.g.ws, env=self.env,
                                check=True, capture_output=True, text=True, timeout=10)
        self.assertIn("git version", result.stdout)
        self.g.assertGate(0, "git --version && git init", cwd=self.g.ws, env=self.env)

    def test_pr_policy_protects_file_without_blocking_repository_root(self):
        policy = Path(self.env['HOME']) / '.claude/github-pr-policy.json'
        policy.parent.mkdir(); policy.write_text('{"schema_version":1,"grants":[]}')
        self.g.assertGate(0, "git --version && git init", cwd=self.g.ws, env=self.env)
        self.g.assertGate(2, f"printf %s x > {shlex.quote(str(policy))}", cwd=self.g.ws, env=self.env)
        self.g.assertGate(2, f"rm -rf {shlex.quote(str(policy.parent))}", cwd=self.g.ws, env=self.env)
        payload = self.g.ws / 'payload'; payload.mkdir()
        for command in [f'mv {shlex.quote(str(policy.parent))} {shlex.quote(str(payload))}',
                        f'cp -r {shlex.quote(str(payload))}/. {shlex.quote(str(policy.parent))}',
                        f'rsync -a --delete {shlex.quote(str(payload))}/ {shlex.quote(str(policy.parent))}/',
                        f'rsync -a {shlex.quote(str(payload))}/ {shlex.quote(str(policy.parent))}/ --delete',
                        f'chmod -R 777 {shlex.quote(str(policy.parent))}']:
            self.g.assertGate(2, command, cwd=self.g.ws, env=self.env)

    def test_no_optional_locks_global_preserves_reads_and_mutation_denials(self):
        import task_actions
        target = shlex.quote(str(self.repo))
        prefixes = ['git --no-optional-locks -C '+target,
                    'git -C '+target+' --no-optional-locks',
                    'git --no-optional-locks -C '+target+' --no-optional-locks -C .']
        before = ((self.repo/'.git/config').read_bytes(), self.git('rev-parse', 'HEAD'))
        for prefix in prefixes:
            command = prefix+' status --short --ignored --untracked-files=normal'
            with self.subTest(command=command):
                self.assertTrue(task_actions.reader(shlex.split(command)))
                self.assertTrue(task_actions._released_read_classifier().git_ok(shlex.split(command)[1:]))
                self.g.assertGate(0, command, env=self.env)
                subprocess.run(command, shell=True, cwd=self.repo, env=self.env,
                               check=True, capture_output=True, timeout=15)
        for suffix in ['commit --allow-empty -m denied', 'update-ref refs/heads/denied HEAD']:
            command = prefixes[0]+' '+suffix
            with self.subTest(command=command):
                self.assertFalse(task_actions.reader(shlex.split(command)))
                self.g.assertGate(0, command, env=self.env)
        self.g.task('o/r#locked-git', self.repo, status='reviewing')
        self.env['CCP_TASK_ID'] = 'o/r#locked-git'
        for suffix in ['commit --allow-empty -m denied', 'update-ref refs/heads/denied HEAD',
                       '-c core.fsmonitor=/tmp/helper status', '--git-dir=/tmp/foreign status',
                       '--unknown-option status']:
            command = prefixes[0]+' '+suffix
            with self.subTest(command=command):
                self.assertFalse(task_actions.reader(shlex.split(command)))
                self.g.assertGate(2, command, env=self.env)
        self.assertEqual(((self.repo/'.git/config').read_bytes(), self.git('rev-parse', 'HEAD')), before)
        self.assertEqual(self.git('for-each-ref', 'refs/heads/denied'), '')

    def test_ref_name_validation_does_not_require_a_mutation_task(self):
        name = 'feat/ref-validation'
        target = shlex.quote(str(self.repo))
        commands = [
            'git check-ref-format --branch '+name,
            'git check-ref-format --normalize refs//heads/'+name,
            'git check-ref-format --allow-onelevel main',
            'git check-ref-format --refspec-pattern "refs/heads/*"',
            'git -C '+target+' branch --list '+name+'; git -C '+target+' check-ref-format --branch '+name,
        ]
        before = (self.git('for-each-ref', '--format=%(refname) %(objectname)'),
                  (self.repo/'.git/config').read_bytes())
        for command in commands:
            with self.subTest(command=command):
                self.g.assertGate(0, command, env=self.env)
                subprocess.run(command, shell=True, cwd=self.repo, env=self.env,
                               check=True, capture_output=True, timeout=15)
        invalid = 'git check-ref-format --branch invalid..name'
        self.g.assertGate(0, invalid, env=self.env)
        result = subprocess.run(invalid, shell=True, cwd=self.repo, env=self.env,
                                capture_output=True, timeout=15)
        self.assertNotEqual(result.returncode, 0, 'Git, not task authorization, validates the name')
        sentinel = self.repo/'ref-validation-effect'
        self.g.task('o/r#ref-validation', self.repo, status='reviewing')
        self.env['CCP_TASK_ID'] = 'o/r#ref-validation'
        for command in ('git branch '+name, 'git update-ref refs/heads/'+name+' HEAD',
                        commands[0]+' && touch '+shlex.quote(str(sentinel))):
            self.g.assertGate(2, command, env=self.env)
        self.assertFalse(sentinel.exists())
        self.assertEqual((self.git('for-each-ref', '--format=%(refname) %(objectname)'),
                          (self.repo/'.git/config').read_bytes()), before)

    def test_symbolic_ref_inspection_is_read_only_but_ref_edits_are_not(self):
        before = self.git('symbolic-ref', 'HEAD')
        for flags in ('', '--short', '-q --short', '--quiet --short', '--'):
            command = 'git symbolic-ref '+flags+' HEAD'
            with self.subTest(command=command):
                self.g.assertGate(0, command, env=self.env)
                result = subprocess.run(command, shell=True, cwd=self.repo, env=self.env,
                                        check=True, capture_output=True, timeout=15)
                self.assertTrue(result.stdout.strip())
        self.g.task('o/r#symbolic-ref', self.repo, status='reviewing')
        self.env['CCP_TASK_ID'] = 'o/r#symbolic-ref'
        for tail in ('HEAD refs/heads/other', '--short HEAD refs/heads/other', '-d HEAD',
                     '--delete HEAD', '-m reason HEAD refs/heads/other', '--unknown HEAD', ''):
            self.g.assertGate(2, 'git symbolic-ref '+tail, env=self.env)
        sentinel = self.repo/'symbolic-ref-effect'
        self.g.assertGate(2, 'git symbolic-ref --short HEAD && touch '+shlex.quote(str(sentinel)), env=self.env)
        self.assertFalse(sentinel.exists())
        self.assertEqual(self.git('symbolic-ref', 'HEAD'), before)

    def test_bundle_inspection_reads_are_not_bundle_mutations(self):
        bundle = self.g.ws / 'preserved.bundle'
        self.git('bundle', 'create', str(bundle), 'HEAD')
        for command in ['git bundle list-heads ' + str(bundle),
                        'git bundle list-heads ' + str(bundle) + ' HEAD',
                        'git bundle list-heads ' + str(bundle) + ' | wc -l',
                        'git bundle verify ' + str(bundle),
                        'git bundle verify --quiet ' + str(bundle)]:
            self.g.assertGate(0, command, env=self.env)
        absent = self.g.ws/'must-not-create.bundle'
        self.g.task('o/r#bundle', self.repo, status='reviewing')
        self.env['CCP_TASK_ID'] = 'o/r#bundle'
        for tail in ['create '+str(absent)+' HEAD', 'unbundle '+str(bundle),
                     'list-heads --output='+str(absent)+' '+str(bundle),
                     'list-heads '+str(bundle)+' --unexpected',
                     'verify --unexpected '+str(bundle), 'verify '+str(bundle)+' extra']:
            self.g.assertGate(2, 'git bundle '+tail, env=self.env)
        self.g.assertGate(2, 'git bundle list-heads '+str(bundle)+' && touch '+str(self.repo/'outside'), env=self.env)
        self.assertFalse(absent.exists())
        self.assertFalse((self.repo/'outside').exists())

    def test_bare_fsck_reads_preserve_actual_repository(self):
        import hashlib
        mirror = self.g.ws/'mirror.git'
        self.git('clone', '--mirror', str(self.repo), str(mirror))
        def inventory():
            return {str(p.relative_to(mirror)): (p.stat().st_mode, hashlib.sha256(p.read_bytes()).hexdigest())
                    for p in mirror.rglob('*') if p.is_file()}
        before = inventory()
        for flags in ['', '--full --strict', '--connectivity-only --no-dangling', '--no-reflogs --unreachable']:
            command = 'git -C '+str(mirror)+' fsck '+flags
            self.g.assertGate(0, command, env=self.env)
            subprocess.run(['git', '-C', str(mirror), 'fsck', *flags.split()], env=self.env,
                           check=True, capture_output=True, timeout=15)
        self.g.task('o/r#fsck', mirror, status='reviewing')
        self.env['CCP_TASK_ID'] = 'o/r#fsck'
        for flags in ['--lost-found', '--full --lost-found', '--unexpected', '--output=outside']:
            self.g.assertGate(2, 'git -C '+str(mirror)+' fsck '+flags, env=self.env)
        self.g.assertGate(2, 'git -C '+str(mirror)+' fsck --full && touch '+str(self.repo/'outside'), env=self.env)
        self.assertEqual(inventory(), before)
        self.assertFalse((mirror/'lost-found').exists())
        self.assertFalse((self.repo/'outside').exists())

    def ascii_environment(self):
        environment = dict(self.env, LC_ALL='C', LANG='C', PYTHONUTF8='0', PYTHONCOERCECLOCALE='0')
        environment.pop('PYTHONIOENCODING', None)
        return environment

    def test_ticket_unicode_messages_preserve_decision_in_ascii_locale(self):
        for escaped in (False, True):
            for message, code in (('café subject only', 2), ('café Refs: #1107', 0)):
                command = 'git commit --allow-empty -m ' + shlex.quote(message)
                payload = fixture.craft_payload(tool_name='Bash', cwd=str(self.repo),
                                                tool_input={'command': command})
                result = subprocess.run(['bash', str(ROOT / 'hooks/git/ticket-required.sh')],
                                        input=json.dumps(payload, ensure_ascii=escaped).encode('utf-8'),
                                        env=self.ascii_environment(), capture_output=True, timeout=20)
                self.assertEqual(result.returncode, code, result.stderr.decode('utf-8', 'replace'))

    def test_json_extractor_uses_utf8_bytes_and_preserves_fallback_semantics(self):
        cases = [
            ('{"value":"café"}'.encode('utf-8'), ['value'], 'café\n'.encode('utf-8')),
            (b'{"value":"caf\\u00e9"}', ['value'], 'café\n'.encode('utf-8')),
            (b'{"first":null,"second":"","value":"caf\\u00e9"}',
             ['first', 'second', 'value'], 'café\n'.encode('utf-8')),
            (b'{"value":false}', ['value'], b'False\n'),
            (b'{"value":0}', ['value'], b'0\n'),
            (b'{"value":{"text":"caf\\u00e9"}}', ['value'], b'{"text": "caf\\u00e9"}\n'),
            (b'{"value":[1,2]}', ['value'], b'[1, 2]\n'),
            (b'{', ['value'], b''),
            (b'{"value":""}', ['missing', 'value'], b''),
        ]
        for payload, paths, expected in cases:
            result = subprocess.run([sys.executable, str(ROOT / 'hooks/lib/extract-json.py'), *paths],
                                    input=payload, env=self.ascii_environment(), capture_output=True, timeout=10)
            self.assertEqual((result.returncode, result.stdout, result.stderr), (0, expected, b''))

    def test_ticket_dispatch_normalizes_aliases_wrappers_and_effective_cwd(self):
        self.git('checkout', '-q', '-b', 'feature/ticket')
        self.git('config', 'alias.ci', 'commit')
        target = str(self.repo)
        prefixes = ['git ci', 'GIT_PAGER=cat git ci', 'command git ci', 'env git ci',
                    'git -c core.quotepath=off ci', 'git -C ' + shlex.quote(target) + ' ci',
                    'cd ' + shlex.quote(target) + ' && git ci']
        for prefix in prefixes:
            for message, code in (('subject only', 2), ('Refs: #1107', 0)):
                command = prefix + ' --allow-empty -m ' + shlex.quote(message)
                result = self.hook('hooks/git/ticket-required.sh', command)
                self.assertEqual(result.returncode, code, command + result.stderr)
        self.git('config', 'alias.options', '-p commit')
        self.git('config', 'alias.shell', '!git commit --allow-empty -m wip #')
        for command in ('! git ci --allow-empty -m subject',
                        'if git ci --allow-empty -m subject; then :; fi',
                        'git options --allow-empty -m subject',
                        'git shell --allow-empty -m "Refs: #1107"',
                        'git --git-dir=.git ci --allow-empty -m subject',
                        'git-commit --allow-empty -m subject'):
            # Alias, control and dashed forms hide the commit from a plain
            # lexer, so they stay blocked with or without a Task (#1913).
            self.assertEqual(self.hook('hooks/git/ticket-required.sh', command, bound=True).returncode, 2, command)
            self.assertEqual(self.hook('hooks/git/ticket-required.sh', command).returncode, 2, command)

    def test_ticket_redirect_fallback_keeps_prose_data_and_shell_payload_code(self):
        from unittest.mock import patch
        with patch.object(sys, 'path', [str(ROOT / 'hooks/lib'), *sys.path]):
            import task_actions
        with self.assertRaises(task_actions.UnknownShape):
            task_actions.shell_tokens('git status # ordinary comment')
        inspected = task_actions.shell_tokens('git status # ordinary comment', inspection_comments=True)
        self.assertEqual([word for word, _, _ in inspected], ['git', 'status'])
        self.assertIn('error', task_actions.action('touch file # ordinary comment', str(self.repo)))
        target = shlex.quote(str(self.repo / 'not-executed.txt'))
        for command in (
            "printf '%s' 'git commit example' > " + target,
            "gh pr edit 123 --body 'git commit example' > " + target,
            "gh pr edit 123 --body '/bin/bash -c \"git commit example\"' > " + target,
            "git status > " + target,
            "git diff > " + target,
        ):
            result = self.hook('hooks/git/ticket-required.sh', command)
            self.assertEqual(result.returncode, 0, command + result.stderr)
        for command in (
            "git commit --allow-empty -m subject > " + target,
            "bash -c 'git commit --allow-empty -m subject' > " + target,
            "/bin/bash -c 'git commit --allow-empty -m subject' > " + target,
            "'/bin/bash' -c 'git commit --allow-empty -m subject' > " + target,
            "b\"ash\" -c 'git commit --allow-empty -m subject' > " + target,
            "'eval' 'git commit --allow-empty -m subject' > " + target,
            "bash -c " + shlex.quote('b"ash" -c ' + shlex.quote('git commit --allow-empty -m subject')) + ' > ' + target,
            "eval 'git commit --allow-empty -m subject' > " + target,
            "git 'commit' --allow-empty -m subject > " + target,
        ):
            # The redirected commit blocks with or without a Task (#1913).
            for bound in (True, False):
                result = self.hook('hooks/git/ticket-required.sh', command, bound=bound)
                self.assertEqual(result.returncode, 2, command + result.stderr)
        self.assertFalse((self.repo / 'not-executed.txt').exists())

    def test_ticket_dispatch_checks_each_message_and_no_raw_amend_escape(self):
        for command in ("git commit --allow-empty -m 'subject --amend only'",
                        "git commit --allow-empty -m 'subject --no-edit only'",
                        "git commit --allow-empty --no-edit -m subject",
                        "git commit --allow-empty -e -m 'Refs: #1107'",
                        "git commit --allow-empty -m 'Refs: #1107'; git commit --allow-empty -m subject"):
            result = self.hook('hooks/git/ticket-required.sh', command, bound=True)
            self.assertEqual(result.returncode, 2, command + result.stderr)
            # Only the editor-dependent message is unresolved rather than
            # identified; without a Task it is not blocked (#1913).
            result = self.hook('hooks/git/ticket-required.sh', command)
            self.assertEqual(result.returncode, 0 if ' -e ' in command else 2, command + result.stderr)
        self.assertEqual(self.hook('hooks/git/ticket-required.sh',
                                  "git commit --allow-empty --amend --no-edit -m 'Refs: #1107'").returncode, 0)
        self.git('config', 'alias.ci', 'commit')
        self.assertEqual(self.hook('hooks/git/ticket-required.sh',
                                  "git ci --allow-empty -m 'Refs: #1107'; git ci --allow-empty -m subject").returncode, 2)
        self.assertEqual(self.hook('hooks/git/ticket-required.sh',
                                  "git commit --allow-empty -m 'Refs: #1107'; git ci --allow-empty -m 'Refs: #1107'").returncode, 0)
        message = self.repo / 'message.txt'
        message.write_text('Refs: #1107')
        (self.repo / 'ticketless.txt').write_text('subject only')
        # Unstable message provenance blocks with or without a Task (#1913).
        result = self.hook('hooks/git/ticket-required.sh', 'cp ticketless.txt message.txt; git ci --allow-empty -F message.txt', bound=True)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('separate configuration/file mutations', result.stderr)
        result = self.hook('hooks/git/ticket-required.sh', 'cp ticketless.txt message.txt; git ci --allow-empty -F message.txt')
        self.assertEqual(result.returncode, 2, result.stderr)
        for command in (
            "printf subject > message.txt; git ci --allow-empty -F message.txt",
            "git config alias.ci '!git commit --allow-empty -m subject #'; git ci -m 'Refs: #1107'",
        ):
            self.assertEqual(self.hook('hooks/git/ticket-required.sh', command, bound=True).returncode, 2, command)
            self.assertEqual(self.hook('hooks/git/ticket-required.sh', command).returncode, 2, command)
        self.assertEqual(self.hook('hooks/git/ticket-required.sh',
                                  "git status && git ci --allow-empty -m 'Refs: #1107'").returncode, 0)
        self.git('remote', 'set-url', 'origin', 'https://github.com/unrelated/synthetic.git')
        self.assertEqual(self.hook('hooks/git/ticket-required.sh', "git commit -m subject").returncode, 0)

        # Scope inspection failure must not escape a hook as nonblocking exit 1.
        import contextlib
        import io
        from unittest.mock import patch
        with patch.object(sys, 'path', [str(ROOT / 'hooks/lib'), *sys.path]):
            spec = importlib.util.spec_from_file_location('ticket_scope_failure', ROOT / 'hooks/lib/git_command.py')
            policy = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(policy)
        for failure in (policy.UnknownShape('scope unavailable'), OSError('scope unavailable')):
            for command in ("env FOO=1 bash -c '(git commit -m none)'", "watch 'git commit -m none'"):
                output = io.StringIO()
                # A selected Task keeps the strict unresolved-scope block (#1913).
                with patch.object(sys, 'argv', ['git_command.py', '--cwd', str(self.repo), '--policy', 'ticket']), \
                        patch.dict(os.environ, {'CCP_TASK_ID': 'siege-analytics/reader-fixture#1107'}), \
                        patch.object(sys, 'stdin', io.StringIO(command)), \
                        patch.object(policy, 'in_scope', side_effect=failure), contextlib.redirect_stdout(output):
                    code = policy.main()
                self.assertEqual(code, 2, output.getvalue())
                self.assertIn('BLOCKED:', output.getvalue())

    def test_no_git_redirect_proof_preserves_full_stack_and_non_git_denials(self):
        self.git('checkout', '-q', '-b', 'feature/prose-stack')
        self.g.task('prose-stack', self.repo)
        self.env['CCP_TASK_ID'] = 'prose-stack'
        settings = json.loads((ROOT / 'hooks/settings-snippet.json').read_text())
        import re
        guards = [entry['command'].replace('/path/to/claude-configs-public', str(ROOT))
                  for group in settings['hooks']['PreToolUse'] if re.fullmatch(group.get('matcher', '.*'), 'Bash')
                  for entry in group['hooks']]
        self.assertEqual(len(guards), 16)
        output = self.repo / 'prose.md'
        command = "printf '%s' 'git commit example' > " + shlex.quote(str(output))
        before = self.git('rev-parse', 'HEAD')
        for guard in guards:
            result = self.hook(str(Path(guard).relative_to(ROOT)), command)
            self.assertEqual(result.returncode, 0, guard + result.stderr)
        subprocess.run(command, shell=True, cwd=self.repo, env=self.env, check=True, timeout=20)
        self.assertEqual(output.read_text(), 'git commit example')
        read = "grep -n 'gh pr merge|gh pr create|git commit' README.md"
        for guard in guards:
            result = self.hook(str(Path(guard).relative_to(ROOT)), read)
            self.assertEqual(result.returncode, 0, guard + result.stderr)
        # A real PR merge is not the quoted grep pattern. With this active
        # repository Task it follows ordinary Task authority; the separate
        # queue exception still requires its exact live pinned proof.
        self.assertEqual(self.hook('hooks/bash/task-mutation-guard.sh', 'gh pr merge 123').returncode, 0)
        actual = 'git commit --allow-empty -m subject > ' + shlex.quote(str(output))
        results = [self.hook(str(Path(guard).relative_to(ROOT)), actual) for guard in guards]
        self.assertTrue(any(result.returncode != 0 for result in results))
        self.assertEqual(self.git('rev-parse', 'HEAD'), before)
        for dangerous in ('rm -rf /', "chmod -R 777 .; printf '%s' 'git commit example' > " + shlex.quote(str(output))):
            self.assertEqual(self.hook('hooks/bash/destructive-guard.sh', dangerous).returncode, 2, dangerous)
        for payload in ("bash -lc 'git commit -m subject'", "env bash --noprofile -c 'git commit -m subject'",
                        "command '/bin/bash' -lc 'git commit -m subject'", "'eval' -- 'git commit -m subject'",
                        "bash -c -- 'git commit -m subject'"):
            for guard in ('hooks/git/ticket-required.sh', 'hooks/git/branch-guard.sh', 'hooks/bash/destructive-guard.sh'):
                result = self.hook(guard, payload + ' > ' + shlex.quote(str(output)))
                self.assertEqual(result.returncode, 2, payload + result.stderr)

    def test_full_registered_stack_blocks_ticketless_alias_before_effect(self):
        self.git('checkout', '-q', '-b', 'feature/ticket-stack')
        self.git('config', 'alias.ci', 'commit')
        self.g.task('ticket-stack', self.repo)
        settings = json.loads((ROOT / 'hooks/settings-snippet.json').read_text())
        import re
        guards = [entry['command'].replace('/path/to/claude-configs-public', str(ROOT))
                  for group in settings['hooks']['PreToolUse'] if re.fullmatch(group.get('matcher', '.*'), 'Bash')
                  for entry in group['hooks']]
        self.assertEqual(len(guards), 16)
        command = "git ci --allow-empty -m subject"
        before = self.git('rev-parse', 'HEAD')
        results = [self.hook(str(Path(guard).relative_to(ROOT)), command) for guard in guards]
        self.assertEqual(results[[Path(p).name for p in guards].index('ticket-required.sh')].returncode, 2)
        if all(result.returncode == 0 for result in results):
            subprocess.run(command, shell=True, cwd=self.repo, env=self.env, check=True, timeout=20)
        self.assertEqual(self.git('rev-parse', 'HEAD'), before)
        self.assertEqual(self.hook('hooks/git/ticket-required.sh', "git ci --allow-empty -m 'Refs: #1107'").returncode, 0)

    def test_read_guard_and_native_shell_descendants_leave_inventory_unchanged(self):
        directory = self.repo.parent / "bytecode-control"
        directory.mkdir()
        for name in ("git_command.py", "branch_source.py", "task_actions.py", "ssh_host_policy.py", "read-only-command.py"):
            shutil.copy2(ROOT / "hooks/lib" / name, directory / name)
        def inventory():
            return {p.relative_to(directory).as_posix(): p.read_bytes() for p in directory.rglob("*") if p.is_file()}
        env = dict(self.env)
        env.pop("PYTHONDONTWRITEBYTECODE", None)
        env.pop("PYTHONPYCACHEPREFIX", None)
        before = inventory()
        result = subprocess.run([sys.executable, str(directory / "git_command.py"), "--cwd", str(self.repo), "--policy", "branch"],
                                input="git status", env=env, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(inventory(), before)
        (directory / "payload.py").write_text("VALUE = 1\n")
        (directory / "child.py").write_text("import payload, sys; print(sys.dont_write_bytecode)\n")
        shell = directory / "child.sh"
        shell.write_text("#!/bin/sh\nexec " + shlex.join([sys.executable, str(directory / "child.py")]) + "\n")
        vector = ["sh", str(shell)]
        binding = json.dumps({"git_repo": str(self.repo), "hooks_root": str(directory)})
        driver = directory / "driver.py"
        driver.write_text("import sys, json\nsys.path.insert(0, " + repr(str(ROOT / "bin")) + ")\nimport native_git as n\n"
                          + "n.registration.git = lambda *a: 'missing-pending.json'\n"
                          + "n.registration.verify_runtime = lambda b: {'adapter': 'siege-compatibility'}\n"
                          + "n.ep.read_json = lambda p: {'hooks': {'PreToolUse': [{'hooks': [{'command': " + repr(shlex.join(vector)) + "}]}]}}\n"
                          + "raise SystemExit(n.main(['settings', '--binding', " + repr(binding) + ", '--command', " + repr(json.dumps(vector)) + "]))\n")
        before = inventory()
        # -B on the adapter alone is not inherited by its shell's Python child.
        result = subprocess.run([sys.executable, "-B", str(driver)], cwd=self.repo, env=env,
                                text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.strip(), "True")
        self.assertEqual(inventory(), before)

    def git(self, *args):
        return subprocess.check_output(["git", "-C", str(self.repo), *args], env=self.env,
                                       text=True, stderr=subprocess.PIPE, timeout=120).strip()

    def hook(self, name, command, cwd=None, bound=False):
        payload = fixture.craft_payload(tool_name="Bash", cwd=str(cwd or self.repo),
                                        tool_input={"command": command})
        # Unresolvable shapes block only for a selected Task (#1913).
        env = dict(self.env, CCP_TASK_ID='siege-analytics/reader-fixture#1107') if bound else self.env
        return subprocess.run(["bash", str(ROOT / name)], input=json.dumps(payload),
                              env=env, text=True, capture_output=True, timeout=20)

    def assert_denied_without_effect(self, hook, command, path, cwd=None):
        before = path.read_bytes() if path.exists() else None
        result = self.hook(hook, command, cwd)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        # This is the actual dispatch boundary: denied candidates never run.
        if result.returncode == 0:
            subprocess.run(command, shell=True, cwd=cwd or self.repo, env=self.env, check=True, timeout=120)
        self.assertEqual(path.read_bytes() if path.exists() else None, before)

    def test_malformed_reader_syntax_grants_no_read_authority(self):
        from task_actions import _python_read, _reader_globs, UnknownShape
        self.assertFalse(_python_read(['python3', '-I', '-c', 'if']))
        spec = importlib.util.spec_from_file_location('reader_syntax_control', ROOT / 'hooks/lib/read-only-command.py')
        reader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reader)
        self.assertEqual(reader.lead_verbs("cat '"), {'?'})
        self.assertNotEqual(reader.main("cat '"), 0)
        # Attached option values may contain patterns; expansion in the key is
        # never a value. This also exercises the nested offset capture.
        _reader_globs(['grep', '--include=*.py'], [(), (10,)])
        with self.assertRaises(UnknownShape):
            _reader_globs(['grep', '--include=*.py'], [(), (2,)])

    def test_literal_command_lookup_is_read_only_without_donating_execution(self):
        for command in ('command -v docker', 'command -V docker git',
                        'command -v docker | head -1'):
            result = self.hook('hooks/bash/task-mutation-guard.sh', command)
            self.assertEqual(result.returncode, 0, command + result.stderr)
        self.g.task('o/r#lookup', self.repo, status='reviewing')
        self.env['CCP_TASK_ID'] = 'o/r#lookup'
        forbidden = ('command docker version', 'command -p -v docker',
                     'command -v', 'command -v --unknown',
                     'command -v "$TOOL"', 'command -v $(touch lookup-effect)',
                     'command -v `touch lookup-effect`')
        for command in forbidden:
            result = self.hook('hooks/bash/task-mutation-guard.sh', command)
            self.assertEqual(result.returncode, 2, command + result.stderr)
        sentinel = self.repo / 'lookup-effect'
        self.assert_denied_without_effect('hooks/bash/task-mutation-guard.sh',
                                         'command -v docker; touch ' + shlex.quote(str(sentinel)), sentinel)

    def test_exact_buildx_version_is_read_only_not_buildx_mutation(self):
        for command in ('docker buildx version', 'docker buildx version 2>&1 | head -2'):
            result = self.hook('hooks/bash/task-mutation-guard.sh', command)
            self.assertEqual(result.returncode, 0, command + result.stderr)
        self.g.task('o/r#buildx', self.repo, status='reviewing')
        self.env['CCP_TASK_ID'] = 'o/r#buildx'
        for command in ('docker buildx build .', 'docker buildx rm builder',
                        'docker buildx create', 'docker buildx version --unknown',
                        'docker --context other buildx version', 'docker buildx "$OP"',
                        'docker buildx version; docker buildx build .'):
            result = self.hook('hooks/bash/task-mutation-guard.sh', command)
            self.assertEqual(result.returncode, 2, command + result.stderr)
        sentinel = self.repo / 'buildx-effect'
        self.assert_denied_without_effect('hooks/bash/task-mutation-guard.sh',
                                         'docker buildx version; touch ' + shlex.quote(str(sentinel)), sentinel)

    def test_base64_exact_option_grammar_is_portable(self):
        for command in ("base64 --decode input", "base64 -D -i input", "base64 --wrap=0 input", "base64 -w0 input"):
            result = subprocess.run([sys.executable, str(ROOT / "hooks/lib/read-only-command.py"), command], timeout=120)
            self.assertEqual(result.returncode, 0, command)
        for command in ("base64 -o foreign input", "base64 -oforeign input", "base64 --output=foreign input",
                        "base64 --out=foreign input", "base64 --unknown input", "git show --textc HEAD:file"):
            result = subprocess.run([sys.executable, str(ROOT / "hooks/lib/read-only-command.py"), command], timeout=120)
            self.assertEqual(result.returncode, 3, command)

    def test_darwin_base64_output_and_stdout(self):
        if sys.platform != "darwin":
            self.skipTest("Run on macOS for the Darwin base64 -o real-effects control")
        self.g.task('o/r#base64', self.repo, status='reviewing')
        self.env['CCP_TASK_ID'] = 'o/r#base64'
        source = self.repo / "input.b64"
        source.write_text("YWJj\n")
        output = self.g.ws / "foreign-decoded"
        command = "base64 -D -i " + shlex.quote(str(source)) + " -o " + shlex.quote(str(output))
        subprocess.run(command, shell=True, cwd=self.repo, env=self.env, check=True, timeout=120)
        self.assertEqual(output.read_bytes(), b"abc")
        output.unlink()
        self.assert_denied_without_effect("hooks/bash/task-mutation-guard.sh", command, output)
        read = "base64 -D -i " + shlex.quote(str(source))
        self.assertEqual(self.hook("hooks/bash/task-mutation-guard.sh", read).returncode, 0)
        self.assertEqual(subprocess.check_output(read, shell=True, env=self.env, timeout=120), b"abc")

    def test_cp_abbreviated_output_controls(self):
        cp = shutil.which("gcp") or shutil.which("cp")
        version = subprocess.run([cp, "--version"], text=True, capture_output=True, timeout=120)
        if "GNU" not in version.stdout:
            self.skipTest("Install GNU coreutils cp for the real abbreviation effects control")
        bindir = self.g.ws / "bin"
        bindir.mkdir()
        (bindir / "cp").symlink_to(cp)
        self.env["PATH"] = str(bindir) + os.pathsep + self.env["PATH"]
        scratch = self.g.ws / "sessions/one/data"
        scratch.mkdir()
        (scratch / "notes.md").write_text("changed")
        foreign = self.g.ws / "foreign"
        foreign.mkdir()
        self.g.task('o/r#copy', scratch, status='implementing')
        self.env['CCP_TASK_ID'] = 'o/r#copy'
        for command in ("cp notes.md " + shlex.quote(str(foreign / "f")) + " --su .bak",
                        "cp --target-d " + shlex.quote(str(foreign)) + " notes.md"):
            target = foreign / ("notes.md" if "--target-d" in command else "f")
            target.write_text("keep")
            subprocess.run(command, shell=True, cwd=scratch, env=self.env, check=True, timeout=120)
            self.assertEqual(target.read_text(), "changed")
            target.write_text("keep")
            self.assert_denied_without_effect("hooks/bash/task-mutation-guard.sh", command, target, scratch)
        self.assertEqual(self.hook("hooks/bash/task-mutation-guard.sh", "cp notes.md copy.md", scratch).returncode, 0)

    def test_textconv_is_execution_not_a_reader(self):
        marker = self.g.ws / "textconv-ran"
        converter = self.g.ws / "converter.sh"
        converter.write_text("#!/bin/sh\nprintf ran > " + shlex.quote(str(marker)) + "\ncat \"$1\"\n")
        converter.chmod(0o755)
        (self.repo / ".gitattributes").write_text("*.dat diff=fixture\n")
        (self.repo / "file.dat").write_text("contents")
        self.git("add", ".gitattributes", "file.dat")
        self.git("commit", "-q", "-m", "fixture")
        self.git("config", "diff.fixture.textconv", str(converter))
        command = "git show --textconv HEAD:file.dat"
        subprocess.run(command, shell=True, cwd=self.repo, env=self.env, check=True, stdout=subprocess.DEVNULL, timeout=120)
        self.assertTrue(marker.exists())
        marker.unlink()
        self.g.task('o/r#textconv', self.repo, status='reviewing')
        self.env['CCP_TASK_ID'] = 'o/r#textconv'
        self.assert_denied_without_effect("hooks/bash/task-mutation-guard.sh", command, marker)
        for safe in ("git show --no-textconv HEAD:file.dat", "git reflog -8 --date=iso",
                     "ls -d .; git reflog -8 --date=iso", "cat file.dat | head -1 | wc -l"):
            self.assertEqual(self.hook("hooks/bash/task-mutation-guard.sh", safe).returncode, 0, safe)
        self.g.task("o/r#textconv", self.repo, status='reviewing')
        self.env['CCP_TASK_ID'] = 'o/r#textconv'
        for unsafe in ("git reflog expire --expire=now --all", "git reflog delete HEAD@{0}"):
            self.assertEqual(self.hook("hooks/bash/task-mutation-guard.sh", unsafe).returncode, 2, unsafe)
        self.assert_denied_without_effect("hooks/bash/task-mutation-guard.sh", command, marker)

    def test_test_modules_and_bytecode_are_not_ungated_diagnostics(self):
        self.g.task('o/r#execution', self.repo, status='reviewing')
        self.env['CCP_TASK_ID'] = 'o/r#execution'
        for command in ("pytest tests/test_fixture.py", "python3 -m pytest tests/test_fixture.py",
                        "python3 -m py_compile fixture.py", "hostname synthetic-host"):
            self.assertEqual(self.hook("hooks/bash/task-mutation-guard.sh", command).returncode, 2, command)
        for command in ("hostname", "hostname -s", "python3 -I -B -c 'import json; print(json.loads(\"{}\"))'"):
            self.assertEqual(self.hook("hooks/bash/task-mutation-guard.sh", command).returncode, 0, command)

    def test_actual_git_target_and_authorized_trailer_are_not_borrowed(self):
        outer = self.g.ws / "outer"
        subprocess.run(["git", "init", "-q", "-b", "feature/outer", str(outer)], env=self.env, check=True, timeout=120)
        subprocess.run(["git", "-C", str(outer), "commit", "-q", "--allow-empty", "-m",
                        "outer\n\nAuthorized: unrelated fixture"], env=self.env, check=True, timeout=120)
        commit = "git -C " + shlex.quote(str(self.repo)) + " commit --allow-empty -m 'Refs: #1122'"
        force = "git -C " + shlex.quote(str(self.repo)) + " push --force local HEAD:main"
        self.assertEqual(self.hook("hooks/git/branch-guard.sh", commit, outer).returncode, 2)
        self.assertEqual(self.hook("hooks/bash/destructive-guard.sh", force, outer).returncode, 2)
        self.git("checkout", "-q", "-b", "feature/target")
        subprocess.run(["git", "-C", str(outer), "checkout", "-q", "-b", "main"], env=self.env, check=True, timeout=120)
        self.assertEqual(self.hook("hooks/git/branch-guard.sh", commit, outer).returncode, 0)

    def test_protected_git_variants_with_active_task_preserve_refs(self):
        self.g.task("o/r#1122", self.repo)
        self.git("config", "alias.ci", "commit")
        self.git("config", "alias.pf", "push --force")
        bare = self.g.ws / "remote.git"
        subprocess.run(["git", "init", "--bare", "-q", str(bare)], env=self.env, check=True, timeout=120)
        self.git("remote", "add", "local", str(bare))
        self.git("push", "-q", "local", "HEAD:main")
        before = subprocess.check_output(["git", "--git-dir=" + str(bare), "rev-parse", "refs/heads/main"], text=True, timeout=120).strip()
        self.git("commit", "-q", "--allow-empty", "-m", "new local head")
        head = self.git("rev-parse", "HEAD")
        prefixes = ["git", "git -C " + shlex.quote(str(self.repo)),
                    "git -C " + shlex.quote(str(self.g.ws)) + " -C repo",
                    "git -c color.ui=never", "g''it", '"git"', "g\\it", shlex.quote(shutil.which("git")),
                    "env LANG=C git -C " + shlex.quote(str(self.repo))]
        # A legitimate implementing task admits the ordinary canonical shape;
        # operation policy must still independently reject protected actions.
        self.assertEqual(self.hook("hooks/bash/task-mutation-guard.sh", "git commit -m 'Refs: #1122'").returncode, 0)
        for prefix in prefixes:
            admitted = self.hook("hooks/bash/task-mutation-guard.sh", prefix + " commit -m 'Refs: #1122'")
            self.assertEqual(admitted.returncode, 0, prefix + admitted.stderr)
            for hook, suffix in (("hooks/git/branch-guard.sh", " commit --allow-empty -m 'Refs: #1122'"),
                                 ("hooks/bash/destructive-guard.sh", " push --force local HEAD:main")):
                result = self.hook(hook, prefix + suffix)
                self.assertEqual(result.returncode, 2, prefix + suffix + result.stderr)
                if result.returncode == 0:
                    subprocess.run(prefix + suffix, shell=True, cwd=self.repo, env=self.env, check=True, timeout=120)
                self.assertEqual(self.git("rev-parse", "HEAD"), head)
                after = subprocess.check_output(["git", "--git-dir=" + str(bare), "rev-parse", "refs/heads/main"], text=True, timeout=120).strip()
                self.assertEqual(after, before)
        for hook, command in (("hooks/git/branch-guard.sh", "git ci --allow-empty -m 'Refs: #1122'"),
                              ("hooks/bash/destructive-guard.sh", "git pf local HEAD:main")):
            self.assertEqual(self.hook(hook, command).returncode, 2, command)
        marker = self.g.ws / "alias-executed"
        self.git("config", "alias.opaque", "!touch " + str(marker))
        for hook in ("hooks/git/branch-guard.sh", "hooks/bash/destructive-guard.sh"):
            self.assertEqual(self.hook(hook, "git opaque").returncode, 2)
        self.assertFalse(marker.exists())
        for command in ("git push --force local '+refs/heads/*:refs/heads/*'",
                        "git -c core.worktree=/other commit -m x",
                        "git -c core.bare=false commit -m x",
                        "git -c include.path=/other/config commit -m x",
                        "git -c includeIf.gitdir:*/.path=/other/config commit -m x",
                        "git -c core.hooksPath=/dev/null commit -m x"):
            self.assertEqual(self.hook("hooks/bash/destructive-guard.sh", command).returncode, 2, command)
        self.git("commit", "-q", "--allow-empty", "-m", "subject\n\nAuthorized: prose only\nnot a trailer block")
        self.assertEqual(self.hook("hooks/bash/destructive-guard.sh", "git -C " + shlex.quote(str(self.repo)) + " push --force local HEAD:main").returncode, 2)
        self.git("checkout", "-q", "-b", "feature/safety")
        command = "git -C " + shlex.quote(str(self.repo)) + " -c color.ui=never commit --allow-empty -m 'Refs: #1122'"
        self.assertEqual(self.hook("hooks/git/branch-guard.sh", command).returncode, 0)
        subprocess.run(command, shell=True, cwd=self.repo, env=self.env, check=True, stdout=subprocess.DEVNULL, timeout=120)
        command = "git -c color.ui=never push --force local HEAD:feature/safety"
        self.assertEqual(self.hook("hooks/bash/destructive-guard.sh", command).returncode, 0)
        subprocess.run(command, shell=True, cwd=self.repo, env=self.env, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=120)
        after = subprocess.check_output(["git", "--git-dir=" + str(bare), "rev-parse", "refs/heads/main"], text=True, timeout=120).strip()
        self.assertEqual(after, before)


class GitPolicyClassification(unittest.TestCase):
    """Only inspect typed arguments. Candidate Git operations never run."""
    def test_typed_option_and_destination_policy(self):
        from git_command import destructive_reason
        cases = [
            (["clone", "-u", "fixture-program"], True),
            (["clone", "--upload-pa=fixture-program"], True),
            (["clone", "-b", "unusual-name", "fixture", "out"], False),
            (["commit", "-an"], True),
            (["commit", "--no-verif"], True),
            (["commit", "-m", "--no-verify"], False),
            (["commit", "-amnote"], False),
            (["commit", "--", "--no-verify"], False),
            (["config", "--local", "core.hooksPath", "fixture"], True),
            (["config", "set", "core.hooksPath", "fixture"], True),
            (["config", "--get", "core.hooksPath"], False),
            (["config", "--global", "core.hooksPath"], False),
            (["config", "user.name", "core.hooksPath"], False),
            (["fetch", "fixture", "topic:refs/heads/main"], True),
            (["fetch", "--refmap=refs/heads/*:refs/heads/*", "fixture"], True),
            (["fetch", "fixture:main", "topic:refs/remotes/fixture/main"], False),
            (["send-pack", "fixture", "+topic:refs/heads/develop"], True),
            (["send-pack", "fixture", "topic:refs/heads/topic"], False),
            (["push", "--force-with-l", "fixture", "topic:refs/heads/main"], True),
            (["push", "--force-with-lease", "fixture", "topic:refs/heads/topic"], False),
        ]
        for args, restricted in cases:
            with self.subTest(args=args):
                self.assertEqual(bool(destructive_reason({"args": args, "config": []})), restricted)

    def test_lexical_scope_and_wrapper_classification(self):
        from git_command import _git_calls, _wrapped_git_write
        for separator in (";", "||", "|", "&", ")"):
            with self.subTest(separator=separator):
                self.assertIsNone(_git_calls(["cd", "place", separator, "git", "status"], "/tmp"))
        for builtin in ("export", "unset", "declare", "typeset", "alias"):
            with self.subTest(builtin=builtin):
                self.assertIsNone(_git_calls([builtin, "GIT_DIR", ";", "git", "status"], "/tmp"))
        self.assertEqual(_git_calls(["cd", "place", "&&", "git", "status"], "/tmp")[0]["cwd"], "/tmp/place")
        self.assertTrue(_wrapped_git_write(["fixture-wrapper", "git", "add", "file"], "/tmp"))
        self.assertFalse(_wrapped_git_write(["fixture-wrapper", "git", "status"], "/tmp"))
        self.assertFalse(_wrapped_git_write(["printf", "%s", "git", "add", "file"], "/tmp"))

    def test_git_operand_needs_a_subcommand_or_alias(self):
        from unittest.mock import patch
        from git_command import _wrapped_git_write, invocations, ticket_policy
        commands = (["fixture-package", "install", "git"], ["fixture-package", "install", "git", "tool"],
                    ["mkdir", "-p", "/some/directory/git"], ["mkdir", "/some/directory/git", "another"])
        with patch("git_command.inspect_git", return_value=""):
            for words in commands:
                with self.subTest(words=words):
                    self.assertFalse(_wrapped_git_write(words, "/tmp"))
                    self.assertEqual(invocations(shlex.join(words), "/tmp"), [])
                    ticket_policy(shlex.join(words), "/tmp")
        for words in (["mkdir", "-p", "git", "add"], ["touch", "git", "config"], ["/bin/mkdir", "git", "commit"]):
            with self.subTest(words=words):
                self.assertFalse(_wrapped_git_write(words, "/tmp", words))
                self.assertTrue(_wrapped_git_write(words, "/tmp"))
        for command in ('function mkdir { "$@"; }\nmkdir git push -f origin main',
                        'hash -p /usr/bin/env mkdir; mkdir git push -f origin main',
                        'read PATH < p; mkdir git push -f origin main',
                        'printf -v PATH /tmp/evil; mkdir git push -f origin main',
                        'cp wrapper /usr/local/bin/mkdir && mkdir git push -f origin main',
                        'PATH=/tmp/evil mkdir git push -f origin main',
                        "bash -c 'mkdir git push -f origin main'"):
            with self.subTest(command=command):
                result = subprocess.run([sys.executable, "-B", str(ROOT / "hooks/lib/git_command.py"),
                                         "--cwd", str(ROOT), "--policy", "destructive"],
                                        input=command, text=True, capture_output=True, timeout=60)
                self.assertNotEqual(result.returncode, 0)
        for words in (["./mkdir", "git", "add", "file"], ["/tmp/touch", "git", "commit"], ["wrapper", "git", "add"]):
            with self.subTest(words=words):
                self.assertTrue(_wrapped_git_write(words, "/tmp", words))
        self.assertTrue(_wrapped_git_write(["wrapper", "git", "-C", "/tmp", "--no-pager", "add", "file"], "/tmp"))
        with patch("git_command.inspect_git", return_value="add"):
            self.assertTrue(_wrapped_git_write(["wrapper", "git", "stage-fixture", "file"], "/tmp"))

    def test_fetch_and_pull_share_local_destination_protection(self):
        from git_command import destructive_reason
        protected = "topic:refs/heads/main"
        ordinary = "topic:refs/remotes/fixture/main"
        for sub, options in (("fetch", ["--depth", "1"]), ("pull", ["--strategy", "ort"]),
                             ("pull", ["-X", protected]), ("pull", ["--jobs"]), ("pull", ["-r"])):
            for ref, restricted in ((protected, True), (ordinary, False)):
                with self.subTest(sub=sub, options=options, ref=ref):
                    self.assertEqual(bool(destructive_reason({"args": [sub, *options, "remote", ref], "config": []})), restricted)

    def test_config_option_values_do_not_become_keys_or_modes(self):
        from git_command import _config_write_reason
        for comment in (["--comment", "get"], ["--comment=get"]):
            with self.subTest(comment=comment):
                self.assertTrue(_config_write_reason(["set", *comment, "core.hooksPath", "fixture"]))
                self.assertTrue(_config_write_reason([*comment, "commit.gpgSign", "off"]))
                self.assertFalse(_config_write_reason(["set", *comment, "user.name", "fixture"]))
        self.assertTrue(_config_write_reason(["set", "--future-setting", "fixture", "user.name", "value"]))
        self.assertFalse(_config_write_reason(["get", "--show-scope", "--default", "fixture", "user.name"]))

    def test_wrapped_alias_requires_a_known_directory_and_literal_name(self):
        from unittest.mock import patch
        from git_command import _wrapped_git_candidate, opaque_commit_scope
        with patch("git_command.inspect_git", side_effect=AssertionError("unknown repository queried")):
            self.assertTrue(opaque_commit_scope("wrapper git fixture-alias", "/tmp", navigation_unknown=True))
            self.assertTrue(_wrapped_git_candidate(["git", "$operation"], "/tmp"))
            self.assertTrue(_wrapped_git_candidate(["git", "-C", "$directory", "fixture-alias"], "/tmp"))
        with patch("git_command.inspect_git", side_effect=["unresolved-target", ""]):
            self.assertTrue(_wrapped_git_candidate(["git", "fixture.chain"], "/tmp"))

    def test_missing_alias_outside_repository_is_an_ordinary_operand(self):
        import tempfile
        from unittest.mock import patch
        from git_command import _wrapped_git_write, inspect_git, ticket_policy
        with tempfile.TemporaryDirectory() as directory:
            environment = {"PATH": os.environ["PATH"], "HOME": directory, "GIT_CONFIG_NOSYSTEM": "1",
                           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CEILING_DIRECTORIES": directory}
            with patch.dict(os.environ, environment, clear=True):
                name = "missing-fixture-tool"
                self.assertEqual(inspect_git(directory, "config", "--get", "alias." + name), "")
                words = ["fixture-package", "install", "git", name]
                self.assertFalse(_wrapped_git_write(words, directory))
                ticket_policy(shlex.join(words), directory)

    def test_stdin_destination_agreement_before_and_after_read_gate(self):
        from git_command import destructive_reason
        from task_actions import released_read_verdict
        for options, restricted in ((["--stdin"], True), (["--stdi"], True),
                                    (["--server-option", "--stdin"], False), (["--", "--stdin"], False)):
            with self.subTest(options=options):
                args = ["fetch", *options]
                verdict = released_read_verdict(shlex.join(["git", *args]))
                self.assertEqual(verdict, 3 if restricted else 0)
                self.assertEqual(bool(destructive_reason({"args": args, "config": []})), restricted)

    def test_recursion_option_preserves_the_next_argument(self):
        from git_command import destructive_reason
        from task_actions import released_read_verdict
        recursive = "--recurse-submodules"
        protected = "topic:refs/heads/main"
        for sub in ("fetch", "pull"):
            for opts in ([recursive], [recursive + "=on-demand"], [recursive + "-default", "on-demand"]):
                with self.subTest(sub=sub, opts=opts):
                    self.assertTrue(destructive_reason({"args": [sub, *opts, "remote", protected], "config": []}))
                    self.assertFalse(destructive_reason({"args": [sub, *opts, "remote", "topic"], "config": []}))
        for opts, restricted in (([recursive, "--stdin"], True), ([recursive + "-default", "--stdin"], False)):
            args = ["fetch", *opts]
            with self.subTest(opts=opts):
                self.assertEqual(released_read_verdict(shlex.join(["git", *args])), 3 if restricted else 0)
                self.assertEqual(bool(destructive_reason({"args": args, "config": []})), restricted)

    def test_protected_configuration_section_writes(self):
        from git_command import _config_write_reason
        from task_actions import released_read_verdict
        for verb in ("remove-section", "--remove-section", "rename-section", "--rename-sect"):
            for section in ("Core", "commit", "fixture", "core.fixture"):
                options = [verb, section] + (["new-fixture"] if "rename" in verb else [])
                with self.subTest(options=options):
                    self.assertNotEqual(released_read_verdict(shlex.join(["git", "config", *options])), 0)
                    self.assertEqual(bool(_config_write_reason(options)), section.lower() in {"core", "commit"})
        self.assertTrue(_config_write_reason(["--rename-section", "get", "core"]))
        self.assertTrue(_config_write_reason(["unset", "commit.gpgSign"]))
        self.assertFalse(_config_write_reason(["get", "commit.gpgSign"]))

    def test_print_inspects_child_read_in_its_own_argv(self):
        from git_command import invocations
        result = invocations('echo "$(git status --short)"', "/tmp", inspect_prints=True)
        self.assertEqual([item["args"] for item in result], [["status", "--short"]])
        self.assertEqual(invocations("echo '$(git status --short)'", "/tmp", inspect_prints=True), [])


    def test_branch_guard_consumes_the_classified_child(self):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        import git_command
        # Keep the printer and its real subprocess data harmless. Supply the
        # classified Git action and repository metadata through test doubles.
        def supplied_child(command):
            return ["git commit"] if command.startswith("echo") else []

        for branch, expected in (("main", 2), ("topic", 0)):
            with self.subTest(branch=branch), patch.object(git_command, "_print_substitutions", supplied_child), \
                    patch.object(git_command, "in_scope", return_value=True), \
                    patch.object(git_command, "inspect_git", return_value=branch), \
                    patch.object(sys, "argv", ["guard", "--policy", "branch", "--cwd", "/tmp"]), \
                    patch.object(sys, "stdin", StringIO('echo "$(pwd)"')), redirect_stdout(StringIO()):
                self.assertEqual(git_command.main(), expected)


if __name__ == "__main__":
    unittest.main()
