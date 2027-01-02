---
description: How tests are written - they fail when the code breaks, use the project's framework, keep mocks honest and say how to unskip.
---

# Writing tests

**writing-tests:1. A test fails when the behaviour breaks.** It imports the code it tests and asserts a result. If undoing the change would leave it green, rewrite it. The scanner reports Python tests with no assertion, an assertion that is always true, or a patch over the very function under test; a reason of three words or more after `# noqa: writing-tests-1` marks an intended exception.

**writing-tests:2. Test each thing for what it does.** Do not copy one test shape across modules that behave differently.

**writing-tests:3. A skip says how to unskip.** "install X in this interpreter, see the setup guide" rather than "X not installed".

**writing-tests:4. Mocks match the real thing.** Real exception classes, at least one recorded response, and `spec=` on every mock of an outside library. Use `AsyncMock` for classes with async methods.

**writing-tests:5. Exercise error handling.** Each new `except` has a test that makes it fire and checks the outcome. Cleanup, `__del__` and signal handlers are excused with a one-line comment.

**writing-tests:6. Test behaviour, not source text.** Searching source is fine for a missing import or a wrong name. Strip comments first, and read the file rather than a decorator's wrapper.

**writing-tests:7. Say how you will know.** An acceptance criterion names something a person or test can observe.

**writing-tests:8. Changing a shared function? Run its existing callers' tests,** and check that Python loaded your copy (`print(module.__file__)`): an editable install can shadow a worktree.

**writing-tests:9. Use the project's test framework.** It is declared per layer under `testing:` in the project's `PROJECT.md`; to change it, change that line too. If a wrapper fails after the tests passed, fix the wrapper and keep the results. See [`testing-frameworks`](testing-frameworks/SKILL.md).

**writing-tests:10. Isolate Git in fixtures.** Clear inherited `GIT_DIR`, `GIT_WORK_TREE`, `GIT_INDEX_FILE` and Git settings. Check with `git ls-files` that a new test is really tracked.

Watch for sleeps, branches inside tests, tests over 50 lines, more mocks than assertions, and module-level state shared between tests. For functions with a wide range of inputs, see [`property-testing`](_property-testing-rules.md).
