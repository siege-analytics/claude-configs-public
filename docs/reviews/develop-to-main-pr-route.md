## Assumptions

Goal source: the operator's request to repair the local Siege Utilities Hub's inability to create a pull request.

The observed SU promotion is a reviewed `develop` tip proposed to `main`. The PR-base and self-review hooks already recognize that direct route, but `hooks/lib/task_actions.py::github_pr_proposal` accepted only `promote/*` or task-authorized `release-backport/*` heads for `main`. This inconsistency forced a duplicate `promote/*` branch, whose push then hit the separate commit-review gate. The repair accepts only the exact `develop` head for the canonical promotion while keeping the existing task-scoped backport validation and all review, CI, merge, and deployment requirements.

## Test plan

- `git diff --check` — passed on the patch in the source checkout and again in the isolated feature worktree.
- `python3 -B hooks/_test/lean_publication_review.py` — 63 tests passed, including the direct `develop` → `main` task-gate route and an unapproved feature-head denial.
- Independent Tier C review — requested from the SU reviewer; not yet received.

## Findings

The PR proposal parser rejected the documented and separately accepted `develop` → `main` route. Resolved by admitting exactly `base == "main" and head == "develop"`; ordinary feature heads remain rejected, and `release-backport/*` still requires the existing exact Task authorization.

No authorization to merge, bypass CI, or deploy is added by this change. It only permits opening the review venue for the canonical promotion.

## Independent review

Pending. The actual reviewer must inspect this exact revision before the enforcement change is merged.
