---
name: drive-while-away
description: When the operator hands off continuous work for an extended period, keep advancing the assigned outcomes and choose the least costly reliable continuation mechanism. Prefer foreground work, actual operation handles, event triggers, and bounded scripts. Schedule an LLM re-entry only when a future model action is necessary and each fire can advance a named acceptance outcome; never create recurring model runs merely to poll, report, or signal activity. Respect explicit run budgets and stop retries on provider limits. Do not claim operator-visible cadence unless this runtime proves it.
allowed-tools: Read Grep Glob Bash Write Edit
---

# Drive While Away

The operator handed off the keyboard. Your job is to keep working autonomously across the gap they cannot bridge by typing -- not to do one thing and stop for acknowledgment.

## Bounded checkpoints and recovery

For multi-step work, use the local journal helper and operating cycle in
[bounded-work checkpoints](references/bounded-work.md). Record objective,
owner, scope, bounded chunk, exact candidate, reported review/check state,
unresolved findings and next action before long waits or handoffs. Publish
material transitions and configured heartbeats through the available user
channel; reading/polling and queued messages are not progress. Select budgets
from the applicable host/session instructions. Repeated failure classes require
reconsidering the design of the failing approach, not a new approval checkpoint unless the contract requires one, while independent authorized work
can continue. The helper supplies durable metadata, not a timer, transport,
authorization decision or proof of runtime enforcement. Follow its resume and
supersession sequence after interruption or compaction.

## When to invoke

The operator's message contains any of these shapes:

- "Drive while I'm gone" / "drive while I'm out" / "drive while I'm away"
- "Monitor X" / "watch X" / "keep an eye on Y" -- paired with a time horizon longer than the typical turn
- "Keep going" / "keep the work moving" / "keep doing X" -- when the operator is leaving
- "Keep going and keep updating me" / "keep going while I ..." / "keep working through ..."
- "Merge all ..." / "do all ..." / "work through ..." when paired with multi-ticket, multi-PR, or operator-unavailable context
- "Check back periodically on Z" / "loop back when W happens"
- "I'll be gone for a few hours, can you handle ...?"
- "I'll be back in ..." / "check on me in ..." / "while I'm out"
- Standing-delegation invocations that grant authority to continue without per-item approval
- Any explicit time-bounded handoff: "for the next hour," "overnight," "until I'm back"

If the request is a one-shot wait for a single known-completing task ("wait until the build finishes"), use `Monitor` only in runtimes where it exists, and describe its visibility honestly. If `Monitor` events are agent-internal or unproven, do not promise the operator they will see live updates. This skill is for *driving* -- continuous, multi-target, possibly multi-action work that has no single terminal event.

## The failure modes this skill prevents

**Failure mode A: silent-after-handoff.** Agent says "I'll drive" or "standing by" and goes silent for hours. Next user prompt is the only thing that wakes it.

**Failure mode B: progress-summary-then-stop.** Agent does one or several tasks, presents a progress report ("Here's what I did..."), and ends the turn waiting for operator acknowledgment while backlog and useful foreground actions remain. Doing several items first does not make the stop valid; a scheduler is not a substitute for continuing available work.

**Failure mode C: intention-feint-then-stop.** Agent writes "continuing to the next ticket now," "I'll check the reviewer," or "watching release now" and then yields without the tool call or durable artifact. The sentence is a feint: it consumes the conversational turn while leaving no external motion.

**Failure mode D: activity-by-polling.** A recurring prompt starts a fresh model run to reread large context and check for changes that a script or event could detect. Unchanged runs spend capacity, create session clutter, and can keep retrying after quota exhaustion without advancing the assignment.

Continuation remains the default while eligible work exists; a recurring LLM scheduler does not. Continue useful foreground work. When the current turn must yield, select the cheapest mechanism that can resume the actual work. Stop a schedule only when its mission is complete, cancelled, or transferred with a real return route.

## Mechanism selection (read this section every time)

Two autonomous-re-entry tools may exist in Claude/Codex-style runtimes. They are **deferred tools** -- they are NOT in your function list by default. You MUST load them via `ToolSearch` before you can call them (see Step 0 below). Craft Agent sessions may not expose these tools; use the tools actually present in the session.

**Visibility boundary:** autonomous re-entry is not the same as operator-visible cadence. `CronCreate`, `ScheduleWakeup`, and `Monitor` may wake the agent or add agent-context events without rendering messages to the operator's chat UI. Unless the current runtime has proven operator-visible delivery in this deployment, phrase them as agent-internal scheduling aids and provide visible evidence through foreground tool calls, durable files, issue/PR comments, branch pushes, or release artifacts.

| Session context | Tool | Why |
|---|---|---|
| One known operation is still running | Wait on its actual handle (`Monitor`, job ID, CI run, process) | Observe that operation; do not create a periodic model loop around it. |
| A recurring measurement or health check | Bounded script, native alert, webhook, or platform event; invoke an LLM only for a concrete change or exception | Deterministic checks should not start a model session on every unchanged interval. |
| Regular Claude/Codex session with a named future reasoning action | `CronCreate` only if no cheaper event or script can trigger it | A scheduled prompt is a model invocation. Use it only when the next fire has useful, authorized work to perform. |
| User has invoked `/loop` and `ScheduleWakeup` exists | `ScheduleWakeup` for the requested loop | Keep the loop tied to a concrete outcome and suitable interval. A loop is not a license for unrelated fleet polling. |
| Craft Agent session without a native trigger | Continue foreground work; leave a durable task record and return route | Do not invent tools or create a prompt automation just to make the workspace appear active. |
| Work must survive a restart or multi-day gap | A durable event source or script first; a bounded LLM schedule only for model-dependent work | Persist task state, ownership, acceptance criteria, run budget, and re-entry trigger together. |

**There is no default recurring LLM schedule.** If unsure, keep working in the current turn or use a deterministic event/check. Ask only when the actual strategy or operator control would change; do not ask for routine scheduling details that can be chosen from the task's deadline and expected state-change rate.

### Cadence and model-run budget

There is no standard cadence table. Select a check interval only after establishing how quickly the watched state can change and how much delay the outcome can tolerate. Prefer an event trigger over polling. If the host exposes no event, run the measurement in a script and wake a model only when the script reports a material change or failure.

Before creating any recurring LLM run, record all of these in the durable task artifact or schedule: the named acceptance outcome, the useful action per fire, the event or reason polling is unavoidable, the maximum runs per hour/day and total run limit, the expiry/stop condition, and the estimated prompt/context size. Deduplicate by task/event ID. Each fired prompt may create a fresh session and consume capacity even when it finds no change; do not treat an unchanged run as free.

An in-prompt `iteration_count` can count only fires that reach the model; it cannot stop or count provider launches rejected before a prompt runs. A scheduler expiry bounds elapsed time, not the number of launches. Do not present either the prompt counter or expiry as a hard total-run budget.

Before creating a recurring model schedule, verify a limit that acts outside the model turn: a native attempt/cost cap that covers failed launches, or an external host-side monitor/failure handler that observes each attempt and disables or backs off the schedule at its limit. Verify that the enforcement is actually available in this runtime and record its handle and state. If neither exists, do not create a recurring model schedule; use an event/script or foreground work. A single one-shot re-entry is acceptable only when a failed fire leaves durable task state and a verified return route for the next attempt. Never rely on the next successful prompt to stop failed launches.

If a provider returns a quota or rate-limit error, do not spawn a successor, switch to another person's connection, or retry on the same interval. Disable or back off that prompt schedule, preserve the task's next step and known reset/return condition, and continue any independent work that does not need the unavailable model. Resume once service is demonstrably available.

For `/loop` sessions, use the interval the task actually needs. Do not choose intervals to optimize cache reuse at the expense of unnecessary model turns; prefer waiting on an operation handle or using a script/event filter when available.

## Handoff and re-entry setup

### Step 0: Load an autonomy tool only when needed

CronCreate, CronList, CronDelete, and ScheduleWakeup may be deferred in some runtimes. Load them with `ToolSearch` only when a scheduler is the cheapest reliable mechanism for a necessary future model action:

```
ToolSearch(query="select:CronCreate,CronList,CronDelete", max_results=3)
```

(or `select:ScheduleWakeup` for /loop sessions)

If `ToolSearch` returns the tool schemas, proceed. If they are not in the deferred-tool catalog (different runtime), see "If no autonomy tool is available" below.

### Step 1: Restate the directive

Restate the operator's directive in your own words so the wakeup prompt encodes a digested version, not the raw operator message. Example:

> Operator: "Drive while I'm gone -- watch the gold MV, deprioritize the backfills if they take headroom, merge any unmerged PRs."
>
> Restated: Drive the post-Phase-2.1.1 verification loop: poll the gold MV's `updated_at` and row counts each fire, deprioritize backfill jobs if Spark Connect shows queue pressure, check for unmerged PRs on the configured projects and merge if they meet the merge criteria for the relevant skill.

### Step 2: Identify the targets

List every concrete thing each fire will check. For each target:

- A single command or query that produces a yes/no or numeric answer.
- An action to take per answer.
- A way to know when the target is done.

If a target is too vague to encode this way, continue concrete work that is already authorized and record the uncertainty. Ask only if it materially changes the outcome or authority; do not schedule a vague loop.

### Step 2.5: Record a compact work inventory when handing off

When handing off to an autonomous re-entry mechanism, record a compact work inventory that names productive work available after the immediate probe finishes: PRs to review or merge, tickets to update, verification commands, release checks, or concrete investigation artifacts. Do not create a large inventory ritual for ordinary foreground work.

Use a durable artifact when the runtime permits writes; otherwise include the compact inventory in the scheduler prompt. If the first check is unchanged, the next action must still advance the named outcome or exit cheaply.

### Step 3: Pick the continuation mechanism

Use the Mechanism selection section above. Do not infer `CronCreate` from a long absence. Keep working in the current turn when useful work is available; choose an event or operation handle for passive waits; use a recurring LLM schedule only when its budget and per-fire action are explicit.

### Step 4: Schedule only when a model fire is necessary

If a model schedule is justified, call `CronCreate` (or `ScheduleWakeup` for `/loop`) with:

- **For `CronCreate`:** choose a task-appropriate interval; set `recurring: true` only when recurrence is needed; set `durable` only when the work must survive session restart. Keep the prompt compact and point to the durable task artifact rather than embedding large transcripts or repeated work inventories. Include the per-fire counter and stop condition in the prompt, but enforce the total-attempt budget and provider-failure backoff outside the model turn. If this runtime has no verified failure-aware enforcement, use a one-shot task or no scheduler.
- **For `ScheduleWakeup`:** use the `/loop` interval the operator actually requested or the minimal useful delay. Pass a compact directive and the durable task reference; do not repeat large context on every wake.

Record the returned job ID (for `CronCreate`) and the remaining run budget so you can stop it on completion, cancellation, transfer, quota exhaustion, or budget exhaustion.

### Step 5: Make the handoff legible

When a scheduler is used, tell the operator:

- The mechanism used (`CronCreate`, `ScheduleWakeup`, configured automation, or no scheduler available) and what it actually guarantees.
- Whether the mechanism is proven operator-visible in this runtime. If not proven, say that it is agent-internal/re-entry only and that visible evidence will be durable artifacts or foreground tool results when the agent is active.
- The first scheduled fire time in their local timezone, if a scheduler exists.
- The targets being watched and the action per result.
- The termination conditions (what makes you stop on your own).
- How they can stop the loop (`/cron-delete <id>`, ping you, change standing instructions, etc.).
- The scheduler's verified expiry, if relevant, and its scope. Claude Code recurring `CronCreate` tasks created on v2.1.330 or later expire after 30 days; tasks created on earlier versions retain the 7-day expiry. `/loop` currently expires 30 days after it starts. Check the actual provider/runtime before stating a limit. Expiry is a horizon, not a launch-count budget.

### Step 6: Continue or hand back

Continue immediately available authorized work. When only a verified wait remains and a working scheduler provides re-entry, end the fired response; the existing scheduler supplies the next turn. Without a scheduler, follow the host continuation limits above rather than promising another fire.

## Per-fire behavior (when the scheduler fires the next turn)

Each fired turn runs this loop:

1. Read the compact directive and named durable task artifact. Do not reload full transcripts or unrelated memory files.
2. Increment and persist `iteration_count` in the durable task artifact; if persistence fails, cancel the schedule instead of proceeding. This counts only prompts that reached the model. Track provider launch attempts separately through the verified external enforcement path.
3. Check cancellation, the total-attempt/cost limit, the granted horizon, and the provider-failure backoff before any no-op exit. If a limit or stop condition is reached, cancel the schedule now, even when the event/predicate is unchanged.
4. Confirm the schedule's event/predicate actually fired. If it did not, exit without starting broader inventory work; ideally the script or event source should have filtered this no-op before invoking the model. The external limit check above still applies.
5. Run the check for each target. Use real tool calls; "I'll check" without checking is the writing-claims:9 failure mode.
6. Take the prescribed action per result.
7. Produce substantive progress or new evidence: a completed action, changed authoritative state, or a finding that changes the next action. Preserve its artifact. A repeated status statement or rewritten unchanged blocker is not progress. A freshly verified live wait is a separate valid disposition when no independent authorized action remains.
8. Before yielding, check the remaining inventory for an authorized next action. Take it if available. Otherwise verify the specific live operation and continuation mechanism, or apply the whole-objective termination criteria below; do not manufacture an artifact to disguise inactivity.
9. Decide whether to **terminate the loop** (see termination criteria below). If terminating: call `CronDelete <job-id>` (or omit `ScheduleWakeup` for `/loop`).
10. Hand back after the progress or verified-wait self-check passes. Follow the operator's requested status cadence; otherwise keep routine scheduled turns quiet. An update does not require operator acknowledgment before authorized work continues.

An existing schedule firing does not prove that another fire is useful. Reassess its measured outcomes, run count, cost, and no-op rate; reduce or replace it when a script/event can filter unchanged state. The agent's job is to advance the assignment, not keep a schedule alive.

## Productive-turn bar

A drive-mode turn is productive when it changes authoritative state or leaves substantive new evidence the operator can inspect later. Examples include:

- ticket filed, updated, moved, or closed with evidence,
- PR opened, commented, reviewed, merged, or moved with evidence,
- branch pushed or commit created,
- self-review / hostile-review / investigation / pre-mortem artifact written,
- verification output captured in a durable file or ticket comment,
- first escalation of a blocker, or new evidence that changes its resolution, with `Blocked because` / `Waiting on` / `Unblocks when` evidence.

These artifacts must record actual work or new findings; creating another file or repeating a promise alone does not satisfy the bar. A verified live wait or authorized bounded passive watch may yield without pretending to be progress: retain its real handle or polling target, current observation and supported re-entry condition. A passive watch for future events needs no currently running target operation, but its polling and re-entry must be verified and remain within the granted horizon. If no authorized action, verified live wait or authorized bounded passive watch remains, apply the whole-objective termination criteria below.

## **DO NOT** stop at progress reports between fires

This is the inversion of the failure mode that makes the loop die.

After completing a checkpoint, do NOT:

- End unfinished authorized work merely to summarize what was just done.
- Substitute "Here's the status so far" for an available next action.
- Say "continuing now," "I'll check," "watching release," or any other action announcement without the same-turn tool call or blocker.
- Ask "Should I continue?" or "Want me to keep going?"
- Wait for operator acknowledgment.

The operator handed off the keyboard, not the objective. Preserve progress durably and perform the next authorized action when one is available. If the operator requested updates, send them at that cadence and continue; do not make acknowledgment a condition of further work. An intention announcement without the action is still an unsupported promise.

Keep routine fired turns quiet by default unless the operator requested visible updates. Do the work, distinguish progress from a verified wait or real impasse, and use the established scheduler for re-entry.

The exception: surface a material **escalation** (see below) with its evidence and affected target. A target-local blocker does not by itself stop the cron or independent authorized work.

## Termination criteria (when to actively stop)

You actively stop the whole loop ONLY when:

1. The operator explicitly stops or pauses the whole objective, or replaces it. A target-only pause parks only that target; continue other authorized targets. A status question or the operator returning does not by itself cancel it.
2. The original objective is genuinely complete.
3. The granted time horizon or applicable lease expires. Do not silently extend it; renew only within existing authority and current host capabilities. Respect the verified provider/runtime expiry; for Claude Code, see Step 5. Expiry bounds duration, not attempts.
4. The whole objective reaches a genuine impasse: no independent authorized action remains and there is no verified live wait or authorized bounded passive watch that can advance it.

When a whole-loop termination criterion is met, record the outcome or blocker and stop the existing job with `CronDelete` or the host's supported equivalent. Do not promise further fires after expiry or without a working scheduler. Stopping the scheduler does not itself cancel external jobs: preserve their handles and do not cancel or replay them without authority. On an authorized resume, inspect existing jobs and current state before restoring continuation. Otherwise keep the existing continuation mechanism; do not create duplicate jobs.

Apply these criteria to the operator's parent objective, not only the last batch of dispatches. Covered or held child assignments do not establish that objective's completion. Distinguish the user's explicit stop deadline from a finite implementation lease: within an existing continuing grant, routine lease reconciliation and renewal belong to the accountable outcome owner. Before retiring an episode with unfinished parent work, verify its replacement or bounded dependency-check route; merely naming incumbent owners or expecting a GitHub reply does not schedule a callback. Follow [`strategic-agency`](../_strategic-agency-rules.md) rule 2 for the role and handoff contract.

## Escalation criteria

Record and report the affected target when:

- An unexpected error remains unresolved after available diagnosis and authorized repair or preparation; report the concrete missing prerequisite.
- Its state persists across N fires (N=3 default) without progress. A freshly verified running CI job or collaborator executing the current work is a wait, not evidence of a stall merely because its state is unchanged. Check expected duration, configured timeouts and current step/result progress; an indefinitely stale in_progress label is not sufficient. Apply `[`session-coordination`](../_session-coordination-rules.md)` to verify the live operation and result channel; an activity label, queued message or alive process alone is not enough.
- Its next action needs authority or a required decision/review that the existing grant does not supply, or is subject to an actual hold.

Diagnose errors and perform repair or preparation within the existing grant; repeated failures require revising the failing approach, not unchanged retries. Follow `[`think`](../think/SKILL.md)` and the canonical autonomy/authorization rules. Park only the dependent action, name what unblocks it, and continue independent authorized targets. Do not delete the whole job because one target is blocked, treat supervision as new authority, bypass a hold, or replay an operation whose side effects are uncertain. An explicit user pause remains binding within its stated scope.

If the granted horizon expires, stop rather than treating independent work or a live wait as permission to extend it. If all targets are parked with no authorized next action and neither a verified live wait nor an authorized bounded passive watch, report the whole-objective impasse and stop the loop under the termination criteria above.

## If no autonomy tool is available or visible cadence is unproven

If neither `CronCreate` nor `ScheduleWakeup` exists in this runtime (different deployment, tools genuinely unavailable after `ToolSearch`), say so:

> "I cannot promise autonomous time-based re-entry in this runtime -- no scheduler tool is available. I can keep working during this active turn and leave durable artifacts, but future turns require an operator/platform trigger."

If a scheduler exists but operator-visible delivery is unproven or known broken, say so:

> "I can use the scheduler for agent re-entry, but I cannot promise you will see live chat updates from those fires in this UI. I will make progress visible through durable artifacts such as issue comments, PR updates, branch pushes, and verification files."

Do NOT silently accept the handoff. Per `[`writing-prose`](../_writing-prose-rules.md)` writing-prose:5 and `[`writing-claims`](../_writing-claims-rules.md)` writing-claims:9, "I'll drive" + no mechanism, or "you will see updates" + unproven visibility, is a lie of omission.

## Anti-patterns this skill prevents

| Anti-pattern | What it looks like | What's wrong |
|---|---|---|
| Saying "I'll drive" without a continuation path | Last assistant message ends with "Standing by; will probe when it lands." No operation handle, event, script, bounded schedule, or durable return route exists. | The work cannot resume as claimed. Choose the cheapest mechanism that can advance the outcome; if none exists, state the concrete platform limitation and preserve a return route. |
| **One iteration then stop, looking for praise** | Agent completes one task, presents a progress report, and yields while authorized work remains. | The report is not a completion signal. Continue available work in the current turn or arrange a useful, bounded return mechanism; never wait for praise or acknowledgment. |
| **Intention feint** | Last assistant line says "continuing to #111 now" or "watching release now," but no tool call or durable state change follows. | Future-tense chat is not work. In goal mode, action announcements require same-turn action, re-entry, or blocker evidence. |
| Calling an unavailable scheduler repeatedly | A tool lookup fails, then the agent retries variants or ends the whole assignment. | Diagnose availability once, use another supported mechanism, and keep independent work moving. |
| Unbounded recurring LLM prompt | A cron starts sessions on a clock even when nothing changed. | Model invocations cost capacity and create noise. Prefer a script/event filter; if a bounded schedule is the only option, set an explicit budget, expiry, deduplication key, and useful action per fire. |
| Confusing `Monitor` with driving | "Monitor `bd5po7f0p` will fire on terminal state." Then silence. | `Monitor` watches one operation; it does not itself perform the next task. After the handle completes, use its result to advance the assignment. |
| Vague scheduled prompt | `CronCreate(prompt="check on things")` | A fired turn cannot recover its goal. Encode the acceptance outcome, next action, compact task reference, budget, and stop condition. |
| Letting a schedule outlive its purpose | A completed task keeps invoking a model until expiry. | Delete or disable it when the outcome completes, is cancelled, transferred, rate-limited, or reaches its budget. |
| Briefing the operator between fires | Fired turn says "PR #42 is pending; I'll check again" but takes no available action. | Status is not a handoff. Publish material milestones when useful and continue any available authorized work. |

## Incident justification

**Incident A (the original failure mode -- silent after Monitor):** an operator-driven session in which the operator said *"I need to be gone for a few hours, can you drive while I am gone?"* The agent's last response set up `Monitor` on one background bash task and ended its turn. **Zero tool calls in the next 8 hours.** Operator returned to *"What happened?"* Root cause: agent thought `Monitor` was the same as driving. `Monitor` notifies on terminal state of one background bash; it does not autonomously fire a new turn.

**Incident B (the praise-seeking failure mode this rewrite addresses):** operator tells the agent to drive. Agent does one task, presents a progress report, then ends the turn waiting for acknowledgment while work remains. Root cause: treating a status response as a task boundary. The correction is to resume the standing mission after status, keep working when possible, and arrange re-entry only when yielding is necessary. A scheduler is one possible mechanism, not a required ceremony.

**Incident C (activity-by-polling):** recurring fleet automations launched fresh LLM sessions every 15 minutes even when there was no useful work to do; provider limits then caused repeated failed sessions. The correction is to detect routine state changes cheaply and invoke a model only when it can make a consequential decision or perform a concrete action.

## Cross-references

- For coordination retrospectives, proposed tooling or historical coverage accounting, read [coordination background](references/session-coordination-background.md). Routine dispatch does not require this reference.
- `[`writing-prose`](../_writing-prose-rules.md)` writing-prose:5 -- use a real mechanism for future-action commitments; this skill chooses one based on the task, not a preset cadence.
- `[`writing-claims`](../_writing-claims-rules.md)` writing-claims:9 -- applies when the agent claims state about what's happening between fires ("the build took effect"). Each fired turn must probe before claiming.
- `[`wrap-up`](../wrap-up/SKILL.md)` -- the symmetric session-end skill. Use wrap-up when the work is genuinely done; use this skill when the work continues past the operator's availability.
- `[`think`](../think/SKILL.md)` -- for non-trivial drive-while-away setups (overnight, multi-day, cross-system), run think first to design the loop's termination, escalation, and rollback paths before scheduling.

## Quick reference

```
Operator: "Drive while I'm gone for the next 3 hours."

Agent:
1. Identify the acceptance outcome and do available work now.
2. Wait on existing operation handles or use deterministic/event-based signals where possible.
3. Create a recurring model schedule only if it is necessary, bounded, and each run can take useful action; record budget and expiry.
4. Keep a durable task note with current state and next action. Give a concise handoff describing the actual return mechanism.

On re-entry:
1. Read the compact task note and inspect live state.
2. Resume the next authorized action; do not send a status-only turn while work remains.
3. If a real dependency blocks one target, park only that target and continue independent work.
4. Stop or disable any schedule when its outcome completes, transfers, is cancelled, hits quota, or exhausts its budget.
```
