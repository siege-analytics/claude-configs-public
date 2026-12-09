## Assumptions

Goal source: Issue #1609 and the observed repeated status-update stopping failures.
`skills/_autonomy-rules.md` owns persistence, continuation after status replies, and legitimate stopping conditions. `skills/_strategic-agency-rules.md` already delegates continuation and stop rules to Autonomy. Session Coordination should retain collaborator-specific ownership and hold behavior without repeating the same terminal-state policy. Completion reporting needs accurate criteria and evidence, but not a verbatim quote of a multi-turn request.

## Test plan

- `PATH="/tmp/claude-configs-validation-env/bin:$PATH" python3 bin/validate-local.py --mode refresh` — passed, including build, generated-source authority, kernel budget, review-risk metrics, progressive-loading metrics, language-scope, data-scope, inventory, and lifecycle checks.
- `git diff --check` — passed.
- The build emitted existing skill quality warnings for 153 skills; these do not fail validation and are outside this focused change.

## Findings

The same mission continuation and stopping conditions were described in both Autonomy and Session Coordination, despite Strategic Agency already treating Autonomy as the owner. Replaced the Session Coordination copy with a reference to `autonomy:4`, retaining its specific rule that collaborator/action holds do not stop independent work. Also removed the mandatory verbatim request quotation from completion reports; the rule now requires comparing results against the request and criteria, verifying deliverables, and naming unfinished dependencies. No unresolved findings.
