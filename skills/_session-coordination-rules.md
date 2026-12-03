---
description: Lean rules for coordinating multiple CraftAgents sessions. Keep one accountable owner by default; add sessions only when they materially improve delivery.
---

# Session coordination

Use this rule when two or more sessions need to coordinate. For ordinary work, one capable owner is the default. A hub/steward structure is useful only when work has independent parallel lanes, distinct expertise, a required independent review, or real cross-domain sequencing that outweighs startup, context, supervision, and provider cost. Do not create a coordinator for a task one owner can complete directly.

## Roles and ownership

- **Deep Think (CPO):** shape strategy, product outcome, and acceptance criteria with the operator. Keep delivery aimed at those outcomes; do not absorb implementation by default.
- **Traffic Cop (CTO):** maintain board ownership and dependencies across hubs. Reroute when a material result changes priorities or unlocks work. Do not interrupt healthy execution for routine status or become a permission gate.
- **Domain hub (dev lead):** own delivery in its lane. Direct workers only when parallelism is real, integrate their work, and deliver the outcome.
- **Workspace Config (COO):** maintain workspace configuration, skills, automations, session health, and hierarchy. Keep stewards and hubs able to do their jobs; do not become their manager or take over domain delivery.

WC, TC, and DT are peers at the workspace root. Hubs are root-level owners for their domains. Workers and reviewers belong under the hub that owns their work. A message or task assignment does not change parentage or ownership. A session repair must preserve the existing owner, children, durable state, and return route; a successor takes ownership only after accepting the baton and producing useful work.

## Keep the mission moving

**session-coordination:1. Declare a scoped at-rest state when a reply will be delayed.** Name the thread or queue, what condition will let you resume, and the next signal. Pause only that dependency; keep other assigned work moving.

**session-coordination:2. Respect a partner's at-rest condition.** Do not ping that thread before its stated condition is met, except to report a genuinely new material event on a separate thread.

A status question, peer update, review, or progress checkpoint does not replace the standing mission. Answer it, process any material change, then continue the mission. Do not finalize merely because the latest message was answered. Finish when acceptance criteria are met, the operator explicitly stops or revokes the work, or every remaining path is demonstrably blocked and has a verified return mechanism. A hold blocks only the action it protects; keep independent authorized work moving.

**session-coordination:5. Ask the operator only for a real decision, using the question protocol.** Check prior instructions and available evidence first. Use [`ask-questions`](ask-questions/SKILL.md) for decision lists, collect and route answers, and do not ask again for settled choices. A missing answer blocks only its dependent action.

**session-coordination:6. Preserve the operator's control surface.** Bound foreground collaborator messaging into short batches and return with a concise checkpoint. An operator interruption or redirection takes effect immediately; resume any remaining independent work.

For a mission that asks for a change to be merged, released, published, installed, or deployed, that verified outcome is part of completion. A patch, passing local checks, open PR, approval, or queued deployment is an intermediate result. Own the remaining delivery steps through the requested outcome; when a required check or review fails, diagnose and resolve it, and keep other authorized parts moving. Report a blocker only after verifying that no available authorized path can advance the outcome and recording the concrete return route.

Every assigned thread has one accountable owner, a concrete next action, and an explicit return route. Coordinate across hubs through TC when a dependency or priority actually changes; ordinary progress does not need to be relayed as a permission request. The owner remains responsible until a successor explicitly accepts the baton. Check material handoffs and collaborators before relying on their result; labels, queued messages, and timestamps alone do not prove progress.

**session-coordination:4. Hand off the baton explicitly.** Deliver the artifact with the next owner and next action stated plainly. The current owner retains responsibility until a successor accepts the objective, produces useful work, and receives the required thread and return context.

## Dispatch only when it pays

Before adding a session, identify the independent deliverable, why another owner is needed, and how its result returns. Reuse an existing suitable session when it can own the work without collision. Keep simple sequential work with one owner. Parallelize only independent lanes; preserve independent review where required. For implementation dispatch, apply `[`branch`](branch/SKILL.md)`'s existing-work and worktree-isolation checks. Set an explicit parent at spawn, bounded mission, needed tools/permission mode, expected return channel, and retirement condition. Apply `[`tandem-agent`](_tandem-agent-rules.md)` and `[`hostile-review`](hostile-review/SKILL.md)` for their specific contracts rather than copying their full procedures here.

**session-coordination:7. Choose provider, model, reasoning, and tools for task fit and live capacity.** Reserve scarce high-capability models for work that needs them; use scripts or metadata queries for routine inventory and health checks. State material source/tool constraints in the dispatch. Do not launch recurring LLM sweeps that read every transcript, nudge idle sessions, or respawn the whole fleet by timer. A designated long-running role may use an explicit rotation threshold `D`; a host event or metadata-only script can trigger one checkpoint and successor handoff at that threshold. Deduplicate it, transfer ownership and children once, and retire the predecessor after acceptance. Do not create repeated successors or scan transcripts to decide whom to rotate.

## Thread and session lifecycle

**session-coordination:8. Retire bounded workers after their work and handoff are complete.** Keep one discoverable current holder for each steward role and one current hub per active domain. Retire predecessors only after the successor accepted the work and children/returns are transferred. Archive a session only after confirming it owns no active work, unmerged change, unresolved return, required evidence, or live operation. Preserve its useful handoff first and use supported host controls; never infer disposability from title, age, label, or status alone.

**session-coordination:9. Check collaborators after handoffs; do not set-and-forget.** Re-check after every material handoff, after any expected wait, and before making a decision that depends on collaborator output. Before saying a collaborator is done, stuck, paused, or safe to ignore, inspect both its current status and latest reply. Resume, redirect, retire, or report a bounded waiting state; when the operator asks about progress, inspect immediately. Apply `[`tandem-agent`](_tandem-agent-rules.md)` for role boundaries and authorization.

**session-coordination:3. Verify slow versus stuck before recovery.** Check the collaborator's actual operation, recent useful results, and host evidence; labels, timestamps, and timeouts alone do not prove progress or termination. Use `[`stalled-session-recovery`](stalled-session-recovery/SKILL.md)` when continuation has degraded or an opted-in role reaches its explicit rotation threshold. Outside that policy, elapsed time, transcript size, context percentage, or a quiet period alone is not a reason to spawn. Prefer supported compaction; keep the owner working while a necessary successor is prepared. Transfer once, verify the tree and return path, then retire the predecessor.

When a completed bounded run needs archival but the host is temporarily processing, record the exact session and terminal state and complete archival after it becomes idle. Cleanup is not a gate on independent work. “Done” closes only the bounded run, not the monitored mission.

## References

- `[`tandem-agent`](_tandem-agent-rules.md)` defines role authority, review independence, delegation boundaries, dispatch mechanics, and required preflight.
- `[`stalled-session-recovery`](stalled-session-recovery/SKILL.md)` defines evidence-based recovery and successor transfer.
- `[`drive-while-away`](drive-while-away/SKILL.md)` defines unattended continuation and verified return paths.
- `[`output`](_output-rules.md)` prohibits AI/agent attribution in messages, rules, PRs, and commits.
