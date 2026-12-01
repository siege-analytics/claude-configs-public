## Assumptions

- D-5 authorizes an agent to open a reviewed `promote/*` to `main` pull request
  after the source repair is deployed and checked; it does not authorize merge.
- The existing typed source-proposal action is the runtime path reported by
  EI's Workspace Config and must agree with `pr-base-guard.sh`.
- `develop` remains the base for ordinary feature work.

## Test plan

- `bash hooks/_test/task_keyed_gates.test.sh` — 97 tests passed.
- `python3 hooks/_test/source_pr_proposal_test.py` — 13 tests passed, including
  an allowed promotion and negative feature/release branch cases.
- `python3 hooks/_test/lean_publication_review.py` — 57 tests passed.
- `uv run --with PyYAML==6.0.3 python bin/build.py` — completed.
- Skill inventory, source-authority, review-risk checks, and `git diff --check`
  passed on the local tree.

## Findings

- The source-proposal gate allowed only `--base develop`, so it rejected the
  promotion route even though the PR-base guard admitted `promote/*` to `main`.
- The prior self-review hook also contained a separate direct merge exception.
  It conflicted with TC's ruling that an agent may open the review venue while
  a human performs the main merge. That merge exception is removed.
- New behavior is narrow: explicit `main` plus `promote/*` is admitted for the
  typed PR-creation action. Feature and release branches remain rejected for
  main; promotion branches remain rejected for develop. No merge/deploy action
  was added.

## Independent review

Independent review by `review_main_pr_gate` found no concrete correctness or
security issue and recommended passing the change. The reviewer confirmed the
literal task-bound proposal shape, own-Task repository binding, canonical body
proof, `promote/*` restriction for `main`, and absence of merge/deploy authority.
They also ran the 13 source-proposal tests and five focused publication-route
tests, including invalid base/head, wrapper, alias and chained-command cases.

The prior GitHub PR checks cover an older SHA and are not evidence for these
changes. Do not merge until hosted checks pass on the current pushed head.
