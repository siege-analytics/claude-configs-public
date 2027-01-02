# Assign, label and merge with one plain command (#1943)

## Assumptions

Goal source: issue #1943 and its two comments. Agents must be able to assign and label tickets, merge their own pull request when its required checks pass, and deploy through the project's approved route. An independent review is not a precondition.

- Assigning and labeling were refused because `gh issue edit` and `gh pr edit` only had a route for title and body text. Every other option fell through to the unmodeled refusal in `hooks/lib/resolve-think-gate.py`.
- `gh pr merge` was refused twice. `select_pr_task_mutation` requires a Task whose checkout has the same origin as the pull request. Then `hooks/git/self-review.sh` requires the local `HEAD` to equal the pin. Only a required merge queue skipped both, and `develop` in this repository has no merge queue.
- All eight publication guards already ask one predicate, `github-merge-queue.py --queue-required`. A second proof there is the smallest change.
- GitHub reports `mergeStateStatus` for the exact head. It covers required checks, required reviews, conversations and up-to-date rules. `gh` refuses a blocked merge itself unless `--admin` is given.

## Test plan

- `hooks/_test/github_merge_queue.py`: 44 tests pass.
- `hooks/_test/task_keyed_gates.py`: 114 tests pass.
- `hooks/_test/github_project_scope.py`: 18 tests pass.
- The new proof was run read-only against real pull requests here. It accepted a clean one, and refused one that was behind and one with a wrong head. No merge was made.
- Each kept limit has a case that refuses: blocked, behind, conflicting, unknown and unstable states, no checks, moved head, draft, merged, another author, another repository, an unpinned or short head, `--admin`, `--auto`, `--delete-branch`, a composed command, an unreadable answer, a restricted Task, and a merge to `main` here that does not come from `develop`.

One existing assertion changed on purpose. `gh issue edit 123 --repo example/target --add-label done` was listed as refused; the issue asks for it to pass. The list now holds the same command with `--milestone`, which stays refused.

Limitation: the develop-to-main case is tested at function level, because the hook fixture is fixed to another repository.

## Findings

No critical findings.

- The route accepts only `--merge`. Repositories that allow only squash or rebase still need the Task route.
- A repository with no checks on the head is refused, because a head that was just pushed looks the same.
- An optional check may fail when another check is required. Each repository's list of required checks decides what matters.
- A session with a Task also skips the repeated local publication checks when GitHub shows the head ready. The Task's repository, state and role still apply. The document says so.

## Independent review

A separate reviewer session inspected the change before the last edits, with its own probes and mutation runs. It found no forbidden command that passes. Its findings and their results:

- The document said that Task sessions keep the local checks, and the code did not. The document is corrected.
- A moved head was refused without naming the command that works, and the test hid this. The refusal now names it, and the test uses a consistent fixture.
- Labels such as `C++` and logins such as `dependabot[bot]` were refused. They now pass, with tests.
- The `cd <worktree>` form had no test that it keeps its local checks. It has one now.
- The second refusal in `self-review.sh` gave the wrong advice. It now names the ready route first.

The reviewer has not seen the edits that answer these findings.
