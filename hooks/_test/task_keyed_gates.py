#!/usr/bin/env python3
"""Real resolver/hook isolation, classifier and cap acceptance for #1051."""
import concurrent.futures
import importlib.util
import json
import os
import re
from pathlib import Path
import shutil
import shlex
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / 'hooks/lib'
SDK_UUID = 'ffe0010a-0000-4000-8000-000000000000'
TRANSCRIPT = str(Path.home() / '.claude/projects/-fixture-workspace-sessions-one' / (SDK_UUID + '.jsonl'))

def craft_payload(**fields):
    return {'session_id': SDK_UUID, 'transcript_path': TRANSCRIPT, 'hook_event_name': 'PreToolUse', **fields}
sys.path.insert(0, str(LIB))
spec = importlib.util.spec_from_file_location('resolver', LIB / 'resolve-think-gate.py')
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def fixture_git(*arguments, env=None, index_file=None, timeout=120, **kwargs):
    """Run fixture Git without inherited repository, index or config overrides."""
    source = os.environ if env is None else env
    safe_env = {key: value for key, value in source.items() if not key.startswith('GIT_')}
    if index_file is not None:
        safe_env['GIT_INDEX_FILE'] = str(index_file)
    return subprocess.run(['git', *map(str, arguments)], env=safe_env, timeout=timeout, **kwargs)


class Gates(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(prefix='.1051-test-', dir=ROOT)
        self.ws = Path(self.tmp.name)
        self.repo = self.ws / 'repo'
        self.repo.mkdir()
        fixture_git('init', '-q', self.repo, check=True, timeout=120)
        self.a = self.repo / 'a'; self.a.mkdir()
        self.b = self.repo / 'b'; self.b.mkdir()
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(('CRAFT_', 'CLAUDE_', 'CCP_', 'SESSION_', 'HUB_', 'GIT_'))}
        self.env.update(CRAFT_SESSION_DIR=str(self.ws / 'sessions/one'), CRAFT_AGENT_WORKSPACE=str(self.ws))
        write(self.ws / 'sessions/one/session.jsonl', {'id': 'one', 'sdkSessionId': SDK_UUID, 'sessionStatus': 'in_progress'})
        self.old = dict(os.environ)
        os.environ.clear(); os.environ.update(self.env)

    def tearDown(self):
        os.environ.clear(); os.environ.update(self.old)
        self.tmp.cleanup()

    def task(self, identity, scope, status='implementing', sid='one', slug=None, artifacts=True):
        self.env['CCP_TASK_ID'] = identity
        directory = self.ws / 'sessions' / sid / 'tasks' / (slug or r.task_slug(identity))
        data = dict(ticket=identity, sessionId=sid, repo_root=str(self.repo), scope_paths=[str(scope)], status=status)
        write(directory / 'think-gate.json', data)
        if artifacts:
            for name, fields in {
                'investigate': {'findings': [{'claim': 'verified'}]},
                'junior-senior': {'junior_found': True, 'senior_found': True},
                'artifacts-posted': {'investigate_posted': True, 'premortem_posted': True},
            }.items():
                write(directory / (name + '-gate.json'), {**data, **fields})
            plans = self.repo / 'plans' if re.fullmatch(r'[^/\s]+/[^#\s]+#[0-9]+', identity) else self.ws / 'sessions' / sid / 'plans'
            plans.mkdir(parents=True, exist_ok=True)
            (plans / ('pre-mortem-' + r.task_slug(identity) + '.md')).write_text('Ticket: ' + identity + '\nSeverity: 50\nImplementation may proceed: YES\n')
        return directory

    def hook(self, command='', cwd=None, env=None, tool='Bash', path=None):
        ti = {'command': command} if tool == 'Bash' else {('notebook_path' if tool == 'NotebookEdit' else 'file_path'): str(path)}
        selected_env = dict(self.env if env is None else env)
        if env is None and tool == 'Bash':
            match = re.match(r"\s*CCP_TASK_ID=['\"]?([^ '\";]+)", command)
            if match:
                selected_env['CCP_TASK_ID'] = match.group(1)
        return subprocess.run(['bash', str(ROOT / 'hooks/bash/task-mutation-guard.sh')], input=json.dumps(craft_payload(tool_name=tool, cwd=str(cwd or self.repo), tool_input=ti)), env=selected_env, text=True, capture_output=True, timeout=120)

    def test_unbound_ordinary_shell_expansion_and_env_do_not_require_task(self):
        self.task('other-task', self.repo, status='on-hold')
        env = {key:value for key,value in self.env.items() if key != 'CCP_TASK_ID'}
        for command in ('printf "%s" "$(git rev-parse HEAD)"',
                        'PYTHONDONTWRITEBYTECODE=1 python3 -B fixture.py',
                        'env TEST_FLAG=1 python3 -B fixture.py',
                        'bash -c "echo okay"', 'echo "ssh unknown host as prose"; echo "$HOME"',
                        'printf %s "$(gh pr view 123)"'):
            with self.subTest(command=command):
                self.assertGate(0, command, env=env)
        for command in ('CCP_TASK_ID=other-task echo "$HOME"',
                        'echo "$HOME"; CCP_TASK_ID=other-task touch file',
                        'env CCP_TASK_ID=other-task python3 -B fixture.py'):
            with self.subTest(command=command):
                self.assertGate(2, command, env=env)
        self.assertGate(2, 'touch "$HOME/file"', env=self.env)

    def test_unbound_dynamic_shell_retains_specific_remote_protection(self):
        env = {key:value for key,value in self.env.items() if key != 'CCP_TASK_ID'}
        for command in ('echo "$(ssh forbidden.example uptime)"',
                        'echo "$HOME"; ssh forbidden.example uptime',
                        'bash -c "ssh forbidden.example uptime"',
                        'env FLAG=1 ssh forbidden.example uptime',
                        "watch 'ssh forbidden.example uptime'",
                        "flock /tmp/fixture.lock -c 'ssh forbidden.example uptime'",
                        r"env -S 'ssh\_forbidden.example\_uptime'",
                        "bash -c -- 'ssh forbidden.example uptime'",
                        'source /dev/stdin <<EOF\nssh forbidden.example uptime\nEOF',
                        'gh issue close "$ISSUE"', 'gh api graphql -f query="$QUERY"',
                        'bash -c "gh project delete 99"',
                        'printf "ssh forbidden.example uptime" | sh',
                        '$(echo ssh) forbidden.example uptime',
                        'bash <<EOF\nssh forbidden.example uptime\nEOF',
                        'printf %s \"$BODY\" > ' + str(self.ws/'.claude/ssh-host-allowlist.json'),
                        'printf x > \"$HOME/.claude/ssh-host-allowlist.json\"',
                        'POLICY=\"$HOME/.claude/ssh-host-allowlist.json\"; printf x > \"$POLICY\"',
                        'POLICY=' + str(self.ws/'.claude/ssh-host-allowlist.json') + '; printf x > \"$POLICY\"',
                        'printf %s xyz > ' + str(self.ws/'.claude/ssh-host-allowlist.json'),
                        'echo "$HOME" > ' + str(self.ws/'sessions/foreign/tasks/a/think-gate.json')):
            with self.subTest(command=command):
                self.assertGate(2, command, env=env)
        self.assertGate(2, tool='Write', path=self.ws/'.claude/ssh-host-allowlist.json', env=env)
        self.assertGate(2, 'printf x > \"${PWD}/.claude/ssh-host-allowlist.json\"', env=env, cwd=self.ws)

    def assertGate(self, code, command='', **kwargs):
        result = self.hook(command, **kwargs)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result

    def identity_env(self, payload, missing=False):
        excluded = {'CRAFT_SESSION_ID', 'CRAFT_SESSION_DIR'} if missing else set()
        env = {k:v for k,v in self.env.items() if k not in excluded}
        return {**env, 'CCP_HOOK_INPUT_JSON': json.dumps(payload)}

    def real_identity_hooks(self, payload, env):
        results = []
        for hook in ['hooks/bash/task-mutation-guard.sh', 'hooks/resolver/pipeline-state-guard.sh']:
            results.append(subprocess.run(['bash', str(ROOT / hook)], input=json.dumps(payload),
                                          env=env, text=True, capture_output=True, timeout=120))
        return results

    def metadata_guard(self, name, command, cwd=None):
        payload = craft_payload(tool_name='Bash', cwd=str(cwd or self.ws), tool_input={'command': command})
        return subprocess.run(['bash', str(ROOT / 'hooks/bash' / name)], input=json.dumps(payload),
                              env=self.env, text=True, capture_output=True, timeout=120)

    def test_existing_remote_text_edits_need_no_task_gate(self):
        body = self.ws / 'sessions/one/data/body.md'
        body.parent.mkdir(parents=True, exist_ok=True)
        body.write_text('Completed repair; unrelated blocker remains. Status is not a state transition.')
        commands = [
            "gh pr edit 123 --body 'completed but blocked elsewhere'",
            "gh issue edit 123 --title 'done and pending'",
            "gh pr edit --body 'current branch PR, done and pending'",
            "gh pr edit feature/docs --title 'current branch text'",
            "gh pr comment --edit-last --body 'completed, pending elsewhere'",
            'gh pr edit 123 --repo example/target --body-file ' + str(body),
            "gh pr edit 123 --repo example/target --body 'gh pr merge 1; gh pr create; git commit -m done; completed and pending'",
            "gh issue edit 123 -R example/target --title 'completed with blocker'",
            "gh pr edit https://github.com/example/target/pull/123 --body 'done, blocked elsewhere'",
            "gh issue comment 123 -R example/target --edit-last --body 'completed but blocked'",
            "gh pr comment 123 -R example/target --edit-last --body-file " + str(body),
            "gh api repos/example/target/pulls/123 -X PATCH -f 'body=completed, blocker remains'",
            "gh api --method=PATCH repos/example/target/issues/123 --raw-field 'title=done and blocked'",
            "gh api repos/example/target/issues/comments/123 -X PATCH -f 'body=done and blocked'",
        ]
        for command in commands:
            with self.subTest(command=command):
                shape = r.action(command, str(self.ws))
                self.assertTrue(shape.get('metadata_only'), shape)
                self.assertFalse(shape['read_only'])
                self.assertEqual(shape['paths'], [])
                self.assertGate(0, command, cwd=self.ws)
                for guard in ('coordinator-status-guard.sh', 'destructive-guard.sh'):
                    result = self.metadata_guard(guard, command)
                    self.assertEqual(result.returncode, 0, result.stderr)
        self.task('unrelated', self.ws, status='designing')
        self.assertGate(0, commands[0], cwd=self.ws)

    def test_remote_text_edits_preserve_mixed_write_and_unknown_controls(self):
        metadata = "gh pr edit 123 --repo example/target --body 'completed but blocked'"
        self.task('own-docs', self.a)
        self.task('other-docs', self.b, status='designing')
        self.assertGate(0, "CCP_TASK_ID='own-docs' touch " + str(self.a / 'own.md') + '; ' + metadata, cwd=self.ws)
        self.assertGate(2, "CCP_TASK_ID='other-docs' touch " + str(self.b / 'bad.md') + '; ' + metadata, cwd=self.ws)
        self.assertGate(2, metadata + ' > ' + str(self.b / 'bad.md'), cwd=self.ws)
        for command in (
            'gh pr edit http://127.0.0.1:1/example/target/pull/123 --body text',
            'gh issue edit https://example.invalid/example/target/issues/123 --body text',
            'gh pr comment //example.invalid/example/target/pull/123 --edit-last --body text',
            'gh pr edit 123 --repo example/target --base main',
            'gh pr edit 123 --repo example/target --add-reviewer operator',
            'gh issue edit 123 --repo example/target --add-label done',
            'gh pr merge 123 --repo example/target',
            'gh pr close 123 --repo example/target',
            'gh pr ready 123 --repo example/target',
            'gh issue delete 123 --repo example/target',
            'gh api repos/example/target/issues/123 -X PATCH -f state=closed',
            'gh api repos/example/target/pulls/123 -X PATCH -f base=main',
            'gh api repos/example/target/issues/comments/123 -X DELETE',
            'gh api repos/example/target/pulls/123 -X PATCH -f body=ok -f state=closed',
            'gh api repos/example/target/pulls/123 -X PATCH -f body=one -f body=two',
            'gh api repos/example/target/pulls/123 -X PATCH --method DELETE -f body=ok',
            'gh api -X PATCH -f body=ok',
            'gh api repos/example/target/pulls/123 -X PATCH --input payload.json',
            'gh issue edit --repo example/target --body text',
            'gh issue comment 123 -R example/target --edit-last --create-if-none --body text',
            'gh pr edit 123 --repo example/target --body "$(echo bad)"',
        ):
            with self.subTest(command=command):
                self.assertFalse(r.action(command, str(self.ws)).get('metadata_only'))
                self.assertGate(2, command, cwd=self.ws)
        status = self.metadata_guard('coordinator-status-guard.sh',
                                     'gh issue comment 123 --repo example/target --body completed')
        self.assertEqual(status.returncode, 0, status.stderr)  # Descriptive words are not a state transition (#1245).
        self.assertFalse((self.b / 'bad.md').exists())

    def test_metadata_companions_need_independent_released_read_proof(self):
        metadata = "gh pr edit 123 --body text"
        unsafe = ("gh pr view 1 --web", "gh pr view 1 -w", "rg --pre=program text file",
                  "git show --textconv HEAD:file", "git diff --ext-diff", "find . -delete", "ss -K")
        for companion in unsafe:
            for command in (metadata + '; ' + companion, companion + ' && ' + metadata):
                with self.subTest(command=command):
                    shape = r.action(command, str(self.ws))
                    self.assertFalse(shape.get('metadata_only'), shape)
                    self.assertIn(str(self.ws), shape['paths'])
                    self.assertGate(2, command, cwd=self.ws)
        for command in (metadata + '; git status', 'git status && ' + metadata,
                        'cd ' + str(self.repo) + ' && ' + metadata):
            self.assertTrue(r.action(command, str(self.ws)).get('metadata_only'))
            self.assertGate(0, command, cwd=self.ws)

    def test_api_pr_text_and_state_surfaces_agree_in_status_guard(self):
        body = "gh api repos/example/target/pulls/123 -X PATCH -f 'body=completed, pending blocker'"
        self.assertEqual(self.metadata_guard('coordinator-status-guard.sh', body).returncode, 0)
        for command in (
            "gh api repos/example/target/pulls/123 -X PATCH -f state=closed",
            "gh api repos/example/target/pulls/123 -X PATCH -f state=open",
            "gh api repos/example/target/issues/123 -X PATCH -f state=closed",
            "gh api repos/example/target/pulls/123 -X PATCH --input unreadable.json",
        ):
            result = self.metadata_guard('coordinator-status-guard.sh', command)
            self.assertEqual(result.returncode, 2, result.stderr)

    def test_remote_metadata_unreadable_inputs_are_clear_failures(self):
        for path in (str(self.ws / 'missing.md'), '-', '/dev/null'):
            command = 'gh pr edit 123 --repo example/target --body-file ' + path
            result = self.hook(command, cwd=self.ws)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn('metadata body file', result.stderr)
        shape = r.action("gh pr edit 123 --repo example/target --body 'text' && gh issue close 123 -R example/target", str(self.ws))
        self.assertFalse(shape.get('metadata_only'))

    def test_final_approval_comment_preserves_task_authority(self):
        marker = "[destructive-ok: Reason: approved docs PR; Evidence: operator request; Falsification: wrong target or failed checks]"
        fixture_git('-C', self.repo, 'remote', 'add', 'origin',
                    'https://github.com/example/approved-docs.git', check=True)
        other_repo = self.ws / 'other-repo'
        other_repo.mkdir()
        fixture_git('init', '-q', other_repo, check=True)
        fixture_git('-C', other_repo, 'remote', 'add', 'origin',
                    'https://github.com/example/other-project.git', check=True)
        self.task('approved-pr', self.repo)
        self.task('other-pr', self.b, status='designing')
        self.env['CCP_TASK_ID'] = 'approved-pr'
        for verb in ('create', 'merge 1'):
            command = "CCP_TASK_ID='approved-pr' gh pr " + verb + ' # ' + marker
            self.assertGate(0, command, cwd=self.a)
            if verb == 'merge 1':
                classified = subprocess.run([sys.executable, str(ROOT / 'hooks/lib/github-merge-queue.py'), '--classify', command],
                                            env=self.env, text=True, capture_output=True, timeout=10)
                self.assertNotEqual(classified.returncode, 0)  # Scoped mutation, never queue carve-out.
                self.assertFalse((self.ws / 'sessions/one/data/merge-queue-decisions.jsonl').exists())
            payload = craft_payload(tool_name='Bash', cwd=str(self.a), tool_input={'command': command})
            guard = subprocess.run(['bash', str(ROOT / 'hooks/bash/destructive-guard.sh')],
                                   input=json.dumps(payload), env=self.env, text=True,
                                   capture_output=True, timeout=120)
            self.assertEqual(guard.returncode, 0, guard.stderr)
            self.assertGate(2, command, cwd=other_repo)  # Neither Task nor its marker authorizes another repository.
            self.assertGate(2, command, cwd=self.ws)
        self.assertGate(2, 'touch ' + str(self.ws / 'bad.md') + '; gh pr create # ' + marker, cwd=self.a)
        for suffix in (' # ordinary comment', ' # [destructive-ok: approved]',
                       ' # ' + marker + '\ntouch ' + str(self.ws / 'bad.md'),
                       ' #\n' + marker, ' # ' + marker + ' extra'):
            self.assertGate(2, "CCP_TASK_ID='approved-pr' gh pr create" + suffix, cwd=self.a)
        self.assertGate(0, "CCP_TASK_ID='approved-pr' gh pr create # " + marker + '\n\n', cwd=self.a)
        self.assertGate(2, 'touch "$(echo bad)"; gh pr create # ' + marker, cwd=self.a)
        self.assertFalse((self.b / 'bad.md').exists())

    def test_sdk_uuid_real_transcript_uses_host_directory(self):
        self.task('o/r#uuid-transcript', self.a, artifacts=False)
        payload = {'session_id': 'ffe0010a-0000-4000-8000-000000000000',
                   'transcript_path': TRANSCRIPT}
        with patch.dict(os.environ, self.identity_env(payload), clear=True):
            self.assertEqual(r.session_id_from_env(), 'one')
            self.assertIn(str(self.ws / 'sessions/one'), r.session_dirs(str(self.ws)))
        payload.update(cwd=str(self.a), tool_name='Bash', tool_input={'command':'touch file'})
        mutation, guard = self.real_identity_hooks(payload, self.identity_env(payload))
        self.assertEqual(mutation.returncode, 0)
        self.assertNotIn('Session id unresolved', mutation.stderr)
        self.assertIn('o/r#uuid-transcript', guard.stdout)

    def test_uuid_only_has_actionable_diagnostic_not_wrong_directory(self):
        uuid = 'ffe0010a-0000-4000-8000-000000000000'
        self.task('o/r#uuid', self.a, sid=uuid)
        payload = {'session_id': uuid, 'cwd': str(self.a), 'tool_input': {'command': 'touch file'}}
        env = self.identity_env(payload, missing=True)
        result = subprocess.run(['python3', str(LIB / 'resolve-think-gate.py'), '--workspace', str(self.ws), '--action-json'], env=env, text=True, capture_output=True, timeout=120)
        selected = json.loads(result.stdout)
        self.assertIsNone(selected['gate'])
        self.assertIn('Session id unresolved', selected['error'])
        self.assertIn('CRAFT_SESSION_DIR', selected['error'])
        result = subprocess.run(['python3', str(LIB / 'resolve-think-gate.py'), '--workspace', str(self.ws), '--repo-root', str(self.a), '--gate-name', 'investigate-gate'], env=env, text=True, capture_output=True, timeout=120)
        self.assertIsNone(json.loads(result.stdout))
        self.assertIn('Session id unresolved', result.stderr)
        payload['tool_name'] = 'Bash'
        mutation, guard = self.real_identity_hooks(payload, env)
        self.assertEqual(mutation.returncode, 2)
        self.assertIn('Session id unresolved', mutation.stderr)
        self.assertIn('Session id unresolved', guard.stderr)

    def test_craft_stamped_gate_accepted_with_sdk_uuid_payload(self):
        self.task('o/r#craft', self.a)
        payload = {'session_id': 'ffe0010a-0000-4000-8000-000000000000',
                   'transcript_path': TRANSCRIPT,
                   'cwd': str(self.a), 'tool_name': 'Bash', 'tool_input': {'command': 'touch file'}}
        result = subprocess.run(['bash', str(ROOT / 'hooks/bash/task-mutation-guard.sh')], input=json.dumps(payload), env=self.identity_env(payload), text=True, capture_output=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        mutation, guard = self.real_identity_hooks(payload, self.identity_env(payload))
        self.assertEqual(mutation.returncode, 0, mutation.stderr)
        self.assertIn('o/r#craft', guard.stdout)
        self.assertNotIn('Session id unresolved', guard.stderr)

    def test_unexpanded_template_cannot_share_task_or_scratch_authority(self):
        shared = self.ws / '{{SESSION_PATH}}'
        directory = shared / 'tasks/report-run'
        self.env['CCP_TASK_ID'] = 'report-run'
        write(directory / 'think-gate.json', dict(
            task_id='report-run', sessionId='__SESSION_PATH__',
            repo_root=str(self.repo), scope_paths=[str(self.a)],
            status='implementing', tier='A'))
        for name in ('CRAFT_SESSION_DIR', 'CRAFT_AGENT_SESSION_DIR', 'CLAUDE_SESSION_DIR'):
            env = {k: v for k, v in self.env.items() if k not in ('CRAFT_SESSION_DIR', 'CRAFT_AGENT_SESSION_DIR', 'CLAUDE_SESSION_DIR')}
            env[name] = str(shared)
            with patch.dict(os.environ, env, clear=True):
                self.assertEqual(r.session_id_from_env(), '')
                self.assertFalse(r.own_session_path(str(self.ws), str(directory / 'think-gate.json')))
            self.assertGate(2, 'touch report.pdf', cwd=self.a, env=env)
            self.assertGate(2, tool='Write', path=directory / 'think-gate.json', env=env)
        self.assertGate(0, 'ls', env={**self.env, 'CRAFT_SESSION_DIR': '{{SESSION_PATH}}'})
        for value in ('${SESSION_PATH}', '/tmp/${SESSION_PATH}/one', 'relative-session'):
            self.assertGate(2, 'touch report.pdf', cwd=self.a, env={**self.env, 'CRAFT_SESSION_DIR': value})

    def test_template_session_ids_never_create_shared_authority(self):
        directory = self.task('report-run', self.a, sid='__SESSION_ID__', slug='report-run')
        for name in ('CRAFT_SESSION_ID', 'CRAFT_AGENT_SESSION_ID', 'CLAUDE_SESSION_ID', 'SESSION_ID'):
            env = {k:v for k,v in self.env.items() if k not in ('CRAFT_SESSION_DIR', 'CRAFT_AGENT_SESSION_DIR', 'CLAUDE_SESSION_DIR', 'CRAFT_SESSION_ID', 'CRAFT_AGENT_SESSION_ID', 'CLAUDE_SESSION_ID', 'SESSION_ID')}
            env[name] = '{{SESSION_ID}}'
            self.assertGate(2, 'touch report.pdf', cwd=self.a, env=env)
            self.assertGate(2, tool='Write', path=directory / 'think-gate.json', env=env)
        for value in ('${SESSION_ID}', '$SESSION_ID', '%SESSION_ID%', '.', '..'):
            env = {k:v for k,v in self.env.items() if k != 'CRAFT_SESSION_DIR'}
            env['CRAFT_SESSION_ID'] = value
            self.assertGate(2, 'touch report.pdf', cwd=self.a, env=env)

    def test_reserved_placeholder_ids_and_directories_fail_closed(self):
        for name in ('CRAFT_SESSION_ID', 'CRAFT_AGENT_SESSION_ID', 'CLAUDE_SESSION_ID', 'CLAUDE_CODE_SESSION_ID'):
            for value in ('__SESSION_ID__', '__SESSION_PATH__', 'SESSION_ID', '__' + name + '__'):
                env = {k:v for k,v in self.env.items() if k != 'CRAFT_SESSION_DIR'}
                env[name] = value
                with patch.dict(os.environ, env, clear=True):
                    self.assertEqual(r.session_id_from_env(), '')
                    self.assertTrue(r.host_binding_present())
                self.assertGate(0, 'touch report.pdf', cwd=self.a, env=env)
        for name in ('CRAFT_SESSION_DIR', 'CRAFT_AGENT_SESSION_DIR', 'CLAUDE_SESSION_DIR'):
            env = {**self.env, name: str(self.ws / 'sessions' / ('__' + name + '__'))}
            with patch.dict(os.environ, env, clear=True):
                self.assertEqual(r.session_id_from_env(), '')

    def test_native_code_session_id_uses_own_task(self):
        self.task('report-run', self.a, slug='report-run')
        env = {k:v for k,v in self.env.items() if k != 'CRAFT_SESSION_DIR'}
        env['CLAUDE_CODE_SESSION_ID'] = 'one'
        self.assertGate(0, 'touch report.pdf', cwd=self.a, env=env)
        self.assertGate(2, 'touch report.pdf', cwd=self.b, env=env)

    def test_identity_free_callback_cannot_become_unbound_native(self):
        env = {k:v for k,v in self.env.items() if not k.startswith(('CRAFT_', 'CLAUDE_'))}
        env['CCP_HOOK_INPUT_JSON'] = json.dumps({'tool_input': {'command': 'git push'}})
        with patch.dict(os.environ, env, clear=True):
            self.assertTrue(r.host_binding_present())
            self.assertEqual(r.session_id_from_env(), '')

    def test_bootstrap_help_uses_alternate_host_directory(self):
        directory = self.ws / 'alternate/one'
        env = {k:v for k,v in self.env.items() if k != 'CRAFT_SESSION_DIR'}
        env['CRAFT_AGENT_SESSION_DIR'] = str(directory)
        self.assertGate(0, 'touch report.pdf', cwd=self.a, env=env)
        self.assertGate(2, tool='Write', path=directory / 'tasks/report-run/think-gate.json', env=env)



    def test_gate_less_action_does_not_create_a_workspace_stop(self):
        result = self.hook('touch new-report.pdf')
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_sibling_task_gate_cannot_stop_gate_less_task(self):
        self.task('older-design', self.repo, status='designing')
        self.env.pop('CCP_TASK_ID', None)
        os.environ.pop('CCP_TASK_ID', None)
        self.assertGate(0, 'touch sibling-output')
        self.assertGate(2, "CCP_TASK_ID='older-design' touch design-output")

    def test_report_run_and_design_task_are_independent_with_plain_slugs(self):
        self.task('report-run', self.a, slug='report-run')
        self.task('other-design', self.b, status='designing', slug='other-design')
        self.assertGate(0, command="CCP_TASK_ID='report-run' python3 main.py --start 2026-01-01 --end 2026-10-29 --output outputs/reports/ytd.pdf", cwd=self.a)
        self.assertGate(2, command="CCP_TASK_ID='other-design' touch design.txt", cwd=self.b)

    def test_environment_craft_session_dir_wins_conflicting_payload(self):
        self.task('o/r#envdir', self.a)
        payload = {'session_id': 'ffe0010a-0000-4000-8000-000000000000',
                   'transcript_path': str(self.ws / 'sessions/other/session.jsonl'),
                   'cwd': str(self.a), 'tool_input': {'command': 'touch file'}}
        env = {**self.env, 'CRAFT_SESSION_ID': 'conflicting', 'CCP_HOOK_INPUT_JSON': json.dumps(payload)}
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(r.session_id_from_env(), 'one')
            self.assertIsNotNone(r.resolve_action(str(self.ws), payload)['gate'])
        payload['tool_name'] = 'Bash'
        mutation, guard = self.real_identity_hooks(payload, env)
        self.assertEqual(mutation.returncode, 0, mutation.stderr)
        self.assertIn('o/r#envdir', guard.stdout)
        self.assertNotIn('Session id unresolved', guard.stderr)

    def target_repositories(self):
        for path, origin in [(self.ws, 'https://example.invalid/owner/configs.git'),
                             (self.repo, 'https://example.invalid/owner/utilities.git')]:
            subprocess.run(['git', 'init', '-q', str(path)], check=True, timeout=120)
            subprocess.run(['git', '-C', str(path), 'config', 'remote.origin.url', origin], check=True, timeout=120)

    def test_workspace_repo_metadata_for_other_origin_rejected_with_diagnostic(self):
        self.target_repositories()
        directory = self.task('o/r#target', self.a)
        gate = directory / 'think-gate.json'
        data = json.loads(gate.read_text()); data['repo_root'] = str(self.ws); write(gate, data)
        result = self.assertGate(2, 'touch file', cwd=self.a)
        for detail in [str(gate), 'repo_root=' + str(self.ws), 'configs.git', str(self.repo), 'utilities.git', 'TARGET repository']:
            self.assertIn(detail, result.stderr)

    def test_correct_target_repo_metadata_accepted(self):
        self.target_repositories()
        self.task('o/r#target', self.a)
        self.assertGate(0, 'touch file', cwd=self.a)
        artifact = self.ws / 'sessions/one/tasks' / r.task_slug('o/r#target') / 'investigate-gate.json'
        data = json.loads(artifact.read_text()); data['repo_root'] = str(self.ws); write(artifact, data)
        self.assertGate(0, 'touch file', cwd=self.a)
        self.assertGate(2, 'touch file', cwd=self.b)

    def test_workspace_cwd_does_not_override_correct_target_repo(self):
        self.target_repositories()
        directory = self.task('o/r#target', self.a)
        self.assertGate(0, 'touch ' + str(self.a / 'file'), cwd=self.ws)
        with patch.dict(os.environ, {'CCP_HOOK_INPUT_JSON': json.dumps({'cwd':str(self.ws)})}):
            found = r.find_gate_for_repo(str(self.ws), str(self.a))
        self.assertEqual(found['path'], str(directory / 'think-gate.json'))

    def test_independent_tasks_and_state_changes(self):
        a = self.task('o/r#1', self.a, 'designing')
        self.task('o/r#2', self.b)
        self.assertGate(0, "CCP_TASK_ID='o/r#2' touch file", cwd=self.b)
        self.assertGate(2, "CCP_TASK_ID='o/r#1' touch file", cwd=self.a)
        self.assertGate(0, "CCP_TASK_ID='o/r#2' touch " + str(self.b / 'file'))
        write(a / 'think-gate.json', dict(ticket='o/r#1', sessionId='one', repo_root=str(self.repo), scope_paths=[str(self.a)], status='disposed'))
        self.assertGate(0, "CCP_TASK_ID='o/r#2' touch file", cwd=self.b)
        self.assertGate(2, "CCP_TASK_ID='o/r#1' touch file", cwd=self.a)

    def test_scope_specificity_and_true_tie(self):
        self.task('o/r#1', self.repo, 'designing')
        self.task('o/r#2', self.b)
        self.assertGate(0, "CCP_TASK_ID='o/r#2' touch file", cwd=self.b)
        self.task('o/r#3', self.b)
        # Overlapping task scopes do not create a cross-task tie once the
        # current Task is explicit; only duplicate records for that same task
        # are ambiguous.
        self.assertGate(0, "CCP_TASK_ID='o/r#2' touch file", cwd=self.b)
        self.assertGate(0, "CCP_TASK_ID='o/r#3' touch file", cwd=self.b)
        self.assertGate(0, "CCP_TASK_ID='o/r#2' touch file", cwd=self.b)
        self.assertGate(0, 'cmp x y', cwd=self.b)

    def test_multitarget_cd_git_and_escape(self):
        self.task('o/r#1', self.a, 'designing'); self.task('o/r#2', self.b)
        self.assertGate(0, 'cd ' + str(self.b) + ' && touch file')
        self.assertGate(2, 'git -C ' + str(self.b) + ' add file')  # repo-wide, not nested ownership
        self.assertGate(2, 'touch ' + str(self.a / 'x') + ' ' + str(self.b / 'x'))
        self.assertGate(0, 'cp ' + str(self.a / 'source') + ' ' + str(self.b / 'dest'))
        self.assertGate(2, 'echo x > ' + str(self.a / 'x'), cwd=self.b)
        self.assertGate(2, 'touch ../../escape', cwd=self.b)
        self.assertGate(2, 'touch "$(echo /elsewhere)"', cwd=self.b)
        self.assertGate(2, 'touch "x"', cwd=self.b, env={**self.env, 'CCP_TASK_ID': 'no-such-task'})
        self.assertGate(2, "CCP_TASK_ID='o/r#1' touch x", cwd=self.b, env={**self.env, 'CCP_TASK_ID': 'o/r#2'})

    def test_option_values_cannot_redirect_targets(self):
        # Review of #1055 at 2bc6e62: trailing or attached option values were
        # taken as targets (or dropped), so a write into task B's scope was
        # charged to task A's cwd, or to an own-session path with no gate.
        self.task('o/r#1', self.a)                    # A implementing
        self.task('o/r#2', self.b, 'designing')       # B designing: writes into b blocked
        b = str(self.b / 'f')
        for command in [
            'cp src ' + b + ' -S .bak',
            'cp src ' + b + ' --suffix .bak',
            'cp -aS .bak src ' + b,
            'mv src ' + b + ' -S .bak',
            'chmod --reference=src ' + b,
            'chmod --reference src ' + b,
            'chown --reference=src ' + b,
            'cp -t ' + str(self.b) + ' src',
            'mv -vt ' + str(self.b) + ' src',
            'touch -- ' + b,
            'sort -o' + b + ' src',
            'sort --output=' + b + ' src',
        ]:
            with self.subTest(command=command):
                self.assertGate(2, command, cwd=self.a)
        sd = self.ws / 'sessions/one/plans'; sd.mkdir(parents=True, exist_ok=True)
        self.assertGate(2, 'cp notes.md ' + b + ' -S .bak', cwd=sd)
        # Legitimate forms inside A's own scope still pass.
        self.assertGate(0, "CCP_TASK_ID='o/r#1' cp src dst -S .bak", cwd=self.a)
        self.assertGate(0, "CCP_TASK_ID='o/r#1' chmod --reference=src dst", cwd=self.a)
        self.assertGate(0, "CCP_TASK_ID='o/r#1' chmod 644 dst", cwd=self.a)
        self.assertGate(0, "CCP_TASK_ID='o/r#1' cp " + str(self.b / 'src') + ' dst', cwd=self.a)  # sources are reads

    def test_large_recursive_copy_sources_are_reads(self):
        destination = self.ws / 'sessions/one/data/preservation'
        destination.parent.mkdir(parents=True)
        source = self.b / 'preserved'
        source.mkdir()
        for index in range(19033):
            (source / str(index)).touch()
            if index == 2000:
                with self.subTest(entries=2001):
                    self.assertGate(0, 'cp -pR ' + str(source) + ' ' + str(destination))
        with self.subTest(entries=19033):
            self.assertGate(0, 'cp -pR ' + str(source) + ' ' + str(destination))
        for flags in ['-ac', '-RX', '-RL']:
            self.assertGate(0, 'cp ' + flags + ' ' + str(source) + ' ' + str(destination))
        self.assertFalse(destination.exists())  # hook inspection never executes cp

    def test_copy_aliases_destinations_and_options_keep_real_write_scope(self):
        own = self.ws / 'sessions/one/data'
        own.mkdir(parents=True)
        source = self.b / 'preserved'; source.mkdir()
        external = self.b / 'protected'; external.write_text('unchanged')
        (source / 'alias').symlink_to(external)
        for flags in ['-S -l', '-S -s', '-pS -l', '--suffix --link', '-Sl', '-SS', '-Slp', '-aSl']:
            self.assertGate(0, 'cp ' + flags + ' ' + str(external) + ' ' + str(own/'copy'))
        for flags in ['-R', '-pR', '-a', '-RLP', '-La', '-RP -S -L']:
            with self.subTest(flags=flags):
                self.assertGate(0, 'cp ' + flags + ' ' + str(source) + ' ' + str(own/'copy'))
        for flags in ['-RL', '-RPL', '-aL']:
            self.assertGate(0, 'cp ' + flags + ' ' + str(source) + ' ' + str(own/'copy'))
        self.task('o/r#copy-alias', self.repo)
        for flags in ['-l', '-s', '-al', '--link', '--symbolic-link']:
            with self.subTest(flags=flags):
                self.assertGate(2 if flags == '-s' else 0,
                                'cp ' + flags + ' ' + str(external) + ' ' + str(own/'copy'))
        for flags in ['--unexpected', '-Z', '-SS -l', '-S -l -l', '-S -s -s']:
            expected = 0 if flags in {'-SS -l', '-S -l -l'} else 2
            with self.subTest(flags=flags):
                self.assertGate(expected, 'cp ' + flags + ' ' + str(external) + ' ' + str(own/'copy'))
        self.env.pop('CCP_TASK_ID', None)
        self.assertGate(0, 'mv ' + str(external) + ' ' + str(own/'copy'))
        escaped = own/'escape'; escaped.symlink_to(external)
        self.assertGate(0, 'cp -L ' + str(external) + ' ' + str(escaped))
        self.assertGate(0, 'cp -L ' + str(external) + ' ' + str(own/'copy') + ' && touch ' + str(self.b/'write'))
        (source/'alias').unlink(); (source/'alias').symlink_to(own/'internal')
        self.assertGate(0, 'cp -R ' + str(source) + ' ' + str(own/'copy'))
        self.assertEqual(external.read_text(), 'unchanged')
        self.assertFalse((own/'copy').exists())

    def test_copy_suffix_values_match_native_gnu_copy_alias_effects(self):
        binary = shutil.which('gcp') or shutil.which('cp')
        source = self.b/'source'; source.write_text('preserved')
        own = self.ws/'sessions/one/data'; own.mkdir(parents=True)
        destination = own/'copy'
        for options, alias in [(['-Sl'], False), (['-SS'], False), (['-S', '-l'], False),
                               (['-pS', '-s'], False), (['-Sl', '-l'], True), (['-SS', '-l'], True)]:
            self.assertGate(0, 'cp '+ ' '.join(options)+' '+str(source)+' '+str(destination))
            subprocess.run([binary, *options, str(source), str(destination)], check=True, capture_output=True, timeout=15)
            self.assertEqual(os.path.samefile(source, destination), alias)
            self.assertEqual(source.read_text(), 'preserved')
            destination.unlink()
        link = self.b/'source-link'; link.symlink_to(source)
        other = self.b/'other'; other.write_text('other')
        destination.mkdir()
        self.assertGate(0, 'cp -RP -SS '+str(link)+' '+str(other)+' '+str(destination))
        subprocess.run([binary, '-RP', '-SS', str(link), str(other), str(destination)],
                       check=True, capture_output=True, timeout=15)
        self.assertTrue((destination/link.name).is_symlink())
        self.assertEqual((destination/other.name).read_text(), 'other')

    def test_copy_inspection_failures_never_invent_source_writes(self):
        import task_actions
        source = self.b/'preserved'; source.mkdir()
        destination = self.ws/'sessions/one/data/copy'
        destination.parent.mkdir(parents=True)
        command = 'cp -R '+str(source)+' '+str(destination)
        original = os.lstat
        def failed_entry(path, *args, **kwargs):
            if str(path) == str(source):
                raise OSError('unreadable source entry')
            return original(path, *args, **kwargs)
        with patch.object(task_actions.os, 'lstat', side_effect=failed_entry):
            outcome = task_actions.action(command, str(self.repo))
        self.assertIn('cannot inspect preserved copy alias entry', outcome['error'])
        self.assertFalse(outcome['read_only'])
        with patch.object(task_actions.time, 'monotonic', side_effect=[0, 11]):
            outcome = task_actions.action(command, str(self.repo))
        self.assertIn('inspection budget exceeded', outcome['error'])
        self.assertIn('cp -RL', outcome['error'])
        self.assertNotIn(str(source), outcome['paths'])

    def test_symlink_and_prefix_do_not_match(self):
        self.task('o/r#2', self.b)
        outside = self.ws / 'outside'; outside.mkdir()
        (self.b / 'link').symlink_to(outside, target_is_directory=True)
        self.assertGate(2, 'touch link/file', cwd=self.b)
        sibling = self.repo / 'b-foreign'; sibling.mkdir()
        self.assertGate(2, 'touch file', cwd=sibling)

    def test_exact_artifact_identity_and_wrong_session(self):
        directory = self.task('o/r#2', self.b)
        artifact = directory / 'investigate-gate.json'
        for identity in ('o/r#20', 'foreign/r#2', '#2'):
            write(artifact, {'ticket': identity, 'findings': [1]})
            self.assertGate(0, 'touch file', cwd=self.b)
            self.assertGate(2, 'touch file', cwd=self.a)
        write(artifact, {'ticket': 'o/r#2', 'sessionId': 'other', 'findings': [1]})
        self.assertGate(0, 'touch file', cwd=self.b)
        self.assertGate(2, 'touch file', cwd=self.a)

    def test_root_singletons_never_authorize_or_satisfy(self):
        self.task('o/r#2', self.b, artifacts=False)
        for name in ('think', 'investigate', 'junior-senior', 'artifacts-posted', 'review'):
            write(self.ws / (name + '-gate.json'), {'ticket': 'o/r#2', 'repo_root': str(self.repo), 'status': 'implementing', 'findings': [1], 'junior_found': True, 'senior_found': True, 'investigate_posted': True, 'premortem_posted': True})
        self.assertGate(0, 'touch file', cwd=self.b)
        self.assertGate(2, "CCP_TASK_ID='o/r#lifecycle' touch file", cwd=self.a)
        unknown = {k: v for k, v in self.env.items() if not k.startswith('CRAFT_SESSION')}
        self.assertGate(2, 'touch file', env=unknown)
        # Diagnostic-only unknown-session legacy read is exact canonical repo.
        with unittest.mock.patch.dict(os.environ, unknown, clear=True):
            self.assertIsNotNone(r.find_gate_for_repo(str(self.ws), str(self.repo)))
            self.assertIsNone(r.find_gate_for_repo(str(self.ws), str(self.a)))

    def test_no_gate_reads_and_hostile_unknown_shapes(self):
        reads = ['cmp x y', "grep 'pip install' x", 'grep "quoted \'pattern\'" x | wc -l', 'git -C /x rev-parse HEAD && ls /x', "python3 -I -c 'import json; d=json.load(open(\"x\")); print(d)'", "python3 -I -c 'import ast; print(ast.dump(ast.parse(open(\"x\").read())))'"]
        for command in reads:
            with self.subTest(command=command): self.assertGate(0, command)
        mutations = ['touch x', 'find . -exec touch x \\;', 'rg --pre touch x', 'git status | tee x',
                     'echo x > y', 'git branch new', 'git tag new', 'printf -v var x', 'xxd -r input output',
                     'git branch --list --delete x']
        for command in mutations:
            with self.subTest(command=command): self.assertGate(0, command)
        unsupported = ["python3 -I -c 'open(\"x\",\"w\")'", "python3 -I -c 'import os; os.remove(\"x\")'",
                       "python3 -I -c 'print(1,file=open(\"x\",\"w\"))'", 'git log --ext-diff',
                       'jq . $(touch x)', 'env touch x', 'touch ~/outside', 'touch *.txt']
        for command in unsupported:
            with self.subTest(command=command): self.assertGate(0, command)
        self.assertGate(0, 'touch x')
        self.assertGate(2, 'gh api x -XPOST')
        self.assertGate(2, 'gh api x -fkey=value')
        self.task('o/r#opaque', self.repo, status='reviewing')
        for command in unsupported:
            with self.subTest(command=command): self.assertGate(2, command)

    def test_missing_artifacts_and_terminal_do_not_bypass(self):
        directory = self.task('o/r#2', self.b, artifacts=False)
        self.assertGate(0, 'touch file', cwd=self.b)
        data = json.loads((directory / 'think-gate.json').read_text()); data['status'] = 'complete'
        write(directory / 'think-gate.json', data)
        write(directory / 'investigate-gate.json', {**data, 'findings': [1]})
        self.assertGate(2, 'touch file', cwd=self.b)

    def test_hostile_review_opaque_and_nested_targets(self):
        self.task('o/r#2', self.b)
        for command in ["python3 -c 'open(\"/outside\",\"w\").write(\"x\")'", "bash -c 'touch /outside'"]:
            self.assertGate(2, command, cwd=self.b)
        for command in ['some-writer nested/../../../outside', 'writer --output=/outside']:
            # The current task is bound to self.b; unresolved writer
            # destinations cannot be proven inside that scope.
            self.assertGate(2, command, cwd=self.b)

    def test_path_tools(self):
        self.task('o/r#1', self.a, 'designing'); self.task('o/r#2', self.b)
        for tool in ('Write', 'Edit', 'MultiEdit', 'NotebookEdit'):
            self.assertGate(0, tool=tool, path=self.b / 'x')
            self.assertGate(2, tool=tool, path=self.a / 'x')

    def test_parked_task_yields_selection_and_resumes_without_losing_state(self):
        parked = self.task('o/r#parked', self.a, slug='parked')
        active = self.task('o/r#active', self.a, slug='active')
        parked_gate = parked / 'think-gate.json'
        active_gate = active / 'think-gate.json'
        original = json.loads(parked_gate.read_text())
        # A stale legacy copy must not reappear when its canonical Task pauses.
        write(parked.parent.parent / 'think-gate.json', original)
        for status in ('parked', 'paused', 'on-hold'):
            with self.subTest(status=status):
                write(parked_gate, {**original, 'status': status})
                self.assertGate(0, 'touch current', cwd=self.a)
                self.assertGate(0, tool='Write', path=self.a / 'current')
                self.assertGate(0, "CCP_TASK_ID='o/r#active' touch bound", cwd=self.a)
                selected = r.select_task(str(self.ws), [str(self.a / 'current')], binding='o/r#active')
                self.assertEqual(selected['gate']['path'], str(active_gate))
                self.assertGate(2, "CCP_TASK_ID='o/r#parked' touch paused", cwd=self.a)
                self.assertTrue(r._canonical_seen(str(parked.parent.parent), 'one', 'o/r#parked', str(self.ws)))
                # Resume the original gate in place; no disposal or recreation.
                active_data = json.loads(active_gate.read_text())
                write(active_gate, {**active_data, 'status': 'parked'})
                self.assertGate(2, 'touch no-active-task', cwd=self.a)
                write(parked_gate, original)
                self.assertGate(0, "CCP_TASK_ID='o/r#parked' touch resumed", cwd=self.a)
                self.assertEqual(r.select_task(str(self.ws), [str(self.a / 'resumed')], binding='o/r#parked')['gate']['path'], str(parked_gate))
                self.assertGate(2, "CCP_TASK_ID='o/r#parked' touch foreign", cwd=self.b)
                self.assertEqual(json.loads(parked_gate.read_text()), original)
                self.assertTrue((parked / 'investigate-gate.json').exists())
                write(active_gate, active_data)

    def test_unknown_task_status_still_fails_closed(self):
        unknown = self.task('o/r#unknown', self.a, status='implementng')
        self.assertGate(2, 'touch typo', cwd=self.a)
        self.assertGate(2, "CCP_TASK_ID='o/r#unknown' touch typo", cwd=self.a)
        self.task('o/r#active', self.a)
        self.assertGate(0, 'touch sibling-no-ambiguity', cwd=self.a)
        self.assertGate(0, "CCP_TASK_ID='o/r#active' touch bound", cwd=self.a)
        self.assertTrue((unknown / 'think-gate.json').exists())

    def test_session_legacy_read(self):
        identity = 'o/r#2'
        directory = self.task(identity, self.b)
        legacy = directory.parent.parent
        shutil.copyfile(directory / 'think-gate.json', legacy / 'think-gate.json')
        # Cleanup cannot reactivate an old legacy copy in a migrated session.
        self.assertGate(0, 'rm ' + str(directory / 'think-gate.json'))
        (directory / 'think-gate.json').unlink()
        self.assertGate(2, 'touch file', cwd=self.b)
        # A genuinely legacy-only session remains supported, with root companions.
        legacy_only = self.ws / 'sessions/legacy-only'
        for source in [legacy / 'think-gate.json', *directory.glob('*-gate.json')]:
            data = json.loads(source.read_text()); data['sessionId'] = 'legacy-only'
            write(legacy_only / source.name, data)
        env = {'CRAFT_SESSION_DIR': str(legacy_only), 'CCP_TASK_ID': identity}
        self.assertGate(0, "CCP_TASK_ID='o/r#2' touch file", cwd=self.b, env=env)
        self.assertGate(2, "CCP_TASK_ID='o/r#2' touch file", cwd=self.a, env=env)
        # Another task's canonical state must not retire this legacy task.
        self.task('o/r#other', self.a, status='designing', sid='legacy-only')
        self.assertGate(0, "CCP_TASK_ID='o/r#2' touch file", cwd=self.b, env=env)
        self.assertGate(2, "CCP_TASK_ID='o/r#2' touch file", cwd=self.a, env=env)

    def test_concurrent_task_diagnostics_do_not_write_preparation_companions(self):
        def run(sid, ticket):
            directory = self.task(ticket, self.repo, sid=sid, artifacts=False)
            env = {**self.env, 'CRAFT_SESSION_DIR': str(directory.parent.parent), 'CCP_TASK_ID': ticket}
            result = subprocess.run(['bash', str(ROOT / 'hooks/resolver/pipeline-state-guard.sh')],
                input=json.dumps(craft_payload(cwd=str(self.repo))), env=env, capture_output=True, text=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(ticket, result.stdout)
            self.assertEqual(sorted(path.name for path in directory.iterdir()), ['think-gate.json'])
            return directory
        with concurrent.futures.ThreadPoolExecutor() as pool:
            directories = list(pool.map(lambda pair: run(*pair), [('one', 'o/r#1'), ('two', 'o/r#2')]))
        self.assertNotEqual(directories[0], directories[1])
        self.assertFalse(list(self.ws.glob('*gate*.json')))



    def test_pipeline_session_task_independent_of_cwd(self):
        shutil.copytree(ROOT / 'hooks', self.ws / 'hooks')
        fakebin = self.ws / 'fakebin'; fakebin.mkdir()
        comment = ('current behavior intended behavior steps to get there success criteria '
                   'what could go wrong hasty mistakes observable behavior over-focusing '
                   'leave out prior work right environment failure case instance or class '
                   'done match skip if nobody findings citations disposition fact sheet '
                   'investigation verified evidence severity: tiger risks pre-mortem elephant mitigation')
        gh = fakebin / 'gh'
        gh.write_text('#!' + sys.executable + '\nimport json\nprint(json.dumps(' + repr(comment) + '))\n')
        gh.chmod(0o755)
        git_env = {**self.env, 'GIT_AUTHOR_NAME': 'Fixture', 'GIT_AUTHOR_EMAIL': 'fixture@example.invalid',
                   'GIT_COMMITTER_NAME': 'Fixture', 'GIT_COMMITTER_EMAIL': 'fixture@example.invalid'}
        tree = subprocess.check_output(['git', '-C', str(self.repo), 'mktree'], input=b'', env=git_env, timeout=20).decode().strip()
        commit = subprocess.check_output(['git', '-C', str(self.repo), 'commit-tree', tree, '-m', 'fixture'], env=git_env, timeout=20).decode().strip()
        subprocess.run(['git', '-C', str(self.repo), 'update-ref', 'HEAD', commit], check=True, env=git_env, timeout=20)
        subprocess.run(['git', '-C', str(self.repo), 'remote', 'add', 'origin', 'https://github.com/o/r.git'], check=True, timeout=20)
        sibling = self.ws / 'sibling-worktree'
        subprocess.run(['git', '-C', str(self.repo), 'worktree', 'add', '--detach', str(sibling), commit], check=True, capture_output=True, env=git_env, timeout=20)

        def check(label, cwd, *, extra=False, binding='', override='', foreign=False, expect=True, request=None):
            sid = 'pipeline-' + label
            write(self.ws / 'sessions' / sid / 'session.jsonl', {'id': sid, 'sdkSessionId': SDK_UUID})
            directory = self.task('o/r#1292', sibling, sid=sid)
            data = json.loads((directory / 'think-gate.json').read_text())
            data['repo_root'] = str(sibling)
            data['task_id'] = 'legacy-local-task-id'
            write(directory / 'think-gate.json', data)
            if foreign:
                data['sessionId'] = 'other'
                write(directory / 'think-gate.json', data)
            other_directory = None
            if extra:
                other_directory = self.task('o/r#1293', self.repo, sid=sid, artifacts=False)
                other_before = (other_directory / 'think-gate.json').read_bytes()
            for name in ('junior-senior', 'artifacts-posted'):
                (directory / (name + '-gate.json')).unlink()
            env = {**self.env, 'CRAFT_SESSION_DIR': str(directory.parent.parent),
                   'PATH': str(fakebin) + os.pathsep + self.env['PATH'],
                   'CCP_TASK_ID': binding, 'CLAUDE_THINK_GATE': override}
            payload = craft_payload(cwd=str(cwd), hook_event_name='UserPromptSubmit')
            payload.update(request or {})
            result = subprocess.run(['bash', str(self.ws / 'hooks/resolver/pipeline-state-guard.sh')],
                                    input=json.dumps(payload), env=env, capture_output=True, text=True, timeout=120)
            self.assertEqual(result.returncode, 0, result.stderr)
            if label == 'ambiguous':
                self.assertIn('Ambiguous task ownership', result.stderr)
            for name in ('junior-senior', 'artifacts-posted'):
                artifact = directory / (name + '-gate.json')
                self.assertFalse(artifact.exists(), label + result.stdout + result.stderr)
                if expect:
                    self.assertIn('legacy-local-task-id', result.stdout)
                else:
                    self.assertNotIn('Task \"legacy-local-task-id\"', result.stdout)
            if other_directory:
                self.assertEqual((other_directory / 'think-gate.json').read_bytes(), other_before)
                for name in ('junior-senior', 'artifacts-posted'):
                    self.assertFalse((other_directory / (name + '-gate.json')).exists(), label)
            # Diagnostic discovery must not expand mutation authority to the cwd.
            if expect and cwd != sibling:
                # A new tool event must carry the selected Task; a prompt
                # selector is not a persistent mutation of the host environment.
                self.assertGate(2, 'touch unauthorized', cwd=cwd, env={**env, 'CCP_TASK_ID': 'legacy-local-task-id'})

        check('sibling', self.repo)
        check('nongit', self.ws)
        check('same', sibling)
        check('foreign', self.repo, foreign=True, expect=False)
        check('ambiguous', self.repo, extra=True, expect=False)
        check('bound', self.repo, extra=True, binding='legacy-local-task-id')
        check('typed-turn', self.repo, extra=True, request={'task_id': 'legacy-local-task-id'})
        check('environment-priority', self.repo, extra=True, binding='legacy-local-task-id', request={'task_id': 'o/r#1293'})
        check('environment-prompt-priority', self.repo, extra=True, binding='legacy-local-task-id', request={'prompt': 'CCP_TASK_ID=o/r#1293'})
        check('environment-conflict-priority', self.repo, extra=True, binding='legacy-local-task-id', request={'task_id': 'o/r#1293', 'prompt': 'CCP_TASK_ID=legacy-local-task-id'})
        check('prompt-turn', self.repo, extra=True, request={'prompt': 'Continue the assigned task.\nCCP_TASK_ID=legacy-local-task-id\nPreserve the other task.'})
        check('long-prompt-turn', self.repo, extra=True, request={'prompt': 'context ' * 1000 + '\nCCP_TASK_ID=legacy-local-task-id'})
        check('long-conflict-turn', self.repo, extra=True, expect=False, request={'prompt': 'CCP_TASK_ID=legacy-local-task-id\n' + 'context ' * 1000 + '\nCCP_TASK_ID=o/r#1293'})
        check('nested-turn', self.repo, extra=True, request={'metadata': {'task_id': 'legacy-local-task-id'}})
        check('conflicting-turn', self.repo, extra=True, expect=False, request={'task_id': 'legacy-local-task-id', 'prompt': 'CCP_TASK_ID=o/r#1293'})
        check('unknown-turn', self.repo, extra=True, expect=False, request={'task_id': 'o/r#9999'})
        check('operational-id-turn', self.repo, extra=True, request={'task_id': 'legacy-local-task-id'})
        check('issue-reference-is-not-selector', self.repo, extra=True, expect=False, request={'task_id': 'o/r#1292'})
        check('quoted-turn', self.repo, extra=True, expect=False, request={'prompt': '> CCP_TASK_ID=legacy-local-task-id'})
        check('fenced-turn', self.repo, extra=True, expect=False, request={'prompt': '```text\nCCP_TASK_ID=legacy-local-task-id\n```'})
        check('quote-fence-blank-turn', self.repo, extra=True, expect=False, request={'prompt': '> Example task:\n```text\n\nCCP_TASK_ID=o/r#1293\n```'})
        check('invalid-turn', self.repo, extra=True, expect=False, request={'task_id': '../invalid task'})
        check('foreign-typed', self.repo, extra=True, foreign=True, expect=False, request={'task_id': 'legacy-local-task-id'})
        check('unknown-binding', self.repo, binding='o/r#9999', expect=False)
        check('foreign-override', self.repo, override=str(self.ws / 'foreign.json'), expect=False)


    def test_same_issue_distinct_task_selectors_preserve_scope_and_artifacts(self):
        first = self.task('o/r#3133', self.a, slug='inspector')
        second = self.task('o/r#3133', self.b, slug='capture')
        for directory, identity in ((first, 'inspector-task'), (second, 'capture-task')):
            for path in directory.glob('*-gate.json'):
                data = json.loads(path.read_text())
                data['task_id'] = identity
                write(path, data)
        for directory, identity, owned, foreign in ((first, 'inspector-task', self.a, self.b),
                                                    (second, 'capture-task', self.b, self.a)):
            os.environ['CCP_TASK_ID'] = identity
            self.assertEqual(r.find_session_gate(str(self.ws))['path'], str(directory / 'think-gate.json'))
            self.assertEqual(r.find_session_gate(str(self.ws), 'investigate-gate')['path'], str(directory / 'investigate-gate.json'))
            self.assertEqual(r.select_task(str(self.ws), [str(owned)])['gate']['path'], str(directory / 'think-gate.json'))
            self.assertIsNone(r.select_task(str(self.ws), [str(foreign)])['gate'])
            self.assertGate(0, tool='Write', path=owned / 'new.txt', env={**self.env, 'CCP_TASK_ID': identity})
            self.assertGate(2, tool='Write', path=foreign / 'new.txt', env={**self.env, 'CCP_TASK_ID': identity})
        for binding in ('', 'unknown-task', 'o/r#3133'):
            with self.subTest(binding=binding):
                if binding: os.environ['CCP_TASK_ID'] = binding
                else: os.environ.pop('CCP_TASK_ID', None)
                self.assertIsNone(r.find_session_gate(str(self.ws)))
        # Same issue reference does not let the other Task's artifact satisfy it.
        artifact = second / 'investigate-gate.json'
        data = json.loads(artifact.read_text()); data['task_id'] = 'inspector-task'
        write(artifact, data)
        os.environ['CCP_TASK_ID'] = 'capture-task'
        self.assertIsNone(r.find_session_gate(str(self.ws), 'investigate-gate'))
        # A duplicate explicit id is still ambiguous, never directory-order selected.
        data = json.loads((second / 'think-gate.json').read_text())
        data['task_id'] = 'inspector-task'; write(second / 'think-gate.json', data)
        os.environ['CCP_TASK_ID'] = 'inspector-task'
        self.assertIsNone(r.find_session_gate(str(self.ws)))

    def test_explicit_task_id_canonical_retirement_keeps_ticket_only_legacy_closed(self):
        directory = self.task('o/r#3133', self.a, slug='canonical')
        legacy = directory.parent.parent / 'think-gate.json'
        write(legacy, json.loads((directory / 'think-gate.json').read_text()))
        data = json.loads((directory / 'think-gate.json').read_text())
        data['task_id'] = 'exact-task-id'; write(directory / 'think-gate.json', data)
        self.assertEqual(len(r._session_thinks(str(self.ws))), 1)
        (directory / 'think-gate.json').unlink()
        self.assertEqual(r._session_thinks(str(self.ws)), [])

    def test_direct_own_lifecycle_delete_retires_ticket_alias_before_enumeration(self):
        directory = self.task('o/r#3133', self.a, slug='canonical')
        gate = directory / 'think-gate.json'
        legacy = directory.parent.parent / 'think-gate.json'
        write(legacy, json.loads(gate.read_text()))
        data = json.loads(gate.read_text())
        data['task_id'] = 'exact-task-id'
        write(gate, data)
        # The real lifecycle hook must remember both denial identities before
        # the host removes the gate, without any prior Task enumeration.
        claims = directory.parent / '.canonical'
        self.assertFalse(claims.exists())
        self.assertGate(0, "CCP_TASK_ID='exact-task-id' rm " + shlex.quote(str(gate)))
        gate.unlink()
        self.assertEqual(r._session_thinks(str(self.ws)), [])
        self.assertGate(2, 'touch file', cwd=self.a)

    def test_selected_task_non_git_roots_do_not_expand_physical_scope(self):
        # The default fixture is inside this source checkout: use a genuine
        # outside-Git workspace so a parent repository cannot supply identity.
        with tempfile.TemporaryDirectory() as outside:
            f = Gates()
            with patch.dict(globals(), ROOT=Path(outside)):
                f.setUp()
            try:
                private = f.ws / 'sessions/one/data/capture'
                private.mkdir(parents=True)
                self.assertFalse(r._target_repo(str(private)))
                directory = f.task('o/r#3133', private, slug='private-capture', artifacts=False)
                path = directory / 'think-gate.json'
                data = json.loads(path.read_text())
                data['task_id'] = 'four-cycle-capture'
                os.environ['CCP_TASK_ID'] = 'four-cycle-capture'
                for root in (str(private), ''):
                    data['repo_root'] = root
                    write(path, data)
                    self.assertEqual(r.select_task(str(f.ws), [str(private / 'body.csv')])['gate']['path'], str(path))
                    self.assertIsNone(r.select_task(str(f.ws), [str(private.parent / 'foreign.csv')])['gate'])
                data['sessionId'] = 'two'; write(path, data)
                self.assertIsNone(r.find_session_gate(str(f.ws)))
            finally:
                f.tearDown()

    def test_ticketless_pipeline_does_not_borrow_other_task_plans(self):
        gate = self.task('design-task', self.a, status='designing', artifacts=False) / 'think-gate.json'
        data = json.loads(gate.read_text())
        data.pop('ticket')
        data['task_id'] = 'explicit-task-a'
        gate.write_text(json.dumps(data))
        plans = self.ws / 'plans'
        plans.mkdir()
        (plans / 'fact-sheet-other.md').write_text('unrelated-task-b findings')
        (plans / 'pre-mortem-other.md').write_text('unrelated-task-b Severity: low')
        result = subprocess.run(['python3', str(LIB / 'pipeline_state.py'), str(gate), str(self.ws), str(LIB)],
                                env=self.env, text=True, capture_output=True, timeout=120)
        self.assertEqual(result.returncode, 0)
        self.assertIn('explicit-task-a', result.stdout)
        self.assertNotIn('unrelated-task-b', result.stdout)


    def test_own_session_gate_lifecycle_end_to_end(self):
        self.assertNotIn('CRAFT_SESSION_ID', self.env)
        self.assertNotIn('CCP_TASK_ID', self.env)
        own = Path(self.env['CRAFT_SESSION_DIR'])
        directory = own / 'tasks' / r.task_slug('o/r#lifecycle')
        self.assertGate(0, 'mkdir -p ' + str(directory), cwd=self.ws)
        directory.mkdir(parents=True)
        gate = directory / 'think-gate.json'
        data = dict(ticket='o/r#lifecycle', sessionId='one', repo_root=str(self.repo), scope_paths=[str(self.a)], status='designing')
        def approved(path, content, tool='Write'):
            if path.name.endswith('-gate.json'):
                self.env['CCP_TASK_ID'] = 'o/r#lifecycle'
            self.assertGate(0, tool=tool, path=path, cwd=self.ws)
            if isinstance(content, str):
                path.parent.mkdir(parents=True, exist_ok=True); path.write_text(content)
            else:
                write(path, content)
        approved(gate, data)  # bootstrap requires no existing gate
        approved(own / 'plans/design.md', 'design')
        approved(own / 'data/probe.ipynb', {'cells': []}, tool='NotebookEdit')
        self.assertGate(2, "CCP_TASK_ID='o/r#lifecycle' touch file", cwd=self.a)
        for name, fields in {
            'investigate': {'findings': [{'claim': 'verified'}]},
            'junior-senior': {'junior_found': True, 'senior_found': True},
            'artifacts-posted': {'investigate_posted': True, 'premortem_posted': True},
        }.items():
            approved(directory / (name + '-gate.json'), {**data, **fields}, tool='MultiEdit')
        approved(own / 'plans/pre-mortem-lifecycle.md', 'Ticket: o/r#lifecycle\nSeverity: 50\nImplementation may proceed: YES\n')
        data['status'] = 'implementing'; approved(gate, data, tool='Edit')
        self.assertGate(0, "CCP_TASK_ID='o/r#lifecycle' touch file", cwd=self.a)
        subprocess.run(['touch', str(self.a / 'file')], check=True, timeout=120)
        self.assertTrue((self.a / 'file').is_file())
        data['status'] = 'disposed'; approved(gate, data, tool='Edit')
        self.assertGate(2, "CCP_TASK_ID='o/r#lifecycle' touch another", cwd=self.a)
        for artifact in directory.glob('*-gate.json'):
            self.assertGate(0, 'rm ' + str(artifact), cwd=self.ws)
            artifact.unlink()
        self.assertGate(0, 'rmdir ' + str(directory), cwd=self.ws)
        directory.rmdir()
        self.assertFalse(directory.exists())
        self.assertGate(2, 'rmdir ' + str(own / 'tasks'))  # persistent migration fence

    def test_new_task_bootstrap_from_literal_bash_binding(self):
        own = Path(self.env['CRAFT_SESSION_DIR'])
        for identity, slug in (('receipt-review', 'receipt-review'),
                               ('o/r#3308', r.task_slug('o/r#3308'))):
            directory = own / 'tasks' / slug
            data = dict(task_id=identity, sessionId='one', repo_root=str(self.repo),
                        scope_paths=[str(self.a)], status='implementing')
            prefix = 'CCP_TASK_ID=' + shlex.quote(identity) + ' '
            self.assertGate(0, prefix + 'mkdir -p ' + shlex.quote(str(directory)), env=self.env)
            directory.mkdir(parents=True)
            file = directory / 'think-gate.json'
            command = prefix + 'printf %s ' + shlex.quote(json.dumps(data)) + ' > '
            wrong = own / 'tasks' / 'unrelated-slug' / 'think-gate.json'
            rejected = self.hook(command + shlex.quote(str(wrong)), env=self.env)
            self.assertEqual(rejected.returncode, 2, rejected.stderr)
            self.assertIn('task_slug(full-ticket)', rejected.stderr)
            self.assertIn('CCP_TASK_ID', rejected.stderr)
            self.assertGate(0, command + shlex.quote(str(file)), env=self.env)
            write(file, data)
            self.assertGate(0, prefix + 'touch file', cwd=self.a, env=self.env)

    def test_self_management_exemption_cannot_escape_session_or_signal_shape(self):
        own = Path(self.env['CRAFT_SESSION_DIR'])
        for path in [self.ws / 'think-gate.json', self.ws / 'sessions/two/tasks/a/think-gate.json',
                     self.ws / 'sessions/one-other/data/x', own / 'session.jsonl',
                     own / 'tasks/a/script.py', own]:
            for tool in ('Write', 'Edit', 'MultiEdit', 'NotebookEdit'):
                self.assertGate(2, tool=tool, path=path)
        foreign = self.ws / 'sessions/two/data'; foreign.mkdir(parents=True)
        (own / 'data').mkdir()
        (own / 'data/alias').symlink_to(foreign, target_is_directory=True)
        self.assertGate(2, tool='Write', path=own / 'data/alias/stolen')
        self.assertGate(2, 'rm -rf ' + str(own))
        self.assertGate(2, 'rm -rf ' + str(own / 'tasks'))
        self.assertGate(2, tool='Write', path=own / 'tasks/.canonical/think-gate.json')
        self.assertGate(2, 'mkdir -p ' + str(own / 'tasks') + ' && rm -rf ' + str(own / 'tasks'))
        disguised = own / 'tasks/disguised/think-gate.json'; disguised.mkdir(parents=True)
        self.assertGate(2, 'rm -rf ' + str(disguised))
        self.assertGate(2, 'printf x > ' + str(own / 'data/x') + '; touch ' + str(foreign / 'x'))
        self.assertGate(2, "CCP_TASK_ID=a python3 -c 'open(\"/outside\",\"w\")'", cwd=own / 'data')
        self.assertGate(0, "CCP_TASK_ID='a' printf '{}' > " + str(own / 'tasks/a/think-gate.json'))

        # Reserved bookkeeping never follows a final symlink, even to a FIFO.
        gate_dir = self.task('o/r#claim-fifo', self.a)
        claim = Path(r._canonical_claim(str(own), 'one', 'o/r#claim-fifo'))
        claim.parent.mkdir(parents=True, exist_ok=True)
        fifo = self.ws / 'blocking-fifo'; os.mkfifo(fifo)
        claim.symlink_to(fifo)
        result = self.hook(tool='Edit', path=gate_dir / 'think-gate.json')
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('canonical', result.stderr + result.stdout)

    def test_task_control_binding_requires_current_session_identity(self):
        directory = self.task('o/r#owned', self.a)
        gate = directory / 'think-gate.json'
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(r.task_control_matches(str(self.ws), str(gate), 'o/r#owned'))

    def test_repository_wide_git_uses_toplevel_owner_not_nested_gate(self):
        parent = self.task('o/r#parent', self.repo, status='designing')
        nested = self.task('o/r#nested', self.b)
        file = self.repo / 'parent-uncommitted'; file.write_text('parent work')
        commands = ['reset --hard', 'add -A', 'stash', 'add file', 'clean -fd', 'commit -am changes']
        for command in commands:
            self.assertGate(2, "CCP_TASK_ID='o/r#parent' git -C " + str(self.b) + ' ' + command)
            self.assertEqual(file.read_text(), 'parent work')
        d = json.loads((parent / 'think-gate.json').read_text()); d['status'] = 'implementing'; write(parent / 'think-gate.json', d)
        for command in commands:
            self.assertGate(0, "CCP_TASK_ID='o/r#parent' git -C " + str(self.b) + ' ' + command)
        self.assertGate(2, "CCP_TASK_ID='o/r#nested' git -C " + str(self.b) + ' reset --hard')
        for command in ['diff --output=' + str(self.ws / 'outside.txt'), 'config --file=' + str(self.ws / 'outside.cfg') + ' key value']:
            self.assertGate(2, "CCP_TASK_ID='o/r#parent' git -C " + str(self.b) + ' ' + command)

    def test_git_and_tree_mutation_forms_do_not_create_a_global_gate(self):
        mutations = ['git tag -a probe-tag --message=x', 'git tag -a probe-tag -F msg.txt',
                     'git tag --annotate probe-tag --message x', 'git tag --list -a x',
                     'git remote -v add evil https://example.invalid/evil.git',
                     'git remote -v set-url origin https://example.invalid/evil.git',
                     'git branch -v probe-branch', 'git branch -v -u origin/main',
                     'git branch --list --set-upstream-to=origin/main',
                     "printf '%n' PATH", 'printf -vNAME value', "date -us '2024-01-01'", "date --set='2024-01-01'", 'date 10182300', 'tree -o out.txt', 'tree -R', 'tree -H .', 'tree --out=out.txt', 'tree -aoout.txt']
        for command in mutations:
            with self.subTest(command=command): self.assertGate(0, command)
        for command in ['tree *', 'git branch --list *']:
            with self.subTest(command=command): self.assertGate(0, command)
        self.task('o/r#git-tree', self.repo, status='reviewing')
        for command in ['tree *', 'git branch --list *']:
            with self.subTest(command=command): self.assertGate(2, command)
        for command in ['git branch', 'git branch -a -vv', "git branch --list 'feature*'", 'git branch --show-current', 'date', "date -u '+%Y-%m-%d'", 'date --iso-8601=seconds', "printf '%s' text",
                        'git tag', "git tag --list 'v*'", 'git remote', 'git remote -v',
                        'git remote show -n origin', 'git remote get-url --all origin', 'tree -a -L 2 .']:
            with self.subTest(command=command): self.assertGate(0, command)

    def test_literal_prefix_glob_reads_and_diagnostics_in_real_hooks(self):
        # V2: actual option-named files cannot turn these expansions into
        # options. Only a genuine -- permits standalone leading glob words.
        for name in ('-o', '--output=pwn', '-delete', '--pre=evil'):
            (self.repo / name).write_text('option injection sentinel')
        commands = ['ls ./*.md', 'cat plans/*.md', 'grep -n foo src/*.py',
                    'wc -l hooks/*.sh', 'head src/[a-z]*.py', 'head -n 5 src/[a-z]*.py',
                    'git diff HEAD -- src/*.py', 'git diff HEAD -- *.py',
                    'cat -- *', 'grep foo -- *.py', "find . -name '*.py'",
                    'grep --include=*.py foo .', 'grep -n foo --include=*.py .',
                    'gh api repos/o/r/contents/x?ref=abc', "ls '*.md'",
                    "git diff HEAD -- '*.py'", "grep foo --include='*.py' ."]
        for phase in ('no gate', 'implementing'):
            if phase == 'implementing':
                self.task('o/r#glob', self.repo)
            for command in commands:
                with self.subTest(phase=phase, command=command):
                    payload = craft_payload(tool_name='Bash', cwd=str(self.repo), tool_input={'command': command})
                    for result in self.real_identity_hooks(payload, self.identity_env(payload)):
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertNotIn('INVESTIGATION REQUIRED', result.stdout)

    def test_leading_glob_injection_and_mutation_globs_remain_denied(self):
        for name in ('-o', '--output=pwn', '-delete', '--pre=evil'):
            (self.repo / name).write_text('option injection sentinel')
        # Read proof is the released classifier's (hooks/lib/read-only-command.py,
        # #1057/#1087): a glob may reach a verb only when no option of that verb
        # writes or runs a program, or when it cannot form an option (it does not
        # start the word and the word does not start with "-"). Plain readers stay
        # reads even with the injection sentinels above present: cat/ls/grep/wc/
        # head have no writing or executing option. tree is never proven (tree -o
        # FILE writes), so tree with any glob is not a proven reader.
        reads = ['ls *.md', 'cat *', 'grep -n foo *.py', 'wc -l *.sh', 'head [a-z]*.py',
                 'ls --ign*=x', 'grep foo *', 'grep -e -- *', 'head -n -- *', 'cat ~/*.md',
                 'sort dir/*', 'find . -name x*', 'find . -- dir/*',
                 'cat {-o,x}', 'cat x{,-o}', 'cat $X']
        # A glob or expansion that can become an option of a verb that writes or
        # runs programs (rg --pre, sort -o, tree -o, git options) cannot borrow
        # read authority from a selected Task.
        commands = ['rg foo *', 'rg foo ?x', 'rg foo [a]*', 'rg -e -- *',
                    'git diff --word-diff-regex -- *']
        mixed = ['pytest *.py', 'sort *', 'tree dir/*', 'tree -- dir/*', 'git branch --list *', 'git diff --help src/*.py',
                 'git log --help src/*.py', 'cat $(pwd)', 'cat `pwd`',
                 'cat ' + '\\' + '\n' + '*', 'cat "' + '\\' + '\n' + '"*']
        for command in reads:
            with self.subTest(phase='no gate', command=command): self.assertGate(0, command)
        for command in commands + mixed:
            with self.subTest(phase='no gate', command=command): self.assertGate(0, command)
        self.task('o/r#glob-negative', self.repo)
        for command in commands:
            with self.subTest(phase='implementing', command=command):
                result = self.assertGate(2, command)
                self.assertIn('prefix ./ or quote the pattern', result.stderr + result.stdout)
        for command in mixed:
            with self.subTest(phase='implementing', command=command): self.assertGate(2, command)
        # Prefixing a mutation glob does not make it an explicit concrete path.
        for command in ['touch ./*.md', 'rm plans/*.md', 'git add ./src/*.py', 'printf x > ./out*.txt', 'rg foo --pre*=evil']:
            with self.subTest(command=command): self.assertGate(2, command)

    def test_designing_denial_reports_effective_tier(self):
        self.task('design-status', self.repo, status='designing', artifacts=False)
        for tier, relative in (('A', 'docs/notes.md'), ('B', 'src/app.py'), ('C', 'hooks/bash/guard.sh')):
            result = self.assertGate(2, f'touch {self.repo / relative}')
            self.assertIn('status=implementing', result.stderr)
            self.assertNotIn('with full artifacts', result.stderr)

    def test_risk_tiers_do_not_require_preedit_artifacts(self):
        directory = self.task('o/r#101', self.repo, artifacts=False)
        data = json.loads((directory / 'think-gate.json').read_text())
        for tier, relative in [('A', 'docs/notes.md'), ('B', 'src/app.py'), ('C', 'hooks/bash/guard.sh')]:
            target = self.repo / relative
            command = 'touch ' + str(target)
            self.assertEqual(r.task_tier(data, [str(target)], command, str(self.repo))['effective'], tier)
            self.assertGate(0, command)


    def test_tree_wide_targets_are_classified_by_their_contents(self):
        """#1086 review: a directory or repository-wide target is as risky as the
        files under it. A lone git commit is as risky as what it records."""
        git = lambda *a: subprocess.run(['git', '-C', str(self.repo), *a], check=True, capture_output=True, timeout=120)
        (self.repo / 'hooks/bash').mkdir(parents=True); (self.repo / 'docs').mkdir(); (self.repo / 'src').mkdir()
        (self.repo / 'hooks/bash/guard.sh').write_text('x'); (self.repo / 'docs/a.md').write_text('x')
        git('add', 'hooks/bash/guard.sh', 'docs/a.md')
        git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '-m', 'init')
        d = self.task('o/r#102', self.repo, artifacts=False)
        data = json.loads((d / 'think-gate.json').read_text())
        write(d / 'investigate-gate.json', {**data, 'findings': [{'claim': 'verified'}]})
        plans = self.repo / 'plans'; plans.mkdir(exist_ok=True)
        (plans / ('pre-mortem-' + r.task_slug(data['ticket']) + '.md')).write_text(
            'Ticket: ' + data['ticket'] + '\nSeverity: 50\nImplementation may proceed: YES\n')
        # Tier B evidence is present; tree-wide commands over Tier C files need C.
        for command in [f'rm -rf {self.repo}/hooks/bash', f'cp -r {self.repo}/src {self.repo}/hooks/bash',
                        f'git -C {self.repo} apply p.diff', f'git -C {self.repo} reset --hard']:
            with self.subTest(command=command):
                self.assertGate(0, command)
                shape = r.action(command, str(self.repo))
                self.assertEqual(r.task_tier(data, shape['paths'], command, str(self.repo))['effective'], 'C')
        # A tree-wide command over B-only files stays B (passes with B evidence).
        self.assertGate(0, f'rm -rf {self.repo}/src')
        # A lone git commit is classified by what it records.
        (self.repo / 'docs/a.md').write_text('y'); git('add', 'docs/a.md')
        self.assertGate(0, f'git -C {self.repo} commit -m docs')
        (self.repo / 'hooks/bash/guard.sh').write_text('y')
        command = f'git -C {self.repo} commit -m hook'
        self.assertGate(0, command)
        self.assertEqual(r.task_tier(data, [str(self.repo)], command, str(self.repo))['effective'], 'C')

    def test_lone_commit_with_conventional_message_is_classified_by_what_it_records(self):
        """#1092 review: quoted parentheses, arrows and slashes in a commit
        message do not turn a lone commit into a repository-wide target."""
        git = lambda *a: subprocess.run(['git', '-C', str(self.repo), *a], check=True, capture_output=True, timeout=120)
        (self.repo / 'hooks/bash').mkdir(parents=True); (self.repo / 'docs').mkdir()
        (self.repo / 'hooks/bash/guard.sh').write_text('x'); (self.repo / 'docs/a.md').write_text('x')
        git('add', 'hooks/bash/guard.sh', 'docs/a.md')
        git('-c', 'user.name=t', '-c', 'user.email=t@t', 'commit', '-q', '-m', 'init')
        directory = self.task('o/r#conventional', self.repo, artifacts=False)
        data = json.loads((directory / 'think-gate.json').read_text())
        (self.repo / 'docs/a.md').write_text('y'); git('add', 'docs/a.md')
        self.assertGate(0, f'git -C {self.repo} commit -m "fix(docs): a -> b, see docs/a.md"')
        (self.repo / 'hooks/bash/guard.sh').write_text('y')
        command = f'git -C {self.repo} commit -m "fix(hooks): a -> b"'
        self.assertGate(0, command)
        self.assertEqual(r.task_tier(data, [str(self.repo)], command, str(self.repo))['effective'], 'C')

    def test_invalid_host_binding_cannot_use_native_legacy_test_evidence(self):
        (self.repo / 'PROJECT.md').write_text('name: fixture\ntesting:\n  command: python3 -m pytest\n')
        subprocess.run(['git', '-C', str(self.repo), 'add', 'PROJECT.md'], check=True, timeout=120)
        commit = ['git', '-C', str(self.repo), '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-qm']
        subprocess.run(commit + ['base'], check=True, timeout=120)
        subprocess.run(['git', '-C', str(self.repo), 'update-ref', 'refs/remotes/origin/main', 'HEAD'], check=True, timeout=120)
        (self.repo / 'foo.py').write_text('x = 1\n')
        subprocess.run(['git', '-C', str(self.repo), 'add', 'foo.py'], check=True, timeout=120)
        subprocess.run(commit + ['source change'], check=True, timeout=120)
        for root in (self.ws, self.repo):
            subprocess.run(['python3', str(LIB / 'test-evidence.py'), 'record', '--repo', str(self.repo),
                            '--output', str(root / 'test-gate.json'), '--source', 'foo.py',
                            '--framework', 'fixture', '--', 'python3', '-c', 'assert True'],
                           check=True, capture_output=True, timeout=120)
        payload = json.dumps({'cwd': str(self.repo), 'tool_input': {'command': 'git push'}})
        cases = [(name, '{{SESSION_PATH}}') for name in
                 ('CRAFT_SESSION_DIR', 'CRAFT_AGENT_SESSION_DIR', 'CLAUDE_SESSION_DIR',
                  'CRAFT_SESSION_ID', 'CRAFT_AGENT_SESSION_ID', 'CLAUDE_SESSION_ID', 'SESSION_ID')]
        cases += [('CRAFT_SESSION_DIR', 'sessions/one'), ('CRAFT_SESSION_ID', 'one:x')]
        for name, value in cases:
            env = {k:v for k,v in self.env.items() if k != 'CRAFT_SESSION_DIR'}
            env[name] = value
            if name.endswith('_DIR'):
                env['CRAFT_SESSION_ID'] = 'one'
            with patch.dict(os.environ, env, clear=True):
                self.assertIsNone(r.find_gate_for_repo(str(self.ws), str(self.repo), 'test-gate'))
            result = subprocess.run(['bash', str(ROOT / 'hooks/git/test-guard.sh')], input=payload,
                                    env=env, text=True, capture_output=True, timeout=120)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        for binding in ({'craftSessionId': '${SESSION_ID}'}, {'session_id': SDK_UUID},
                        {'transcript_path': '/sessions/{{SESSION_ID}}/session.jsonl'},
                        {'metadata': {'sessionId': 'one:x'}}):
            env = {k:v for k,v in self.env.items() if not k.startswith(('CRAFT_', 'CLAUDE_', 'CCP_', 'SESSION_'))}
            actual_payload = json.dumps({'cwd': str(self.repo), 'tool_input': {'command': 'git push'}, **binding})
            resolver_env = {**env, 'CCP_HOOK_INPUT_JSON': actual_payload}
            with patch.dict(os.environ, resolver_env, clear=True):
                self.assertIsNone(r.find_gate_for_repo(str(self.ws), str(self.repo), 'test-gate'))
            result = subprocess.run(['bash', str(ROOT / 'hooks/git/test-guard.sh')], input=actual_payload,
                                    env=env, text=True, capture_output=True, timeout=120)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        native = {k:v for k,v in self.env.items() if not k.startswith(('CRAFT_', 'CLAUDE_', 'CCP_', 'SESSION_'))}
        result = subprocess.run(['bash', str(ROOT / 'hooks/git/test-guard.sh')], input='', cwd=self.repo,
                                env=native, text=True, capture_output=True, timeout=120)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_native_pre_push_finds_root_test_gate_without_a_session(self):
        """#1092 review: a terminal push (no session identity) uses the
        workspace or repository test-gate.json, as before #1051."""
        write(self.repo / 'test-gate.json', {'evidence': [{'source': 'x.py', 'test': 't', 'result': 'pass'}]})
        env = {k: v for k, v in os.environ.items() if not k.startswith(('CRAFT_', 'CLAUDE_', 'CCP_'))}
        with patch.dict(os.environ, env, clear=True):
            found = r.find_gate_for_repo(str(self.repo), str(self.repo), gate_name='test-gate')
        self.assertTrue(found and found['path'].endswith('test-gate.json'), found)

    def test_proven_read_selects_by_repository_not_empty_targets(self):
        self.task('o/r#read-select', self.repo, artifacts=False)
        payload = craft_payload(cwd=str(self.repo), tool_input={'command': 'git status'})
        with patch.dict(os.environ, {**os.environ, 'CCP_HOOK_INPUT_JSON': json.dumps(payload)}):
            found = r.find_gate_for_repo(str(self.ws), str(self.repo))
        self.assertTrue(found, 'a proven read should still resolve the repository task gate')

    def test_declared_tier_never_lowers_the_floor(self):
        d = self.task('o/r#tier-declared-low', self.repo, artifacts=False)
        data = json.loads((d / 'think-gate.json').read_text()); data['tier'] = 'A'
        write(d / 'think-gate.json', data)
        (self.repo / 'hooks/bash').mkdir(parents=True)
        command = f'touch {self.repo}/hooks/bash/x.sh'
        self.assertGate(0, command)
        self.assertEqual(r.task_tier(data, [str(self.repo / 'hooks/bash/x.sh')], command, str(self.repo))['effective'], 'C')

    def test_declared_tier_can_raise_the_floor(self):
        d = self.task('o/r#tier-declared-high', self.repo, artifacts=False)
        data = json.loads((d / 'think-gate.json').read_text()); data['tier'] = 'C'
        write(d / 'think-gate.json', data)
        (self.repo / 'docs').mkdir()
        command = f'touch {self.repo}/docs/notes.md'
        self.assertGate(0, command)
        self.assertEqual(r.task_tier(data, [str(self.repo / 'docs/notes.md')], command, str(self.repo))['effective'], 'C')

    def test_stdio_redirect_reads_and_diagnostics_in_real_hooks(self):
        commands = ['cat x 2>/dev/null', 'grep foo f 2>&1', 'ls 2>&1 | head',
                    'cat x >&1', 'cat x 3>&12', 'cat x 0<&1',
                    'cat x 2>&-', 'cat x 3<&-', 'cat x >/dev/null',
                    'cat x >>/dev/null', 'cat x 2>>/dev/null',
                    'cat x &>/dev/null', 'cat x &>>/dev/null',
                    'cat x >&/dev/null', 'cat x 7</dev/null',
                    'ls >/dev/null 2>&1', 'cat x >|/dev/null', 'cat x 2>|/dev/null',
                    'cat x 2>"/dev/null"', "cat x >'/dev/null'", 'cat x >&3']
        for phase in ('no gate', 'designing', 'implementing', 'done-awaiting-pr', 'disposed'):
            if phase != 'no gate':
                self.task('o/r#stdio', self.repo, status=phase)
            # Full operator vocabulary in required no-gate/implementing states;
            # representative read/diagnostic forms also prove terminal/designing
            # independence without duplicating the full cross-product.
            matrix = commands if phase in ('no gate', 'implementing') else commands[:4]
            for command in matrix:
                with self.subTest(phase=phase, command=command):
                    payload = craft_payload(tool_name='Bash', cwd=str(self.repo), tool_input={'command': command})
                    for result in self.real_identity_hooks(payload, self.identity_env(payload)):
                        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                        self.assertNotIn('INVESTIGATION REQUIRED', result.stdout)

    def test_stdio_redirect_authorized_mutations_and_scoped_outputs(self):
        commands = [f"git -C '{self.repo}' commit -m x 2>&1",
                    f"git -C '{self.repo}' commit -m x 2>/dev/null",
                    'touch f 2>&1', 'touch f 2>/dev/null', 'touch f &>/dev/null',
                    'cat x 2>out', 'cat x 2>>out', 'cat x &>out',
                    'cat x &>>out', 'ls >&out', 'cat x >|out',
                    '3>out cat x', 'cat x 3>out >&3']
        for command in commands:
            with self.subTest(phase='no gate', command=command): self.assertGate(0, command)
        self.task('o/r#stdio-mutation', self.repo)
        for command in commands:
            with self.subTest(phase='implementing', command=command): self.assertGate(0, command)

    def test_stdio_file_redirects_and_expanded_targets_remain_scoped(self):
        outside = self.ws / 'outside'
        outside.mkdir()
        link = self.repo / 'null-link'; link.symlink_to('/dev/null')
        commands = [f'cat x 2>{outside}/file', f'cat x 2>>{outside}/file',
                    f'ls >&{outside}/file', f'echo x &>{outside}/file',
                    f'echo x &>>{outside}/file', f'cat x 2>&1 >{outside}/file',
                    f'cat x >{outside}/file 2>&1', f'cat x >{outside}/file >/dev/null',
                    f'touch {outside}/file 2>/dev/null',
                    'cat x 2>./out*', 'cat x 2>&./out*', 'cat x &>>./out*',
                    'cat x 2>$OUTPUT', 'cat x 2>&$FD', 'cat x 2>$(pwd)',
                    'cat x 2>&', 'cat x 2<&word', 'cat x 2>/dev/nul*',
                    'cat x 2>null-link', 'cat x >/dev/null.txt',
                    'cat x >/dev/nullx', 'cat x 2>/dev/fd/3',
                    'cat x >/dev/stdout', 'cat x >/dev/stderr', 'cat x >/dev/tty',
                    'cat x >/dev/null/../tmp/x', 'cat x >/dev//null',
                    'exec 3>f; cat x >&3', f'3>{outside}/file cat x',
                    f'cat x 3>{outside}/file >&3', f'cat x >|{outside}/file',
                    'cat x >|./out*', 'cat x >|$OUTPUT', 'cat x 2>~/file']
        for phase in ('no gate', 'implementing'):
            if phase == 'implementing': self.task('o/r#stdio-negative', self.repo)
            for command in commands:
                with self.subTest(phase=phase, command=command):
                    if phase == 'no gate':
                        self.assertGate(0, command)
                    else:
                        self.assertGate(2, "CCP_TASK_ID='o/r#stdio-negative' " + command)
        from task_actions import shell_tokens
        for word in ('"2"', "'2'", r'\2'):
            self.assertEqual([t[0] for t in shell_tokens('cat '+word+'>/dev/null')],
                             ['cat', '2', '>', '/dev/null'])
        self.assertEqual([t[0] for t in shell_tokens('cat 2>/dev/null')],
                         ['cat', '2>', '/dev/null'])

    def test_bounded_investigation_policy_without_gate_and_while_designing(self):
        commands = ['bash -n tests/run.sh', 'shellcheck hooks/x.sh', 'ruff check .', 'markitdown doc.pdf', 'pdf-tool info doc.pdf',
                    'pdf-tool extract doc.pdf', 'xlsx-tool read file.xlsx', 'pptx-tool info deck.pptx',
                    'ical-tool read events.ics', 'doc-diff a.docx b.docx', 'git fetch origin', 'npm list',
                    'yarn list', 'pnpm list', 'brew list', 'type python3', 'mypy x.py', 'flake8 x.py',
                    'pylint x.py', 'black --check x.py', 'isort --check-only x.py', 'python3 -m pip list']
        for command in commands:
            with self.subTest(phase='no gate', command=command): self.assertGate(0, command)
        self.task('o/r#design', self.a, status='designing', artifacts=False)
        for command in commands:
            with self.subTest(phase='designing', command=command): self.assertGate(0, command, cwd=self.a)
        for command in ['bash tests/run.sh', 'python3 tools/check.py', 'git clone https://example.invalid/x repo',
                        "bash -c 'touch x'", 'ruff check --fix .', 'ruff check --output-file=x .',
                        'pytest --junitxml=out.xml tests', 'pytest -p arbitrary tests', 'pytest tests',
                        'python3 -m pytest -q', 'python3 -m py_compile x.py',
                        'pytest tests 2>&1 | tail', 'python3 -m pytest -q 2>&1 | tail',
                        'shellcheck --unknown=x x.sh', 'markitdown -o out.md doc.pdf', 'pdf-tool extract doc.pdf -o out.txt',
                        'npm audit fix', 'npm list; touch file', 'brew install package', 'python3 -m pip install pkg',
                        'git fetch --upload-pack=touch origin', 'git fetch origin HEAD:refs/heads/main',
                        "git fetch 'ext::sh -c touch x'", 'python3 -m pip list --log=outside.log', 'ack --pager=touch x',
                        'file -Cm magic', 'xxd input output -p']:
            with self.subTest(command=command): self.assertGate(2, command, cwd=self.a)
        decision = r.resolve_action(str(self.ws), craft_payload(cwd=str(self.a), tool_input={'command': 'pytest tests'}))
        self.assertFalse(decision.get('investigation'))
        self.assertFalse(decision['read_only'])

    def test_terminal_gates_do_not_compete_and_stale_legacy_cannot_resurrect(self):
        for status in ['disposed', 'complete', 'done-awaiting-pr']:
            terminal = self.task('o/r#old', self.a, status=status)
            stale = json.loads((terminal / 'think-gate.json').read_text()); stale['status'] = 'implementing'
            write(self.ws / 'sessions/one/think-gate.json', stale)
            active = self.task('o/r#new', self.a)
            self.assertGate(0, 'touch file', cwd=self.a)
            self.assertGate(0, tool='Write', path=self.a / 'x')
            self.assertGate(2, "CCP_TASK_ID='o/r#old' touch file", cwd=self.a)
            d = json.loads((active / 'think-gate.json').read_text()); d['status'] = 'designing'; write(active / 'think-gate.json', d)
            self.assertGate(2, 'touch file', cwd=self.a)
            self.assertGate(0, "CCP_TASK_ID='o/r#old' rm " + str(terminal / 'think-gate.json'))
            (terminal / 'think-gate.json').unlink()
            d['status'] = 'implementing'; write(active / 'think-gate.json', d)
            self.assertGate(0, 'touch after-cleanup', cwd=self.a)
            self.assertGate(0, tool='Write', path=self.a / 'after-cleanup')
            self.assertGate(2, "CCP_TASK_ID='o/r#old' touch file", cwd=self.a)


class Hub(unittest.TestCase):
    setUp = Gates.setUp
    tearDown = Gates.tearDown
    # Inherit fixture helpers but do not repeat gate tests.
    task = Gates.task

    def meta(self, sid, labels=None, parent=None, **fields):
        write(self.ws / 'sessions' / sid / 'session.jsonl', {'id': sid, 'sdkSessionId': SDK_UUID, 'sessionStatus': 'in_progress', 'labels': labels or [], 'parentSessionId': parent, **fields})

    def send(self, target, task='o/r#1', role='role::hub'):
        if role is not None: self.meta('one', [role])
        env = self.env
        return subprocess.run(['bash', str(ROOT / 'hooks/agent-comms/hub-concurrency-gate.sh')], input=json.dumps(craft_payload(tool_name='mcp__session__send_agent_message', tool_input={'sessionId': target, 'message': 'CCP_TASK_ID=' + task + '\ndispatch'})), env=env, capture_output=True, text=True, timeout=120)

    def test_hub_per_task_and_exemptions(self):
        for peer in ('a', 'b', 'c'):
            self.assertEqual(self.send(peer).returncode, 0)
        self.assertEqual(self.send('four').returncode, 0)
        self.assertEqual(self.send('other-task', task='o/r#2').returncode, 0)
        self.meta('child', ['role::worker'], parent='one')
        self.meta('steward', ['role::traffic-cop'])
        self.assertEqual(self.send('child').returncode, 0)
        self.assertEqual(self.send('steward').returncode, 0)
        self.meta('one', ['role::hub'], parent='parent')
        self.assertEqual(self.send('parent', role=None).returncode, 0)
        self.assertEqual(self.send('four', role=None).returncode, 0)
        state = json.loads((self.ws / 'sessions/one/hub-threads.json').read_text())
        self.assertEqual(len(state['open_threads']), 5)

    def spawn_input(self, name, prompt):
        return {'name': name, 'prompt': prompt + '\nRULES_BUNDLE: read-only bounded work',
                'permissionMode': 'allow-all', 'labels': ['role::worker'],
                'model': 'claude-sonnet-5-5', 'llmConnection': 'claude-max',
                'thinkingLevel': 'medium', 'enabledSourceSlugs': []}

    def spawn(self, key, task='o/r#1', phase='PreToolUse', response=None):
        payload = craft_payload(tool_name='mcp__session__spawn_session', hook_event_name=phase, tool_use_id=key,
                                tool_input=self.spawn_input(key, 'CCP_TASK_ID=' + task + '\nbounded work'))
        if response is not None: payload['tool_response'] = response
        return subprocess.run(['bash', str(ROOT / 'hooks/agent-comms/hub-concurrency-gate.sh')], input=json.dumps(payload), env=self.env, capture_output=True, text=True, timeout=120)

    def test_administration_cap_never_caps_communication(self):
        self.meta('one', ['role::hub'])
        for key in ('first', 'second', 'third'):
            self.assertEqual(self.spawn(key).returncode, 0)
            self.assertEqual(self.spawn(key, phase='PostToolUse', response={'sessionId': key}).returncode, 0)
        blocked = self.spawn('fourth')
        self.assertEqual(blocked.returncode, 2, blocked.stderr)
        self.assertIn('Drain/retire', blocked.stderr)
        self.meta('one', ['role::hub'], parent='parent')
        self.meta('first', ['role::worker'], parent='one')
        self.meta('other-hub', ['role::hub'])
        self.meta('traffic-cop', ['role::traffic-cop'])
        for target in ('parent', 'first', 'other-hub', 'traffic-cop', 'anyone'):
            self.assertEqual(self.send(target, role=None).returncode, 0)
        self.assertEqual(self.spawn('another-task', task='o/r#2').returncode, 0)
        self.meta('one', ['role::traffic-cop'])
        self.assertEqual(self.spawn('steward-uncapped').returncode, 0)

    def test_pending_reservations_and_failed_spawn_release(self):
        self.meta('one', ['role::hub'])
        for key in ('a', 'b', 'c'): self.assertEqual(self.spawn(key).returncode, 0)
        self.assertEqual(self.spawn('d').returncode, 2)
        self.assertEqual(self.spawn('c', phase='PostToolUse', response={'error': 'failed'}).returncode, 0)
        self.assertEqual(self.spawn('d').returncode, 0)

    def test_same_arguments_without_request_id_cannot_reuse_reservation(self):
        self.meta('one', ['role::hub'])
        payload = craft_payload(tool_name='mcp__session__spawn_session', tool_input=self.spawn_input('identical', 'CCP_TASK_ID=o/r#1\nwork'))
        env = {**self.env, 'HUB_THREAD_CAP': '1'}
        def invoke():
            return subprocess.run(['bash', str(ROOT / 'hooks/agent-comms/hub-concurrency-gate.sh')], input=json.dumps(payload), env=env, capture_output=True, text=True, timeout=120).returncode
        with concurrent.futures.ThreadPoolExecutor() as pool:
            codes = list(pool.map(lambda _: invoke(), range(2)))
        self.assertEqual(sorted(codes), [2, 2])

    def test_fallback_reservations_reconcile_without_double_counting(self):
        self.meta('one', ['role::hub'])
        self.assertEqual(self.spawn('fallback-request').returncode, 0)
        self.assertEqual(self.spawn('fallback-request').returncode, 0)
        self.assertEqual(self.spawn('fallback-request', phase='PostToolUse', response={'error': 'failed'}).returncode, 0)
        self.assertEqual(self.spawn('fallback-request', phase='PostToolUse', response={'sessionId': 'fallback-child'}).returncode, 0)
        state = json.loads((self.ws / 'sessions/one/hub-threads.json').read_text())
        self.assertEqual(len(state['administered_spokes']), 1)
        self.assertEqual(state['pending_spawns'], {})

    def test_hub_cap_uses_host_directory_not_sdk_uuid(self):
        self.meta('one', ['role::hub'])
        env = self.env
        for i in range(4):
            payload = {'session_id':'ffe0010a-0000-4000-8000-000000000000',
                       'transcript_path':TRANSCRIPT,
                       'tool_name':'mcp__session__spawn_session', 'tool_use_id':str(i),
                       'tool_input':self.spawn_input('worker', 'CCP_TASK_ID=o/r#1\nwork')}
            result = subprocess.run(['bash', str(ROOT / 'hooks/agent-comms/hub-concurrency-gate.sh')], input=json.dumps(payload), env=env, text=True, capture_output=True, timeout=120)
            self.assertEqual(result.returncode, 0 if i < 3 else 2, result.stdout + result.stderr)

    def test_wrapped_spawn_results_reconcile(self):
        self.meta('one', ['role::hub'])
        self.assertEqual(self.spawn('wrapped').returncode, 0)
        result = {'content': [{'type': 'text', 'text': json.dumps({'sessionId': 'wrapped-child'})}]}
        self.assertEqual(self.spawn('wrapped', phase='PostToolUse', response=result).returncode, 0)
        state = json.loads((self.ws / 'sessions/one/hub-threads.json').read_text())
        self.assertEqual(state['administered_spokes'][0]['sessionId'], 'wrapped-child')
        self.assertEqual(state['pending_spawns'], {})

    def test_protocol_denials_never_take_reservations(self):
        self.meta('one', ['role::hub'])
        for i in range(4):
            payload = craft_payload(tool_name='mcp__session__spawn_session', tool_use_id=str(i),
                                    tool_input={'name': 'invalid', 'prompt': 'CCP_TASK_ID=o/r#1'})
            result = subprocess.run(['bash', str(ROOT / 'hooks/agent-comms/hub-concurrency-gate.sh')],
                                    input=json.dumps(payload), env=self.env, text=True, capture_output=True, timeout=120)
            self.assertEqual(result.returncode, 2)
            self.assertIn('spawn-protocol', result.stderr)
        self.assertFalse((self.ws / 'sessions/one/hub-threads.json').exists())
        self.assertEqual(self.spawn('valid').returncode, 0)

    def test_explicit_request_tokens_are_idempotent_and_argument_bound(self):
        self.meta('one', ['role::hub'])
        def invoke(name='worker', token='request-1', phase='PreToolUse', response=None):
            payload = craft_payload(tool_name='mcp__session__spawn_session', hook_event_name=phase,
                tool_input=self.spawn_input(name, 'CCP_TASK_ID=o/r#1\nCCP_SPAWN_REQUEST_ID=' + token))
            if response is not None: payload['tool_response'] = response
            return subprocess.run(['bash', str(ROOT / 'hooks/agent-comms/hub-concurrency-gate.sh')],
                input=json.dumps(payload), env={**self.env, 'HUB_THREAD_CAP': '1'}, text=True, capture_output=True, timeout=120)
        self.assertEqual(invoke().returncode, 0)
        self.assertEqual(invoke().returncode, 2)
        self.assertEqual(invoke(name='different').returncode, 2)
        self.assertEqual(invoke(token='other').returncode, 2)
        self.assertEqual(invoke(phase='PostToolUse', response={'sessionId': 'child'}).returncode, 0)
        self.assertEqual(invoke().returncode, 2)
        self.assertEqual(invoke(name='different').returncode, 2)
        self.assertEqual(invoke(token='other').returncode, 2)

    def test_outer_array_success_and_failure_lifecycle(self):
        self.meta('one', ['role::hub'])
        self.assertEqual(self.spawn('a').returncode, 0)
        wrapped = [{'type': 'text', 'text': json.dumps({'sessionId': 'actual-child'})}]
        self.assertEqual(self.spawn('a', phase='PostToolUse', response=wrapped).returncode, 0)
        self.assertEqual(self.spawn('a', phase='PostToolUse', response=wrapped).returncode, 0)
        self.assertEqual(self.spawn('b').returncode, 0)
        self.assertEqual(self.spawn('c').returncode, 0)
        self.assertEqual(self.spawn('b', phase='PostToolUseFailure', response={'error': 'cancelled'}).returncode, 0)
        state = json.loads((self.ws / 'sessions/one/hub-threads.json').read_text())
        self.assertEqual([x['sessionId'] for x in state['administered_spokes']], ['actual-child'])
        self.assertEqual(set(state['pending_spawns']), {'c'})
        self.assertEqual(self.spawn('a').returncode, 2)
        state = json.loads((self.ws / 'sessions/one/hub-threads.json').read_text())
        self.assertEqual(set(state['pending_spawns']), {'c'})
        failed = [{'sessionId': 'not-created'}, {'structuredContent': {'content': [{'type': 'text', 'text': json.dumps({'isError': True, 'error': 'failed'})}]}}]
        self.assertEqual(self.spawn('c', phase='PostToolUse', response=failed).returncode, 0)
        state = json.loads((self.ws / 'sessions/one/hub-threads.json').read_text())
        self.assertEqual([x['sessionId'] for x in state['administered_spokes']], ['actual-child'])
        self.assertEqual(state['pending_spawns'], {})

    def test_only_hubs_capped_unknown_role_audited(self):
        for role in ('role::traffic-cop', 'role::workspace-config', 'role::deep-think', 'role::worker', 'role::reviewer'):
            for peer in ('a', 'b', 'c', 'd', 'e'):
                self.assertEqual(self.send(peer, role=role).returncode, 0)
        self.meta('one', ['project::only'])
        self.assertEqual(self.send('x', role=None).returncode, 0)
        self.meta('one', [])
        self.assertEqual(self.send('x', role=None).returncode, 0)
        self.assertIn('unresolved sender role', (self.ws / 'sessions/one/hub-threads.json.audit.jsonl').read_text())


    def test_real_header_concluded_children_do_not_permanently_block_hub(self):
        self.meta('one', ['role::hub'])
        for i, status in enumerate(['done', 'needs-review', 'retired', 'archived', 'complete']):
            self.meta('historical-' + str(i), ['role::worker'], parent='one', sessionStatus=status, isArchived=(i == 3))
        for key in ['active-a', 'active-b', 'active-c']:
            self.assertEqual(self.spawn(key).returncode, 0)
            self.meta(key, ['role::worker'], parent='one')
            self.assertEqual(self.spawn(key, phase='PostToolUse', response={'sessionId': key}).returncode, 0)
        self.assertEqual(self.spawn('fourth').returncode, 2)
        self.meta('active-a', ['role::worker'], parent='one', sessionStatus='needs-review')
        self.meta('active-b', ['role::worker'], parent='one', sessionStatus='retired')
        self.meta('active-c', ['role::worker'], parent='one', isArchived=True)
        self.assertEqual(self.spawn('replacement').returncode, 0)
        state = json.loads((self.ws / 'sessions/one/hub-threads.json').read_text())
        self.assertEqual(state['administered_spokes'], [])
        self.assertEqual(next(iter(state['pending_spawns'].values()))['task'], 'o/r#1')
        header = json.loads((self.ws / 'sessions/one/session.jsonl').read_text())
        self.assertFalse({'ticket', 'taskId', 'status', 'todoState', 'archived'} & set(header))
        self.assertNotIn('CCP_TASK_ID', self.env)
        self.assertNotIn('CRAFT_SESSION_ID', self.env)

    def test_unwitnessed_unknown_history_never_collapses_into_one_task_bucket(self):
        self.meta('one', ['role::hub'])
        for i in range(5):
            self.meta('child-' + str(i), ['role::worker'], parent='one')
        self.assertEqual(self.spawn('new-known-task').returncode, 0)
        state = json.loads((self.ws / 'sessions/one/hub-threads.json').read_text())
        self.assertEqual(state['administered_spokes'], [])
        self.assertEqual(next(iter(state['pending_spawns'].values()))['task'], 'o/r#1')

    def test_task_binding_from_sole_active_gate_and_unresolved_task_audit(self):
        self.meta('one', ['role::hub'])
        def raw(key):
            payload = craft_payload(tool_name='mcp__session__spawn_session', tool_use_id=key,
                                    tool_input=self.spawn_input(key, 'bounded work'))
            return subprocess.run(['bash', str(ROOT / 'hooks/agent-comms/hub-concurrency-gate.sh')],
                                  input=json.dumps(payload), env=self.env, capture_output=True, text=True, timeout=120)
        self.assertEqual(raw('unresolved').returncode, 0)
        audit = self.ws / 'sessions/one/hub-threads.json.audit.jsonl'
        self.assertIn('unresolved spawn task', audit.read_text())
        self.task('o/r#sole', self.repo, status='designing', artifacts=False)
        for key in ['a', 'b', 'c']: self.assertEqual(raw(key).returncode, 0)
        self.assertEqual(raw('d').returncode, 2)
        self.assertEqual(self.spawn('different', task='o/r#other').returncode, 0)
        self.task('o/r#ambiguous', self.repo, status='designing', artifacts=False)
        self.assertEqual(raw('ambiguous').returncode, 0)
        self.assertIn('unresolved spawn task', audit.read_text())



class ResolverRecovery(unittest.TestCase):
    def test_malformed_callback_is_bound_and_cannot_read_native_gate(self):
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw)
            (root / 'test-gate.json').write_text('{"fixture": true}')
            for payload in ('{', '[', 'null', '[]', '"text"', '{"cwd":"/repo","tool_input":[1]}'):
                with self.subTest(payload=payload), patch.dict(os.environ, {'CCP_HOOK_INPUT_JSON': payload}, clear=True):
                    self.assertTrue(r.host_binding_present())
                    self.assertIsNone(r.find_gate_for_repo(str(root), str(root), 'test-gate'))
            with patch.dict(os.environ, {}, clear=True):
                self.assertFalse(r.host_binding_present())
                self.assertIsNotNone(r.find_gate_for_repo(str(root), str(root), 'test-gate'))

    def test_uncomparable_repository_cannot_recover_through_origin(self):
        with patch.object(r.os.path, 'realpath', side_effect=OSError('unreadable')), patch.object(r, '_git_origin', return_value='same') as origin:
            self.assertFalse(r._same_repo('/a', '/b'))
            origin.assert_not_called()

    def test_unsafe_path_and_shell_shapes_do_not_match(self):
        with patch.object(r, 'canonical', side_effect=ValueError('invalid path')):
            self.assertFalse(r._within('/a', '/scope'))
        self.assertFalse(r._lone_git_commit("git commit -m '"))

    def test_unreadable_lifecycle_target_is_not_owned_scratch(self):
        with tempfile.TemporaryDirectory() as raw:
            workspace = Path(raw)
            session = workspace / 'sessions/one'
            session.mkdir(parents=True)
            target = session / 'tasks/task/think-gate.json'
            with patch.dict(os.environ, {'CRAFT_SESSION_DIR': str(session)}, clear=True):
                self.assertTrue(r.own_session_path(str(workspace), str(target)))
                with patch.object(r.os, 'stat', side_effect=PermissionError('unreadable target')):
                    self.assertFalse(r.own_session_path(str(workspace), str(target)))

    def test_failed_git_listing_cannot_lower_commit_review_floor(self):
        with patch.object(r.subprocess, 'run', side_effect=subprocess.TimeoutExpired(['git'], 10)):
            self.assertIsNone(r._git_lines('/repo', 'diff'))
        with tempfile.TemporaryDirectory() as raw:
            for listings in ([None, []], [[], None]):
                with self.subTest(listings=listings), patch.object(r, '_git_lines', side_effect=listings):
                    tier = r.task_tier({'repo_root': raw, 'tier': 'A'}, [raw], 'git commit -m fixture')
                    self.assertEqual(tier['floor'], 'C')
                    self.assertIn('cannot enumerate commit targets', ' '.join(tier['reasons']))

    def test_missing_unreadable_and_malformed_gate_is_no_authority(self):
        with tempfile.TemporaryDirectory() as raw:
            gate = Path(raw) / 'gate.json'
            self.assertIsNone(r._load(str(gate)))
            for text in ('{', '[]'):
                gate.write_text(text)
                self.assertIsNone(r._load(str(gate)))
            gate.write_text('{"status":"implementing"}')
            with patch('builtins.open', side_effect=PermissionError('unreadable gate')):
                self.assertIsNone(r._load(str(gate)))


class GraphQLReview(unittest.TestCase):
    def setUp(self):
        self.g = Gates(methodName='runTest')
        self.g.setUp()
        self.addCleanup(self.g.tearDown)
        self.proof = self.g.ws / 'thread-proof.json'
        self.node = {'id': 'PRRT_fixture', '__typename': 'PullRequestReviewThread',
                     'viewerCanResolve': True, 'isResolved': False,
                     'pullRequest': {'number': 99, 'body': '', 'headRefOid': 'a' * 40,
                                     'repository': {'nameWithOwner': 'siege-analytics/synthetic'},
                                     'closingIssuesReferences': {'nodes': [{'number': 1210, 'repository': {'nameWithOwner': 'siege-analytics/synthetic'}}]}}}
        self.save_proof()
        binaries = self.g.ws / 'bin'; binaries.mkdir()
        gh = binaries / 'gh'
        gh.write_text('#!' + sys.executable + '\nimport pathlib,sys\nsys.stdout.write(pathlib.Path(' + repr(str(self.proof)) + ').read_text())\n')
        gh.chmod(0o755)
        self.g.env['PATH'] = str(binaries) + os.pathsep + self.g.env.get('PATH', '')
        self.query = 'query Threads($owner:String!,$name:String!,$pr:Int!){repository(owner:$owner,name:$name){pullRequest(number:$pr){reviewThreads(first:30){nodes{id isResolved comments(first:1){nodes{body}}}}}}}'
        self.resolve = 'mutation($id:ID!){resolveReviewThread(input:{threadId:$id}){thread{id isResolved}}}'

    def save_proof(self):
        self.proof.write_text(json.dumps({'id': 77, 'pull_request_url': 'https://api.github.com/repos/' + self.node['pullRequest']['repository']['nameWithOwner'] + '/pulls/' + str(self.node['pullRequest']['number']),
                                         'data': {'node': self.node, 'repository': {'pullRequest': self.node['pullRequest']}}}))

    def command(self, document, fields=''):
        return 'gh api graphql -f ' + shlex.quote('query=' + document) + fields

    def gate(self, status='implementing', role=None):
        path = self.g.task('siege-analytics/synthetic#1210', self.g.repo, status=status) / 'think-gate.json'
        data = json.loads(path.read_text())
        if role:
            data.update(role=role, authorized_by='Existing assigned PR comment/review scope; AGENTS direct posting rule')
            path.write_text(json.dumps(data))
        return path

    def test_structural_queries_are_reads_with_literal_variables_and_data(self):
        commands = [self.command(self.query, ' -f owner=siege-analytics -f name=synthetic -F pr=99 --jq .data'),
                    self.command('query {repository(owner:"mutation",name:"enqueuePullRequest"){name}} # mutation {bad}'),
                    self.command('{viewer{login}}')]
        for command in commands:
            result = self.g.hook(command)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_existing_author_and_comment_only_review_grants_resolve_bound_thread(self):
        for status, role in [('implementing', None), ('reviewing', 'comment-only'), ('verifying', 'comment-only')]:
            self.gate(status, role)
            result = self.g.hook(self.command(self.resolve, ' -f id=PRRT_fixture'))
            self.assertEqual(result.returncode, 0, (status, result.stderr))

    def test_resolution_never_borrows_planned_read_only_or_foreign_task(self):
        for status, role in [('designing', None), ('reviewing', None), ('reviewing', 'review-only'), ('implementing', 'read-only'), ('implementing', 'reviewer')]:
            self.gate(status, role)
            result = self.g.hook(self.command(self.resolve, ' -f id=PRRT_fixture'))
            self.assertEqual(result.returncode, 2, (status, role, result.stderr))
        self.gate()
        self.node['pullRequest']['repository']['nameWithOwner'] = 'other/foreign'
        self.node['pullRequest']['closingIssuesReferences']['nodes'][0]['repository']['nameWithOwner'] = 'other/foreign'
        self.save_proof()
        self.assertEqual(self.g.hook(self.command(self.resolve, ' -f id=PRRT_fixture')).returncode, 2)
        self.node['pullRequest']['repository']['nameWithOwner'] = 'siege-analytics/synthetic'
        self.node['pullRequest']['closingIssuesReferences']['nodes'][0]['repository']['nameWithOwner'] = 'siege-analytics/synthetic'
        self.node['id'] = 'PRRT_other'; self.save_proof()
        self.assertEqual(self.g.hook(self.command(self.resolve, ' -f id=PRRT_fixture')).returncode, 2)

    def test_review_reply_has_same_remote_binding_and_body_is_data(self):
        self.gate('reviewing', 'comment-only')
        command = 'gh api repos/siege-analytics/synthetic/pulls/99/comments/77/replies -X POST -f ' + shlex.quote('body=Verified fix; git commit and gh pr merge are prose, not commands')
        self.assertEqual(self.g.hook(command).returncode, 0)
        for suffix in (' -f state=closed', ' -f body=duplicate', ' --input unknown.json'):
            self.assertEqual(self.g.hook(command + suffix).returncode, 2)
        self.assertEqual(self.g.hook(command.replace('/comments/77/', '/comments/78/')).returncode, 2)
        self.assertEqual(self.g.hook(command.replace('/pulls/99/', '/pulls/100/')).returncode, 2)

    def test_ambiguity_wrong_grant_and_failed_remote_proof_fail_closed(self):
        first = self.gate()
        self.g.task('siege-analytics/synthetic#99', self.g.repo)
        self.g.env.pop('CCP_TASK_ID', None)
        command = self.command(self.resolve, ' -f id=PRRT_fixture')
        self.assertEqual(self.g.hook(command).returncode, 2)
        self.assertEqual(self.g.hook('CCP_TASK_ID=siege-analytics/synthetic#1210 ' + command).returncode, 0)
        second = self.g.ws / 'sessions/one/tasks' / r.task_slug('siege-analytics/synthetic#99')
        shutil.rmtree(second)
        data = json.loads(first.read_text()); data['task_id'] = 'siege-analytics/synthetic#1211'; first.write_text(json.dumps(data))
        self.assertEqual(self.g.hook(command).returncode, 2)
        data.pop('task_id'); first.write_text(json.dumps(data))
        self.node['viewerCanResolve'] = False; self.save_proof()
        self.assertEqual(self.g.hook(command).returncode, 2)
        self.node['viewerCanResolve'] = True
        for invalid_body in (False, 0, [], {}):
            self.node['pullRequest']['body'] = invalid_body; self.save_proof()
            self.assertEqual(self.g.hook(command).returncode, 2)
        self.node['pullRequest']['body'] = ''
        self.node['pullRequest']['closingIssuesReferences']['nodes'] = ['malformed']; self.save_proof()
        self.assertEqual(self.g.hook(command).returncode, 2)
        self.proof.write_text('{bad JSON')
        self.assertEqual(self.g.hook(command).returncode, 2)

    def test_standard_implicit_reply_post_jq_and_repository_case_preserve_scope(self):
        self.gate('reviewing', 'comment-only')
        body = self.g.ws / 'reply.md'; body.write_text('Specific reviewed fix; completion words are data')
        command = 'gh api repos/Siege-Analytics/SYNTHETIC/pulls/99/comments/77/replies -F ' + shlex.quote('body=@' + str(body)) + ' --jq .html_url'
        self.assertEqual(self.g.hook(command).returncode, 0)
        for suffix in (' --jq .id', ' -q .id', ' -X GET', ' -f body=duplicate', ' -f state=closed',
                       '; touch ' + shlex.quote(str(self.g.ws / 'outside-scope'))):
            self.assertEqual(self.g.hook(command + suffix).returncode, 2, suffix)
        self.assertFalse((self.g.ws / 'outside-scope').exists())
        self.assertEqual(self.g.hook(command + ' --hostname other.example').returncode, 2)
        proof = json.loads(self.proof.read_text())
        for url in ('https://other.example/repos/siege-analytics/synthetic/pulls/99',
                    'https://api.github.com/REPOS/siege-analytics/synthetic/pulls/99',
                    'https://API.GITHUB.COM/repos/siege-analytics/synthetic/pulls/99',
                    'https://api.github.com/repos/siege-analytics/synthetic/pulls/100',
                    'https://api.github.com/repos/siege-analytics/synthetic/pulls/99?override=1'):
            proof['pull_request_url'] = url; self.proof.write_text(json.dumps(proof))
            self.assertEqual(self.g.hook(command).returncode, 2, url)

    def test_existing_refs_lists_bind_the_assigned_ticket_without_magic_closing_words(self):
        self.gate()
        self.node['pullRequest']['closingIssuesReferences']['nodes'] = []
        self.node['pullRequest']['body'] = 'Refs: #1210, #1211'
        self.save_proof()
        self.assertEqual(self.g.hook(self.command(self.resolve, ' -f id=PRRT_fixture')).returncode, 0)

    def test_central_ticket_body_and_live_cross_repository_links_are_scoped(self):
        self.g.task('electinfo/enterprise#3304', self.g.repo)
        pr = self.node['pullRequest']; pr['repository']['nameWithOwner'] = 'electinfo/spark-on-kubernetes'
        pr['number'] = 95; pr['closingIssuesReferences']['nodes'] = []
        command = self.command(self.resolve, ' -f id=PRRT_fixture')
        for body in ('Refs electinfo/enterprise#3304', 'References: electinfo/enterprise#3304, electinfo/enterprise#3305',
                     'Refs https://github.com/electinfo/enterprise/issues/3304'):
            pr['body'] = body; self.save_proof()
            self.assertEqual(self.g.hook(command).returncode, 0, body)
        for body in ('Refs #3304', 'Context electinfo/enterprise#3304', '> Refs electinfo/enterprise#3304',
                     '```text\nRefs electinfo/enterprise#3304\n```', 'Not Refs electinfo/enterprise#3304',
                     '## Example\nRefs electinfo/enterprise#3304', 'Refs electinfo/enterprise#3304, unrelated prose',
                     'Refs electinfo/other#3304'):
            pr['body'] = body; self.save_proof()
            self.assertEqual(self.g.hook(command).returncode, 2, body)
        pr['body'] = ''; pr['closingIssuesReferences']['nodes'] = [{'number': 3304, 'repository': {'nameWithOwner': 'electinfo/enterprise'}}]
        self.save_proof(); self.assertEqual(self.g.hook(command).returncode, 0)
        pr['closingIssuesReferences']['nodes'][0]['repository']['nameWithOwner'] = 'electinfo/other'
        self.save_proof(); self.assertEqual(self.g.hook(command).returncode, 2)

    def test_existing_text_metadata_cannot_donate_review_authority(self):
        metadata = 'gh pr edit 99 --body verified'
        review = [self.command(self.resolve, ' -f id=PRRT_fixture'),
                  'gh api repos/siege-analytics/synthetic/pulls/99/comments/77/replies -X POST -f body=verified']
        for command in review:
            for mixed in (metadata + '; ' + command, command + '; ' + metadata):
                self.assertEqual(self.g.hook(mixed).returncode, 2, mixed)
        self.gate()
        for command in review:
            self.assertEqual(self.g.hook(metadata + '; ' + command).returncode, 0)

    def test_remote_environment_session_and_file_inputs_are_not_authority(self):
        self.gate()
        command = self.command(self.resolve, ' -f id=PRRT_fixture')
        for override in ({'GH_HOST': 'other.example'}, {'GH_REPO': 'other/repo'},
                         {'CRAFT_SESSION_DIR': str(self.g.ws / 'sessions/foreign')}):
            result = self.g.hook(command, env={**self.g.env, **override})
            self.assertEqual(result.returncode, 2, result.stderr)
        reply = 'gh api repos/siege-analytics/synthetic/pulls/99/comments/77/replies -X POST -F '
        body = self.g.ws / 'reply.md'; body.write_text('Complete: actual fix evidence, not workflow status')
        self.assertEqual(self.g.hook(reply + shlex.quote('body=@' + str(body))).returncode, 0)
        body.unlink()
        self.assertEqual(self.g.hook(reply + shlex.quote('body=@' + str(body))).returncode, 2)
        body.symlink_to(self.proof)
        # A readable regular referent is input data, not a grant or executable.
        self.assertEqual(self.g.hook(reply + shlex.quote('body=@' + str(body))).returncode, 0)
        self.proof.write_text(' ' * 70000)
        self.assertEqual(self.g.hook(command).returncode, 2)

    def test_ambiguous_transport_extra_operations_and_mixed_writes_stay_denied(self):
        self.gate()
        bad = [self.command('query{viewer{login}} mutation{deleteIssue(input:{issueId:"X"}){clientMutationId}}'),
               self.command('query{viewer{login}}', ' -f query=query{viewer{login}}'),
               self.command(self.resolve, ' -f id=PRRT_fixture --input unknown.json'),
               self.command(self.resolve, ' -f id=PRRT_fixture -X DELETE'),
               self.command('mutation{resolveReviewThread(input:{threadId:"PRRT_fixture"}){thread{id}} deleteIssue(input:{issueId:"X"}){clientMutationId}}'),
               self.command('query{viewer{login}'),
               self.command('query($id:ID!="X"){node(id:$id){id}}'),
               self.command('query{viewer{...Fragment}} fragment Fragment on User{login}'),
               self.command(self.resolve, ' -f id=PRRT_fixture') + '; ' + self.command(self.resolve, ' -f id=PRRT_fixture'),
               self.command(self.resolve, ' -f id=PRRT_fixture') + '; gh project item-add 1 --owner electinfo --url https://github.com/electinfo/enterprise/issues/3300',
               self.command('query{viewer{login}}') + '; touch ' + shlex.quote(str(self.g.ws / 'outside-scope'))]
        for command in bad:
            self.assertEqual(self.g.hook(command).returncode, 2, command)
        self.assertFalse((self.g.ws / 'outside-scope').exists())


class PullRequestApproval(unittest.TestCase):
    """#1865: one literal CLI approval on an allowlisted repository, pinned in the own Task."""
    HEAD = 'b' * 40
    TASK = 'electinfo/enterprise#3032'

    def setUp(self):
        self.g = Gates(methodName='runTest')
        self.g.setUp()
        self.addCleanup(self.g.tearDown)
        self.proof = self.g.ws / 'approval-proof.json'
        self.calls = self.g.ws / 'gh-calls.jsonl'
        self.pr = {'number': 12, 'headRefOid': self.HEAD, 'state': 'OPEN',
                   'repository': {'nameWithOwner': 'electinfo/enterprise'}}
        self.save_proof()
        binaries = self.g.ws / 'bin'; binaries.mkdir()
        gh = binaries / 'gh'
        gh.write_text('#!' + sys.executable + '\nimport json,pathlib,sys\n'
                      'with open(' + repr(str(self.calls)) + ', "a") as log: log.write(json.dumps(sys.argv[1:]) + "\\n")\n'
                      'sys.stdout.write(pathlib.Path(' + repr(str(self.proof)) + ').read_text())\n')
        gh.chmod(0o755)
        self.g.env['PATH'] = str(binaries) + os.pathsep + self.g.env.get('PATH', '')
        self.approve = 'gh pr review 12 --repo electinfo/enterprise --approve'

    def save_proof(self):
        self.proof.write_text(json.dumps({'data': {'repository': {'pullRequest': self.pr}}}))

    def gate(self, pin=True, status='implementing', identity=None, **fields):
        identity = identity or self.TASK
        path = self.g.task(identity, self.g.repo, status=status) / 'think-gate.json'
        data = json.loads(path.read_text())
        if pin:
            data['pr_pin'] = {'repository': 'electinfo/enterprise', 'number': 12, 'head_sha': self.HEAD}
            if isinstance(pin, dict):
                data['pr_pin'].update(pin)
        data.update(fields)
        path.write_text(json.dumps(data))
        return path

    def assertHook(self, code, command, env=None):
        result = self.g.hook(command, env=env)
        self.assertEqual(result.returncode, code, (command, result.stderr))
        return result

    def test_parser_models_one_literal_approval_as_a_review_action(self):
        sys.path.insert(0, str(LIB))
        import task_actions
        for command in (self.approve, 'gh pr review --approve 12 -R electinfo/enterprise',
                        'gh pr review 12 --repo=Electinfo/Enterprise --approve',
                        'CCP_TASK_ID=electinfo/enterprise#3032 gh pr review 12 --approve --repo electinfo/enterprise'):
            shape = task_actions.action(command, str(self.g.repo))
            self.assertFalse(shape['read_only'], command)
            self.assertEqual(shape['unmodeled_github_mutations'], [], command)
            self.assertEqual(shape['paths'], [], command)
            self.assertEqual(shape['review_actions'], [{'kind': 'approve-pull-request',
                                                        'repository': 'electinfo/enterprise', 'number': 12}], command)
        merge = task_actions.action('gh pr merge 12 --repo electinfo/enterprise --merge --match-head-commit ' + self.HEAD, str(self.g.repo))
        self.assertEqual(merge['review_actions'], [])
        self.assertEqual(merge['task_mutations'][0]['operation'], 'merge')
        self.assertEqual(merge['task_mutations'][0]['head'], self.HEAD)
        for command in ('gh pr review 12 --repo electinfo/enterprise --comment -b fine',
                        'gh pr review 12 --repo electinfo/enterprise --request-changes -b no'):
            self.assertEqual(task_actions.action(command, str(self.g.repo))['review_actions'], [], command)

    def test_pinned_own_task_approves_allowlisted_repository(self):
        self.gate()
        for command in (self.approve, 'gh pr review --approve 12 -R electinfo/enterprise',
                        'gh pr review 12 --repo=electinfo/enterprise --approve',
                        'CCP_TASK_ID=' + self.TASK + ' gh pr review 12 --approve --repo Electinfo/Enterprise'):
            self.assertHook(0, command)
        reads = [json.loads(line) for line in self.calls.read_text().splitlines()]
        self.assertTrue(reads)
        for argv in reads:
            self.assertEqual(argv[:2], ['api', 'graphql'])
            self.assertIn('owner=electinfo', argv)
            self.assertIn('name=enterprise', argv)
            self.assertIn('pr=12', argv)
        siege = 'siege-analytics/claude-configs-public'
        self.gate(pin={'repository': siege, 'number': 1866})
        self.pr.update(number=1866, repository={'nameWithOwner': siege}); self.save_proof()
        self.assertHook(0, 'gh pr review 1866 --repo ' + siege + ' --approve')

    def test_missing_gate_pin_binding_or_grant_is_denied(self):
        self.assertHook(2, self.approve)  # no Task at all
        self.gate(pin=False)
        self.assertHook(2, self.approve)  # Task without an approval pin
        env = {k: v for k, v in self.g.env.items() if k != 'CCP_TASK_ID'}
        self.gate()
        self.assertHook(2, self.approve, env=env)  # no explicit Task binding
        self.assertHook(0, self.approve)
        self.assertHook(2, 'CCP_TASK_ID=electinfo/enterprise#9999 ' + self.approve)  # conflicting binding
        for status, role in [('designing', None), ('reviewing', None), ('verifying', None),
                             ('implementing', 'read-only'), ('implementing', 'review-only'),
                             ('implementing', 'reviewer'), ('implementing', 'observer'),
                             ('implementing', 'comment-only')]:
            fields = {'role': role, 'authorized_by': 'existing review grant'} if role else {}
            self.gate(status=status, **fields)
            self.assertHook(2, self.approve)
        self.gate()
        self.assertHook(2, self.approve, env={**self.g.env, 'CRAFT_SESSION_DIR': str(self.g.ws / 'sessions/foreign')})

    def test_pin_must_match_target_and_live_head(self):
        for pin in ({'head_sha': 'c' * 40}, {'number': 13}, {'repository': 'electinfo/other'},
                    {'head_sha': 'b' * 39}, {'head_sha': 'b' * 40 + 'extra'}, {'number': '12'},
                    {'extra': 'field'}):
            self.gate(pin=pin)
            self.assertHook(2, self.approve)
        self.gate()
        self.assertHook(0, self.approve)
        self.pr['headRefOid'] = 'd' * 40; self.save_proof()
        self.assertHook(2, self.approve)  # PR head moved after the pin
        self.pr['headRefOid'] = self.HEAD
        self.pr['state'] = 'CLOSED'; self.save_proof()
        self.assertHook(2, self.approve)
        self.pr['state'] = 'OPEN'
        self.pr['repository']['nameWithOwner'] = 'electinfo/other'; self.save_proof()
        self.assertHook(2, self.approve)  # live PR identity differs from the literal target
        self.pr['repository']['nameWithOwner'] = 'electinfo/enterprise'
        self.pr['number'] = 13; self.save_proof()
        self.assertHook(2, self.approve)
        self.pr['number'] = 12; self.save_proof()
        self.proof.write_text('{bad JSON')
        self.assertHook(2, self.approve)
        self.proof.write_text(' ' * 70000)
        self.assertHook(2, self.approve)

    def test_repository_outside_allowlist_is_denied(self):
        for repository in ('other/foreign', 'siege-analytics/not-on-the-allowlist', 'electinfo-fork/enterprise'):
            self.gate(pin={'repository': repository})
            self.pr['repository']['nameWithOwner'] = repository; self.save_proof()
            self.assertHook(2, 'gh pr review 12 --repo ' + repository + ' --approve')

    def test_ambient_overrides_are_denied(self):
        self.gate()
        for override in ({'GH_REPO': 'electinfo/enterprise'}, {'GH_REPO': 'other/foreign'},
                         {'GH_HOST': 'other.example'}):
            self.assertHook(2, self.approve, env={**self.g.env, **override})

    def test_other_review_flags_two_actions_and_composition_are_denied(self):
        self.gate()
        outside = self.g.ws / 'outside-scope'
        bad = [self.approve + ' --request-changes', self.approve + ' -r', self.approve + ' --comment',
               self.approve + ' -b looks-good', self.approve + ' --body looks-good', self.approve + ' --body-file x.md',
               self.approve + ' -F x.md', self.approve + ' --approve', self.approve + ' 13',
               'gh pr review 12 --repo electinfo/enterprise -a', 'gh pr review 12 --approve',
               'gh pr review 12 --repo github.com/electinfo/enterprise --approve',
               'gh pr review 12 --repo electinfo/enterprise --repo electinfo/other --approve',
               'gh -R electinfo/enterprise pr review 12 --approve',
               'gh pr review https://github.com/electinfo/enterprise/pull/12 --approve',
               'gh pr review 12 --repo electinfo/enterprise --approve --web',
               self.approve + '; ' + self.approve,
               self.approve + ' && gh pr merge 12 --repo electinfo/enterprise --merge --match-head-commit ' + self.HEAD,
               self.approve + ' && gh pr review 13 --repo electinfo/enterprise --approve',
               'cd ' + shlex.quote(str(self.g.repo)) + ' && ' + self.approve,
               self.approve + ' | cat', self.approve + ' > ' + shlex.quote(str(outside)),
               self.approve + ' 2>/dev/null', self.approve + '; touch ' + shlex.quote(str(outside)),
               'gh pr review 12 --repo "$REPO" --approve', 'gh pr review "$(echo 12)" --repo electinfo/enterprise --approve',
               'gh pr edit 12 --repo electinfo/enterprise --body verified; ' + self.approve]
        for command in bad:
            self.assertHook(2, command)
        self.assertFalse(outside.exists())

    def test_inline_environment_and_wrapped_gh_cannot_reach_approval(self):
        self.gate()
        bound = 'CCP_TASK_ID=' + self.TASK + ' '
        for command in ('GH_HOST=other.example ' + self.approve, bound + 'GH_HOST=other.example ' + self.approve,
                        'GH_REPO=electinfo/enterprise ' + self.approve, bound + 'GH_TOKEN=other ' + self.approve,
                        'env GH_HOST=other.example ' + self.approve, 'command ' + self.approve, 'sudo ' + self.approve,
                        '/usr/bin/' + self.approve, bound + '/usr/bin/' + self.approve, '! ' + self.approve):
            self.assertHook(2, command)

    def test_policy_is_strict_installed_data(self):
        installed = r.operator_pr_policy()
        self.assertEqual(installed['operator_logins'], ['dheerajchand'])
        self.assertEqual(set(installed['operations']), {'approve', 'ready', 'close'})
        self.assertNotIn('merge', installed['operations'])  # merge keeps its existing pinned route
        for operation in ('approve', 'ready', 'close'):
            self.assertIn('electinfo/*', installed['operations'][operation])
        allowed = ['electinfo/*', 'siege-analytics/claude-configs-public']
        valid = {'schema_version': 1, 'host': 'github.com', 'authority_source': 'operator instruction',
                 'operator_logins': ['dheerajchand'], 'operations': {'approve': allowed, 'close': ['electinfo/*']}}
        policy = self.g.ws / 'policy.json'
        policy.write_text(json.dumps(valid))
        loaded = r.operator_pr_policy(str(policy))
        self.assertEqual(loaded['operations'], valid['operations'])
        self.assertTrue(r.operator_pr_allowed('ELECTINFO/Enterprise', 'approve', loaded))
        self.assertTrue(r.operator_pr_allowed('siege-analytics/claude-configs-public', 'approve', loaded))
        self.assertFalse(r.operator_pr_allowed('siege-analytics/claude-configs-public', 'close', loaded))
        self.assertFalse(r.operator_pr_allowed('electinfo/enterprise', 'ready', loaded))  # operation absent
        self.assertFalse(r.operator_pr_allowed('electinfo/enterprise', 'merge', loaded))
        for repository in ('siege-analytics/other', 'electinfo', 'electinfo/a/b', 'electinfox/a', '*/x', ''):
            self.assertFalse(r.operator_pr_allowed(repository, 'approve', loaded), repository)
        def approve_entries(entries):
            return {**valid, 'operations': {'approve': entries}}
        bad = [{**valid, 'extra': 1}, {**valid, 'schema_version': 2}, {**valid, 'host': 'other.example'},
               {**valid, 'authority_source': ' '}, {**valid, 'operations': {}},
               {**valid, 'operations': {'merge': ['electinfo/*']}}, {**valid, 'operations': {'approve': allowed, 'admin': allowed}},
               approve_entries([]), approve_entries(['*/*']), approve_entries(['electinfo/ent*']), approve_entries(['electinfo']), approve_entries(['electinfo/*', 'Electinfo/*']),
               approve_entries(['github.com/electinfo/enterprise']), approve_entries('electinfo/*'),
               {**valid, 'operator_logins': []}, {**valid, 'operator_logins': ['dheerajchand', 'DheerajChand']},
               {**valid, 'operator_logins': ['bad login']}, {**valid, 'operator_logins': ['app[bot]']},
               {**valid, 'operator_logins': 'dheerajchand'}, [valid]]
        for data in bad:
            policy.write_text(json.dumps(data))
            with self.assertRaises(ValueError, msg=data):
                r.operator_pr_policy(str(policy))
        policy.write_text('{"schema_version":1,"schema_version":1}')
        with self.assertRaises(ValueError):
            r.operator_pr_policy(str(policy))
        link = self.g.ws / 'policy-link.json'
        policy.write_text(json.dumps(valid)); link.symlink_to(policy)
        with self.assertRaises(ValueError):
            r.operator_pr_policy(str(link))
        policy.write_text(' ' * 70000)
        with self.assertRaises(ValueError):
            r.operator_pr_policy(str(policy))


class OperatorPullRequestTransitions(unittest.TestCase):
    """#1865: ready/close an operator-authored PR on an allowlisted repository, pinned in the own Task."""
    HEAD = 'c' * 40
    TASK = 'electinfo/enterprise#3032'
    REPO = 'electinfo/enterprise'

    def setUp(self):
        self.g = Gates(methodName='runTest')
        self.g.setUp()
        self.addCleanup(self.g.tearDown)
        fixture_git('-C', self.g.repo, 'remote', 'add', 'origin', 'https://github.com/electinfo/enterprise.git', check=True)
        self.proof = self.g.ws / 'pr-proof.json'
        self.calls = self.g.ws / 'gh-calls.jsonl'
        self.pr = {'number': 12, 'html_url': 'https://github.com/electinfo/enterprise/pull/12', 'state': 'open', 'draft': True,
                   'user': {'login': 'dheerajchand'}, 'head': {'sha': self.HEAD, 'ref': 'release/1', 'repo': {'full_name': self.REPO}},
                   'base': {'ref': 'main', 'repo': {'full_name': self.REPO}}, 'body': ''}
        self.save()
        binaries = self.g.ws / 'bin'; binaries.mkdir()
        gh = binaries / 'gh'
        gh.write_text('#!' + sys.executable + '\nimport json,pathlib,sys\n'
                      'a=sys.argv[1:]\n'
                      'with open(' + repr(str(self.calls)) + ', "a") as log: log.write(json.dumps(a) + "\\n")\n'
                      'if a[:3]==["api","--hostname","github.com"] and a[3].startswith("repos/"):\n'
                      ' sys.stdout.write(pathlib.Path(' + repr(str(self.proof)) + ').read_text())\n'
                      'elif "viewer" in " ".join(a):\n'
                      ' sys.stdout.write(json.dumps({"data":{"viewer":{"login":"electinfo-platform[bot]"}}}))\n'
                      'else:\n'
                      ' sys.exit(99)\n')
        gh.chmod(0o755)
        self.g.env['PATH'] = str(binaries) + os.pathsep + self.g.env.get('PATH', '')
        self.ready = 'gh pr ready 12 --repo electinfo/enterprise'
        self.close = "gh pr close 12 --repo electinfo/enterprise --comment 'Closing the operator-authored duplicate.\nRollout: N/A: no deployment.'"

    def save(self):
        self.proof.write_text(json.dumps(self.pr))

    def gate(self, pin=True, status='implementing', **fields):
        path = self.g.task(self.TASK, self.g.repo, status=status) / 'think-gate.json'
        data = json.loads(path.read_text())
        if pin:
            data['pr_pin'] = {'repository': self.REPO, 'number': 12, 'head_sha': self.HEAD}
            if isinstance(pin, dict):
                data['pr_pin'].update(pin)
        data.update(fields)
        path.write_text(json.dumps(data))
        return path

    def guard(self, name, command, env=None):
        payload = craft_payload(tool_name='Bash', cwd=str(self.g.repo), tool_input={'command': command})
        return subprocess.run(['bash', str(ROOT / 'hooks/bash' / name)], input=json.dumps(payload),
                              env=dict(self.g.env if env is None else env), text=True, capture_output=True, timeout=120)

    def assertTask(self, code, command, env=None):
        result = self.guard('task-mutation-guard.sh', command, env)
        self.assertEqual(result.returncode, code, (command, result.stderr))

    def test_pinned_operator_pr_ready_and_close_pass_task_and_status_guards(self):
        self.gate()
        for command in (self.ready, self.close, 'CCP_TASK_ID=' + self.TASK + ' ' + self.ready):
            self.assertTask(0, command)
            result = self.guard('coordinator-status-guard.sh', command)
            self.assertEqual(result.returncode, 0, (command, result.stderr))
        self.pr['draft'] = False; self.save()
        self.assertTask(0, self.close)  # close does not require a draft
        siege = 'siege-analytics/siege_utilities'
        self.gate(pin={'repository': siege})
        self.pr.update(html_url='https://github.com/' + siege + '/pull/12', draft=True,
                       base={'ref': 'develop', 'repo': {'full_name': siege}}); self.save()
        self.assertTask(0, 'gh pr ready 12 --repo ' + siege)

    def test_existing_status_evidence_and_merge_rules_are_unchanged(self):
        self.gate()
        bare_close = 'gh pr close 12 --repo electinfo/enterprise'
        self.assertTask(0, bare_close)
        # Closing still needs the existing rollout evidence or N/A in the status guard.
        self.assertEqual(self.guard('coordinator-status-guard.sh', bare_close).returncode, 2)
        sys.path.insert(0, str(LIB))
        import task_actions
        shape = task_actions.action('gh pr merge 12 --repo electinfo/enterprise --merge --match-head-commit ' + self.HEAD, str(self.g.repo))
        self.assertEqual(shape['task_mutations'][0]['operation'], 'merge')
        self.assertEqual(shape['review_actions'], [])

    def test_unpinned_foreign_or_stale_transitions_are_denied(self):
        self.assertTask(2, self.ready)  # no Task
        self.gate(pin=False)
        self.assertTask(2, self.ready)  # existing own-actor proof: operator is not the acting bot
        self.gate(pin={'number': 13})
        self.assertTask(2, self.ready)  # pin for another PR keeps the existing proof, which denies
        for pin in ({'head_sha': 'd' * 40}, {'head_sha': 'c' * 39}, {'extra': 1}):
            self.gate(pin=pin)
            self.assertTask(2, self.ready)
        self.gate()
        self.assertTask(0, self.ready)
        for change in ({'user': {'login': 'someone-else'}}, {'user': {'login': 'electinfo-platform[bot]'}},
                       {'head': {'sha': 'd' * 40, 'ref': 'release/1', 'repo': {'full_name': self.REPO}}},
                       {'state': 'closed'}, {'draft': False}, {'number': 13},
                       {'html_url': 'https://github.com/other/enterprise/pull/12'},
                       {'base': {'ref': 'main', 'repo': {'full_name': 'other/enterprise'}}}):
            original = json.loads(json.dumps(self.pr))
            self.pr.update(change); self.save()
            self.assertTask(2, self.ready)
            self.pr = original; self.save()
        self.proof.write_text('{bad')
        self.assertTask(2, self.ready)

    def test_repository_outside_allowlist_is_denied(self):
        for repository in ('other/foreign', 'siege-analytics/not-on-the-allowlist'):
            self.gate(pin={'repository': repository})
            self.pr.update(html_url='https://github.com/' + repository + '/pull/12',
                           base={'ref': 'main', 'repo': {'full_name': repository}}); self.save()
            for command in ('gh pr ready 12 --repo ' + repository, 'gh pr close 12 --repo ' + repository):
                self.assertTask(2, command)

    def test_grant_binding_overrides_options_and_composition_are_denied(self):
        self.gate()
        env = {k: v for k, v in self.g.env.items() if k != 'CCP_TASK_ID'}
        self.assertTask(2, self.ready, env=env)
        self.assertTask(2, self.ready, env={**self.g.env, 'GH_REPO': self.REPO})
        self.assertTask(2, self.ready, env={**self.g.env, 'GH_HOST': 'other.example'})
        for status, role in [('designing', None), ('reviewing', None), ('implementing', 'reviewer'),
                             ('implementing', 'read-only'), ('implementing', 'comment-only')]:
            self.gate(status=status, **({'role': role} if role else {}))
            self.assertTask(2, self.ready)
        self.gate()
        session = self.g.ws / 'sessions/one/session.jsonl'
        original = session.read_text()
        for label in ('role::reviewer', 'role::observer'):
            write(session, {**json.loads(original), 'labels': [label]})
            self.assertTask(2, self.ready)
        session.write_text(original)
        self.assertTask(0, self.ready)
        for command in ('gh pr ready 12', 'gh pr ready 12 --repo electinfo/enterprise --undo',
                        "gh pr ready 12 --repo electinfo/enterprise --comment 'x'",
                        'gh pr close 12 --repo electinfo/enterprise --delete-branch', 'gh pr close 12 --repo electinfo/enterprise -d',
                        self.ready + '; ' + self.ready, self.ready + ' && ' + self.close,
                        self.ready + ' > ' + shlex.quote(str(self.g.ws / 'out')),
                        'gh pr ready "$N" --repo electinfo/enterprise'):
            self.assertTask(2, command)
        self.assertFalse((self.g.ws / 'out').exists())


if __name__ == '__main__':
    import unittest.mock
    unittest.main(verbosity=2)
