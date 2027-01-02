# A stray cache cannot lock every session (#1943)

## Assumptions

Goal source: the lockout on 2 January 2027. Installed hooks were started by hand for a trial. Python wrote a cache and a hook wrote its block log into the installed package. The package check then refused every tool call until the operator removed the files.

- Hooks and their helpers no longer write a cache or a log beside themselves, also when started by hand. Logs go to the session workspace, or to `~/.local/state/siege/hooks`.
- A stray cache in `__pycache__` no longer refuses anything. This is safe only because no cache in the package is read any more: the launcher, the hooks and the helpers turn that off. An enrollment made by an older installer keeps the strict check.
- Any other added, missing or changed file still refuses. The message names the files and says how to recover. The enrollment record now holds the file list for this; the hash still decides.

## Test plan

`bin/_test/project_settings_bootstrap_test.py` has two new tests. Both failed on the old code and pass now.

- Every hook and helper runs from a copy with a bare environment and leaves no file there.
- Harmful caches planted in the test package are ignored and never run. An added, changed, missing or linked file is refused and named. Removing the protection in the launcher or in `task-mutation-guard.sh` makes this test fail.

## Findings

No critical findings.

- `workaround-tally.sh` also wrote into the package. It is not registered in the installed profile. It now uses the same state folder.
- A log or any other non-cache file left in the package still refuses, as before.
- The fix works only after this version is installed.

## Independent review

The record is `plans/hostile-review-1943-lockout.md`. A reviewer who did not write the change read it at `da5ae0e9cacdf041d5d0e2251633edf513f57b0c`. The verdict was FAIL: `bin/new-task-gate.py`, which agents start themselves, could still run a stray cache.

The next commit answers the findings:

- All shipped Python files that load another one now turn caches off first. The test checks every shipped file for this and starts `new-task-gate.py` with harmful caches in place.
- `enrolled-workspace.py` had the same gap and the same fix.
- The message for a linked or special file now names it and says how to recover.

Not changed: a folder that can be entered but not listed is skipped by the check (older than this work), a `.DS_Store` file still refuses, and old logs are not moved.

The same reviewer then checked `8303f505a67825367057425cc95662d5a5f8120e`: PASS, with four minor findings open.
