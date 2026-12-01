## Assumptions
Goal source: ElectInfo Deep Think's report and the live `dheeraj@electinfo` CraftAgents session on 2026-11-30.
The session recorded `hooks/git/self-review.sh` refusing `gh pr merge 1009 --merge --match-head-commit 942035bd` because the local checkout's latest commit lacked review trailers. The command targeted PR #1009's remote head, and amending it would invalidate its exact-head review. Source `hooks/git/pr-base-guard.sh` permits `promote/*` to target `main`; the failure evidenced here is merge-time validation against the wrong commit object.

## Test plan
- `python3 hooks/_test/lean_publication_review.py` — all 50 publication-hook tests passed. A pinned full-SHA merge ignores unrelated local metadata; missing/abbreviated/duplicate pins and chained or newline-separated operations block; ordinary PR creation still requires review metadata; only one valid main promotion can use the review-venue exception.
- `bash hooks/_test/pr_base_guard.test.sh` — all 49 route scenarios passed, including repeated selectors, mixed long/short aliases, quoted shell fragments, GitHub global `-R`/`--repo` options, and `env` wrappers.
- `git diff --check` — passed.
- `uv run --with PyYAML==6.0.3 python bin/build.py` — completed package generation and validation. It reports pre-existing skill-quality warnings; the current checked-in skill inventory was refreshed, and no `dist/` artifacts changed for this hook fix.
- The hosted preflight exposed that `bin/build.py` alone leaves the checked-in skill inventory stale. `uv run --with PyYAML==6.0.3 python bin/skill-inventory.py` and `uv run --with PyYAML==6.0.3 python bin/generated-source-authority.py` regenerated the catalogs; the subsequent `... generated-source-authority.py --check` passed (199 sources, 808 artifact snapshots, 2952 generated mappings).
- The create-pr and merge skills now explicitly assign agents ownership of normal `develop` → `main` promotions and authorized rollback PRs, with the exact-head, checks, independent review, and Traffic Cop conditions retained.
- Hosted CI and runtime installation remain pending this commit and PR review.

## Findings
None in the focused fixtures. The fix is scoped to self-review metadata validation at merge time; other hooks, hosted checks, review requirements, branch protection, exact-head pinning and merge-queue policy remain active.

## Independent review
The independent review found and prompted fixes for eight bypasses across revisions: a chained command could carry one pinned merge and one unpinned merge; a quoted title token could spoof a main target; a main PR could hide a second PR or merge; a newline could hide a second publication effect; mixed long/short aliases could disagree while the guard counted them separately; quote-stripped parsing could hide an effective option fragment such as `--he"ad"`; global `gh -R` / `--repo` options could precede the `pr create` subcommand; and `env` assignments could hide the wrapped CLI. Both exceptions require one parsed publication effect plus one direct invocation, reject command separators, and classify routes from effective shell words after recognized global options and supported `env` operands. Regressions cover these cases. Request a fresh review of the resulting exact PR head before merge. PR #1530 is the review destination.
