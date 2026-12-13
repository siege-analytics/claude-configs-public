# Self-review: exact-main shallow installs

## Failure observed

The push-button installer verifies `origin/main`, then builds from an immutable
snapshot. A depth-1 main checkout did not carry the selected effective-policy
commit's ancestry into that snapshot, so a valid install failed before it could
write a new deploy stamp. Both local and ElectInfo attempts reproduced this; no
workspace files were changed.

## Change and boundary

After proving that `HEAD` is exactly the current `origin/main`, deployment-source
validation checks whether the checkout is shallow. If it is, it fetches the full
history of `refs/heads/main` from the same `origin`, confirms `FETCH_HEAD` still
equals the previously pinned main SHA, and confirms the repository is no longer
shallow. If any check fails, deployment stops before building or activation.
Tracked source bytes and the workspace remain untouched by ancestry recovery.

## Regression and verification

The deployment-source test creates a depth-1 clone of a local `main` remote,
runs exact-main deployment through that checkout, and verifies the resulting
stamp names the accepted commit and reports artifact-byte verification. A second
depth-1 fixture removes the policy marker at its tip after an earlier activating
commit; validation recovers history and retains the sticky exact-main policy.

- `python3 -m py_compile bin/build.py bin/_test/deploy_source_policy_test.py` — passed.
- `python3 bin/_test/deploy_source_policy_test.py` — passed, including shallow-clone deployment and marker-removal history.
- `git diff --check` — passed.

The remaining live Craft backend canary is a separate session-level check after
this release is installed.
