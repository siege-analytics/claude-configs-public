---
name: distill-lessons
description: "Turn useful Tier-1 lessons (from LESSONS.md) into coherent Tier-2 project rules at <repo>/.claude/rules/<topic>.md, resolving conflicts as part of the edit."
allowed-tools: Read Grep Glob Bash Edit Write
---

# Distill Lessons (Tier 1 → Tier 2 promotion)

This skill turns relevant Tier-1 evidence from `LESSONS.md` into clear Tier-2 project rules at `<repo>/.claude/rules/<topic>.md`. Group closely related findings when one coherent edit removes duplication; split changes when they have different owners, outcomes, or risk.

For the source ledger spec, see [`lessons-learned`](../lessons-learned/SKILL.md). For cross-tier hygiene and finding what to promote, see [`rules-audit`](../rules-audit/SKILL.md).

## When to use

Run when evidence needs to become a usable project rule, whether or not [`rules-audit`](../rules-audit/SKILL.md) has produced a worklist. A critical incident or explicit owner direction can be acted on directly; do not wait for a recurrence threshold to prevent a demonstrated failure.

Do **not** use this skill for:
- Promoting from Tier 2 → Tier 3 -- follow the repo's evidence and normal PR guidance in `CONTRIBUTING.md`; human-only authorship is not required
- Capturing a new lesson -- that's [`lessons-learned`](../lessons-learned/SKILL.md)
- Auditing the system as a whole -- that's [`rules-audit`](../rules-audit/SKILL.md)

## Eligibility

An entry is eligible when **any** of:

| Trigger | Threshold |
|---|---|
| Default recurrence | ≥ 3 |
| Production incident in the entry's history | ≥ 1 |
| Critical-severity finding (security, data loss) | ≥ 1 |
| Explicit reviewer or owner direction | sufficient to act; still state the evidence and scope |

Eligibility is informational on the Tier-1 entry itself -- this skill verifies it before proceeding.

## Workflow

### 1. Identify the entry

If invoked with `--entry <date-or-title>`, jump to step 2.
If invoked with `--all`, group related entries into coherent edits and keep unrelated topics separate.
If invoked with no args, select the clearest eligible entry and proceed; ask only if scope or ownership is materially ambiguous.

### 2. Verify eligibility

Read the entry from `LESSONS.md`. Confirm the trigger threshold is met and the entry is not already marked `**Promoted:**`. If the entry is ineligible, stop and explain why.

### 3. Choose the target file

Determine the appropriate `<topic>.md` under `<repo>/.claude/rules/`:

- Read the entry's content and identify the topic (e.g., "data-types", "idempotency", "auth", "spark-write-modes").
- If a matching file exists, that's the target.
- If no matching file exists, create a focused, consistently named topic file unless the topic's ownership or scope is materially ambiguous.
- The `.claude/rules/` directory is created if missing.

### 4. Resolve conflicts in the same edit

Read the existing rules in the target file and adjacent files when they overlap. If the new rule contradicts or duplicates an existing one, inspect the evidence and amend, replace, or combine the rules in the same edit. Preserve a genuinely unresolved owner decision, but do not stop unrelated eligible work or ask the user to resolve a conflict the evidence already settles.

### 5. Draft the rule

Distill the Tier-1 entry into a Tier-2 rule entry:

```markdown
## <imperative-one-liner>

**Why:** <one paragraph -- the underlying invariant; cite the original incident if any>

**How to apply:** <when this rule fires; what the violating pattern looks like; what the compliant pattern looks like>

**Code-checkable?** <yes / no -- and if yes, name the lint rule, pre-commit check, or CI test that would enforce it (or note "not yet -- TODO")>

**Evidence:** [LESSONS.md entry: `<date> -- <title>`](../../LESSONS.md#<anchor>)
```

### 6. Write the rule

1. Append the rule to the chosen `<topic>.md` (or create the file with a header if new).
2. Update the Tier-1 entry in `LESSONS.md` with a `**Promoted:**` line referencing the target file and today's date.
3. Do **not** delete the Tier-1 entry. Promoted entries stay in the ledger as the audit trail.

### 7. Suggest enforcement

If enforcement is worthwhile and fits the task, implement it with the rule. If it needs separate ownership or delivery, record a concrete follow-up with an owner; lack of enforcement does not block the usable rule.

If the rule is not code-checkable, ensure it's wired into [`code-review`](../code-review/SKILL.md) by updating the project's `.claude/rules/<topic>.md` (which `code-review` reads at the top of every review).

### 8. Commit

Use one commit for a coherent set of related promotions:

```
task: Promote LESSONS.md entry "<title>" to .claude/rules/<topic>.md

Refs: <ticket-from-original-incident-if-any>
```

If the original entry references a ticket, link it. If not, the promotion itself is exempt from ticket creation (it's a meta-action on existing tracked work).

## Topic file structure

A `.claude/rules/<topic>.md` file:

```markdown
# <Topic> Rules

Project-local Tier-2 rules for `<topic>`. Distilled from `LESSONS.md` entries by [`distill-lessons`](../distill-lessons/SKILL.md). Loaded by [`code-review`](../code-review/SKILL.md) at the start of every review.

For the promotion process, see [`distill-lessons`](../distill-lessons/SKILL.md). For the source ledger, see [`lessons-learned`](../lessons-learned/SKILL.md).

---

## <rule 1>

(rule body -- see step 5 format)

## <rule 2>

(...)
```

## Anti-patterns

- **Unrelated batch promotion.** Keep unrelated failure modes separate, but combine closely related evidence when it yields one clearer rule and removes repetition.
- **Inventing topic files.** Follow established topic taxonomy. Create a focused topic file when needed; ask only when the ownership or scope is genuinely ambiguous.
- **Skipping the conflict gate.** "I'll resolve it later" turns into "we have two contradictory rules now" within a quarter.
- **Deleting the Tier-1 entry after promotion.** The Tier-1 entry is the evidence; without it, the Tier-2 rule has no audit trail.
- **Treating one project entry as universal without checking scope.** Verify that the failure is systemic or make the rule explicitly project-scoped. A real cross-workspace incident or explicit owner direction can justify direct Tier 3 work through the ordinary reviewed path.

## Attribution

Defers to [`output`](../_output-rules.md). No AI / agent attribution in commits, ledger updates, or rule entries.
