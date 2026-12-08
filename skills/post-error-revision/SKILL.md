---
name: post-error-revision
description: "Record what changed when empirical evidence disproves a durable assumption. Preserve the learning in the existing task or PR while the fix moves forward; do not create a ticket or delay repair just to complete a template."
user-invocable: true
---

# Post-error revision

Use this skill when a production observation, failed check, review finding,
revert, or surfaced falsification disproves an assumption in a rule, ticket,
PR, test, hook, documentation, or prior task record.

The purpose is to correct the model that led to the failure and prevent the
same mistake. The record supports the repair; it does not precede or gate it.
For an active defect, keep fixing and validating. Add the learning to the same
issue, PR, commit, or task before declaring the work complete. If no tracker
item exists, use the current PR or task record. Do not create a ticket solely
to host this note.

## Record the useful delta

For a consequential or reusable finding, use this compact structure:

```markdown
## Post-error revision

Triggered by: <failure, review, incident, or falsification>
Observed: <log, test, file, URL, or concise user report>
Falsified assumption: <the incorrect belief and where it was recorded>
Revised model: <what evidence now shows>
Implication: <fix, verification, and any related docs/rules to update>
```

For a routine, low-impact correction, a short note in the existing task or PR
is enough. Do not force the five-field form when it adds no useful information.
Keep evidence factual; never claim to have performed a check that was not run.

Update source documentation or knowledge loci that still describe the false
behavior as part of the same repair when they affect future work. Preserve a
useful old assumption as superseded rather than erasing the history.

When several findings disprove the same assumption, consolidate them into one
coherent correction. A new ticket is appropriate only when the follow-up has a
separate owner, deadline, or delivery boundary that needs tracking.

## Commit and review

Use the existing task or ticket reference required by the repository. Do not
add a ticket just to satisfy this skill. A post-error record may be linked in a
commit or PR when useful, but it is not an extra approval or publication
condition. The `post-error-revision-required` hook surfaces a reminder; it
does not block a correction for missing post-error paperwork.

When an existing issue tracks the work, the repository's commit policy accepts
references such as:

```text
Refs: #<originating-ticket>
Refs: #NNN
```

These are examples of reference syntax, not a requirement to create a ticket.
Follow any stricter repository commit policy that applies to the work.

Use the repository's normal, risk-proportionate checks and review. The
standalone `check-post-error-revision.sh` can validate the five-field form when
that form is used; its output does not replace fixing the defect.

## Anti-patterns

- Delaying a necessary repair until a ticket or template is created.
- Filing a second ticket when the current PR or task already tracks the fix.
- Rewriting history as if the original assumption had been correct.
- Treating a passed check as proof that the underlying assumption is true; use
  the relevant runtime or source evidence.

## Related rules

- `writing-rules:6` in `_writing-rules-rules.md` owns the rule.
- `[`definition-of-done`](../_definition-of-done-rules.md)` owns the outcome and evidence standard.
- `[`autonomy`](../_autonomy-rules.md)` owns continuation when one action or prerequisite is held.

## Attribution

Defers to `[`output`](../_output-rules.md)`. No AI or agent attribution in work records.
