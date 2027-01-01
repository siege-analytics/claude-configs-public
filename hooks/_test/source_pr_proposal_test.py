"""Own-Task source proposals through actual UMG/destructive hooks; no gh executes."""
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import unittest
import task_keyed_gates as fixture

class Proposals(unittest.TestCase):
    task = fixture.Gates.task
    hook = fixture.Gates.hook
    tearDown = fixture.Gates.tearDown
    def setUp(self):
        fixture.Gates.setUp(self)
        for args in [('remote', 'add', 'origin', 'https://github.com/electinfo/fec-api.git'), ('checkout', '-q', '-b', 'feat/3133-source')]:
            fixture.fixture_git('-C', self.repo, *args, check=True, timeout=20)
        fixture.fixture_git('-C', self.repo, '-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false', '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', 'commit', '-q', '--allow-empty', '-m', 'Fixture #3133', check=True, timeout=20)
        self.gate = self.task('electinfo/enterprise#3133', self.repo, artifacts=False)
        self.body = self.ws / 'sessions/one/data/source-pr.md'
        self.body.parent.mkdir(parents=True)
        self.body.write_bytes((fixture.ROOT / 'hooks/_test/fixtures/source-pr-proposal-body.md').read_bytes())
        self.command = 'gh pr create --repo electinfo/fec-api --base develop --head feat/3133-source --draft --title repair --body-file ' + shlex.quote(str(self.body))

    def test_unbound_proposals_require_a_safe_body(self):
        shutil.rmtree(self.gate)
        self.env.pop('CCP_TASK_ID')
        result = self.hook(self.command, cwd=self.repo)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.body.write_bytes(bytes([0, 1, 2]))
        result = self.hook(self.command, cwd=self.repo)
        self.assertEqual(result.returncode, 2, result.stderr)

    def test_owned_source_proposal_is_not_local_operand_write(self):
        for command in [self.command, self.command.replace(' --draft', ''), 'cd ' + shlex.quote(str(self.repo)) + ' && ' + self.command]:
            result = self.hook(command, cwd=self.ws)
            self.assertEqual(result.returncode, 0, result.stderr)
            payload = fixture.craft_payload(tool_name='Bash', cwd=str(self.ws), tool_input={'command': command})
            result = subprocess.run(['bash', str(fixture.ROOT / 'hooks/bash/destructive-guard.sh')], input=json.dumps(payload), env=self.env, text=True, capture_output=True, timeout=20)
            self.assertEqual(result.returncode, 0, result.stderr)

    def test_issue_creation_from_literal_task_worktree(self):
        body = self.repo / 'issue.md'; body.write_text('Scope: follow-up evidence.\n')
        command = 'cd ' + shlex.quote(str(self.repo)) + ' && gh issue create --repo electinfo/fec-api --title follow-up --body-file issue.md --label docs'
        result = self.hook(command, cwd=self.ws)
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = fixture.craft_payload(tool_name='Bash', cwd=str(self.ws), tool_input={'command': command})
        result = subprocess.run(['bash', str(fixture.ROOT / 'hooks/bash/coordinator-status-guard.sh')], input=json.dumps(payload), env=self.env, text=True, capture_output=True, timeout=15)
        self.assertEqual(result.returncode, 0, result.stderr)
        for bad in [command.replace('electinfo/fec-api', 'foreign/repo'), command + ' && gh issue close 31']:
            self.assertEqual(self.hook(bad, cwd=self.ws).returncode, 2)

    def test_bounded_labels_on_own_proposal(self):
        for option in ['--label bug', '-l "needs review" --label docs', '--label bug,docs']:
            result = self.hook(self.command + ' ' + option, cwd=self.ws)
            self.assertEqual(result.returncode, 0, result.stderr)
        for option in ['--label bug,bug', '--label --admin', '--label ' + ','.join('l'+str(i) for i in range(11))]:
            self.assertEqual(self.hook(self.command + ' ' + option, cwd=self.ws).returncode, 2)

    def test_promotion_proposal_can_open_main_review_venue(self):
        fixture.fixture_git('-C', self.repo, 'checkout', '-q', '-b', 'promote/3133-release',
                            check=True, timeout=20)
        command = self.command.replace('--base develop', '--base main').replace(
            '--head feat/3133-source', '--head promote/3133-release')
        result = self.hook(command, cwd=self.ws)
        self.assertEqual(result.returncode, 0, result.stderr)
        payload = fixture.craft_payload(tool_name='Bash', cwd=str(self.ws), tool_input={'command': command})
        result = subprocess.run(['bash', str(fixture.ROOT / 'hooks/bash/destructive-guard.sh')],
                                input=json.dumps(payload), env=self.env, text=True,
                                capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_exact_task_authorized_backport_can_open_main_review_venue(self):
        source_commit = fixture.fixture_git('-C', self.repo, 'rev-parse', 'HEAD',
                                            check=True, capture_output=True, text=True).stdout.strip()
        fixture.fixture_git('-C', self.repo, 'tag', 'v0.15.6', source_commit, check=True)
        branch = 'release-backport/3048-routea'
        fixture.fixture_git('-C', self.repo, 'checkout', '-q', '-b', branch, check=True)
        data = json.loads((self.gate / 'think-gate.json').read_text())
        grant = {'kind': 'release-backport', 'source_ref': 'v0.15.6',
                 'source_commit': source_commit, 'destination_branch': branch,
                 'user_grant_reference': 'TC authorization for electinfo/airflow#3048'}
        gate_file = self.gate / 'think-gate.json'
        gate_file.write_text(json.dumps({**data, 'branch_source_authorization': grant}))
        command = self.command.replace('--base develop', '--base main').replace(
            '--head feat/3133-source', '--head ' + branch)
        for candidate in (command, command.replace(' --draft', '')):
            with self.subTest(candidate=candidate):
                result = self.hook(candidate, cwd=self.ws)
                self.assertEqual(result.returncode, 0, result.stderr)
                payload = fixture.craft_payload(tool_name='Bash', cwd=str(self.ws),
                                                tool_input={'command': candidate})
                result = subprocess.run(['bash', str(fixture.ROOT / 'hooks/bash/destructive-guard.sh')],
                                        input=json.dumps(payload), env=self.env, text=True,
                                        capture_output=True, timeout=20)
                self.assertEqual(result.returncode, 0, result.stderr)

        # The fetched target can be newer than the local main branch.
        origin_main = 'refs/remotes/origin/main'
        fixture.fixture_git('-C', self.repo, 'update-ref', 'refs/heads/main', source_commit, check=True)
        fixture.fixture_git('-C', self.repo, '-c', 'core.hooksPath=/dev/null', '-c', 'commit.gpgsign=false',
                            '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                            'commit', '-q', '--allow-empty', '-m', 'New target tip', check=True)
        fetched_tip = fixture.fixture_git('-C', self.repo, 'rev-parse', 'HEAD', check=True,
                                          capture_output=True, text=True).stdout.strip()
        fixture.fixture_git('-C', self.repo, 'update-ref', origin_main, fetched_tip, check=True)
        tracked_grant = dict(grant, source_ref=origin_main, source_commit=fetched_tip)
        gate_file.write_text(json.dumps({**data, 'branch_source_authorization': tracked_grant}))
        result = self.hook(command, cwd=self.ws)
        self.assertEqual(result.returncode, 0, result.stderr)

        fixture.fixture_git('-C', self.repo, 'update-ref', origin_main, source_commit, check=True)
        result = self.hook(command, cwd=self.ws)
        self.assertEqual(result.returncode, 2, result.stderr)

        fixture.fixture_git('-C', self.repo, 'update-ref', '-d', origin_main, check=True)
        self.assertEqual(self.hook(command, cwd=self.ws).returncode, 2)
        tree = fixture.fixture_git('-C', self.repo, 'rev-parse', 'HEAD^{tree}', check=True,
                                   capture_output=True, text=True).stdout.strip()
        fixture.fixture_git('-C', self.repo, 'update-ref', origin_main, tree, check=True)
        gate_file.write_text(json.dumps({**data, 'branch_source_authorization':
                                         dict(tracked_grant, source_commit=tree)}))
        self.assertEqual(self.hook(command, cwd=self.ws).returncode, 2)

        for changed in [
                dict(grant, destination_branch='release-backport/other'),
                dict(grant, source_commit='f' * 40),
                dict(grant, source_ref='missing-tag'),
                dict(grant, user_grant_reference=''),
                dict(grant, kind='other')]:
            gate_file.write_text(json.dumps({**data, 'branch_source_authorization': changed}))
            self.assertEqual(self.hook(command, cwd=self.ws).returncode, 2, changed)
        gate_file.write_text(json.dumps(data))
        self.assertEqual(self.hook(command, cwd=self.ws).returncode, 2)  # Exact grant is required.

    def test_main_review_venue_requires_promotion_branch(self):
        for base, head in [('main', 'feat/3133-source'), ('main', 'release/3133'),
                           ('develop', 'promote/3133-release')]:
            command = self.command.replace('--base develop', '--base ' + base).replace(
                '--head feat/3133-source', '--head ' + head)
            with self.subTest(base=base, head=head):
                result = self.hook(command, cwd=self.ws)
                self.assertEqual(result.returncode, 2, result.stderr)

    def test_unmodeled_legacy_create_is_blocked_by_task_dispatch(self):
        command = 'gh pr create'
        self.assertEqual(self.hook(command, cwd=self.repo).returncode, 2)
        for suffix in [' --repo electinfo/fec-api', ' --unknown-option', ' --draft',
                       " --base develop --title 'source change' --body text", ' --fill',
                       " --title '--repo --base --head --title --body-file' --body text",
                       " --title text --body '--repo --base --head --title --body-file'"]:
            legacy = command + suffix
            self.assertFalse(fixture.r.action(legacy, str(self.repo)).get('metadata_posts'))
            self.assertEqual(self.hook(legacy, cwd=self.repo).returncode, 2)
        result = self.hook("gh pr create --base develop --title 'source change' --body text", cwd=self.repo)
        self.assertEqual(result.returncode, 2, result.stderr)

    def test_allowlisted_ssh_cannot_borrow_proposal_exemption(self):
        # A private policy package admits one fixture host, never a network call.
        package = self.ws / 'policy'
        shutil.copytree(fixture.ROOT / 'hooks/lib', package / 'hooks/lib',
                        ignore=shutil.ignore_patterns('__pycache__'))
        (package / 'hooks/bash').mkdir(parents=True)
        (package / 'hooks/lib/ssh-host-allowlist.json').write_text(' {"hosts": ["fixture-host"]} ')
        command = self.command + " && ssh fixture-host 'aws s3 rm s3://fixture-bucket/item'"
        # Confirm the causal shape really reaches the formerly unguarded hosts field.
        probe = subprocess.run(['python3', '-B', '-c',
            'import sys,json;sys.path.insert(0,sys.argv[1]);import task_actions;print(json.dumps(task_actions.action(sys.argv[2],sys.argv[3])))',
            str(package / 'hooks/lib'), command, str(self.ws)], env=self.env,
            text=True, capture_output=True, timeout=20, check=True)
        shape = json.loads(probe.stdout)
        self.assertEqual(shape['remote_hosts'], ['fixture-host'])
        self.assertEqual(len(shape['metadata_posts']), 1)
        self.assertEqual(shape['paths'], [])
        result = self.hook(command, cwd=self.ws)
        self.assertNotEqual(result.returncode, 0)

    def test_git_internal_body_files_are_not_publication_inputs(self):
        fixture.fixture_git('-C', self.repo, 'config', 'fixture.synthetic',
                            'not-a-real-credential', check=True, timeout=20)
        config = self.repo / '.git/config'
        original = config.read_bytes()
        self.assertEqual(self.hook(self.command, cwd=self.ws).returncode, 0)
        for operand in [config, self.repo / '.git/HEAD']:
            with self.subTest(operand=operand):
                result = self.hook(self.command.replace(str(self.body), str(operand)), cwd=self.ws)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn('GitHub metadata target scope', result.stderr)
        self.assertEqual(config.read_bytes(), original)

    def test_linked_worktree_git_pointer_is_not_a_publication_input(self):
        linked = self.ws / 'linked-source'
        fixture.fixture_git('-C', self.repo, '-c', 'core.hooksPath=/dev/null',
                            'worktree', 'add', '-q', '-b', 'feat/3133-linked', linked,
                            'HEAD', check=True, timeout=20)
        gate = self.task('electinfo/enterprise#3134', linked, artifacts=False)
        data = json.loads((gate / 'think-gate.json').read_text())
        fixture.write(gate / 'think-gate.json', {**data, 'repo_root': str(linked)})
        command = self.command.replace('feat/3133-source', 'feat/3133-linked')
        self.assertEqual(self.hook(command, cwd=self.ws).returncode, 0)
        pointer = linked / '.git'
        self.assertTrue(pointer.is_file())
        original = pointer.read_bytes()
        result = self.hook(command.replace(str(self.body), str(pointer)), cwd=self.ws)
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertIn('GitHub metadata target scope', result.stderr)
        self.assertEqual(pointer.read_bytes(), original)

    def test_body_operand_preserves_symlink_parent_traversal(self):
        permitted = self.repo / 'report.md'
        permitted.write_text('public fixture report\n')
        private = self.ws / 'private'
        (private / 'inner').mkdir(parents=True)
        outside = private / 'report.md'
        outside.write_text('synthetic private fixture, not a credential\n')
        (self.repo / 'link').symlink_to(private / 'inner', target_is_directory=True)
        operand = str(self.repo) + '/link/../report.md'
        self.assertEqual(Path(operand).read_bytes(), outside.read_bytes())
        self.assertEqual(self.hook(self.command.replace(str(self.body), str(permitted)), cwd=self.repo).returncode, 0)
        for body in [operand, 'link/../report.md']:
            with self.subTest(body=body):
                result = self.hook(self.command.replace(str(self.body), body), cwd=self.repo)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn('GitHub metadata target scope', result.stderr)
        (self.repo / 'ordinary').mkdir()
        ordinary = str(self.repo) + '/ordinary/../report.md'
        self.assertEqual(self.hook(self.command.replace(str(self.body), ordinary), cwd=self.repo).returncode, 0)
        self.assertEqual(outside.read_text(), 'synthetic private fixture, not a credential\n')

    def test_pipeline_cd_cannot_supply_the_proposal_body_directory(self):
        body = self.repo / 'report.md'; body.write_text('public fixture report\n')
        outside = self.ws / 'report.md'; outside.write_text('synthetic private fixture\n')
        relative = self.command.replace(str(self.body), 'report.md')
        cd = 'cd ' + shlex.quote(str(self.repo))
        self.assertEqual(self.hook(cd + ' && ' + relative, cwd=self.ws).returncode, 0)
        self.assertEqual(self.hook('printf ignored | ' + relative, cwd=self.repo).returncode, 0)
        for command in [cd + ' | ' + relative,
                        'CCP_TASK_ID=electinfo/enterprise#3133 ' + cd + ' | ' + relative,
                        'printf ignored | ' + cd + '; ' + relative]:
            with self.subTest(command=command):
                result = self.hook(command, cwd=self.ws)
                self.assertEqual(result.returncode, 2, result.stderr)
        # A pipeline cd cannot change the right-hand command's real cwd.
        actual = subprocess.run(['/bin/bash', '-c', cd + ' | pwd'], cwd=self.ws,
                                text=True, capture_output=True, timeout=10, check=True)
        self.assertEqual(Path(actual.stdout.strip()), self.ws)
        self.assertEqual(outside.read_text(), 'synthetic private fixture\n')

    def test_proposal_body_cannot_overlap_the_commands_write_targets(self):
        body = self.repo / 'report.md'; body.write_text('public fixture report\n')
        (self.a / 'source.md').write_text('synthetic replacement fixture\n')
        command = self.command.replace(str(self.body), str(body))
        self.assertEqual(self.hook(command, cwd=self.repo).returncode, 0)
        for write in ['cat ' + shlex.quote(str(self.repo / '.git/config')) + ' > ' + shlex.quote(str(body)),
                      'printf replacement > ./report.md',
                      'cp ' + shlex.quote(str(self.a / 'source.md')) + ' ./report.md']:
            with self.subTest(write=write):
                result = self.hook(write + ' && ' + command, cwd=self.repo)
                self.assertEqual(result.returncode, 2, result.stderr)
        other = self.repo / 'other.md'
        self.assertEqual(self.hook('printf note > ' + shlex.quote(str(other)) + ' && ' + command,
                                   cwd=self.repo).returncode, 0)
        self.assertEqual(body.read_text(), 'public fixture report\n')
        self.assertFalse(other.exists())

    def test_pipeline_source_proposal_refusal_preserves_issue_reporting(self):
        command = ('cd ' + shlex.quote(str(self.repo))
                   + ' | gh issue create --repo electinfo/fec-api --title report --body-file '
                   + shlex.quote(str(self.body)))
        shape = fixture.r.action(command, str(self.ws))
        self.assertFalse(shape.get('error'), shape)
        self.assertEqual(shape['metadata_posts'][0]['resource'], 'issue')
        self.assertEqual(self.hook(command, cwd=self.ws).returncode, 0)

    def test_public_git_configuration_documents_remain_body_inputs(self):
        for name in ['.gitignore', '.gitattributes', '.gitmodules']:
            body = self.repo / name
            body.write_text('# public repository document fixture\n')
            with self.subTest(name=name):
                result = self.hook(self.command.replace(str(self.body), str(body)), cwd=self.ws)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_exact_source_target_and_lifecycle_remain_required(self):
        foreign = self.ws / 'foreign.md'; foreign.write_text('foreign body')
        for command in [self.command.replace('electinfo/fec-api', 'foreign/repo'), self.command.replace('feat/3133-source', 'feat/foreign'), self.command.replace(str(self.body), str(foreign)), self.command + ' && gh pr close 31', self.command.replace('pr create', 'pr merge'), self.command + ' --repo electinfo/fec-api', self.command + ' --unknown-option', self.command.replace(str(self.body), str(self.body) + '.missing'), self.command.replace('--body-file ' + str(self.body), '--body-file -')]:
            with self.subTest(command=command):
                self.assertEqual(self.hook(command, cwd=self.ws).returncode, 2)
        linked = self.body.parent / 'linked.md'; linked.symlink_to(self.body)
        secret = self.body.parent / 'credentials.json'; secret.write_text('{}')
        for operand in [linked, secret]:
            self.assertEqual(self.hook(self.command.replace(str(self.body), str(operand)), cwd=self.ws).returncode, 2)
        data = json.loads((self.gate / 'think-gate.json').read_text())
        for change in [{'status': 'reviewing'}, {'sessionId': 'foreign'}]:
            fixture.write(self.gate / 'think-gate.json', {**data, **change})
            self.assertEqual(self.hook(self.command, cwd=self.ws).returncode, 2)
        fixture.write(self.gate / 'think-gate.json', data)
        # File-scoped implementation remains a source-review proposal, not a
        # grant to write any additional repository files.
        fixture.write(self.gate / 'think-gate.json', {**data, 'scope_paths': [str(self.a)]})
        self.assertEqual(self.hook(self.command, cwd=self.ws).returncode, 0)

if __name__ == '__main__':
    unittest.main()
