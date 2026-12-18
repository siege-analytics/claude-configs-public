# Self-review: session return and cleanup contract (#1547)

## Assumptions

- A completed monitor run has a task-scoped terminal state distinct from the monitored mission's state.
- If the host offers no terminal state, a durable receipt can record the accepted outcome and that limitation; it must not misrepresent an `in-progress` board item as closed.
- The changes affect instruction/evaluation text and generated catalogs; they do not change the runtime host or provider.

## Test plan

- `python3 bin/validate-local.py --mode refresh --step-timeout 300` — passed after refreshing generated inventories and manifests.
- `git diff --check` — passed.
- Confirm the eval requires readback before marking/archive and separately verifies the monitored mission remains under its owner.

## Findings

- No replay plus no observed failure must not trigger a duplicate model turn.
- Cleanup must read back the bounded run's authorized terminal state before applying its marker and archive state.
- The monitored mission remains independently owned and is not closed by the monitor's terminal state.

## Independent review

- Requested from the local docs-first Deep Think successor for the updated exact PR head; pending.
