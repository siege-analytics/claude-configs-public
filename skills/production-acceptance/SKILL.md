---
name: production-acceptance
description: Carry an assigned production delivery through the project's release route and verify the intended capability in the actual target before closeout. Use for deployment, production rollout and delivery acceptance.
allowed-tools: Read Grep Glob Bash
tier: on-demand
owner: siege-analytics
status: active
last-reviewed: "2026-12-26"
verification: bin/_test/resolve_load_set_test.py, bin/_test/consumer_runtime_test.py
---

# Production Acceptance

## Establish the outcome and custody

Read the goal, acceptance criteria and current task scope. Identify whether the assigned outcome includes delivery to production. A design, implementation-only, review-only or staging-only assignment is complete at its stated acceptance boundary. If a delivery parent owns further work, return the verified result and next action to its accountable owner.

For a production-bound outcome, identify the actual project, environment and intended capability, the deployable change and the applicable release route. Use the exact project policy and supported runtime or operator interface. Determine the target from evidence, including its active revision or configuration where available. Branch names alone cannot identify what a service runs. Establish the accountable delivery owner and any actual scoped holds.

## Carry the delivery

The delivery owner advances the eligible implementation, integration, release and deployment steps within existing authority. Use [`merge`](../merge/SKILL.md) for reviewed merges and the project's release and deployment procedures. Preserve applicable review, protected checks, source permissions, data boundaries and explicit owner reservations. A production acceptance task supplies no new permission.

Verify each transition at its target. Keep the delivery parent active until its intended outcome is accepted, even when a finite implementation child has finished. If an action is genuinely held, record the exact blocker, next eligible or unblock action, return owner and supported return trigger on the existing task. Advance independent eligible work using [`autonomy`](../_autonomy-rules.md). A verified ownership transfer can end the former owner's assignment while the delivery parent remains active.

## Verify the capability

Collect proportionate evidence against the requested outcome:

- **Delivery target:** observe the expected release, image, build, revision or desired configuration applied to the actual environment. Resolve discrepancies with the project's source of truth.
- **Working result:** test the intended behavior through its normal production entry point using authorized, appropriately bounded verification. For a data pipeline, verify the requested population and current downstream outputs under [`definition-of-done`](../_definition-of-done-rules.md). A successful deployment event, passing CI or green health indicator verifies only its own stage.
- **Persistence:** when automated reconciliation, a scheduled run, configuration drift or restart can undo the result, verify the durable source of truth and observe the applicable reconciliation, repeat run or later read-back. Choose the smallest check that establishes persistence for this change. Report any remaining uncertainty and carry the required follow-up.

Record the evidence, actual target and release identity, expected versus observed behavior, and remaining limits on the existing task or delivery record. For a ticketed outcome, use [`close-ticket`](../close-ticket/SKILL.md) after its applicable evidence is verified. A scoped child can be accepted and retired while its accountable delivery parent continues. An unmet production criterion remains open with an owner and concrete next action.
