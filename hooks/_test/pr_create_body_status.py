"""PR descriptions bypass status vocabulary, never operation authorization."""
import json
import os
from pathlib import Path
import shlex
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import task_keyed_gates as fixture

ROOT = Path(__file__).resolve().parents[2]
BODY = 'Nothing is tagged, released, uploaded or merged to main. Read-only verification reports docs/conf.py missing, as already on develop.'
MARKER = '[destructive-ok: Reason: approved fixture PR; Evidence: explicit existing test grant; Falsification: wrong scope or failed checks]'


class PRDescription(unittest.TestCase):
    def setUp(self):
        self.f = fixture.Gates()
        original = tempfile.TemporaryDirectory
        with patch.object(fixture.tempfile, 'TemporaryDirectory', side_effect=lambda **kw:
                          original(prefix=kw['prefix'], dir=os.path.realpath(tempfile.gettempdir()))):
            self.f.setUp()
        self.addCleanup(self.f.tearDown)
        self.git('config', 'user.name', 'Fixture')
        self.git('config', 'user.email', 'fixture@example.invalid')
        self.git('remote', 'add', 'origin', 'https://github.com/siege-analytics/pr-body-fixture.git')
        readme = self.f.repo / 'README.md'
        readme.write_text('baseline\n')
        self.git('add', 'README.md')
        self.git('commit', '-qm', 'baseline')
        self.git('update-ref', 'refs/remotes/origin/develop', self.git('rev-parse', 'HEAD'))
        self.git('checkout', '-qb', 'fix/fixture', 'origin/develop')
        readme.write_text('baseline\nmechanical change\n')
        self.git('add', 'README.md')
        self.git('commit', '-qm', 'docs: fixture\n\nRefs #1885\n\nReview-Tier: A\nSelf-Review: Read the fixture documentation change.')
        self.gate = self.f.task('siege-analytics/pr-body-fixture#1885', self.f.repo)

    def git(self, *args):
        return subprocess.check_output(['git', '-c', 'core.hooksPath=/dev/null', '-C', str(self.f.repo), *args],
                                       text=True, stderr=subprocess.PIPE, timeout=10).strip()

    def command(self, body=BODY, marker=True):
        result = shlex.join(['gh', 'pr', 'create', '--base', 'develop', '--body', body, '--title', 'Mechanical release bucket'])
        return result + (' # ' + MARKER if marker else '')

    def hook(self, path, command):
        payload = fixture.craft_payload(tool_name='Bash', cwd=str(self.f.repo), tool_input={'command': command})
        return subprocess.run(['bash', str(ROOT / path)], input=json.dumps(payload),
                              text=True, capture_output=True, cwd=self.f.repo, env=self.f.env, timeout=30)

    def chain(self, command):
        settings = json.loads((ROOT / 'hooks/settings-snippet.json').read_text())
        return {Path(h['command']).name: self.hook(h['command'].split('/claude-configs-public/', 1)[1], command)
                for group in settings['hooks']['PreToolUse'] if group.get('matcher') == 'Bash'
                for h in group['hooks']}

    def test_descriptive_create_passes_full_configured_chain_with_existing_authority(self):
        body_file = self.f.repo / 'pr-description.md'
        body_file.write_text(BODY)
        file_command = shlex.join(['gh', 'pr', 'create', '--base', 'develop',
                                  '--title', 'Mechanical release bucket', '--body-file', str(body_file)]) + ' # ' + MARKER
        for command in [self.command(), file_command]:
            with self.subTest(command=command):
                outcomes = self.chain(command)
                self.assertEqual(len(outcomes), 16)
                self.assertTrue(all(r.returncode == 0 for r in outcomes.values()),
                                {name: (r.returncode, r.stderr) for name, r in outcomes.items() if r.returncode})

    def test_task_prefixed_literal_cd_draft_is_a_proposal(self):
        binding = "CCP_TASK_ID='siege-analytics/pr-body-fixture#1885'"
        body = self.f.repo/'proposal.md'
        body.write_text(BODY)
        prefix = binding+' cd '+shlex.quote(str(self.f.repo))+' && '
        proposal = binding+' '+shlex.join(['gh','pr','create','--draft','--repo','siege-analytics/pr-body-fixture',
                                          '--base','develop','--head','fix/fixture','--title','Source proposal',
                                          '--body-file',str(body)])
        result = self.hook('hooks/bash/coordinator-status-guard.sh',prefix+proposal)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        for invalid in [
            prefix+proposal+' && gh pr close 1',
            'BASH_ENV=/tmp/untrusted cd '+shlex.quote(str(self.f.repo))+' && '+proposal,
            binding+' cd '+shlex.quote(str(self.f.repo))+' ; '+proposal,
            "'CCP_TASK_ID=siege-analytics/pr-body-fixture#1885' cd "+shlex.quote(str(self.f.repo))+' && '+proposal,
            r"CCP_TASK_ID\=fixture cd "+shlex.quote(str(self.f.repo))+' && '+proposal,
            "'LC_ALL=C' cd "+shlex.quote(str(self.f.repo))+' && '+proposal,
            prefix+proposal.replace(binding,"'CCP_TASK_ID=siege-analytics/pr-body-fixture#1885'",1),
        ]:
            with self.subTest(invalid=invalid):
                result = self.hook('hooks/bash/coordinator-status-guard.sh', invalid)
                self.assertEqual(result.returncode,2,result.stdout+result.stderr)

    def test_task_prefixed_backport_draft_retains_exact_source_authority(self):
        approved = self.git('rev-parse','origin/develop')
        self.git('update-ref','refs/heads/main',approved)
        self.git('checkout','-qb','release-backport/fixture')
        gate_file = self.gate/'think-gate.json'
        data = json.loads(gate_file.read_text())
        data['branch_source_authorization'] = {
            'kind':'release-backport', 'source_ref':'refs/heads/main', 'source_commit':approved,
            'destination_branch':'release-backport/fixture', 'user_grant_reference':'fixture source-only draft grant',
        }
        fixture.write(gate_file,data)
        body = self.f.repo/'backport.md'
        body.write_text(BODY)
        binding = "CCP_TASK_ID='siege-analytics/pr-body-fixture#1885'"
        proposal = binding+' '+shlex.join(['gh','pr','create','--draft','--repo','siege-analytics/pr-body-fixture',
                                          '--base','main','--head','release-backport/fixture','--title','Backport proposal',
                                          '--body-file',str(body)])
        for command in [proposal,binding+' cd '+shlex.quote(str(self.f.repo))+' && '+proposal]:
            with self.subTest(command=command):
                for hook in ['coordinator-status-guard.sh','task-mutation-guard.sh']:
                    result = self.hook('hooks/bash/'+hook,command)
                    self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        fixture.write(gate_file,{**data,'branch_source_authorization':{
            **data['branch_source_authorization'],'destination_branch':'release-backport/other'}})
        for command in [proposal,binding+' cd '+shlex.quote(str(self.f.repo))+' && '+proposal]:
            self.assertEqual(self.hook('hooks/bash/task-mutation-guard.sh',command).returncode,2)

    def test_create_does_not_enter_task_free_metadata_lane(self):
        from github_metadata_comment import metadata_comment
        self.assertIsNone(metadata_comment(self.command(), str(self.f.repo)))
        self.assertFalse(fixture.r.action(self.command(), str(self.f.repo)).get('metadata_only'))
        shutil.rmtree(self.f.ws / 'sessions/one/tasks')
        self.assertEqual(self.chain(self.command())['task-mutation-guard.sh'].returncode, 2)

    def test_wrong_scope_and_unmodeled_inline_creation_stay_task_scoped(self):
        data = json.loads((self.gate / 'think-gate.json').read_text())
        fixture.write(self.gate / 'think-gate.json', {**data, 'scope_paths': [str(self.f.a)]})
        self.assertEqual(self.chain(self.command())['task-mutation-guard.sh'].returncode, 2)
        fixture.write(self.gate / 'think-gate.json', data)
        outcomes = self.chain(self.command(marker=False))
        self.assertEqual(outcomes['task-mutation-guard.sh'].returncode, 2)
        self.assertEqual(outcomes['destructive-guard.sh'].returncode, 0)

    def test_state_actions_and_composition_do_not_borrow_description_exemption(self):
        for command in ['gh pr close 1 --comment ' + shlex.quote(BODY),
                        'gh pr review 1 --approve --body ' + shlex.quote(BODY),
                        self.command() + '\ngh pr close 1',
                        self.command(marker=False) + ' && gh pr close 1']:
            with self.subTest(command=command):
                self.assertEqual(self.hook('hooks/bash/coordinator-status-guard.sh', command).returncode, 2)


if __name__ == '__main__':
    unittest.main()
