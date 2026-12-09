---
name: rules-audit
description: "Inspect and improve coherence across lessons, project rules, and org rules; fix authorized, well-evidenced conflicts instead of leaving a worklist when action is requested."
allowed-tools: Read Grep Glob Bash Edit Write
---

# Rules Audit

This skill reviews the **health of the rules system as a whole**: what is stale, duplicated, contradictory, or ready to improve. The ledger and distillation skills provide specialized capture and editing guidance; this skill can use them without turning each tier into a handoff gate.

When the user asks for an audit or repair, fix clear conflicts and authorized hygiene issues in the same pass. Preserve evidence and resolve related rules together. Leave a concise worklist only for decisions outside the current grant or genuinely ambiguous scope; a worklist is not a substitute for available repair work.

## When to run

Two triggers:

1. **On-demand** -- `/rules-audit` or an explicit request to reconcile rules.
2. **Project events** -- after a significant LESSONS.md import, before a quarterly retrospective, when starting work on a long-untouched repo.

The audit should be targeted and low-overhead. It may update clear, authorized rules in place; re-running should find no new changes unless evidence changed.

## What the audit covers

The audit checks four areas. Resolve in-scope issues as you find them; phases can be invoked individually with `--phase`.

### Phase 1 -- Tier 1 hygiene (`<repo>/LESSONS.md`)

For a focused request, inspect the relevant entries and their linked rules. Read the full ledger only for an explicit full audit. Check:

| Check | Worklist label | Action |
|---|---|---|
| Entry has no link | **Evidence missing** | Find the link or remove the entry |
| Phrased as advice ("be careful", "consider") | **Phrasing weak** | Rewrite as imperative rule, or drop |
| Recurrence = 1 AND >6 months old | **Stale candidate** | Archive (move to `LESSONS-archive.md`) or justify keeping |
| Evidence clearly supports a useful rule that is still absent | **Rule gap** | Add or update the smallest relevant rule; use [`distill-lessons`](../distill-lessons/SKILL.md) for Tier 1 → Tier 2 |
| Marked `**Conflicts-with:**` and not resolved | **Unresolved conflict** | Resolve before any further updates to either entry |

### Phase 2 -- Tier 2 hygiene (`<repo>/.claude/rules/*.md`)

Read every `.claude/rules/<topic>.md` file. For each rule:

| Check | Worklist label | Action |
|---|---|---|
| Two rules in the same topic file contradict | **Cross-rule conflict** | Resolve one wins (no soft coexistence) |
| Rule has no Tier-1 entries referencing it in 6+ months | **Possibly load-bearing? Possibly stale?** | Verify: is it still being violated, or has the codebase moved past it? |
| Rule is marked code-checkable but no enforcement (lint, pre-commit, CI test) exists | **Hardening overdue** | Add the enforcement, or downgrade to "human-checkable only" |
| Rule has no `**Evidence:**` link back to a Tier-1 entry | **Provenance broken** | Add the link or recreate the entry |

### Phase 3 -- Cross-tier audit (the unique value)

This phase is what justifies a single audit skill instead of three per-tier skills.

| Check | Worklist label | Action |
|---|---|---|
| A systemic failure is supported by project evidence, a production incident, or explicit owner direction | **Org rule gap** | Prepare the focused Tier 3 change through the normal PR path; cross-project recurrence strengthens evidence but is not a prerequisite |
| Tier-3 (org) rule conflicts with newer Tier-2 evidence | **Upstream needs updating** | Open PR against `claude-configs-public` to amend the org rule |
| Tier-3 rule has no Tier-1/Tier-2 evidence anywhere across known repos | **Stale upstream rule** | Surface for review; org rule may have outlived its evidence |

For cross-repo claims, use repositories the user has identified or that are already available in the workspace. If none are available, state that evidence limit and act on the verified local or incident evidence; do not turn unavailable repositories into a prerequisite for a focused repair.

### Phase 4 -- Coverage

| Check | Worklist label | Action |
|---|---|---|
| Topic with ≥5 Tier-1 entries but no Tier-2 rule file yet | **Missing topic file** | Create `.claude/rules/<topic>.md` and start promoting the eligible entries |
| Tier-2 rule not loaded by [`code-review`](../code-review/SKILL.md) (no path-form reference under `.claude/rules/`) | **Wiring gap** | Verify [`code-review`](../code-review/SKILL.md)'s glob covers the file location |
| LESSONS.md hasn't been touched in 90+ days but the repo has had commits in that window | **Capture gap** | Likely indicates [`lessons-learned`](../lessons-learned/SKILL.md) isn't being invoked -- flag for retrospective |

## Output format

A concise summary of changes and unresolved decisions is the default. Write a dated Markdown report only when requested or when a broad multi-repo audit needs a durable worklist:

```markdown
## Changes made

- <file>: <contradiction or duplicate resolved and behavior now expected>

## Remaining decisions

- <only an out-of-scope or genuinely ambiguous decision, with owner and next action>
```

When a durable audit report is requested, record its date in the report. Updating a ledger timestamp is optional and must not create a new edit solely for audit bookkeeping:

```markdown
- **Last audit:** YYYY-MM-DD (report: `RULES-AUDIT-YYYY-MM-DD.md`)
```

## Cadence and the wrap-up nudge

[`wrap-up`](../wrap-up/SKILL.md) reads the `**Last audit:**` line in `LESSONS.md`. If the date is more than 60 days ago, it prints a single-line nudge:

> Heads up: rules-audit hasn't run in N days. Consider `/rules-audit` before the next session.

The nudge is **not a blocker**. Run the audit only when it can change a rule or repair a real defect; do not repeat it to satisfy a calendar.

## Scope and handoff

Use [`lessons-learned`](../lessons-learned/SKILL.md) to capture a new observation and [`distill-lessons`](../distill-lessons/SKILL.md) for focused Tier 1 → Tier 2 edits. Continue through the normal PR path for Tier 3 changes. Make clear, reversible hygiene repairs in scope; reserve a decision for the user only when scope, ownership, or consequences are genuinely ambiguous.

## Anti-patterns

- **Leaving a well-supported repair as a worklist item.** If the authority and scope are clear, make the change.
- **Turning the evidence ladder into a waiting ladder.** Use evidence to make a proportionate decision; do not require repeated incidents when one verified production failure already demonstrates the defect.
- **Bulk removal on age alone.** Verify that a rule is obsolete before removing it; preserve useful history and links.

## Attribution

Defers to [`output`](../_output-rules.md). No AI / agent attribution in audit reports, commits, or comments.
