# Self review for #1424 base-sync eligibility

## Change

The exact-base-sync merge validator now fixes Git attribute lookup to the
merge's first-parent tree. The checked-out PR head can include later
`.gitattributes` changes, so using its attributes could make an earlier manual
conflict resolution appear to be an automatic clean merge.

Follow-up review also found that the 20-second `merge-tree` probe ran before
ticket validation on every commit. A slow probe could therefore reject an
ordinary ticketed merge that did not need the exemption. Ticket evaluation now
runs first; only a commit that lacks an accepted ticket reference reaches the
exact-base-sync probe. The exemption's parent and tree checks remain unchanged.

## Evidence

- `python3 bin/_test/protected_policy_test.py`: 18 passed.
- `python3 bin/_test/provider_event_test.py`: 12 passed.
- `python3 bin/_test/package_generation_test.py`: 19 passed.
- `python3 -m py_compile scripts/ci/protected-policy-range.py bin/_test/protected_policy_test.py`: passed.
- `git diff --check`: passed.
- The new regression fixture creates an actual add/add conflict and a manual
  merge, then adds `merge=union` in a later commit. It proves unpinned
  `merge-tree` returns the recorded merge tree while the validator pinned to
  the first parent denies the ticketless manual merge.
- A new executable Git wrapper fails if `merge-tree` is invoked. A normal
  ticketed commit remains eligible and the wrapper records no invocation,
  proving ticketed evaluation no longer depends on merge-tree runtime.
- [CodeRabbit's independent review](https://github.com/siege-analytics/claude-configs-public/pull/1754#pullrequestreview-6384180307)
  identified that merge attributes must be isolated from the final PR checkout.
  This patch implements that correction.
  The follow-up review identified the merge-tree timeout path. This patch fixes
  it without broadening the ticketless exemption. PR checks and independent
  review remain necessary before merge.

## Fingerprint scan disposition

The working tree scan reports eight `writing-tests-5` findings on the existing
CLI boundary catches in `protected-policy-range.py`. They are unchanged by this
patch. The CLI converts `Denied` to a structured `denied` receipt and expected
runtime failures to a structured `error` receipt. The maintained integration
tests assert those results; requiring callers to raise these exceptions would
break the CLI contract. The scan is non-clean, not a clean result. This
disposition still needs independent reviewer acceptance.

## Remaining risk

The validator requires a Git version that supports `--attr-source`; unsupported
versions fail the automatic-merge probe and do not grant the ticket exemption.
Repeated base refreshes after the protected base advances may require replacing
the candidate head to remove an older ticketless sync commit, as described in
the current CodeRabbit review.
