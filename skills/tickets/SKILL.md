---
name: tickets
description: Find, create, update, split and close tickets in GitHub, GitLab, Jira or Linear. Use when the owner asks for a ticket or when work needs a lasting record.
allowed-tools: Read Grep Glob Bash
---

# Tickets

A ticket records what was settled, for the next person. It is never a condition for starting, committing or merging.

- **Search first, open and closed.** The cause you are about to investigate is often already written down. Try the error text, the table or function name, and the symptom.
- **Use the one that exists.** Create a new one only if someone else will pick it up, or the owner asks.
- **Create:** a title saying what is wrong or wanted; what happens now and what should; the evidence; how someone will know it is done. Leave the method open. Check the facts before writing them.
- **Update:** once, when something changed that a reader needs: a decision, a cause, a blocker, a result. Not for status.
- **Split:** only when parts can ship separately and someone will work on them separately. Each part delivers something by itself.
- **Close:** when it is merged and seen working where it is used. One comment: what changed, the link, and what is left over. If it is only merged, say so and leave it open.

Use the tracker the project names in its `PROJECT.md` or README, otherwise the repository's own issues. With GitHub, write bodies to a file and pass `--body-file`. A bare `@name` notifies that person, so use it only if you mean to. Never put secrets or personal data in a ticket.
