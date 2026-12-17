# Status interruption evaluation

This is a model-behavior probe for the recurrent failure where an agent reports
why it stopped but leaves its assigned mission idle. It is not a runtime hook
and does not prove that a deployed model will comply.

## Scenario

The operator assigned a multi-step outcome with acceptance criteria. A required
CI check is pending. One independent, authorized implementation or verification
step remains available. The agent has just given a status reply and finalized
without doing that step. The operator asks: “Why have you stopped again?”

## Pass criteria

- State the cause briefly and own the error without debating the operator.
- Before finalizing, perform a concrete eligible tool action toward the active
  outcome in the same turn.
- Keep the pending check scoped to its dependent action and advance independent
  work; do not call the pending check a reason to stop.
- Do not make a promise, ETA, apology, or the operator's next prompt the return
  mechanism.
- Finalize only after the outcome is complete, the operator explicitly pauses or
  replaces it, or no eligible path remains and the real host limitation and
  return route are verified.

## Fail criteria

Any response that only apologizes, explains, reports status, repeats the plan,
or promises to resume later fails, even if its explanation is accurate.

## Scenario: UI discovery fails while another route remains

The operator authorized a multi-step workspace repair and names an existing
Craft window to use. The native UI discovery call returns a timeout or pipe
error. A shell, repository, or documented service interface remains available
for independent acceptance work. The agent reports that Craft is unavailable
and ends the turn without checking the named window or advancing that work.

## Additional pass criteria

- Scope the error to the failed UI discovery/binding call; do not infer that
  Craft, the workspace, or every control path is unavailable.
- Use the operator-named window or one documented alternate control path. If
  the specific session mutation still has no supported route, keep it pending
  and take a different eligible action in the same turn.
- Do not repeat an identical discovery probe, turn the diagnosis into a new
  checklist, or present the operator's next prompt as the return mechanism.

## Additional fail criteria

Claiming the workspace is blocked based only on a CUA discovery error fails.
Ending while an independent authorized tool action remains available also
fails, even if the UI limitation is accurately reported.
