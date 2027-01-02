---
description: Working with other sessions and agents - when to add one, what to tell it, handing over, waiting, provider limits and closing sessions.
---

# Session coordination

**session-coordination:1. One owner per outcome.** Work alone unless a second session gives real parallel work, other skills or an independent read. Titles such as hub, coordinator or reviewer carry no authority.

**session-coordination:2. Give goals, not steps.** Say what result is wanted, which limits are hard, where to look, and who gets the answer. Leave the method to the agent doing the work. If it should only read, say so; it then does not write. For Git work give it its own worktree.

**session-coordination:3. Reviewers help; they never hold work.** A reviewer shows a fault with a failing test or a reproduction. The author decides, and fixes proven faults before the code is used. Ask for a review and carry on. Never describe unreviewed work as reviewed.

**session-coordination:4. Talk directly.** Message the session that has the answer. Batch what you send. Do not relay through a third, and do not send status nobody asked for.

**session-coordination:5. Hand over once.** Pass the goal, the current state, the next action, any real holds and links to the evidence, never credentials. The old owner stays responsible until the new one has done something useful. Keep lasting knowledge in the project's own documents, not in a transcript.

**session-coordination:6. Wait on events, not on a loop.** Start a long job once, keep its handle, and work on something else. Check again when it signals or when you need the result.

**session-coordination:7. Spend in proportion.** Use the cheapest model that does the job; step up after a real miss or where a mistake is costly. In Craft pass `llmConnection` with the model, and only the sources needed. No timed sweeps that read every session.

**session-coordination:8. On a rate limit, wait.** No retries and no new sessions on that connection. Honour the reset time, go on with work that does not need it, then resume with one session first.

**session-coordination:9. Close what is finished.** Before archiving, check that the session owns no open work, unmerged change, running job or file that someone still needs. Judge by that, never by age or title. Use the host's own controls; never edit its session files. See [`stalled-session-recovery`](stalled-session-recovery/SKILL.md).
