---
name: lessons-learned
description: Learn from a failure or a remark that keeps coming back - find the cause, fix it and keep only what will help next time.
allowed-tools: Read Grep Glob Bash Edit Write
---

# Lessons learned

Repair first. Then make it hard to happen again, in this order of preference:

1. Remove the thing that caused it.
2. Add a test, or change a default.
3. Correct the document or rule people were following.
4. Add one line to the repository's `LESSONS.md`.

**After a failure,** write down what people experienced, what happened in order, the cause you proved, why nobody noticed sooner, and what was changed. No blame. Put it in the ticket. Then look for the same fault elsewhere.

**A lesson** is one line: do this, or do not do that, because of this, with a link. "Read FEC identifiers as strings; integers lose leading zeros." If it is already there, add the new link. If you cannot say it as a rule, it is not one yet.

**Turning lessons into rules:** after the third time, move it to the project's own rules, or to a shared rule here if it applies everywhere ([`writing-rules`](../_writing-rules-rules.md)). Delete the lesson it replaces. When you find rules that disagree, fix them.
