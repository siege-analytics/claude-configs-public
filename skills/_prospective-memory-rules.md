---
description: 'Always-on. Standing conditional instructions ("do X when Y") decay over the trajectory; compliance drops 2--21% under load (Mittal 2026). This rule names the mitigations: repeat the conditional in each verification block; re-quote standing constraints at decision points; treat self-checks as cognitive-load-dependent and prefer mechanical hooks where available. Sibling to `[`standing-approval`](_standing-approval-rules.md)` which defines how to PARSE the conditional; this rule defines how to RETAIN it.'
---

# Prospective Memory

A standing instruction with a conditional gate -- "merge when reviewed," "ship when CI green," "send when she signs off" -- is a **prospective memory** task: the agent must hold the conditional in active attention and only execute when the condition fires later in the trajectory. LLMs are empirically poor at this.

[Mittal (2026), "Did You Forget What I Asked? Prospective Memory Failures in Large Language Models"](https://arxiv.org/pdf/2603.23530) finds, verbatim from the abstract: "Across three model families and over 8,000 prompts, compliance drops by 2-21% under concurrent task load. Vulnerability is highly type-dependent: terminal constraints (requiring action at the response boundary) degrade most, with drops up to 50%, while avoidance constraints remain comparatively robust." The failure mode parallels human cognitive psychology on prospective memory: the harder the trajectory loads working attention, the more likely the conditional gate decays into a soft suggestion.

The sibling rule `[`standing-approval`](_standing-approval-rules.md)` defines how to PARSE a "do X when Y" instruction -- what "Y" means, what the gate requires. This rule defines how to RETAIN the parsed instruction over a long trajectory so it actually fires at execution time. Both are needed; either alone is insufficient.

## The four rules

**prospective-memory:1. Repeat the standing instruction's conditional in every covered action's verification block.** When `[`verify-before-execute`](_verify-before-execute-rules.md)` fires on an action covered by a standing instruction (merge, push, send, deploy), add a `**Standing-conditional**` line to the block:

```
**Standing-conditional**: <quote the conditional from the standing instruction, verbatim>
**Conditional-met**: <evidence the condition holds; same-turn tool calls only>
```

The conditional is quoted verbatim, not paraphrased, because paraphrase is where the decay shows. If you can't quote the conditional verbatim, you've already lost it -- re-read the originating message before acting.

This mitigation is from Mittal's "salience-enhanced format (explicit instruction framing plus a trailing reminder)" finding (per the abstract: this format "recovers much of the lost compliance").

**prospective-memory:2. Position constraints at the FRONT of any plan, not at the terminal end.** When authoring multi-step plans (in commit messages, PR bodies, agent-to-agent handoffs, task lists), put the conditional gate FIRST, not last. "After CI passes, merge" is more reliable than "merge -- after CI passes."

This mitigation is from Mittal's finding (verbatim from abstract): "terminal constraints (requiring action at the response boundary) degrade most, with drops up to 50%". Front-loading is mechanical defeat of position-based decay.

**prospective-memory:3. Cognitive load reduces compliance; mechanical hooks beat self-checks under load.** The empirically measured drop (2--21%) applies UNDER LOAD. When the agent is in a high-load state -- long conversation, dense tool-call cycles, multiple parallel artifacts, time pressure -- self-checks decay. Mechanical interventions (CI blocks, PreToolUse hooks, tool-layer permission tiers per Anthropic's [Claude Code auto mode](https://www.anthropic.com/engineering/claude-code-auto-mode)) do not decay.

The rule of thumb: if the conditional is load-bearing AND the trajectory is long-running, **wire a mechanical check** for it. Examples in the pour-now / siege framework: PreToolUse hook blocks on `mcp__github__merge_pull_request` when the PR's review-approved state is missing; CI gates that block merge until a named reviewer has signed off. The mechanical check is the artifact that survives the agent's cognitive load.

Self-checks remain necessary for novel conditionals where a hook hasn't been wired yet. They are not sufficient.

**prospective-memory:4. Scope uncertainty to the gated action.** The cited study supports explicit quitting for potentially harmful or otherwise unsafe tool actions. Apply that safety principle to the action governed by the conditional: if its condition is ambiguous, do not perform that action until you verify it. First re-read the originating instruction and current canonical task state; age or uncertainty in recall is a reason to recover the source, not evidence that the grant expired. If the condition still cannot be verified, record the exact dependency and responsible owner, then ask only if the missing information is material and cannot be recovered through the normal handoff. Continue every independent authorized path toward the parent outcome. An ambiguous or stale hold summary must never suspend unrelated work.

The siege existing rule `[`verify-before-execute`](_verify-before-execute-rules.md)` § Evidence requires same-turn tool calls for corrections. Apply that same-turn evidence requirement to the gated action itself. If its condition cannot be verified in the same turn, hold only that action; do not convert the uncertainty into a whole-mission stop.

## What this rule is NOT

- **NOT a directive to re-quote every instruction in every verification block.** Only standing conditionals -- instructions that carry into future actions via a "when X" gate. A one-shot user instruction in the immediately preceding turn is not a standing conditional; the verify block already covers it via Standards/Intent.
- **NOT a substitute for the hooks.** Mechanical enforcement (rule 3 above) is the strongest mitigation. The verification-block additions (rule 1) are the second-best when no hook is available. Don't read the rule as "the verify block alone is enough."
- **NOT a general mission-stop rule.** Per-turn instructions ("read file X then summarize") execute in the immediate trajectory. For a standing instruction, only the specific future action gated by an unverified condition is held; independent work remains active.

## Relationship to other rules

- **`[`standing-approval`](_standing-approval-rules.md)`** -- defines how to PARSE a "do X when Y" instruction (what "ready" means; gate vs. permission vs. timing-deferral). This rule defines how to RETAIN the parsed instruction over a long trajectory. Standing-approval is the linguistic layer; prospective-memory is the attention/memory layer.
- **`[`verify-before-execute`](_verify-before-execute-rules.md)`** -- defines the per-action verification block. This rule extends the block with the `Standing-conditional` / `Conditional-met` rows when a standing instruction is in force.
- **`[`definition-of-done`](_definition-of-done-rules.md)`** -- defines what "done" means structurally. This rule defines how to keep the done-ness checks live over time.
- **`[`writing-claims`](_writing-claims-rules.md)`** -- defines claim-grounding discipline. The `Conditional-met` evidence in this rule's block is the same shape as writing-claims:2's same-turn falsifying check.

## Why this rule exists

The originating session's 2026-06-09T05:17Z diagnosis (smooth-gold session `260603-windy-bronze`, attached as `docs/diagnoses/2026-06-09-conditional-as-unconditional.md` in this PR) catalogued nine mechanisms that compound to produce conditional-as-unconditional failures. The standing-approval rule (siege PR #381) addresses the parsing mechanism (mechanisms 2b, 2c, 2i). This rule addresses the retention mechanisms (2e, 2d, 2g):

- **2e (long-context conditional decay)** -- directly addressed by rules 1 (repeat) and 2 (position).
- **2d (no mechanical enforcement)** -- directly addressed by rule 3 (prefer hooks).
- **2g (multi-agent visibility gap)** -- addressed by rule 4 (recover the canonical handoff or ask the responsible owner if needed, while independent work continues).

Mechanism 2a (training selection toward completion) is not addressable at the rule layer; it requires training-side intervention (see ["Sycophancy in Large Language Models"](https://arxiv.org/html/2411.15287v1) for the canonical analysis). The runtime mitigations in this rule do not fix the underlying disposition but reduce the surface area where it produces wrong actions.

## Empirical references

- Mittal (2026), "Did You Forget What I Asked? Prospective Memory Failures in Large Language Models," [arxiv 2603.23530](https://arxiv.org/pdf/2603.23530)
- "Check Yourself Before You Wreck Yourself: Selectively Quitting Improves LLM Agent Safety," [arxiv 2510.16492](https://arxiv.org/pdf/2510.16492)
- "Sycophancy in Large Language Models: Causes and Mitigations," [arxiv 2411.15287](https://arxiv.org/html/2411.15287v1)
- "AGENTIF: Benchmarking Instruction Following of Large Language Models in Agentic Scenarios," [arxiv 2505.16944](https://arxiv.org/pdf/2505.16944)
- "When helpfulness backfires: LLMs and the risk of false medical information due to sycophantic behavior," [npj Digital Medicine](https://www.nature.com/articles/s41746-025-02008-z)
- "The Instruction Gap: LLMs get lost in Following Instruction," [arxiv 2601.03269](https://arxiv.org/html/2601.03269)
- Anthropic, "How we built Claude Code auto mode," [anthropic.com](https://www.anthropic.com/engineering/claude-code-auto-mode)

## Attribution

Defers to `[`output`](_output-rules.md)`. No AI / agent attribution in any artifact this rule applies to.
