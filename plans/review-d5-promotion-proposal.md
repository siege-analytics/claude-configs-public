## Assumptions

> **Superseded status (2026-12-02):** The operator authorized agents to
> complete reviewed production PRs through the normal delivery route: use the
> exact, full-head-pinned merge queue when the server requires it, or the
> ordinary task-scoped merge path otherwise. The earlier human-only merge
> limitation is withdrawn. Independent review, required checks and verified
> server-side main protection still apply; direct merge bypasses remain
> prohibited.

- The promotion route admits only a reviewed `promote/*` source to `main`; the
  assigned agent can enqueue the exact reviewed head when a queue is required
  or use the ordinary task-scoped merge path when it is not, after required
  review, status checks and server-side release restrictions pass.
- The existing typed source-proposal action is the runtime path reported by
  EI's Workspace Config and must agree with `pr-base-guard.sh`.
- `develop` remains the base for ordinary feature work.

## Test plan

Earlier implementation checks on the initial PR head:

- `bash hooks/_test/task_keyed_gates.test.sh` — 97 tests passed.
- `python3 hooks/_test/source_pr_proposal_test.py` — 13 tests passed, including
  an allowed promotion and negative feature/release branch cases.
- Initial `python3 hooks/_test/lean_publication_review.py` — 57 tests passed.
- `uv run --with PyYAML==6.0.3 python bin/build.py` — completed.

Follow-up checks after repairing CI findings and the direct-merge regression:

- `python3 hooks/_test/github_merge_queue.py Queue.test_nonqueue_pinned_merges_skip_wrong_local_head_review_but_keep_other_guards Queue.test_verified_base_for_pinned_merge_distinguishes_develop_from_main Queue.test_only_policy_bases_are_exempt` — 3 passed.
- `python3 hooks/_test/lean_publication_review.py PublicationReview.test_merge_has_no_local_metadata_bypass PublicationReview.test_verified_develop_merge_skips_unrelated_local_head_metadata` — 2 passed.
- `python3 hooks/_test/quoted_publication_metadata.py QuotedPublicationMetadata.test_documentation_help_does_not_inspect_head_but_help_values_do QuotedPublicationMetadata.test_real_publication_remains_reviewed_and_scanned` — 2 passed.
- Full `python3 hooks/_test/github_merge_queue.py` — 36 tests passed; full
  `python3 hooks/_test/lean_publication_review.py` — 58 passed; full
  `python3 hooks/_test/quoted_publication_metadata.py` — 13 passed.
- `uv run --with PyYAML==6.0.3 python bin/_test/review_risk_test.py` — passed
  after updating the expected helper invocation digest/count for the two new
  queue-helper calls in self-review.
- `bash hooks/_test/review_risk_policy.test.sh` — 16 passed;
  `python3 bin/review-risk-metrics.py --check` — current.
- `python3 bin/_test/language_scope_test.py` and `python3 bin/_test/data_scope_test.py` — passed after regenerating their stale fixtures.
- `python3 bin/language-scope.py --check`, `python3 bin/data-scope.py --check`,
  `python3 bin/progressive-loading-metrics.py --check`, and `git diff --check` — passed.
- The hosted run on PR head `ca6e1e2968c0b1d18229caacb3556a92e5082866` failed before these follow-up fixes: stale language-scope and data-scope fixtures, plus a self-review regression on pinned develop merges. Those findings are addressed in the current working tree; hosted checks have not yet run on the repaired head.

## Findings

- The source-proposal gate allowed only `--base develop`, so it rejected the
  promotion route even though the PR-base guard admitted `promote/*` to `main`.
- The prior self-review hook contained a hard-coded human-only production merge
  refusal. The follow-up removes that refusal for verified merge-queue requests
  while retaining normal task and publication checks for non-queue merges.
- CI exposed that stale generated language/data fixtures fail deterministic
  scope checks. Both fixtures were regenerated and their focused tests pass.
- CI also exposed that a global `gh -R/--repo ... pr merge` spelling was not
  accepted by the new merge classifier. Literal global repository selectors
  are now normalized before the existing strict merge grammar; wrappers,
  shell operators, incomplete pins, and unverified PR head/base remain denied.
- New behavior is narrow: explicit `main` plus `promote/*` is admitted for the
  typed PR-creation action; only the exact pinned queue operation is exempt
  from local task gates when branch rules require a merge queue. Feature and
  release branches remain rejected for main; promotion branches remain
  rejected for develop. Queue admission does not bypass checks or review.

## Adversarial review notes

- Attack: target `master` or another production alias rather than `main`.
  Mitigation: every production-role name used by the branch guard is blocked;
  tests iterate the same alias set.
- Attack: pin a PR but substitute a different repository, PR number, URL, or
  current head after classification. Mitigation: the bounded read verifies the
  returned canonical URL, repository, number, and 40-character head against
  the parsed target before returning the base; failures remain blocked.
- Attack: use a global `--repo` selector or shell composition to escape the
  grammar. Mitigation: only literal leading `-R`, `--repo`, or `--repo=` forms
  are normalized; shell operators/globs and wrappers are rejected, and the
  normalized command still passes the established pinned-merge classifier.
- The latest hosted preflight found the review-risk test's expected helper-call
  inventory was stale after the self-review calls were added. A hostile
  follow-up then found the inventory scanner also missed the negated `if !`
  `--classify` invocation, so the initially updated count still undercounted
  actual calls. The scanner now recognizes that shell form; expected count is
  three, and the measured digest records all three calls. Full review-risk and
  policy tests pass locally after the correction.
- Residual: exact hosted CI on the repaired head is still required before
  merge. The current run exposed the review-risk inventory mismatch; its
  correction is in the follow-up and needs a fresh hosted run.

## Hostile review

The independent `review_main_pr_gate` reviewer found the production-base alias
bypass (`master`) during an earlier adversarial pass. The implementation now
blocks every production-role alias and a parameterized regression test covers
them. In its fresh review of this exact working tree, the reviewer returned
**ACCEPT**, confirming the alias denial, strict PR identity/head/base binding,
fail-closed behavior when GitHub verification fails, and separation from UMG's
task/queue decision. No merge or deployment authority was added.

The same reviewer then found that the review-risk test inventory could omit
the `if ! python3 ... --classify` call. This follow-up changes the scanner to
record negated conditional invocations, expects all three helper calls, and
retains the existing mutation check that proves removal of any discovered call
changes the inventory. The reviewer independently enumerated all three calls,
confirmed the new digest, and removed the exact `--classify` line to verify the
inventory check fails. It returned **ACCEPT** for this correction.

## Independent review

Independent review by `review_main_pr_gate` on the initial implementation
confirmed the literal task-bound proposal shape, own-Task repository binding,
canonical body proof, `promote/*` restriction for `main`, and absence of
merge/deploy authority. It also ran the 13 source-proposal tests and five
focused publication-route tests. During follow-up review of the direct-merge
repair, it found a concrete production-alias bypass (`master`); that was fixed
and covered with a parameterized negative test. Fresh review of the current
working tree by `review_main_pr_gate` returned **ACCEPT**. It verified PR
number, repository/URL, full head SHA, and base binding; confirmed that every
production-role alias is blocked and only a verified develop merge skips
unrelated local-HEAD metadata; and confirmed that UMG still owns task scope and
queue admission. The reviewer also checked global `-R/--repo` parsing and the
targeted tests.

The prior GitHub PR checks cover an older SHA and are not evidence for these
changes. Do not merge until hosted checks pass on the current pushed head.
