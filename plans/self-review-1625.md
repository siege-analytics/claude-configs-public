## Assumptions

Goal source: user's standing goal to repair and improve the Siege Claude Configs based on observed workspace failures, and the requested repair of PR #1625 before publication.

I compared `skills/KERNEL.md` on `origin/develop`, PR head `91124c4406799e2320f78025ca307baede0c2a85`, and the local repair. The PR had shortened the authorization boundary and scaffold installation contract. `bin/verify-enforcement.sh` pins the exact rendered kernel bytes, so changing the kernel requires updating that code-owned digest and regenerating the dependent catalogs. I consulted `skills/self-review/SKILL.md`, `skills/self-review/artifact-contract.md`, the kernel budget and generated-source-authority checks, and the verifier's negative-path suite.

## Test plan

Executed successfully:

- `python3 bin/_test/kernel_budget_test.py`
- `python3 bin/_test/session_hierarchy_test.py`
- `python3 bin/_test/kernel_budget_handlers_test.py`
- `python3 bin/kernel-budget.py --check` — 5,022 chars / 1,256 estimated tokens, within the 6,000 / 1,500 limits
- `python3 bin/generated-source-authority.py --check` — 199 sources, 808 artifact snapshots, 2,952 generated mappings current
- `python3 bin/skill-inventory.py` — refreshed the inventory to include this new self-review record; `catalog/skills-inventory.json` is the only additional generated file changed
- `bash -n bin/verify-enforcement.sh`
- `bash hooks/_test/verify_enforcement.test.sh` — 52 passed, 0 failed
- `git diff --check`

`python3 bin/validate-local.py --mode full` was started and passed multiple earlier groups, including package composition/selection, selected registration, review-risk, resolver delivery, language scope, and data scope. It was stopped after more than 34 minutes while running the repository's large sequential hook suite; it did not complete, so this record does not claim a full local pass. The first hosted run on commit `a26a241e` reported failures in review-risk, composition, and integrations. Local diagnosis showed that adding this review artifact had made the generated skill inventory stale. The inventory was regenerated, then the review-risk suite, review-risk policy tests, review-risk metrics check, and generated-source-authority check all passed locally. A follow-up commit must rerun hosted CI on the corrected inventory.

## Findings

P1: PR #1625 dropped the specific authorization boundary for history destruction; Resolution: fixed

P1: PR #1625 dropped exact current remote-main verification around workspace installation; Resolution: fixed

## Independent review

The separate read-only sub-agent `/root/hostile_review_1625` reviewed PR head `91124c4406799e2320f78025ca307baede0c2a85` plus the local repair. Its report is `plans/hostile-review-1625.md`. It independently identified both P1 omissions above and found no issue in the repair. Cross-provider review was not performed; it was preferred but not required.

