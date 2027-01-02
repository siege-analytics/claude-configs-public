---
name: branch
description: Start, name, isolate and clean up Git branches. Normal work starts from develop.
allowed-tools: Bash
---

# Branch

1. Look for existing work first: `git for-each-ref refs/heads refs/remotes`, `git worktree list`, and open pull requests. Continue what is there rather than starting twice.
2. Start from current `develop`, named explicitly:

   ```bash
   git fetch origin
   git worktree add -b feature/short-name /absolute/new/worktree origin/develop
   ```

   `git switch -c feature/short-name origin/develop` is fine when nobody else uses the checkout. Parallel sessions never share one. If the fetch fails, a known `origin/develop` is still a good start; say that it is cached.
3. Push it with `-u` when there is something to show.

## Names

`type/short-name`, under 60 characters. Types: `feature`, `fix`, `task`, `chore`, `hotfix`. Say what it does: `fix/committee-id-leading-zeros`, not `fix/ids`.

## develop and main

- Work lands on `develop`; `develop` is promoted to `main`. A pull request from `develop` to `main` is ordinary delivery, so open it yourself. Nothing else goes to `main` ([refusal:promotion-source]), and nobody commits or pushes to either directly ([refusal:protected-branch]).
- The repository's default branch being `main` does not change where work starts. If `main` is ahead of `develop`, still start from `develop`.
- No `develop` on the remote? After a successful fetch shows that it is missing, create it from the exact remote `main`. A failed fetch is not proof that it is missing.
- A release, hotfix or backport the owner asked for starts from the exact source the owner named. A branch name or label alone gives no exception.

## Cleaning up

Delete a branch and its worktree once merged. Work saved nowhere else stays ([refusal:work-destroyed]). Leave other people's branches, and never rebase or reset them.
