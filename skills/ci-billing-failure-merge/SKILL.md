---
name: ci-billing-failure-merge
description: "Find out whether GitHub Actions jobs failed because of billing rather than the code. Never a reason to merge past required checks."
---

# CI jobs that fail for billing reasons

Jobs that fail within seconds without running a step may have hit an account limit. Check:

```bash
bash scripts/ci/verify-billing-block.sh OWNER REPO PR_NUMBER
```

It compares every required check with its annotations and run time. It always exits nonzero, because its result is information, not permission.

A billing failure is not a passing test. The merge waits for the required checks ([refusal:merge-unproven]): do not use `--admin`, change branch protection or mark a check as passed. Tell the owner that the account needs attention, and go on with other work. When billing works again, rerun the jobs.
