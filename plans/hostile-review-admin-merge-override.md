# Independent review: task-scoped administrator merge override

Reviewer: `/root/admin_override_review`, independent agent review of `fix/admin-merge-override`.

## Findings and resolution

- **P1, target binding:** the first candidate did not prove that GitHub CLI's ambient/default repository matched the Task checkout. Fixed by rejecting `GH_REPO` and non-GitHub `GH_HOST`, deriving the repository from `git remote get-url origin`, and requiring `gh repo view` from the same checkout to resolve to that repository. Repository mismatch and unavailable resolution fail closed.
- **P1, local self-review path:** the self-review hook treated every admin merge as invalid, so an otherwise eligible command would remain blocked. Fixed by recognizing only the exact pinned standalone admin shape in the classifier and checking its head against the local reviewed HEAD. The route receives no merge-queue exemption.

The reviewer rechecked both fixes and reported no remaining implementation blocker. Focused tests cover Task-scope enforcement, target mismatches and overrides, queue-exemption denial, and local-head/review evidence. The independent reviewer inspected authorization behavior; final full-suite evidence is recorded in the self-review artifact.
