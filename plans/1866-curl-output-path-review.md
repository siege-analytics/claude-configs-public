---
propagation-deferred: the draft PR body for the #1866 curl output-path repair carries this review; no separate ticket comment is posted
---

# Literal curl download output path (#1866)

Goal source: siege-analytics/claude-configs-public#1866 (comment 8084397598): a theme worker's `CCP_TASK_ID=<id> curl -sS -o /abs/owned/path.css https://fonts.googleapis.com/...` was refused because the session cwd was treated as an unowned write, and `-A Chrome/124.0.0.0` was read as a path.

## Assumptions

Working as: software engineer in an isolated worktree on `fix/1866-curl-output-path`, based on develop aa0302cb.

- A bound Task's scope paths are the only authority. The parser adds no session id, global gate or cross-session write, and does not relax any other guard.
- Anything the new parser does not fully prove returns `None`, which leaves the pre-existing generic model unchanged (session cwd stays a write target). The change therefore only removes the cwd target for one proven shape; it never adds authority for an unmodelled shape.
- curl semantics assumed from its manual and the installed curl: `--long=value` is not accepted, a value-taking short option takes the next argument verbatim, unique-prefix long options and `--no-` negations exist, and `-q` first disables curlrc.
- Not modelled, by design: `-O`/`-J`, uploads, `-K`, `--create-dirs`, `--output-dir`, cookies, proxies, `-k`, auth, `--next`, several URLs, redirection or expansion.

## Peer review

Independent read-only review of the exact patch, then of the delta (see "Independent review"). Shelf checks:

- writing-code:15 style constraints: bounded regex and explicit allowlists, no `shell=True`, no execution of the candidate command, errors raised as `UnknownShape` only where scope containment cannot see an alias (hard link, FIFO, directory, unreadable stat).
- writing-tests:1 adverse tests exercise the real `task-mutation-guard.sh` hook, assert both parser-level fallback and gate exit 2, and were mutation-checked: dropping the https rule, the `-d` refusal, the `..` rule, the curlrc check, the secret screen, or the alias check each fails a named test.
- writing-claims:1 this note states only what was run; see limits below.

## Lead review

Diff: `hooks/lib/task_actions.py` (new `_curl_download_target`, one call site in `finish()` before the generic operand scan), `hooks/_test/curl_output_path.py` and `.test.sh` (17 tests), `CHANGELOG.md`, regenerated `catalog/skills-inventory.json` (adds the two new test files only).

Behavior: a fully modelled `curl [benign options] -o FILE https://HOST/PATH` is a write to FILE only, with and without a leading `CCP_TASK_ID=<id>`. The exact reported shape passes the hook when FILE is in the Task scope and is refused when it is not. Rejected classes keep the old model: uploads and request bodies, `-X` other than GET, config files, `-O`/`-J`/remote-name, side outputs, `--next`, several URLs or outputs, non-https or non-literal URLs, userinfo, credentials/tokens (keyword and token-shape screen), `..`/symlink/hard-link/FIFO/directory/`/dev`/`/proc` outputs, `~`/`=`-leading values, unquoted globs, command substitution, redirection, wrappers (`env`, `sudo`, absolute `curl`), unknown or abbreviated options, and an implicit curlrc.

## Test plan

- `hooks/_test/curl_output_path.py` (17 tests, real `task-mutation-guard.sh`): the reported shape with and without the `CCP_TASK_ID=` prefix; benign option arities (-A, --user-agent, --max-time, --retry, -m, -X GET, allowlisted -H, clustered and attached short options); relative output after `cd`; existing single-link output; refusals for out-of-scope, another session's data, `..`, symlinked directory and file, hard-linked, directory and `/dev`/`/proc` outputs; expansion, globs, substitution, redirection; uploads and bodies; config files and remote-name writes; unknown and abbreviated options; non-https or non-literal URLs; credentials and tokens; several URLs, outputs and `--next`; implicit curlrc; wrappers; a Task scoped elsewhere.
- Mutation controls: https rule, upload refusal, `..` rule, curlrc check, secret screen and alias check each removed in turn; each named test failed.
- Regression suites on the final bytes: explicit_target_operands, task_keyed_gates, quoted_mutation_operands, read_allowlist, destructive_bash_guard, universal_mutation_gate_safelist, review_risk_test, skill-inventory and generated-source-authority checks, kernel budget.

## Findings

- Self-found during the full hook sweep: `-o /dev/stdout` canonicalized to `/dev/fd/1` and was accepted as a target when stdout was a regular file. Fixed: `/dev` and `/proc` targets are never modelled; tests added.
- Independent review: no blocker or important finding. Nits fixed: leading `~`/`=` in consumed values and in `-o`, token-shape secret screen, curlrc comment, extra tests. Residual, accepted: a secret preceded by a word character slips the anchored token patterns, and the curlrc check sees only the hook environment.
- No finding left open that blocks this change.

## Independent review

A separate read-only reviewer probed about 200 command strings against `action()` and mutated rules in a scratch copy. Verdict PASS, no blocker or important finding. Nits accepted and fixed additively before commit: unquoted `~`/`=` in a consumed value, a token-shape secret screen, a comment on the classification-time curlrc view, and extra tests. A second read of the fix delta also returned PASS. Accepted limits (documented, not fixed): the secret screen cannot prove a literal is not a secret, and a secret preceded by a word character slips the anchored patterns; the curlrc check reads the hook process environment, not a curlrc created inside the same command.

## Validation and limitations

See the commit trailers and PR body for counts. A live download is not part of the suite (tests use no network). Failures that are identical on untouched develop (environment): broad_staging, commit_detector, sensitive_files, session_signal_resolution, universal_mutation_gate_empty_reporoot, ca_enforcement_runtime (F4 cases under a Craft host), and bin/_test/local_validation_test.py (PyYAML 6.0.2 versus the pinned 6.0.3).
