---
name: detect-ai-fingerprints
description: "Mechanical scanner for AI-fingerprint rules across the per-act rule files. Covers writing-prose:1-4, writing-code:2/4/7/8/9/15, writing-tests:1/3/5, writing-claims:2, writing-releases:3, plus rule-citation Rule-executed evidence, in staged diffs, working-tree diffs, GitHub PR diffs, or commit/PR message bodies. Reports file:line violations and 0/1/2 exit codes. Remaining rules require [skill:code-review] judgment and are not in scope."
allowed-tools: Bash Read
---

# Detect AI Fingerprints

Mechanical pre-flight scan for the AI-fingerprint rules across the per-act rule files. Catches what a human reviewer reliably misses on a long diff:

**Prose-side (scan.sh regex):** em-dashes and broader typographic Unicode, banned adverbs, structured `Why:` / `How to apply:` rationale blocks in commit messages, bullets and `##` headers in commit bodies, history references in code comments, countable claims missing the `Verified-by:` trailer, rule citations missing the `Rule-executed:` evidence trailer, skip messages without actionable remediation.

**Code-side (scan_ast.py AST scanner):** Django ORM kwarg validation against same-file models (writing-code:4), silent exception swallowing (writing-code:7), optional-import callsite guards (writing-code:8), silently-dropped defaulted parameters (writing-code:9), unbounded blocking I/O without timeout (writing-code:15), changed tests that cannot fail (writing-tests:1), untested named exception handlers cross-file (writing-tests:5), deprecation messages missing removal anchor + keyword (writing-releases:3). Dedicated rule fixtures and selected-source/error regressions verify these paths.

The remaining structural rules -- tests whose assertions are never reached or too weak (writing-tests:1, beyond the three shapes below), cargo-culted patterns (writing-tests:2), speculative abstractions (writing-code:3), asserting non-existent symbols (writing-code:4-broader), scope-of-fix (writing-claims:1), hypothetical code (writing-code:5), doc-edit symmetry (writing-code:6), unquantified completeness claims (writing-claims:3), BREAKING-changelog determination (writing-releases:1), skip-count trending (writing-releases:2), mock-without-spec (writing-tests:4) -- remain judgment-bound and stay in `[skill:code-review]` and (for `[rule:writing-code]` writing-code:5) `[skill:commit]` step 4 (the affected-tests gate).

## When to invoke

The scanner runs as a sub-routine of these callers:

1. `[skill:commit]` step 3 (pre-review gate): scan the full selected snapshot and proposed commit message before code-review starts, then apply the acceptance contract below.
2. `[skill:code-review]` start: scan the diff under review (staged or PR). Surface violations as findings before the six-layer human review begins, so attention is not wasted on em-dash hunting.
3. The `git push` hook (`hooks/git/detect-ai-fingerprints.sh`) scans the latest commit message, then runs `scan.sh --changed-tests <base>` against the closest of `origin/develop`, `origin/HEAD`, `origin/main` and `origin/master`. A finding blocks the push. `gh pr merge` skips this step, because it lands the remote head that CI scans. An incomplete changed-test scan is printed and does not block. This repository's CI runs the same command against the PR base, where an incomplete scan fails.
4. Direct invocation as `/detect-ai-fingerprints` for ad-hoc use (PR triage, post-merge spot checks, scanning your own draft before committing).

## Invocation

The scanner lives at `<this-skill-dir>/scan.sh`.

### Scoped native execution

When the task-mutation guard applies to this task, use the installed typed entry rather than changing a refused Bash/script invocation's spelling:

```text
python3 -I -B <policy-root>/hooks/lib/scanner-exec.py --repo <physical-git-root> --think-gate <own-task>/think-gate.json --tmp-root <own-session>/data/scanner --staged
```

The existing own Task must name the exact target directory in `repo_root` and scope the existing private0700 temporary directory. It may retain a single-file implementation scope: repository-bound scanner data selection and its declared Git-object effects do not require or grant repository-wide write authority. Status may be implementing, reviewing or verifying; diagnostic authority does not grant implementation or waive an owner hold. The actual host callback selects that Task. A copied producer, changed helper closure, symlinked input, foreign Task or unsupported argument gets no scanner grant. Selected project code and scanner config are data, never imported as execution.

Pure message modes use that directory binding without requiring Git. Staged, working and PR modes require its exact Git toplevel and Git 2.45 or newer: source selection uses `--no-lazy-fetch` to prevent implicit network access. Put a supported Git executable on PATH; an older or unrecognized version returns incomplete status 2 before source selection.

Choose exactly one mode: `--staged`, `--working`, `--pr <positive-number>`, `--message <bounded-literal-text>`, `--message-file <physical-file>` or `--commit-message-file <physical-file>`. Message input must be within that same Task's scope. Staged scans may add Git tree objects; PR scans read metadata and may fetch exact missing objects into the target repository. `--index-file <physical-file>` is an optional scoped input for staged mode only. Inherited Git target overrides are rejected, not silently redirected. Do not pass `--ignore`, arbitrary shell options, wrappers or additional mutations to this entry.

Optional `--log-dir <own-private-directory>` preserves complete raw stdout/stderr and descriptive `selection.json` in a fresh private result directory, with actual exit status and paths reported; the same Task must scope this own-session data directory. The identity names the actual selected Git objects, diff and source-file hashes, or message input hash; message files are scanned from bounded private byte snapshots. This avoids transcript truncation without shell redirection. Selection metadata is not a test-success receipt or a completion verdict.

The producer runs the pinned scanner with isolated Python helpers and a cleaned startup environment, preserves raw stdout/stderr and exits0(clean),1(findings),2(incomplete). It reports progress every30seconds and has an1800second process budget; the host tool must allow that runtime. Timeout/interruption is not a scan result. The adapter reports its owned process group and cleans it on handled timeout/signals; an uncatchable host kill still requires checking that specific handle, not declaring global inactivity. It creates and removes only its own temporary child directory. Keep actual selected HEAD/index/message identities and raw findings for review; this lane creates no test-success receipt and is not a read-only certificate.

The direct Bash examples below describe standalone/operator invocation; they do not bypass native gating. Existing authorized operator fallback remains separate from installed native acceptance.

```bash
# Scan staged diff (default)
bash <this-skill-dir>/scan.sh

# Scan working-tree diff (uncommitted, unstaged changes)
bash <this-skill-dir>/scan.sh --working

# Scan a GitHub PR diff
bash <this-skill-dir>/scan.sh --pr 43

# Scan only for changed Python tests that cannot fail, since a base revision
bash <this-skill-dir>/scan.sh --changed-tests origin/develop

# Scan a commit/PR message body from text
bash <this-skill-dir>/scan.sh --message "fix: bad

This commit changes line 48 -- crucially the leading zeros are preserved."

# Scan a message body from a file
bash <this-skill-dir>/scan.sh --message-file /tmp/message-body.txt

# Scan a full commit message from a file; line 1 subject is exempt
bash <this-skill-dir>/scan.sh --commit-message-file /tmp/COMMIT_EDITMSG
```

Exit code is 0 when clean, 1 when rule findings are present, and 2 when usage,
source selection, a required read/parse/configuration step, or a scanner process
fails. Exit 2 means the scan is incomplete; it must never satisfy a clean-scan
requirement. Required read/parse failures in related test evidence also return 2.

### Source selection

`scan_snapshot.py` selects one index tree for staged scans, or one exact PR
base/head pair for PR scans. It derives the textual diff, Python files, related
Python test evidence and `.claude/scanner-config.toml` from that same selection.
Local working edits cannot hide or create findings for staged/PR content. PR mode
uses `gh pr view` once, fetches missing exact objects from origin, and compares
against the selected merge base. Missing metadata/objects are incomplete results;
there is no fallback to the local checkout.

Working mode reads working files and refuses changes observed during selection.
AST rules inspect whole changed Python files, including pre-existing findings,
except writing-tests:1, which reports only tests the diff touches and follows
renamed files.
Snapshots preserve logical repository paths, support spaces and subdirectory
invocation, and reject unmerged indexes, relevant symlinks and case-colliding
inputs. Candidate Python is parsed as data and is never executed. Source and
snapshot temporary files stay local and are removed when the wrapper exits.

Code scans require Python. Configured decorator extensions require Python's
`tomllib` or the `tomli` fallback; a missing parser, malformed TOML or invalid
`allow_decorators` value produces exit 2. Message-only modes keep their existing
lexical rules and report missing/unreadable input files as incomplete.

### Task-scoped acceptance of complete results

This is a reviewed acceptance policy, separate from the scanner's exit codes.
The scanner continues to inspect whole changed Python files, including inherited
findings. Preserve its raw output; never convert exit 1 to a clean scan or exit 0.
Exit 2, incomplete source selection, missing configuration or unreadable evidence
always blocks acceptance.

Every new, changed or newly exposed true violation must be fixed. Judge relevance
through the function and caller chain: unchanged helper code newly reached by the
task is in scope. Unchanged lines alone do not establish an inherited exception.

A complete exit-1 result can proceed only when an independent reviewer approves
each remaining finding as either unaffected inherited behavior or a demonstrated
false positive. Record all of the following in the committed review artifact:

- Exact protected base, candidate commit or staged tree, source blobs, scanner and
  configuration identities, and the retained complete raw output.
- Each finding's rule, location and enclosing behavior/caller chain, compared with
  the protected base. No count-only baseline, whole-file exception, suppression
  list or production `--ignore` run can supply this evidence.
- Reason, Evidence and Falsification for each disposition. A false positive needs
  a test or other direct evidence of the promised behavior, not author preference.
- An actionable follow-up ticket for every accepted real inherited debt item.
  New or newly exposed defects cannot be deferred through this path.
- The independent reviewer's acceptance and truthful status: complete, non-clean,
  with reviewed dispositions. Report it separately from tests and protected CI.

This does not waive native Git checks, required CI, source ownership, authorization
or effective-tier evidence. If the reviewer rejects the relevance/evidence claim,
fix the finding or narrow the implementation; do not relabel it inherited.

### Path filter

`--ignore <glob>` (repeatable) restricts reporting for ad-hoc inspection of
literal rule examples. Production callers (`[skill:commit]` step 3 and
`[skill:code-review]` start) do not pass it. An ignored-path run is a partial scan;
it cannot establish that the excluded code is clean. Source-selection/configuration
failures still return exit 2.

### Scanner self-scan policy

The scanner's AST implementation and snapshot helper are scanned without a path
exclusion in CI. Their exception handlers use narrow `writing-tests-5 bootstrap`
annotations naming `bin/_test/scanner_source_test.py`, whose fault fixtures verify
non-clean CLI outcomes and preserved error causes. The cross-file heuristic
cannot infer those CLI/wrapped-cause tests, so the existing controlled vocabulary
records that evidence at each handler. There is no blanket self-exclusion or
repository-wide suppression baseline. Rule examples may still trigger lexical
findings during ad-hoc scans, and unrelated repository style findings remain
visible. Changing the exception vocabulary or hiding those findings requires its
own reviewed change.

## Output format

Each violation is a single line:

```
<file>:<line>:<rule-id>: <excerpt>
```

The `<rule-id>` names which rule fired and (where useful) the offending token in parentheses. Example output from a real run:

```
sample.py:2:writing-prose-3-adverb(crucially):     """Say hello -- crucially, this function returns nothing notably useful."""
sample.py:2:writing-prose-3-adverb(notably):     """Say hello -- crucially, this function returns nothing notably useful."""
COMMIT_EDITMSG:5:writing-prose-4-header: ## Summary
COMMIT_EDITMSG:6:writing-prose-4-bullet: - thing one

scanned: writing-prose:1-4 (stylistic; broader Unicode class), writing-code:2 (history references in code comments), writing-code:4 (Django ORM kwarg validation, same-file models; AST), writing-code:7 (silent error swallowing; AST), writing-code:8 (optional-import callsite guards; AST), writing-code:9 (silently-dropped parameters; AST scoped visitor), writing-code:15 (unbounded blocking I/O; AST, incl. Popen chains, Session/Client instance methods, invalid literal timeouts), writing-tests:1 (changed Python tests that cannot fail: no assertion, always-true assertion, patched subject; AST), writing-tests:3 (skip messages must be actionable), writing-tests:5 (untested named exception handlers, cross-file; AST), writing-claims:2 (countable claims need Verified-by trailer), rule citations in messages require Rule-executed evidence (#282), writing-releases:3 (deprecation messages need version+removal-keyword anchors; AST). Not mechanized (judgment-bound): writing-code:1/3/5/6, writing-tests:2/4, writing-tests:1 assertion strength, writing-claims:1/3, writing-releases:1/2.
violations: 4
```

The trailing reminder is not decoration. It exists so a clean scan does not get mistaken for a clean review.

## What the scanner covers

- **`[rule:writing-prose]` writing-prose:1** (em-dashes U+2014 and en-dashes U+2013) anywhere in added lines or message bodies.
- **`[rule:writing-prose]` writing-prose:2** (`Why:` / `How to apply:` structured blocks) in commit/PR message bodies. Heuristic: line beginning with `Why:` or `## Why` or `**Why:**` etc.
- **`[rule:writing-prose]` writing-prose:3** (banned adverbs): `deliberately`, `intentionally`, `explicitly`, `fundamentally`, `essentially`, `crucially`, `notably`. Every match per line is reported.
- **`[rule:writing-prose]` writing-prose:4** (bullets and `##` headers in commit-message bodies). Subject line is exempt; first blank line is skipped.
- **`[rule:writing-code]` writing-code:2** (history references in code comments): `PR #N`, `Sprint X`, `vN.N.N hardening`, `issue #N`, `TICKET-N` in lines that look like code comments (start with `#` or `//`).
- **`[rule:writing-tests]` writing-tests:3** (skip messages in `.py` files): pattern `pytest.skip(...)`, `pytest.xfail(...)`, `@pytest.mark.skipif(...)`, `self.skipTest(...)`, `unittest.skip(...)`. The skip message must contain at least one actionable verb (`install`, `set`, `configure`, `run`, `enable`, `start`, `provide`, `export`) plus an identifier-shaped token (env var, command name, file path, package name). Without both, the line is reported.
- **`[rule:writing-claims]` writing-claims:2** (countable claims) in commit/PR message bodies. Trigger phrases: "all N", "all X engines/connectors/call sites", "every (call site/engine/caller/connector)", "no remaining", "fully covers", "completes the X surface". When a trigger fires, the body must contain a `Verified-by: <command output excerpt>` trailer.
- **Rule-citation execution guard** (#282) in commit/PR message bodies: citing a numbered rule ID such as `writing-code:19` or `writing-claims:2` requires a matching `Rule-executed: <rule-id> <artifact>` trailer. Citation is not compliance; the artifact pointer is the claim.
- **`[rule:writing-code]` writing-code:4 -- Django ORM kwarg validation** (v1, same-file models). For each `<Model>.objects.<method>(...)` call where `<Model>` is a class defined IN THE SAME FILE with at least one `<X>Field(...)` attribute, the scanner verifies each direct kwarg key (and each key inside a `defaults={...}` or `create_defaults={...}` dict literal for `get_or_create` / `update_or_create`) maps to a declared field. Lookups like `field__gte` decompose to `field` before matching. Reports `writing-code-4-django-orm-kwarg(unknown-field)`. **Scope limitation:** cross-file model resolution is not in v1 -- calls referencing models imported from other modules are silently skipped.
- **`[rule:writing-code]` writing-code:7 -- silent error swallowing** (AST scanner). Detects Pass / Return None / Return False / Continue / logging-call-plus-terminator / scaffold-plus-terminator (constant-value assign + terminator) inside `except` handlers. Carve-outs: `# noqa: writing-code-7 <category>` with a category keyword (cleanup, best-effort, atexit, signal, handler, ...); `Optional[T]`-return + docstring documenting `None` as failure; ImportError + availability-flag idiom (writing-code:8 territory).
- **`[rule:writing-code]` writing-code:8 -- optional-import callsite hygiene** (AST scanner). Detects `try/except ImportError` optional-import patterns and flags every callsite of the imported name not guarded by the availability flag. Recognizes `if not FLAG: <raise/return>` early-return guards, `if FLAG: <body>` positive guards, private-helper docstrings with a caller-contract phrase, and the try-body itself (where the flag can't be false).
- **`[rule:writing-code]` writing-code:9 -- silently-dropped parameters** (AST scanner). Function parameters with non-None defaults that are never Load-referenced in the function's own scope, not documented in the docstring, and not decorator-consumed. Scoped visitor (no nested-scope shadowing); `**locals()` escape hatch.
- **`[rule:writing-code]` writing-code:15 -- unbounded blocking I/O** (AST scanner). Subprocess / requests / httpx / urllib / socket / sqlite3 calls without a `timeout=` kwarg. Handles aliased imports, bare-name from-imports, `Popen(...).communicate/wait` chains, `Popen(...).stdout.read()` pipe reads, `Session()/Client()/AsyncClient().<verb>` instance methods, and invalid literal timeouts (`timeout=0`, `timeout=False`, `timeout=()`, invalid tuple shapes). `timeout=None` requires an audit-signal comment.
- **`[rule:writing-tests]` writing-tests:1 -- tests that cannot fail** (AST scanner, changed tests only). Covers pytest and unittest tests in test files and `_test/` directories. Three findings:
  - `writing-tests-1-no-assertion`: nothing in the test, or in a test-side helper or fixture it uses, checks a result. Counts `assert`, `pytest.raises`/`warns`, unittest, mock, numpy and pandas assertions, Hypothesis, `check=True` child processes, warnings turned into errors, common helpers that raise (such as `raise_for_status` and `data_regression.check`), and names containing the words `validate` or `verify`.
  - `writing-tests-1-always-true`: a truthy constant, a non-empty tuple, `x == x`, `x is x`, `x <= x`, `x >= x`, `... or True`, and unittest equivalents. Calls are never treated as identical, `is` compares only plain names, and tests of a class's own equality are left alone.
  - `writing-tests-1-patched-subject`: the test patches a function and calls only that. Any other use of real code in the test, or a replacement that may run the original, means no report.
  Carve-out: `# noqa: writing-tests-1 <reason>` with at least three words. Limits: helpers are matched by name, so an unrelated same-name function that raises counts as a check; a checking helper that lives in production code is not recognised and needs the comment; an autouse fixture counts only in its own file or class; a constructor that itself calls the patched method is not seen; removing the assertion from a shared helper is not charged to unchanged tests that use it; branches the test never reaches and numbers that cannot tell two results apart need the code to run.
- **`[rule:writing-tests]` writing-tests:5 -- untested named exception handlers** (AST scanner, cross-file). Every `except <Class>:` in a production file requires a matching `pytest.raises(<Class>)` / `assertRaises(<Class>)` / `raises(<Class>)` in the sibling test file (namespaced-layout aware). Recognizes `Optional[<Class>]` / `Union[<A>, <B>]` argument shapes, `except* <Class>:` (PEP 654 exception groups), and short-name matches for dotted exception classes. Carve-outs: `# noqa: writing-tests-5 <category>` with a controlled-vocabulary category keyword; test-path exemption for source files.
- **`[rule:writing-releases]` writing-releases:3 -- deprecation message format** (AST scanner). `DeprecationWarning(...)`, `PendingDeprecationWarning(...)`, and `warnings.warn(..., DeprecationWarning)` messages must contain BOTH a version-or-date anchor (`vN.N.N` or `YYYY-MM-DD`) AND a removal-commitment keyword (`remove`, `removed`, `dropped`, `slated for`, `target`, `EOL`). Handles implicit string-literal concatenation.
- **`[rule:siege-utilities]` SU-4c -- no full-suite runner inside a test** (diff scanner, siege-utilities scope). Flags `run_comprehensive_test(` calls on added lines under a `tests/` directory in a `test_*.py` file (the call dispatches the whole suite, so calling it from inside a test re-enters the suite). Comment-stripped before matching; non-test and non-siege code untouched. Reports `siege-utilities-SU4-suite-runner-in-test`. Forward-only on added lines; the whole-tree invariant (`grep -rn "run_comprehensive_test(" tests/` returns zero) is the review-time check.

## What the scanner does NOT cover

- `[rule:writing-code]` writing-code:1 (multi-paragraph docstrings on internal helpers): requires distinguishing public from internal API, which the scanner cannot do mechanically without project-namespace and `__all__` detection.
- `[rule:writing-code]` writing-code:3, :5, :6; `[rule:writing-tests]` writing-tests:2, :4, and writing-tests:1 beyond the three shapes above; `[rule:writing-claims]` writing-claims:1, :3; `[rule:writing-releases]` writing-releases:1, :2: judgment-bound. writing-tests:4 (mock-without-spec), writing-releases:2 (skip-count trending), and writing-claims:3 (unquantified completeness claims) are candidates for mechanization but not currently implemented. These belong in `[skill:code-review]` and (for `[rule:writing-code]` writing-code:5) `[skill:commit]` step 4 (the affected-tests gate). See `_coverage.md` for the per-rule prevention-path noting what tooling would mechanize each judgment row.

A clean scan does not mean clean code. It means the mechanical checks passed. The judgment checks still need a reviewer.

## False positives

The scanner is literal by design. Some legitimate uses will trip rules:

- **writing-prose:3 in test fixtures or rule files that quote the banned words.** `_writing-prose-rules.md` itself lists the words in writing-prose:3; the scanner will report it. Acceptable because the rule file is the one place those words have to appear.
- **writing-prose:3 in this scanner's own regex source** (`scan.sh`'s `ADVERBS_RE` constant). Same reason: the regex defines the rule, so the words have to be in the file.
- **writing-prose:3 and writing-prose:1 in this skill's worked examples below.** Quoted scanner output and example violations include the banned content by design.
- **writing-prose:3 in `_coverage.md`** (the description field for the self-justifying-adverbs failure-mode entry quotes the banned words). Same documented-false-positive class.
- **writing-code:2 in references that point at history on purpose.** A migration note that says "see PR #1234 for the original schema" is technically a history reference. If the reference is load-bearing for the code's behaviour, replace it with the behaviour itself; if it is not, delete it.

There is no override flag in the scanner. Address the violation or accept that it will be reported on every scan.

## Worked examples

### Clean staged diff

```
$ bash skills/detect-ai-fingerprints/scan.sh
clean. scanned: writing-prose:1-4 (stylistic; broader Unicode class), writing-code:2 (history references in code comments), writing-code:4 (Django ORM kwarg validation, same-file models; AST), writing-code:7 (silent error swallowing; AST), writing-code:8 (optional-import callsite guards; AST), writing-code:9 (silently-dropped parameters; AST scoped visitor), writing-code:15 (unbounded blocking I/O; AST), writing-tests:1 (changed Python tests that cannot fail: no assertion, always-true assertion, patched subject; AST), writing-tests:3 (skip messages must be actionable), writing-tests:5 (untested named exception handlers, cross-file; AST), writing-claims:2 (countable claims need Verified-by trailer), rule citations in messages require Rule-executed evidence (#282), writing-releases:3 (deprecation messages need version+removal-keyword anchors; AST). Not mechanized (judgment-bound): writing-code:1/3/5/6, writing-tests:2/4, writing-tests:1 assertion strength, writing-claims:1/3, writing-releases:1/2.
$ echo $?
0
```

### Dirty staged diff blocking a commit

```
$ bash skills/detect-ai-fingerprints/scan.sh
src/parser.py:42:writing-prose-3-adverb(deliberately):     # We deliberately drop NULLs here

scanned: writing-prose:1-4 (stylistic; broader Unicode class), writing-code:2 (history references in code comments), writing-code:4 (Django ORM kwarg validation, same-file models; AST), writing-code:7 (silent error swallowing; AST), writing-code:8 (optional-import callsite guards; AST), writing-code:9 (silently-dropped parameters; AST scoped visitor), writing-code:15 (unbounded blocking I/O; AST), writing-tests:1 (changed Python tests that cannot fail: no assertion, always-true assertion, patched subject; AST), writing-tests:3 (skip messages must be actionable), writing-tests:5 (untested named exception handlers, cross-file; AST), writing-claims:2 (countable claims need Verified-by trailer), rule citations in messages require Rule-executed evidence (#282), writing-releases:3 (deprecation messages need version+removal-keyword anchors; AST). Not mechanized (judgment-bound): writing-code:1/3/5/6, writing-tests:2/4, writing-tests:1 assertion strength, writing-claims:1/3, writing-releases:1/2.
violations: 1
$ echo $?
1
```

The `[skill:commit]` caller applies the task-scoped acceptance contract above.
An incomplete scan needs diagnosis and a complete result before dependent
publication. A complete non-clean result needs the prescribed independent
per-finding dispositions; it must not be relabeled clean. The review needed to
make those dispositions may proceed, as may unrelated authorized work.

### Scanning a PR before review

```
$ bash skills/detect-ai-fingerprints/scan.sh --pr 43
src/transforms/silver.py:118:writing-prose-1-em-dash: # Cast to StringType -- the FEC IDs need leading zeros
src/transforms/silver.py:118:writing-prose-3-adverb(explicitly):   ...
violations: 2
```

Reviewer addresses these before opening the six-layer human review.

## Implementation notes

The scanner has two layers: `scan.sh` (bash + `grep -oE`) parses unified diffs and message bodies for the prose-side rules; `scan_ast.py` (Python AST) is invoked by `scan.sh` on any changed `.py` files for the code-side rules. Prose/regex checks are added-line and message-body scoped (they read the diff hunks only). AST checks, apart from writing-tests:1, scan the full post-state file for each changed `.py`, so pre-existing violations in a touched file surface alongside newly-added ones. See `scan.sh` and `scan_ast.py` for the sources; both are readable top to bottom.

Lexical diff checks inspect added lines (`+` prefix), not removed or context lines. Apart from writing-tests:1, AST checks inspect whole selected Python files and can report inherited findings. Classify each finding by behavior and caller relevance under the task-scoped acceptance contract; do not infer relevance from line numbers alone.

## Cross-references

- For investigations of earlier rollout wording, see [historical writing-code enforcement summary](references/writing-code-enforcement-history.md). This optional record does not define current scanner coverage.
- The per-act rule files `[rule:writing-prose]`, `[rule:writing-code]`, `[rule:writing-tests]`, `[rule:writing-claims]`, `[rule:writing-releases]` are the rules this skill enforces. Mechanical coverage is enumerated in "What the scanner covers" above; everything else requires `[skill:code-review]` judgment. See `_coverage.md` for the per-rule prevention-path that names what tooling would mechanize each judgment row.
- `[skill:commit]` calls this skill in step 3 and applies the task-scoped acceptance contract above; a non-clean result is not an automatic whole-task stop.
- `[skill:code-review]` calls this skill at the start of the review pass. Findings prefix the six-layer review.

## Attribution

Defers to `[rule:output]`. No AI / agent attribution in scanner output, in commits that follow it, or anywhere else.

The typed adapter disables repository fsmonitor and hooks during scanner Git operations. PR mode rejects repository/worktree transport, credential, URL rewrite and protocol overrides; normal trusted host authentication remains available. Unknown helpers do not gain execution authority from this scanner capability.
