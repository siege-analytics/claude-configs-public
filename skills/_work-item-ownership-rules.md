---
description: Keep task ownership and updates discoverable without requiring a coordinator hierarchy or redundant status traffic.
---

# Work-item ownership

Use these rules when a task has a durable issue, ticket, board card, or project
record. The task's acceptance criteria and one accountable outcome owner are
the source of truth. A hub, steward, or coordinator is optional; coordination
must help deliver the outcome, not become a prerequisite or another reporting
loop.

## Rules

**work-item-ownership:1. Make ownership discoverable when the workflow needs it.**
Use the task system's existing owner or assignment field when it can identify
the accountable session. Add a `maintained-by: <session-id>` marker only when a
real out-of-band workflow needs deterministic routing and no existing field
provides it. Do not add comments, custom fields, or tracking tickets solely to
satisfy this rule. Keep the owner current through handoff; a marker does not
transfer ownership by itself.

**work-item-ownership:2. Deliver material changes to the people who need them.**
When a result, changed plan, blocker, or handoff affects another active owner,
send that owner the concise evidence and next action through the established
return route. Update the task's durable record at meaningful boundaries when
it is the canonical source of current state. If the operator is directly
driving the work, report to the operator instead of relaying the same update
through a coordinator. Do not send routine heartbeats or duplicate updates
already visible in the shared task record.

## Ownership and continuation

Every active outcome has one accountable owner, acceptance criteria, a next
executable action, and a return route. A coordinator may sequence dependent
outcomes or dispatch independent work when that reduces total delivery time;
it does not own every worker's reporting loop. Apply [`autonomy`](_autonomy-rules.md) after
status questions or peer updates; this file owns task ownership and routing.

At handoff, identify the successor, transfer the durable task state and return
route, and keep the current owner accountable until the successor accepts and
makes useful progress. For session threading and retirement, follow
`_session-coordination-rules.md` and `[`stalled-session-recovery`](stalled-session-recovery/SKILL.md)`.

## Cross-references

- `_strategic-agency-rules.md` defines mission focus and tactical follow-through.
- `_session-coordination-rules.md` defines session ownership, dispatch, handoff,
  and lifecycle.
- `_tandem-agent-rules.md` defines role boundaries and review independence.
- `_output-rules.md` prohibits AI or agent attribution in messages, rules, PRs,
  and commits.
