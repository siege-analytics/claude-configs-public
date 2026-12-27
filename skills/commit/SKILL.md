---
name: commit
description: Create coherent reviewed commits that explain the change and reference the motivating task.
allowed-tools: Read Grep Glob Bash
---

# Instructions

0. Check the intended target, diff and existing authority using [`verify-before-execute`](../_verify-before-execute-rules.md). Refresh relevant evidence when it may have changed; no visible per-command verification template or same-turn re-reading ceremony is required.

0.5. **Branch guard -- verify you are NOT on a protected branch**
   1. Run `git branch --show-current` to get the current branch name
   2. If the branch is `main`, `master`, `develop`, `dev`, `development`, `staging`, `next`, or `integration` → **STOP**
   3. Preserve current work and prepare an isolated feature branch through [`branch`](../branch/SKILL.md) under the existing task authorization.
   4. Continue on that verified feature branch without asking for routine permission; hold only a genuine unresolved ownership or preservation problem
   5. Only proceed if the user explicitly overrides: "Commit directly to {branch}"
   6. If the user overrides, add `[direct-commit]` to the commit body as an audit trail
1. Review what has changed
   1. Run `git status` to see all modified, added, and untracked files
   2. Run `git diff` to review the actual changes (staged and unstaged)
   3. Read recent commit history (`git log --oneline -10`) to match the repository's existing style
2. Stage changes thoughtfully
   1. Group related changes into a single commit
   2. Separate unrelated changes into distinct commits
   3. Stage specific files by name -- avoid `git add -A` or `git add .` which can accidentally include secrets, build artifacts, or large binaries
   4. Never commit `.env`, credentials, tokens, or other sensitive files
3. **Run the AI-fingerprint scanner first, then code review** (see Pre-review gate below)
   1. Invoke [`detect-ai-fingerprints`](../detect-ai-fingerprints/SKILL.md) against the full selected staged snapshot and apply its task-scoped acceptance contract. Exit 2 or incomplete evidence blocks the commit. Fix every new, changed or newly exposed true violation. Exit 1 remains non-clean; only individually evidenced, independently reviewed unaffected inherited findings or demonstrated false positives can receive the documented disposition. No path exclusion or clean-scan claim is permitted for that result.
   2. Invoke [`code-review`](../code-review/SKILL.md) against `git diff --cached` for the structural rules and the six-layer methodology.
   3. Resolve every Blocker; resolve Majors or document why they're being deferred.
   4. If the user overrides in writing, mark the commit with `[review-skip]`. This does not exempt fingerprint scanning or its task-scoped acceptance contract.
4. **Run affected tests** (see Affected-tests gate below)
   1. Use the target layer's declared framework and maintained test commands. Select tests for the changed behavior and affected callers. Do not substitute pytest for a maintained unittest suite or impose Python discovery patterns on a Bun project.
   2. If `.claude/affected-tests.toml` exists, use its source-glob to test-glob mapping. Otherwise inspect the maintained test layout before using the fallback patterns below; a pattern miss does not prove tests are absent.
   3. Use bounded execution and the project's actual timeout policy. A maintained test taking more than a minute is not, by itself, a reason to skip it, relabel it or request permission. Preserve real infrastructure limits and report incomplete execution honestly.
   4. Diagnose the failing layer. Repair a real test or code failure before claiming that behavior verified; continue independent eligible work. When only a verification wrapper fails, preserve its failed receipt and valid individual test results, then use the scoped recovery described in [`testing-frameworks`](../_testing-frameworks-rules.md). Missing tests require an adequate test or a truthful documented limitation, not a silent pass.
   5. Override syntax: `[run-skip: Reason: <why>; Evidence: <observation>; Falsification: <disproof>]` in commit body. Legitimate cases: test infra under repair, dependency unavailable per `[`writing-code`](../_writing-code-rules.md)` writing-code:5 escape hatch. Track override frequency; using it more than once per session is a smell.
   6. Run the affected test command through `hooks/lib/test-evidence.py record --repo <target-repo> --think-gate <own-think-gate> --output <own-task-dir>/test-gate.json --source <exact-relative-source> --framework <declared-framework> -- <test-command>`. Repeat `--source` for every touched source. Use resolved literal paths to the exact installed producer and the selected own-task gate/adjacent receipt. The bound-session execution lane requires that task to be implementing with truthful target scope; publication review is not a prerequisite to running its tests; running tests is computation, not a read or own-scratch exemption. The producer records a version 2 content/revision receipt only after the command passes without source changes. Failed/interrupted receipts cannot authorize publication; do not edit them into success. Tests may run before the commit when it preserves exactly that tested content. Do not hand-upgrade legacy evidence; produce genuine current evidence. See `[`testing-frameworks`](../testing-frameworks/SKILL.md)` for the schema and report-only compatibility check.
   7. For a genuinely unbound native Git invocation, use that same producer with `--output /path/to/repo/test-gate.json` and omit `--think-gate`. This existing root-receipt route applies only when no supported host/session binding exists; an invalid binding cannot fall back to it. Keep the actual environment unchanged: do not invent a Craft identity or clear one to select this route. The receipt proves tested source content for native Git; it does not authorize a Craft action or replace a bound task's evidence.
5. **Check for a ticket reference** (see Task references below)
   1. Reference the existing task or user request; create a ticket only when useful or required by project policy
   2. For this repository's protected `develop`/`main` host validation, include a numeric same-repository issue reference such as `#1546`. The local commit hook also accepts `[task: ...]`, but that form does not satisfy the protected-host ticket policy.
   3. Do not require a routine user override merely because an authorized task has no issue. If a project-specific protected path requires one and none exists, create a concise task issue within the existing authorization rather than retrying with a local-only reference.
6. Write the commit message (see Message structure below)
7. **Verify the footer references the motivating ticket, or `[task: meaningful authorized task or request]` when no issue exists.**
8. Verify after committing
   1. Run `git log -1` to confirm the message looks correct
   2. Run `git status` to confirm nothing was missed or accidentally included

# Commit philosophy

A commit is a unit of meaning, not a unit of time. Each commit should represent one coherent change that can be understood, reviewed, and if necessary reverted on its own.

**One commit should do one thing.** If you find yourself writing "and" in the subject line, consider whether it should be two commits.

**Commit the why, not the what.** The diff shows what changed. The message explains why it changed. Code that is obvious from the diff does not need narration. Decisions, tradeoffs, and constraints do.

**Commit often.** Small, frequent commits are easier to review, bisect, and revert than large, infrequent ones. When in doubt, commit more granularly.

# Pre-review gate

**Every commit gets a code-review pass before it lands.** This is the operationalization of criterion (a) of [`definition-of-done`](../_definition-of-done-rules.md) at the pre-commit transition -- not just at PR-open.

**Gate target repository:** `repo_root` names the task's TARGET clone/worktree, never the session CWD or the Craft workspace merely because it is a configs checkout. Declare actual task paths in `scope_paths`; run target commands with explicit paths/`git -C` when the session CWD is elsewhere. Companion gates use the same target repo and exact session/task identity. Scope rejections must be corrected, not bypassed with root copies.

## What runs

After staging and before writing the message, invoke [`code-review`](../code-review/SKILL.md) with the staged diff as input:

```bash
git diff --cached
```

The code-review skill walks its standard six layers (correctness, security, data integrity, performance, error handling, readability) and reports findings with severity.

## Decision tree

```
Code-review finished?
├── No Blockers, no unresolved Majors? → Proceed to ticket check
├── Blockers exist? → STOP. Fix and re-stage. Do not commit.
├── Majors exist?
│   ├── Fix in this commit? → Re-stage, re-review
│   ├── Defer to a follow-up ticket? → Create the ticket NOW, link in commit body, then commit
│   └── User explicitly overrides? → Add [review-skip] to commit body with rationale
└── Only Minors / Nits? → Proceed; address inline in the same commit if cheap
```

## Override syntax

Override is for cases where the review surfaced a real finding but the right place to fix it is somewhere else (different commit, different repo, different sprint) -- not for skipping the review itself. The review still runs; the override only acknowledges deferred Majors.

```
[review-skip] Performance finding in legacy module deferred to ELE-512 -- out of scope for this commit.
```

If you find yourself reaching for `[review-skip]` more than once a week, the threshold is wrong somewhere -- either the review is flagging too aggressively, or the work is being scoped too broadly. Surface it in retrospective rather than normalizing the override.

## Why pre-commit, not just pre-PR

Catching findings at commit time is cheaper than catching them at PR time:
- The change is fresh in your head -- context-switch cost is zero.
- The diff is small -- one commit's worth of code, not a PR's worth.
- No collaborators are blocked -- no one is waiting on the PR.
- Findings turn into the next commit instead of a force-push.

The pre-PR review (in [`create-pr`](../create-pr/SKILL.md)) still runs -- it's a second pass over the cumulative diff and catches things that only emerge across multiple commits (architectural drift, accidental scope creep). The two reviews are complementary, not redundant.

# Affected-tests gate

Mechanical enforcement of `[`writing-code`](../_writing-code-rules.md)` writing-code:5 (no hypothetical code). Before the commit lands, the tests that cover the touched code must be run and must pass.

## What runs

Use the project's declared framework, maintained commands and affected caller coverage. For a Python project without an explicit mapping, these are candidate discovery patterns for a touched `<package>/X.py`; they do not select a runner or exclude an existing different layout:

- `tests/test_X.py`
- `tests/test_X_*.py`
- `tests/<package>/test_X.py`

Run the discovered tests with the maintained project runner. For a pytest project, `pytest -x` is one way to stop after the first failing control; it is not a command requirement for other frameworks.

Choose bounded execution suitable for that suite and honor explicit project limits. Keep slow checks visible at the required publication stage; do not silently skip required coverage because an arbitrary one-minute limit elapsed.

## Per-repo override

If `<repo-root>/.claude/affected-tests.toml` exists, use its source-glob to test-glob mapping instead of the default heuristic. Format:

```toml
[mappings]
"siege_utilities/connectors/*.py" = "tests/connectors/test_{stem}.py"
"siege_utilities/spark/*.py" = "tests/spark/test_{stem}.py tests/integration/test_spark_{stem}.py"
```

The `{stem}` template variable substitutes the basename without extension. Use this when the project's test layout does not match the default `tests/test_X.py` pattern.

## What happens when no test file matches

If the maintained layout and configured mapping contain no adequate tests, decide:

- Write a test in the same commit (preferred; `[`writing-tests`](../_writing-tests-rules.md)` writing-tests:1 requires it for behaviour changes anyway).
- Override with `[run-skip: Reason: <why>; Evidence: <observation>; Falsification: <disproof>]` in the commit body. Legitimate cases: pure refactor with no behaviour change, deletion of dead code, docstring-only edits to a public symbol that should also be running R-17.

A missing test file is not a silent pass. The agent must surface it and the operator sees the `[run-skip]` if one is used.

## Override

```
[run-skip: Reason: rename-only change with no source content edit; Evidence: git diff --summary and unchanged source blob; Falsification: changed content or import-path behavior requires affected tests]
```

Using `[run-skip]` more than once per session is a smell. The threshold is wrong somewhere -- either the affected-tests heuristic is mis-configured for the project, or commits are being scoped to changes that should not be committed without tests.

## Why this exists

`[`writing-code`](../_writing-code-rules.md)` writing-code:5 requires exercising the relevant dependency before claiming that code works. The receipt binds actual executed checks to source content and revision; review still assesses adequacy. It does not require repeating valid checks merely to create a new commit attempt.

# Task references

Link an existing relevant ticket in the commit footer. Do not create an issue solely to satisfy a universal ceremony. Preserve explicit project-specific ticket requirements and repair missing tracking within the existing grant. Use `[task: meaningful authorized task or request]` when no issue exists; local commit/publication hooks accept this reference without a fresh operator waiver. Some protected-host checks impose a stricter ticket format. In this repository's `develop`/`main` range check, use a numeric same-repository issue reference such as `#1546`; `[task: ...]` alone is insufficient there. If that project-specific path requires an issue and none exists, create a concise task issue within the current authorization and continue. Other applicable guards may accept project ticket identifiers or issue/task URLs. Bare `[no-ticket]` is invalid. The legacy structured `[no-ticket: Reason: <reason>; Evidence: <observation>; Falsification: <disproof>]` remains supported, but is not required for an ordinary authorized task.

# Message structure

## Format

```
{type}: {subject line}

{body}

{footer}
```

## Subject line

The subject line is the most important part. It appears in `git log --oneline`, blame annotations, PR merge lists, and notification emails.

### Rules

1. **Lead with a type prefix** matching the ticket and branch taxonomy:
   - `bugfix:` -- correcting behaviour that deviates from intent
   - `feature:` -- adding new behaviour
   - `task:` -- refactoring, cleanup, infrastructure, docs, tests, CI
   - `chore:` -- routine maintenance (dependency bumps, config, formatting)
   - `hotfix:` -- urgent production fix
2. **Use imperative mood** -- "Add validation" not "Added validation" or "Adds validation"
3. **Keep it under 72 characters** -- this is the display width of most git tools
4. **Be specific** -- "bugfix: Fix crash" is useless. "bugfix: Handle None committee_id in silver transform" is useful
5. **No trailing period**

### Synonyms

When reading existing commits, recognise these as equivalent:

| Canonical | Synonyms |
|-----------|----------|
| `bugfix:` | `fix:`, `bug:`, `patch:` |
| `feature:` | `feat:`, `enhancement:` |
| `task:` | `refactor:`, `tech:`, `infra:`, `docs:`, `test:` |
| `chore:` | `maintenance:`, `deps:`, `ci:` |
| `hotfix:` | `emergency:`, `critical:` |

When creating new commits, use the canonical type.

### Examples

```
bugfix: Preserve leading zeros in committee_id during silver transform
feature: Add geographic crosswalk time series to platinum tier
task: Split census module into census/ subpackage
task: Add round-trip test for zero-padded FEC identifiers
chore: Bump pyspark to 4.1.0
hotfix: Remove Sedona JAR reference that crashes executor pods
```

## Body

The body is optional for trivial changes and expected for anything non-obvious. Wrap lines at 72 characters. Plain prose only -- no bullets, no headers, no `## Summary` / `## Why` / `## Test plan` sections (those belong in the PR body, not the commit body). Length is determined by what the why genuinely requires: a typo fix is one line, a non-obvious rewrite may be three paragraphs.

### What to include

Write a few sentences of plain prose covering whichever of these the change actually requires:

- The motivation for the change, where the diff alone does not make it obvious.
- The tradeoff chosen if alternatives existed, and a sentence on why each alternative was rejected.
- Constraints from external systems, subtle side effects, or assumptions a future reader will not see in the diff.
- What was left out and why, if the scope was bounded.

### What to omit

- Bullets and section headers. Bullets in commit bodies are a tell; the commit body is prose.
- Self-justifying adverbs (the seven words named in `[`writing-prose`](../_writing-prose-rules.md)` writing-prose:3); see that rule for the list.
- Em-dashes (`--`). Use `--`, a comma, or a period. Per `[`writing-prose`](../_writing-prose-rules.md)` writing-prose:1.
- Play-by-play of the diff ("Changed line 48 from int to str").
- Filler ("This commit updates the code to...").
- Attribution to tools or assistants (see Attribution policy below).

### Example body

```
The bronze-to-silver transform was casting committee_id to integer,
which stripped leading zeros. FEC identifiers use zero-padding to
encode registration era, so C00000547 and C0000547 are distinct
entities.

Changed the Delta schema to use StringType for all FEC identifier
columns (committee_id, candidate_id, report_id). This is consistent
with how the FEC bulk download formats them.

Alternative considered: zero-pad after the fact using lpad(). Rejected
because it assumes a fixed width, which varies by identifier type.
```

## Footer

The footer links the commit to its motivating task and related context; use existing ticket references where available.

### Ticket references

Reference tickets so that the ticketing platform can auto-link:

```
Refs: #42
Fixes: #42
Closes: #42
Part-of: #38
```

- `Fixes` / `Closes` -- use when this commit fully resolves the ticket
- `Refs` -- use when this commit is related but does not resolve the ticket
- `Part-of` -- use when this commit is one of several that address a ticket

For cross-repo references:
```
Fixes: <org-a>/<repo-a>#42
Refs: <org-b>/<repo-b>#335
```

### Ticket reference patterns by platform

| Platform | Patterns |
|----------|----------|
| GitHub | `#42`, `owner/repo#42`, `GH-42` |
| GitLab | `#42`, `group/project#42` |
| Jira | `PROJ-42`, `ELE-42` |
| Linear | `ELE-42`, `SU-42` |

### Breaking changes

If the commit changes a public API, CLI interface, or data format:

```
BREAKING: silver table schema changed -- committee_id is now StringType.
Downstream consumers expecting IntegerType will need to update.
```

# Staging patterns

## One logical change, multiple files

Stage all related files together. Prepare the complete intended message, including existing required trailers; to retain the current message, read the full HEAD message into an owned regular file in a separate action. The existing task grant covers this repair and normal checks.

```bash
git add src/transforms/silver.py tests/test_silver.py docs/schema.md
git commit -F /path/to/prepared-message.txt
```

## Multiple logical changes in the working tree

Stage and commit each change separately:

```bash
git add src/transforms/silver.py tests/test_silver.py
git commit -m "bugfix: Preserve leading zeros in committee_id during silver transform

Refs: #42"

git add src/census/api.py src/census/__init__.py
git commit -m "task: Split census module into census/ subpackage

Part-of: #335"
```

## Fixing a mistake in the previous commit

For an unpublished owned tip, amend it directly:

```bash
git add forgotten_file.py
git commit --amend -F /path/to/prepared-message.txt
```

For an ordinary source correction after a push, create a new commit rather than rewriting shared history. Prohibited AI/agent attribution is different: another commit cannot remove a trailer from an earlier candidate commit. Follow [`output`](../_output-rules.md), Diffs and destructive operations, for bounded cleanup of the owned candidate history. For a message-only repair of an unpublished tip, use `git commit --amend --only -F /path/to/prepared-message.txt` with no path arguments so unrelated staged file changes are excluded; inspect the resulting tree against the retained original tip. Ordinary source corrections may still use the amend procedure above. Earlier candidate messages can be reworded through scoped rebase. A published owned feature branch may be rewritten only under the existing role and project policy, coordinated with active writers and using the explicit expected-tip lease required by [`output`](../_output-rules.md). Never rewrite protected branches or another owner's/shared history outside that grant.

Do not stop the whole objective because attribution cleanup is pending. Continue authorized implementation, design and verification; hold only the publication or rewrite action whose readiness or authority is missing. Preserve genuine human authorship, keep the attribution ban and hooks intact, and rebind required exact-head evidence after cleanup. Do not ask for repeat authority or use a repository-wide history filter as an automatic repair.

# Sensitive files

Never commit these:

- `.env`, `.env.local`, `.env.production`
- `credentials.json`, `service-account.json`
- `*.pem`, `*.key`, private SSH keys
- API tokens, passwords, secrets of any kind
- Large binary files (datasets, images, compiled artifacts) unless the repo is designed for them

If a sensitive file is staged, unstage it:

```bash
git reset HEAD .env
```

If it was already committed, remove it from history and rotate the credential immediately.

# Attribution policy

**NEVER** include AI or agent attribution in commit messages. This includes:
- No `Co-Authored-By` trailer of any kind
- No "Generated with Claude Code", "Made with Cursor", "Built with Codex", or any AI tool mentions
- No `🤖`, `[bot]`, or other markers that signal AI involvement
- No attribution to any AI assistant, code generation tool, or agent framework
- This applies to the subject line, body, and footer -- every part of the commit message

# Checklist

- [ ] Intended target, diff and existing authority checked; refresh evidence where relevant context may have changed, without a per-command template
- [ ] **Not on a protected branch** (main, develop, etc.) -- or user explicitly overrode with `[direct-commit]`
- [ ] Changes are grouped into logical, single-purpose commits
- [ ] Files are staged by name, not with `git add -A`
- [ ] No sensitive files (secrets, credentials, keys) are staged
- [ ] **[`detect-ai-fingerprints`](../detect-ai-fingerprints/SKILL.md) completed** on the selected staged snapshot and proposed commit message; actual new/changed/newly exposed violations fixed, with any non-clean disposition meeting its independent evidence contract
- [ ] **[`code-review`](../code-review/SKILL.md) ran on the staged diff** -- Blockers resolved, Majors addressed or deferred-with-ticket, or `[review-skip]` documented in commit body
- [ ] **Affected tests ran and passed** -- per the heuristic or `.claude/affected-tests.toml`, or `[run-skip: Reason: <why>; Evidence: <observation>; Falsification: <disproof>]` documented in commit body
- [ ] Subject line: type prefix, imperative mood, under 72 chars, specific
- [ ] Body explains the why (if the change is non-trivial)
- [ ] **Footer references the relevant task or ticket** where available; preserve explicit project requirements
- [ ] Motivating task is clear; any explicit project ticket requirement is satisfied
- [ ] No AI/agent attribution anywhere in the commit message
- [ ] Verified with `git log -1` and `git status` after committing

Bound-session test evidence is task-keyed: include the exact full ticket reference (or explicit task id), session id and repo scope. Workspace/repo `test-gate.json` singletons cannot satisfy a bound task. Multiple tasks in one session retain independent evidence. Genuinely unbound native Git retains the root-receipt route in step 4; invalid or unresolved host binding does not qualify.
