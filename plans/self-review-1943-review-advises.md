# A missing review is a note, not a stop (#1943)

## Assumptions

Goal source: the operator decision recorded on issue #1943 on 1 January 2027. Reviewers speed work up and do not block it. Required checks, GitHub branch protection, exact-head matching, no admin merges, develop to main, and the destructive, credential and access limits stay.

- Three gates refused a Tier C commit or push only because no independent review was recorded: `.githooks/commit-msg`, `hooks/git/pre-push-self-review.sh` and `hooks/git/self-review.sh`. Each asked for a `Hostile-Review:` line and an `## Independent review` section.
- A text search of the guards found no other gate that refuses for a missing review.
- The kernel has little room: the built file may hold 6,000 characters and held 5,989. The new K6 wording fits.

## Test plan

- `hooks/_test/tier_trailer_aggregation_1168.test.sh`, `hooks/_test/review_risk_policy.test.sh`, `hooks/_test/lean_publication_review.py`, `hooks/_test/artifact_result_followup.py` and `bin/_test/self_review_disclosure_test.py` pass.
- The generated files were refreshed with `bin/validate-local.py --mode refresh`, which also passes its own checks.

Tests that required the old rule were changed, because the rule itself changed. They now assert that each gate passes without a review and prints the note. These refusals stay and keep their tests: lower tier than computed, missing tier, missing self-review, missing or absent source, missing task reference, missing Assumptions, Test plan or Findings, unresolved P1, and a given review record that does not exist.

Two tests used the missing review only as a way to get a refusal. The moved-head test now uses a missing task reference, and the fenced-heading test now uses the Findings section.

## Findings

No critical findings.

- `detect-ai-fingerprints`, `commit` and `code-review` still say that a remaining scanner finding needs an independent reviewer's approval. That is a scanner exception, not a missing review record, so it is left for a separate decision.
- Some rules still say "preserve required review". `standing-approval` now defines "required": only when GitHub branch protection or an explicit owner hold demands it.

## Independent review

A separate reviewer session ran old and new versions of the three gates on throwaway repositories in 29 cases, and put 14 single regressions into copies. All 14 were caught by the tests. It found no P1. Its findings and their results:

- `create-pr` and `standing-approval` contradicted the new text. Corrected, with the other clear conflicts it listed.
- Two `Hostile-Review:` lines gave different results in the three gates. All three now refuse more than one, with tests.
- A stale header in `self-review.sh` is corrected.

The reviewer has not seen the edits that answer these findings.
