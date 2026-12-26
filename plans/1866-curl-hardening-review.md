---
propagation-deferred: the draft PR body for the #1866 curl hardening follow-up carries this review; no separate ticket comment is posted
---

# Fail-closed hardening of the literal curl output lane (#1866)

Goal source: siege-analytics/claude-configs-public#1866; three Major security findings raised on promotion PR #1872 (review comments 5059178543 and 5059178548) against the lane merged in #1871.

## Assumptions

Working as: software engineer in an isolated worktree on `fix/1866-curl-hardening`, based on develop e1fe3b16.

- The lane (`_curl_download_target`) only removes the session cwd as a write target for one proven shape. Every hardening below makes the lane decline (generic model, cwd stays a target) or refuse; none adds authority.
- Each finding was adjudicated by reproducing it with the real `task-mutation-guard.sh` hook and, where the claim was about shell or curl behavior, against real bash, zsh and curl 8.7.1 (localhost port 1 only).

## Adjudication

1. Curlrc created earlier in the same command: REAL. With HOME inside the Task scope, `printf ... > S/.curlrc && curl -sS -o S/out URL` from an outside cwd returned exit 0; real curl then wrote the file named by `stderr =` in the new curlrc (outside file created without `-q`, not created with a leading `-q`). curl does not read a `.curlrc` from the cwd on this platform. Siblings found real by the independent review and re-measured here: a curl that is not the last pipeline element runs together with a later element that writes the curlrc (20 of 20 trials), and an earlier curl that downloads `.curlrc`.
2. Lossy shell token: REAL. `curl -q -o "S/a\q" URL` tokenized to `S/aq` and exited 0; bash and zsh both pass `S/a\q`. `$'..'`, `$"..."`, single-quoted and `\\`/`\$` forms were already refused or already equal, and are covered by tests.
3. Pipelined `cd`: REAL, and wider than reported. `cd S | curl -o out URL` exited 0; bash runs that cd in a subshell, zsh runs the last pipeline element in the current shell, so the result depends on the shell. Siblings real in bash: `cd S; curl ...` and `cd S || curl ...` run curl in the original directory when the cd fails, `echo x | cd S && curl ...`, and `true || cd S && curl ...` (the cd is skipped; found by the independent review). `cd S && curl ...` is unaffected.

## Change

- `shell_tokens(lossy_words=...)` reports each word whose double-quoted backslash it dropped but Bash keeps. Any such word in the command makes the lane decline (generic model).
- `_curl_download_target(earlier_effects=, directory_uncertain=)`. `earlier_effects` is set by any earlier redirect or mutation in the command line, or when the curl is not the last pipeline element; without a leading `-q`/`--disable` the lane then declines. `directory_uncertain` is set by a `cd` that is pipelined, follows `||`, or is not directly followed by `&&`; a relative `-o` then raises `UnknownShape`, an absolute `-o` is unaffected.
- Not changed: the generic model for other commands, the shared tokenizer's behavior for every other caller, any other guard.

## Test plan

`hooks/_test/curl_output_path.py` grows from 17 to 25 tests, all through the real hook with the classifier asserted as well: earlier curlrc writers over `&&`, `;`, `||`, `|`, other mutators, an earlier curl download and env prefixes; `-q`/`--disable` controls and `-q`-not-first; a later pipeline writer; pure readers and `cd` keeping the lane; lossy double-quote forms and unchanged controls; a bash-parity property test of the tokenizer flag (flagged exactly when bash differs); pipelined, `;`, `||`, newline, `||`-skipped and sticky `cd` before a relative output; `cd && ...` controls. All new adverse tests were run against the unmodified source and fail there (32 failures, 1 error); the two positive-control tests pass on both.

## Findings

- The first independent review of this patch returned FAIL with two confirmed defects (a `cd` after `||`, and a curlrc writer later in the same pipeline). Both were reproduced independently, fixed additively and covered by tests. The second review of the final bytes returned PASS.
- Accepted trade-off: a curl without `-q` that feeds a pipe (`curl -o f URL | cat`) now takes the generic model. A leading `-q` keeps the lane.
- Accepted limit: the reader allowlist is trusted not to write a curlrc (for example `git status` refreshes the index but cannot).

## Independent review

A separate read-only reviewer probed the exact diff with real classifier and hook calls and real shell measurements (record: `plans/hostile-review-1866-curl-hardening.md`). Round 1: FAIL, two confirmed defects (`cd` after `||`; a curlrc writer later in the same pipeline). Both fixed additively with tests. Round 2 on the final bytes: PASS, no confirmed defect.

## Validation and limitations

Run on the final bytes: curl_output_path (25), explicit_target_operands (41), task_keyed_gates (109); all passed. Repo-wide repetition is left to hosted CI. No network call outside localhost port 1 was made.

The generic model has the same three gaps for other commands (`cd S | touch out`, `cd S; touch out`, `touch "S/a\q"` all exit 0 from an outside cwd); that is outside this change and needs its own ticket.
