# Review record: changed Python tests that cannot fail (Tier C)

## Assumptions
Goal source: step 1 of [the plan](https://github.com/siege-analytics/claude-configs-public/issues/1939#issuecomment-8283275436).
On `develop`, `_writing-tests-rules.md` called two test smells "block", but no script checked them. The push hook read only the commit message, and CI ran the scanner only on its own two files. Adding a check to `scan_ast.py` alone would therefore not have stopped anything, so this change also wires it into the push hook and CI.

## Test plan
Run on the final diff, on macOS:
- `test_writing_tests_1.sh`: 72 passed, on Python 3.9 and 3.11. Turning off a check makes it fail: 20 cases for no assertion, 15 for always true, 7 for patched subject.
- `detect_ai_fingerprints.test.sh`: 13 passed. An earlier version of the hook test failed its two block cases when the new step was removed.
- 36 suites, including scanner source, scanner execution, review risk, package generation and local validation: passed. All catalog and build checks: passed.

False alarms, read by hand:

| Check | This repository | siege_utilities (10,324 tests) | pandas and numpy (29,919 tests) |
|---|---|---|---|
| No assertion | 1 | 25 | 460, 30 read |
| Always true | 0 | 0 | 5 |
| Patched subject | 0 | 1 | 0 |

- No assertion: 56 read. One has a check the scanner misses, because the helper is production code (2%). The other 55 have none.
- Of the 26 in this repository and siege_utilities, about 23 are deliberate "must not raise" tests. They need a one-line reason if someone edits them.
- Always true: 5 of 5 correct. The first version also flagged tests of a class's own `==`, so it was narrowed.
- Patched subject: 1 of 1 correct. That is too few to give a rate.

The affected suites were run again through `hooks/lib/test-evidence.py record` before publication. A wider search also ran `hooks/_test/test_receipt_reads.py`, which no CI step names. It fails with the same 11 failures on this branch and on unmodified `develop` (46bd1852), so this change did not cause them. They are not fixed here.

Not run locally: Linux, the CI workflow itself and the full hook partitions. CI covers them on the PR.

### Generated fixture dry run
`catalog/data-scope-fixtures.json` contains SQL text, so the push hook treats it as transformation code. No SQL or job changed. `bin/data-scope.py --write` regenerated it, and a field-by-field comparison with `develop` shows six changed values, all sizes of one fixture:

| Layout | Characters | Estimated tokens |
|---|---|---|
| source | 155419 to 155553 | 38857 to 38891 |
| claude-code | 157971 to 158130 | 39497 to 39537 |
| craft-agent | 157971 to 158130 | 39497 to 39537 |

`bin/data-scope.py --check` output: `data scope: 34 dispositions, 78 source/Claude/Craft fixtures current`.

## Findings
P1: pushing from a subdirectory skipped the new scan; Resolution: fixed

Also found by the independent review and fixed: moving a file reported its old tests; fixtures, teardown and skipped classes were ignored; a patch that still runs the real function was reported; some Git settings hid changes.

## Accepted limits
- An incomplete scan on push prints a note and lets the push through. CI fails on it.
- A tag push or branch deletion from a branch with a hollow test is blocked too.
- Helpers are matched by name, so an unrelated function with the same name can hide a hollow test.
- A patched-subject false alarm remains when a parametrized value is a real object whose code runs.

## Independent review
The reviewer was a separate agent session from the same model provider. Versions are the sha256 of `scan_ast.py`, `scan.sh`, `scan_snapshot.py` and the push hook, concatenated.
- First version: changes needed, 1 blocker and 6 points to fix
- `6518df72`: no blockers, 3 points to fix
- `69882b2f`: no blockers, 1 point to fix
- `738ae277`: approved, with the last limit above as a minor point

This is not the review required for promotion to `main`.
