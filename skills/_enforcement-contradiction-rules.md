---
description: "When a gate, hook or instruction blocks permitted work, identify the protected invariant and failed predicate, then repair the cause within the existing grant or use a supported equivalent. Keep the mission and independent work moving; evidence and escalation support repair but are not prerequisites to it. Provenance: #590-#603."
---

# Enforcement failure recovery

Enforcement exists to protect real invariants. Respect a valid block, but do
not mistake every block for a reason to stop the mission. When a gate or
instruction prevents an authorized action, diagnose the exact predicate and
repair the failure point within the existing grant. A status report, packet,
ticket, or request for renewed permission is not the repair.

## Classify the observed failure

Use the exact block output, command/action, current task state and relevant
rule or hook. Read only what is needed to identify the failure. Do not repeat a
mutation merely to reproduce a known block. A block is enough evidence when
its source and cause are clear; when they are not, perform bounded read-only
diagnostics.

1. **Valid prerequisite:** required work or review is genuinely incomplete.
   Complete it and retry the dependent action.
2. **Self-blocking gate:** the gate prevents the action needed to satisfy its
   own precondition. Repair the gate or its supported workflow at that point.
3. **False positive:** the gate blocks an action outside its protected
   invariant. Correct the matcher, scope or binding; do not disguise the
   command to slip past it.
4. **Instruction conflict:** applicable instructions require incompatible
   actions. Reconcile their scope and precedence in the source rules; keep
   genuine owner holds, required review and platform protections intact.
5. **Context mismatch:** a task, branch or session binding is stale or belongs
   to other work. Correct the binding through supported controls and preserve
   unrelated active state.
6. **Transient failure:** a first failure appears plausibly transient. Retry
   the exact operation once only when the host confirms no mutation occurred
   and the retry is safe. If it recurs, diagnose the cause rather than looping.
7. **External prerequisite:** access, service availability or a host capability
   is genuinely outside the current grant. Continue independent work and send
   one precise request to the owner who can satisfy it.

## Response

For the blocked action, identify its protected invariant and the failed
predicate. Then take the next applicable step:

- If the gate is valid, meet its actual prerequisite. A hold applies only to
  the action it protects.
- If the gate, binding or instruction is defective and its repair is within
  the current role and grant, fix the cause as part of the assigned work.
- If another supported method satisfies the same invariant and scope, use it;
  never use a tool, actor, metadata change or command disguise to evade a
  genuine protection.
- If the cause is outside the grant, preserve concise evidence in the existing
  issue, task or handoff and route the exact repair to its owner. Create a new
  ticket only when durable tracking is actually needed and the existing
  workflow does not already track the work.

In every case, continue all eligible work that the failed predicate does not
block. Keep the original objective and acceptance criteria open. Do not ask
for the same permission again when a standing grant or explicit authorization
already covers the repair. There is no special “emergency” phrase or second
authorization step for work already within that grant.

## Evidence and verification

Keep enough evidence to reproduce and assess a consequential gate repair:
the blocked action, observed output, gate/rule identity when available, the
invariant, the cause, the change, and the relevant validation. Put it in the
existing PR, issue or task. Do not require a fixed packet, separate ticket,
pre-mortem or provenance artifact before making the repair.

Preserve true-positive behavior when changing enforcement. Use targeted
regression checks when practical and required by the repository's normal
validation policy; a regression test is valuable evidence, not a reason to
leave an authorized repair untouched while setting up ceremony. Do not claim
the gate is fixed until the changed behavior has been validated at the level
the deployment path supports.

The classification reminder emitted by `block-classifier-guard` is diagnostic,
not a stop-work gate. Classify a recent block when its cause is clear, repair
it or meet its prerequisite, and continue the mission. If its exact cause is
still unknown, inspect the relevant gate promptly while other eligible work
continues.

## Not a contradiction

A correct gate that blocks work because its real prerequisite is missing is
working as designed. Complete that prerequisite or keep only the dependent
action on hold. A policy preference is not a broken gate; use the normal
owner and review path for policy changes. Neither case suspends unrelated
authorized work.

Do not disable a gate or weaken its invariant as a shortcut. A correction to
an overbroad or contradictory gate is a normal scoped repair, reviewed and
deployed through the repository's ordinary workflow.
