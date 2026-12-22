# Pinned Task worktree scanner dispositions

Base `8a305fdfbbfe9a0f31ab81181e4deeea69bb2b2c`, with the same four selected source paths and matching related-test source tree. Native candidate fingerprint scan exits 1 with 92 findings. The separate base and candidate AST scans match all 87 inherited findings by normalized file, rule and excerpt; five candidate findings remain. No scanner rule or finding was suppressed.

| Source | Inherited rule | Count | Disposition |
| --- | --- | ---: | --- |
| github-merge-queue.py | writing-code-7 | 2 | Existing exception paths, unchanged; follow-up #1832. |
| github-merge-queue.py | writing-tests-5 | 11 | Existing unrecognized named-exception tests, unchanged; follow-up #1832. |
| resolve-think-gate.py | writing-code-7 | 17 | Existing handlers outside the changed merge-worktree predicate; audit correction and diagnostic adequacy in #1837. |
| resolve-think-gate.py | writing-tests-5 | 57 | Existing named-exception matching findings outside the changed predicate; failure-path audit in #1837. |

The five additional writing-tests-5 warnings concern OSError, TypeError, KeyError, ImportError and SyntaxError in the same newly added handler. The actual `Queue.test_literal_pinned_merge_uses_exact_bound_task_worktree` fixture injects each of these class failures and separately ValueError and subprocess.SubprocessError into the installed parser. It executes the real Task guard and checks exit 2 with the explicit worktree-proof denial. The scanner looks for pytest.raises patterns while this test uses unittest and checks the actual fail-closed hook outcome. These five warnings remain visible and are dispositioned as the scanner's test-matcher limitation, with the negative behavior directly covered.

Bandit reports 33 findings on both selected base and candidate Python implementations, with no new normalized issue. The revised predicate reuses the existing timeout-bounded, argument-vector Git toplevel helper and repository-owned origin reader with a sanitized Git environment. Hosted GitGuardian must pass before promotion. Independent review identified and verified the corrections for ambient repository redirects, implicit foreign gh default selection, and unusual shell whitespace. The exact matching repository, Task and pinned-head proofs remain independent.
