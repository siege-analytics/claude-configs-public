---
description: Always-on. Test-writing discipline. Tests must exercise the production code, not the mock setup; mocks must use real exception classes and real-shape fixtures; skip messages must name how to unskip; no cargo-culted copy-modify across similar targets. Code-writing rules live in `_writing-code-rules.md`; claim-grounding lives in `_writing-claims-rules.md`.
---

# Writing Tests

These rules apply whenever the agent writes a test or a test fixture. Tests fail in distinctive ways: theater (the mock asserts itself was called), cargo-cult (the same test shape pasted across modules whose public surfaces differ), shape-correct stubs that hide real exception classes, skips that the project quietly accepts forever. The rules name the failure modes and bar them.

For test-runner enforcement (the affected-tests gate, which actually runs the tests before allowing a commit) see `[skill:commit]` step 4. For mechanical scanning of test files for stylistic fingerprints, see `[skill:detect-ai-fingerprints]`.

## The test-writing rules

**writing-tests:1. Tests must fail if the production behaviour breaks, and tests must import the module they claim to test.**

Before merging any test, ask: "If I reverted the implementation, would this test go red?" If the answer is no or unsure, the test verifies the mock setup, not the code. Delete or rewrite.

Necessary condition: tests must import the module they claim to test. A test that re-implements the production algorithm in the test body is theater regardless of what it asserts. Check at PR time: grep for `from <project-namespace>` in any `test_*.py` file claiming to cover production code.

Mechanical, in part: `[skill:detect-ai-fingerprints]` blocks a changed Python test with no assertion, an always-true assertion, or a patch over the function it then calls (see missing_assertions, tautology_assert and patched_subject below). It reads the source without running it. It cannot tell whether an assertion is reached or would notice a wrong result; breaking the code and watching the test fail is still the way to show that.

**Retroactive-fix corollary (v2.3.1).** When a Tier-3 rule is applied retroactively to landed code, tests that asserted the now-banned behaviour fail and must be updated, not deleted. The author's writing-tests:1 check ("would this go red on revert?") passed at original-author time because the test was designed for the now-banned implementation; correctness against the implementation does not equal correctness against the rule. Author-time correctness != rule-time correctness; rules win on conflict.

The fix-exercise commit that touches such a test must (a) rename the test to reflect the corrected assertion (`test_returns_none_on_exception` -> `test_propagates_transport_errors_instead_of_swallowing`); (b) cite the rule that drove the test change in the test docstring or commit message body, so the audit trail shows test-vs-rule resolution explicitly; (c) NOT delete the test outright. The test's intent ("behaviour X happens") becomes "rule-compliant behaviour X' happens" at the same coverage level.

**Test tracking.** Confirm each intended new test is tracked before publication, for example with `git ls-files --error-unmatch -- <path>`. If an ignore rule hides an owned test, inspect that rule with `git check-ignore -v -- <path>`, then stage the exact intended file with `git add -f -- <path>` or add an appropriate repository exception. Keep unrelated global settings intact and do not force-add broad paths. A local pass does not prove the test will be published; the existing test-tracking guard remains binding.

**Git fixture isolation.** `git -C` does not neutralize inherited `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE` or Git configuration injection. Isolate the Git environment used by a temporary fixture and check that a hostile inherited context cannot change the caller's repository. This isolation applies to the fixture, not to clearing a real task's operational context to force its checks to pass.

**writing-tests:2. No cargo-culted patterns across modules.**

When writing tests for multiple similar targets (five API connectors, three storage backends), do not copy-modify the same shape across them. Look at each target's actual public surface and write tests that exercise its specific behaviour. The Vista Social retry logic deserves retry tests; the Snowflake connector does not need fake retry tests just because Vista Social had them.

This rule applies primarily to writing tests but also applies to writing modules with similar shapes. When the failure mode is "production modules with the same scaffolding regardless of what they actually do," see `[rule:writing-code]` for the code-side application of the same discipline.

**writing-tests:3. Skip messages must name the remediation.**

`pytest.skip("X not installed")` is not actionable. `pytest.skip("install X in this interpreter to run, see docs/setup.md")` is. A skip that does not tell the reader what to do to unskip is a skip the project quietly accepts forever. Same for `pytest.xfail`, `unittest.skipIf`, and any conditional `return` that bypasses a test body: name what the reader changes to make the test run.

Mechanical: `[skill:detect-ai-fingerprints]` scans `.py` files for `pytest.skip(...)` family calls whose message lacks an actionable verb plus an identifier-shaped token.

**writing-tests:4. Mock fidelity.**

When mocking an external library (a third-party package on PyPI or equivalent registry, with its own exception hierarchy and response shapes; not `unittest.mock` of stdlib internals):

- Use the library's real exception classes via `from <pkg>.exceptions import X`, not `Exception` reassignment.
- At least one test in the module must use a fixture built from a real response captured from the library (recorded once, committed as JSON), not a hand-rolled stub.
- Every `MagicMock()` and `Mock()` instantiation that stands in for an external-library object must pass either `spec=<RealClass>` (rejects calls to non-existent methods), `spec_set=<RealClass>` (stricter; rejects attribute writes too), or an explicit `# noqa: writing-tests:4-spec` inline comment with a rationale naming why the real class cannot be used.
- **Async surfaces:** when the spec class defines any `async def` method, use `AsyncMock(spec=<RealClass>)` or `create_autospec(<RealClass>, spec_set=True)`. Plain `MagicMock` / `Mock` on a class with async methods is a writing-tests:4 violation -- the mock returns a `MagicMock` where the code expects a coroutine, and the coroutine-shape mismatch typically surfaces as `TypeError: object MagicMock can't be used in 'await' expression` at runtime rather than at test-write time. Grep-verifiable: for any `Mock()` / `MagicMock()` whose spec class has `async def`, replace with `AsyncMock(spec=...)`.

The session's worst case: a Facebook test fed a plain dict where the SDK returns `AbstractObject`. The test read correctly; the mock just was not the real thing, so production-only `AttributeError` did not surface. `MagicMock(spec=AdAccount)` would have caught the divergence.

Forward-only on existing connector tests; new connector tests must comply.

**writing-tests:5. Every `except` block in production code is exercised by a test that forces it to fire.**

The test must induce the exception class the handler catches (via dependency injection, monkeypatching, or a real-but-failing input), then assert on the handler's behaviour: the return value, the re-raised exception, the audit-log entry, the typed-failure result. Smoke tests that exercise only the happy path do not count.

Two-line acceptance check at review time: grep for `except` in the diff; for each match, grep test files in the same PR for a test that either (i) names the same exception class via `pytest.raises(<ExcClass>)`, `assertRaises(<ExcClass>)`, or `with raises(<ExcClass>)`, or (ii) calls a fixture or monkeypatch that the test docstring or fixture body documents as inducing the handler's exception. Naming the exception class is the bar; happy-path tests that incidentally exercise the wrapped call do not count.

Forward-only on existing handlers. New `except` blocks in any PR must comply from day one. Existing untested handlers are eligible for promotion to `LESSONS.md` as discovery surfaces them; bulk-backfilling is out of scope.

Two carve-outs:
(a) `except` in `finally`-cleanup code that is purely best-effort (closes a file, removes a temp directory) where the failure is documented as ignorable in the handler comment.
(b) `except` in `__del__` or signal handlers where induction in a test is not safe.

Both carve-outs require a one-line comment naming why no test exists. Without the comment, the handler counts as untested.

The session's concrete instance: the gazetteer Census backend caught `requests.exceptions.RequestException` and fell back to TIGERWeb, but no test forced the Census request to fail. The fallback shape was assumed correct because the happy path returned the same data shape; in practice the fallback path returned a different schema. Mechanical detection is partial (cross-file evidence; tracked at upstream issue #56 for v1.6.2); judgment-enforced via `[skill:code-review]` until the scanner enhancement lands. Pairs with `[rule:writing-code]` writing-code:7 (silent error swallowing): writing-code:7 requires a defined handler shape; writing-tests:5 requires a test that proves the handler does what the shape claims.

**writing-tests:6. Inspection tests are acceptable for inspection-detectable bugs only; behavioral bugs need behavior tests.**

A source-grep regression test (e.g. `inspect.getsource(fn)` or a file-text read followed by `assert pattern in src`) satisfies writing-tests:1 (goes red on revert) but only when the bug under test is itself inspection-detectable: a missing import, a wrong decorator name, a deleted line, a removed conditional. For behavioral bugs (wrong return value, silent exception swallowing, logic error, schema mismatch), inspection tests are insufficient -- they assert the code LOOKS a certain way, not that it BEHAVES a certain way. The test must exercise the code path under realistic conditions.

Two practical corollaries from the failure cases that drove this rule:

(a) **Inspection-based source-greps must strip comments before matching when the production code might contain explanatory comments quoting the pre-fix shape.** Comments that document "pre-fix this was X" routinely false-positive `assert X not in src` checks. Either strip comments in the test (`line.split("#", 1)[0]`) or use AST-based introspection. Concretely: a test for the post-fix `os.environ["X"]` shape must not match the comment `# pre-fix used os.environ.get("X", "")` as a violation.

(b) **`inspect.getsource(decorated_fn)` returns the decorator's wrapper closure, not the decorated function.** Tests that assert on the source of a `@api_view`, `@click.command`, `@pytest.fixture` -decorated function (or any decorator that returns a closure) will read the wrapper's `def view(request, *args, **kwargs): self.dispatch(...)`, not the function the test author intended. Read the file as text instead; or call `inspect.unwrap(fn)` first when the decorator preserves `__wrapped__`.

Forward-only. Existing inspection tests are eligible for promotion to behavior tests when the surrounding code is next touched; bulk-rewriting is out of scope.

The session's concrete instances: two PRs in the same session shipped source-grep tests that read DRF decorator wrappers instead of the decorated functions (PR #122 boundary_detail decorator; PR #153 helper-call assertions). Both had to be rewritten to read the file as text. A third PR (#157) shipped a source-grep that matched its own explanatory comment in the production file; rewritten with comment-stripping.

**writing-tests:7. Every acceptance criterion names a falsifying observable and a test tool from the touched layer's `assertion_tools`.**

Prose acceptance criteria without a paired `Falsifiable-by:` clause and a named tool are not acceptance criteria -- they are wishes. An AC of "search returns paginated results" is unactionable until it becomes "AC1: search returns paginated results. Falsifiable-by: request page 2 with a distinct cursor value; assert the returned cursor differs from page 1. Tool: playwright." The Falsifiable-by clause states an observation that would prove the criterion false; the tool names what runs the observation. Both must be present per AC.

The tool must be drawn from the touched layer's `assertion_tools` list in `PROJECT.md`'s `testing.layers` schema (see `[rule:testing-frameworks]` testing-frameworks:1 for the schema shape and its `assertion_tools` extension). Free-form tool names ("some test," "manual QA," "the CI") do not count: the discipline requires the tool be one the project has already declared it uses for that layer, so the ticket links to real infrastructure rather than an aspiration. If the touched layer has no `assertion_tools` declared, the ticket is invalid until `PROJECT.md` is updated -- the ticket-writing act surfaces the schema gap rather than papering over it.

Same-turn evidence discipline applies at ticket-close time, not ticket-open time: the person closing the ticket runs the falsifying tool against the merged code and pastes the output. This is the `[rule:writing-claims]` writing-claims:2 shape ("countable claims require same-turn evidence") applied to acceptance-criterion closure -- the tool's output is the evidence, and the tool is named at open-time precisely so there's no ambiguity about what evidence would count.

Multi-layer work (per `[skill:ticket-decomposition]`) means multiple `assertion_tools` -- one per touched layer. The decomposition table on the parent epic names the tool per child ticket, and each child ticket's ACs use only tools from its own layer's list.

**Composes with `[rule:testing-frameworks]` testing-frameworks:1** (which defines the `testing.layers` schema this rule reads from) and **`[skill:ticket-decomposition]`** (which is where the tool per layer gets selected). Composes with **`[rule:writing-claims]` writing-claims:2** at ticket-close: the paired Falsifiable-by + tool is the same-turn-evidence contract, deferred to close-time.

Enforcement: judgment-enforced via `[skill:code-review]` at v1 (reviewer checks each AC has Falsifiable-by + a valid tool from PROJECT.md). Mechanical enforcement candidate for a follow-up: a ticket-body scanner that grepped for `AC\d+` lines and required a matching `Falsifiable-by:` + `Tool:` pair within N lines, cross-referenced against the repo's PROJECT.md `assertion_tools` for the touched layer.

**writing-tests:8. Behaviour changes to a shared function are provenance-verified and caller-covered.**

When a change alters the BEHAVIOUR of a shared function -- adds a guard or early-return, changes a return shape, or otherwise changes what existing callers observe -- a local "tests pass" is not trustworthy until two checks hold. This rule is scoped to behaviour changes on functions with existing callers; it does not tax trivial or purely additive test edits.

(a) **Provenance.** Confirm the test run loaded the EDITED source, not a shadow of it. Run `python -c "import <pkg>.<mod> as m; print(m.__file__)"` and verify the path is the tree you edited, or `pip install -e .` in the working checkout. An editable install can shadow a checked-out worktree: `import <pkg>` resolves to the install location (often the main clone), so a test run in a detached worktree exercises code WITHOUT your change and passes falsely. The `[skill:self-review]` Peer-review section records the `__file__` path (or the reinstall) as evidence.

**Worktree-isolation interaction.** Worktree isolation is the recommended way to get parallel safety (spawn-protocol universal-check #12b): separate worktrees avoid stash collisions and branch drift. That same isolation is what creates the shadow -- the worktree has your edit on disk, but the editable install still points at the main clone, so the import never sees it. A reader who isolates for parallel safety MUST still run the `__file__` check. This is a concrete instance of the general trap in `feedback_reproduce_loaded_package_state` (reproduce the loaded-package state before trusting a pass); the worktree/editable-install case is that trap at a specific seam.

(b) **Caller coverage.** A guard / early-return / return-shape change to a function with existing callers requires running the EXISTING caller tests, not only the new test. Enumerate them with `grep -rn "<symbol>" tests/` and run those. A new test that exercises only the new behaviour does not prove the change left existing callers intact.

The session's concrete instance: the #1345 `run_test_suite` re-entrancy guard passed its new test in a detached worktree and landed, then CI reddened because the guard broke an existing caller test (`test_testing_runner.py::test_successful_run`). Both checks would have caught it before push: the `__file__` line would have shown the worktree test ran against the main clone, and running the existing caller test would have shown the break.

Forward-only; scoped to behaviour changes on shared functions. Enforcement: judgment-enforced via `[skill:self-review]` at v1 (the Peer-review section shows the `__file__` provenance line and the existing-caller-test run for such changes), matching how writing-code:7/:15 were introduced. Mechanical AST / `[skill:detect-ai-fingerprints]` detection (a guard-added-to-a-tested-function heuristic) is a follow-up candidate, tracked separately. Composes with `[rule:verify-before-execute]` (evidence must come from the edited source, not a shadow of it) and writing-tests:1 (a test that passes against unchanged code is not a test of the change).

## Structural test smells

Named patterns that signal a weak test. Each states how it is enforced:

- **block**: `[skill:detect-ai-fingerprints]` reports it with exit 1, and the
  installed `git push` hook and this repository's CI stop on it. It applies to Python
  tests the change adds or edits, never to untouched ones. Only
  missing_assertions, tautology_assert and patched_subject block.
- **review only**: no automated check exists. The commands shown are manual
  aids for the reviewer, and nothing runs them for you.

A test that breaks a blocking check for a good reason says so in a comment on
or directly above the flagged line, or anywhere in the test for
missing_assertions and patched_subject. The reason needs three or more words; a
bare `noqa` is still reported.

```python
def test_empty_input_is_accepted():  # noqa: writing-tests-1 an empty list must not raise
    total([])
```

**sleepy_test** -- test contains `time.sleep()` or `asyncio.sleep()`.
Sleeping in tests masks timing-dependent failures and slows the suite.

```bash
# Detection
git grep -n 'time\.sleep\|asyncio\.sleep' -- "test_*.py" "*_test.py"
```

Enforcement: review only. Remediation: use polling with a timeout, or mock the
time-dependent component. If the sleep is genuinely required (hardware
test, rate-limit compliance), add a `# sleepy_test: <reason>` comment.

**conditional_test_logic** -- test body contains `if`, `for`, or `while`
that controls which assertions run. Tests with conditional logic test
different things depending on state, making failures non-reproducible.

```bash
# Detection (grep approximation; AST check is more precise)
git grep -n '^\s*if \|^\s*for \|^\s*while ' -- "test_*.py" "*_test.py" | grep -v 'def \|#\|import'
```

Enforcement: review only. Remediation: split into multiple test cases, one per
branch. Use `@pytest.mark.parametrize` for data-driven variation.
Exception: fixture setup loops and context managers in test setup are
acceptable.

**missing_assertions** -- a test with nothing that checks a result: no
`assert`, `pytest.raises`/`warns`, unittest or mock assertion, numpy or pandas
testing helper, Hypothesis property, or helper that asserts. Such a test fails
only if the code raises.

Enforcement: block (`writing-tests-1-no-assertion`). Helpers are followed
through the same file, other test files and `conftest.py`. A name containing
`assert`, `validate` or `verify` counts as a check, so a test that ignores a
returned verdict is missed. A checking helper in production code is not
recognised. Remediation: assert the
expected result, or give the reason as above when not raising is the point.

**giant_test** -- test function exceeds 50 lines (excluding blank
lines and comments). Long tests obscure what is being tested and make
failures harder to diagnose.

```bash
# Detection (approximate line count per test function)
git grep -n '^def test_' -- "test_*.py" "*_test.py"
# Manual check: count lines between consecutive test function definitions
```

Enforcement: review only. Remediation: extract setup into fixtures, split into
focused test cases. Each test should verify one behavior.

**mock_heavy** -- test file has more `Mock()` or `MagicMock()`
instantiations than `assert` statements. When mocks outnumber
assertions, the test is testing the mock setup, not production code.

```bash
# Detection
for f in $(git diff --name-only HEAD~1 | grep 'test_.*\.py$'); do
  MOCKS=$(grep -c 'Mock()\|MagicMock(' "$f" 2>/dev/null || echo 0)
  ASSERTS=$(grep -c 'assert\|raises' "$f" 2>/dev/null || echo 0)
  if [ "$MOCKS" -gt "$ASSERTS" ]; then
    echo "$f: $MOCKS mocks vs $ASSERTS assertions"
  fi
done
```

Enforcement: review only. Remediation: reduce mocking by using real objects,
fixtures from recorded responses (writing-tests:4), or dependency
injection. Complements writing-tests:4 (mock fidelity).

**shared_mutable_state** -- test module uses module-level mutable
variables (`list`, `dict`, `set` defined outside functions/classes)
that tests read and write. Shared mutable state causes test ordering
dependencies and non-deterministic failures.

```bash
# Detection (approximate -- flags module-level assignments to mutable types)
git grep -n '^\w.*= \[\]\|^\w.*= {}\|^\w.*= set()' -- "test_*.py" "*_test.py"
```

Enforcement: review only. Remediation: move shared state into fixtures with
appropriate scope (`function` for isolation, `session` only when
truly read-only). Use `copy.deepcopy()` in fixtures that return
mutable data.

**tautology_assert** -- an assertion that is true by construction, so no change
to the code can fail it: `assert True`, `assert (x, "message")`, `assert 1 == 1`,
`assert x == x`, `assert x is x`, `assert x or True`, and the unittest forms
such as `self.assertEqual(x, x)`. Unlike missing_assertions, the test has an
assertion; it just never fails.

Enforcement: block (`writing-tests-1-always-true`). `x == x` is not reported
when the test is about equality itself: its name says so, or it also compares
`x` with something else. Other trivially true shapes, such as `len(x) >= 0` or
`isinstance(x, type(x))`, are review only. Remediation: assert the observed
value, the exception type or the emitted record, or delete the test.

**patched_subject** -- the test patches a function and then calls only that
function, so the mock is tested and the real code never runs.

```python
with patch.object(client, "fetch", return_value=3):
    assert client.fetch("x") == 3
```

Enforcement: block (`writing-tests-1-patched-subject`). Patching a collaborator
is normal, including one in the same module, so a test that calls anything else
is not reported. That also misses a patched subject reached through another
function. Remediation: patch what the function depends on, not the function.

### Cross-references to writing-tests rules

| Smell | Complements | Relationship |
|-------|-------------|--------------|
| missing_assertions | writing-tests:1 | Tests that cannot fail cannot go red on revert |
| mock_heavy | writing-tests:4 | Mock-dominated tests verify setup, not behavior |
| conditional_test_logic | writing-tests:2 | Conditional tests are a form of cargo-cult (one shape serving multiple purposes) |
| sleepy_test | writing-tests:5 | Sleeps often mask untested timing-dependent exception paths |
| tautology_assert | writing-tests:1 | The assertion exists but cannot fail |
| patched_subject | writing-tests:1 | Reverting the real function changes nothing, because it never runs |

## Override

These rules are mandatory. No `[test-skip]` override. The rule-7 grep ("test files importing their module under test") and the rule-15 skip-message check land in `[skill:detect-ai-fingerprints]` as mechanical enforcement; the mock-fidelity rule lands as `[skill:code-review]` judgment until project-namespace detection for the mechanical check is built.

## Cross-references

- `[skill:commit]` step 4 (affected-tests gate) is the mechanical enforcement of writing-tests:1: tests covering the touched code must run and pass before the commit lands. See `[rule:writing-code]` writing-code:5 (no hypothetical code) for the rule the gate enforces. Step 4.6 writes `test-gate.json` for push-time verification; see `[rule:testing-frameworks]` testing-frameworks:3.
- `[rule:testing-frameworks]` governs _which_ frameworks to use per architectural layer. Projects declare their frameworks in PROJECT.md; the `test-guard.sh` hook verifies test evidence at push time. See `[skill:testing-frameworks]` for framework recommendations.
- `[rule:writing-code]` writing-code:3 (no speculative abstractions) is the sibling discipline on the code side; helpers and base classes are introduced only when a second caller already exists. The test-side application here covers fixtures.
- `[rule:writing-claims]` rules apply to claims a test makes about coverage ("this test covers all four connectors") and to commit/PR messages that describe what the tests do.
- `[rule:property-testing]` is the sibling discipline for functions whose input domain is large or combinatorial (CRS transforms, geometry operations, aggregations, normalization, serialization round-trips). When example-based tests would require enumerating dozens of cases to feel complete, reach for property tests instead. Property tests complement, not replace, example-based tests. Data-heavy libraries (geo, time-series, DataFrame ops) are especially high-ROI for this pattern.

## Attribution

Defers to `[rule:output]`. No AI / agent attribution in tests, fixtures, commits, or comments.
