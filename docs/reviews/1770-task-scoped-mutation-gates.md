## Assumptions

Goal source: issue #1770 and the standing Safety Kernel in `AGENTS.md` (K1, K5, K6). Mutation authority must remain per-task; an unrelated active task or shared workspace marker must not create a universal gate. Existing explicit GitHub task scope and scaffold branch topology remain in force.

I inspected `hooks/lib/task_actions.py`, `hooks/lib/resolve-think-gate.py`, `hooks/lib/github-mechanical-completion.py`, their affected tests, and the `self-review` skill. The local task resolver owns task selection; the mechanical completion helper provides live PR evidence. For the scaffold repository, normal promotion is feature branch to `develop`, then `develop` to `main`. A merge proof therefore must bind the selected canonical task ticket to the target PR, pin the reviewed head, and preserve this topology. For ordinary shell mutations, unsafe `sed` script forms (`e`, `w`, `r`, or script files) have effects outside modeled operands and must remain refused; explicit in-place targets are modeled local writes and must not create a workspace-wide gate.

## Test plan

Executed on the working diff:

- `bash hooks/_test/session_anchor_mistag.test.sh` — 12 passed.
- `bash hooks/_test/universal_mutation_gate_safelist.test.sh` — 60 passed.
- `python3 hooks/_test/task_keyed_gates.py` — 99 passed.
- `python3 hooks/_test/coordinator_mechanical_completion.py` — 33 passed.
- `python3 hooks/_test/github_project_scope.py` — 18 passed.
- `python3 hooks/_test/metadata_ssh_interaction.py` — 4 passed.
- `python3 hooks/_test/pr_create_body_status.py` — 4 passed.
- `python3 hooks/_test/metadata_comment_reporting.py` — 24 passed after CI exposed a stale assertion that expected the old unsupported-action diagnostic; the behavior remains a refusal and the assertion now checks the Task-scoped guard.
- `bash hooks/_test/session_signal_resolution.test.sh` — 18 passed.
- `python3 hooks/_test/reader_git_safety.py` — 24 passed.
- `python3 -m py_compile` on the changed Python implementation and test modules — passed.
- `python3 bin/build.py --check`, `python3 bin/generated-source-authority.py --check`, `python3 bin/skill-inventory.py --check`, `python3 bin/review-risk-metrics.py --check`, and `git diff --check` — passed.

The required GitHub CI for the new commit remains pending. No installation or runtime deployment is claimed from these local checks.

## Findings

The first CI run on this commit passed all checks except one stale diagnostic assertion in `metadata_comment_reporting.py`; the hosted job reported the same failure locally, and the corrected 24-test reporting corpus passes. The regression tests require refusals for unmodeled `sed` execution/file effects, reject a PR merge without a pinned head and same-repository task link, reject scaffold branch-flow violations, and ensure foreign task markers do not stop ordinary local edits. Compound SSH plus GitHub metadata mutations remain rejected. No unresolved P1 finding was identified in the current diff.

## Independent review

An independent hostile review inspected the current implementation and test diff after the fixes. It initially identified two blockers: mixed GitHub metadata plus SSH effects could inherit one task's scope, and PR merge proof lacked sufficient task/head/topology binding. The implementation restored compound-command refusal and added canonical task linkage, live pinned-head verification, and scaffold branch checks; the reviewer rechecked these corrections and reported no remaining blocker in the reviewed paths. The review was performed by `/root/pr1771_hostile_review`; the reviewed working tree corresponds to PR #1771 head `7b43a6e078cb99b81e92fbf18ed993369acb71cb` plus the changes described here. This is an internal review report, not a merged or deployed result.
