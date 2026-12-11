# Review: release workflow invocation count (#1110)

## Assumptions

The CI inventory intentionally counts exact workflow lines, not every invocation with additional arguments. `build-and-publish.yml` has five exact `run: python3 bin/build.py` lines. The new release publish invocation adds `--resolved-release-version "$RELEASE_VERSION"`, so it is covered separately by `release_handoff_test.py` and must not change the exact-line count.

## Test plan

- `uv run --with PyYAML==6.0.3 --python 3.12 python bin/_test/review_risk_test.py` — PASS.
- `bash hooks/_test/review_risk_policy.test.sh` — PASS (16 cases).
- `uv run --with PyYAML==6.0.3 --python 3.12 python bin/review-risk-metrics.py --check` — PASS.
- `git diff --check` — PASS.

## Findings

The prior expected count was stale: the test reported 5 exact matches while expecting 6. Corrected the expected count. This changes no policy behavior and does not omit the parameterized release invocation, which has a separate regression assertion.

## Independent review

An independent reviewer inspected the exact one-line diff, the `ci_site_problems()` exact-match logic, the workflow, and the separate release handoff assertion. They confirmed that 5 is correct and found no weakening or other issue.

## Follow-up: error-path skill coherence

The independent PR review found the skill still named nonexistent `scripts/check_error_path_coverage.py`. Removed that trigger, replaced it with focused-test or relevant-branch-coverage evidence, and added a coherence assertion so the dead path cannot return. The same reviewer checked this exact follow-up and confirmed the finding is resolved with no new issue.

Validation after the follow-up:

- `python3 bin/_test/project_policy_coherence_test.py` — PASS.
- `python3 bin/_test/release_handoff_test.py` — PASS (15 tests).
- `python3 bin/_test/deploy_source_policy_test.py` — PASS.
- Skill inventory, language scope, data scope, progressive-loading metrics, and generated-source-authority checks — all current.

## Follow-up: resolved PR review findings

The PR review identified two remaining issues, both verified against the code before repair:

- Release tags were looked up with `git -C` but inherited repository-redirection environment variables. `_release_version_for_revision()` now uses `_deploy_git_environment()`. The deployment-policy regression creates a conflicting `v7.7.7` tag in a foreign bare `GIT_DIR` and confirms it cannot supply the accepted source's release identity.
- Shared `hostile-review` wording required fresh authorization after an in-scope finding, contradicting the SU outcome-owner rule and standing task authorization. It now keeps reviewers review-only, lets the outcome owner repair within task scope and existing authority, and limits new questions to genuine scope, destructive-action, or product decisions.

An independent reviewer checked both exact fixes and their tests, confirmed the findings are resolved, and found no new concrete defect. `deploy_source_policy_test.py`, `project_policy_coherence_test.py`, and `release_handoff_test.py` pass; the full build and all generated catalog checks pass.
