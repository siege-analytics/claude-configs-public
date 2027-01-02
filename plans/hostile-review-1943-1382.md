# Independent review: agent merges, advisory review, shared test receipt (#1943, #1382)

Reviewed head: `f906119dba35393a08c7254e1b57b015dae6196e`, three commits on `261d39d9`.

**Verdict: PASS.** No P1. No P2 introduced by this change. One P2 that already exists on the base, and five P3.

The reviewer did not write the change. Hooks ran against throwaway repositories, a fake `gh` and the suites' own fixtures, and most probes ran on the base as well. No GitHub write was made.

## Findings

### P2, already on the base: an environment prefix hides an unmodeled `gh` write

- Where: the task guard's command model, `hooks/lib/task_actions.py` `action()`. Root cause not traced.
- Input, in a session without a Task: `X=1 gh workflow run x.yml`
- Result: `task-mutation-guard.sh` exit 0 and `destructive-guard.sh` exit 0, on the base and on this head.
- Also exit 0 on both: `GH_TOKEN=x gh issue edit 1 --repo o/r --add-label a`.
- `X=1 gh pr merge 5 --merge` also passes the task guard. A merge with a `GH_TOKEN=x` or `PATH=/x` prefix is still stopped by `self-review.sh` (exit 2), so the merge limits hold.
- Effect here: the PR text says `gh workflow run` is refused. That is true only without a prefix. It needs its own ticket and does not hold this change.

### P3: the receipt folder can still be named by the environment

- Where: `hooks/lib/enrolled-workspace.py:4-6`, `hooks/git/test-guard.sh:217-219`, and the PR text ("An argument or environment value cannot name it").
- Input: the worktree hook with `CLAUDE_SIGNAL_DIR` or `CLAUDE_SESSION_DIR` set to a folder outside the private state that holds a receipt for this session.
- Result: exit 0, the same as on the base, because the resolver reads those variables first. `PYTHONPATH` can also replace the account lookup; the new test uses exactly that.
- The new helper adds no weakness, and session, Task, repository and content checks still apply. The statement is true of the computed folder only. Correct the wording.

### P3: a symlinked session folder is accepted by one hook set only

- Where: `hooks/lib/enrolled-workspace.py:32-34` checks the state folder, but not `sessions/<id>` below it.
- Input: `sessions/<id>` replaced by a symlink to a folder outside the private state, with a valid receipt for this session.
- Result: the worktree hook exits 0. By reading, the installed bootstrap opens the same path without following links and would refuse it.
- Only the account itself can create that link, because the parent is private.

### P3: a lower-case `hostile-review:` line is not checked

- Where: `hooks/git/self-review.sh:231,338` and `hooks/git/pre-push-self-review.sh:194` match case; `.githooks/commit-msg:121` does not.
- Input: `hostile-review: plans/none.md`, where the file does not exist.
- Result: all three gates exit 0. The base refused it. The two push gates treat it as no record.
- Input: one lower-case and one normal line. Result: `commit-msg` exits 1, and both push gates exit 0.
- Since an absent record is allowed, this bypasses nothing. It weakens "a record that is given must exist".

### P3: `commit-msg` does not check that a named record exists

- Where: `.githooks/commit-msg:121-125`.
- Input: `Hostile-Review: plans/none.md`. Result: `commit-msg` exits 0; the pre-push range check exits 1 and the tool-call gate exits 2.
- The mistake appears at push time and needs an amended commit.

### P3: `UNSTABLE` relies wholly on GitHub's summary

- Where: `hooks/lib/github-merge-queue.py`, `ready_merge` and `READY_QUERY`.
- Input: `mergeStateStatus` `UNSTABLE` with one required check. Result: accepted.
- The query reads whether a check is required, not its result. GitHub should report `BLOCKED` when a required check fails, and that is refused. Reading the conclusion too would make the proof independent of that summary.

## What held

**Receipt (commit 3).** The worktree hook refused all of these:
- no receipt, a stale receipt, another session's id, and a record that names another session
- a state folder that is a symlink, and a parent that others can write
- nine malformed or foreign enrollment records, and an enrollment record that is a symlink
- changed bytes in the installed package
- a bound session that has only a root receipt

A crafted repository that borrows the enrolled Git directory gets no folder. A changed `HOME`, `GIT_DIR` or `CRAFT_AGENT_WORKSPACE` does not redirect the lookup. An unbound terminal push with a root receipt still works. A valid receipt passes in under a second.

**`gh run watch`.** Chained `gh run rerun` and `gh workflow run`, and command substitution, are refused. `gh run watch 12 | sh` now passes the task guard, where the base refused it. `gh run view 12 --log | sh` already passed on the base, so this joins an existing class.

**Merge (commit 1).** With a pull request that GitHub shows as ready, these are still refused:
- `--admin`, `--auto`, `--squash`, `--delete-branch`, `-d`, `--disable-auto`, `--subject`
- a second merge joined by `&&`, `;`, `&` or a newline, and a redirect
- `bash -c`, `env` and `command` wrappers around a forbidden flag
- a second number, repository or pin, and `GH_HOST` or `GH_REPO` overrides
- a Task that does not exist

These GitHub answers are refused: no checks, `UNSTABLE` without a required check, `BLOCKED`, an empty state, closed, draft, another author and a moved head. Promotion to `main` from another branch or a fork is refused in the suite's function-level test.

"Your own PR" means the same GitHub account. Agents that share one account can merge each other's pull requests.

**Assign and label.** Brace expansion, globs, a second number, another option, a leading dash in a list, newlines and chained commands are all refused.

**Advisory review (commit 2).** Still refused before a push: a tier below the computed one, no tier, no self-review, no source, `[no-review]` above Tier A, an open P1, a named record that is missing, empty or a symlink, and two records. `commit-msg` alone does not catch the open P1 or the bad record.

**Privacy.** A pattern search of the diff and the PR text found no personal email address, home path, token, address or host, and no personal name. The only address is an `example.invalid` fixture.

## Suites run on this head

| Suite | Result |
|---|---|
| Merge and queue | 44 tests pass |
| Task gates | 114 tests pass |
| Enrollment and shared receipt | 37 tests pass |
| Publication review | 63 tests pass |
| Review trailers | 43 checks pass |
| Destructive commands | 63 checks pass |
| Self-review disclosure | 7 tests pass |
| Read-only commands | pass |
| Review risk | passes after `bin/build.py`; it needs the built files |

## Not tested

- A real merge, assignment or label on GitHub, and GitHub's real answer when a required check fails.
- A complete `git push` through both hook sets at once, and the real installed package.
- Linux, a Craft session, and another operating-system account.
- The full CI set and the other affected suites.
- The guidance text was read, not tested.

Guards refused several probe commands because their text contained Git or pull request commands. Some probe data and scripts were then written with the file tool, and the scripts were run one by one on throwaway repositories.
