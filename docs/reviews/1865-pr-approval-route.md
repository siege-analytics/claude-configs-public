# Operator-owned PR actions review (#1865)

## Reconciliation with current develop

This is the historical review of the bundled commit `dcfffe61aac8b70b149035c1e116e9b9ae95e1a6` against `e6e71c03323de59abf6c0c484dbb58d93e3bdad8`. The normal merge of current develop (`aa0302cb88bccde8496def30ffe969fa6a5e92e8`) retains the already-reviewed implementation from #1867 and the v3.5.181 promotion (#1868). The approval, ready/close, merge and repository policy contracts below describe the earlier candidate only.

The effective implementation requires an independently installed private policy with exact repository and actor/author grants, an authorized review Task pinned to `review_head`, and a literal REST approval carrying the exact `commit_id`. Its existing operator-ready/close proof rules and pinned merge protections remain effective, including the scaffold exclusion. The historical wildcard policy, unpinned-submit CLI approval and weaker transition proof are excluded from the reconciled tree. No approval by Steve or Adam is required. The current hook and policy files are byte-identical to develop; regression evidence for the reconciled tree is recorded in the draft PR.

## Reserved test-receipt provider follow-up

The reconciled remote importer suite returned 849 passed, 11 failed (four receipt-read methods and seven failed subtests), one skipped and 3,688 passed subtests. The exact current develop baseline reproduced the same receipt failures. A direct probe confirmed that two malformed invocations of the reserved test-evidence provider were classified as errors by the parser but admitted by the ordinary unbound-local fallback. This is a positively identified action-specific protection request. The follow-up retains an explicit error marker for that provider and denies it before the ordinary unbound fallback. A correctly formed read or selected Task record retains its existing route.

Independent read-only review found a collateral false positive where a later shell command merely printed receipt-like options. The candidate hint is now restricted to the first literal invocation, an actual non-option Python script operand followed by `record`, and the required option names before the argument separator. The named provider still rejects malformed or compound direct invocations. Existing tests cover valid reads/records and malformed arguments; the new regression covers ordinary compound and inline Python operands and a renamed record provider. The remote baseline failures were reproduced without executing their requested mutations.

The focused tests pass with the policy interpreter and test interpreter aligned. The independent reviewer reran all previously failing methods successfully, verified the scoped denial and valid read/record lanes, and checked that ordinary taskless and dynamic protection behavior is preserved. Full-suite and new exact-head CI results are recorded in the draft PR. This is an action-specific correction; there is no global mutation gate or new operator approval requirement.

## Assumptions

Issue #1865 records the operator instructions. The first, from 2026-12-24, reads "If it's on one of my repos, remove the guard. I should be able to approve my releases". The operator then directed "Fix the guard". The hub relayed a wider operator decision on 2026-12-25: on operator-owned repositories, agents may approve a PR, and may mark ready, merge and close a PR authored by the operator's GitHub account. All of these run under the existing own-Task gate with a pinned head.

Steve and Adam are never gatekeepers; they only speed things up. No rule in this repository requires their approval. A repository search found only prose mentions, a ticket-assignee default and book credits, and no enforcement or review requirement.

The shared conditions for every route are:

- a verified current-session identity;
- an explicit Task binding;
- exactly one own-session Task with that identity, with status `implementing` and a role that is not read-only, review-only, reviewer, observer or comment-only;
- a gate field `pr_pin: {repository, number, head_sha}` that matches the literal target;
- the repository listed for that operation in the installed `hooks/github-operator-pr-policy.json`;
- no `GH_REPO` or `GH_HOST` override;
- one bounded live read showing the open PR with the same repository and number and a current head equal to the pin.

Each route then has its own rules.

- **Approve.** Only one standalone `gh pr review N --repo owner/name --approve` is admitted. Other approval spellings are tagged as unmodeled GitHub mutations and denied unconditionally. That covers bodies, other review modes, short or repeated flags, URL selectors, host-qualified repositories, environment assignments, wrappers, path-qualified `gh`, shell operators and redirects.
- **Ready and close.** `gh pr ready N --repo owner/name` and `gh pr close N --repo owner/name [--comment ...]` take a new branch of the existing mechanical transition proof. The live PR author must be a policy `operator_logins` account; ready also requires an open draft. The branch decides only when the bound Task pins this exact PR, and once selected every failure denies. Without such a pin, the pre-existing own-actor proof runs unchanged. The coordinator status guard still requires rollout evidence or N/A to close.
- **Merge.** Merge was already modeled and has no PR-author check. The canonical pinned form `gh pr merge N --repo R --merge --match-head-commit <sha>` goes through the merge-queue proof or `select_pr_task_mutation`. `self-review.sh` requires one direct `--merge` with a full head pin, and the admin form keeps its separate checkout-verified route. Merge is deliberately not a policy operation: the policy loader rejects a `merge` key, so no repository gains merge authority from this file. In particular, the scaffold repository's develop-to-main rule and protected branches are unchanged.

The policy lists the operator login `dheerajchand` and the same repositories for approve, ready and close: `electinfo/*`, `siege-analytics/claude-configs-public` and `siege-analytics/siege_utilities`. The integration token cannot read organization membership or collaborator permissions (HTTP 403). The siege-analytics entries are therefore the repositories this workspace uses, not a verified list of every operator-owned repository. Widening the list is a Tier C data change; the file is matched by the high-risk path policy.

Limits of these routes:

- The pin is written by the acting Task itself; only the repository allowlist and operator logins are operator-owned installed data.
- `gh pr review` has no head-match flag, so a push between the live read and the approval call is not detected. The exact-head merge pin remains the merge-time control.
- Wrapped `gh` invocations are a pre-existing gap that is not changed here for ready, close or merge. Examples are `GH_HOST=x gh ...`, `env ... gh` and `/usr/bin/gh`. They reach the generic local-path route on the base commit as well. The approval route tags them and denies them.

## Test plan

- Red first: against the base code, the new tests in `PullRequestApproval` and `OperatorPullRequestTransitions` fail (9 failed); the 5 passing tests are deny-only cases that the base already denied.
- `python3 -E -P -B -m pytest hooks/_test/task_keyed_gates.py -k "PullRequestApproval or OperatorPullRequestTransitions"`: 14 passed. The cases cover the following:
  - Allow: approve, ready and close on allowlisted repositories, through both the Task guard and the status guard.
  - Unchanged checks: close rollout evidence in the status guard, and merge classification.
  - Missing or mismatched state: missing Task, pin or binding; a pin for another PR; a stale or malformed pin.
  - Live PR mismatch: non-operator or bot author, moved head, closed or non-draft PR, mismatched number, URL or base, unreadable proof.
  - Repository and environment: non-allowlisted repositories, `GH_REPO` and `GH_HOST`.
  - Task grant: planned or read-only Tasks, and reviewer or observer session labels.
  - Command shape: extra options, two actions, composition, redirects, expansion, and inline environment or wrapped `gh` for approve.
  - Policy: strict policy parsing, including rejecting a `merge` operation.
- The full run of every test file that imports or exercises the two modules has these failures: 6 tests in `bin/_test/project_settings_bootstrap_test.py` (the core authoring CLI profile is not registered in this environment) and 4 tests in `hooks/_test/test_receipt_reads.py`. Each of these fails identically on the unmodified base checkout. After the last fix, `hooks/_test/task_keyed_gates.py` and `hooks/_test/coordinator_mechanical_completion.py` were rerun in full and pass.
- Manual probe: `coordinator-status-guard.sh` and `destructive-guard.sh` both exit 0 for the plain approval command. Unbound approval, composed approval and dynamic approval forms all exit 2 in `task-mutation-guard.sh`.

## Findings

P2: For approve, inline assignment prefixes, `env`/`command`/`sudo` wrappers and path-qualified `gh` bypassed the ambient override check through the generic local-path route; Resolution: fixed

P2: The pin is self-asserted and the approval head check is not atomic with the approval call; Resolution: documented design limit above, no hook-side fix exists

P2: The operator ready/close branch returned before the existing session-label check (`role::reviewer`, `role::observer`) that the own-actor proof enforces; Resolution: fixed

P3: An operator close needs only rollout evidence or N/A in the status guard, not the "Superseded by PR #N" landed-PR nomination that the own-actor close requires. This matches the operator decision to let agents close operator-authored PRs.

P3: On the operator route, a `cd` prefix is not compared with the Task root. `--repo` is mandatory and the checkout is not used there. A pin may name an allowlisted repository other than the Task's own, as the existing ready route already allows.

P3: The wrapped-`gh` gap still applies to other `gh` mutations, including ready, close and merge. It is pre-existing and left for a separate ticket so existing flows do not change here.

P3: The role denylist mirrors the existing routes and does not recognize role names such as `readonly`, and draft PRs are not refused for approval. Both are left unchanged to stay consistent with the existing routes.

## Independent review

A separate reviewer agent, given the diff and the goal but not the author's conclusions, reviewed the approval route. It ran the targeted tests and about 120 command variants through the real hook, both bound and unbound, and compared `action()` output against the base. It found no exploitable allow and no weakened existing check, and it reported the two P2 findings above; the first is fixed and covered by `test_inline_environment_and_wrapped_gh_cannot_reach_approval`. A second separate reviewer agent reviewed the ready/close branch and the policy loader. It ran the targeted Task-guard suite and the coordinator mechanical-completion suite, both passing. It found no exploitable allow and no weakened merge, issue or own-actor path. It reported the session-label P2, which is fixed and covered in `test_grant_binding_overrides_options_and_composition_are_denied`, and the P3 notes above. The hub's independent PR reader has not yet reviewed this change.
