---
description: Project-specific rules for siege_utilities. These take precedence over general rules within the siege-utilities scope. Falls back to general rules for anything not described here.
---

# siege-utilities project rules

These rules apply only when working in the `siege-analytics/siege_utilities` repository. They specialize the general rules within this scope. A project rule may narrow or override a general rule only when the override is listed in the table below; otherwise the general rule governs.

## Overrides table

Any project rule that weakens a general rule must be declared here. If a project rule weakens a general rule without an entry in this table, the general rule wins.

| Project rule | General rule weakened | Justification |
|---|---|---|
| *(none yet)* | | |

## Reuse and review-before-implementation

Within this exact repository, before writing a utility-shaped helper (filesystem, HTTP/retry, storage, time, spatial, logging, or Pandas), search the existing `siege_utilities` API first. Prefer existing suitable functions; do not import a utility for a one-line standard-library equivalent. For a generic gap, propose an upstream improvement before adding a local duplicate; for a repo-specific gap, keep it local with a clear boundary.

Fix what a review proves under the task you already have. Inspect affected public function chains (including lazy imports, caches, IO, dependency and CLI surfaces), distinguish contract defects from optional hardening, and cite relevant guidance. Consult data-intensive/geospatial reference shelves only when the changed code warrants them. Add behavior-focused tests and request re-review when the change warrants independent review. Green tests or a review comment do not satisfy unrelated required checks or replace independent review where policy requires it.

## Error handling philosophy

### Rule SU-1: Errors are not data

Functions must not return valid-shaped empty results on failure. The following return values on error paths are bugs, not design choices:

- `return pd.DataFrame()` — lies about "no data found" vs "query failed"
- `return []` or `return {}` — hides structural failures behind empty collections
- `return 0.0` or `return ""` — makes numeric/string callers silently consume garbage
- `return None` without documentation — ambiguous between "not found" and "failed"

**Required:** raise an exception, log a warning/error, or return a documented sentinel that callers can distinguish from success. "Return empty on error" is a bug class, not a per-instance judgment call.

**Three kinds, and how each is found:**

1. **exception type breadth** (automated: `check_broad_except.py`): bare `except:` and `except Exception` handlers. These are caught by the linter.
2. **return value on error** (by reading): narrowed except blocks that still return `[]`, `{}`, `""`, `0.0`, or `None`. The linter passes these because the exception type is specific, but they still violate SU-1. A review scans for `return` statements inside `except` blocks.
3. **non-error paths returning wrong types** (by reading): functions that compute a value but return the wrong thing (e.g., computing `rowcount` then returning an empty DataFrame). These are logic bugs, not error-handling bugs, but they produce the same symptom: the caller cannot distinguish success from failure.

The last two are not lintable, so search for `return []`, `return {}`, `return ""`, `return 0`, `return 0.0`, and `return None` inside except blocks.

### Rule SU-2: Does it do what it says?

If a function's name, docstring, or type signature claims generality, the implementation must match. Specific failure modes:

- Function accepts `crs: Any` but only works for EPSG codes → document the restriction or handle the full domain
- Function says "spatial database" but only works with PostGIS → name it `postgis_*` or handle SpatiaLite/DuckDB-spatial
- `except Exception: pass` anywhere → the function claims to handle all errors but actually discards them
- Function docstring lists N valid values for a parameter but the code only checks a subset — invalid values silently fall through to a default code path
- Return type annotation says `Union[X, Y]` but only X is ever returned

**Required:** either narrow the claim (rename, restrict type signature, document limitations) or widen the implementation. For enumerated parameter values, validate at the top of the function and raise `ValueError` for unrecognized inputs.

### Rule SU-3: No demo exemptions

Code under `examples/`, `notebooks/`, and demo scripts ships with the package. Users copy patterns from these files into their own code. Standards that apply to library code apply to demo code:

- No bare `except: pass`
- No hardcoded credentials or paths
- No silent fallbacks that hide broken dependencies
- Error messages must be actionable ("install X" not "something went wrong")

### Rule SU-4: Coverage invariant

Tests and notebooks are the feedback surface. Code without error-path tests and without notebook coverage is untested speculation that happened to compile.

#### SU-4a: Notebook coverage

The `notebooks/` directory demonstrates library capabilities. When a library function's contract changes (new parameter, changed return type, new exception, removed default), the review must check whether any notebook calls that function.

- If a notebook calls the changed function → update the notebook
- If no notebook calls the changed function → note the gap; this is drift between the library and its documentation surface
- If the change adds a new public module → at least one notebook cell must demonstrate it, including an error-path cell that shows what happens on bad input

Run the `notebook-impact` skill when a public function contract changes, as defined by that skill. Internal implementation changes do not trigger a repository-wide notebook audit.

#### SU-4b: Error-path test coverage

For public functions, test failure behavior changed by the task and boundary conditions relevant to its acceptance criteria. Follow shared `writing-tests:5` for new or changed `except` handlers. For other error-handling changes, exercise the relevant behavior and assert the documented exception, log, sentinel, or recovery result. For provider-based changes, cover the provider states affected by the change (for example a missing provider, raised error, or unexpected response shape). Mocking all dependencies to always succeed does not test changed failure behavior.

Test names and counts are not coverage evidence by themselves. Use focused tests and the project's coverage or branch evidence to show the changed behavior is exercised; do not require one test per syntactic `except` or `raise` site.

#### SU-4c: No full-suite runner inside a test

`run_comprehensive_test()` dispatches the ENTIRE pytest suite. Called from within a test, it re-enters the suite, which runs the test, which re-enters the suite — explosive recursion that wedges or crashes the run. A test file must never call a full-suite runner.

**Invariant:** `grep -rn "run_comprehensive_test(" tests/` returns zero.

**Mechanical test:** `detect-ai-fingerprints` flags any `run_comprehensive_test(` call under a `tests/` directory in a `test_*.py` file (rule tag `siege-utilities-SU4-suite-runner-in-test`), forward-only on added lines; the invariant grep above is the whole-tree check at review time. The library-side mitigation (a re-entrancy guard inside the function when `PYTEST_CURRENT_TEST` is set) is tracked separately in the siege_utilities repo.

### Rule SU-5: Parse verification for batch changes

When a change touches more than 3 files (batch refactors, sweeps, linter-driven fixes), check that every modified `.py` file parses:

```python
python3 -c "import ast; ast.parse(open('path/to/file.py').read())"
```

**Required:** for any PR touching >3 files, check before committing that every modified `.py` file parses. A batch change that introduces a SyntaxError is worse than the problem it was fixing.

## Branch and merge conventions

- All work branches from `develop`, PRs target `develop`
- `main` is downstream of `develop` — never merge unblessed work directly to `main`
- If CI cannot start because of billing, diagnose and escalate to the operator; this overlay does not authorize `--admin`, protected-check bypass, or a standing exception. Normal required-check gates remain in force.

## Review

[`siege-utilities--review`](siege-utilities--review/SKILL.md) lists what to look for here. Ask for a review and carry on.
