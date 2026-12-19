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
- `python3 hooks/_test/sed_stdin_reader.py` — 5 passed.
- `bash hooks/_test/universal_mutation_gate_safelist.test.sh` — 60 passed.
- `python3 hooks/_test/github_merge_queue.py` — 38 passed; the exact pinned queue admission route remains separate from ordinary selected-Task merge authority.
- `bash hooks/_test/session_signal_resolution.test.sh` — 18 passed.
- `python3 hooks/_test/reader_git_safety.py` — 24 passed.
- `python3 -m py_compile` on the changed Python implementation and test modules — passed.
- `python3 bin/build.py --check`, `python3 bin/generated-source-authority.py --check`, `python3 bin/skill-inventory.py --check`, `python3 bin/review-risk-metrics.py --check`, and `git diff --check` — passed.

The required GitHub CI for the new commit remains pending. No installation or runtime deployment is claimed from these local checks.

## Findings

CI exposed three issues and their fixes: a stale diagnostic assertion in `metadata_comment_reporting.py`; an over-tightened rule that made normal PR merges require extra live proof despite an already selected Task; and inconsistent `sed` parsing that allowed a substitution to mask unsafe shell composition. A second outdated assertion expected an unpinned PR merge to be denied even with an active Task; it now verifies that an active repository Task authorizes its own ordinary merge. Tests continue to deny unpinned merges with no selected Task, and the exact pinned merge-queue route retains its existing live queue proof. The shared sed reader grammar now controls standalone and composed read exemptions, rejects execution/write/file scripts, and permits multiple literal files for the safe numeric print form. Compound SSH plus GitHub metadata mutations remain rejected. No unresolved P1 finding was identified in the current diff.

## Independent review

An independent hostile review of the earlier implementation diff identified a mixed GitHub metadata plus SSH command that could borrow one task's scope. The compound-command refusal was restored and the reviewer rechecked it. The reviewer also examined the then-proposed merge proof; later CI and existing merge-queue regressions showed that proof duplicated and over-tightened the normal Task path, so it was removed. The current revision preserves the previously approved selected-Task merge model and leaves exact pinned queue admission to `github-merge-queue.py`. The independent review was performed by `/root/pr1771_hostile_review`; its scope predates the final CI-driven sed-reader consistency and ordinary-merge simplification, which are covered by the focused regression tests above. This is an internal review report, not a merged or deployed result.
