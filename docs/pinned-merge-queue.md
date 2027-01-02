# Pinned merge queue requests

The queue lane recognizes a remote operation, rather than a local file write. It needs no local Think gate, local review artifact or local test receipt. Existing merge-role authority, owner holds and GitHub's required checks still apply. Completing those prerequisites does not require another operator confirmation when authority already exists.

Use this lane only after the matching reviewed Core release is installed. Read the actual PR identity and current full head first, then supply literal values in one standalone command. The gate does not execute the mutation.

## Merge your own ready pull request without a Task

```sh
gh pr merge 1794 --repo siege-analytics/siege_utilities --merge --match-head-commit FULL_40_HEX_HEAD
```

This works from any directory in a session that has no active Task. One fresh GitHub read must show all of these:
- your account opened the pull request, and it is open and not a draft;
- its head is the pinned commit;
- GitHub reports the merge state as clean, so required checks and every branch protection rule are satisfied;
- at least one check ran. A failing check that is not required is accepted only when another check is required;
- in `siege-analytics/claude-configs-public`, a merge to `main` comes from `develop`.

A review is not asked for unless branch protection on GitHub requires one. The same proof replaces the local publication checks, because the local checkout may be at another commit. Administrator flags, automatic merge, branch deletion, squash and rebase are not part of this route.

A session with an active Task still needs that Task to cover the merge: its repository, state and role apply as described below. When GitHub shows the pinned head ready, the local publication checks are not repeated for it either. The `cd <worktree>` form keeps those checks.

## Exempt destination branches

The no-task queue exemption applies only to a pull request whose destination branch is listed in `QUEUE_EXEMPT_BASES` in `hooks/lib/github-merge-queue.py`. The base is the server-reported `baseRefName`, compared exactly, and a fresh branch-rules read must confirm that GitHub requires a merge queue. If the branch has no queue, CLI merges fall back to the ordinary task path and full publication checks; GraphQL is denied. Other bases receive no exemption.

## CLI form

```sh
gh pr merge 1794 --merge --match-head-commit 8801a13290e9a8cb72e7a2a92fc4c4e7522f954e --repo siege-analytics/siege_utilities
```

These are historical example values, not a request to repeat that merged operation. The hook verifies the resolved PR/head, that its destination branch is an exempt base, and that the branch currently requires a merge queue, using bounded read-only lookups. This form is limited to a required queue. GitHub remains authoritative; a policy-read/execution race is not an atomic queue guarantee.

The normal `GH_REPO` selector is supported when no `--repo` is supplied, including from a workspace directory outside any Git checkout. An explicit repository takes precedence. The proof reads the hook process environment (`GH_REPO`, `GH_HOST`). The requested command runs in the Bash tool's shell, whose profile can set a different environment. Keep these routing selectors identical, or pass `--repo`. This does not create merge authority. Alternate GitHub hosts are outside this supported lane.

### Ordinary Task worktree merge in Craft

When a Craft session has a persistent SDK working directory outside its assigned repository, use the exact physical root recorded by its own implementing Task. Supply the Task identity, repository and reviewed full head in one literal command.

```sh
cd /absolute/physical/task-worktree && CCP_TASK_ID='owner/repository#123' gh pr merge 456 --repo owner/repository --merge --match-head-commit FULL_40_HEX_HEAD
```

Replace the example values with the selected Task and actual PR. The root must be the Task's physical Git worktree and its local origin must match the explicit repository. The pinned head must be checked out in that worktree. The ordinary Task and publication checks run at that location, including for eligible `main` promotions. Git redirects, implicit repository selection, additional shell operations and administrator flags are refused on this form. GitHub's required queue, review and check rules still apply.

Craft's fixed GitHub CLI credential helper may remain in the host environment for the actual authenticated command. The Task repository proof discards injected Git configuration and rejects every other ambient location or config redirect.

## First-class GraphQL enqueue

```sh
gh api graphql -f query='mutation($id:ID!,$oid:GitObjectID!){enqueuePullRequest(input:{pullRequestId:$id,expectedHeadOid:$oid}){mergeQueueEntry{position state}}}' -f id=PR_NODE -f oid=FULL_40_HEX_HEAD
```

Replace both placeholders with the actual literal values. The exact single enqueue operation is supported with bound variables or literal node/head strings. It cannot perform a direct REST merge or another GraphQL mutation.

The hook performs fixed read-only `node(id:)` and branch-rules lookups within the same three-second budget. It reads the node's pull request number, `baseRefName`, `headRefOid` and `repository.nameWithOwner`, then confirms the destination requires a merge queue.
- The returned node must be the requested node.
- Its head must equal the pinned head.
- Its base must be an exempt base with a current merge-queue rule.

For a pull request from a fork, the policy check and audit use the base repository and destination branch, where the merge lands; the fork name and head branch confer no eligibility. A fork targeting the base repository's `main` is eligible only when that base repository's `main` has a required merge-queue rule. A fork branch named `develop` targeting a non-queue `main` is not eligible. The lookup reads `PullRequest.repository` and `baseRefName`. That this field names the base repository is taken from GitHub's published schema; it has not been observed in a live `node()` query against a fork.

A failed lookup, a malformed answer or any mismatch denies the request. The branch-rules lookup is bound to the PR's server-reported base repository and exact base branch. Do not substitute a generic merge endpoint when this operation is unavailable.

The command must remain standalone. Admin, unpinned merge, auto-merge, REST merge, dequeue, extra mutation/response syntax, wrappers, shell expansions, redirections, backslash escapes and chained writes cannot use this exemption. Backslashes are rejected because the shell and the hook's lexer disagree about them inside double quotes, and GraphQL decodes `\uXXXX`; the validated text must be the delivered text. Normal local changes retain their own scope and evidence checks.

## Queue exemption versus ordinary merge scope

Pure `--classify` inspection recognizes grammar and carries no permission. Local publication guards use `--queue-required COMMAND CWD`: both forms perform fresh bounded lookups before skipping unrelated local HEAD/test checks. Only UMG writes the own-session admission audit.

A CLI proof that confirms a non-exempt base or no required queue returns to the normal task/scope path. The local publication checks then apply unless the readiness proof above succeeds. For a non-queue merge that GitHub does not show as ready, and for the `cd <worktree>` form, the local checkout's `HEAD` must equal the command's full PR head pin, so publication evidence is evaluated against the code being merged. This applies to `develop`, `main`, and production aliases such as `master`, `prod`, `production`, `trunk`, `stable`, and `release`. A failed or unavailable queue read grants no exemption; the pinned local head and ordinary checks still apply. Supported ordinary CLI options receive no queue exemption and keep those checks. These include:
- auto-merge;
- squash or rebase;
- branch deletion;
- body options;
- an equals-style full head pin.

Literal option data is not treated as a bypass flag. Composed ordinary operations need one task covering all their targets; recognizing a queue prefix grants nothing to a companion action.

An administrator may use an override for a single PR only from the target repository's task-scoped checkout, as a standalone direct CLI command with an explicit merge strategy and full `--match-head-commit` pin. Do not supply `--repo`/`-R`; the working checkout and its own Task establish the target. The hook also compares GitHub CLI's resolved repository with the checkout's `origin`, and refuses ambient `GH_REPO` or non-GitHub `GH_HOST` overrides. This path receives no hook queue exemption, but `--admin` asks GitHub to bypass its configured queue or branch-protection requirements; GitHub verifies the authenticated actor's administrator status. The command still passes ordinary per-task authorization and the local pinned-head, review-evidence and publication checks. Use it when GitHub's protection route itself blocks delivery after the task's acceptance evidence is satisfied; unresolved task findings or failed checks still need repair unless standing operator authorization or the task grant covers that override. Unpinned, repository-overridden, wrapped, chained, or malformed admin commands remain denied. REST merge remains prohibited. This keeps the standing admin override available for solo projects without turning it into a general-purpose task or queue grant.

Each queue proof and each readiness proof has one three-second read budget. Guards prove it afresh rather than trusting an environment flag, task-written decision cache or a role claim. Multiple guards can therefore perform repeated reads; the workspace router's whole-event budget still applies.
- A changed head or a repository mismatch denies the request.
- A CLI proof that cannot be read gives no exemption, but the canonical pinned merge keeps its ordinary task path. A read cannot be done when it fails, times out, is oversized or undecodable, or when an ambient `GH_HOST` override is present.
- A GraphQL lookup that cannot be read denies the request.

Current branch-rule proof and later command execution are not an atomic transaction.

## Audit and actual result

Before admission, the resolver appends an own-session `data/merge-queue-decisions.jsonl` entry. The entry records:
- the repository, pull request number and destination base resolved by the proof;
- the node, for GraphQL;
- the expected head;
- the session.

An entry records permission to attempt the constrained operation; it is not enqueue or merge success. Audit failures are visible denials. Raw credentials and command bodies are not logged.

After invoking the approved queue operation, verify the actual queue entry, required merge-group workflow and final PR state before reporting a merge. The grant authorizes the assigned agent to carry this exact reviewed PR through the queue; it does not authorize unrelated production changes or create a parallel merger.

On the inspected shared ElectInfo instance, the legacy global hook tree is frozen to preserve a separate consumer workspace. That installation hold does not prohibit another workspace from performing queue operations within its existing merge authority. Its old global guard can still refuse the `gh pr merge` spelling. After qualifying the installed Core policy, the designated merger can use and verify the first-class pinned GraphQL enqueue above under the same grant and required checks; routine execution needs no fresh operator approval. Preserve the frozen shared files, unrelated operator settings and actual action-specific holds. This does not authorize arbitrary GraphQL, a direct REST merge, parallel mergers or an unverified CLI upgrade.
