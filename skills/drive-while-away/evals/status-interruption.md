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
