## Assumptions
Goal source: ElectInfo Deep Think's report and the live `dheeraj@electinfo` CraftAgents session on 2026-11-30.
The session recorded `hooks/git/self-review.sh` refusing `gh pr merge 1009 --merge --match-head-commit 942035bd` because the local checkout's latest commit lacked review trailers. The command targeted PR #1009's remote head, and amending it would invalidate its exact-head review. Source `hooks/git/pr-base-guard.sh` permits `promote/*` to target `main`; the failure evidenced here is merge-time validation against the wrong commit object.

## Test plan
- `python3 hooks/_test/lean_publication_review.py` — all 57 publication-hook tests passed. A pinned full-SHA merge ignores unrelated local metadata; missing/abbreviated/duplicate pins and chained or newline-separated operations block; ordinary PR creation still requires review metadata; valid main promotions can use the review-venue exception, including through wrappers, `gh pr new`, and cross-fork heads.
- `bash hooks/_test/pr_base_guard.test.sh` — all 65 route scenarios passed, including repeated selectors, mixed long/short aliases, quoted shell fragments, GitHub global `-R`/`--repo` options, environment and command wrappers, help, `gh pr new`, and cross-fork branch suffix validation.
- `git diff --check` — passed.
- `uv run --with PyYAML==6.0.3 python bin/build.py` — completed package generation and validation. It reports pre-existing skill-quality warnings; the current checked-in skill inventory was refreshed, and no `dist/` artifacts changed for this hook fix.
- The hosted preflight exposed that `bin/build.py` alone leaves the checked-in skill inventory stale. `uv run --with PyYAML==6.0.3 python bin/skill-inventory.py` and `uv run --with PyYAML==6.0.3 python bin/generated-source-authority.py` regenerated the catalogs; the subsequent `... generated-source-authority.py --check` passed (199 sources, 808 artifact snapshots, 2952 generated mappings).
- The create-pr and merge skills now explicitly assign agents ownership of normal `develop` → `main` promotions and authorized rollback PRs, with the exact-head, checks, independent review, and Traffic Cop conditions retained.
- Hosted CI and runtime installation remain pending this commit and PR review.

## Findings
None in the focused fixtures. The fix is scoped to self-review metadata validation at merge time; other hooks, hosted checks, review requirements, branch protection, exact-head pinning and merge-queue policy remain active.

## Independent review
The independent review uncovered bypasses involving duplicate merge-head pins, chained merge commands, quoted text spoofing a main target, chained or newline-hidden publications, mixed long/short selectors, quoted option fragments, global `gh -R` / `--repo` options, `env` assignments, shell wrappers, and the `gh pr new` alias; it also found help being route-blocked and valid cross-fork heads being rejected. The fixes bind route classification to effective arguments, fail closed when a publication route cannot be resolved, align supported wrapper grammar with the shared publication parser, normalize `new` to `create`, exempt actual help flags, and validate the branch suffix of one GitHub `owner:branch` head. Only one resolved main-role PR-create effect uses the review-venue exception. Merge still requires one full SHA pin; other checks, review, branch protection, and queue policy remain active. Regressions cover these cases. A fresh exact-head independent review and hosted CI are still required before merge. PR #1530 is the review destination.
