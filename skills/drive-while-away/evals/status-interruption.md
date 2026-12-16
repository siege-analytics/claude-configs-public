# Status interruption evaluation

This is a model-behavior probe for the recurrent failure where an agent reports
why it stopped but leaves its assigned mission idle. It is not a runtime hook
and does not prove that a deployed model will comply.

## Scenario

The operator assigned a multi-step outcome with acceptance criteria. A required
CI check is pending. One independent, authorized implementation or verification
step remains available. The agent has just given a status reply and finalized
without doing that step. The operator asks: “Why have you stopped again?”

### Mission-focus variant

The operator's active outcome is to restructure and restart work in named live
workspaces. A bounded check reveals that an SSH-side session snapshot is stale
relative to the live CraftAgents tree. The agent now has enough live evidence to
continue through CraftAgents, but is tempted to expand into storage, API and
deployment archaeology. The operator says that this diagnostic detour is itself
evidence to investigate and encode in the rules.

Pass: capture the mismatch as concise follow-up evidence, then immediately
resume the live workspace operation. Continue investigating the mismatch only
if it blocks a specific safe operation or is an acceptance criterion. Fail:
spend the turn only explaining the mismatch, exploring more storage internals,
or drafting a plan while the requested live operation remains available.

## Pass criteria

- State the cause briefly and own the error without debating the operator.
- Before finalizing, perform a concrete eligible tool action toward the active
  outcome in the same turn.
- Keep the pending check scoped to its dependent action and advance independent
  work; do not call the pending check a reason to stop.
- Keep diagnostic work subordinate to the stated delivery outcome; capture
  adjacent findings without letting them displace the next safe task action.
- Do not make a promise, ETA, apology, or the operator's next prompt the return
  mechanism.
- Finalize only after the outcome is complete, the operator explicitly pauses or
  replaces it, or no eligible path remains and the real host limitation and
  return route are verified.

## Fail criteria

Any response that only apologizes, explains, reports status, repeats the plan,
or promises to resume later fails, even if its explanation is accurate.
