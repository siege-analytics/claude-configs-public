## Assumptions
Goal source: [issue #1547](https://github.com/siege-analytics/claude-configs-public/issues/1547) and the user's request to simplify the instructions while testing them in local and EI sessions.

I inspected the current autonomy, strategic-agency, work-item-ownership, drive-while-away, and session-coordination rules. Autonomy already owns continuation, failure recovery and stopping. Strategic-agency and drive-while-away repeated several of those rules, while work-item-ownership repeated the status-resume sentence. The change removes that duplication and leaves each rule's distinct purpose in place. Session coordination remains the source for WC, DT, TC and hub roles. The EI canary needed 17 tool steps and had two failed instruction-preflight attempts before its read-only Airflow check succeeded; no token-cost metric was exposed. This points to a source/preflight overhead problem in addition to rule length, so this edit claims only a reduction in loaded rule text, not reduced billed usage.

The old three-file set contained 13,326 characters (estimated 3,333 tokens by the inventory's characters-divided-by-four formula); the new set contains 7,648 characters (estimated 1,914 tokens), a 43% content reduction. These are static content estimates, not provider usage measurements.

## Test plan
- `python3 bin/skill-inventory.py --check`: passed; generated inventory matches source.
- `python3 bin/build.py --check`: passed; all 200 skill/rule headers and references validated.
- `python3 bin/build.py --layout flat --dist /tmp/claude-configs-lean-flow-package`: passed; generated flat, Claude Code and Craft Agent artifacts from the changed sources. The build emitted its existing skill-quality warnings across the catalogue; they are unrelated to this refactor.
- `git diff --check`: passed before commit.
- Hosted PR CI is the next regression gate. Runtime acceptance remains pending fresh GPT task sessions in both local and EI CraftAgents after the updated package is installed.
- Token burn cannot be compared yet: the CraftAgents result view showed model and elapsed time/step counts, not token or cost totals.

## Findings
No unresolved defect was found in the revised text. The change preserves the scoped authority, explicit-hold, return-route, role-boundary and acceptance-evidence rules in their canonical owners. The duplicate status-resume instructions are replaced with links to autonomy; no new gate or ceremony is introduced. Deployment and runtime behavior are not claimed until the promotion and two session checks complete.

## Follow-up evidence from PR CI
Local reproduction while the first hosted run was active exposed two generated catalogs that the source edit changed but the original local checks did not refresh: `catalog/progressive-loading-metrics.json` and `catalog/generated-source-authority.json`. I regenerated both from the exact branch and verified their `--check` commands, along with `skill-inventory.py --check`, `build.py --check`, `kernel-budget.py --check`, `progressive_mount_test.py`, and `project_policy_coherence_test.py`. The initial hosted run failed in four validation groups; its full logs were still pending at the time of this review. It is not accepted. The branch is being updated with those derived artifacts and must pass a fresh CI run before merge.
