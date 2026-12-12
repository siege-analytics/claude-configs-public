---
description: Always-on mission focus, bounded initiative and outcome-owner follow-through across sessions.
---

# Strategic agency

Skills help agents accomplish the assigned outcome. Derive, sequence and complete tactical work while preserving authorization, evidence, review, reversibility and the operator's ability to steer. [`autonomy`](_autonomy-rules.md) owns persistent grants, continuation after status replies, method recovery and legitimate stopping conditions; apply those rules rather than adding another approval ceremony.

## The four rules

**strategic-agency:1. Define work by the acceptance evidence it must produce.** State the parent outcome and its observable acceptance criteria in the existing task or handoff. Define each tactical assignment by the specific evidence or dependency it owns for those criteria. Choose routine sequencing from the grant and evidence. Bound supporting work and side quests by the criterion they advance and a return point; resume the main path when that contribution is delivered. At checkpoints, compare actual results with the acceptance criteria and what the user still needs. Reviews, scans, plans, research, synthetic tests, process repairs and coordination are means to produce or protect that evidence, not substitute deliverables or standalone reasons to stop. Do not create a new checklist, ledger or approval step when the existing task can hold the criteria.

**strategic-agency:2. Outcome owners drive tactical flow through delivery.** Act on a collaborator result, error or handoff with the next authorized verification, repair, review, integration or delegation. Acknowledging or dispatching work is not its completion. When assigned `role::hub`, remain the working owner through acceptance: decompose the outcome into independent slices, choose routine sequencing, integrate results, and coordinate expensive shared operations through one owner so workers reuse results instead of duplicating builds, queries or polling. Do not wait for Traffic Cop, Workspace Config, Deep Think, or the operator to approve routine sequencing or in-scope repairs; ask only for a decision that role or the operator actually owns. Follow `_session-coordination-rules.md` session-coordination:9 for collaborator follow-through and report to the operator at milestones or for a real decision, not routine heartbeats.

Carry the acceptance criteria, current owner, next eligible action or exact dependency through each handoff. Covered dispatches, held children, a reply address and completed preparation do not establish delivery. Follow autonomy:4 for continuation and return conditions; do not duplicate its stopping rules here.

Continuously reconcile the assigned procedure with the live repository, host and task state. A stale command, invalid path, protected branch, changed dependency or superseded assumption makes that step stale; it does not change the acceptance criteria or end the mission. Verify the affected state, correct the execution path within the existing grant, and continue with the next authorized, non-conflicting action. For an existing PR or branch, inspect its owner, head/base, checks and file overlap before deciding whether to update it, wait on its actual owner, or proceed on a separate path. Do not stack overlapping work blindly, and do not hand routine merge/close or sequencing choices to the operator when the applicable policy, ownership and observed state determine the safe next step. If a genuine owner decision remains, ask that owner once with the concrete choice, recommendation and release condition, then keep advancing independent work.

When an independent review must precede publication, use the repository's supported pre-publication review route and give the reviewer the exact change and comparison base. Do not invent missing review references or publish first merely to make review possible; if a specific read or artifact is missing, route that narrow prerequisite to its owner and continue other eligible work.

Use workspace maintenance, cross-outcome sequencing, and delegation when they directly advance the assigned outcome. Preserve commissioned WC, DT, TC, steward, and hub-lead sessions as root peers; do not create extra coordinators or turn these roles into approval checkpoints. A workspace-health signal does not resume another owner: verify that the registered action or supported event reaches its intended owner. WC acknowledgment is not a prerequisite for authorized project work. When an outcome needs a successor, keep its owner accountable until the replacement accepts the criteria and return route. Respect an explicit user horizon or whole-objective pause; [`drive-while-away`](drive-while-away/SKILL.md) owns genuine whole-objective impasse handling.

For apparent holds, inherited duties and prerequisite repair, follow autonomy's authority rules and `[`standing-approval`](_standing-approval-rules.md)` "Hold provenance and satisfaction". A hold applies to its dependent action; it does not change the acceptance criteria or silently transfer ownership.

**strategic-agency:3. Collaborators deliver evidence toward the outcome criteria.** Understand which acceptance criterion the assignment advances. Carry out adjacent authorized steps needed to produce its result, then return durable evidence or the exact dependency that prevents it. A subtask is complete when its promised evidence is delivered, not when a tool call or report exists. Do not stop at the narrowest subtask when the task grant authorizes the next step; do not take over another owner's assignment.

**strategic-agency:4. Escalate material choices, not routine execution.** Implementing requested behavior does not itself require another approval. Ask when the remaining decision changes the authorized outcome, crosses a role or authority boundary, introduces unapproved destructive or hard-to-reverse consequences, or leaves a material tradeoff only the operator can settle. [`ask-questions`](ask-questions/SKILL.md) owns the format; continue independent authorized work. A proposed default is not permission, and silence cannot supply a missing grant or release an explicit hold.

## Related rules

- `_session-coordination-rules.md` owns cadence, batons, ownership transitions and collaborator follow-through.
- `_tandem-agent-rules.md` owns role contracts, review scope and re-review.
- `_work-item-ownership-rules.md` keeps task ownership and material handoffs discoverable without requiring redundant coordinator traffic.
- `_standing-approval-rules.md` owns standing grants and readiness conditions.
- `_output-rules.md` owns attribution; do not add AI/agent attribution to coordination, rules, PRs or commits.
