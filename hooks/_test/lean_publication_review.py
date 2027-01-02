#!/usr/bin/env python3
"""Actual publication hook checks with compact and historical review records."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'hooks/lib'))
import task_actions
COMPACT = '''## Assumptions
Goal source: assigned fixture behavior
Read hooks/git/self-review.sh and the affected guard; scope is the isolated fixture.
## Test plan
Focused positive and negative hook fixtures passed.
## Findings
None.
## Independent review
Separate reviewer result: plans/independent.md
'''
HISTORICAL = '''## Assumptions
Goal source: assigned fixture behavior
## Peer review
Actual local checks.
## Lead review
Independent findings assessed.
## Quantified claims
See test results.
'''

class PublicationReview(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory(prefix='compact-publication-')
        self.addCleanup(self.directory.cleanup)
        self.repo = Path(self.directory.name)
        self.env = {k:v for k,v in os.environ.items() if not k.startswith(('CRAFT_', 'CLAUDE_', 'CCP_', 'GIT_'))}
        self.env.update(GIT_AUTHOR_NAME='Fixture',GIT_AUTHOR_EMAIL='fixture@example.invalid',
                        GIT_COMMITTER_NAME='Fixture',GIT_COMMITTER_EMAIL='fixture@example.invalid')
        self.git('init','-q')
        self.git('remote','add','origin','https://github.com/siege-analytics/fixture.git')
        (self.repo/'hooks/bash').mkdir(parents=True)
        (self.repo/'hooks/bash/example.sh').write_text('#!/bin/sh\nexit 0\n')
        (self.repo/'plans').mkdir()
        (self.repo/'plans/independent.md').write_text('Separate fixture reviewer: scoped behavior and negative cases inspected.\n')

    def git(self,*args):
        return subprocess.run(['git','-C',str(self.repo),*args],env=self.env,text=True,capture_output=True,check=True,timeout=20)

    def commit(self,artifact=COMPACT,review=True,review_path='plans/independent.md',reference='#1',tier='C'):
        (self.repo/'plans/review.md').write_text(artifact)
        self.git('add','.')
        message=f'fix: assigned fixture {reference}\n\nReview-Tier: {tier}\nSelf-Review: actual focused checks\nSelf-Review-Source: plans/review.md\n'
        if review: message+='Hostile-Review: '+review_path+'\n'
        self.git('commit','-q','-m',message)

    def hook(self):
        return self.hook_command('git push')

    def hook_command(self, command):
        return subprocess.run(['bash',str(ROOT/'hooks/git/self-review.sh')],input=json.dumps({'cwd':str(self.repo),'tool_input':{'command':command}}),
            env=self.env,text=True,capture_output=True,timeout=20)

    def fake_pr_view(self, base, queue=True, head='a'*40):
        binary = self.repo/'fake-bin'; binary.mkdir(exist_ok=True)
        gh = binary/'gh'
        gh.write_text('#!/usr/bin/env python3\nimport json,sys\n'
                      'args=sys.argv[1:]\n'
                      'if args[:2]==["pr","view"]: print(json.dumps(dict(id="PR_fixture",number=42,url="https://github.com/siege-analytics/fixture/pull/42",headRefOid="' + head + '",baseRefName="' + base + '")))\n'
                      'elif args[:3]==["api","--hostname","github.com"] and len(args)==4 and "/rules/branches/" in args[3]: print(json.dumps(' + ('[{"type":"merge_queue"}]' if queue else '[]') + '))\n'
                      'else: sys.exit(1)\n')
        gh.chmod(0o755)
        self.env['PATH'] = str(binary) + os.pathsep + os.environ.get('PATH','')

    def native_hook(self):
        commit = self.git('rev-parse', 'HEAD').stdout.strip()
        return subprocess.run(['bash',str(ROOT/'hooks/git/pre-push-self-review.sh')],
            input=f'refs/heads/feature {commit} refs/heads/feature {"0" * 40}\n',
            cwd=self.repo,env=self.env,text=True,capture_output=True,timeout=20)

    def assert_publication(self, expected):
        for invoke in (self.hook, self.native_hook):
            result = invoke()
            code = 1 if invoke.__name__ == 'native_hook' and expected else expected
            self.assertEqual(result.returncode, code, invoke.__name__ + result.stdout + result.stderr)

    def test_task_reference_grammar_matches_both_publication_adapters(self):
        for reference, expected in (
            ('[task: finish the authorized documentation repair]', 0),
            ('OPS-123', 0),
            ('https://example.invalid/tasks/authorized-repair', 0),
            ('[no-ticket: Reason: assigned; Evidence: user request; Falsification: scope differs]', 0),
            ('[no-ticket]', 2), ('[task:   ]', 2),
            ('[no-ticket: Reason: assigned; Evidence: ; Falsification: scope differs]', 2),
            ('', 2),
        ):
            with self.subTest(reference=reference):
                fixture = PublicationReview()
                fixture.setUp()
                try:
                    fixture.commit(reference=reference)
                    fixture.assert_publication(expected)
                    message_file = fixture.repo/'commit-message.txt'
                    message_file.write_text(fixture.git('log','-1','--format=%B').stdout)
                    result = subprocess.run(['bash',str(ROOT/'.githooks/commit-msg'),str(message_file)],
                        cwd=fixture.repo,env=fixture.env,text=True,capture_output=True,timeout=20)
                    self.assertEqual(result.returncode, 1 if expected else 0, result.stdout+result.stderr)
                finally:
                    fixture.doCleanups()

    def test_main_merge_queue_skips_local_metadata_but_other_bases_keep_normal_checks(self):
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'fix: reviewed remote change')
        self.fake_pr_view('main', queue=True)
        result = self.hook_command('gh pr merge 42 --merge --match-head-commit ' + 'a' * 40)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

        self.fake_pr_view('main', queue=False)
        result = self.hook_command('gh pr merge 42 --merge --match-head-commit ' + 'a' * 40)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('must run publication checks against its pinned PR head', result.stderr)
        self.assertNotIn('human action', result.stderr)
        for base in ('master','prod','production','trunk','stable','release'):
            self.fake_pr_view(base, queue=False)
            with self.subTest(base=base):
                result = self.hook_command('gh pr merge 42 --merge --match-head-commit ' + 'a' * 40)
                self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
                self.assertIn('against its pinned PR head', result.stderr)
                self.assertNotIn('human action', result.stderr)

    def test_nonqueue_develop_merge_binds_publication_checks_to_pinned_head(self):
        self.fake_pr_view('develop', queue=False)
        self.commit()  # Valid evidence for local commit B, not remote pinned commit A.
        result = self.hook_command('gh pr merge 42 --merge --match-head-commit ' + 'a' * 40)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('against its pinned PR head', result.stderr)

        # Once the checked local commit with valid evidence is the pin, the
        # ordinary task/review checks can authorize the merge.
        head = self.git('rev-parse', 'HEAD').stdout.strip()
        self.fake_pr_view('develop', queue=False, head=head)
        result = self.hook_command('gh pr merge 42 --merge --match-head-commit ' + head)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_ordinary_merge_publication_checks_keep_the_verified_pin_if_head_moves(self):
        self.commit(reference='')  # No task reference: the pinned commit must be refused.
        pinned = self.git('rev-parse', 'HEAD').stdout.strip()
        base_branch = self.git('branch', '--show-current').stdout.strip()
        self.git('checkout', '-q', '-b', 'moving')
        self.commit(artifact=COMPACT + "\nMoving branch validation.", review=True)
        self.git('checkout', '-q', base_branch)
        self.fake_pr_view('develop', queue=False, head=pinned)

        binary = self.repo/'fake-bin'
        real_git = shutil.which('git')
        marker = self.repo/'pin-checked'
        wrapper = binary/'git'
        wrapper.write_text(
            '#!/usr/bin/env python3\n'
            'import os, subprocess, sys\n'
            f'real_git={real_git!r}\n'
            f'repo={str(self.repo)!r}\n'
            f'marker={str(marker)!r}\n'
            'args=sys.argv[1:]\n'
            'if args[-3:] == ["rev-parse", "--verify", "HEAD"] and not os.path.exists(marker):\n'
            ' result=subprocess.run([real_git,*args],capture_output=True,text=True)\n'
            ' open(marker,"w").close()\n'
            ' subprocess.run([real_git,"-C",repo,"checkout","-q","moving"],check=True)\n'
            ' sys.stdout.write(result.stdout); sys.stderr.write(result.stderr); sys.exit(result.returncode)\n'
            'os.execv(real_git,[real_git,*args])\n')
        wrapper.chmod(0o755)
        self.env['PATH'] = str(binary) + os.pathsep + self.env['PATH']

        result = self.hook_command('gh pr merge 42 --merge --match-head-commit ' + pinned)
        self.assertTrue(marker.exists(), result.stdout + result.stderr)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('Latest commit lacks', result.stderr)

    def test_required_queue_may_merge_remote_head_without_local_publication_metadata(self):
        self.fake_pr_view('develop', queue=True)
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'unrelated local checkout')
        result = self.hook_command('gh pr merge 42 --merge --match-head-commit ' + 'a' * 40)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_create_still_requires_review_metadata(self):
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'fix: publish reviewed change')
        result = self.hook_command('gh pr create --base develop --title reviewed')
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_valid_main_promotion_can_open_pr_for_review(self):
        self.git('checkout', '-q', '-b', 'promote/reviewable')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'fix: production promotion candidate')
        result = self.hook_command('gh pr create --base main --head promote/reviewable --title promotion')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_task_gate_accepts_canonical_develop_to_main_promotion_only(self):
        body = self.repo / 'promotion.md'
        body.write_text('Promotion review request.\n')

        def proposal(head):
            return task_actions.github_pr_proposal([
                'gh', 'pr', 'create', '--repo', 'siege-analytics/fixture',
                '--base', 'main', '--head', head, '--title', 'promotion',
                '--body-file', str(body),
            ], str(self.repo))

        direct = proposal('develop')
        self.assertEqual((direct['head'], direct['base']), ('develop', 'main'))
        self.assertEqual(proposal('promote/reviewable')['base'], 'main')
        with self.assertRaises(task_actions.UnknownShape):
            proposal('feature/unreviewed')

    def test_quoted_operator_word_in_promotion_metadata_is_not_a_shell_operator(self):
        self.git('checkout', '-q', '-b', 'promote/reviewable')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'fix: production promotion candidate')
        result = self.hook_command("gh pr create --base main --head promote/reviewable --title '|' ")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_valid_promotion_name_may_start_suffix_with_hyphen(self):
        self.git('checkout', '-q', '-b', 'promote/-docs')
        self.commit()
        result = self.hook_command('gh pr create --base main --head promote/-docs --title promotion')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_group_repo_selector_valid_main_promotion_can_open_pr_for_review(self):
        self.git('checkout', '-q', '-b', 'promote/reviewable')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'fix: production promotion candidate')
        command = 'gh pr -R siege/fixture create --base main --head promote/reviewable --title promotion'
        result = self.hook_command(command)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_group_repo_selector_still_checks_invalid_main_source(self):
        self.git('checkout', '-q', '-b', 'feature/group-repo')
        self.commit()
        command = 'gh pr -R siege/fixture create --base main --head feature/group-repo --title promotion'
        result = self.hook_command(command)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('could not obtain a valid route verdict', result.stderr)

    def test_gh_pr_new_alias_can_open_a_valid_main_promotion(self):
        self.git('checkout', '-q', '-b', 'promote/reviewable')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'fix: production promotion candidate')
        result = self.hook_command('gh pr new --base main --head promote/reviewable --title promotion')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_gh_pr_new_alias_still_checks_invalid_main_source(self):
        self.git('checkout', '-q', '-b', 'feature/new-alias')
        self.commit()
        result = self.hook_command('gh pr new --base main --head feature/new-alias --title promotion')
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('could not obtain a valid route verdict', result.stderr)

    def test_glab_mr_new_alias_is_recognized_as_publication(self):
        result = subprocess.run(
            ['python3', str(ROOT/'hooks/lib/command-text.py'), '--publication', str(self.repo)],
            input='glab mr new --target-branch main --source-branch feature/x',
            env=self.env, text=True, capture_output=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        publication = json.loads(result.stdout)
        self.assertEqual(publication['kind'], 'publication')
        self.assertEqual(publication['effects'][0]['scope'], 'glab mr create')

    def test_cross_fork_promotion_head_can_open_main_review_venue(self):
        self.git('checkout', '-q', '-b', 'promote/reviewable')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'fix: production promotion candidate')
        result = self.hook_command('gh pr create --base main --head owner:promote/reviewable --title promotion')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_valid_wrapped_main_promotion_can_open_pr_for_review(self):
        self.git('checkout', '-q', '-b', 'promote/reviewable')
        self.commit()
        command = 'command gh -R siege/fixture pr create --base main --head promote/reviewable --title promotion'
        result = self.hook_command(command)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_env_ignore_environment_wrapper_keeps_route_reviewable(self):
        self.git('checkout', '-q', '-b', 'promote/reviewable')
        self.commit()
        command = 'env -i gh -R siege/fixture pr create --base main --head promote/reviewable --title promotion'
        result = self.hook_command(command)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_timeout_foreground_wrapper_keeps_route_reviewable(self):
        self.git('checkout', '-q', '-b', 'promote/reviewable')
        self.commit()
        command = 'timeout --foreground 5 gh -R siege/fixture pr create --base main --head promote/reviewable --title promotion'
        result = self.hook_command(command)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_wrapped_main_pr_with_review_metadata_still_checks_source_route(self):
        self.git('checkout', '-q', '-b', 'feature/wrapped-invalid')
        self.commit()
        command = 'command gh -R siege/fixture pr create --base main --head feature/wrapped-invalid --title promotion'
        result = self.hook_command(command)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('could not obtain a valid route verdict', result.stderr)

    def test_invalid_main_pr_route_does_not_get_self_review_exception(self):
        self.git('checkout', '-q', '-b', 'feature/not-a-promotion')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'fix: unapproved production route')
        result = self.hook_command('gh pr create --base main --head feature/not-a-promotion --title promotion')
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)

    def test_quoted_title_cannot_fake_main_base_for_self_review_exception(self):
        self.git('checkout', '-q', '-b', 'promote/reviewable')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'fix: ordinary integration PR')
        result = self.hook_command('gh pr create --title "--base=main" --base develop --head promote/reviewable')
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('Latest commit lacks', result.stderr)

    def test_main_pr_exception_cannot_hide_chained_develop_pr(self):
        self.git('checkout', '-q', '-b', 'promote/reviewable')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'fix: mixed production and feature PRs')
        command = 'gh pr create --base main --head promote/reviewable --title promotion'
        command += ' && gh pr create --base develop --title feature'
        result = self.hook_command(command)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('could not obtain a valid route verdict', result.stderr)

    def test_main_pr_exception_cannot_hide_unpinned_merge(self):
        self.git('checkout', '-q', '-b', 'promote/reviewable')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'fix: mixed promotion and merge')
        command = 'gh pr create --base main --head promote/reviewable --title promotion'
        command += ' && gh pr merge 42 --merge'
        result = self.hook_command(command)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('one resolved', result.stderr)

    def test_main_pr_exception_cannot_hide_newline_git_push(self):
        self.git('checkout', '-q', '-b', 'promote/reviewable')
        self.git('add', '.')
        self.git('commit', '-q', '-m', 'fix: mixed promotion and push')
        command = 'gh pr create --base main --head promote/reviewable --title promotion\ngit push'
        result = self.hook_command(command)
        self.assertEqual(result.returncode, 2, result.stdout + result.stderr)
        self.assertIn('one resolved', result.stderr)

    def test_fixture_git_locations_cannot_stage_or_commit_in_the_caller(self):
        before = self.git('status','--porcelain').stdout
        index = self.repo/'.git/index'
        self.assertFalse(index.exists())
        other = PublicationReview()
        self.addCleanup(other.doCleanups)
        with patch.dict(os.environ, {
            'GIT_DIR':str(self.repo/'.git'), 'GIT_WORK_TREE':str(self.repo),
            'GIT_INDEX_FILE':str(index), 'GIT_COMMON_DIR':str(self.repo/'.git'),
            'GIT_OBJECT_DIRECTORY':str(self.repo/'.git/objects')}):
            other.setUp()
            other.commit()
        self.assertEqual(Path(other.git('rev-parse','--show-toplevel').stdout.strip()).resolve(), other.repo.resolve())
        self.assertFalse(index.exists())
        self.assertEqual(self.git('status','--porcelain').stdout, before)

    def test_historical_trailing_whitespace_and_crlf_remain_publishable(self):
        artifact = HISTORICAL.replace('## Peer review','## Peer review \t').replace('\n','\r\n')
        self.commit(artifact)
        self.assert_publication(0)

    def _new_tier_fixture(self, tier):
        fixture = PublicationReview()
        self.addCleanup(fixture.doCleanups)
        fixture.setUp()
        if tier == 'B':
            (fixture.repo/'hooks/bash/example.sh').unlink()
            source = fixture.repo/'skills/example/SKILL.md'
            source.parent.mkdir(parents=True)
            source.write_text('Fixture skill behavior.\n')
        return fixture

    def test_annotated_findings_cannot_hide_unresolved_p1(self):
        for tier, template in (('B', COMPACT), ('C', COMPACT), ('C', HISTORICAL)):
            for heading in ('## Findings (round 2)', '## Findings and resolutions',
                            '## FINDINGS (round 2)', '##\tFindings (round 2)'):
                with self.subTest(tier=tier, historical=template == HISTORICAL, heading=heading):
                    fixture = self._new_tier_fixture(tier)
                    artifact = template+'\n'+heading+'\n| 1 | P1 | Incorrect behavior | unresolved |\n## Following section\nNo further findings.\n'
                    fixture.commit(artifact, tier=tier)
                    fixture.assert_publication(2)

    def test_fixed_annotated_findings_remain_publishable(self):
        for tier, template in (('B', COMPACT), ('C', COMPACT), ('C', HISTORICAL)):
            with self.subTest(tier=tier, historical=template == HISTORICAL):
                fixture = self._new_tier_fixture(tier)
                artifact = template+'\n## Findings and resolutions\n| 1 | P1 | Corrected behavior | fixed |\n'
                fixture.commit(artifact, tier=tier)
                fixture.assert_publication(0)

    def test_compact_tier_c_requires_the_canonical_findings_heading(self):
        self.commit(COMPACT.replace('## Findings', '## Findings (round 2)'))
        self.assert_publication(2)

    def test_fenced_templates_are_not_actual_review_sections(self):
        for tier, template in (('B', COMPACT), ('C', COMPACT), ('C', HISTORICAL)):
            for opening, closing in (('```markdown', '```'), ('   ~~~~', '   ~~~~')):
                with self.subTest(tier=tier, historical=template == HISTORICAL, fence=opening):
                    fixture = self._new_tier_fixture(tier)
                    fixture.commit(opening+'\n'+template+closing+'\n', tier=tier)
                    fixture.assert_publication(2)

    def test_real_sections_may_use_fenced_command_and_result_evidence(self):
        for tier, template in (('B', COMPACT), ('C', COMPACT), ('C', HISTORICAL)):
            sections = ['## Assumptions', '## Test plan'] if tier == 'B' else [
                line for line in template.splitlines() if line.startswith('## ')]
            for section in sections:
                with self.subTest(tier=tier, section=section, historical=template == HISTORICAL):
                    lines = template.splitlines()
                    start = lines.index(section) + 1
                    end = next((i for i in range(start, len(lines)) if lines[i].startswith('## ')), len(lines))
                    lines[start:end] = ['```text', *lines[start:end], '```']
                    fixture = self._new_tier_fixture(tier)
                    fixture.commit('\n'.join(lines)+'\n', tier=tier)
                    fixture.assert_publication(0)

    def test_empty_fences_do_not_supply_a_real_section_body(self):
        artifact = COMPACT.replace('Focused positive and negative hook fixtures passed.', '```text\n   \n```')
        self.commit(artifact)
        self.assert_publication(2)

    def test_fenced_duplicate_cannot_supply_an_empty_actual_section(self):
        artifact = '```markdown\n'+COMPACT+'```\n'+COMPACT.replace(
            'Goal source: assigned fixture behavior\nRead hooks/git/self-review.sh and the affected guard; scope is the isolated fixture.\n', '')
        self.commit(artifact)
        self.assert_publication(2)

    def test_fenced_legacy_headings_cannot_replace_actual_compact_sections(self):
        artifact = COMPACT.split('## Findings', 1)[0]+'\n```markdown\n'+HISTORICAL+'```\n'
        self.commit(artifact)
        self.assert_publication(2)

    def test_fenced_headings_cannot_end_findings_before_unresolved_p1(self):
        for tier, template in (('B', COMPACT), ('C', COMPACT), ('C', HISTORICAL)):
            for fence in ('```', '~~~~', '   ```python'):
                with self.subTest(tier=tier, fence=fence):
                    closing = '```' if '`' in fence else '~~~~'
                    section = '\n## Findings\n'+fence+'\n## Reproduction\nexample\n'+closing+'\n| F1 | P1 | Real unresolved behavior | unresolved |\n'
                    fixture = self._new_tier_fixture(tier)
                    fixture.commit(template+section,tier=tier)
                    fixture.assert_publication(2)

    def test_indented_findings_headings_cannot_hide_real_unresolved_p1(self):
        for tier, template in (('B', COMPACT), ('C', COMPACT), ('C', HISTORICAL)):
            with self.subTest(tier=tier, template=template):
                fixture = self._new_tier_fixture(tier)
                fixture.commit(template+'\nFixture review tier: '+tier+'\n   ## Findings\n| F1 | P1 | Real unresolved behavior | unresolved |\n',tier=tier)
                fixture.assert_publication(2)

    def test_invalid_backtick_info_cannot_hide_real_unresolved_p1(self):
        self.commit(COMPACT+'\n## Findings\n```invalid`info\n| F1 | P1 | Real unresolved behavior | unresolved |\n')
        self.assert_publication(2)

    def test_fenced_example_findings_do_not_become_real_findings(self):
        self.commit(COMPACT+'\n## Findings\n````markdown\n## Reproduction\n```\n| sample | P1 | Example only | unresolved |\n````\n| F1 | P1 | Corrected behavior | fixed |\n')
        self.assert_publication(0)

    def test_compact_prose_unresolved_p1_blocks_both_publishers(self):
        self.commit(COMPACT.replace('None.', 'P1: incorrect behavior; resolution: unresolved'))
        self.assert_publication(2)

    def test_compact_p1_without_resolution_blocks_both_publishers(self):
        self.commit(COMPACT.replace('None.', '- P1: incorrect behavior'))
        self.assert_publication(2)

    def test_compact_fixed_p1_with_prose_context_is_publishable(self):
        self.commit(COMPACT.replace('None.', 'P1: incorrect behavior; Resolution: fixed\nVerified the boundary and retained the actual regression evidence.'))
        self.assert_publication(0)

    def test_indented_unresolved_table_rows_block_both_publishers(self):
        for spaces in (1, 2, 3):
            with self.subTest(spaces=spaces):
                fixture = self._new_tier_fixture('C')
                fixture.commit(COMPACT.replace('None.', ' '*spaces+'| 1 | P1 | Incorrect behavior | unresolved |'))
                fixture.assert_publication(2)

    def test_indented_fixed_table_rows_remain_publishable(self):
        self.commit(COMPACT.replace('None.', '   | 1 | P1 | Corrected behavior | fixed |'))
        self.assert_publication(0)

    def test_compact_resolution_must_be_unique_and_fixed(self):
        for resolutions in ('Resolution: fixed; Resolution: unresolved',
                            'Resolution: unresolved; Resolution: fixed',
                            'Resolution: fixed; Resolution: fixed'):
            with self.subTest(resolutions=resolutions):
                fixture = self._new_tier_fixture('C')
                fixture.commit(COMPACT.replace('None.', 'P1: Incorrect behavior; '+resolutions))
                fixture.assert_publication(2)

    def test_compact_fixed_resolution_allows_other_context_fields(self):
        self.commit(COMPACT.replace('None.', 'P1: Corrected behavior; Resolution: FIXED; Evidence: actual regression'))
        self.assert_publication(0)

    def test_table_finding_text_cannot_resolve_a_p1(self):
        self.commit(COMPACT.replace('None.', '| 1 | P1 | fixed-width parsing crashes | unresolved |'))
        self.assert_publication(2)

    def test_table_resolution_must_be_the_complete_cell(self):
        self.commit(COMPACT.replace('None.', '| 1 | P1 | Incorrect behavior | fixed later |'))
        self.assert_publication(2)

    def test_table_fixed_resolution_is_publishable(self):
        self.commit(COMPACT.replace('None.', '| 1 | P1 | fixed-width parsing crashes | FIXED |'))
        self.assert_publication(0)

    def test_escaped_finding_pipe_preserves_four_columns(self):
        self.commit(COMPACT.replace('None.', r'| 1 | P1 | Correct `a \| b` parsing | fixed |'))
        self.assert_publication(0)

    def test_escaped_pipe_cannot_hide_an_unresolved_resolution(self):
        self.commit(COMPACT.replace('None.', r'| 1 | P1 | Correct `a \| b` parsing | unresolved |'))
        self.assert_publication(2)

    def test_escaped_resolution_pipe_is_not_fixed(self):
        self.commit(COMPACT.replace('None.', r'| 1 | P1 | Incorrect parsing | fixed \| unresolved |'))
        self.assert_publication(2)

    def test_unescaped_extra_column_is_not_a_four_column_finding(self):
        self.commit(COMPACT.replace('None.', '| 1 | P1 | Incorrect parsing | fixed | unresolved |'))
        self.assert_publication(2)

    def test_fixed_table_row_without_trailing_separator_is_publishable(self):
        self.commit(COMPACT.replace('None.', '| 1 | P1 | Correct parsing | fixed'))
        self.assert_publication(0)

    def test_unresolved_table_row_without_trailing_separator_blocks(self):
        self.commit(COMPACT.replace('None.', '| 1 | P1 | Incorrect parsing | unresolved'))
        self.assert_publication(2)

    def test_documented_compact_resolution_is_publishable(self):
        contract = (ROOT/'skills/self-review/artifact-contract.md').read_text()
        example = next(line.split('one line: ', 1)[1] for line in contract.splitlines()
                       if 'For an actual P1 finding use one line: ' in line)
        self.commit(COMPACT.replace('None.', example.replace('<finding>', 'Incorrect behavior').replace('fixed|unresolved', 'fixed')))
        self.assert_publication(0)

    def test_hostile_review_directory_is_not_review_evidence(self):
        self.commit(review_path='plans')
        self.assert_publication(2)

    def test_tracked_review_symlinks_do_not_count_as_independent_evidence(self):
        for target in ('.', 'missing.md', 'independent.md'):
            with self.subTest(target=target):
                f = PublicationReview()
                f.setUp()
                try:
                    (f.repo/'plans/linked-review').symlink_to(target)
                    f.commit(review_path='plans/linked-review')
                    f.assert_publication(2)
                finally:
                    f.doCleanups()

    def test_compact_high_risk_review_needs_no_rank_premortem_or_runtime_deploy_stamp(self):
        self.commit()
        self.assert_publication(0)
        self.assertFalse((self.repo/'deploy-stamp.json').exists())

    def test_absent_independent_review_is_a_note_and_never_blocks(self):
        for artifact in (COMPACT, COMPACT.split('## Independent review', 1)[0]):
            with self.subTest(artifact=artifact):
                f = PublicationReview()
                f.setUp()
                try:
                    f.commit(artifact, review=False)
                    for result in (f.hook(), f.native_hook()):
                        self.assertEqual(result.returncode, 0, result.stdout+result.stderr)
                        self.assertIn('no independent review is recorded', result.stderr)
                finally:
                    f.doCleanups()

    def test_unresolved_real_findings_block_publication(self):
        artifact=COMPACT.replace('## Findings\nNone.','## Findings\n| F1 | P1 | Incorrect normal behavior | unresolved |')
        self.commit(artifact)
        result=self.hook();self.assertEqual(result.returncode,2,result.stdout+result.stderr)
        self.assertIn('unresolved P1',result.stdout+result.stderr)
        self.assertEqual(self.native_hook().returncode,1)

    def test_historical_valid_record_remains_publishable(self):
        self.commit(HISTORICAL)
        self.assert_publication(0)

    def test_historical_minimal_tier_b_record_needs_no_new_field(self):
        source = self.repo/'src'; source.mkdir()
        (self.repo/'hooks/bash/example.sh').rename(source/'example.py')
        (self.repo/'plans/review.md').write_text('## Assumptions\nExisting assigned Task scope.\n## Test plan\nActual fixture checks.\n')
        self.git('add','.')
        self.git('commit','-q','-m','fix: assigned fixture #1\n\nReview-Tier: B\nSelf-Review: focused checks\nSelf-Review-Source: plans/review.md')
        self.assert_publication(0)

if __name__=='__main__':
    unittest.main()
