---
description: Lean rules for coordinating multiple CraftAgents sessions. Keep one accountable owner by default; add sessions only when they materially improve delivery.
---

# Session coordination

Use this rule when two or more sessions need to coordinate. Keep one accountable owner per outcome. Add a collaborator only for an independent deliverable, distinct expertise, required independent review, or a real sequencing decision whose benefit exceeds startup, context, supervision, and provider cost. Do not create a coordinator for work one owner can deliver directly.

## Ad-hoc outcome hubs

Create a task-specific hub when coordination materially improves a named
outcome; create its spokes only for independent, bounded deliverables. The hub
owns acceptance, sequencing, integration, and return routing for that outcome.
Create spokes with the host's supported child-session mechanism (`spawn_session`
in Craft when available), passing the hub's exact session ID as the return
target. Spokes have one explicit result and return path. Hub and spoke are
temporary work shapes, not permanent ranks or seats. Do not recreate
dedicated PTH/FTH/WC/DT/TC/steward sessions simply to preserve a legacy schema.
Keep one owner working directly when delegation would cost more than it
contributes. Send task handoffs directly with the native `send_agent_message`
(`sessionId`, `message`) where exposed; resolve the peer by its stable ID,
not a transient socket. Delivered or queued does not establish acceptance.
Avoid spawning a messenger for this native operation. For published peer
receipts in a shared task, resolve the exact data directory and use a narrow
read-only listing, e.g. `find /absolute/workspace/sessions/exact-peer-id/data -maxdepth 1 -type f -name 'receipt-*.md' -print`.
Read the named evidence only; this does not grant cross-session write access.
When the worker's host mode hides native messaging, choose an explicit receipt
return path at dispatch: the worker writes its own named `receipt-*.md` in its
session data when authorized, then finishes. The hub reads that exact receipt
on completion or after verified idle status; a failed legacy send does not
mean no result exists. Use the terminal result through supported host reads
if the worker cannot write a receipt. Do not spawn a messenger, retry stale
peer names, or switch an engineering worker's mode solely to deliver a receipt.
See [skill:stalled-session-recovery] for accepting legacy work,
child creation, selective handoff, verification, and retirement.

## Task ownership and threading

The default shape is one outcome owner working directly. A coordinator, hub,
steward, reviewer, or planning role is optional; create or retain one only when
it owns a distinct deliverable, decision, or cross-task dependency that
materially improves delivery. Titles describe responsibilities, not permanent
seats or authority. Do not respawn a role shell merely to preserve an old
schema.

Place each implementation spoke under the session accountable for its current
deliverable. Parentage records ownership and return routing, not rank or who
spawned the session. Keep workspace maintenance separate from project delivery
unless the same session owns both outcomes. Shared work has one parent for the
current owner; other collaborators receive concise evidence and a return route.
Keep genuinely independent outcome hubs as peers at workspace root; spokes sit
under their current outcome hub. WC, DT, TC, and steward labels do not create
parent authority or require permanent sessions. When repairing an old tree,
preserve valid active ownership links, reparent only to restore one clear owner,
and retire duplicate or empty role shells after their unfinished work is
accepted elsewhere. If the native setter is unavailable, use a supported Craft
operation that actually creates or changes parentage and verify the edge. A
drag that only reorders rows is not a parent change; never edit private session
storage.

## Responsibilities, not fixed roles

Each outcome has one owner accountable for acceptance, the next executable
action, implementation or delivery, and follow-through. Assign planning,
sequencing, workspace maintenance, implementation, and review to the smallest
set of capable current owners. A session may hold more than one responsibility
when that removes handoffs without weakening required review independence.

A board update, status request, or peer message does not replace the standing
mission. Process it, communicate any material reroute, and resume the next
eligible acceptance step. One task's hold or failure does not pause independent
work. A handoff changes ownership only when the successor has the current task
record, a working return route, and has started useful work.

Lifecycle markers belong to the session's own settled outcome. If a session
becomes the current owner of unfinished work, remove any stale retirement
marker before assigning that work; never carry a predecessor's Delete Me state
onto an active successor. If a stale marker is discovered after handoff, clear
only that session's marker through an authorized control, verify the session is
still unarchived, and continue its accepted work. A marker alone does not prove
that retirement is safe.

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

Use [rule:autonomy] as the canonical policy for mission continuity, status replies, blockers, completion, and stopping. This rule owns collaborator state, routing, and handoffs.

**session-coordination:1. Scope waits on collaborator replies.** Name the thread or queue, release condition, and next signal. Apply [rule:autonomy] to the parent mission and independent work.

**session-coordination:2. Respect a partner's at-rest condition.** Do not ping that thread before its stated condition is met, except to report a genuinely new material event on a separate thread.

**session-coordination:4. Hand off the baton explicitly.** Deliver the artifact with the next owner and next action stated plainly. The current owner retains responsibility until a successor accepts the objective, produces useful work, and receives the required thread and return context.

**session-coordination:5. Ask the operator only for a real decision, using the question protocol.** Check prior instructions and available evidence first. Use [skill:ask-questions] for decision lists, collect and route answers, and do not ask again for settled choices. A missing answer blocks only its dependent action.

**session-coordination:6. Keep collaborator traffic concise.** Batch related messages and return a concise checkpoint. Apply [rule:autonomy] to operator interruptions, redirects, and the unfinished parent mission.

## Dispatch only when it pays

Before adding a session, identify the independent deliverable, why another owner is needed, and how its result returns. Reuse an existing suitable session when it can own the work without collision. Keep simple sequential work with one owner. Parallelize only independent lanes; preserve independent review where required. For implementation dispatch, apply `[skill:branch]`'s existing-work and worktree-isolation checks. Set an explicit parent at spawn, bounded mission, needed tools/permission mode, expected return channel, and retirement condition. If a dispatched deliverable includes a targeted ticket comment or field change, pass its exact canonical ticket and any own-session report path. When the host requires a Task binding, the acting session reads [task evidence and lifecycle](think/task-evidence.md), resolves or creates its own Task using its current host session identity, and verifies that binding before the mutation; a parent cannot create or lend a child session's gate. Do not create a Task solely for an action that does not require one. For Craft sessions, scope enabled sources to only those needed for the task's acceptance criteria; use no external sources when none are needed, and never inherit the whole workspace source list by default. Add a source when evidence shows it is needed, then continue independent work. If the host lacks per-session source scoping, use its narrowest supported selection and continue without waiting for a tooling change. Before using a Craft source, resolve its configured slug; read `sources/<slug>/guide.md` once per session before using that source's tools when it exists, and proceed if it is absent. Source scoping controls context and tool overhead; it is not a permission gate. Apply `[rule:tandem-agent]` and `[skill:hostile-review]` for their specific contracts rather than copying their full procedures here.

## Scheduled and event-triggered jobs

Use recurring LLM jobs only when a script, host event, or operation handle cannot meet acceptance. Define bounded per-fire work, budget, deduplication, and expiry in the durable task record; treat prompt text as guidance, not host enforcement. See [skill:drive-while-away] for the full job contract.

**session-coordination:7. Route model capability by task responsibility.** Use a configured high-capability model for difficult planning, consequential integration decisions, and independent high-risk acceptance. Routine owner coordination, implementation, status and housekeeping use the least costly capable model and proportional effort; prefer scripts or metadata for inventory, health checks, and deterministic transformations. With an available Claude connection, default ordinary coding workers to Sonnet medium, and use low/off for simple bounded work when supported. Reserve Opus or high effort for independent review, security/bypass assignments, or an evidenced complex escalation. For a discretionary higher-cost Claude spawn, include a concise standalone `Model escalation: <reason>` in the assignment, tied to an observed failed criterion, material risk, or model availability. Identify independent reviewers and security/bypass assignments with explicit role labels; ambiguous legacy assignments retain conservative strong-reasoning requirements. Ordinary regression tests, self-review, fixing review findings and relaying an existing verdict are routine assignments. An incidental role-related word in the title or objective does not make such a worker an independent reviewer; an explicit strong role or an assignment to produce a new independent review or security finding still requires stronger reasoning. The model declaration changes no task authority. For handoffs, query the named peers and task owners needed for the decision; do not pull a whole-workspace session inventory into context unless that inventory is the acceptance target, and filter status output before it reaches the model when the host permits. Workers use the least costly model that can meet their bounded acceptance criteria. Escalate once when observed output misses a criterion or task risk requires it, using concrete evidence; retain independent high-capability review where consequential correctness or security warrants it. Keep reasoning effort proportional. Select the provider connection separately from the model, using the live picker and configured connection; verify the session metadata and never infer the provider from a model name. Do not inherit a coordinating owner's provider or model for every collaborator. State material source, tool, model, and reasoning constraints in the dispatch when the host supports them. Do not launch recurring LLM sweeps that read every transcript, nudge idle sessions, or respawn a fleet by timer. For a long-lived outcome owner whose repeated context reloads cost meaningful work, use the host's context meter or a configured per-outcome age checkpoint D. Choose D for that owner and provider; never apply one timer to every session or rotate a bounded task near completion. A metadata-only trigger may prepare one successor at D, deduplicated, after a non-model check confirms the selected provider is available. Do not create repeated successors on an expired connection, run LLM fleet sweeps, or estimate context from transcript bytes. Keep the handoff compact: active objective, acceptance criteria, current state, next action, holds, pending operation/return, durable artifact links, and only unfinished work with live ownership. Successors read the canonical wiki or project docs first; transfer only links, current operation state, and unfinished decisions, never broad predecessor memory or transcripts. Do not bulk-copy session directories, transcripts, caches, tool-output archives, or completed work. Keep the predecessor as owner until the successor's useful turn and thread/return transfer are verified; if that fails, continue in the predecessor. Other sessions follow `[skill:stalled-session-recovery]` and do not rotate just because of age or context percentage. Deduplicate triggers, never create repeated successors, and do not scan transcripts to decide whom to rotate.

When a provider returns HTTP 429 or an equivalent rate-limit error, stop retries and replay on that connection; do not spawn successors or fan out work as a workaround. Keep the task and mission owned, continue provider-independent work, and use only an already configured, authenticated provider that fits the task. Honor a provider `Retry-After` or host-native recovery signal; without one, do not invent a timer or poll. After capacity is observably restored, resume one existing owner with one bounded probe before releasing queued work. Treat rate-limit failures as request-pressure evidence, not token-usage measurements. Apply `[skill:stalled-session-recovery]` for diagnosis and detailed recovery steps.

Use provider-backed turns to advance an owned acceptance criterion, not to create observation overhead. Do not start, wake, or re-prompt a session solely to report status, check quota, inventory the session tree, inspect automation health, or announce a plan; use host metadata, scripts, and the existing task record for those checks. Do not create a coordinator or reviewer whose only deliverable is watching another session. Before spawning or waking a session, name the distinct unfinished result it will produce and verify that no current owner is already producing it. After an unexpectedly fast quota increase or shared throttle, stop new and duplicate Claude session launches, keep accepted work with its existing owner, and continue provider-independent work; use actual provider usage records to measure the increase rather than session count or error count. Resume additional provider-backed work in priority order when capacity is available.

For Craft session creation, select the provider connection independently from
the model and pass its configured slug as `llmConnection`. A model identifier
alone can leave the session on the workspace default. Verify the new session's
model and connection before transferring its task; never include credentials in
the spawn prompt.

For a write-capable child in Git, pass the separate registered worktree as an
explicit absolute `workingDirectory` or `worktreePath` on hosts that expose the
latter. Craft uses `worktreePath` in preference to `workingDirectory` when both
are supplied; pass only the intended effective path.

Pass the minimal explicit `enabledSourceSlugs` set when the host exposes it,
including `[]` for source-free work, so a new task does not inherit every MCP
tool schema from workspace defaults. On Craft versions that hide session
management in Coding mode, use `codingMode: false` for a hub or coordinator
whose outcome requires managing other sessions. Verify callable list, get-info,
send-by-ID, label, archive and spawn tools on its first turn. Use
`codingMode: true` for engineering outcome workers that do not need those tools.
Load only the task's relevant skills; enable another source when a concrete
acceptance criterion requires it. Check actual first-turn input and cache-read
counts before increasing concurrency or rotating sessions. A fresh transcript alone does not eliminate fixed prompt/tool cost.

Bound coordination polling and tool churn. For a CI run, session, deployment, or other external operation, start it once and use the host's completion event or bounded wait when available; while it runs, advance independent work. If only manual checks are available, make one initial check and at most one later recheck without a new signal. Do not repeat `sleep`, status/time reads, or agent messages to watch for a change. After two unchanged checks, record the dependency and next signal, then move to independent acceptance criteria. Recheck on a real event, changed state, or when the result becomes necessary for the next action. Batch read-only inspection and messaging when that reduces repeated context loading. Repeated tool calls must each produce evidence needed for a distinct next decision or implementation step.

For any automatic per-outcome age checkpoint **D**, apply the full bounded-renewal contract in `[skill:stalled-session-recovery]`: the canonical task record must set a finite successor budget and expiry/terminal condition, counted across every rotation trigger and deduplicated across successor generations. Disable the trigger at either limit. The current owner keeps advancing and compacts in place when the budget is exhausted; budget exhaustion never pauses the mission. Use the single emergency-successor exception only for a concrete host failure that prevents continuation, and record the cause.

## Thread and session lifecycle

**session-coordination:8. Retire sessions after their work and handoff are complete.** Keep one discoverable current owner for each active outcome. Do not maintain duplicate or spare owner sessions. Retire a predecessor only after its successor accepts the outcome and active children, durable state, and return routes transfer. Durable state includes files the predecessor owns: transfer and verify the required contents in the successor's session or a durable project location; references to an ancestor path do not transfer data. Keep the source until the copy is validated, and never copy credentials into a handoff. Archive a session only after confirming it owns no active work, unmerged change, unresolved return, required evidence, or live operation. Preserve its useful handoff first and use supported host controls; never infer disposability from title, age, label, or status alone. Follow `[skill:stalled-session-recovery]` for the copy manifest and validation steps.

When continuing a Craft hub into a new session, retain the old transcript and
verify the handoff, actual model, connection, mode and tool visibility. Update
the canonical dispatch roster and inform peers of the successor's exact ID.
Native continuation does not transfer child parentage or redirect previous
session IDs. Transfer settled child ownership through supported host controls
and verify the new parents; retain the predecessor's active work and monitors
until custody is accepted. An archived predecessor can still receive messages:
recheck its live state and child ownership after the routing handoff. If it has
resumed work, preserve that work and make the active predecessor visible until
the handoff is safe. Dispatch each outcome from one accountable owner.

After those retirement checks pass, apply the host's deletion marker (Craft's
`delete-me`) and archive the exact retired session through supported controls.
Read back both the marker and archive state. The marker records cleanup intent;
it never substitutes for handoff, child, worktree, or live-operation checks.
Do not mark an active owner or a predecessor whose unfinished work has not been
accepted elsewhere. When the native session tools are exposed, a hub can mark
its own accepted children by exact ID. Query `get_session_info` and verify
ownership, current labels, settled work and background operations. Check open
PR bodies, comments and reviews in the child's assigned repositories and any
PRs named in its task for citations to its session ID or required local files.
Retain it if citation, ownership or evidence disposition is unresolved. Call
`set_session_labels` with `sessionId` and the complete existing `labels` array
plus `delete-me`. Verify the marker, then use `archive_session` with that
`sessionId` and `archived: true` if still unarchived, and verify archive state.
For retained sessions clear only a stale deletion marker under the existing
grant. Do not rewrite `session.jsonl`, and leave permanent deletion to the
operator. If the active backend lacks the native tool, use an exposed host UI
control or return the exact pending operation to an authorized host.

For a bounded run with a task board, set and verify a supported terminal status
for that run before archiving. If the host has no supported terminal value,
record the run's outcome in its durable receipt. This status closes only the
bounded run; it does not close the monitored mission or replace acceptance
evidence.

When converting a legacy tree, classify sessions by active outcome, live
operation, and return route. Keep useful owners and workers; reparent only to
restore one accountable owner. Do not rebuild the old hierarchy or create
replacement WC/DT/TC/steward/hub seats by default. Transfer only unfinished
work a successor accepts. Retire completed monitors, tests, empty role shells,
and failed predecessors only after checking their latest replies and active
descendants; preserve the compact task record, not the old transcript history.

**session-coordination:9. Check collaborators after handoffs; do not set-and-forget.** Re-check after every material handoff, after any expected wait, and before making a decision that depends on collaborator output. Before saying a collaborator is done, stuck, paused, or safe to ignore, inspect both its current status and latest reply. Resume, redirect, retire, or report a bounded waiting state; when the operator asks about progress, inspect immediately. Apply `[rule:tandem-agent]` for role boundaries and authorization.

**session-coordination:3. Verify slow versus stuck before recovery.** Check the collaborator's actual operation, recent useful results, and host evidence; labels, timestamps, and timeouts alone do not prove progress or termination. Use `[skill:stalled-session-recovery]` when continuation has degraded or an opted-in outcome owner reaches its explicit rotation threshold. Outside that policy, elapsed time, transcript size, context percentage, or a quiet period alone is not a reason to spawn. Prefer supported compaction; keep the owner working while a necessary successor is prepared. Transfer once, verify the tree and return path, then retire the predecessor.

When a completed bounded run needs archival but the host is temporarily processing, record the exact session and terminal state and complete archival after it becomes idle. Cleanup is not a gate on independent work. “Done” closes only the bounded run, not the monitored mission.

## References

- `[rule:tandem-agent]` defines role authority, review independence, delegation boundaries, dispatch mechanics, and required preflight.
- `[skill:stalled-session-recovery]` defines evidence-based recovery and successor transfer.
- `[skill:drive-while-away]` defines unattended continuation and verified return paths.
- `[rule:output]` prohibits AI/agent attribution in messages, rules, PRs, and commits.
