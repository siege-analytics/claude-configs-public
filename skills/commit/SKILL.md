---
name: commit
description: Create clear commits - what to stage, what to check and how to write the message.
allowed-tools: Read Grep Glob Bash
---

# Commit

1. Look at `git status` and the diff. Be on a work branch, not a protected one ([refusal:protected-branch]); see [`branch`](../branch/SKILL.md).
2. Run the tests for what you changed. If they fail, fix the cause. If they cannot run, commit anyway and say so.
3. Stage files by name. Secrets, keys and `.env` files never go in ([refusal:secret-staged]). Leave changes that are not yours.
4. Write the message. The format is writing-prose:4 in [`output`](../_output-rules.md): a typed subject, then why, then the ticket if there is one.
5. Run `git log -1 --stat` to see that it holds what you meant.

A commit is one idea that someone could revert on its own. Put a pure move or rename in its own commit, so that the real change stays readable.

Amend only commits nobody else has. Hooks and signing stay on ([refusal:checks-skipped]): if a hook fails, fix what it found, or fix the hook.
