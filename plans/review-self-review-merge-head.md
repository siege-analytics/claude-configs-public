## Evidence and decision

Goal source: ElectInfo Deep Think and the live `dheeraj@electinfo` CraftAgents
sessions on 2026-11-30.

Two distinct gates were involved in production PR work:

- The `self-review` publication hook could reject `gh pr create --base main`
  before the independent review venue existed.
- The task-scoped source-proposal path in `hooks/lib/task_actions.py` accepted
  only `--base develop`. The live EI source test explicitly rejected `--base
  main`, so the actual universal mutation gate still blocked an agent from
  opening a promotion PR even when `pr-base-guard.sh` recognized a `promote/*`
  head. PR #1530 initially changed the Git hook and prose but omitted this
  runtime path. That was not a deployed fix.

TC's D-5 ruling is split: agents may open a pinned, already-reviewed
`promote/*` → `main` PR after the repair is deployed and passes a fresh live
check; a human remains responsible for merging into `main` until B1–B3 are
resolved. The source change therefore admits only a typed PR-creation action
with the explicit `main` base and `promote/*` head. It does not authorize
merging, deployment, or a generic main-targeted feature PR.

## Current implementation

- `task_actions.py` permits the existing `develop` source-proposal path and a
  narrow `main` promotion path from `promote/*`; it returns the actual base in
  the typed action record.
- Source proposal tests cover allowed promotions and reject feature or release
  branch names on `main`.
- `self-review.sh` retains only the single admitted main-PR creation exception;
  the local-HEAD merge bypass has been removed.
- `create-pr`, `merge`, and `self-review` instructions state that agents open
  the promotion request and a human performs the main merge under current D-5.

## Local verification

- `hooks/_test/task_keyed_gates.test.sh`: 97 tests passed.
- `hooks/_test/source_pr_proposal_test.py`: 13 tests passed, including the
  positive promotion route through both the task gate and Bash guard.
- `hooks/_test/lean_publication_review.py`: 57 tests passed; main PR opening is
  admitted only through the route guard, and the self-review hook no longer
  grants a merge bypass.
- `bin/build.py` completed. Existing skill-quality warnings remain.
- Skill inventory, generated-source authority and review-risk metrics checks
  are current; `git diff --check` passed.

These results are for the current local tree. Hosted CI and independent review
must cover the final pushed SHA before merge.

## Acceptance criteria

1. Focused source-proposal and publication tests pass at the final commit.
2. The final PR head passes hosted CI and receives independent exact-head
   review.
3. The PR merges through `develop`; installed EI rules are then checked against
   the exact `main` source before and after update.
4. A fresh live EI task proves an agent opens the authorized pinned promotion
   PR without a human creating it; no merge occurs as part of that test.

Until all four are verified, D-5 remains open and the live universal mutation
gate must be reported as blocking this action.
