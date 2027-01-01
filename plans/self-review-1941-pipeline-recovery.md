---
ticket_refs:
  - siege-analytics/claude-configs-public#1941: comment pending, posted with the PR
---
# Review record: recovery and bad-input evidence for pipeline changes (Tier C)

## Assumptions
Goal source: [#1941](https://github.com/siege-analytics/claude-configs-public/issues/1941). A pipeline can finish twice and still lose or duplicate records when a worker stops halfway. The pipeline standard asked for safe reruns but did not say how to show it. It also did not load for common repair requests, such as "Fix the FEC parser so unparsed lines are recorded".

The new requirements are review guidance. No hook or CI job enforces them, and the text says so.

## Test plan
Run on macOS:
- `bin/_test/resolve_load_set_test.py` passes. It covers seven requests that must load the standard and eight that must not, such as a newsletter publication step, a CLI argument parser and a status question.
- Every `hooks/_test/*.test.sh` file passed on the version before the review changes, across one serial and one parallel run. `verify_enforcement.test.sh` first failed in the parallel copy because that copy had no build. It passed after the build.
- The review changes touched the skill text, the route and its test. `bin/validate-local.py --mode refresh` and `--mode check` pass on the final files.
- `catalog/data-scope-fixtures.json` is generated and holds SQL text, so it was compared field by field with `261d39d9`. It has 2,645 fields in both versions. 27 changed, all of them size counts (characters, estimated tokens, totals) for the longer skill. No SQL text changed, and no query or job was run.

Not run locally: Linux and the CI workflow itself. CI covers them on the PR.

## Findings
P2: "publication step" alone loaded the standard for a newsletter and a package release; Resolution: fixed, it now needs data context next to it

P2: the scenarios assumed every job has other partitions, source versions and a valid empty source; Resolution: fixed, each depends on the source and consumer contract

## Accepted limits
- "Fix the parser to stop dropping lines" does not load the standard. "Parser" alone is too broad.
- Nothing checks that an author ran the recovery tests. Enforcement needs a named CI job that has caught a deliberate failure.

## Independent review
The reviewer was Codex, a different model provider from the author. Versions are the sha256 of `skills/pipeline-jobs/SKILL.md`.
- `e1bb84ba`: changes needed, the two findings above
- `9a21424a`: pass, with the routing test run in the reviewer's own copy

This is not the review required for promotion to `main`.
