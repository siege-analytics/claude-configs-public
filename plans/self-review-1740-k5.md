# Self-review: K5 topology enforcement (#1740)

## Assumptions

- K5 is the authoritative kernel section for the scaffold repository's develop-to-main publication topology.
- The validator should reject removal or relocation of either required clause, while leaving prose and generated output unchanged.
- The patch is limited to the validator and its regression test.

## Test plan

- `python3 bin/_test/kernel_budget_test.py` — passed.
- `python3 bin/build.py` — passed; generated non-deployment artifacts.
- `python3 bin/kernel-budget.py --check` — passed at 5,654 characters / 1,414 estimated tokens.
- `git diff --check` — passed.

## Findings

- The validator now requires the publication topology sentence inside K5.
- The regression test confirms that deleting either protected clause or moving the sentence outside K5 is rejected.
- No deployment, generated-source policy, or budget behavior changed.

## Independent review

- Independent isolated review of the exact patch found no issues. Receipt: `plans/hostile-review-1740-k5.md`; reviewed patch SHA-256 `57fb4019b9ff3ed36bc2f0b9f7b0af72d32395baeab599fb6ba2a42697986ca9`.
