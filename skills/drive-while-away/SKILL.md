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
- If the operator asks why work stopped or challenges a pause, answer in one
  sentence and immediately resume with the next eligible tool action. A status
  reply, apology or pending-check update is not a completed work chunk. Do not
  close the turn while an authorized action is available.
- Keep a compact durable baton in the existing task: outcome, acceptance
  evidence, current state, next action and owner. Update it at meaningful
  milestones and share verified results at the cadence the operator requested.
- When a guard interrupts eligible work, record the action, installed revision,
  denial and recovery in the existing ticket, plan or handoff. For a reproducible
  config defect, link the repair and verify the same action after deployment.
- A failure affects only the action that failed. Retry or use a supported
  alternative only when it preserves the same scope and protections. Permission
  to propose a repair is not permission to merge it. For a protected promotion,
  check which revision supplies the validator. Changing the candidate's copy
  does not change a validator run from the trusted base. If that leaves no
  permitted route, hold the promotion for its policy owner and continue other
  eligible work.
- A failed UI discovery, window binding, or launch proves only that route
  failed; it does not prove the app, workspace, or mission is unavailable. If
  the operator names another open window or reachable host, try that surface
  next. Otherwise use one documented alternate control path. If no supported
  path can perform the specific mutation, keep that mutation pending, state the
  exact limitation, and continue other eligible acceptance work. Do not repeat
  the same failed probe or turn a local access error into a mission stop.

## Waiting and re-entry

- When a worker returns its assigned result, leave that worker idle. Its owner
  applies [`strategic-agency`](../_strategic-agency-rules.md) to the remaining parent criteria, even if
  the worker queue is empty. An `in-progress` board status or a token count is neither a
  running operation nor a scheduled return.
- For a running operation, retain its real handle and advance independent work.
  Check only the fields that determine the next action.
- Apply [`autonomy`](../_autonomy-rules.md) principle 2 before leaving unfinished work waiting.
  Check the registration and its active recipient. After a failed wake or a
  second HOLD, the owner still owes the next eligible action, a verified
  bounded return, or a concrete escalation. Keep the receipt in the same task
  and continue independent work. Wake a model only when a named acceptance
  criterion needs its judgment.
- In Craft Agents 0.16.3, `sessionStatus=in-progress` remained after a model
  turn ended. The `sendMessage` RPC's `{accepted: true}` means the message was
  persisted and admitted (queued, steered, or a turn claimed); model streaming
  can still fail afterward. Check `isProcessing`, live operations and queued
  messages/events separately; status or admission alone does not prove useful
  work. If the accepted message is still queued for replay, do not resend it;
  continue independent work and recheck on a verified signal. If it is neither
  processing nor queued, inspect the recorded outcome. If it completed, verify
  and record the result; if it failed or was never admitted, inspect why and
  resume once through a supported control. If its outcome is unknown, do not
  duplicate it; continue independent work and recheck on a verified signal. For
  successors, follow [`runtime-context`](../runtime-context/SKILL.md) to verify model and provider, and
  check the effective permission mode: a Craft model-label change left the
  original connection locked, and `safe` created an Explore canary that could
  not write the authorized code change. Call the successor restarted only after
  it produces useful work against its assigned acceptance criterion.

## Cost

Use the smallest relevant context and query. Bound dates, pages, rows, retries,
model wakes and time. Reuse verified evidence; do not reload transcripts or
repeat completed work. Stop retries on provider limits, preserve the reset or
return signal, and follow [`session-coordination`](../_session-coordination-rules.md) for recovery. Continue
provider-independent work. Report token or cost measurements only when the
host exposes them.

Use [the status-interruption evaluation](evals/status-interruption.md) when
checking whether a model follows this response-boundary procedure. The cases
are behavioral probes, not a mechanical runtime guarantee.

## Cross-references

- [`autonomy`](../_autonomy-rules.md) owns authority, continuation and legitimate stop conditions.
- [`strategic-agency`](../_strategic-agency-rules.md) owns mission focus and outcome delivery.
- [`session-coordination`](../_session-coordination-rules.md) owns session handoffs, lifecycle and provider recovery.
