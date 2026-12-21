# Unbound Craft Bash classifier review (#1491)

## Assumptions

The report in #1491 and the proposed contributor fix #1772 describe missing sibling imports in the isolated router's unbound fallback. The contributor regression reproduced the reported ModuleNotFoundError on current develop. Current exact main and develop have identical source trees. The route must permit enrolled read-only commands and existing-artifact metadata edits without borrowing session authority. Session-bound mutations retain all existing policy.

The initial proposed directory-wide import path exposed unregistered helpers. The revised route executes only the two already-pinned classifiers from verified bytes, temporarily supplies the expected task_actions module identity, blocks unregistered mutation helpers, and restores previous module state. An unexpected missing dependency still fails closed. The existing task_actions dynamic file loaders are outside this repair; this is not an assertion of transitive enrollment for every helper.

## Test plan

- Red-first contributor regression on current develop reproduced `ModuleNotFoundError: No module named 'task_actions'`.
- Revised focused regressions passed for GraphQL reads, Git add/push and new-comment refusal, existing metadata edits, compound mutation refusal, tampered and ambient helper exclusion, module-state restoration and unexpected missing-module propagation.
- `python3 bin/_test/craft_hook_router_test.py`: 60 passed.
- `python3 bin/_test/registered_receipt_provider_test.py`: 10 passed.
- Python compilation, staged whitespace check, full package build and generated-source authority check passed.

## Findings

P1: The initial directory-wide import path could execute post-registration altered helper bytes; Resolution: fixed

Independent review demonstrated the issue by replacing a disposable fixture's git_command.py after registration. Its exception marker executed with the contributor patch. The revised patch refused the same fixture's Git mutation with status 2, permitted the existing metadata edit, and passed three focused regression cases. The later test addition covers unexpected ModuleNotFoundError propagation and does not change production code.

## Independent review and complete scanner disposition

Exact protected base main e0ea4cc76228342219ff80c68201d648ca9d4b70 and develop 26148f67a1d34ad37161d2bb849586b56fe83443 share tree a98702472f2de44495e07fd36874e2b4ee018903. Selected staged source tree 30f3d3e78226d66bf4f21a30cd5c735176918568 before adding this evidence note. Source blobs base/candidate: router 1381bba91388cb1fa70efd94d0e048d59dff5325 / 5186d858e68dc4be358866bec68abe1c270b7c64; tests 0b9611c367f2f7445497f9d374bab3642e703c9e / aeefd491d4cee8fafe0be2155d2518431cf9b76d.

Scanner SHA-256 scan.sh a69df093ed7a84a0a0864250927857d8294df21cffc6e50c9d8a1de663616fb8, scan_ast.py 27e0960e2ee767ff8573d4c02ed0d72e7f92fc37382a63b325fbe11971ae7b44, scan_snapshot.py 7003c6ca9c30cd394b7dfe1121a9b6707dedc6dd512f9ea4a96bdb1a25a8740f, test map bf559b60306899d3be1b10de3a172f094e3db40fe0c602fff7ebbfa5360b468b. No scanner config override. Both complete scans produced exit 1. Independent reviewer inspected every site and classified the unchanged findings by caller behavior, with no suppression.

| Candidate/base line | Rule and behavior | Disposition, evidence and falsification |
| --- | --- | --- |
| 166/166 | writing-code-7, relative path membership | False positive. ValueError means a hook path is outside the workspace; continue preserves operator ownership. Falsified if an outside path is retired as managed. |
| 435/435 | writing-code-7, process-group cleanup | False positive. ProcessLookupError is an expected already-exited child race; the process wait still executes. Falsified if cleanup skips reaping or overwrites the original error. |
| 662/627 | writing-code-7, local audit | Inherited observability debt. Audit failure cannot change a completed verdict; the same shared audit path serves existing reads and metadata edits. Missing diagnostic evidence is tracked in #1808; force a write failure and verify unchanged verdict and bounded telemetry. |
| 287/287 | writing-tests-5, metadata TypeError | Inherited precise test gap. The helper translates TypeError to RoutingError; direct unsupported-value input is required to falsify that claim. Tracked in #1808. |
| 732/704 and 726/698 | writing-tests-5, outer and inner Exception | False positives. Existing tests force enrollment OSError and matching-hook KeyError, both fail closed with the expected diagnostic/installer-advice behavior. Falsified by a successful or malformed reply for those errors. |
| 426/426 | writing-tests-5, process TimeoutExpired | Inherited precise branch test gap. Existing slow-hook tests may expire while selector is open; force closed child pipes while the child is alive and verify diagnostic. Tracked in #1808. |
| 687/659 | writing-tests-5, HookTimeout | False positive. Existing hook timeout and event-budget cutoff tests exercise catch/re-raise and named timeout response. Falsified by loss of hook name or wrong diagnostic. |
| 435/435 | writing-tests-5, ProcessLookupError | Inherited precise race coverage gap. Force an already-exited process-group kill race and verify original error and reaping. Tracked in #1808. |
| 410/410 | writing-tests-5, BrokenPipeError | Inherited precise branch test gap. Existing large-input cases do not deterministically close stdin early. Force this case and verify exact child status and bounded output. Tracked in #1808. |

Scanner status is complete, non-clean, with reviewed individual dispositions; protected validation and test evidence remain required. No finding introduced by this repair remains.

### Retained raw staged scanner output

```text
hooks/lib/craft-settings-router.py:662:writing-code-7-silent-swallow(Pass): except (OSError, ValueError): <Pass>
hooks/lib/craft-settings-router.py:435:writing-code-7-silent-swallow(Pass): except ProcessLookupError: <Pass>
hooks/lib/craft-settings-router.py:166:writing-code-7-silent-swallow(Continue): except ValueError: <Continue>
hooks/lib/craft-settings-router.py:287:writing-tests-5: except TypeError: no matching pytest.raises(TypeError) in craft_hook_router_test.py
hooks/lib/craft-settings-router.py:732:writing-tests-5: except Exception: no matching pytest.raises(Exception) in craft_hook_router_test.py
hooks/lib/craft-settings-router.py:426:writing-tests-5: except TimeoutExpired: no matching pytest.raises(TimeoutExpired) in craft_hook_router_test.py
hooks/lib/craft-settings-router.py:687:writing-tests-5: except HookTimeout: no matching pytest.raises(HookTimeout) in craft_hook_router_test.py
hooks/lib/craft-settings-router.py:726:writing-tests-5: except Exception: no matching pytest.raises(Exception) in craft_hook_router_test.py
hooks/lib/craft-settings-router.py:435:writing-tests-5: except ProcessLookupError: no matching pytest.raises(ProcessLookupError) in craft_hook_router_test.py
hooks/lib/craft-settings-router.py:410:writing-tests-5: except BrokenPipeError: no matching pytest.raises(BrokenPipeError) in craft_hook_router_test.py

scanned: writing-prose:1-4 (stylistic; broader Unicode class), writing-code:2 (history references in code comments), writing-code:4 (Django ORM kwarg validation, same-file models; AST), writing-code:7 (silent error swallowing; AST), writing-code:8 (optional-import callsite guards; AST), writing-code:9 (silently-dropped parameters; AST scoped visitor), writing-code:15 (unbounded blocking I/O; AST, incl. Popen chains, Session/Client instance methods, invalid literal timeouts), writing-tests:3 (skip messages must be actionable), writing-tests:5 (untested named exception handlers, cross-file; AST), writing-claims:2 (countable claims need Verified-by trailer), rule citations in messages require Rule-executed evidence (#282), writing-releases:3 (deprecation messages need version+removal-keyword anchors; AST). Not mechanized (judgment-bound): writing-code:1/3/5/6, writing-tests:1/2/4, writing-claims:1/3, writing-releases:1/2.
violations: 10
```

### Retained raw baseline AST output

```text
hooks/lib/craft-settings-router.py:627:writing-code-7-silent-swallow(Pass): except (OSError, ValueError): <Pass>
hooks/lib/craft-settings-router.py:435:writing-code-7-silent-swallow(Pass): except ProcessLookupError: <Pass>
hooks/lib/craft-settings-router.py:166:writing-code-7-silent-swallow(Continue): except ValueError: <Continue>
hooks/lib/craft-settings-router.py:287:writing-tests-5: except TypeError: no matching pytest.raises(TypeError) in craft_hook_router_test.py
hooks/lib/craft-settings-router.py:704:writing-tests-5: except Exception: no matching pytest.raises(Exception) in craft_hook_router_test.py
hooks/lib/craft-settings-router.py:426:writing-tests-5: except TimeoutExpired: no matching pytest.raises(TimeoutExpired) in craft_hook_router_test.py
hooks/lib/craft-settings-router.py:659:writing-tests-5: except HookTimeout: no matching pytest.raises(HookTimeout) in craft_hook_router_test.py
hooks/lib/craft-settings-router.py:698:writing-tests-5: except Exception: no matching pytest.raises(Exception) in craft_hook_router_test.py
hooks/lib/craft-settings-router.py:435:writing-tests-5: except ProcessLookupError: no matching pytest.raises(ProcessLookupError) in craft_hook_router_test.py
hooks/lib/craft-settings-router.py:410:writing-tests-5: except BrokenPipeError: no matching pytest.raises(BrokenPipeError) in craft_hook_router_test.py
```
