---
name: stalled-session-recovery
description: Find out why a session stopped making progress - errors, rate limits, wrong settings or a stuck operation - and repair or replace it. For a specific signal, not for regular sweeps.
allowed-tools: Read Grep Glob Bash
---

# Stalled sessions

The last error is often not the cause. Read back to the last useful work before deciding.

| What you see | Likely cause | What to do |
|---|---|---|
| Limit or quota message with a reset time | The provider's limit | Wait for the reset. No retries, no new session on that connection. Then resume one session first |
| The same error at once, every time | Wrong model, connection, permission mode or missing tool | Correct the setting, then send one message |
| Nothing for a long time, with an operation open | A stuck command, or one that is just slow | Look at the process and its output. Stop it only if you started it |
| Long replies, no progress | Too much context, or a lost goal | Compact, and restate the goal and next action |
| It finished and is waiting | Nobody read the result | Take the result and go on |

An "in progress" label or an accepted message does not prove that anything is running. Look for a running operation or a queued message. If a message is still queued, do not send it again. A time-out while looking is not proof that the work stopped.

## Replacing a session

Only if it cannot go on. Give the new one the goal, the state, the next action, real holds and links, never a transcript. First put results that exist only in a temporary folder somewhere lasting. Start it with the right model, connection and write permission. The old one keeps the work until the new one has done something useful; then close it.

## Closing sessions

Check that it has no open work, unmerged change, running job, schedule or file that someone still needs. Use the host's own archive control. Do not edit its session files, and do not archive what belongs to someone else. If a control is missing or fails, leave the session and say so.

No timed checks that read every session. They cost more than the work they watch.
