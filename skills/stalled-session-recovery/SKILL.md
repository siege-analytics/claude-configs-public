---
name: stalled-session-recovery
description: "Diagnose and recover a session that stopped producing useful turns: repeating errors, provider limits, misconfiguration, or a wedged operation. Use for a specific recovery signal, not recurring fleet sweeps. Read the last coherent work, choose the smallest effective repair, and preserve task ownership, useful work, and return paths through any necessary successor."
allowed-tools: Read Grep Glob Bash mcp__session__get_session_info mcp__session__list_sessions mcp__session__send_agent_message mcp__session__spawn_session mcp__session__archive_session mcp__session__list_background_tasks
---

# Stalled-Session Recovery

A session that has stopped producing useful turns is not one problem -- it is at least four different problems that happen to look similar from the outside. Treating all of them the same way (wait, or nudge-and-wait) fixes one and wastes hours on the others. This skill is the diagnostic-then-fix procedure, and the discipline that makes it reliable: **never classify a stalled session from its error's `errorCode`/`errorTitle` alone.** Read the last *coherent* content before deciding what happened.

Before choosing a repair, read [host controls and deployment navigation](host-controls.md). Verify actual supported controls, current operation state and your existing authority. An observation timeout is not proof that the operation stopped. Preserve actual owner holds and continue independent authorized work.

## When to invoke

- Checking a session at its duration/context checkpoint, or one that "seems stuck" or has not produced useful progress.
- A session's own error (rate limit, timeout, generic failure) looks like it should have cleared on retry, but hasn't after several attempts.
- You own an outcome with collaborators and must decide whether to resume, repair, or replace an owner.
- Auditing a fleet of sessions for health, e.g. before a large coordinated action.

## Duration checkpoints and session renewal

For a long-lived outcome owner whose repeated context reloads are costing meaningful work, use the host's context meter or a configured per-outcome age checkpoint **D**. Choose D for that owner and provider; do not apply one timer to every session or rotate a bounded task near completion.
Before the next expensive turn, write a compact handoff. A metadata-only host
trigger may prepare one successor at D, but it must deduplicate the event,
confirm the provider is available without spending a model turn, and never
launch an LLM fleet sweep. Configure an automatic D trigger only when the
canonical task record names its total successor budget and expiry/terminal
condition; count every successor for that outcome across D, cold-resume, and
other rotation triggers, and deduplicate across owner generations. If either
limit is reached, disable the trigger and keep the current owner working,
compacting in place from the canonical handoff as needed. Budget exhaustion is
not a reason to pause, wait for permission, or abandon the outcome. Only a
concrete host failure that prevents the current owner from continuing can
justify one recorded emergency successor beyond the planned budget. Do not
estimate context from transcript bytes. If the host has no usable meter or
configured event, checkpoint at the next natural work boundary or after a
concrete host warning. Keep the predecessor working until one successor has
accepted the handoff and completed a useful, non-overlapping action; then
transfer the task and retire the predecessor under the normal threading rules.

### Wiki-first successor handoff

When a successor is needed, first find the project's canonical wiki or other
durable project documentation and read only the pages needed for the active
acceptance criteria. Write any missing durable findings there before handoff.
Make the reference directly usable: give the exact record title and stable
link or host resource ID, the relevant section or anchor, and the configured
source slug when retrieval depends on a source. Attach a compact record excerpt
only when it improves retrieval; otherwise pass the link and section without
duplicating the page into context. Do not hand off an instruction to search for
or "find" a page whose reference is already known. Start the successor with
that reference, the exact outcome and next action, and only current operation
state or unresolved decisions. If the reference fails, use the narrowest
authoritative fallback, record the specific failure, and continue the acceptance
work; do not fall back to predecessor transcripts or stop at a discovery
failure. Do not carry broad memory or completed history forward.
If no wiki exists, use the repository's canonical docs or a small durable task
record in the project workspace; do not create a new documentation system just
for the handoff.

### Cold-resume cost

A session can be expensive to resume before it reaches the context-window
rotation checkpoint: provider prompt-cache entries can expire while the
transcript remains large. At a natural resume boundary, inspect only current,
host-native usage telemetry when available; do not read transcript contents,
historical billing records, or infer cache expiry from elapsed time. If a resumed
turn reports a cache miss (`cacheRead` is zero) and loads at least 50,000
uncached input tokens, treat that as a cold-context warning. If substantial
multi-turn work remains, finish the current bounded action, write the compact
canonical handoff, then use one wiki-first successor before the next substantive
model turn when the host supports it. Keep ownership with the predecessor until
the successor reads the handoff and completes one useful, non-overlapping
action, then retire it under the normal succession rules above. If the host
cannot spawn a successor, compact the current session from that canonical
handoff using supported controls. If the bounded task is complete or near
completion, finish it in the current session without spawning a successor. If
the host exposes no current usage/cache telemetry, do not estimate from
transcript bytes or add a timer; use the existing context-warning and natural
work-boundary policy. Any successor from this cold-resume path consumes the
same per-outcome budget as an age-triggered successor. If no budget remains,
continue with supported in-session compaction unless a concrete host failure
prevents continuation; record that failure before using the single emergency
successor exception above.

Make the handoff lean. Transfer the objective and acceptance criteria, current
state, next executable step, decisions and action-specific holds, active
operation/return route, and links to the durable artifacts. Transfer only
unfinished child sessions that still own work or a pending return, and only
reparent them after verifying the host supports it. Do not copy whole session
directories, transcripts, caches, tool-output archives, or every historical
artifact into the successor. Keep predecessor artifacts available by reference;
copy only a small, necessary evidence file when the host cannot expose the
original. Mark completed, duplicate, or already-retiring children for their
own verified cleanup rather than inheriting them as active work. Retire the
predecessor after successor acceptance, useful work, and verified thread/return
transfer. If that fails, the predecessor remains owner and continues the task.
Before transfer, update or verify the canonical project task record once with
the latest verified state, next action, owner, return condition, and evidence
links. Apply [`session-coordination`](../_session-coordination-rules.md)'s wiki-first memory guidance; do not
turn the handoff into a transcript summary or a per-turn journal.

Do not use an LLM sweep to scan transcripts or respawn the whole fleet. Outside
this outcome-owner rotation policy, elapsed time, transcript bytes, a Working label, or a
context percentage alone does not require a worker replacement. Long sessions
are expected to finish their bounded objective.

The session owner checks progress at natural work boundaries and after a real
signal: an operation error, a host context/transport warning, a missed required
return, or a clear loss of the ability to advance the objective. Compare the
objective with actual recent tools/results, pending work and the current
instructions. A status report alone is not progress. Continue eligible work
without waiting for a scheduled sweep or operator prompt.

For workers and other sessions without the hub rotation policy, use supported
in-session compaction first. A context warning or 75% usage is a cue to prepare
a compact checkpoint and avoid loading unnecessary history; start a successor
only when continuation is unreliable, context/transport failure is demonstrated,
or the operator directs a role transition. The current owner keeps working while
a necessary successor is prepared; transfer ownership once. Reconcile live
operations, return routes and hierarchy before retiring the predecessor.

Avoid recurring LLM automations that inventory every session, reread transcript
tails, nudge idle sessions or create successors on a timer. They can multiply
long-context sessions and consume more capacity than the work they supervise.
For routine measurements, prefer a bounded script that reads only required
metadata and emits no LLM session. Run a targeted recovery when a concrete
signal identifies a candidate. If a specific LLM automation is necessary for a
bounded mission, scope it to named owners and objective-linked events, set a
small explicit run budget, deduplicate dispatch, and close each completed run.
Every automation invocation has an owner and a terminal lifecycle: do not leave
its run session at the workspace root after the task ends. Set its final status,
mark it `Delete Me`, and archive it through supported controls once its result
and any return are recorded. The cleanup script must be idempotent and
metadata-only; it may consume explicit retirement markers, but must not infer
that a session is disposable from its title, age, label, or status alone. Keep
one accountable owner and a usable return path per active outcome. Workspace
maintenance, planning, sequencing, and implementation are responsibilities,
not permanent session seats. Do not recreate empty role shells or add hierarchy
for cleanup's sake.

Then keep the mission moving while applying these lifecycle rules:

- **No active work or real dependency:** mark the session and any completed,
  duplicate or superseded children as archive candidates after verifying that
  no open task, pending return, live operation or required audit history still
  depends on them. Preserve the transcript and durable handoff; do not leave
  completed children attached as if they still own work.
- **Missing wake-up or unnecessary stop:** deliver the missing result, correct
  the mistaken restriction, or route the next concrete step under the existing
  grant. Do not use a fresh session to avoid repairing a failure that it would
  inherit.
- **Credential/configuration failure or an uncertain live mutation:** use the
  corresponding diagnosis below. Respawning with the same expired connection
  is not recovery; replacement does not settle an operation's unknown outcome.

Use a host-native event or an explicit task boundary for recovery. A configured
rotation threshold may use a recurring metadata-only timer, but it must not
launch an LLM fleet sweep or spawn successors repeatedly. Rotate only an owner
whose continuation cost or reliability warrants it. Otherwise, if the host
offers no event, the current outcome owner continues in-session and the
assigned workspace-maintenance owner responds to a concrete report or
observable failure; absence of a scheduled check is not a reason to stop work.
Any recovery must leave unrelated missions moving.

For renewal, save the unfinished outcome, next executable step, task/board
ownership, exact source and evidence references, real holds and pending
operations. Test and command output that exists only in a temporary directory,
terminal scrollback or the retiring session's volatile context is not a durable
result: copy the relevant output or a concise evidence record to the task's
durable artifact location before handoff, and include its path and tested
revision in the checkpoint. Preserve raw output when the result is surprising,
contested or needed for reproduction; otherwise retain enough command, exit
status, revision and result detail to reproduce and assess the claim. Confirm
the successor can read the artifact before the predecessor is retired. Settle
concurrent ownership before the successor writes. Confirm
that the successor has accepted that objective and produced a useful turn,
not merely a spawn receipt, before retiring the predecessor through supported
controls. Actual acceptance satisfies this condition; do not add a separate
Root/operator acknowledgment. Carry forward existing authority and real holds,
not obsolete waiting instructions. Mark an ended predecessor for cleanup only
after its durable handoff and retirement conditions are satisfied.

This procedure does not itself install a scheduler or guarantee background
execution. Do not claim automatic supervision or renewal is active without
observing an actual host event and completed recovery.

### Make a real recovery operational

The owner assigned workspace-maintenance work handles session infrastructure;
the owner assigned a project outcome handles delivery for that outcome. These
are task capabilities, not permanent seats or prerequisites for other owners.
A skill rule, enabled schedule, or spawned prompt is not proof that recovery
works. Do not install an hourly LLM scan. When a concrete recovery signal
exists, verify and repair the following within the existing grant:

1. Identify the exact owner, assigned outcome, recent substantive action,
   current operation/error, pending returns and real holds through supported
   session controls. Do not scan every transcript when a targeted read suffices.
2. Before creating or waking a session, verify the selected provider connection
   is present and authenticated through a non-model host check. If it is expired
   or unavailable, do not create repeated sessions on it; repair or reauthenticate
   that connection, or continue with another provider already configured and
   authenticated for this workspace. On Craft, pass the selected connection slug
   as `llmConnection` alongside `model`; the model alone does not change the
   workspace default. Verify the fresh session's provider before handing it work.
3. Prefer the smallest repair that restores the current owner's ability to
   continue. Use in-session compaction or deliver a missing result before
   respawning. If an unrelated gate blocks one inspection path, use another
   supported read or continue independent work; never bypass a gate or retry an
   unchanged refusal.
4. If a successor is necessary, verify the cause, recover durable task and
   relationship state, settle concurrent mutations, then confirm one useful
   successor action before transferring ownership or retiring the predecessor.
5. A bounded scheduled prompt that creates a separate session for each run must close
   its own run. `done` means this inspection episode finished; it does not
   claim the monitored mission is complete. After recording the result and
   delivering any deduplicated notification or continuation, set the run to
   `done` and mark it `delete-me`. Do not leave periodic runs in `needs-review`
   while waiting for a peer to consume a queued message or resolve the larger
   mission; keep that return in the existing durable task/ledger. Reserve
   `needs-review` for a decision the operator must make before this run can
   continue. Preserve the run transcript and durable result. Verify that the
   configured cleanup process consumes the marker; marking a session is not
   physical deletion. Do not use recurring prompt sessions for fleet health.

Routine workspace-session inspection and lifecycle work belong to the task
owner assigned that maintenance outcome. Use the host's native session
inventory, message, spawn, status, label and retirement controls within that
assignment. Do not invent a business Task, review tier, posted artifact or
operator GO as a prerequisite for those native maintenance actions. Keep
genuine host checks, live-operation settlement, successor acceptance and
explicit task boundaries intact.
When an unrelated file gate blocks a compound inventory command, use supported
native session reads for the measured candidates and route the exact gate defect
without making that repair a prerequisite for a qualifying handoff.

If the host cannot inspect context, preserve task ownership, compact a session,
or retire a settled predecessor, identify that exact missing capability and
route its repair to the owner. Report a planned renewal as active only after
the host event occurred, the successor accepted the objective and produced a
useful turn, and sole ownership is verified. Report failure recovery as active
only after the context failure has been recovered, the mission has resumed, and
ownership is verified. A plan, timer, or spawn receipt alone is not proof.

### End-to-end recovery acceptance

Treat recovery as complete only when the intended user-facing session works
again. A deployment stamp, healthy process, session-list entry, retained child
count, successful spawn, or queued message is useful evidence, but none proves
that a person can resume the conversation.

For each recovered target, verify the following through supported host controls:

1. If the predecessor loads, confirm its conversation opens without a connection
   or history-retrieval failure. If it cannot load, record that failure and use
   the successor as the recovered target; the successor's successful load
   satisfies this check.
2. Its selected backend is available for that session. Do not infer backend
   health from the provider name appearing in a dropdown.
3. A harmless test message receives a response in the recovered target. When
   the predecessor cannot load, verify that the successor accepted the handoff
   and answers the harmless test message; its response satisfies this check.
4. The resumed conversation has the durable objective, last confirmed state,
   next action, pending returns, and genuine holds. Confirm these from the
   conversation or accepted handoff, not from a spawn receipt.
5. Each active outcome has one accountable owner and a working return route.
   Put each spoke under the ad-hoc hub that owns its current deliverable, as
   defined by [`session-coordination`](../_session-coordination-rules.md). Keep genuinely independent outcome
   owners as peers at workspace root. WC, DT, TC, and steward labels do not
   grant parent authority or require permanent session shells.

Report recovery per session against these checks. If loading or a test turn
fails, name the observed host/backend failure and keep the task's checkpoint
and next supported recovery action visible; do not call the session restored
because package deployment or metadata repair succeeded. A failed session
does not suspend independent work elsewhere in the workspace. Do not send
test content that mutates project state, change authentication, or remove a
provider as a diagnostic shortcut.

### Transcript-size checkpoint

Transcript bytes are not model context and are not, by themselves, evidence
that the conversation is unusable. Do not scan every `session.jsonl` or spawn a
successor at a fixed byte threshold. Consult the host's documented message-size
limit only when the client reports a payload/retrieval problem or when a
specific session approaches a measured limit. A failed history load or a
repeatable payload-size error is a concrete recovery signal: stop repeating
full-history reloads, preserve the predecessor, and use supported compaction,
checkpoint and successor controls. Do not truncate or rewrite the predecessor
transcript. Retire it only after a necessary successor has accepted the task
and produced a useful turn.

When transcript size is actually relevant, inspect only the identified
candidate and state the evidence: measured bytes, documented host cap, observed
failure and current context metric. Do not assume every session load sends the
entire file or that a cap documented for one host version applies to every
deployment. A large but loadable session with active progress should continue
its mission; compact at a natural boundary and avoid rereading history that the
owner already has in context.

## The four failure shapes

Do not assume the shape from the error message. Confirm it from the transcript.

### 1. Transient error (genuinely short-lived)

Last few transcript entries alternate an operator/system retry ("try again") with an error, and the error is a real, narrow, request-specific failure that has not persisted long or shown a worsening pattern. A provider-wide rate limit or several sessions failing on the same connection belongs to shape 2, even if each error says "try again later."

**Fix:** nudge the existing owner once with a message asking it to continue. If it recovers, done. If the *same* error recurs after the nudge, stop treating it as transient -- diagnose shapes 2-4 below. Do not repeatedly nudge or respawn hoping the Nth attempt is the one that clears.

**A real transient error backs off; a masked one does not.** Retry gaps that grow between attempts are consistent with real backoff. Retry gaps that stay flat or *shrink* between attempts are not -- that is a tell the label is wrong, not that the system is under more load.

### 2. Shared provider throttling (capacity, not misconfiguration)

Structured `rate_limited`/HTTP 429 results, provider text that says "too many requests," or concurrent failures across sessions on the same LLM connection indicate shared provider capacity. Confirm the connection and compare the error timestamps across affected sessions. Do not call this invalid authentication or a wedged session based only on repeated errors: credentials can be valid while the provider is temporarily refusing work.

Do not infer a weekly or plan usage cap from `rate_limited`/429 alone. Read the
provider's exact error body and reset/retry metadata, and use its supported
account-usage view when it exposes one. A message that says the limit resets
after a short period is evidence of a temporary throttle, not proof that a
weekly allowance is exhausted. If the response does not identify the limit
window and no authoritative usage view is available, report the window as
unknown instead of guessing.

When asked to explain token burn, count provider usage records or session token
counters for the requested time window. Session counts, scheduler ticks,
prompt lengths, and failed requests are workload signals, not token totals. If
the available logs or transcripts do not retain token counters, say that the
amount cannot be reconstructed from them; identify likely waste separately
from measured consumption. Do not start an LLM fleet audit to estimate its own
cost. Redact OAuth tokens, API keys, server tokens and authorization headers
from diagnostic output; inspect structured status fields instead of dumping
credential-bearing environment or config values.

**Fix:**

- Preserve each task's owner, unfinished outcome, last coherent state and next action. Do not spawn successors, send repeated nudges, or replay the failed request on that same connection.
- Honor a provider-supplied `Retry-After` or a host-native recovery signal. If neither exists, continue provider-independent work and work already supported by another configured, authenticated and operator-authorized provider. Do not invent a timer, poll in a loop, or add a provider/account.
- Once the provider reports capacity, send one bounded probe through one existing owner for the highest-priority eligible task. If it succeeds, resume tasks in priority order and avoid a simultaneous burst. If it is still throttled, keep the dependent work pending and continue every independent path.
- If no independent path or configured alternate remains, keep the mission open, record the exact provider condition and next probe, and route the missing host-native reentry capability to Workspace Config. Do not ask the operator to restart or re-authorize the mission. Route an account/configuration change only when authentication or configuration actually needs to change.

A throttle does not suspend unrelated work or close the standing mission.

### 3. Persistent misconfiguration (will never clear on its own)

Every attempt fails identically, because the request itself cannot succeed, not because a shared resource is temporarily exhausted. Common causes include:

- **Wrong model/connection pair for the account tier** -- e.g. a model listed as selectable for a connection but not actually supported for that specific account type. Every turn errors immediately, with no other activity in between.
- **Missing or invalid provider authentication** -- the session cannot obtain credentials for its configured connection. A structured provider error such as `invalid_api_key` or `revoked_token` is direct evidence; for generic authentication-shaped errors, verify through the host's supported connection-status control rather than guessing from prose. A successor configured with the same unauthenticated connection will fail the same way.
- **Authentication failure on a provider side request** -- a 401 while refreshing a model catalog proves that catalog request failed authentication; it does not by itself prove that chat generation failed or that any usage allowance is exhausted. Check the affected session's own generation result and the supported connection-status control before classifying its work as auth-blocked.
- **Oversized single request** -- e.g. a large diff pushed as one API call. Look for the session's own words a few turns *before* the error run starts; a model that already said something like "the JSON body was too large for a single API call, I'll split this into multiple commits" and then never got the chance to is exactly this shape. Retrying the identical oversized request fails identically forever.

**Fix:** inspect the host's supported configuration, authentication status and retry controls. For a structured invalid-credential result, stop retries and successor spawns on that connection immediately; route one precise re-authentication action to the credential owner and wait for that connection to be restored before resuming work that depends on it. If an authorized in-place correction or credential refresh is available, apply it and observe a real successful turn. Otherwise select a verified authenticated provider that fits the task and the operator's constraints. If no working provider or supported re-authentication route is available, keep independent authorized work moving and preserve the original objective, task state, evidence and return condition. Never transfer raw credentials or declare the objective complete on the basis of an error or spawn receipt. For oversized requests, chunk the work before resuming.

A zombie predecessor does not have to recover before its work can move. When
it cannot accept input or its connection is gone, use its last coherent state
and durable handoff to start one successor on a verified usable connection;
do not wait for the predecessor, require an operator to repeat the standing
authorization, or leave the mission idle. Do not duplicate a successor already
created for that handoff. If no permitted, authenticated connection is
available, preserve the handoff and continue work that does not depend on that
connection; route the exact missing connection/re-authentication action. This
is a dependency of that successor's turn, not a stop on unrelated work.

### 4. Wedged session (a stuck tool call, not a stuck request)

The most dangerous shape because it looks the most "alive." A single tool call gets stuck in an executing state indefinitely and never returns, so the turn never completes and the session can never process new input -- but `session.jsonl` keeps growing, because something (a heartbeat, a polling loop) keeps firing on a fixed interval underneath the stuck call.

**Signature:** a long run (dozens to hundreds) of consecutive tool-call entries, same tool name, at a fixed interval (e.g. every ~30s), sharing one parent tool-use id, with **no assistant text in between** and often empty tool input. This is different from a genuinely busy session dispatching to many workers, which shows *varied* targets/content and assistant narration describing what it's doing between calls. Grep the tail for an unbroken run of tool-type entries with zero interleaved assistant-type entries; a run in the hundreds, spanning hours, is the signature -- a handful is not.

**Fix:** read backward from where the loop *started* (not the tail) to recover the last coherent state, pending tools and incomplete mutations. Inspect supported native interruption controls. Use one only within the existing grant, observe its result, and reconcile durable state before resuming or starting a successor. If interruption is unavailable or fails, report that specific live operation and use the successor procedure only when concurrent ownership is settled. Carry forward the failure diagnosis and instructions not to reproduce it; use supported scheduling/monitoring rather than an unbounded manual polling call.

An archive refusal such as "currently processing a turn" reports a current host state; it does not by itself prove the session is wedged or that its tools stopped. Inspect supported controls and the live operation. Do not loop the same failing archive request. Preserve the predecessor until successor ownership, evidence and any required retirement conditions are settled.

## Diagnostic procedure (apply before deciding anything)

1. **Do not read only the last line.** Read the last several non-error entries -- specifically the last *assistant* content before the error run began, not just the trailing error.
   Also inspect the host's latest generation result. A session remaining in the
   list, or a coordinator calling it "active," does not override that result.
   Treat a host generation result of `Continuation blocked` as a failed turn,
   not as a live operation or a verified wait/return signal. It does not by
   itself prove provider-wide exhaustion; use the session's supported status and
   retry metadata to choose the next action. Keep the outcome owner accountable
   and advance other eligible work while recovering the failed turn.
2. **Look for an explicit statement of the real problem**, stated by the session itself shortly before it went quiet (an oversized-payload complaint, an "I don't have enough context to answer" admission, a mid-operation status line).
3. **Check transcript size only when a concrete host signal makes it relevant.** A documented payload/retrieval error or repeatable transport failure can justify measuring the identified session against the host's documented limit. Transcript bytes, message density, peer comparisons, role, age, and context percentage do not establish model-context exhaustion by themselves. Do not inspect every transcript or infer a failure from relative size; use an actual context meter or the specific retrieval/transport error.
4. **Check for an incomplete live mutation.** If the last coherent lines describe applying/writing/deploying a multi-step change and the count of "done" doesn't match the count "expected" (e.g. "all 5 objects match... applying now" followed by "all 4 objects applied"), the operationally important fact is the incomplete mutation, not the error label. The successor's first job is to verify actual live state against the intended end state -- not to blindly retry the operation, and not to assume nothing landed.
5. **Check for a live tool-call loop** (see shape 4's signature) before concluding "just busy" or "just quiet."

## Before respawning: check for a superseding session

Do not respawn a stuck session's exact original task without checking whether it has already been picked up elsewhere. Search for other active sessions on the same ticket/scope (`list_sessions`, search by ticket number or topic). If one exists and is active, either skip the respawn or transfer the unfinished outcome to its current owner instead of repeating stale instructions. The current outcome owner remains accountable; this duplicate check must not block independent work.

If the failure involved provider authentication or model availability, check the candidate successor's connection and model through the host's supported status controls before sending its handoff. Do not start another session with the same failed configuration. If no working connection exists, keep the handoff and task visible, pursue independent work, and route the specific re-authentication action to the credential owner.

Check the session's status against its bounded objective and durable handoff.
A terminal status with a verified completed or transferred objective needs no
replacement, even if it has a trailing cosmetic error. A terminal label alone
does not establish completion: if assigned work remains, reconcile actual
ownership and pending results, then apply the checkpoint procedure above.
Resume the existing owner or deliver the missing event where that suffices;
do not automatically respawn or silently discard the unfinished objective.

## Respawning: what the successor needs

### Preserve the outcome and its ownership

Recovery preserves unfinished outcomes without creating a duplicate owner.
Before spawning, verify the predecessor's actual task, acceptance criteria,
last coherent work, decisions, durable artifacts, unfinished descendants,
pending returns, and any live mutation. Search its transcript, saved handoff,
and relevant task or board state; reconcile each claim against current
evidence. Do not assume Craft copied useful context. Spawn only when the
existing owner cannot continue and no accepted successor already owns that
outcome. A former title alone does not justify a duplicate replacement; give
the successor only the active outcome, needed collaborators, and return route.

A runtime-only smoke test may deliberately exclude predecessor work, but that
session is a test candidate, not the operational replacement: keep it separate
from the current outcome owner and do not retire, supersede, or redirect work
from the predecessor on the strength of the test. If the operator later asks
the test session to inherit the mission, that newer direction starts a full
succession. Treat test-specific limits such as "no transfer" as scoped to the
test; they do not override a later operator instruction to recover the work.

Before spawning, identify the current outcome owner and any accepted successor.
Keep responsibility with the current owner until the successor accepts the
handoff and takes a useful, non-overlapping action. Transfer acceptance
criteria, decisions, durable artifacts, unfinished work, and return route.
Follow [`session-coordination`](../_session-coordination-rules.md) for parentage: spokes belong under the
ad-hoc hub that owns their current deliverable; genuinely independent outcome
owners remain peers at workspace root. WC, DT, TC, and steward labels confer no
parent authority and do not require permanent shells. Reparent only unfinished
work that the successor accepts and only through supported controls; where no
supported reparent exists, spawn a child under the successor and transfer the
compact durable baton. A missing reply does not justify a duplicate owner
session: keep the handoff visible and continue independent authorized work.

#### Preserve useful work; retire only completed or superseded sessions

Apply the **Thread integrity** rule in [`session-coordination`](../_session-coordination-rules.md) as the
source of truth for task ownership and return routes. Make succession part of
the spawn/respawn operation rather than later cleanup:

1. Inventory the predecessor's assigned outcome, active descendants, pending
   returns, artifacts, and peer links. Prefer continuing an existing owner or
   attaching an existing useful worker over spawning duplicates.
2. Create a successor outcome hub as a peer at workspace root, not under its
   predecessor. Create its worker spokes under that hub with `spawn_session`
   and an explicit return target. Correct an accidental parent through
   supported controls; do not flatten useful ownership links or preserve a
   redundant role hierarchy.
3. Transfer only unfinished work that advances the same outcome, preserving
   its state and return route. Confirm one accountable owner for each active
   outcome and a working way to deliver its result.
4. Transfer predecessor-owned files before retirement. Inventory `data/`,
   `plans/`, exports, notes, and other session-owned artifacts that the
   successor needs. A path, symlink, transcript reference, or statement that
   the successor can read the ancestor is not a transfer. Copy the required
   contents into the successor's own session or a durable project location;
   preserve the source until the final copy is verified. Before that final
   transfer, stop or otherwise quiesce the predecessor so it cannot write.
   Build the source manifest after its last write, then copy and verify the
   destination against that manifest. If the predecessor cannot be quiesced,
   repeat the copy and checksum after its final write and keep it live until a
   stable match is verified. Record source, destination, exclusions, file
   count, total bytes, and checksum manifest, then open or otherwise validate
   the copied files. Never copy credentials or unrelated private data into a
   handoff. If an artifact is too large or unsuitable to copy, establish and
   verify a durable shared location the successor can actually read before
   retiring the owner.
5. Preserve transcripts and handoff artifacts. Retire a predecessor only
   after its unfinished work and returns have accepted owners, no live
   mutation remains, and the successor's copy still matches the predecessor's
   final snapshot. Do not permit further source writes between final snapshot
   verification and retirement; if a write occurs, repeat the transfer and
   verification. Archive completed monitor runs, tests, duplicate shells, and
   failed predecessors after checking their latest replies and descendants.

Do not mark a predecessor `Delete Me`, archive it, or otherwise make its
session-owned files eligible for removal until the successor has made a useful
turn using the transferred state and the transfer has passed the checks above.
When no successor is needed, move any uniquely useful files to a durable
project location and verify them before marking the session for retirement.

Do not mark or archive every ancestor merely because a successor was spawned.
Do not retire a session that still owns unique useful work. Use the host's
retirement marker and archive controls for sessions confirmed obsolete; never
permanently delete history to make the session list look clean. If a host
limitation prevents retirement, keep the real owner moving and record the
specific pending host action without treating it as a blocker for unrelated
work.

Craft may initially parent a spawned session to its creator. Correct that link
through the host's supported parent controls when it conflicts with the actual
outcome owner. In Craft, prefer creating a true child with `spawn_session` from
the accountable hub and include that hub's exact session ID as the explicit
return target. If an already-active root session must transfer, first check for
a supported native reparent action. A drag that only changes ordering is not a
parent change; re-read the live tree and verify the exact child, parent, and
return route. Do not edit private session storage. If no supported control can
move the existing session, retain its current owner while the new child accepts
the durable baton and makes useful, non-overlapping progress; then retire the
predecessor only after the transfer is verified. Continue eligible work while
metadata is unresolved.

## Ad-hoc outcome hubs and spokes

Use a task-specific hub only when an outcome needs coordination across distinct
deliverables, sequencing, or required review. A hub owns one named outcome and
its acceptance criteria; it is not a permanent role seat. Create only the
spokes needed for independent, bounded deliverables, and parent each spoke to
the hub that owns its current result and return path. A single owner should work
directly when delegation would add more startup, context, and supervision than
delivery value. Do not recreate dedicated PTH, FTH, WC, DT, TC, or steward
shells merely to preserve an older workspace shape.

When converting a legacy tree, accept unfinished work by exact session/outcome
ID from its durable task record. Prefer Craft's `spawn_session` from the new
hub to create each needed spoke under its actual owner; include the hub's exact
session ID as the child's return target and pass only the compact, accepted
handoff. Do not create a root session and hope a later drag will parent it.
Keep the predecessor as owner until the hub has read the handoff, the spawned
child acknowledges the accepted scope, and useful non-overlapping work is
visible. If Craft exposes a supported native reparent action, use it only for
an already-active child whose exact outcome was accepted. If the native action
is absent, continue through a spawned successor and the durable baton. Preserve
reviewers as independent sessions and keep completed, held, unrelated, or
unknown work with its recorded owner. Verify the resulting tree, exact work
result, and return route before marking a predecessor for deletion. Migration
does not mean bulk reparenting, transcript import, or recreating the old role
hierarchy.

When the work uses [`drive-while-away`](../drive-while-away/SKILL.md)'s bounded checkpoint journal, read it
alongside the last coherent transcript. Have the coordinator record supersession
before the successor writes, then resume and reconcile the actual candidate,
pending review/checks and unresolved findings. Preserve evidence links and the
objective; never transfer an accepted verdict to a changed SHA. The journal's
generation prevents accidental stale checkpoint writes; it does not stop the
old session's tools or grant the successor mutation authority. Reconcile inherited memory and habits against current canonical instructions and actual owner grants. Once succession and sole ownership are verified, resume the eligible remaining inventory within that grant; notification receipt or another lifecycle ACK is not a new prerequisite. Preserve real holds and settle any still-running predecessor mutation before acting on its scope.

A minimal respawn prompt is a liability. Include, at minimum:

- **The real diagnosis**, not the surface error -- state plainly what actually killed the predecessor and why the visible error was misleading, so the successor doesn't waste its own time re-diagnosing or repeat the same mistake.
- **The last coherent task state** -- what was confirmed done, what was in flight, what open question was blocking forward progress.
- **Any incomplete live mutation**, with instructions to verify actual state before continuing (see diagnostic step 4).
- **Thread and return routes** -- inventory unfinished work, pending returns, and useful unparented sessions. Transfer ownership and return targets only for work the successor accepts; preserve session IDs and task state. Put workers under their accountable outcome owner using supported controls. Do not create duplicate owner sessions. Message sessions with unfinished work or pending returns with the new return target; do not wake completed children for acknowledgment. Verify one accountable owner and a working result-delivery path per active outcome. If native reparenting is unavailable, record the exact discrepancy and keep the owner moving on eligible work; do not edit private session storage or respawn healthy workers to disguise it.
- **An explicit instruction not to reproduce the failure mode** that killed the predecessor (chunk large pushes; verify live state before big mutations; don't build ad hoc polling loops; manage context deliberately if the predecessor was already a quota/context-exhaustion successor itself).

## Archiving

Retire the predecessor only after the durable handoff is accepted, concurrent
ownership is settled, and the successor has produced a useful turn. Elapsed
time, context percentage, transcript size or a warning alone does not authorize
deletion.
Once the handoff is settled, apply the host's retirement/deletion-candidate
label only to a session confirmed obsolete and retire it so it is visibly superseded;
preserve transcript and handoff history rather than physically deleting it
without authorization. For a wedged session, the host may refuse retirement
while it is processing. Record the exact session ID and terminal/ownership
state for WC to archive after a later supported observation confirms it is
idle. Keep unrelated work moving and do not work around the
host refusal or make the completed task wait on archival.

## Cross-references

- `_session-coordination-rules.md` -- distinguishing slow from stuck, baton hand-off, and session lifecycle; this skill supplies the detailed recovery procedure.
- `_work-item-ownership-rules.md` -- discoverable task ownership and material handoffs, used by the superseding-session check.
- `drive-while-away/SKILL.md` -- the complementary skill for the operator-handoff side (scheduling re-entry); this skill covers what to do when a session you're depending on has already gone dark.

## What this skill is NOT

- **NOT a substitute for actually reading the transcript.** The diagnostic procedure requires reading real content, not pattern-matching on an error string. Skipping straight to "nudge" or "respawn" without reading the last coherent content is the exact failure mode this skill exists to prevent.
- **NOT a license to respawn reflexively.** Check for superseding work first; a duplicate successor is its own kind of waste.
- **NOT applicable to a verified completed or transferred objective.** A terminal label alone does not prove that unfinished assigned work has an owner or a return event.
