---
description: Lean rules for coordinating multiple CraftAgents sessions. Keep one accountable owner by default; add sessions only when they materially improve delivery.
---

# Session coordination

Use this rule when two or more sessions need to coordinate. Keep one accountable owner per outcome. Add a collaborator only for an independent deliverable, distinct expertise, required independent review, or a real sequencing decision whose benefit exceeds startup, context, supervision, and provider cost. Do not create a coordinator for work one owner can deliver directly.

## Workspace role levels

In a workspace using the Siege operating model, keep Workspace Config (WC), Deep Think (DT), Traffic Cop (TC), stewards, and domain hub leads as sibling sessions at the workspace root. Do not make WC the parent or manager of project hubs, stewards, TC, or DT. WC owns workspace operations and maintenance; DT supports product strategy and planning; TC manages boards, cross-hub sequencing, priorities, and rerouting. They coordinate with each other and with hub leads through direct messages and explicit handoffs, not by nesting peer roles.

Each hub lead owns its assigned outcome and coordinates its workers. Make a worker a child of the hub accountable for that worker's current deliverable; workspace-maintenance workers may be children of WC. If work is shared, keep one parent for the current owner and use messages or links for the other collaborators. Parentage records ownership and return routing, not who spawned the session or who has higher status. Preserve the same peer-root placement when respawning a role, then transfer only the workers and unfinished outcomes its successor accepts. Keep the designated roles; remove duplicates without flattening the tree.

## Roles and ownership

- **Outcome owner:** owns acceptance criteria, next action, implementation or delivery, and follow-through. Keep one discoverable owner for each active outcome.
- **Strategy (DT):** frame product direction and acceptance criteria; leave execution with the owning hub.
- **Traffic Cop (TC):** coordinate boards, priorities, dependencies, and reroutes across peer hubs without becoming their parent. Route implementation to a capable hub when it is the best owner; take bounded work directly when that is faster. A board update or one hub's hold must not pause unrelated hub work.
- **Workspace Config (WC):** own workspace configuration, skills, automations, and session lifecycle; keep project delivery with its hub owner.
- **Steward:** act as a workspace-level super-user for its assigned domain; stay a root-level peer and do not absorb unrelated hubs or workers.
- **Hub lead:** own a defined project outcome, coordinate and integrate its workers, and report completion and newly unblocked work to TC and affected peers.
- **Implementer or reviewer:** take an independent task or review when parallelism or review independence is real; return evidence to the outcome owner.

A role session is not a parent merely because it spawned another role or maintains the workspace. A message or assignment does not change ownership. A repair must preserve peer-root roles, each outcome owner, its active workers, durable state, and return route; a successor takes ownership only after accepting the baton and producing useful work.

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

## Collaborator waits and handoffs

Use [`autonomy`](_autonomy-rules.md) as the canonical policy for mission continuity, status replies, blockers, completion, and stopping. This rule owns collaborator state, routing, and handoffs.

**session-coordination:1. Scope waits on collaborator replies.** Name the thread or queue, release condition, and next signal. Apply [`autonomy`](_autonomy-rules.md) to the parent mission and independent work.

**session-coordination:2. Respect a partner's at-rest condition.** Do not ping that thread before its stated condition is met, except to report a genuinely new material event on a separate thread.

**session-coordination:4. Hand off the baton explicitly.** Deliver the artifact with the next owner and next action stated plainly. The current owner retains responsibility until a successor accepts the objective, produces useful work, and receives the required thread and return context.

**session-coordination:5. Ask the operator only for a real decision, using the question protocol.** Check prior instructions and available evidence first. Use [`ask-questions`](ask-questions/SKILL.md) for decision lists, collect and route answers, and do not ask again for settled choices. A missing answer blocks only its dependent action.

**session-coordination:6. Keep collaborator traffic concise.** Batch related messages and return a concise checkpoint. Apply [`autonomy`](_autonomy-rules.md) to operator interruptions, redirects, and the unfinished parent mission.

## Dispatch only when it pays

Before adding a session, identify the independent deliverable, why another owner is needed, and how its result returns. Reuse an existing suitable session when it can own the work without collision. Keep simple sequential work with one owner. Parallelize only independent lanes; preserve independent review where required. For implementation dispatch, apply `[`branch`](branch/SKILL.md)`'s existing-work and worktree-isolation checks. Set an explicit parent at spawn, bounded mission, needed tools/permission mode, expected return channel, and retirement condition. For Craft sessions, scope enabled sources to only those needed for the task's acceptance criteria; use no external sources when none are needed, and never inherit the whole workspace source list by default. Add a source when evidence shows it is needed, then continue independent work. If the host lacks per-session source scoping, use its narrowest supported selection and continue without waiting for a tooling change. Before using a Craft source, resolve its configured slug; read `sources/<slug>/guide.md` once per session before using that source's tools when it exists, and proceed if it is absent. Source scoping controls context and tool overhead; it is not a permission gate. Apply `[`tandem-agent`](_tandem-agent-rules.md)` and `[`hostile-review`](hostile-review/SKILL.md)` for their specific contracts rather than copying their full procedures here.

## Scheduled and event-triggered jobs

Use recurring LLM jobs only when a script, host event, or operation handle cannot meet acceptance. Define bounded per-fire work, budget, deduplication, and expiry in the durable task record; treat prompt text as guidance, not host enforcement. See [`drive-while-away`](drive-while-away/SKILL.md) for the full job contract.

**session-coordination:7. Choose provider, model, reasoning, and tools for task fit and live capacity.** Reserve scarce high-capability models for work that needs them; use scripts or metadata queries for routine inventory and health checks. Do not inherit a coordinator's provider or model for every spoke. Default bounded implementation, test authoring, documentation, and mechanical review to the least-cost provider/model that can meet the stated acceptance criteria. Use high-capability models for consequential ambiguity, architecture, or independent final judgment when the risk warrants it. If a lower-cost model misses a criterion, escalate once with the concrete failure evidence; do not fan out repeated high-cost retries. State material source/tool constraints in the dispatch. Do not launch recurring LLM sweeps that read every transcript, nudge idle sessions, or respawn a fleet by timer. For a long-lived outcome owner whose repeated context reloads cost meaningful work, use the host's context meter or a configured per-outcome age checkpoint D. Choose D for that owner and provider; never apply one timer to every session or rotate a bounded task near completion. A metadata-only trigger may prepare one successor at D, deduplicated, after a non-model check confirms the selected provider is available. Do not create repeated successors on an expired connection, run LLM fleet sweeps, or estimate context from transcript bytes. Keep the handoff compact: active objective, acceptance criteria, current state, next action, holds, pending operation/return, durable artifact links, and only unfinished work with live ownership. Successors read the canonical wiki or project docs first; transfer only links, current operation state, and unfinished decisions, never broad predecessor memory or transcripts. Do not bulk-copy session directories, transcripts, caches, tool-output archives, or completed work. Keep the predecessor as owner until the successor's useful turn and thread/return transfer are verified; if that fails, continue in the predecessor. Other sessions follow `[`stalled-session-recovery`](stalled-session-recovery/SKILL.md)` and do not rotate just because of age or context percentage. Deduplicate triggers, never create repeated successors, and do not scan transcripts to decide whom to rotate.

When a provider returns HTTP 429 or an equivalent rate-limit error, stop retries and replay on that connection; do not spawn successors or fan out work as a workaround. Keep the task and mission owned, continue provider-independent work, and use only an already configured, authenticated provider that fits the task. Honor a provider `Retry-After` or host-native recovery signal; without one, do not invent a timer or poll. After capacity is observably restored, resume one existing owner with one bounded probe before releasing queued work. Treat rate-limit failures as request-pressure evidence, not token-usage measurements. Apply `[`stalled-session-recovery`](stalled-session-recovery/SKILL.md)` for diagnosis and detailed recovery steps.

Use provider-backed turns to advance an owned acceptance criterion, not to create observation overhead. Do not start, wake, or re-prompt a session solely to report status, check quota, inventory the session tree, inspect automation health, or announce a plan; use host metadata, scripts, and the existing task record for those checks. Do not create a coordinator or reviewer whose only deliverable is watching another session. Before spawning or waking a session, name the distinct unfinished result it will produce and verify that no current owner is already producing it. After an unexpectedly fast quota increase or shared throttle, stop new and duplicate Claude session launches, keep accepted work with its existing owner, and continue provider-independent work; use actual provider usage records to measure the increase rather than session count or error count. Resume additional provider-backed work in priority order when capacity is available.

Bound coordination polling and tool churn. For a CI run, session, deployment, or other external operation, start it once and use the host's completion event or bounded wait when available; while it runs, advance independent work. If only manual checks are available, make one initial check and at most one later recheck without a new signal. Do not repeat `sleep`, status/time reads, or agent messages to watch for a change. After two unchanged checks, record the dependency and next signal, then move to independent acceptance criteria. Recheck on a real event, changed state, or when the result becomes necessary for the next action. Batch read-only inspection and messaging when that reduces repeated context loading. Repeated tool calls must each produce evidence needed for a distinct next decision or implementation step.

For any automatic per-outcome age checkpoint **D**, apply the full bounded-renewal contract in `[`stalled-session-recovery`](stalled-session-recovery/SKILL.md)`: the canonical task record must set a finite successor budget and expiry/terminal condition, counted across every rotation trigger and deduplicated across successor generations. Disable the trigger at either limit. The current owner keeps advancing and compacts in place when the budget is exhausted; budget exhaustion never pauses the mission. Use the single emergency-successor exception only for a concrete host failure that prevents continuation, and record the cause.

## Thread and session lifecycle

**session-coordination:8. Retire bounded sessions after their work and handoff are complete.** Keep one discoverable current owner for each active outcome. Do not maintain duplicate or spare sessions for fixed roles. Retire a predecessor only after its successor accepts the outcome and active children, durable state, and return routes transfer. Durable state includes files the predecessor owns: transfer and verify the required contents in the successor's session or a durable project location; references to an ancestor path do not transfer data. Keep the source until the copy is validated, and never copy credentials into a handoff. Archive a session only after confirming it owns no active work, unmerged change, unresolved return, required evidence, or live operation. Preserve its useful handoff first and use supported host controls; never infer disposability from title, age, label, or status alone. Follow `[`stalled-session-recovery`](stalled-session-recovery/SKILL.md)` for the copy manifest and validation steps.

When converting a legacy tree, classify sessions by role level and active outcome. Move peer roles to the workspace root using supported controls; attach each worker to its accountable hub or WC maintenance owner. Keep useful children until their result is delivered, and transfer them only when the successor accepts ownership. Archive completed monitor runs, tests, duplicate role shells, and failed predecessors only after checking their latest replies and descendants. Preserve designated WC, TC, DT, steward, and hub-lead roles without spawning duplicate seats.

**session-coordination:9. Check collaborators after handoffs; do not set-and-forget.** Re-check after every material handoff, after any expected wait, and before making a decision that depends on collaborator output. Before saying a collaborator is done, stuck, paused, or safe to ignore, inspect both its current status and latest reply. Resume, redirect, retire, or report a bounded waiting state; when the operator asks about progress, inspect immediately. Apply `[`tandem-agent`](_tandem-agent-rules.md)` for role boundaries and authorization.

**session-coordination:3. Verify slow versus stuck before recovery.** Check the collaborator's actual operation, recent useful results, and host evidence; labels, timestamps, and timeouts alone do not prove progress or termination. Use `[`stalled-session-recovery`](stalled-session-recovery/SKILL.md)` when continuation has degraded or an opted-in outcome owner reaches its explicit rotation threshold. Outside that policy, elapsed time, transcript size, context percentage, or a quiet period alone is not a reason to spawn. Prefer supported compaction; keep the owner working while a necessary successor is prepared. Transfer once, verify the tree and return path, then retire the predecessor.

When a completed bounded run needs archival but the host is temporarily processing, record the exact session and terminal state and complete archival after it becomes idle. Cleanup is not a gate on independent work. “Done” closes only the bounded run, not the monitored mission.

## References

- `[`tandem-agent`](_tandem-agent-rules.md)` defines role authority, review independence, delegation boundaries, dispatch mechanics, and required preflight.
- `[`stalled-session-recovery`](stalled-session-recovery/SKILL.md)` defines evidence-based recovery and successor transfer.
- `[`drive-while-away`](drive-while-away/SKILL.md)` defines unattended continuation and verified return paths.
- `[`output`](_output-rules.md)` prohibits AI/agent attribution in messages, rules, PRs, and commits.
