#!/usr/bin/env python3
"""Real hook queue decisions with fixed read transport, never a remote mutation."""
import importlib.util
import json
import os
import shlex
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock
import task_keyed_gates as fixture

ROOT = Path(__file__).resolve().parents[2]
SHA = '8801a13290e9a8cb72e7a2a92fc4c4e7522f954e'
CLI = 'gh pr merge 1794 --merge --match-head-commit ' + SHA
QUERY = 'mutation($id:ID!,$oid:GitObjectID!){enqueuePullRequest(input:{pullRequestId:$id,expectedHeadOid:$oid}){mergeQueueEntry{position state}}}'
OWN = CLI + ' --repo siege-analytics/siege_utilities'
GUARDS = ['git/self-review.sh', 'git/test-guard.sh', 'git/test-tracking-guard.sh', 'git/decomposition-guard.sh',
          'git/fix-shape-guard.sh', 'git/detect-ai-fingerprints.sh', 'git/survey-context.sh', 'bash/destructive-guard.sh']
GQL = "gh api graphql -f query='" + QUERY + "' -f id=PR_kwDOO94Kgc8AAAABJOmLuA -f oid=" + SHA


class Queue(unittest.TestCase):
    def setUp(self):
        self.f = fixture.Gates(); self.f.setUp(); self.addCleanup(self.f.tearDown)
        subprocess.run(['git', '-C', str(self.f.repo), 'remote', 'add', 'origin',
                        'https://github.com/siege-analytics/siege_utilities.git'], check=True, timeout=5)
        self.install = self.f.ws / 'installed'
        shutil.copytree(ROOT/'hooks', self.install/'hooks')
        (self.install/'bin').mkdir()
        shutil.copy2(ROOT/'bin/review-risk.py', self.install/'bin/review-risk.py')
        (self.install/'catalog').mkdir()
        shutil.copy2(ROOT/'catalog/review-risk-policy.json', self.install/'catalog/review-risk-policy.json')
        self.bin = self.f.ws/'bin'; self.bin.mkdir()
        self.calls = self.f.ws/'calls.jsonl'
        self.mode = self.f.ws/'mode'; self.mode.write_text('queue')
        gh = self.bin/'gh'
        gh.write_text('#!' + sys.executable + '\n' + '''import json,os,sys,time
from pathlib import Path
args=sys.argv[1:]
with open(os.environ['QUEUE_CALLS'],'a') as out: out.write(json.dumps(args)+'\\n')
mode=Path(os.environ['QUEUE_MODE']).read_text()
if mode=='hang': time.sleep(20)
if mode=='fail': sys.exit(1)
if mode=='bad': print('{'); sys.exit(0)
if mode=='huge': print('x'*1100000); sys.exit(0)
if mode=='envrepo' and (os.environ.get('GH_REPO')!='siege-analytics/siege_utilities' or '--repo' in args): sys.exit(98)
if args[:2]==['repo','view'] and args[2:]==['--json','nameWithOwner','--jq','.nameWithOwner']:
 print(os.environ.get('QUEUE_REPO','siege-analytics/siege_utilities'))
 sys.exit(0)
head='0'*40 if mode=='stale' else '8801a13290e9a8cb72e7a2a92fc4c4e7522f954e'
base='main' if mode in ('mainbase','forkmain','main-noqueue') else 'develop'
repo='siege-analytics/claude-configs-public' if mode=='otherrepo' else 'siege-analytics/siege_utilities'
# A fork PR: the head lives in a contributor fork whose name and branch look exempt.
fork=dict(headRepository=dict(nameWithOwner='contributor/develop'),headRefName='develop') if mode in ('fork','forkmain') else {}
if args[:2]==['pr','view']:
 print(json.dumps(dict(id='PR_test',number=1794,url='https://github.com/'+repo+'/pull/1794',headRefOid=head,baseRefName=base,**fork)))
elif args[:4]==['api','--hostname','github.com','graphql'] and len(args)==8 and args[4]==args[6]=='-f' and args[7].startswith('id='):
 node=args[7][3:] if mode!='othernode' else 'PR_other'
 print(json.dumps(dict(data=dict(node=dict(id=node,number=1794,baseRefName=base,headRefOid=head,repository=dict(nameWithOwner=repo),**fork)))))
elif args[:3]==['api','--hostname','github.com'] and len(args)==4 and args[3].startswith('repos/') and '/rules/branches/' in args[3]:
 print(json.dumps([] if mode in ('noqueue','main-noqueue') else [{'type':'merge_queue'}]))
elif args[3:4]==['graphql'] and args[-1]=='pr=1794' and Path(os.environ['QUEUE_MODE']+'.ready').exists():
 print(Path(os.environ['QUEUE_MODE']+'.ready').read_text())
else: sys.exit(99)
''')
        gh.chmod(0o755)
        self.env = dict(self.f.env, PATH=str(self.bin)+os.pathsep+self.f.env['PATH'], QUEUE_CALLS=str(self.calls), QUEUE_MODE=str(self.mode))
        self.audit = self.f.ws/'sessions/one/data/merge-queue-decisions.jsonl'

    def hook(self, command, code=0, cwd=None):
        payload=fixture.craft_payload(tool_name='Bash',cwd=str(cwd or self.f.repo),tool_input={'command':command})
        env = dict(self.env)
        if self.f.env.get('CCP_TASK_ID'):
            env['CCP_TASK_ID'] = self.f.env['CCP_TASK_ID']
        run=subprocess.run(['bash',str(self.install/'hooks/bash/task-mutation-guard.sh')],input=json.dumps(payload),env=env,text=True,capture_output=True,timeout=12)
        self.assertEqual(run.returncode,code,(command,run.stdout,run.stderr))
        return run

    def unavailable_helper_controls(self, content):
        helper = self.install/'hooks/lib/github-merge-queue.py'
        if content is None:
            helper.unlink()
        else:
            helper.write_text(content)
        self.hook('pwd')
        self.hook('gh issue view 1794')
        self.hook('gh issue edit 1794 --title "Existing review notes"')
        command = 'touch ' + str(self.f.repo/'local-edit.txt')
        self.hook(command)  # No Task is bound, so ordinary local work continues.
        write_payload = fixture.craft_payload(tool_name='Write', cwd=str(self.f.repo),
                                             tool_input={'file_path':str(self.f.repo/'write.txt'),
                                                         'content':'fixture', 'command':None})
        def write_check(expected):
            result = subprocess.run(['bash',str(self.install/'hooks/bash/task-mutation-guard.sh')],
                                    input=json.dumps(write_payload), env=self.env, text=True,
                                    capture_output=True, timeout=12)
            self.assertEqual(result.returncode, expected, result.stderr)
        write_check(0)
        self.f.task('own-local', self.f.repo)
        self.hook(command)
        write_check(0)
        for candidate, label in ((CLI, 'Pinned merge denied:'), (GQL, 'Queue enqueue denied:')):
            result = self.hook(candidate, 2)
            self.assertIn(label, result.stderr)
        self.assertFalse(self.calls.exists())
        self.assertFalse(self.audit.exists())

    def test_missing_helper_does_not_affect_ordinary_actions(self):
        self.unavailable_helper_controls(None)

    def test_malformed_helper_does_not_affect_ordinary_actions(self):
        self.unavailable_helper_controls('def broken(:\n')

    def test_helper_import_failure_does_not_affect_ordinary_actions(self):
        self.unavailable_helper_controls('raise ImportError("fixture missing queue dependency")\n')

    def test_cli_no_gate_requires_queue_and_audits(self):
        self.hook(CLI)
        self.hook(CLI+' --repo siege-analytics/siege_utilities')
        self.hook(CLI+' -R siege-analytics/siege_utilities')
        rows=[json.loads(x) for x in self.audit.read_text().splitlines()]
        self.assertEqual(len(rows),3)
        self.assertTrue(all(x['decision']=='allow-enqueue' and x['session']=='one' and x['head']==SHA and x['pr']==1794 and x['remote_success'] is False for x in rows))
        calls=[json.loads(x) for x in self.calls.read_text().splitlines()]
        self.assertEqual(len(calls),6)
        self.assertTrue(all(x[:2]==['pr','view'] or '/rules/branches/' in x[-1] for x in calls))

    def test_exact_graphql_variables_and_literal_verify_node_and_queue_rule(self):
        self.hook(GQL)
        literal='mutation{enqueuePullRequest(input:{pullRequestId:"PR_test",expectedHeadOid:"'+SHA+'"}){mergeQueueEntry{position state}}}'
        self.hook("gh api graphql -f query='"+literal+"'")
        calls=[json.loads(x) for x in self.calls.read_text().splitlines()]
        self.assertEqual(sum(x[:4] == ['api','--hostname','github.com','graphql'] for x in calls),2)
        self.assertEqual(sum('/rules/branches/develop' in x[-1] for x in calls),2)
        rows=[json.loads(x) for x in self.audit.read_text().splitlines()]
        self.assertEqual([x['node'] for x in rows],['PR_kwDOO94Kgc8AAAABJOmLuA','PR_test'])
        for row in rows:  # The audit names the real target, not only a node string.
            self.assertEqual((row['repository'],row['pr'],row['base'],row['form']),('siege-analytics/siege_utilities',1794,'develop','graphql'))
        self.assertTrue(all(x['remote_success'] is False for x in rows))

    def test_audit_records_server_base_repository_not_ambient_routing(self):
        self.env['GH_REPO'] = 'siege-analytics/siege_utilities'
        self.mode.write_text('otherrepo')  # The node's base repository differs from ambient routing.
        self.hook(GQL)
        rows = [json.loads(line) for line in self.audit.read_text().splitlines()]
        self.assertEqual([(row['repository'], row['pr'], row['base']) for row in rows],
                         [('siege-analytics/claude-configs-public', 1794, 'develop')])
        result = self.hook(CLI+' --repo siege-analytics/siege_utilities', 2)  # Server identity outranks the request.
        self.assertIn('PR repository mismatch', result.stderr)
        self.assertEqual(len(self.audit.read_text().splitlines()), 1)

    def test_fork_pr_uses_base_repository_and_queue_rule_not_fork_branch_name(self):
        self.mode.write_text('forkmain')  # Fork head `contributor/develop:develop`, base siege_utilities main.
        for command in (CLI, GQL):
            with self.subTest(queue_to_main=command): self.hook(command)
        self.mode.write_text('fork')  # Same fork, base siege_utilities develop.
        self.hook(GQL)
        self.hook(CLI)
        rows = [json.loads(line) for line in self.audit.read_text().splitlines()]
        self.assertEqual([(row['form'], row['repository'], row['base']) for row in rows],
                         [('cli', 'siege-analytics/siege_utilities', 'main'),
                          ('graphql', 'siege-analytics/siege_utilities', 'main'),
                          ('graphql', 'siege-analytics/siege_utilities', 'develop'),
                          ('cli', 'siege-analytics/siege_utilities', 'develop')])
        self.assertFalse(any('contributor' in json.dumps(row) for row in rows))

    def test_shell_escapes_cannot_change_validated_literal_bytes(self):
        node = 'PR_kwDO\\u004f94Kgc8AAAABJOmLuA'
        double = 'gh api graphql -f query="mutation{enqueuePullRequest(input:{pullRequestId:\\"' + node + '\\",expectedHeadOid:\\"' + SHA + '\\"}){mergeQueueEntry{position state}}}"'
        mixed = "gh api graphql -f query='mutation{enqueuePullRequest(input:{pullRequestId:\"PR_kwDO'\"\\u004f\"'94Kgc8AAAABJOmLuA\",expectedHeadOid:\"" + SHA + "\"}){mergeQueueEntry{position state}}}'"
        for command in (double, mixed):
            with self.subTest(command=command):
                self.hook(command, 2)
        self.assertFalse(self.audit.exists())

    def helper(self):
        spec = importlib.util.spec_from_file_location('queue_policy', self.install/'hooks/lib/github-merge-queue.py')
        sys.path.insert(0, str(self.install/'hooks/lib')); self.addCleanup(sys.path.remove, str(self.install/'hooks/lib'))
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        return module

    def test_unreadable_proof_is_typed_and_only_cli_falls_back(self):
        queue = self.helper()
        cli = queue.parse(CLI); graphql = queue.parse(GQL)
        with mock.patch.dict(os.environ, self.env, clear=True):
            for mode in ['fail', 'bad']:
                self.mode.write_text(mode)
                with self.subTest(mode=mode):
                    with self.assertRaises(queue.ProofUnavailable):
                        queue._verify(cli, str(self.f.repo))
                    self.assertIsNone(queue.verify(cli, str(self.f.repo)))
                    with self.assertRaises(ValueError):
                        queue.verify(graphql, str(self.f.repo))
            self.mode.write_text('stale')  # A readable mismatch is not an unreadable proof.
            with self.assertRaises(ValueError) as caught:
                queue.verify(cli, str(self.f.repo))
            self.assertNotIsInstance(caught.exception, queue.ProofUnavailable)

    def test_queue_bases_are_exempt_only_when_queue_is_required(self):
        policy = self.helper()
        self.assertEqual(policy.QUEUE_EXEMPT_BASES, ('develop', 'main'))
        self.mode.write_text('mainbase')
        for command in (CLI, GQL):
            with self.subTest(queue_to_main=command): self.hook(command)
        rows = [json.loads(line) for line in self.audit.read_text().splitlines()]
        self.assertEqual([(row['form'], row['base']) for row in rows], [('cli', 'main'), ('graphql', 'main')])

        self.audit.unlink()
        self.mode.write_text('main-noqueue')
        self.hook(CLI, 2)  # No queue: CLI returns to the ordinary task path.
        self.hook(GQL, 2)  # No ordinary GraphQL path exists.
        self.assertFalse(self.audit.exists())
        self.f.task('own-local', self.f.repo)
        self.hook(CLI)  # Ordinary scoped merge still works when the task owns it.
        predicate = subprocess.run([sys.executable, str(self.install/'hooks/lib/github-merge-queue.py'),
                                    '--queue-required', CLI, str(self.f.repo)], env=self.env, capture_output=True, timeout=10)
        self.assertNotEqual(predicate.returncode, 0)
        self.hook(GQL, 2)  # The ordinary path does not model GraphQL.
        self.assertFalse(self.audit.exists())

    def test_graphql_lookup_failure_or_mismatch_is_not_exempt(self):
        self.f.task('own-local', self.f.repo)
        for mode in ['fail', 'bad', 'huge', 'hang', 'stale', 'othernode']:
            self.mode.write_text(mode)
            with self.subTest(mode=mode): self.hook(GQL, 2)
        self.assertFalse(self.audit.exists())

    def test_cli_proof_read_failure_keeps_task_scope_without_exemption(self):
        for mode in ['fail', 'bad', 'huge', 'hang']:
            self.mode.write_text(mode)
            with self.subTest(no_gate=mode): self.hook(CLI, 2)
        self.f.task('own-local', self.f.repo)
        for mode in ['fail', 'bad', 'huge', 'hang']:
            self.mode.write_text(mode)
            with self.subTest(owned=mode): self.hook(CLI)
        self.mode.write_text('fail')
        predicate = subprocess.run([sys.executable, str(self.install/'hooks/lib/github-merge-queue.py'),
                                    '--queue-required', CLI, str(self.f.repo)], env=self.env, capture_output=True, timeout=10)
        self.assertNotEqual(predicate.returncode, 0)  # Guards still run every local check.
        self.mode.write_text('queue')
        self.env['GH_HOST'] = 'github.example'
        self.hook(CLI, 2)
        self.hook(GQL, 2)
        self.mode.write_text('stale')
        del self.env['GH_HOST']
        result = self.hook(CLI, 2)  # A real mismatch still denies, even with a task.
        self.assertIn('Pinned merge denied:', result.stderr)
        self.assertFalse(self.audit.exists())

    def test_repository_environment_routes_cli_without_a_local_repository(self):
        with tempfile.TemporaryDirectory(prefix='queue-cwd-') as folder:
            outside = Path(folder).resolve()
            probe = subprocess.run(['git', '-C', str(outside), 'rev-parse', '--is-inside-work-tree'],
                                   capture_output=True, text=True, timeout=10)
            self.assertNotEqual(probe.returncode, 0)
            self.env['GH_REPO'] = 'siege-analytics/siege_utilities'
            self.mode.write_text('envrepo')
            self.hook(CLI, cwd=outside)
            self.hook(GQL, cwd=outside)
            calls = [json.loads(line) for line in self.calls.read_text().splitlines()]
            self.assertEqual(len(calls), 4)  # CLI identity/rules and GraphQL node/rules lookups.
            self.assertNotIn('--repo', calls[0])
            self.assertEqual(calls[1][-1], 'repos/siege-analytics/siege_utilities/rules/branches/develop')
            self.assertEqual(calls[2][-1], 'id=PR_kwDOO94Kgc8AAAABJOmLuA')
            self.assertEqual(calls[3][-1], 'repos/siege-analytics/siege_utilities/rules/branches/develop')
            rows = [json.loads(line) for line in self.audit.read_text().splitlines()]
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]['repository'], 'siege-analytics/siege_utilities')
            self.assertEqual(rows[1]['node'], 'PR_kwDOO94Kgc8AAAABJOmLuA')
            self.assertEqual(rows[1]['repository'], 'siege-analytics/siege_utilities')
            self.env['GH_HOST'] = 'github.example'
            self.hook(GQL, 2, cwd=outside)
            self.assertEqual(len(self.audit.read_text().splitlines()), 2)

    def test_bad_merge_flags_and_composition_never_borrow_local_gate(self):
        self.f.task('local-review',self.f.repo)
        bad=[CLI+' --admin --admin',CLI+' --admin --auto',CLI.replace(SHA,'8801'),CLI.replace(SHA,'z'*40),'timeout 5 '+CLI,'bash -c '+repr(CLI),'env '+CLI,'gh api -X PUT repos/siege-analytics/siege_utilities/pulls/1794/merge']
        for command in bad:
            with self.subTest(command=command): self.hook(command,2)
        self.assertFalse(self.audit.exists())

    def test_unpinned_merge_is_scoped_not_queue_permission(self):
        command = 'gh pr merge 1794 --merge'
        self.hook(command, 2)  # No task gate: no universal allowance.
        classified = subprocess.run([sys.executable, str(self.install/'hooks/lib/github-merge-queue.py'), '--classify', command],
                                    env=self.env, capture_output=True, timeout=5)
        self.assertNotEqual(classified.returncode, 0)
        self.assertFalse(self.audit.exists())
        self.f.task('own-local', self.f.repo)
        self.hook(command)
        self.assertFalse(self.audit.exists())
        self.hook(CLI.replace('--match-head-commit ', '--match-head-commit='))
        self.assertFalse(self.audit.exists())

    def test_pinned_admin_override_uses_task_scope_without_queue_exemption(self):
        command = CLI + ' --admin'
        self.hook(command, 2)  # The pin alone never replaces an owned task.
        self.assertEqual(self.merge_refusal(command).returncode, 0)
        classified = subprocess.run([sys.executable, str(self.install/'hooks/lib/github-merge-queue.py'),
                                     '--classify', command], env=self.env, capture_output=True, timeout=5)
        self.assertEqual(classified.returncode, 0)
        pinned_head = subprocess.run([sys.executable, str(self.install/'hooks/lib/github-merge-queue.py'),
                                      '--pinned-head', command], env=self.env, capture_output=True, text=True, timeout=5)
        self.assertEqual(pinned_head.stdout.strip(), SHA)
        queue = subprocess.run([sys.executable, str(self.install/'hooks/lib/github-merge-queue.py'),
                                '--queue-required', command, str(self.f.repo)], env=self.env,
                               capture_output=True, timeout=5)
        self.assertNotEqual(queue.returncode, 0)  # --admin is not a queue exemption.
        self.f.task('own-local', self.f.repo)
        self.hook(command)
        self.assertFalse(self.audit.exists())  # Ordinary task gate; no queue admission record.
        # The destructive guard admits only the exact pinned form from the
        # checkout whose origin matches gh's resolved repository. UMG still
        # owns the task scope and publication evidence.
        self.assertEqual(self.guard(command).returncode, 0)
        mismatched_repo = dict(self.env, QUEUE_REPO='someone-else/another-repo')
        self.assertEqual(self.guard(command, mismatched_repo).returncode, 2)
        self.env['QUEUE_REPO'] = 'someone-else/another-repo'
        self.hook(command, 2)  # GitHub CLI's default must resolve to checkout origin.
        self.env.pop('QUEUE_REPO')
        self.env['GH_REPO'] = 'someone-else/another-repo'
        self.hook(command, 2)
        self.env.pop('GH_REPO')
        self.env['GH_HOST'] = 'github.example'
        self.hook(command, 2)
        self.env.pop('GH_HOST')
        self.mode.write_text('fail')
        self.hook(command, 2)  # Unavailable GitHub repo resolution fails closed.
        self.mode.write_text('queue')

    def test_admin_repository_resolution_subprocess_failure_is_explicit(self):
        helper = self.install/'hooks/lib/github-merge-queue.py'
        spec = importlib.util.spec_from_file_location('admin_repo_resolution_test', helper)
        queue = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(queue)
        remote = mock.Mock(stdout='https://github.com/siege-analytics/siege_utilities.git\n')
        failure = subprocess.CalledProcessError(1, ['gh', 'repo', 'view'])
        with mock.patch('subprocess.run', side_effect=[remote, failure]):
            with self.assertRaises(subprocess.SubprocessError):
                queue.verify_admin_checkout({'form': 'admin'}, self.f.repo)

    def test_literal_task_binding_preserves_pinned_merge_classification(self):
        helper = self.install/'hooks/lib/github-merge-queue.py'
        bound = "CCP_TASK_ID='siege-analytics/siege_utilities#1207' " + CLI
        valid = subprocess.run([sys.executable,str(helper),'--classify',bound],
                               env=self.env,capture_output=True,timeout=5)
        self.assertEqual(valid.returncode,0,valid.stdout+valid.stderr)
        pin = subprocess.run([sys.executable,str(helper),'--pinned-head',bound],
                             env=self.env,capture_output=True,text=True,timeout=5)
        self.assertEqual(pin.stdout.strip(),SHA)
        self.mode.write_text('main-noqueue')
        queue = subprocess.run([sys.executable,str(helper),'--queue-required',bound,str(self.f.repo)],
                               env=self.env,capture_output=True,timeout=5)
        self.assertNotEqual(queue.returncode,0,queue.stdout+queue.stderr)
        self.hook(bound,2)  # Classification alone grants no Task permission.
        for command in ["'CCP_TASK_ID=siege-analytics/siege_utilities#1207' " + CLI,
                        r'CCP_TASK_ID\=fixture ' + CLI, 'CCP_TASK_ID= '+CLI,
                        'CCP_TASK_ID=x CCP_TASK_ID=y '+CLI,
                        bound+' && gh pr close 1', bound+' --admin',
                        'CCP_TASK_ID=x '+GQL]:
            with self.subTest(command=command):
                result = subprocess.run([sys.executable,str(helper),'--classify',command],
                                        env=self.env,capture_output=True,timeout=5)
                self.assertNotEqual(result.returncode,0,result.stdout+result.stderr)

    def test_literal_pinned_merge_uses_exact_bound_task_worktree(self):
        helper = self.install/'hooks/lib/github-merge-queue.py'
        implicit = f'cd {shlex.quote(str(self.f.repo))} && CCP_TASK_ID=own-local ' + CLI
        bound = implicit+' --repo siege-analytics/siege_utilities'
        self.hook(bound, 2, cwd=self.f.ws)
        self.f.task('own-local', self.f.repo)
        unsupported = self.hook(bound.replace('--merge', '--squash'), 2, cwd=self.f.ws)
        self.assertIn('unsupported pinned merge command', unsupported.stderr)
        self.assertNotIn('exact physical bound Task worktree', unsupported.stderr)
        wrong_root = self.hook(bound.replace(str(self.f.repo), str(self.f.ws)), 2, cwd=self.f.ws)
        self.assertIn('exact physical bound Task worktree', wrong_root.stderr)
        for mode in ('noqueue', 'main-noqueue', 'mainbase'):
            with self.subTest(mode=mode):
                self.mode.write_text(mode)
                self.hook(bound, cwd=self.f.ws)
                queue = subprocess.run([sys.executable, str(helper), '--queue-required', bound, str(self.f.ws)],
                                       env=self.env, capture_output=True, timeout=5)
                self.assertNotEqual(queue.returncode, 0)
        self.assertFalse(self.audit.exists())
        alias = self.f.ws/'alias'
        alias.symlink_to(self.f.repo, target_is_directory=True)
        for invalid in (bound.replace(str(self.f.repo), str(self.f.repo/'a')),
                        bound.replace(str(self.f.repo), str(alias)),
                        bound.replace(str(self.f.repo), str(self.f.ws)),
                        bound.replace('CCP_TASK_ID=own-local ', ''),
                        bound.replace('siege-analytics/siege_utilities','siege-analytics/other'),
                        bound+' && gh pr close 1', bound+' --admin',
                        bound.replace(SHA, 'bad')):
            with self.subTest(invalid=invalid):
                self.hook(invalid, 2, cwd=self.f.ws)
        foreign = self.f.ws/'foreign'
        subprocess.run(['git', 'init', '-q', str(foreign)], check=True, timeout=5)
        subprocess.run(['git', '-C', str(foreign), 'remote', 'add', 'origin',
                        'https://github.com/siege-analytics/other.git'], check=True, timeout=5)
        foreign_target = bound.replace('siege-analytics/siege_utilities','siege-analytics/other')
        subprocess.run(['git', '-C', str(self.f.repo), 'remote', 'add', 'foreign',
                        'https://github.com/siege-analytics/other.git'], check=True, timeout=5)
        subprocess.run(['git', '-C', str(self.f.repo), 'config', 'remote.foreign.gh-resolved', 'base'],
                       check=True, timeout=5)
        self.hook(implicit, 2, cwd=self.f.ws)
        self.hook(bound, cwd=self.f.ws)
        for separator in ('\v', '\f', '\u00a0'):
            with self.subTest(separator=repr(separator)):
                malformed = bound.replace('cd ', 'cd'+separator, 1)
                self.hook(malformed, 2, cwd=self.f.repo)
                result = subprocess.run([sys.executable, str(helper), '--classify', malformed],
                                        env=self.env, capture_output=True, timeout=5)
                self.assertNotEqual(result.returncode, 0)
        for redirects in ({'GIT_DIR':str(foreign/'.git'), 'GIT_WORK_TREE':str(self.f.repo)},
                          {'GIT_CONFIG_COUNT':'1', 'GIT_CONFIG_KEY_0':'remote.origin.url',
                           'GIT_CONFIG_VALUE_0':'https://github.com/siege-analytics/other.git'}):
            with self.subTest(redirects=redirects), mock.patch.dict(self.env, redirects):
                self.hook(foreign_target, 2, cwd=self.f.ws)
                self.hook(bound, 2, cwd=self.f.ws)
        credential = {'GIT_CONFIG_COUNT':'1',
                      'GIT_CONFIG_KEY_0':'credential.https://github.com.helper',
                      'GIT_CONFIG_VALUE_0':'!gh auth git-credential'}
        with mock.patch.dict(self.env, credential):
            self.mode.write_text('main-noqueue')
            self.hook(bound, cwd=self.f.ws)
            self.hook(foreign_target, 2, cwd=self.f.ws)
        for redirect in ({'GIT_DIR':str(foreign/'.git')},
                         {'GIT_CONFIG_PARAMETERS':"'remote.origin.url=https://github.com/siege-analytics/other.git'"},
                         {'GIT_CONFIG_COUNT':'2', 'GIT_CONFIG_KEY_1':'remote.origin.url',
                          'GIT_CONFIG_VALUE_1':'https://github.com/siege-analytics/other.git'},
                         {'GIT_CONFIG_COUNT':'2'}, {'GIT_CONFIG_KEY_1':'credential.helper'},
                         {'GIT_CONFIG_VALUE_0':'!sh -c true'},
                         {'GIT_CONFIG_VALUE_0':'!gh auth git-credential; true'},
                         {'GIT_CONFIG_VALUE_0':'/tmp/unknown-helper'},
                         {'GIT_CONFIG_VALUE_0':''}):
            with self.subTest(redirect=redirect), mock.patch.dict(self.env, {**credential, **redirect}):
                self.hook(bound, 2, cwd=self.f.ws)
        original = helper.read_bytes()
        try:
            for failure in ('OSError', 'ValueError', 'TypeError', 'KeyError', 'ImportError',
                            'SyntaxError', 'subprocess.SubprocessError'):
                with self.subTest(failure=failure):
                    helper.write_text(f'import subprocess\ndef parse(command):\n    raise {failure}("fixture")\n')
                    result = self.hook(bound, 2, cwd=self.f.ws)
                    self.assertIn('literal pinned merge Task worktree proof failed', result.stderr)
        finally:
            helper.write_bytes(original)

    def test_attached_equals_repository_selector_is_normalized(self):
        helper = self.install/'hooks/lib/github-merge-queue.py'
        for command in (CLI.replace('gh pr', 'gh -R=siege-analytics/siege_utilities pr'),
                        CLI + ' -R=siege-analytics/siege_utilities'):
            with self.subTest(command=command):
                result = subprocess.run([sys.executable,str(helper),'--classify',command],
                                        env=self.env,capture_output=True,timeout=5)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_nonqueue_pinned_merges_require_matching_local_head_and_keep_other_guards(self):
        review = self.f.repo/'plans'/'local-review.md'; review.parent.mkdir()
        review.write_text('## Assumptions\nGoal source: authorized fixture\nRead exact source and target.\n'
                          '## Test plan\nFocused fixture passed.\n## Findings\nNone.\n'
                          '## Independent review\nSeparate reviewer inspected exact local commit.\n')
        (self.f.repo/'tracked.txt').write_text('local commit B with valid review evidence\n')
        subprocess.run(['git','-C',str(self.f.repo),'-c','core.hooksPath=/dev/null','-c','user.name=Fixture',
                        '-c','user.email=fixture@example.invalid','add','tracked.txt','plans/local-review.md'],check=True,timeout=5)
        subprocess.run(['git','-C',str(self.f.repo),'-c','core.hooksPath=/dev/null','-c','user.name=Fixture',
                        '-c','user.email=fixture@example.invalid','commit','-qm','fix: locally reviewed commit B #1794\n\n'
                        'Review-Tier: C\nSelf-Review: focused fixture\nSelf-Review-Source: plans/local-review.md\n'
                        'Hostile-Review: plans/local-review.md'],check=True,timeout=5)
        (self.f.repo/'.gitignore').write_text('tests/\n')
        tests = self.f.repo/'tests'; tests.mkdir(); (tests/'test_ignored.py').write_text('assert True\n')
        self.mode.write_text('noqueue')
        global_repo_cli = 'gh --repo=siege-analytics/siege_utilities pr merge 1794 --merge --match-head-commit ' + SHA
        valid = [CLI, CLI+' --auto', CLI.replace(' --merge',''),
                 CLI.replace('--merge','--squash'), CLI.replace('--merge','--rebase'),
                 CLI+' --delete-branch', CLI+' --body "--admin"',
                 CLI.replace('--match-head-commit ', '--match-head-commit=')]
        invalid = [CLI+' --merge',
                   CLI+' --repo siege-analytics/siege_utilities --repo siege-analytics/siege_utilities',
                   CLI+' && touch '+str(self.f.repo/'owned.txt'),
                   CLI+' > '+str(self.f.repo/'output.txt')]
        for command in [*valid, *invalid]:
            with self.subTest(no_gate=command): self.hook(command,2)
        self.f.task('own-local',self.f.repo)
        for command in valid:
            with self.subTest(owned=command):
                self.hook(command)
                predicate = subprocess.run([sys.executable,str(self.install/'hooks/lib/github-merge-queue.py'),
                                            '--queue-required',command,str(self.f.repo)],env=self.env,
                                           capture_output=True,timeout=5)
                self.assertNotEqual(predicate.returncode,0)
                for guard in ['git/self-review.sh','git/test-tracking-guard.sh']:
                    payload = fixture.craft_payload(tool_name='Bash',cwd=str(self.f.repo),tool_input={'command':command})
                    run = subprocess.run(['bash',str(self.install/'hooks'/guard)],input=json.dumps(payload),
                                         env=self.env,cwd=self.f.repo,text=True,capture_output=True,timeout=12)
                    # Even valid evidence on local commit B cannot be used to
                    # publish pinned remote commit A. Queue admission remains
                    # separate; the task scope and test-tracking guard still run.
                    expected = 2
                    self.assertEqual(run.returncode,expected,(guard,command,run.stdout,run.stderr))
                    if guard == 'git/self-review.sh' and command == CLI:
                        self.assertIn('against its pinned PR head',run.stderr)
        for command in invalid:
            with self.subTest(malformed_or_composed=command): self.hook(command,2)
        head = subprocess.run(['git', '-C', str(self.f.repo), 'rev-parse', 'HEAD'],
                              check=True, capture_output=True, text=True, timeout=5).stdout.strip()
        admin_command = f'gh pr merge 1794 --merge --match-head-commit {head} --admin'
        self.hook(admin_command)
        payload = fixture.craft_payload(tool_name='Bash', cwd=str(self.f.repo),
                                        tool_input={'command': admin_command})
        review_guard = subprocess.run(['bash', str(self.install/'hooks/git/self-review.sh')],
                                       input=json.dumps(payload), env=self.env, cwd=self.f.repo,
                                       text=True, capture_output=True, timeout=12)
        self.assertEqual(review_guard.returncode, 0, (review_guard.stdout, review_guard.stderr))
        bound = f'cd {shlex.quote(str(self.f.repo))} && CCP_TASK_ID=own-local ' + CLI.replace(SHA, head) + ' --repo siege-analytics/siege_utilities'
        self.hook(bound, cwd=self.f.ws)
        payload = fixture.craft_payload(tool_name='Bash', cwd=str(self.f.ws), tool_input={'command':bound})
        review_guard = subprocess.run(['bash', str(self.install/'hooks/git/self-review.sh')],
                                      input=json.dumps(payload), env=self.env, cwd=self.f.ws,
                                      text=True, capture_output=True, timeout=12)
        self.assertEqual(review_guard.returncode, 0, (review_guard.stdout, review_guard.stderr))
        self.hook(global_repo_cli)
        payload = fixture.craft_payload(tool_name='Bash',cwd=str(self.f.repo),tool_input={'command':global_repo_cli})
        run = subprocess.run(['bash',str(self.install/'hooks/git/self-review.sh')],input=json.dumps(payload),
                             env=self.env,cwd=self.f.repo,text=True,capture_output=True,timeout=12)
        self.assertEqual(run.returncode,2,(global_repo_cli,run.stdout,run.stderr))
        self.assertIn('against its pinned PR head',run.stderr)
        self.hook(CLI+' && touch '+str(self.f.ws/'outside-owned-task.txt'),2)
        self.hook(CLI.replace(SHA,'bad'),2)
        self.hook(CLI+' --admin')  # Exact pinned admin form uses task scope, not queue exemption.
        self.assertFalse(self.audit.exists())

    def test_composed_admin_merge_cannot_borrow_task_scope(self):
        self.f.task('own-local',self.f.repo)
        for command in ['gh pr merge 1 --merge && gh pr merge 2 --admin',
                        CLI+' > '+str(self.f.repo/'log')+' && gh pr merge 2 --admin',
                        CLI+' && gh pr merge 2 > '+str(self.f.repo/'log')+' --admin']:
            with self.subTest(command=command):
                result = self.hook(command,2)
                self.assertIn('admin bypass is not supported',result.stderr)
                predicate = subprocess.run([sys.executable,str(self.install/'hooks/lib/github-merge-queue.py'),
                                            '--queue-required',command,str(self.f.repo)],env=self.env,
                                           capture_output=True,timeout=5)
                self.assertNotEqual(predicate.returncode,0)
        self.assertFalse(self.calls.exists())
        self.assertFalse(self.audit.exists())

    def test_admin_words_in_body_and_echo_remain_ordinary_data(self):
        self.mode.write_text('noqueue')
        self.f.task('own-local',self.f.repo)
        for command in [CLI+' --body "--admin"', CLI+' && echo --admin',
                        CLI+' && printf %s "gh pr merge 2 --admin"']:
            with self.subTest(command=command):
                self.hook(command)
                predicate = subprocess.run([sys.executable,str(self.install/'hooks/lib/github-merge-queue.py'),
                                            '--queue-required',command,str(self.f.repo)],env=self.env,
                                           capture_output=True,timeout=5)
                self.assertNotEqual(predicate.returncode,0)
        self.assertFalse(self.audit.exists())

    # #1207 AC3, #1371, #1372: one row per spelling class. Classification only;
    # the fixture gh never merges and these rows never reach it.
    ADMIN_SPELLINGS = [
        'gh pr merge 5 --admin', 'gh pr merge 5 --admin -R o/r',
        'gh --repo=o/r pr merge 1794 --merge --match-head-commit ' + SHA + ' --admin',
        'gh pr merge 1794 --merge --match-head-commit ' + SHA + ' --admin --repo=o/r',
        '(gh pr merge 5 --admin)', '{ gh pr merge 5 --admin; }',
        'gh -R o/r pr merge 5 --admin', 'gh --repo=o/r pr merge 5 --admin',
        'gh pr -R o/r merge 5 --admin', 'gh pr -Ro/r merge 5 --admin',
        'gh pr --repo=o/r merge 5 --admin', 'gh -Ro/r pr -R o/r merge 5 --admin',
        'gh pr merge 5 -sb -t --admin', 'gh pr merge 5 -sA -t --admin',
        'gh pr merge 5 -dt -b --admin', 'gh pr merge 5 -mF -t --admin',
        'gh pr merge 5 -sb x --admin', 'gh pr merge 5 --admin=true',
        'gh pr merge 5 --body -- --admin', "gh pr merge 5 --ad'min'",
        'GH pr merge 5 --admin', '/opt/homebrew/bin/gh pr merge 5 --admin',
        'GH_REPO=o/r gh pr merge 5 --admin', 'gh --admin=true pr merge 5',
        'gh pr --admin=true merge 5', 'env gh pr merge 5 --admin',
        'timeout 5 gh -R o/r pr merge 5 --admin', 'command gh pr merge 5 --admin',
        'true && gh -R o/r pr merge 5 --admin', 'true & gh pr -R o/r merge 5 --admin',
        'echo y | gh pr merge 5 --admin', 'true\ngh pr -Ro/r merge 5 --admin',
        'gh pr merge 5 --adm?n', 'gh pr merge 5 *', 'gh pr merge 5 --body *',
        'gh pr merge 5 $(printf -- --admin)', 'gh pr merge 5 --{admin,squash}',
        "bash -c 'gh pr merge 5 --admin'", "sh -lc 'gh -R o/r pr merge 5 --admin'",
        'eval gh pr merge 5 --admin', 'echo 5 | xargs gh pr merge',
        "echo 'pr merge 5 --admin' | xargs gh",
    ]
    # gh reads these --admin words as option data, or the command is no admin merge.
    ADMIN_DATA = [CLI + ' --body "--admin"', CLI + ' -b --admin', CLI + ' -sb --admin', CLI + ' --subject=--admin',
                  CLI + ' -t --admin', CLI + ' && echo --admin', CLI + ' && printf %s "gh pr merge 2 --admin"',
                  'gh -R siege-analytics/siege_utilities pr merge 1794 --squash',
                  'gh pr -R siege-analytics/siege_utilities merge 1794']
    ORDINARY = ['pwd', 'git merge main', 'gh pr view 5', 'gh issue view 1347 -R o/r', 'gh pr list --search merge',
                'git commit -m "refuse --admin"', 'grep -e gh -e --admin hooks', 'gh issue comment 5 --body --admin',
                'find . -name gh', 'command -v gh', 'git -C ../gh merge main', 'gh search issues alias set',
                'bash hooks/_test/github_merge_queue.test.sh', 'time gh pr view 5', 'echo 5 | xargs gh issue view',
                "gh alias list", "alias ll='ls -l'", 'alias high=ls', 'gh pr view 5 --json mergeable && bash run.sh',
                'timeout 10 gh auth status', 'watch gh status', 'sudo gh secret list', 'python3 -B -m py_compile x.py',
                'git diff | python3 -c "print(1)"', 'python3 -c "from django.contrib import admin; print(1)"',
                """node -e "require('./admin')" """, 'cat notes.txt | python3 parse.py',
                "cat notes.txt | awk '{print $1}'", 'ls | python3 -m json.tool', "git log | perl -ne 'print'",
                'cat notes.txt | bash scripts/check.sh', 'ssh cyberpower bash -s < README.md',
                'ls /tmp/wt-admin-refusal/hooks | grep "test.sh$"']

    def merge_refusal(self, command):
        return subprocess.run([sys.executable, str(self.install/'hooks/lib/github-merge-queue.py'), '--merge-refusal', command],
                              env=self.env, capture_output=True, text=True, timeout=5)

    def guard(self, command, env=None):
        payload = fixture.craft_payload(tool_name='Bash', cwd=str(self.f.repo), tool_input={'command': command})
        return subprocess.run(['bash', str(self.install/'hooks/bash/destructive-guard.sh')], input=json.dumps(payload),
                              env=env or self.env, cwd=self.f.repo, text=True, capture_output=True, timeout=12)

    REVIEW_ADMIN = [
        "flock merge.lock -c 'true; gh pr merge 5 --admin'",
        "flock -c 'true && gh pr merge 5 --admin' merge.lock",
        "script -c 'true; gh pr merge 5 --admin'",
        "watch 'true; gh pr merge 5 --admin'",
        'if gh pr merge 5 --admin; then :; fi',
        'if sudo gh pr merge 5 --admin; then :; fi',
        "GH_REPO='o/r' gh pr merge 5 --admin",
        'GH_REPO="o/r" gh pr merge 5 --admin',
        "if GH_REPO='o/r' gh pr merge 5 --admin; then :; fi",
        'while gh pr merge 5 --admin; do :; done',
        '! gh pr merge 5 --admin',
        'coproc gh pr merge 5 --admin',
        r"env -S 'gh\_pr\_merge\_5\_--admin'",
        "flock merge.lock -c " + shlex.quote(r"env -S 'gh\_pr\_merge\_5\_--admin'"),
        r"env -S 'gh pr merge 5 --admin\c ignored'",
        "env -S '" + chr(36) + "{EMPTY} gh pr merge 5 --admin'",
        "env -S '" + chr(36) + "{PROGRAM} pr merge 5 --admin'",
        "env -S " + shlex.quote('gh -R' + chr(36) + '{EMPTY} o/r pr merge 5 --admin'),
        "env -S " + shlex.quote('gh -b' + chr(36) + '{EMPTY} note pr merge 5 --admin'),
        "env -S " + shlex.quote('gh -dmF' + chr(36) + '{EMPTY} note pr merge 5 --admin'),
        "env -S " + shlex.quote('gh pr merge 5 ' + chr(36) + '{FLAG} --admin'),
        "env -S " + shlex.quote('gh pr merge 5 --admin=false ' + chr(36) + '{FLAG}'),
        "env -S " + shlex.quote('gh "' + chr(36) + '{GROUP}" merge 5 --admin'),
        "env -S " + shlex.quote('gh pr "' + chr(36) + '{VERB}" 5 --admin'),
        "env -S " + shlex.quote('gh "' + chr(36) + '{GROUP}" "' + chr(36) + '{VERB}" 5 --admin'),
        "env -S " + shlex.quote('gh ' + chr(36) + '{EMPTY} pr merge 5 --admin'),
        "env -S " + shlex.quote('gh pr ' + chr(36) + '{EMPTY} merge 5 --admin'),
        "env -S " + shlex.quote('gh --repo ' + chr(36) + '{EMPTY} o/r pr merge 5 --admin'),
        "env -S " + shlex.quote('gh --body ' + chr(36) + '{EMPTY} title pr merge 5 --admin'),
        "env -S " + shlex.quote('gh --admin -- "' + chr(36) + '{GROUP}" merge 5'),
        "env -S '" + chr(36) + "{PROGRAM} -R owner/repo pr merge 5 --admin'",
        "env -S '" + chr(36) + "{PROGRAM} --repo=owner/repo pr merge 5 --admin'",
        "env -S '" + chr(36) + "{PROGRAM} pr -R owner/repo merge 5 --admin'",
        "env -S '" + chr(36) + "{EMPTY} sudo gh pr merge 5 --admin'",
        r'find . -exec true \; -exec gh pr merge 5 --admin \;',
        r'find . -exec true {} + -execdir gh pr merge 5 --admin \;',
        r"find . -exec true \; -ok sh -c 'true; gh pr merge 5 --admin' \;",
        "env -S 'sh -c' 'true; gh pr merge 5 --admin'",
        "env -S 'GH_REPO=o/r gh pr merge 5 --admin'",
        "env -S '--ignore-environment gh pr merge 5 --admin'",
    ]
    REVIEW_DATA = [
        "'if' gh pr merge 5 --admin", r'\if gh pr merge 5 --admin',
        'command if gh pr merge 5 --admin',
        "'coproc' gh pr merge 5 --admin",
        r'\coproc gh pr merge 5 --admin',
        'echo coproc gh pr merge 5 --admin',
        r"env -S 'gh\_pr\_merge\_5\_--body\_--admin'",
        r"env -S 'gh\_pr\_merge\_5\_--admin=false'",
        r"env -S 'printf\_%s\_gh\_pr\_merge\_5\_--admin'",
        "env -S 'printf %s " + chr(36) + "{EMPTY} gh pr merge 5 --admin'",
        "env -S 'gh pr merge 5 --body " + chr(36) + "{WORDS}'",
        "env -S " + shlex.quote('gh pr merge 5 ' + chr(36) + '{FLAG} --admin=false'),
        "env -S " + shlex.quote('gh pr merge 5 --admin --help=' + chr(36) + '{PREFIX}true'),
        "env -S " + shlex.quote('gh pr merge 5 --admin --help=true' + chr(36) + '{SUFFIX}'),
        "env -S " + shlex.quote('gh pr merge 5 --admin=' + chr(36) + '{PREFIX}false'),
        "env -S " + shlex.quote('gh -R' + chr(36) + '{EMPTY} o/r pr merge 5'),
        "env -S " + shlex.quote('gh -b' + chr(36) + '{EMPTY} note pr merge 5'),
        "env -S " + shlex.quote('gh pr merge 5 --body=' + chr(36) + '{WORDS}'),
        "env -S " + shlex.quote('gh pr merge 5 -b' + chr(36) + '{WORDS}'),
        "env -S " + shlex.quote('gh pr merge 5 --body-file=' + chr(36) + '{PATH}'),
        "env -S " + shlex.quote('gh pr merge 5 --repo=' + chr(36) + '{REPO}'),
        "env -S " + shlex.quote('gh pr merge 5 -R' + chr(36) + '{REPO}'),
        "env -S " + shlex.quote('gh pr merge 5 --help=' + chr(36) + '{HELP}'),
        "env -S " + shlex.quote('gh pr merge 5 --body "' + chr(36) + '{WORDS}"'),
        "flock merge.lock -c " + shlex.quote("env -S 'gh pr merge 5 --body " + chr(36) + "{WORDS}'"),
        "env -S '" + chr(36) + "{PREFIX}printf pr merge 5 --admin'",
        "env -S '" + chr(36) + "{PREFIX}/printf pr merge 5 --admin'",
        "env -S " + shlex.quote('"' + chr(36) + '{EMPTY}" gh pr merge 5 --admin'),
        "env -S " + shlex.quote(r'"gh\_pr\_merge\_5\_--admin"'),
        "env -S " + shlex.quote(r"'gh\_pr\_merge\_5\_--admin'"),
        r"env -S 'gh\\_pr\_merge\_5\_--admin'",
        "'GH_REPO=o/r' gh pr merge 5 --admin",
        "'GH_REPO'=o/r gh pr merge 5 --admin",
        r'GH_REPO\=o/r gh pr merge 5 --admin',
        "env -S 'true; gh pr merge 5 --admin'",
        "env -S 'if gh pr merge 5 --admin'",
        "watch -x printf %s 'gh pr merge 5 --admin'",
        "flock merge.lock -c 'printf %s \"gh pr merge 5 --admin\"'",
        "script -c 'printf %s \"gh pr merge 5 --admin\"'",
        r'find . -exec printf %s "gh pr merge 5 --admin" \;',
        r'find . -exec if gh pr merge 5 --admin \;',
        r'find . -name -exec gh pr merge 5 --admin \;',
        r'find . -printf -exec gh pr merge 5 --admin \;',
    ]

    def test_gnu_symbolic_word_matcher_preserves_literal_and_newline_semantics(self):
        import itertools
        import re
        spec = importlib.util.spec_from_file_location('env_match_fixture_actions', ROOT/'hooks/lib/task_actions.py')
        actions = importlib.util.module_from_spec(spec); spec.loader.exec_module(actions)
        marker = actions._ENV_DYNAMIC_WORD
        parts = ('', 'a', 'b', '\n', 'a.b', '[x]')
        literals = ('', 'a', 'b', 'ab', 'ba', 'aa', '\n', 'a\nb', 'a.b', '[x]', '--admin')
        for count in range(1, 5):
            for pieces in itertools.product(parts, repeat=count):
                word = marker.join(pieces)
                pattern = '.*'.join(re.escape(piece) for piece in pieces)
                for literal in literals:
                    self.assertEqual(actions._env_word_matches(word, literal),
                                     re.fullmatch(pattern, literal) is not None,
                                     (pieces, literal))
        code = ('import runpy; a=runpy.run_path(' + repr(str(ROOT/'hooks/lib/task_actions.py')) + '); '
                'marker=a["_ENV_DYNAMIC_WORD"]; '
                'assert a["_env_word_matches"](marker*512+"xyz", "--match-head-commit") is False; '
                'assert a["_env_word_matches"](marker*512, "--admin") is True')
        result = subprocess.run([sys.executable, '-I', '-B', '-c', code],
                                capture_output=True, text=True, timeout=3)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.f.task('own-local', self.f.repo)
        waived = dict(self.env, CLAUDE_DESTRUCTIVE_BASH='allow')
        large = 'env -S ' + shlex.quote('gh pr merge 5 ' + (chr(36) + '{A}') * 512 + '--admin')
        self.assertEqual(self.merge_refusal(large).returncode, 3)
        self.assertEqual(self.guard(large, waived).returncode, 2)
        (self.install/'hooks/lib/github-merge-queue.py').unlink()
        self.assertEqual(self.guard(large, waived).returncode, 2)
        self.assertEqual(self.guard('printf %s gh pr merge --admin', waived).returncode, 0)
        self.assertFalse(self.calls.exists(), 'inspection must not execute candidate gh')

    def test_gnu_empty_variables_inside_short_option_clusters(self):
        spec = importlib.util.spec_from_file_location('env_cluster_fixture_actions', ROOT/'hooks/lib/task_actions.py')
        actions = importlib.util.module_from_spec(spec); spec.loader.exec_module(actions)
        variable = chr(36) + '{EMPTY}'
        for text, expected in (('gh pr merge 5 --admin -' + variable + '- --admin=false', True),
                               ('gh pr merge 5 -' + variable + '- --body text', False),
                               ('gh pr merge 5 --body -' + variable + '- --admin=false', False)):
            command = 'env -S ' + shlex.quote(text)
            self.assertEqual(bool(actions.gh_merge_refusal(command)), expected)
            self.assertEqual(bool(actions.unparseable_merge_refusal(command)), expected)
        for prefix in ('m', 'dm', 'md'):
            for suffix, expected in (('', True), ('d', False)):
                command = 'env -S ' + shlex.quote('gh -' + prefix + variable + suffix + ' note pr merge 5 --admin')
                self.assertEqual(bool(actions.gh_merge_refusal(command)), expected)
                self.assertEqual(bool(actions.unparseable_merge_refusal(command)), expected)
        for booleans in ('m', 'dm', 'md'):
            for value_flag in ('b', 'F', 't', 'A'):
                for position in range(len(booleans) + 1):
                    word = '-' + booleans[:position] + variable + booleans[position:] + value_flag
                    for quoted in (False, True):
                        argument = '"' + word + '"' if quoted else word
                        for tail, expected in (('note pr merge 5 --admin', True),
                                               ('note pr merge 5', False),
                                               # A nonempty expansion can make an attached value, leaving admin executable.
                                               ('--admin pr merge 5', True)):
                            text = 'gh ' + argument + ' ' + tail
                            command = 'env -S ' + shlex.quote(text)
                            for inspected in (command, 'flock merge.lock -c ' + shlex.quote(command)):
                                with self.subTest(command=inspected):
                                    self.assertEqual(bool(actions.gh_merge_refusal(inspected)), expected)
                                    self.assertEqual(bool(actions.unparseable_merge_refusal(inspected)), expected)
                    data = 'env -S ' + shlex.quote('gh ' + word + 'fixed note pr merge 5 --admin')
                    self.assertIsNone(actions.gh_merge_refusal(data))
                    self.assertIsNone(actions.unparseable_merge_refusal(data))

    def test_gnu_short_cluster_prewaiver_refusal_survives_helper_failures(self):
        self.f.task('own-local', self.f.repo)
        waived = dict(self.env, CLAUDE_DESTRUCTIVE_BASH='allow')
        variable = chr(36) + '{FLAGS}'
        commands = ['env -S ' + shlex.quote(text) for text in
                    ('gh -m' + variable + 'b note pr merge 5 --admin',
                     'gh -d' + variable + 'mF note pr merge 5 --admin',
                     'gh -m' + variable + ' note pr merge 5 --admin',
                     'gh pr merge 5 --admin -' + variable + '- --admin=false')]
        helper = self.install/'hooks/lib/github-merge-queue.py'
        original = helper.read_bytes()
        for mode in ('normal', 'missing-queue', 'missing-syntax'):
            if mode == 'missing-queue':
                helper.unlink()
            elif mode == 'missing-syntax':
                helper.write_bytes(original)
                (self.install/'hooks/lib/command-text.py').unlink()
            for command in commands:
                with self.subTest(mode=mode, command=command):
                    if mode == 'normal':
                        self.assertEqual(self.merge_refusal(command).returncode, 3)
                        self.hook(command, 2)
                    self.assertEqual(self.guard(command, waived).returncode, 2)
            self.assertEqual(self.guard('printf %s gh pr merge --admin', waived).returncode, 0)
        self.assertFalse(self.calls.exists(), 'inspection must not execute candidate gh')

    def test_gnu_env_split_grammar_matches_temporary_stub(self):
        env_binary = shutil.which('genv') or shutil.which('env')
        version = subprocess.run([env_binary, '--version'], capture_output=True, text=True, timeout=5)
        if version.returncode or 'GNU coreutils' not in version.stdout:
            self.skipTest('Install GNU coreutils (genv) to run the primary env -S grammar differential; hook controls remain active')
        spec = importlib.util.spec_from_file_location('env_split_fixture_actions', ROOT/'hooks/lib/task_actions.py')
        actions = importlib.util.module_from_spec(spec); spec.loader.exec_module(actions)
        capture = self.f.ws/'env-split-argv.json'
        (self.bin/'gh').write_text('#!'+sys.executable+'\nimport os,sys,json\nfrom pathlib import Path\nPath(os.environ["ENV_SPLIT_CAPTURE"]).write_text(json.dumps(sys.argv[1:]))\n')
        (self.bin/'gh').chmod(0o700)
        environment = {'PATH': str(self.bin), 'ENV_SPLIT_CAPTURE': str(capture), 'SPLIT_LITERAL': 'value with spaces'}
        cases = [r'gh\_pr\_merge\_5\_--admin', r'gh pr merge 5 --admin\c ignored',
                 r'gh pr merge 5 --body "--admin\_words"', r'gh pr merge 5 --body "--admin\twords"',
                 r"gh pr merge 5 --body 'literal\_words'", r'gh pr merge 5 --body \#literal # ignored',
                 r'gh pr merge 5 --body ""#suffix', r'gh pr merge 5 --body "" # ignored',
                 r'gh pr merge 5 --body \n', r'gh pr merge 5 --body \t',
                 r'gh pr merge 5 --body \f', r'gh pr merge 5 --body \v',
                 r'gh pr merge 5 --body \r', r'gh pr merge 5 --body \"',
                 r"gh pr merge 5 --body 'a\'b\\c'", r'gh pr merge 5 --body \$literal',
                 r'"gh\_pr\_merge\_5\_--admin"', r"'gh\_pr\_merge\_5\_--admin'",
                 r'gh\\_pr\_merge\_5\_--admin', r'gh pr merge 5 --admin\z',
                 r'gh pr merge 5 --body "\c"']
        for text in cases:
            with self.subTest(split_string=text):
                capture.unlink(missing_ok=True)
                actual = subprocess.run([env_binary, '-S', text], env=environment,
                                        capture_output=True, text=True, timeout=5)
                parsed = actions._env_split_string(text)
                if capture.exists():
                    self.assertEqual(actual.returncode, 0)
                    self.assertEqual(parsed, ['gh'] + json.loads(capture.read_text()))
                elif actual.returncode == 125:
                    self.assertIsNone(parsed)
                else:
                    self.assertEqual(actual.returncode, 127)
                    self.assertNotEqual(parsed[0], 'gh')
        text = 'gh pr merge 5 --body ' + chr(36) + '{SPLIT_LITERAL}'
        capture.unlink(missing_ok=True)
        subprocess.run([env_binary, '-S', text], env=environment, check=True, timeout=5)
        self.assertEqual(json.loads(capture.read_text())[-1], 'value with spaces')
        self.assertEqual(actions._env_split_string(text)[-1], actions._ENV_OPTIONAL_WORD)
        self.assertFalse(self.calls.exists(), 'the primary fixture must not invoke the real or transport gh')

    def test_reviewed_shell_keywords_wrappers_and_all_find_actions(self):
        self.f.task('own-local', self.f.repo)
        waived = dict(self.env, CLAUDE_DESTRUCTIVE_BASH='allow')
        for command in self.REVIEW_ADMIN:
            with self.subTest(admin=command):
                self.assertEqual(self.merge_refusal(command).returncode, 3)
                self.hook(command, 2)
                self.assertEqual(self.guard(command, waived).returncode, 2)
        for command in self.REVIEW_DATA:
            with self.subTest(data=command):
                self.assertEqual(self.merge_refusal(command).returncode, 0)
                self.assertEqual(self.guard(command, waived).returncode, 0)
        self.assertFalse(self.calls.exists(), 'inspection must not execute candidate gh')

    def test_invalid_admin_merge_spellings_are_refused(self):
        self.f.task('own-local', self.f.repo)  # An owned cwd must not admit any of these.
        waived = dict(self.env, CLAUDE_DESTRUCTIVE_BASH='allow')
        for command in self.ADMIN_SPELLINGS:
            with self.subTest(command=command):
                result = self.hook(command, 2)
                # A piped program may be refused by action()'s own, more
                # specific reason first; every other row names the predicate.
                # Piped and untokenisable rows may report the ordinary path's
                # own (also refusing) reason first.
                if not any(c in command for c in '|<$`{(\r\v\u00a0'):
                    self.assertIn('Pinned merge denied: pinned merge queue:', result.stderr)
                self.assertEqual(self.merge_refusal(command).returncode, 3)
                predicate = subprocess.run([sys.executable, str(self.install/'hooks/lib/github-merge-queue.py'),
                                            '--queue-required', command, str(self.f.repo)], env=self.env,
                                           capture_output=True, timeout=5)
                self.assertNotEqual(predicate.returncode, 0)
                for env in (None, waived):  # No destructive-guard waiver applies.
                    run = self.guard(command + ' # [destructive-ok: Reason: r; Evidence: e; Falsification: f]', env)
                    self.assertEqual(run.returncode, 2, (command, run.stderr))
                    self.assertIn('exact pinned admin merge', run.stderr)
        self.assertFalse(self.calls.exists())
        self.assertFalse(self.audit.exists())

    def test_admin_words_are_data_and_unrelated_stdin_programs_keep_task_scope(self):
        self.f.task('own-local', self.f.repo)
        self.mode.write_text('noqueue')
        harmless = ['printf %s gh pr merge --admin', 'printf %s merge --admin',
                    "printf 'print(1)' | python3",
                    CLI + ' && printf %s gh pr merge --admin']
        for command in harmless:
            with self.subTest(command=command):
                self.hook(command)
                self.assertEqual(self.merge_refusal(command).returncode, 0)
                self.assertEqual(self.guard(command, dict(self.env, CLAUDE_DESTRUCTIVE_BASH='allow')).returncode, 0)
        self.hook('printf %s gh pr merge --admin && gh -R o/r pr merge 5 --admin', 2)
        self.hook("printf 'print(1)' | python3; gh pr -R o/r merge 5 --admin", 2)
        substitution = 'printf %s gh pr merge --admin "$(date)"'
        result = self.hook(substitution, 2)  # Existing mutation-expansion policy.
        self.assertNotIn('Pinned merge denied:', result.stderr)
        self.assertEqual(self.merge_refusal(substitution).returncode, 0)
        self.assertFalse(self.audit.exists())

    def test_queue_forms_admin_data_and_ordinary_commands_still_pass(self):
        literal = 'mutation{enqueuePullRequest(input:{pullRequestId:"PR_test",expectedHeadOid:"'+SHA+'"}){mergeQueueEntry{position state}}}'
        for command in [CLI, CLI+' --repo siege-analytics/siege_utilities', CLI+' -R siege-analytics/siege_utilities',
                        GQL, "gh api graphql -f query='"+literal+"'"]:
            with self.subTest(queue=command):
                self.hook(command)
                self.assertEqual(self.merge_refusal(command).returncode, 0)
                self.assertEqual(self.guard(command).returncode, 0)
        self.assertEqual(len(self.audit.read_text().splitlines()), 5)
        self.mode.write_text('noqueue')
        self.f.task('own-local', self.f.repo)
        for command in self.ADMIN_DATA:
            with self.subTest(data=command):
                self.hook(command)  # Ordinary owned-task path, never a queue exemption.
                self.assertEqual(self.merge_refusal(command).returncode, 0)
        for command in self.ORDINARY:
            with self.subTest(ordinary=command):
                self.assertEqual(self.merge_refusal(command).returncode, 0)
        self.assertEqual(len(self.audit.read_text().splitlines()), 5)

    def test_guard_refusal_survives_a_missing_or_broken_helper(self):
        helper = self.install/'hooks/lib/github-merge-queue.py'
        for content in [None, 'def broken(:\n', 'raise ImportError("fixture")\n', 'import sys\nsys.exit(1)\n',
                        'import sys\nsys.exit(4)\n']:
            if content is None:
                helper.unlink()
            else:
                helper.write_text(content)
            with self.subTest(helper=content):
                self.assertEqual(self.guard('pwd').returncode, 0)  # never blocks every command
                for ordinary in ['cat /tmp/admin/report', 'printf %s gh pr merge --admin',
                                 'env printf %s gh pr merge --admin "$(date)"',
                                 "printf 'print(1)' | python3"] + self.REVIEW_DATA:
                    self.assertEqual(self.guard(ordinary, dict(self.env, CLAUDE_DESTRUCTIVE_BASH='allow')).returncode, 0)
                for command in self.REVIEW_ADMIN + ['gh -R o/r pr merge 5 --admin', "gh pr merge 5 --ad'min'", 'gh pr merge 5 --{admin,squash}',
                                'env gh -R o/r pr merge 5 --admin "$(date)"',
                                'env gh ' + chr(92) + chr(10) + 'pr merge 5 --admin',
                                'timeout 5 gh pr merge 5 --admin "$(date)"',
                                '(gh pr merge 5 --admin)', '{ gh pr merge 5 --admin; }']:
                    run = self.guard(command)
                    self.assertEqual(run.returncode, 2, run.stderr)
                    self.assertIn('exact pinned admin merge', run.stderr)

    def test_normal_fixed_wrappers_aliases_and_stdin_are_not_admin_execution(self):
        self.f.task('own-local', self.f.repo)
        self.mode.write_text('noqueue')
        ordinary = ["echo 'pr merge' | xargs gh issue view 5", "echo 'pr merge' | xargs gh pr merge 5 --help", "env -S 'gh -R o/r pr merge 1794 --merge'", 'env gh pr merge 1794 --merge', 'timeout 5 gh pr merge 1794 --merge',
                    "alias m='gh pr merge 5 --admin'",
                    'gh alias import aliases.yml', "printf 'print(1)' | python3",
                    CLI + ' --admin=false', CLI + ' -- --admin', CLI + ' --help --admin']
        for command in ordinary:
            with self.subTest(command=command):
                self.assertEqual(self.merge_refusal(command).returncode, 0)
                self.assertEqual(self.guard(command, dict(self.env, CLAUDE_DESTRUCTIVE_BASH='allow')).returncode, 0)
        for wrapped in ['env gh pr merge 1794 --merge', 'timeout 5 gh pr merge 1794 --merge']:
            result = self.hook(wrapped, 2)  # Existing project-execution wrapper policy.
            self.assertNotIn('Pinned merge denied:', result.stderr)
        self.hook("gh alias set m 'pr merge'", 2)
        self.hook("alias m='gh pr merge 5 --admin'")
        self.assertEqual(self.merge_refusal("env -S 'gh -R o/r pr merge 1794 --admin'").returncode, 3)
        self.hook('env gh pr merge 1794 --admin', 2)
        self.hook('timeout 5 gh pr merge 1794 --admin', 2)

    def test_syntax_helper_failure_does_not_turn_literal_data_into_a_merge(self):
        self.f.task('own-local', self.f.repo)
        (self.install/'hooks/lib/command-text.py').unlink()
        waived = dict(self.env, CLAUDE_DESTRUCTIVE_BASH='allow')
        for command in self.REVIEW_ADMIN:
            with self.subTest(syntax_helper_missing_admin=command):
                self.assertEqual(self.merge_refusal(command).returncode, 3)
                self.assertEqual(self.guard(command, waived).returncode, 2)
        for command in self.REVIEW_DATA:
            with self.subTest(syntax_helper_missing_data=command):
                self.assertEqual(self.merge_refusal(command).returncode, 0)
                self.assertEqual(self.guard(command, waived).returncode, 0)
        for command in ['printf %s gh pr merge --admin', 'cat /tmp/admin/report',
                        'env printf %s gh pr merge --admin "$(date)"',
                        "printf 'print(1)' | python3"]:
            with self.subTest(command=command):
                if command.startswith('env '):
                    self.assertEqual(self.merge_refusal(command).returncode, 0)
                    self.assertEqual(self.guard(command, dict(self.env, CLAUDE_DESTRUCTIVE_BASH='allow')).returncode, 0)
                else:
                    self.hook(command)
        wrapped = self.hook('env printf %s gh pr merge --admin', 2)
        self.assertNotIn('Pinned merge denied:', wrapped.stderr)  # Existing execution-wrapper policy.
        self.hook('printf %s gh pr merge --admin; gh -R o/r pr merge 5 --admin', 2)

    def test_bad_graphql_forms(self):
        bad=[GQL.replace('enqueuePullRequest','dequeuePullRequest'),GQL.replace(',expectedHeadOid:$oid',''),GQL.replace(SHA,'abc'),GQL+' -f oid='+SHA,GQL.replace('position state','position state}} deleteIssue(input:{id:$id}){clientMutationId'),GQL+' && touch x',GQL.replace('-f query=', '--input '),GQL.replace('graphql','/graphql'),GQL.replace("'mutation(", '"mutation(').replace("}}}'", '}}}"')]
        for command in bad:
            with self.subTest(command=command): self.hook(command,2)
        self.assertFalse(self.audit.exists())

    def test_literal_tokens_cannot_join_or_change_quoted_values(self):
        literal='mutation{enqueuePullRequest(input:{pullRequestId:"PR_test",expectedHeadOid:"'+SHA+'"}){mergeQueueEntry{position state}}}'
        for query in [literal.replace('PR_test','PR test'),literal.replace(SHA,SHA[:20]+' '+SHA[20:]),literal.replace('position state','positionstate'),literal.replace('enqueuePullRequest','enqueue PullRequest')]:
            command="gh api graphql -f query='"+query+"'"
            with self.subTest(query=query):
                self.hook(command,2)
                classified=subprocess.run([sys.executable,str(self.install/'hooks/lib/github-merge-queue.py'),'--classify',command],env=self.env,capture_output=True,timeout=5)
                self.assertNotEqual(classified.returncode,0)
        self.assertFalse(self.audit.exists())

    def test_entire_local_publication_stack_ignores_unrelated_head_once(self):
        subprocess.run(['git','-C',str(self.f.repo),'-c','core.hooksPath=/dev/null','-c','user.name=Fixture','-c','user.email=fixture@example.invalid','commit','--allow-empty','-qm','Unrelated local fixture HEAD'],check=True,timeout=5)
        (self.f.repo/'.gitignore').write_text('tests/\n')
        tests=self.f.repo/'tests';tests.mkdir();(tests/'test_ignored.py').write_text('assert True\n')
        guards=['git/self-review.sh','git/test-guard.sh','git/test-tracking-guard.sh','git/decomposition-guard.sh','git/fix-shape-guard.sh','git/detect-ai-fingerprints.sh','git/survey-context.sh','bash/destructive-guard.sh']
        self.f.task('broad-local', self.f.repo)
        count = lambda: len(self.calls.read_text().splitlines()) if self.calls.exists() else 0
        reads = {}
        for command in [CLI+' --repo siege-analytics/siege_utilities',GQL]:
            before = count()
            self.hook(command)
            reads[(command, 'umg')] = count() - before
            payload=fixture.craft_payload(tool_name='Bash',cwd=str(self.f.repo),tool_input={'command':command})
            for guard in guards:
                before = count()
                run=subprocess.run(['bash',str(self.install/'hooks'/guard)],input=json.dumps(payload),env=self.env,cwd=self.f.repo,text=True,capture_output=True,timeout=12)
                self.assertEqual(run.returncode,0,(guard,run.stdout,run.stderr))
                reads[(command, guard)] = count() - before
        self.assertEqual(len(self.audit.read_text().splitlines()),2)
        # Every consulted proof is fresh: CLI identity and rule reads, or GraphQL node and rule reads.
        # A guard that returns before consulting the helper for `gh api` reads nothing.
        cli = CLI+' --repo siege-analytics/siege_utilities'
        self.assertEqual({key: value for key, value in reads.items() if key[0] == cli},
                         {(cli, name): 2 for name in ['umg', *guards]})
        self.assertEqual(reads[(GQL, 'umg')], 2)
        self.assertTrue(all(reads[(GQL, guard)] in (0, 2) for guard in guards), reads)
        # Ordinary local publication still checks the unrelated local state.
        for guard in ['git/self-review.sh','git/test-tracking-guard.sh']:
            payload=fixture.craft_payload(tool_name='Bash',cwd=str(self.f.repo),tool_input={'command':'git push'})
            run=subprocess.run(['bash',str(self.install/'hooks'/guard)],input=json.dumps(payload),env=self.env,cwd=self.f.repo,text=True,capture_output=True,timeout=12)
            self.assertEqual(run.returncode,2,(guard,run.stdout,run.stderr))

    def ready(self, repo='siege-analytics/siege_utilities', checks=(True,), **changes):
        pr = dict(number=1794, state='OPEN', isDraft=False, viewerDidAuthor=True, isCrossRepository=False,
                  baseRefName='develop', headRefName='feature/x', headRefOid=SHA, mergeStateStatus='CLEAN')
        pr.update(changes)
        rollup = dict(contexts=dict(nodes=[dict(isRequired=required) for required in checks])) if checks else None
        pr['commits'] = dict(nodes=[dict(commit=dict(oid=pr['headRefOid'], statusCheckRollup=rollup))])
        Path(str(self.mode)+'.ready').write_text(json.dumps(dict(data=dict(repository=dict(nameWithOwner=repo, pullRequest=pr)))))

    def test_own_ready_pr_merges_with_one_command_and_no_task(self):
        # The checkout is at another commit with no review record: neither is asked for.
        subprocess.run(['git','-C',str(self.f.repo),'-c','core.hooksPath=/dev/null','-c','user.name=Fixture','-c',
                        'user.email=fixture@example.invalid','commit','--allow-empty','-qm','Unrelated'],check=True,timeout=5)
        self.mode.write_text('noqueue')
        for changes in ({}, dict(mergeStateStatus='HAS_HOOKS'), dict(mergeStateStatus='UNSTABLE', checks=(False, True)),
                        dict(checks=(False,)), dict(baseRefName='main', headRefName='develop')):
            self.ready(**changes)
            with self.subTest(changes=changes): self.hook(OWN)
        payload = fixture.craft_payload(tool_name='Bash', cwd=str(self.f.repo), tool_input={'command': OWN})
        for guard in GUARDS:
            with self.subTest(guard=guard):
                run = subprocess.run(['bash', str(self.install/'hooks'/guard)], input=json.dumps(payload), env=self.env,
                                     cwd=self.f.repo, text=True, capture_output=True, timeout=12)
                self.assertEqual(run.returncode, 0, (guard, run.stdout, run.stderr))

    def test_merge_without_a_task_keeps_every_github_and_head_limit(self):
        self.mode.write_text('noqueue')
        usage = 'gh pr merge 1794 --repo OWNER/REPO --merge --match-head-commit FULL_HEAD_SHA'
        for reason, changes in (
            ('merge state is BLOCKED', dict(mergeStateStatus='BLOCKED')),
            ('merge state is BEHIND', dict(mergeStateStatus='BEHIND')),
            ('merge state is DIRTY', dict(mergeStateStatus='DIRTY')),
            ('merge state is UNKNOWN', dict(mergeStateStatus='UNKNOWN')),
            ('merge state is UNSTABLE', dict(mergeStateStatus='UNSTABLE', checks=(False,))),
            ('shows no checks', dict(checks=())),
            ('head is now', dict(headRefOid='0'*40)),
            ('must be open', dict(isDraft=True)),
            ('must be open', dict(state='MERGED')),
            ('only your own PR', dict(viewerDidAuthor=False)),
            ('repository mismatch', dict(repo='siege-analytics/other')),
        ):
            self.ready(**changes)
            with self.subTest(reason=reason):
                refusal = self.hook(OWN, 2).stderr
                self.assertIn(reason, refusal)
                self.assertIn(usage, refusal)
                predicate = subprocess.run([sys.executable, str(self.install/'hooks/lib/github-merge-queue.py'),
                                            '--queue-required', OWN, str(self.f.repo)], env=self.env, capture_output=True, timeout=10)
                self.assertNotEqual(predicate.returncode, 0)
        self.ready(headRefOid='0'*40)
        self.mode.write_text('stale')  # Every GitHub read now shows the moved head.
        refusal = self.hook(OWN, 2).stderr
        self.assertIn('PR head changed', refusal)
        self.assertIn('--merge --match-head-commit FULL_HEAD_SHA', refusal)
        self.mode.write_text('noqueue')
        self.ready()
        bound = f'cd {shlex.quote(str(self.f.repo))} && CCP_TASK_ID=own ' + OWN
        predicate = subprocess.run([sys.executable, str(self.install/'hooks/lib/github-merge-queue.py'),
                                    '--queue-required', bound, str(self.f.repo)], env=self.env, capture_output=True, timeout=10)
        self.assertNotEqual(predicate.returncode, 0)  # The Task worktree form keeps its local checks.
        for command in (OWN+' --admin', OWN+' --auto', OWN+' --delete-branch', CLI, OWN.replace(SHA, SHA[:12]),
                        OWN.replace(' --match-head-commit '+SHA, ''), OWN+' && touch '+str(self.f.repo/'x')):
            with self.subTest(command=command): self.hook(command, 2)
        self.mode.write_text('fail')
        self.hook(OWN, 2)  # Unreadable GitHub state proves nothing.

    def test_only_develop_is_promoted_to_main_here(self):
        policy = self.helper()
        repo = 'siege-analytics/claude-configs-public'
        target = policy.parse(CLI + ' --repo ' + repo)
        with mock.patch.dict(os.environ, self.env, clear=True):
            self.ready(repo, baseRefName='main', headRefName='develop')
            self.assertEqual(policy.ready_merge(target, str(self.f.ws))['base'], 'main')
            for changes in (dict(headRefName='feature/x'), dict(headRefName='develop', isCrossRepository=True)):
                self.ready(repo, baseRefName='main', **changes)
                with self.subTest(changes=changes), self.assertRaisesRegex(ValueError, 'only develop'):
                    policy.ready_merge(target, str(self.f.ws))

    def test_restricted_task_cannot_borrow_the_ready_route(self):
        self.mode.write_text('noqueue')
        self.ready()
        directory = self.f.task('review-only', self.f.repo)
        gate = json.loads((directory/'think-gate.json').read_text())
        gate['role'] = 'reviewer'
        (directory/'think-gate.json').write_text(json.dumps(gate))
        self.hook(OWN, 2)
        del self.f.env['CCP_TASK_ID']  # An active Task still applies when it is not named.
        self.hook(OWN, 2)

    def test_cli_proof_failure_modes(self):
        for mode in ['noqueue','stale','fail','bad','huge','hang']:
            self.mode.write_text(mode)
            with self.subTest(mode=mode): self.hook(CLI,2)
        self.assertFalse(self.audit.exists())

    def test_audit_failure_and_binding_fail_closed(self):
        self.audit.parent.mkdir()
        elsewhere=self.f.ws/'outside'; elsewhere.write_text('original')
        self.audit.symlink_to(elsewhere)
        self.hook(GQL,2)
        self.assertEqual(elsewhere.read_text(),'original')
        self.audit.unlink(); os.link(elsewhere,self.audit)
        self.hook(GQL,2)
        self.assertEqual(elsewhere.read_text(),'original')
        self.audit.unlink()
        self.env['CRAFT_SESSION_DIR']='{{SESSION_PATH}}'
        self.hook(GQL,2)
        self.assertFalse(self.audit.exists())

    def test_inert_examples_and_script_are_not_queue_carveout(self):
        self.hook('printf %s '+repr(CLI))
        script=self.f.repo/'queue.sh'; script.write_text('#!/bin/sh\n'+CLI+'\n'); script.chmod(0o755)
        self.hook(str(script))  # It is ordinary local command execution, not an exact enqueue carve-out.
        self.assertFalse(self.audit.exists())


if __name__=='__main__': unittest.main()
