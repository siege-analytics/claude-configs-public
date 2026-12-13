# Self-review: preserved session evidence in the workspace verifier

## Assumptions

Goal source: the operator's request to install and verify the current rules in
local and ElectInfo CraftAgents workspaces.

The Craft workspace verifier already excludes `sessions/<session>/data` because
those directories preserve completed session evidence. The ElectInfo workspace
uses the analogous archived layout `preserved-sessions/<YYYYMMDD>/<session>/data`.
The installer deployed its exact-main artifact, but its post-install enforcement
probe treated archived project instructions as active workspace instructions
and failed. These archive files must remain available as evidence; active project
instruction files must remain subject to the existing check.

## Test plan

- `bash -n bin/verify-enforcement.sh` — passed.
- `python3 bin/build.py --layout both` — passed; generated the test fixture build.
- `python3 bin/_test/progressive_mount_test.py` — passed, including newline-path
  and reverse-symlink regressions.
- `git diff --check` — passed.

The regression covers archived instructions under the exact dated layout, aliases
to archived evidence, malformed dates, lookalike roots, newline-containing path
segments (including a trailing newline in the resolved directory name), reverse
aliases into active project storage, and noncanonical active project
instructions. It verifies that only real archive storage is exempt.
The live Craft callback canary remains a separate runtime check after the final
main revision is deployed.

## Findings

The first independent review found that the canonical symlink walk treated any
directory under `preserved-sessions` as a date. The walk now requires the same
eight-digit date segment as the file-path exclusion. A follow-up review requested
a malformed-date alias regression; that test is included. CodeRabbit later found
two edge cases: newline-containing segments could be truncated by `read`, and a
symlink from archive storage back to scanned project storage could falsely mark
that project as excluded. Both findings have focused regressions which pass.
Evidence-path parsing rejects newlines before splitting. Alias resolution uses a
sentinel around command substitution so trailing newlines in a resolved path are
not stripped; alias detection excludes only non-symlink archive/session/data
directories. No unresolved finding remains in the reviewed implementation.

## Independent review

A separate reviewer inspected the implementation and tests twice. The reviewer
confirmed the exact-path exclusion, retained active-project rejection, and
symlink protections; the two identified issues were corrected and rechecked.
