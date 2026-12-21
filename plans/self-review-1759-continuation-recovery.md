# Self-review: recovery and parent-outcome continuation

## Intent

Use the repeated stoppages as evidence to make the active Codex kernel and shared autonomy rule more operational, and add regression scenarios for the two failures observed on 2026-12-17. This continues issue #1759.

## Diagnosis

The current rules already said to continue across turns, scope failures, and keep subtasks subordinate to the parent outcome. The failure was executional: I stopped at an early trusted-branch failure without inspecting the repository's backport procedure or earlier promotion history; after a local UI bridge failure I treated the missing session-control route as a stronger limit than the independent remote/repository work; and I accepted a worker's bounded 'first overlap found' result without comparing it to the parent #3048 acceptance criteria. No evidence supports an emotional motive. The recurring gap is failure to reconcile active outcomes and acceptance at the turn boundary, plus no explicit recovery pass before declaring a route blocked.

## Changes

- Tightened `skills/KERNEL.md` K1 to require outcome/acceptance reconciliation and a procedure/precedent check after route failure.
- Added detailed autonomy rules for recovering before declaring a route blocked and continuing after subtask completion while parent acceptance remains open.
- Added model-behavior cases for a protected promotion gate with a documented but task-authorized backport route, and a bounded FEC comparison that does not prove parser fidelity or historical bulk parity.
- Refreshed generated catalogs and the enforcement verifier's canonical-kernel digest.
- Updated the active Codex runtime's `~/.codex/AGENTS.md` with the compact K1 recovery check. That local configuration change is outside this repository PR.

## Fix exercise

During this task I inspected the exact #1751 topology failure, reviewed `develop-guard` and commit/PR history, found the task-authorized backport route and confirmed the exact-source task record was absent. I left the protected merge blocked, recorded the bootstrap cause on issue #1639, and continued remote EI work. I also compared PTH's Nov. 19/20 reports with #3048's daily-parse and 2026 bulk acceptance and asked TC to sequence the next concrete proof. This demonstrates the intended behavior for the new cases; it is not evidence that all deployed agents will comply.

## Verification

- `uv run --with PyYAML==6.0.3 python bin/build.py --layout both`: passed; unrelated existing skill-quality warnings were emitted.
- `python3 bin/skill-inventory.py --check`: passed.
- `python3 bin/progressive-loading-metrics.py --check`: passed (max inline injection 7,318 chars).
- `python3 bin/generated-source-authority.py --check`: passed (200 sources, 812 artifact snapshots, 2,960 mappings).
- `python3 bin/kernel-budget.py --check`: passed (kernel 5,654 chars / 1,414 estimated tokens).
- `python3 -B bin/_test/kernel_budget_test.py`: passed after updating the verifier pin.
- `git diff --check`: passed.

Independent hostile review found no blockers (see `plans/hostile-review-1759-recovery.md`). Hosted CI remains required before merge. This is a behavioral rule/evaluation change, not a mechanical hook that can guarantee a model will follow it. Deployment still requires the approved develop-to-main route.
