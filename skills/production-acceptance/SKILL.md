---
name: production-acceptance
description: Carry a change into production and see that it works there. Use for deployment, rollout and checking a delivered result.
allowed-tools: Read Grep Glob Bash
---

# Production acceptance

Ordinary change: deploy by the project's route, then look at it. The steps below are for changes where a mistake is costly.

1. **Know the target.** Which environment, and which version it runs now, from the running system rather than a branch name.
2. **Know the way back** before changing data, money switches or access. Changing live data or public money figures goes through the project's own route ([refusal:production-write]).
3. **Deploy** by the project's procedure.
4. **See the new version running:** the image, build or setting in the actual environment.
5. **See the thing people asked for,** through the page, query or job they use. A green deployment only proves that it deployed. For data, check the requested population and current outputs ([`evidence`](../_evidence-rules.md)).
6. **See that it lasts** if a schedule, a restart or automatic reconciliation could undo it: check the lasting source and one later run.

If part of it does not work, say which part, and go on fixing it. Work that was only to design, build or try in staging is finished there.
