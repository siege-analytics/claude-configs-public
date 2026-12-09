---
description: Lean rules for coordinating multiple CraftAgents sessions. Keep one accountable owner by default; add sessions only when they materially improve delivery.
---

# Session coordination

Use this rule when two or more sessions need to coordinate. One capable owner per outcome is the default. A fixed hub/steward hierarchy is not the default architecture. Add a collaborator only for an independent deliverable, distinct expertise, required independent review, or a real sequencing decision whose benefit exceeds startup, context, supervision, and provider cost. Do not create a coordinator for work one owner can deliver directly.

## Roles and ownership

- **Outcome owner:** owns acceptance criteria, next action, implementation or delivery, and follow-through. Keep one discoverable owner for each active outcome.
- **Strategy and sequencing:** clarify product direction or resolve a material priority conflict when needed. Deep Think and Traffic Cop are optional capabilities, not required permanent sessions or approval checkpoints.
- **Workspace maintenance:** repair workspace configuration, skills, automation and session lifecycle when that work is assigned. Workspace Config is an optional capability, not a manager of other owners or a prerequisite for their execution.
- **Implementer or reviewer:** take an independent task or review when parallelism or review independence is real; return evidence to the outcome owner.

There is no required root roster or fixed parent-child shape. A session's parent follows its active task owner and return route; do not create role sessions to fill hierarchy slots. A message or assignment does not change ownership. A repair must preserve the existing owner, active children, durable state, and return route; a successor takes ownership only after accepting the baton and producing useful work.

## Durable project memory

Keep project knowledge in its canonical, durable project record rather than
making a successor reconstruct it from a predecessor's transcript. The
accountable outcome owner maintains the record; an assigned steward may do so
for that owner. Use the project's wiki for reusable decisions, verified facts,
and operating guidance. Keep changing mission state in the project task page,
board, or a concise status page, with links to evidence and implementation
artifacts. Do not put ElectInfo or another project's operational state in this
configuration repository's shared wiki.

Update the record at meaningful boundaries: a verified result, a decision that
changes the plan, a material blocker or resolution, a handoff, or completion.
Coalesce related changes. Do not journal each turn, create a new page for every
update, or reread the whole wiki. Keep one compact current-state section with:
objective and acceptance criteria; latest verified state and evidence date or
revision; next executable action and owner; active hold or live operation and
its return condition; links to detailed evidence. Move superseded state out of
the current section while retaining useful history by link.

At handoff, update or verify this record once, then give the successor the
relevant page/section and artifact links. The successor reads only the
necessary current section and follows its evidence links as needed; it does not
inherit or bulk-read transcripts. If the project has no wiki or durable task
record, use its existing board or repository docs. If none is available, create
one concise handoff artifact in the project's normal docs location. Record the
canonical link in the task and continue working if publication is unavailable;
do not make wiki publication a gate on independent work.

## Keep the mission moving

**session-coordination:1. Declare a scoped at-rest state when a reply will be delayed.** Name the thread or queue, what condition will let you resume, and the next signal. Pause only that dependency; keep other assigned work moving.

**session-coordination:2. Respect a partner's at-rest condition.** Do not ping that thread before its stated condition is met, except to report a genuinely new material event on a separate thread.

A status question, peer update, review, or progress checkpoint does not replace the standing mission. Answer it, process any material change, then continue the mission. Do not finalize merely because the latest message was answered. Finish when acceptance criteria are met, the operator explicitly stops or revokes the work, or every remaining path is demonstrably blocked and has a verified return mechanism. A hold blocks only the action it protects; keep independent authorized work moving.

**session-coordination:5. Ask the operator only for a real decision, using the question protocol.** Check prior instructions and available evidence first. Use [skill:ask-questions] for decision lists, collect and route answers, and do not ask again for settled choices. A missing answer blocks only its dependent action.

**session-coordination:6. Preserve the operator's control surface.** Bound foreground collaborator messaging into short batches and return with a concise checkpoint. An operator interruption or redirection takes effect immediately; resume any remaining independent work.

For a mission that asks for a change to be merged, released, published, installed, or deployed, that verified outcome is part of completion. A patch, passing local checks, open PR, approval, or queued deployment is an intermediate result. Own the remaining delivery steps through the requested outcome; when a required check or review fails, diagnose and resolve it, and keep other authorized parts moving. Report a blocker only after verifying that no available authorized path can advance the outcome and recording the concrete return route.

Every assigned thread has one accountable owner, a concrete next action, and an explicit return route. Coordinate across outcomes only when a dependency or priority materially changes; routine progress does not need a coordinator relay or permission request. The owner remains responsible until a successor accepts the baton in a clear handoff. Check material handoffs and collaborators before relying on their result; labels, queued messages, and timestamps alone do not prove progress.

**session-coordination:4. Hand off the baton explicitly.** Deliver the artifact with the next owner and next action stated plainly. The current owner retains responsibility until a successor accepts the objective, produces useful work, and receives the required thread and return context.

## Dispatch only when it pays

Before adding a session, identify the independent deliverable, why another owner is needed, and how its result returns. Reuse an existing suitable session when it can own the work without collision. Keep simple sequential work with one owner. Parallelize only independent lanes; preserve independent review where required. For implementation dispatch, apply `[skill:branch]`'s existing-work and worktree-isolation checks. Set an explicit parent at spawn, bounded mission, needed tools/permission mode, expected return channel, and retirement condition. Apply `[rule:tandem-agent]` and `[skill:hostile-review]` for their specific contracts rather than copying their full procedures here.

**session-coordination:7. Route model capability by role and task.** Default DT, TC, WC, and outcome-owning hubs/stewards to a high-capability Claude or Codex model for strategy, sequencing, integration, and acceptance; examples, if available, include Claude Fable/Opus and GPT-6 Astra or current equivalents. Keep reasoning effort proportional to the turn. Workers default to the least costly model that can meet their acceptance criteria; examples include Claude Sonnet and GPT-5.6 Sol/Terra or current equivalents. Use scripts for deterministic checks and transformations. Escalate workers when task complexity, failure evidence, or risk-critical review warrants it; keep independent security/correctness review on a strong model. Select from the live picker and provider capacity, not pinned IDs. Include model and reasoning in dispatches when supported; do not spawn or report solely to measure usage. Compare cost and quality where usage data exists before claiming savings. State material source/tool constraints in the dispatch. Do not launch recurring LLM sweeps that read every transcript, nudge idle sessions, or respawn a fleet by timer. Long-running outcome-owner hubs rotate by default to bound repeatedly reloaded context: checkpoint at 50% native context use, start one successor at 60%, and transfer before 70% when the successor accepts and completes a useful turn. Do not use transcript bytes as a substitute meter. Keep the handoff compact: active objective, acceptance criteria, current state, next action, holds, pending operation/return, durable artifact links, and only unfinished children with live work. Do not bulk-copy session directories, transcripts, caches, tool-output archives, or completed children. Keep the predecessor as owner until the successor's useful turn and thread/return transfer are verified; if that fails, continue in the predecessor. Workers without a hub role follow `[skill:stalled-session-recovery]` and do not rotate just because of age or context percentage. Deduplicate triggers, never create repeated successors, and do not scan transcripts to decide whom to rotate.

## Thread and session lifecycle

**session-coordination:8. Retire bounded sessions after their work and handoff are complete.** Keep one discoverable current owner for each active outcome. Do not maintain duplicate or spare sessions for fixed roles. Retire a predecessor only after its successor accepts the outcome and active children, durable state, and return routes transfer. Durable state includes files the predecessor owns: transfer and verify the required contents in the successor's session or a durable project location; references to an ancestor path do not transfer data. Keep the source until the copy is validated, and never copy credentials into a handoff. Archive a session only after confirming it owns no active work, unmerged change, unresolved return, required evidence, or live operation. Preserve its useful handoff first and use supported host controls; never infer disposability from title, age, label, or status alone. Follow `[skill:stalled-session-recovery]` for the copy manifest and validation steps.

When converting a legacy role-based tree, inventory its parent and child sessions and classify each by the outcome or bounded run it owns. Keep a session that still owns useful outcome work; transfer its acceptance criteria, decisions, durable artifacts, current owner, and return route to the chosen successor before retiring it. Keep independently useful children until their result is delivered, and reparent them only when the host supports it and the successor accepts ownership. Archive completed monitor runs, tests, duplicate role shells, and failed predecessors only after checking their latest replies and descendants. Do not recreate permanent WC, TC, DT, hub, or steward seats to preserve the old tree shape.

**session-coordination:9. Check collaborators after handoffs; do not set-and-forget.** Re-check after every material handoff, after any expected wait, and before making a decision that depends on collaborator output. Before saying a collaborator is done, stuck, paused, or safe to ignore, inspect both its current status and latest reply. Resume, redirect, retire, or report a bounded waiting state; when the operator asks about progress, inspect immediately. Apply `[rule:tandem-agent]` for role boundaries and authorization.

**session-coordination:3. Verify slow versus stuck before recovery.** Check the collaborator's actual operation, recent useful results, and host evidence; labels, timestamps, and timeouts alone do not prove progress or termination. Use `[skill:stalled-session-recovery]` when continuation has degraded or an opted-in outcome owner reaches its explicit rotation threshold. Outside that policy, elapsed time, transcript size, context percentage, or a quiet period alone is not a reason to spawn. Prefer supported compaction; keep the owner working while a necessary successor is prepared. Transfer once, verify the tree and return path, then retire the predecessor.

When a completed bounded run needs archival but the host is temporarily processing, record the exact session and terminal state and complete archival after it becomes idle. Cleanup is not a gate on independent work. “Done” closes only the bounded run, not the monitored mission.

## References

- `[rule:tandem-agent]` defines role authority, review independence, delegation boundaries, dispatch mechanics, and required preflight.
- `[skill:stalled-session-recovery]` defines evidence-based recovery and successor transfer.
- `[skill:drive-while-away]` defines unattended continuation and verified return paths.
- `[rule:output]` prohibits AI/agent attribution in messages, rules, PRs, and commits.
