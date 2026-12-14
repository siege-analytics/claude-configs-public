## Assumptions

Goal source: operator instruction to finish the Craft Agents repair and prevent another Portainer Git redeploy from clearing saved state. This follow-up addresses the two valid findings on PR #1711.

Inspected Portainer's `stack_update_git_redeploy.go` at the installed 2.39.1 tag and patched 2.39.9 tag. The handler assigns `Env` unconditionally, `Prune` for Swarm stacks, and `StackName` for Kubernetes stacks. It retains an existing repository password when authentication is enabled and the request password is empty. `AutoUpdate` is not a field in this payload. The 2.39.1 endpoint also permits mismatched endpoint IDs; the 2.39.9 handler resolves/validates the stored endpoint instead.

## Test plan

- `git diff --check`: pass.
- `python3 bin/build.py --check`: pass.
- Full package build: pass; generated flat `skills/ops/SKILL.md` matches source.
- Regenerated and checked `catalog/skills-inventory.*`, `catalog/generated-source-authority.json`, and `catalog/kernel-budget.json`.
- Hosted CI remains required on the exact develop and main promotion heads before merge.

## Findings

The first ops guidance omitted two type-specific payload values and incorrectly described `AutoUpdate` as a redeploy payload field. The updated guidance records `AutoUpdate` for post-deploy verification, preserves `Prune` and `StackName` when applicable, keeps repository passwords out of logs, and warns against cross-endpoint reassociation on Portainer 2.39.1. No Portainer API request or runtime configuration was changed by this documentation revision.
