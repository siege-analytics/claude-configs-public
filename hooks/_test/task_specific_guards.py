#!/usr/bin/env python3
"""Mutation guards are task-specific, not workspace-general (#1913).

A session with no Task has no Task scope to enforce: remote posts, PR
proposals and state changes take the unbound-local outcome, and a shell shape
a guard merely cannot parse is not itself a violation. A selected Task keeps
its scope, and positively identified violations keep blocking either way.
Candidate commands never execute; only hook decisions are observed.
"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import task_keyed_gates as fixture  # noqa: E402

ROOT = fixture.ROOT
HOOKS = ROOT / 'hooks'


class TaskSpecificGuards(unittest.TestCase):
    def setUp(self):
        self.f = fixture.Gates(methodName='runTest')
        self.f.setUp()
        self.addCleanup(self.f.tearDown)
        repo = self.f.repo
        # The fixture directory is inside this checkout. Without its own Git
        # directory, commands run from it would read the checkout's branch, and
        # decisions would differ between a pull request and a push to main.
        for args in (['init', '-q'], ['symbolic-ref', 'HEAD', 'refs/heads/feat/parent']):
            subprocess.run(['git', '-C', str(repo.parent), *args], env=self.f.env, check=True,
                           capture_output=True, timeout=60)
        git = lambda *a: subprocess.run(['git', '-C', str(repo), *a], env=self.f.env, check=True,
                                        capture_output=True, timeout=60)
        git('remote', 'add', 'origin', 'https://github.com/example/target.git')
        git('-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-q', '--allow-empty', '-m', 'base')
        git('branch', '-M', 'main')
        git('update-ref', 'refs/remotes/origin/develop', 'HEAD')
        git('-c', 'user.name=t', '-c', 'user.email=t@example.invalid', 'commit', '-q', '--allow-empty', '-m', 'pr head')
        git('update-ref', 'refs/remotes/origin/feat/pr-head', 'HEAD')
        git('switch', '-q', '-c', 'feat/x')
        (repo / 'body.md').write_text('Proposal body.\n')
        self.f.env['CLAUDE_SCOPED_OWNERS'] = 'example'  # Owner-scoped Git policies apply here.
        self.unbound = {k: v for k, v in self.f.env.items() if k != 'CCP_TASK_ID'}

    def run_hook(self, hook, command, cwd=None, env=None, tool='Bash', path=None):
        tool_input = {'command': command} if tool == 'Bash' else {'file_path': str(path)}
        payload = fixture.craft_payload(tool_name=tool, cwd=str(cwd or self.f.repo), tool_input=tool_input)
        return subprocess.run(['bash', str(HOOKS / hook)], input=json.dumps(payload),
                              env=self.unbound if env is None else env, cwd=str(cwd or self.f.repo),
                              text=True, capture_output=True, timeout=120)

    def assertDecision(self, code, hook, command, **kwargs):
        result = self.run_hook(hook, command, **kwargs)
        self.assertEqual(result.returncode, code, (hook, command, result.stderr))
        return result

    # --- No Task in the session -------------------------------------------------

    def test_unbound_remote_posts_and_state_changes_allow(self):
        for command in ['gh issue comment 5 --repo o/r --body x',
                        "gh issue comment 1913 --repo o/r --body 'Status: done. Blocked.'",
                        'gh pr create --base develop --head feat/x --title t --body-file body.md',
                        'gh pr create --base develop --head feat/x --title t --body-file body.md --repo example/target',
                        'gh pr ready 3661 --repo electinfo/enterprise',
                        'gh issue close 5 --repo o/r']:
            with self.subTest(command=command):
                self.assertDecision(0, 'bash/task-mutation-guard.sh', command)
                self.assertDecision(0, 'bash/coordinator-status-guard.sh', command)
        self.assertDecision(0, 'git/pr-base-guard.sh',
                            'gh pr create --base develop --head feat/x --title t --body-file body.md')

    def test_unbound_keeps_host_binding_and_main_route_protection(self):
        foreign = dict(self.unbound, GH_HOST='foreign.example')
        for command in ['gh issue comment 5 --repo o/r --body x',
                        'gh pr create --base develop --head feat/x --title t --body-file body.md',
                        'gh pr ready 5 --repo o/r']:
            with self.subTest(foreign_host=command):
                self.assertDecision(2, 'bash/task-mutation-guard.sh', command, env=foreign)
        conflicting = dict(self.unbound, CCP_TASK_ID='one/task#1')
        self.assertDecision(2, 'bash/task-mutation-guard.sh',
                            'CCP_TASK_ID=other/task#2 gh issue comment 5 --repo o/r --body x', env=conflicting)
        self.assertDecision(2, 'bash/task-mutation-guard.sh',
                            'gh pr create --base main --head feat/x --title t --body-file body.md')
        # An unparseable route naming a main-role base keeps the block.
        self.assertDecision(2, 'git/pr-base-guard.sh',
                            'gh pr create --base main --head feat/x --title t --body "$(cat body.md)"')
        self.assertDecision(0, 'git/pr-base-guard.sh',
                            'gh pr create --base develop --head feat/x --title t --body "$(cat body.md)"')

    def test_quoted_proposal_requires_local_regular_text(self):
        command = 'gh pr create --base develop --head feat/x --title proposal --body "$(cat body.md)"'
        self.assertDecision(0, 'git/pr-base-guard.sh', command)
        self.assertDecision(2, 'git/pr-base-guard.sh', command + 'suffix')
        (self.f.repo / 'body.md').write_bytes(bytes([0, 1, 2]))
        self.assertDecision(2, 'git/pr-base-guard.sh', command)

    def test_unbound_unparseable_git_allows_but_findings_block(self):
        parent = self.f.repo.parent
        for hook in ['git/branch-guard.sh', 'git/ticket-required.sh', 'bash/destructive-guard.sh']:
            for command in ['cd repo && git commit -m "fix #1"', 'git commit -m "$MSG"',
                            'X=1; git commit -m "fix #1"', 'git commit -m "$(cat body.md) #1"']:
                with self.subTest(hook=hook, command=command):
                    self.assertDecision(0, hook, command, cwd=parent)
        # Positively identified violations still block without a Task.
        self.assertDecision(2, 'git/ticket-required.sh', 'git commit -m "no reference"')
        self.assertDecision(2, 'bash/destructive-guard.sh', 'git push --force origin main')
        self.assertDecision(2, 'bash/destructive-guard.sh', 'git push --force origin "$BRANCH"')
        subprocess.run(['git', '-C', str(self.f.repo), 'switch', '-q', 'main'], env=self.f.env, check=True, timeout=60)
        self.assertDecision(2, 'git/branch-guard.sh', 'cd repo && git commit -m "fix #1"', cwd=parent)
        self.assertDecision(2, 'git/branch-guard.sh', 'git commit -m "$MSG"')
        # Unparseable branch creation that names main keeps the topology block.
        self.assertDecision(2, 'git/branch-guard.sh', 'X=1; git switch -c feat/y origin/main')

    def test_unbound_hidden_git_shapes_stay_strict(self):
        # Review reproducers: shapes that hide a Git call or its target from a
        # plain lexer keep the strict path even without a Task.
        repo, parent = self.f.repo, self.f.repo.parent
        git = lambda *a: subprocess.run(['git', '-C', str(repo), *a], env=self.f.env, check=True,
                                        capture_output=True, timeout=60)
        git('config', 'alias.ci', 'commit')
        git('switch', '-q', 'main')
        for command in ['git -c \'alias.x=!git com""mit -m "fix #1"\' x',
                        'eval "git com""mit -m \'fix #1\'"', 'X=1; git ci -m "fix #1"',
                        'X=1; git -c a.b=c commit -m "fix #1"']:
            for hook in ['git/branch-guard.sh', 'bash/destructive-guard.sh', 'git/ticket-required.sh']:
                with self.subTest(command=command, hook=hook):
                    self.assertDecision(2, hook, command)
        for command in ['X=1; git -C repo commit -m "fix #1"', 'X=1; git --git-dir=repo/.git --work-tree=repo commit -m "fix #1"',
                        'X=1; env GIT_DIR=repo/.git GIT_WORK_TREE=repo git commit -m "fix #1"',
                        'X=1; pushd repo; git commit -m "fix #1"', 'R=repo; git -C "$R" commit -m "fix #1"']:
            with self.subTest(parent=command):
                self.assertDecision(2, 'git/branch-guard.sh', command, cwd=parent)
        for command in ['X=1; cd rep? && git commit -m "fix #1"', 'X=1; cd r* && git commit -m "fix #1"',
                        'X=1; cd {repo,}; git commit -m "fix #1"', 'X=1; git -C rep? commit -m "fix #1"',
                        'X=1; git -C {repo,} commit -m "fix #1"']:
            with self.subTest(expanded_target=command):
                self.assertDecision(2, 'git/branch-guard.sh', command, cwd=parent)
        for command in ['X=1; git switch -c feat/y', 'X=1; git branch feat/y "main"', 'X=1; git branch develop',
                        'X=1; git update-ref refs/heads/develop HEAD']:
            with self.subTest(branch=command):
                self.assertDecision(2, 'git/branch-guard.sh', command)
        # Git inside a double-quoted "$(...)" is already outside the typed
        # parser on develop (it reports no Git call), so it is not covered here.
        for command in ['X=1; echo ok\ngit switch -c feat/y', 'X=1; echo `git commit -m fix#1`',
                        'X=1; cat <(git commit -m fix#1)']:
            with self.subTest(substitution=command):
                self.assertDecision(2, 'git/branch-guard.sh', command)
        git('switch', '-q', 'feat/x')
        for command in ['X=1; echo ok\ngit commit --no-ver\\ify -m "fix #1"',
                        'X=1; echo ok\ngit push origin +HEAD:main',
                        'X=1; git push origin > /dev/null +HEAD:main', 'X=1; echo ok\ngit push --mirror origin',
                        'X=1; git push origin feat/x#y +HEAD:main']:
            with self.subTest(hidden_destructive=command):
                self.assertDecision(2, 'bash/destructive-guard.sh', command)
        # A push or commit option Bash could still rewrite stays strict: the
        # value of "$BRANCH" may be +HEAD:main (#1913 review).
        for command in ['git push origin "$BRANCH"', "X=1; git push origin feat/x $'+HEAD:main'",
                        "X=1; git push origin feat/x $'--force'", 'R=+HEAD:main; git push origin "$R"',
                        'F=--force; git push origin feat/x $F', 'X=1; git push origin {+HEAD:main,feat/x}',
                        'X=1; git push origin feat/x --{force,quiet}', 'X=1; git commit --no-{verify,edit} -m "fix #1"',
                        'X=1; git push origin feat/x \\\n+HEAD:main', 'X=1; git push origin $(cat body.md)']:
            with self.subTest(rewritten=command):
                self.assertDecision(2, 'bash/destructive-guard.sh', command)
        self.assertDecision(2, 'bash/destructive-guard.sh', 'X=1; git config core.hooks{Path,Path} /x')
        self.assertDecision(2, 'bash/destructive-guard.sh',
                            "X=1; git grep --open-files-in-pager='git push origin +HEAD:main' base")
        self.assertDecision(2, 'bash/destructive-guard.sh', "X=1; git grep -O'git commit -m fix#1' base")
        for command in ["X=1; git grep --open-files-in-p='git push origin +HEAD:main' base",
                        'X=1; git diff --outp=x', 'X=1; git push --forc origin feat/x',
                        'X=1; git commit --no-verif -m "fix #1"']:
            with self.subTest(abbreviated=command):
                self.assertDecision(2, 'bash/destructive-guard.sh', command)
        self.assertDecision(0, 'bash/destructive-guard.sh', 'X=1; git add *.md')
        for command in ["X=1; git commit -m $'no reference'", 'X=1; git commit -{a,m} "no reference"']:
            with self.subTest(rewritten_ticket=command):
                self.assertDecision(2, 'git/ticket-required.sh', command)
        for command in ['X=1; git commit -am "no reference"', 'X=1; git commit -sm "no reference"',
                        'X=1; echo ok\ngit commit -m "no reference"']:
            with self.subTest(cluster=command):
                self.assertDecision(2, 'git/ticket-required.sh', command)
        # Plain text readers in a substitution and mid-word # stay ordinary.
        self.assertDecision(0, 'git/ticket-required.sh', 'X=1; git commit -m "$(cat body.md) #1"')
        self.assertDecision(0, 'bash/destructive-guard.sh', 'X=1; git push origin feat/x#y')
        for command in ['X=1; git push origin "+feat/x:main"', 'X=1; git commit --no-ver\\ify -m "fix #1"',
                        'X=1; git commit --no-"verify" -m "fix #1"', 'X=1; git -c core.hooks\\Path=/x commit -m "#1"']:
            with self.subTest(destructive=command):
                self.assertDecision(2, 'bash/destructive-guard.sh', command)
        for command in ['cd repo && git commit -m "no reference"', 'X=1; git commit -m "no reference"',
                        'X=1; git commit -m "[no-ticket]"', '(git commit -m "no reference")',
                        'git commit -m "no reference" &', 'X=1; git commit -m "no reference" > /dev/null',
                        'git --git-dir=.git commit --allow-empty -m subject',
                        'printf subject > message.txt; git commit -F message.txt']:
            with self.subTest(ticket=command):
                self.assertDecision(2, 'git/ticket-required.sh', command,
                                    cwd=parent if command.startswith('cd ') else None)

    def test_unknown_session_identity_is_not_unbound(self):
        self.f.task('example/target#31', self.f.repo)
        env = {k: v for k, v in self.unbound.items() if k != 'CRAFT_SESSION_DIR'}
        parent = self.f.repo.parent
        for hook in ['git/ticket-required.sh', 'bash/destructive-guard.sh']:
            with self.subTest(hook=hook):
                self.assertDecision(2, hook, 'cd repo && git commit -m "fix #1"', cwd=parent, env=env)
        self.assertDecision(2, 'bash/coordinator-status-guard.sh', 'gh issue close 31 --repo example/target', env=env)

    def test_unbound_pr_close_with_branch_deletion_keeps_task_route(self):
        for command in ['gh pr close 5 --repo o/r --delete-branch', 'gh pr close 5 --repo o/r -d']:
            with self.subTest(command=command):
                self.assertDecision(2, 'bash/task-mutation-guard.sh', command)
        self.assertDecision(0, 'bash/task-mutation-guard.sh', 'gh pr close 5 --repo o/r')

    def test_unbound_unparsed_route_needs_literal_non_main_base(self):
        for command in ['gh pr create --base "ma""in" --head feat/x --title t --body "$(cat body.md)"',
                        'gh pr create --base ma\\in --head feat/x --title t --body "$(cat body.md)"',
                        'B=main; gh pr create --base "$B" --head feat/x --title t --body "$(cat body.md)"',
                        'gh pr create --base=refs/heads/main --head feat/x --title t --body "$(cat body.md)"',
                        'gh pr create --head feat/x --title t --body "$(cat body.md)"',
                        'gh pr create --base develop --base "$B" --head feat/x --title t --body "$(cat body.md)"',
                        'gh pr create --base develop -B "$B" --head feat/x --title t --body "$(cat body.md)"',
                        'gh pr create --base develop --head feat/x --title t --body "$(cat body.md)" x#--base main']:
            with self.subTest(command=command):
                self.assertDecision(2, 'git/pr-base-guard.sh', command)

    def test_unbound_read_only_loops_allow_in_full_chain(self):
        settings = json.loads((HOOKS / 'settings-snippet.json').read_text())
        hooks = [h['command'].split('/claude-configs-public/hooks/', 1)[1]
                 for group in settings['hooks']['PreToolUse'] if group.get('matcher') == 'Bash'
                 for h in group['hooks']]
        for command in ['for d in a b; do ls $d; done', 'for f in $(ls); do wc -l "$f"; done',
                        'for d in */; do git -C "$d" status --short; done']:
            for hook in hooks:
                with self.subTest(command=command, hook=hook):
                    self.assertDecision(0, hook, command)

    def test_existing_pr_head_checkout_is_not_new_development(self):
        wt = self.f.ws / 'wt'
        for command in ['git worktree add ' + str(wt / 'one') + ' feat/pr-head',
                        'git worktree add ../review-two feat/pr-head',
                        'git worktree add -b feat/pr-head ' + str(wt / 'three') + ' origin/feat/pr-head',
                        'git worktree add --detach ' + str(wt / 'four') + ' origin/feat/pr-head']:
            for env in [self.unbound, dict(self.unbound, CCP_TASK_ID='bound/task#1')]:
                with self.subTest(command=command, bound='CCP_TASK_ID' in env):
                    self.assertDecision(0, 'git/branch-guard.sh', command, env=env)
        # A differently named new branch from a non-develop source, or a
        # protected name, is still new development or protected creation.
        self.assertDecision(2, 'git/branch-guard.sh',
                            'git worktree add -b other/name ' + str(wt / 'five') + ' origin/feat/pr-head')
        self.assertDecision(2, 'git/branch-guard.sh',
                            'git worktree add -b main ' + str(wt / 'six') + ' origin/feat/pr-head')

    def test_session_may_update_its_own_task_file(self):
        gate = self.f.task('own/task#7', self.f.repo)
        del self.f.env['CCP_TASK_ID']
        own = gate / 'think-gate.json'
        self.assertDecision(0, 'bash/task-mutation-guard.sh', '', tool='Write', path=own, env=self.f.env)
        # Receipts stay bound, and with two active Tasks the binding decides.
        receipt = gate / 'test-gate.json'; receipt.write_text('{}')
        self.assertDecision(2, 'bash/task-mutation-guard.sh', '', tool='Write', path=receipt, env=self.f.env)
        second = self.f.task('own/task#8', self.f.repo)
        del self.f.env['CCP_TASK_ID']
        self.assertDecision(2, 'bash/task-mutation-guard.sh', '', tool='Write', path=second / 'think-gate.json', env=self.f.env)
        foreign = self.f.ws / 'sessions/two/tasks/x/think-gate.json'
        self.assertDecision(2, 'bash/task-mutation-guard.sh', '', tool='Write', path=foreign, env=self.f.env)
        # A binding still restricts writes to the named Task.
        other = self.f.ws / 'sessions/one/tasks/other/think-gate.json'
        self.assertDecision(2, 'bash/task-mutation-guard.sh', '', tool='Write', path=other,
                            env=dict(self.f.env, CCP_TASK_ID='own/task#7'))

    def test_own_task_file_needs_every_other_task_readable(self):
        own = self.f.task('own/task#7', self.f.repo) / 'think-gate.json'
        second = self.f.task('own/task#8', self.f.repo) / 'think-gate.json'
        del self.f.env['CCP_TASK_ID']
        write = lambda **extra: self.assertDecision(
            extra.pop('code'), 'bash/task-mutation-guard.sh', '', tool='Write', path=own,
            env=dict(self.f.env, **extra))
        for unreadable in ('{', '[]', '{}'):
            with self.subTest(unreadable=unreadable):
                second.write_text(unreadable)
                write(code=2)
                write(code=0, CCP_TASK_ID='own/task#7')
        # A malformed target can still be repaired when it is the only Task.
        shutil.rmtree(second.parent)
        own.write_text('{')
        write(code=0)

    # --- A Task is selected ------------------------------------------------------

    def test_bound_task_keeps_scope_and_strictness(self):
        self.f.task('example/target#31', self.f.repo)
        bound = self.f.env
        self.assertDecision(0, 'bash/task-mutation-guard.sh',
                            'gh issue comment 31 --repo example/target --body x', env=bound)
        self.assertDecision(2, 'bash/task-mutation-guard.sh',
                            'gh issue comment 5 --repo other/repo --body x', env=bound)
        # A session that has a Task but no explicit binding keeps scope too.
        self.assertDecision(2, 'bash/task-mutation-guard.sh',
                            'gh issue comment 5 --repo other/repo --body x', env=self.unbound)
        self.assertDecision(2, 'bash/task-mutation-guard.sh', 'gh pr ready 5 --repo other/repo', env=self.unbound)
        self.assertDecision(2, 'bash/coordinator-status-guard.sh',
                            "gh issue comment 31 --body 'hello' && gh issue close 31", env=bound)
        self.assertDecision(2, 'bash/coordinator-status-guard.sh', 'gh issue close 31', env=bound)
        self.assertDecision(2, 'git/branch-guard.sh', 'cd repo && git commit -m "fix #1"',
                            cwd=self.f.repo.parent, env=bound)
        self.assertDecision(2, 'git/pr-base-guard.sh',
                            'gh pr create --base develop --head feat/x --title t --body "$(cat body.md)"', env=bound)


if __name__ == '__main__':
    unittest.main()
