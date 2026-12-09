## Assumptions

Goal source: the operator's request to repair the local Siege Utilities Hub's inability to create a pull request.

The observed SU promotion is a reviewed `develop` tip proposed to `main`. The PR-base and self-review hooks already recognize that direct route, but `hooks/lib/task_actions.py::github_pr_proposal` accepted only `promote/*` or task-authorized `release-backport/*` heads for `main`. This inconsistency forced a duplicate `promote/*` branch, whose push then hit the separate commit-review gate. The repair accepts only the exact `develop` head for the canonical promotion while keeping the existing task-scoped backport validation and all review, CI, merge, and deployment requirements.

## Test plan

- `git diff --check` — passed on the patch in the source checkout and again in the isolated feature worktree.
- `python3 -B hooks/_test/lean_publication_review.py` — 63 tests passed, including the direct `develop` → `main` task-gate route and an unapproved feature-head denial.
- Independent Tier C review — CodeRabbit reviewed the full PR diff at commit `acabfb0d1b30e4fd34ffe0e19c46e8593642454a`; no actionable comments were generated. The review check passed. Review record: [CodeRabbit review](https://github.com/siege-analytics/claude-configs-public/pull/1607#issuecomment-7558921193).

## Findings

The PR proposal parser rejected the documented and separately accepted `develop` → `main` route. Resolved by admitting exactly `base == "main" and head == "develop"`; ordinary feature heads remain rejected, and `release-backport/*` still requires the existing exact Task authorization.

No authorization to merge, bypass CI, or deploy is added by this change. It only permits opening the review venue for the canonical promotion.

## Independent review

CodeRabbit inspected the proposal gate, its regression tests, and the aligned guidance at the reviewed commit above. No actionable findings remain. Any later commit in this PR is limited to updating this review record and its generated inventory; it does not change the reviewed behavior.
