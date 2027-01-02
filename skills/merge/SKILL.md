---
name: merge
description: Merge a pull request once its required checks are green, promote develop to main, then deploy and look at the result.
allowed-tools: Read Grep Glob Bash
---

# Merge

Agents merge their own and each other's work, but not an outsider's or from a fork. Reviews never hold it.

1. Check the exact head: open, not a draft, no conflicts, required checks green.

   ```bash
   gh pr view 123 --json state,isDraft,headRefOid,mergeStateStatus,statusCheckRollup
   ```

2. Read review comments. Fix proven faults; answer the rest.
3. Merge that head, with the repository's usual method:

   ```bash
   gh pr merge 123 --merge --match-head-commit FULL_HEAD_COMMIT
   ```

   With a merge queue or checks still running, add `--auto`. Going around a required check is refused ([refusal:merge-unproven]); fix a broken check. If jobs fail within seconds without running, see [`ci-billing-failure-merge`](../ci-billing-failure-merge/SKILL.md).
4. See that it is merged, deploy by the project's route, and look at the result where it is used ([`production-acceptance`](../production-acceptance/SKILL.md)).
5. Delete the branch and close the ticket.

## develop to main

Promote with a pull request from `develop` ([refusal:promotion-source]) and a merge commit, so that both branches keep the same history. Never squash or rebase it. Afterwards fetch, and check that the remote `main` contains the promoted commit.

If a merge went wrong, revert it with a new commit. Protected branches are never rewritten ([refusal:history-forced]).
