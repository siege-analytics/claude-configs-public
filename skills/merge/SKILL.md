---
name: merge
description: Merge a reviewed branch or pull request using the target project's approved topology, method and readiness conditions. Use for integration, release or hotfix merges; project policy supplies the applicable route and authority.
allowed-tools: Bash
---

# Merge a reviewed change

Use this shared procedure with the target project's selected policy. A project extension may supply release roles, billing exceptions or additional readiness; it does not grant authority or weaken the safety kernel.

## Establish the operation

Identify the target repository, source and destination branches, current commits, pull request and your assigned role. Inspect the target's approved policy and existing instructions. Use [`develop-guard`](../develop-guard/SKILL.md) for the normal develop integration route and safe bootstrap when it is missing. Repository defaults or observed main-only history do not select a different normal-development base. Separately authorized release/backport operations retain their exact approved source and destination.

An integration branch identifies a feature target, not a release or hotfix route. For those operations, require the matching project procedure and its authority. For the Siege scaffold, K5 and [`develop-guard`](../develop-guard/SKILL.md) own feature/fix -> develop -> main and exact-main deployment; [`writing-releases`](../_writing-releases-rules.md) owns applicable release artifact/version mechanics. A generic example, available branch or selected procedure cannot override that boundary.

## Establish readiness

Apply [`standing-approval`](../_standing-approval-rules.md) to the existing authorization and its conditions. Use [`self-review`](../self-review/SKILL.md) and the project's selected review procedure for required artifacts, reviews and evidence. Inspect the exact source-bound results before treating evidence as missing.

Complete missing preparation within your role and obtain required independent review. Keep the dependent merge stopped until its actual prerequisites pass; continue independent authorized work. An instruction to merge is not a waiver of review, protected checks, role limits or an explicit owner hold. Ask only for a missing material decision or authority.

Verify immediately before the merge:

- Remote source and target match the reviewed scope; no unexpected commits or local work would be overwritten.
- Required reviews, checks and project-specific release conditions cover the current snapshot.
- Your role and existing grant cover this operation, including its destination and method.
- No applicable owner hold, ownership conflict or unresolved material choice blocks it.

After the installed promotion route has been verified, the agent owns the
production promotion PR from the pinned `develop` tip directly to `main`.
Do not make a same-commit `promote/*` branch just to satisfy a local gate. Once
the exact head has required independent review and checks, use the pinned merge
queue when the destination requires one. A standing steward/hub role grant or
task-specific operator grant covers routine queue admission; do not ask the
operator to open or enqueue the PR again. Without a queue, use the ordinary
task-scoped merge path and complete its full publication checks. If configured
protection blocks delivery after the reviewed head and acceptance evidence are
verified, a repository administrator with authority may use the pinned
`--admin` route in `docs/pinned-merge-queue.md`. That route keeps the ordinary
task grant and local review checks; it does not waive an owner hold or unmet
acceptance criteria. REST merge and unpinned targets remain prohibited.

Before opening a Siege scaffold `develop`-to-`main` promotion PR, fetch the
current canonical refs and pin the exact `develop` head. Verify that the exact
`origin/main` commit is an ancestor of that head, for example with
`git merge-base --is-ancestor origin/main <develop-sha>`. If it is not, first
bring current `main` ancestry into `develop` through a reviewed main-to-develop
sync PR; use a merge-only sync when the trees are identical, otherwise reconcile
the source changes under the normal review and checks. Re-pin the resulting
`develop` head and run its required checks before opening the promotion PR.
Content-equivalent promotion coverage does not replace this literal ancestry
preflight or the exact candidate range required by protected policy checks.

For promotion into `main`, verify the live server-side branch protection or
ruleset for that exact repository. It must require at least one authorized
independent approval (or an equivalent approved release restriction) and the
required checks. A merge-queue rule only orders eligible changes; queue
eligibility alone does not satisfy this release condition. This server-side
condition does not restore a human-only handoff: an authorized steward or hub
may complete the promotion once the required review, checks and restriction
are satisfied. If the server-side condition is missing or cannot be verified,
hold only the main promotion, route the policy repair to an authorized repo
administrator, and continue independent work.

For the Siege scaffold, promote through the normal `develop` to `main` PR.
Verify the strict up-to-date topology, build and secret checks and server-enforced
resolution of review conversations. For high-risk changes, verify independent
review of the exact candidate. An authorized reviewing App can satisfy the
review requirement when GitHub records its approval on that revision. Additional
input from a particular collaborator is optional unless the operator reserves it.

## Perform the approved merge

Use the project's normal pull request, merge queue or approved Git procedure and configured merge method. Bind the operation to the reviewed head where the host supports it. Do not substitute local protected-branch pushes or invent an exception; use a documented override route only when the operator has authority.

Resolve routine conflicts within an implementation-authorized role by inspecting both intended changes and validating the result. Changed source receives the review and checks it requires. Escalate incompatible requirements or an unresolved product/authority choice; hold that merge. Review-only work does not authorize edits.

If execution fails, inspect current durable state before retrying: the merge may have succeeded despite a transport error. Preserve evidence and report the specific failed predicate rather than assuming success or reopening settled authorization.

## Verify and hand off

Observe the actual merge result and resulting commit/tree. Verify any required post-merge checks, release publication or deployment separately; a merged PR alone is not proof of delivery.

When the assigned outcome includes production delivery, the accountable owner follows [`production-acceptance`](../production-acceptance/SKILL.md) through the remaining eligible release steps and target behavior verification. A merge-only assignment returns its evidence and next action to the delivery owner.

Update the work item and give the next responsible actor the resulting commit, scope, verification and remaining dependencies. Follow the project's ticket and session-status policy. If the source contains an authorized hotfix or release-only change, perform any project-required synchronization through its reviewed path.

Clean up only fully merged branches within your authority that are unused and not retained. Keep active worker branches, main/integration branches and audit-retained branches. Cleanup is not a condition of declaring a verified merge complete. [`compound`](../compound/SKILL.md) is advisory.
