---
name: create-pr
description: Open a pull request - what goes in it, how to describe it and how to see it through to merge.
allowed-tools: Read Grep Glob Bash
---

# Create a pull request

**Dense pull requests.** Put many related fixes in one. Checks are slow and the queue clogs, so a second small pull request costs more than a longer first one. Split only when one part must ship or be reverted alone.

1. Check for an open pull request on the same work, and add to it if there is one.
2. Bring the branch up to date with its base and read the whole diff once as a stranger would. Look for secrets, leftovers and changes nobody asked for.
3. Push, then open it against `develop` ([`branch`](../branch/SKILL.md) covers `main`).
4. Ask for a review if another pair of eyes would help, and carry on. Merge when the required checks are green ([`merge`](../merge/SKILL.md)).

## Description

Write for someone who has not seen the work. Title under 70 characters, saying what changes for the user.

```markdown
What changes and why, in a few sentences.

Anything a reader could not guess: a choice between options, a risk, something left out.

How it was tested: the commands and what they showed. Say what was not tested.

Closes #123
```

Claim only what you saw ([`evidence`](../_evidence-rules.md)). Breaking changes follow [`writing-releases`](../_writing-releases-rules.md). Attribution follows [`output`](../_output-rules.md).

A stacked pull request names the one below it. When that one merges, retarget this one to `develop`.
