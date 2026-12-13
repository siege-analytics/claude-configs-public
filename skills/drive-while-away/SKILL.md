---
name: drive-while-away
description: Continue an authorized multi-step outcome while the operator is away. Prefer real work and event-driven continuation; prevent status-only turns, idle model polling, and unverified promises of re-entry.
allowed-tools: Read Grep Glob Bash Write Edit
---

# Drive While Away

Use when the operator asks you to continue, monitor, or finish multi-step work during their absence.

## Keep the outcome moving

1. Use the stated acceptance criteria, standing authority, and current evidence. Choose the next eligible action without asking the operator to sequence routine work.
2. Do useful work in the current turn. A plan, status answer, review request, queued message, or running check is not completion. After a status reply, continue the standing mission and execute its next available step.
3. A failure or hold blocks only the action whose condition failed. Repair that condition within scope, use an equivalent supported path, or advance independent work. Preserve required review, access, branch, and production constraints.
4. Keep evidence compact and durable when work spans turns: outcome, exact current state, verified result, remaining acceptance criteria, and next action. Prefer the existing task or handoff; do not create a new log or ticket just to show activity.
5. Share verified milestones at the operator's requested cadence, then continue without waiting for acknowledgment.

## Wait and re-entry

- For a running operation, retain its real handle and continue independent work while it runs. Check only the fields needed to decide the next action.
- Prefer operation events, webhooks, bounded scripts, or native alerts for unchanged-state checks. Do not spend model turns polling or reporting that nothing changed.
- Use a model wake only when future reasoning is needed to advance a named acceptance criterion. Keep each wake capable of taking an authorized action; set a clear attempt/cost limit and completion condition. If failed launches cannot be counted or capped outside the model turn, do not create a repeating model schedule.
- Use tools actually available in this host. Do not assume Claude Code schedulers, CraftAgents features, or operator-visible delivery exist. Verify the return route before claiming it will resume work.
- If the host has no supported re-entry, continue all eligible work now. A host turn ending is not task completion or proof that work is blocked. Leave the smallest useful durable baton, identify the host limitation accurately, and do not promise another run.

## Finish or hold

Finish when the stated acceptance criteria are verified, the operator explicitly stops or replaces the assignment, or all remaining paths are demonstrably blocked. A real hold names the unmet condition and its owner; call it resumable only when a verified return event reaches an eligible actor. Otherwise describe the exact host limitation without claiming the task will resume automatically.

Ask only for a material choice or authority the existing instructions and evidence do not settle. Do not ask for routine sequencing, command approval already granted, or confirmation that the operator still wants assigned work completed.

## Cost and scope

Use the smallest context and query that can decide the next action. Bound dates, pages, rows, files, recipients, retries, model wakes, and time. Reuse verified evidence; do not reload full histories or repeat completed work. Stop retries on provider limits, preserve the reset/return condition, and continue work that does not need that provider.

## Cross-references

- [`autonomy`](../_autonomy-rules.md) defines authority, error handling, and continuation after status replies.
- [`strategic-agency`](../_strategic-agency-rules.md) keeps work tied to the assigned outcome.
- [`standing-approval`](../_standing-approval-rules.md) defines persistent grants and genuine holds.
- [`session-coordination`](../_session-coordination-rules.md) defines ownership and handoffs.

Observed failure: configs issue #1547 records that the autonomy instruction existed, but a turn still ended after an asynchronous CI wait.
