---
name: create-pr
description: Create a pull request with structured description, linked tickets, and commit narrative. Enforces bidirectional linking.
allowed-tools: Read Grep Glob Bash
---

# Instructions

Before any commit-range or ticket scan, resolve the review base. Normal work
targets `develop`: refresh when available, prefer verified
`refs/remotes/origin/develop`, or use known `refs/heads/develop` offline with an
honest cached-status report. Verify the selected ref with
`git rev-parse --verify "${REVIEW_BASE}^{commit}"` and record that commit as
`REVIEW_BASE_COMMIT`; use the same pinned commit for every scan below. If neither
ref exists, follow [`develop-guard`](../develop-guard/SKILL.md) to verify/bootstrap develop first,
preserving existing work. A failed network read is not evidence of absence.
For explicitly authorized release/backport work, resolve and verify its separately
approved target instead; do not replace it with develop. This selects the review
base, not authority to rewrite an existing branch.

1. Understand the full scope of the PR
   1. Run `git log "$REVIEW_BASE_COMMIT"..HEAD --oneline` to see all commits
   2. Run `git diff "$REVIEW_BASE_COMMIT"...HEAD --stat` to see all files changed
   3. Run `git diff "$REVIEW_BASE_COMMIT"...HEAD` to review the actual changes if needed
   4. Read the related ticket(s) to understand the intended outcome
2. **Identify the motivating task** (see Task references below)
   1. Collect existing ticket references and the authorized request
   2. Link relevant tickets without creating a new issue solely for ceremony
   3. Preserve explicit project-specific tracking requirements
3. Determine if the branch is ready
   1. All commits should be pushed to the remote
   2. Run the relevant checks for the changed surface; use the repo's CI as the complete validation path
   3. Check for merge conflicts with the pinned base
   4. If reviewable work exists but validation or integration remains, open a draft and state what remains. Do not hold a useful reviewable draft for completion of every readiness check.
4. Write the PR title and description (see PR structure below)
5. Create a normal-development PR from the verified target checkout's actual tool working directory, with explicit repo, source head, and develop base. For GitHub, use `gh pr create --repo <owner>/<repo> --base develop --head <source-branch> --title <title> --body-file <readable-body-file>`; add `--draft` when appropriate. Use the target platform's documented equivalent elsewhere. Start a native CLI worker with the absolute registered worktree as its process working directory, or pass that path as a Craft spawn `workingDirectory`; if the host later needs a cwd change, use its supported control and verify the readback. Verify the tool cwd and `git rev-parse --show-toplevel` / branch / HEAD before publication. Use the direct command by default. The local hook can also resolve a leading literal `cd <accepted-path>` when the PR command follows in the same `&&` list and that path resolves to the caller's Git common directory, including a linked worktree; self-review uses that worktree's exact commit. Dynamic or cross-repository targets and multiple `cd`s remain unresolved. Keep the publication call to one PR action and set the actual tool cwd whenever the literal route is unclear. When this action requires a Task binding, read [task evidence and lifecycle](../think/task-evidence.md), resolve or create this session's own Task under its current host identity, and bind its exact identity through the host's current-turn binding or a standalone `CCP_TASK_ID='<full-task-id>'` Bash prefix; never reuse a parent's session binding. Keep the PR body in a readable local file and use `--body-file`; when the host has session task data, place it there. Do not let the CLI default branch select main. If develop is absent, use [`develop-guard`](../develop-guard/SKILL.md) to bootstrap it safely first. An explicitly authorized release/backport may use the exact Task-bound main proposal path documented in [`develop-guard`](../develop-guard/SKILL.md); the branch name alone grants no authority.

For a develop → main promotion, once the installed promotion route has been
verified and the current decision authorizes it, the agent owns opening the
reviewable PR from the pinned, reviewed `develop` tip. Use `develop` directly
as the head and name the production base explicitly (`--base main` for GitHub).
Do not create a same-commit `promote/*` copy: it adds a push and another
self-review check without changing the reviewed source. Do not route PR creation
to the operator just because `main` is the destination. Opening the PR starts
its review and hosted checks. After the exact PR head receives required
independent review and checks pass, carry it through the verified merge queue
under the standing steward/hub role grant or task-specific operator grant. Do
not hand PR creation or queue admission back to the operator as routine work.
Keep owner holds and required review/CI in force unless standing operator authorization or the task grant covers an override. An authenticated repository administrator may use the standalone, full-head-pinned `gh pr merge ... --admin` route documented in `docs/pinned-merge-queue.md`; it receives no queue exemption and still requires the ordinary per-task repository scope and local review evidence. Never use direct REST merge.
6. **Move each referenced ticket to In Review** per `[`ticket-lifecycle`](../_ticket-lifecycle-rules.md)` (or add `Status: In Review` comment when no mutable status field is available)
7. **Update each referenced ticket with a comment linking back to the PR** (bidirectional linking)
8. Add reviewers, labels, and project board assignment as appropriate

# PR philosophy

A PR is a narrative, not a dump of commits. The reviewer is reading the PR to decide: "Is this change correct, complete, and safe to merge?" Everything in the PR description should serve that question.

**The PR describes the change as a whole.** Individual commits describe individual steps. The PR description synthesises them into a coherent story: what problem was solved, how, and what the reviewer should pay attention to.

**The reviewer's time is expensive.** A well-written PR saves review cycles. A vague PR generates back-and-forth questions that could have been preempted.

**One PR, one purpose.** A PR that fixes a bug, refactors a module, and adds a feature is three PRs. Keep the scope tight so reviewers can evaluate one thing at a time.

# Readiness and tracking

Before requesting review, inspect the cumulative diff and provide the problem, resulting behavior, relevant validation and any remaining limitations. Use [`self-review`](../self-review/SKILL.md) and [`definition-of-done`](../_definition-of-done-rules.md). Link the existing task or issue when available; a clear authorized request may be cited directly unless project policy requires a ticket.

A draft PR may be opened as soon as it gives reviewers useful context. State what remains. Opening a draft does not certify merge readiness. Required checks and review must pass before merging; do not hold the draft for missing board placement, an unavailable bot, or a ceremonial artifact.

## Task references

When the change addresses existing tickets, list them in the PR description:

```markdown
## Tickets

- Fixes #42
- Refs #38
- Part-of <org>/<repo>#357
```

- Use `Fixes` / `Closes` when the PR fully resolves the ticket
- Use `Refs` when the PR is related but does not resolve the ticket
- Use `Part-of` when the PR is one of several that address the ticket
- If no ticket exists, cite the authorized request or task instead unless the project policy requires an issue.

## Bidirectional linking: Ticket → PR

After creating the PR, **update each referenced ticket** with a comment linking back:

```markdown
PR opened: owner/repo#123
Branch: feature/geographic_enrichment_phase1
Status: In Review

### Changes in this PR
- Brief summary of what this PR does relative to this ticket
```

### Platform-specific linking

| Platform | How to link |
|----------|-------------|
| GitHub | PR URLs auto-link in issue comments. Use `gh issue comment` to add the reference |
| GitLab | MR URLs auto-link. Use `glab issue note` to add the reference |
| Jira | Add the PR URL in a comment or use smart commits |
| Linear | Linear auto-links GitHub PRs if integration is configured. Add a manual comment if not |

## Bidirectional verification

When tickets exist, verify both directions and the lifecycle transition after creating the PR and updating those tickets. Run the ticket-specific examples below only for actual referenced tickets. Without a ticket, verify the cited authorized task/request; do not require issue comments or a ticket-reference grep.

```bash
# Verify PR has ticket references
gh pr view 123 --json body | jq -r '.body' | grep -iE '(Fixes|Closes|Refs|Part-of)'

# Verify ticket has PR link and In Review status fallback comment
gh issue view 42 --json comments | jq -r '.comments[].body' | grep "PR opened"
gh issue view 42 --json comments | jq -r '.comments[].body' | grep "Status: In Review"
```

# PR structure

## Title

The PR title follows the same conventions as commit subject lines:

1. **Type prefix**: `bugfix:`, `feature:`, `task:`, `chore:`, `hotfix:`
2. **Imperative mood**: "Add" not "Added"
3. **Under 72 characters**
4. **Specific**: "bugfix: Preserve leading zeros in FEC identifiers" not "Fix bug"

If the PR maps to a single ticket, the title can mirror the ticket name. If it spans multiple tickets, the title should describe the unifying theme.

## Description template

```markdown
## Summary

One to three sentences: what this PR does and why. Not a restatement of
the title -- explain the motivation and approach at a level the reviewer
needs to evaluate the change.

## Tickets

- Fixes #42
- Refs #38
- Part-of #357

## Changes

A structured walkthrough of what changed, organised by concern rather
than by file. The reviewer should be able to read this section and
understand the shape of the change before looking at any code.

### {Concern 1, e.g., "Schema changes"}
- What changed and why

### {Concern 2, e.g., "Test coverage"}
- What was added, what was updated

## Commits

| SHA | Description |
|-----|-------------|
| `abc1234` | Refactored silver transform to preserve string types |
| `def5678` | Added round-trip test for committee_id zero-padding |
| `ghi9012` | Updated Delta schema documentation |

## Testing

How this was tested. Be concrete:
- Which test suite(s) were run and their results
- Manual verification steps taken
- Environment tested on (local, cluster, staging)

## Risks and review guidance

(Optional but valuable) Point the reviewer to the parts that need the
most scrutiny. Call out:
- Areas where you are least confident
- Subtle behavioural changes that the diff doesn't make obvious
- Performance implications
- Migration or backwards-compatibility concerns

## Screenshots / output

(If applicable) Before/after, logs, query results, or other evidence.
```

# Writing the summary

The summary is the most important paragraph in the PR. It should answer three questions:

1. **What was the problem?** -- One sentence describing the deficiency or need
2. **What does this PR do about it?** -- One sentence describing the approach
3. **Why this approach?** -- One sentence (if the approach isn't obvious) explaining the tradeoff or constraint that led to this design

### Good example

> The bronze-to-silver transform was casting FEC identifiers to integer,
> which stripped leading zeros and caused entity collisions downstream.
> This PR changes all FEC identifier columns to StringType in the Delta
> schema, preserving the original zero-padded format from the FEC bulk
> download. StringType was chosen over post-hoc lpad() because identifier
> width varies by type.

### Bad example

> This PR fixes a bug with committee IDs. Updated the schema and added
> tests.

# Writing the changes section

Organise by concern, not by file path. The reviewer thinks in terms of "what problem area is this touching" not "what files were modified."

### Good structure

```markdown
### Schema changes
- Changed `committee_id`, `candidate_id`, and `report_id` from IntegerType
  to StringType in the Delta table definition (`silver_schema.py`)
- Updated the bronze-to-silver transform to skip the integer cast (`silver_transforms.py`)

### Test coverage
- Added round-trip test: write 100 bronze records to silver, read back,
  compare identifiers (`test_silver_identifiers.py`)
- Added data quality assertion: no committee_id with length != 9

### Documentation
- Updated schema docs to reflect string types for FEC identifiers
```

### Bad structure

```markdown
- Updated silver_schema.py
- Updated silver_transforms.py
- Added test_silver_identifiers.py
- Updated docs/schema.md
```

# Commit table

Include a table of all commits in the PR. This gives the reviewer a map of the change at a glance and lets them review commit-by-commit if they prefer.

- List commits in chronological order (oldest first)
- Use short SHAs
- Write a brief description (can differ from the commit subject if a simpler summary helps)
- For large PRs, group commits by concern with subheadings

# Platform-specific commands

## GitHub

```bash
gh pr create \
  --repo <org>/<repo> \
  --base develop \
  --head <source-branch> \
  --title "bugfix: Preserve leading zeros in FEC identifiers" \
  --body-file /absolute/path/to/pr-body.md

# After creating, update tickets with PR link
gh issue comment 42 --repo <org>/<repo> --body "PR opened: <org>/<repo>#123
Branch: bugfix/fix_committee_id_leading_zeros
Status: Ready for review"
```

### Adding to project board

```bash
gh project item-add 1 --owner <org> --url <pr-url>
```

### Requesting review

```bash
gh pr edit <number> --add-reviewer username
```

## GitLab

```bash
glab mr create \
  --title "bugfix: Preserve leading zeros in FEC identifiers" \
  --description "## Summary ..." \
  --assignee dheerajchand \
  --label "bug,data-quality"

# After creating, update tickets
glab issue note 42 --message "MR opened: !123
Branch: bugfix/fix_committee_id_leading_zeros"
```

## Cross-platform

For dual-tracked repos, create the PR on the primary platform and add a comment on the mirror platform linking to it.

# PR merge and ticket update

When a PR is merged:

1. **Update referenced tickets** with a merge comment:
   ```markdown
   PR #123 merged into develop.
   Commits: abc1234, def5678
   ```
2. **Move tickets to In Review** (or equivalent) if not already there
3. **Close tickets** only if the PR merge fully resolves them AND the user has approved

# Draft PRs

Use draft PRs when:
- Work is in progress but you want early feedback on the approach
- CI needs to run before the change is ready for review
- You want to show the scope of a change before it's complete

```bash
gh pr create --draft \
  --repo <org>/<repo> \
  --base develop \
  --head <source-branch> \
  --title "feature: [WIP] Geographic crosswalk pipeline" \
  --body-file /absolute/path/to/pr-body.md
```

Convert to ready when done:

```bash
gh pr ready <number>
```

# PR size guidelines

| Size | Files | Rough LOC | Review approach |
|------|-------|-----------|-----------------|
| Small | 1-5 | < 100 | Single pass, quick review |
| Medium | 5-15 | 100-500 | Review by concern, one session |
| Large | 15-30 | 500-1000 | Review commit-by-commit, may need multiple sessions |
| Too large | 30+ | 1000+ | Consider splitting into multiple PRs |

If a PR is large, explain in the description why it can't be split and suggest a review strategy.

# Author identity

In CraftAgents, check actual session labels and apply `_output-rules.md`
§Author Identity. Outside CraftAgents, preserve the configured Git identity
unless the operator supplied a different author. Do not invent session labels
or request labels from a host that does not provide them.

# Attribution policy

**NEVER** include AI or agent attribution in PR titles, descriptions, or metadata. This includes:
- No "Generated with Claude Code", "Made with Cursor", "Built with Codex", or any AI tool mentions
- No `🤖`, `[bot]`, or other markers that signal AI involvement
- No `Co-Authored-By` trailer of any kind in the merge commit
- No attribution to any AI assistant, code generation tool, or agent framework
- This applies to the title, description body, commit table, and any comments on the PR

Before merging, inspect the exact merge method and resulting message. Do not use a squash operation that would synthesize a `Co-Authored-By` trailer; choose a supported merge/rebase path that preserves the no-trailer rule. If an owned unpublished commit has such a trailer, continue the authorized source work and repair that candidate history before publication. Never turn the repair into a reason to stop the task or rewrite protected/shared history.

# Platform support: GitHub vs GitLab

This skill is written GitHub-shaped (`gh` CLI, "pull request"). On GitLab, the same workflow + structural requirements apply with these substitutions:

| GitHub | GitLab |
|---|---|
| `gh pr create --base <branch>` | `glab mr create --target-branch <branch>` (short: `-b`) |
| `gh pr edit <n> --add-reviewer <u>` | `glab mr update <n> --assignee <u> --reviewer <u>` |
| `gh pr view <n>` | `glab mr view <n>` |
| `gh pr ready <n>` | `glab mr update <n> --ready` |
| `gh issue comment <n>` | `glab issue note <n>` |
| `gh pr create --draft` | `glab mr create --draft` (same flag name) |
| "pull request" terminology | "merge request (MR)" terminology |
| `defaultBranchRef.name` (gh repo view) | `default_branch` (glab repo view --output json) |

Default-branch metadata is descriptive; it does not select the normal feature source or PR base. Normal development uses develop even when the repository default is main.

The structural requirements (commit-table, ticket-references, Testing section, bidirectional ticket linking, no AI attribution) bind both platforms identically. The `pr-base-guard.sh` hook (CCP#198/#201) enforces target-branch shape on both `gh pr create` and `glab mr create`.

# Checklist

- [ ] All commits pushed to remote
- [ ] Commits reference their motivating ticket or authorized task/request, preserving project-specific tracking policy
- [ ] Tests pass on the branch
- [ ] No merge conflicts with base branch
- [ ] Title: type prefix, imperative mood, under 72 chars, specific
- [ ] Summary answers: what was the problem, what does this PR do, why this approach
- [ ] Existing tickets linked when applicable; otherwise the authorized task/request is cited
- [ ] Changes section organised by concern, not by file
- [ ] All commits listed in the commit table
- [ ] Testing section describes concrete verification
- [ ] Reviewers assigned
- [ ] PR added to project board
- [ ] Each existing referenced ticket links back to the PR; ticketless work verifies its task/request citation
- [ ] No AI/agent attribution anywhere in the PR
- [ ] Cross-platform sync: mirror platform updated if dual-tracked
