---
name: think
description: "Understand a requested change and choose a proportionate implementation approach. Use for features, fixes, refactors and architecture decisions; keep preparation brief when the approach is clear."
allowed-tools: Read Grep Glob
---

# Think First

Understand the outcome, relevant facts and consequences, then do the work. Preparation supports delivery; it is not a separate permission ceremony.

## Procedure

1. Read the request and relevant existing code, tests and prior decisions. Verify premises that affect the approach against the actual target branch. For a bug, inspect related callers and siblings where the same failure could occur.
For substantive changes, retain concrete evidence of preparation in the existing task or review: relevant documentation/source references, the facts they establish, and how those facts affect the approach. A claim that documentation was consulted, a role label or an artifact-present flag is not proof. Check current authoritative documentation when correctness depends on unfamiliar or changeable external behavior; do not invent citations or research. Reuse valid evidence rather than rereading unchanged material for ceremony.

2. Choose the simplest approach that meets the goal. Record material assumptions, tradeoffs and how the result will be verified. A short note in the existing task or PR is sufficient; use [the design workflow](design-workflow.md) for larger changes. Do not invent alternatives or a formal document when the method is already clear.
3. Use [task evidence and lifecycle](task-evidence.md) to bind actual session/task identity and target scope where the host requires it. Account for test and tool execution effects as well as edited files. Advance the same task to implementing when ready.
4. Implement, run relevant checks, review and deliver under [`self-review`](../self-review/SKILL.md). Fix discovered prerequisites within the existing grant. Continue independent work if a particular action is unavailable.

## Before an edit versus before a commit

An edit requires the host's actual own-task scope and implementing status where enforced. Investigation files, pre-mortem files, junior/senior comments and proof of posting are not universal pre-edit prerequisites. Existing companions are historical evidence; their absence does not create a permission requirement.

Review risk determines proportionate validation and publication review, not an organizational hierarchy before every edit. Use [`self-review`](../self-review/SKILL.md) for that contract. [`investigate`](../investigate/SKILL.md) and [`pre-mortem`](../pre-mortem/SKILL.md) are optional tools when uncertainty or consequences justify deeper work, or when the operator expressly requests them.

## Task scope

Use the actual target clone/worktree as `repo_root` and actual absolute `scope_paths`; the session cwd does not establish ownership. Scratch execution belongs to its physical target as explained in task evidence. Another task cannot authorize or block this one. Authorized operational work may use an explicit task ID without a GitHub issue. Do not dispose unfinished work or widen scope to conceal a refusal. Task scope checks modeled targets; it is not an operating-system sandbox. Before running project scripts or tools with indirect effects, inspect the relevant code/configuration and confirm those effects fit the actual grant. Repository ownership does not by itself authorize global installation, deployment or destructive operations.

For a new Task, use the installed scaffold's `python3 /absolute/installed/claude-configs-public/bin/new-task-gate.py --id 'owner/repo#123' --repo /absolute/owned/worktree --claim 'Scoped outcome' --scope /absolute/owned/worktree/path`. The helper resolves the current host session, creates exactly one new `planned` gate, and refuses to overwrite an existing record. Omit `--scope` only when the assigned scope is the named repository root. The resulting record documents intent; existing task phase, evidence and authorization requirements still apply.

Mutation gates are task-local and opt-in: only a current Task with an explicit binding can constrain its own lifecycle and scope. A missing task binding or a sibling task's gate must not stop ordinary independent work. Update a Task's gate file from its owning session with that Task selected. Remote mutations, protected Git actions, credentials, destructive operations and other specially guarded actions retain their own narrow checks.

If a hook reports that the selected Task's `repo_root` or origin differs from the expected target repository, treat that as a misbound task record: inspect the diagnostic and the physical target, then correct that Task's own `repo_root` and `scope_paths` to the intended clone/worktree and exact owned paths before retrying. Do not point the gate at the session/workspace repository, broaden paths, switch to another Task's gate, or route the same mutation through another tool to make the refusal disappear. If the target cannot be resolved safely, hold only that mutation and continue independent work.

Keep repository scope separate from host session identity. If the hook says `CRAFT_SESSION_DIR`/session identity is unresolved, points at another session, or fails its host binding check, changing `repo_root`, moving the Task file, or borrowing another session's gate cannot fix it. Use supported host controls to establish this session's literal identity and directory, then update only its own Task record. If the host binding cannot be repaired from the current role, report that exact runtime defect to the workspace steward while continuing unaffected tasks. When a pre-tool host error explicitly confirms the operation never ran, a single identical retry is reasonable for a transient failure; if it recurs, diagnose the host failure rather than changing the command or treating every task as blocked.

## Authority and completion

Existing task authorization covers ordinary implementation methods and repairs. Ask only for a material decision or authority that is actually missing; preserve explicit owner holds, protected operations and consequential external-action boundaries. A task-state file is not authority. Diagnose a refusal rather than retrying the same effect through another tool or actor. See [`strategic-agency`](../_strategic-agency-rules.md), [`autonomy`](../_autonomy-rules.md) and [`standing-approval`](../_standing-approval-rules.md).

Do not stop at a plan, status report, review handoff or completed preparation unit while eligible work toward the assigned outcome remains. Verify delivery in the intended environment; distinguish source readiness from deployed behavior.
