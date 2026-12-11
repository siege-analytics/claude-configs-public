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
