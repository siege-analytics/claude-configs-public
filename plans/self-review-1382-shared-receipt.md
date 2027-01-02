# One test receipt for both hook sets (#1382)

## Assumptions

Goal source: the newest comment on issue #1382. A push from a worktree of this repository runs the installed guard and the worktree's own pre-push hook. Both must accept the same test receipt and refuse the same missing or stale one.

- The installed guard keeps session evidence in a private folder named after the repository's Git directory. The worktree hook looked inside the worktree, where the installed guard does not allow the file.
- `hooks/lib/enrolled-workspace.py` computes the same folder from the account's home directory and the Git directory. The installed enrollment record must accept the worktree first. The path is never taken from an argument or the environment.
- A Craft session, a repository without enrollment and a consumer package keep the old lookup.
- The lookup names a folder only. The receipt checks for session, Task, repository and source content are unchanged.

- The new helper decides which receipt is read, so it is registered as a high-risk file in `catalog/review-risk-policy.json`. The dependency snapshot in `bin/_test/review_risk_test.py` has the new edge.

## Test plan

- `bin/_test/project_settings_bootstrap_test.py` has a new test with an enrolled linked worktree and a bound session. Both guards refuse without a receipt, accept the recorded one and refuse it after the source changes. It also covers another session, a changed `HOME`, a folder that others can read, and a missing enrollment record.
- The test runs the test guard of each hook set, not a complete push.
- The lookup was run read-only on a real enrolled worktree and returned the installed guard's folder.
- `hooks/_test/read_allowlist.test.sh` covers `gh run watch`, which only reads and now passes, and `gh run rerun` and `gh workflow run`, which stay refused.

## Findings

No critical findings.

- An enrollment record that exists but is invalid prints the reason and keeps the old lookup. That accepts nothing that was refused before.
- The change takes effect in a worktree as soon as the worktree has it. The installed guard already reads the right folder.

## Independent review

None. The operator decided on #1943 that a review is advice and not a precondition.
