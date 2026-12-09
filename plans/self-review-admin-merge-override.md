## Assumptions

The operator's standing instruction allows authenticated repository admins to override the config's blanket `--admin` denial, including for solo-project work. Prior instruction still prohibits direct REST merge. This change makes the override precise and auditable while retaining per-task repository scope and local review evidence. Reviewed `hooks/lib/task_actions.py`, `hooks/lib/github-merge-queue.py`, `hooks/lib/resolve-think-gate.py`, `hooks/git/self-review.sh`, `skills/create-pr/SKILL.md`, `skills/merge/SKILL.md`, and `docs/pinned-merge-queue.md` to trace where the conflict arose and where authorization is decided.

## Test plan

- `python3 -B hooks/_test/github_merge_queue.py`: passed, 38 tests in 354.8 seconds. The four focused admin/queue tests and the standalone repository-resolution subprocess-failure test passed.
- Full package build, inventory, progressive-loading metrics, language/data-scope fixtures and checks, review-risk metrics, staged review-risk classification (Tier C), and `git diff --cached --check`: passed after the package build and final catalog generation.
- Staged scanner exits 1 on inherited findings (77 total); no new prose finding. AST comparison for the two changed production Python files: 77 candidate findings versus 85 on `origin/develop`, with no new finding class or message after test coverage was added for the new subprocess failure path. Raw scanner output: `/tmp/admin-merge-staged-scan.log`; baseline: `/tmp/admin-merge-base-current-ast.log`; candidate AST: `/tmp/admin-merge-candidate-ast.log`.
- Independent authorization-focused review found two P1 issues (target binding and self-review hook path). Both are fixed and covered; reviewer confirmed no remaining implementation blocker. Durable review notes: `plans/hostile-review-admin-merge-override.md`.

## Findings

The previous instructions and implementation disagreed: PR guidance said never use admin bypass, while the mutation hook refused every `gh pr merge --admin` form before task resolution. The new route admits only one direct `gh pr merge` from the task's repository checkout with one named strategy and a full expected-head pin. Repository selectors, wrappers, chaining, malformed flags and REST remain denied. The accepted form receives no hook queue exemption, keeps local pinned-head/review checks, and goes through ordinary task-scope resolution. `gh repo view` must resolve to the checkout's GitHub origin and ambient repository overrides fail closed. GitHub verifies the authenticated actor's admin role and applies its platform override.

The first hosted topology check exposed a second mismatch: local commit guidance accepted `[task: ...]`, but protected develop/main validation requires a numeric same-repository issue reference. Updated the commit skill to describe the actual host requirement and updated existing issue #1546 to reflect the current standing admin override decision. Issue #1207 now clarifies its `--admin` denial applies to queue-exemption eligibility; the separate pinned admin route is governed by #1546. The PR commit references #1546, and the retried hosted topology check passed.

The full build regenerated `dist/RULES_BUNDLE.md`, changing the trusted legacy-bundle input used by progressive-loading metrics. I regenerated and staged `catalog/progressive-loading-metrics.json` after the package build, then confirmed the metric check passes. Future builds should run before refreshing that metric.

Changing the commit guidance also altered measured skill sizes in the checked-in language/data fixture snapshots. Regenerating those fixtures restored the exact source/consumer measurements; both fixture suites and both snapshot checks pass.
