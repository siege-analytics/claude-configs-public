# Self-review: Craft source-guide preflight

## Assumptions

Task source: the user's standing authorization to simplify and deploy the shared configs, and the observed ElectInfo workspace root instructions. The live workspace instruction asked sessions to read a source guide before use. Craft documents `guide.md` as optional and source folders by configured slug, so the kernel now uses the slug and proceeds when no guide exists. The published kernel omitted this useful preflight. The Craft deployment documentation confirms that `CLAUDE.md` and `AGENTS.md` are auto-injected instruction surfaces and that deployment rejects arbitrary root instruction files. The existing EI project rules already carry the key data-boundary facts, so this change moves only the missing host-wide preflight into the compact kernel. Craft source semantics were checked against https://thecraftagents.com/docs/sources/overview/ and https://thecraftagents.com/docs/sources/local-filesystems/. The change also preserves the stated kernel character and token budgets by tightening K1 and K8 without changing their controls.

## Test plan

`python3 bin/_test/kernel_budget_test.py` passed, including regressions that reject loss of slug resolution or the missing-guide fallback. `python3 bin/_test/kernel_budget_handlers_test.py` passed all six cases. `python3 bin/_test/progressive_mount_test.py` passed. `python3 bin/_test/deploy_source_policy_test.py` passed. `python3 bin/kernel-budget.py --check` passed at 5,583 characters and 1,396 estimated tokens. `python3 bin/progressive-loading-metrics.py --check` passed with a 7,247-character maximum injected prompt. `python3 bin/generated-source-authority.py --check` passed. `bash -n bin/verify-enforcement.sh`, the staged fingerprint scan, and `git diff --check` passed. A live Craft session canary is still needed to verify the host injects the installed kernel and that the model follows the source-guide instruction; this change does not claim tool-hook enforcement.

## Findings

No unresolved defect was found in the scoped change. Deployment remains pending merge, publication, and safe workspace reconciliation.

## Independent review

The independent review identified that Craft source guides are optional and source directories use their configured slug. The revised source behavior was accepted with no remaining findings; the later progressive-loading catalog refresh is generated from that same kernel and changes no source behavior.
