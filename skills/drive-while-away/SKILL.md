---
name: drive-while-away
description: Continue authorized multi-step work during the operator's absence with bounded costs and a verified return path.
allowed-tools: Read Grep Glob Bash Write Edit
---

# Drive While Away

Use when the operator asks for continued or monitored work during their
absence. Follow [`autonomy`](../_autonomy-rules.md) for authority, failure recovery and stop
conditions; follow [`strategic-agency`](../_strategic-agency-rules.md) for acceptance criteria and delivery.

## Work and updates

- Choose the next action from the current task, grant and evidence. Do useful
  work now; do not spend a turn only reporting, planning or promising.
- Keep a compact durable baton in the existing task: outcome, acceptance
  evidence, current state, next action and owner. Update it at meaningful
  milestones and share verified results at the cadence the operator requested.
- A failure affects only the action that failed. Retry or use a supported
  alternative only when it preserves the same scope and protections. Record
  the exact unknown if a read remains unavailable, then continue other
  eligible work.

## Waiting and re-entry

- For a running operation, retain its real handle and advance independent work.
  Check only the fields that determine the next action.
- A waiting checkpoint records only the dependency it names; it does not suspend
  the turn or the mission. After recording it, immediately continue other
  authorized acceptance work and other active outcomes. Resume the dependent
  action when its completion event arrives or at a deliberate checkpoint during
  that work. Do not end a turn with eligible work left just because CI, review,
  a queue, or a remote response is pending.
- Prefer completion events or native alerts over model polling. Wake a model
  only when future reasoning can advance a named acceptance criterion; set a
  finite attempt/cost limit and a completion condition.
- Verify that the host can deliver the event to an eligible session. If it
  cannot, do not promise background continuation: finish eligible work now and
  leave the smallest useful baton with the exact host limitation. If a pending
  result is the only remaining path, use a verified wake mechanism; a status
  handle or an unverified promise to check later is not re-entry.

## Cost

Use the smallest relevant context and query. Bound dates, pages, rows, retries,
model wakes and time. Reuse verified evidence; do not reload transcripts or
repeat completed work. Stop retries on provider limits, preserve the reset or
return signal, and follow [`session-coordination`](../_session-coordination-rules.md) for recovery. Continue
provider-independent work. Report token or cost measurements only when the
host exposes them.

## Cross-references

- [`autonomy`](../_autonomy-rules.md) owns authority, continuation and legitimate stop conditions.
- [`strategic-agency`](../_strategic-agency-rules.md) owns mission focus and outcome delivery.
- [`session-coordination`](../_session-coordination-rules.md) owns session handoffs, lifecycle and provider recovery.
