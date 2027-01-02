---
name: testing-frameworks
description: "Which test framework to use for which layer, and how a project declares it. Use when starting a test suite, adding a layer or choosing a runner."
allowed-tools: Read Grep Glob Bash
---

# Testing frameworks

Use what the project already uses. Test quality is in [`writing-tests`](../_writing-tests-rules.md).

## Declaring it

A project names its frameworks in `PROJECT.md`:

```yaml
testing:
  layers:
    - name: backend
      framework: pytest
      test_dir: tests/
      pattern: "test_{stem}.py"
      source: ["src/**/*.py"]
    - name: e2e
      framework: playwright
      test_dir: tests/e2e/
      pattern: "{stem}.spec.ts"
```

## Recommendations

| Ecosystem | Use | Notes |
|---|---|---|
| Python | pytest, with pytest-cov, pytest-mock and hypothesis | `spec=RealClass` on mocks. unittest only in older code; nose is dead |
| Vue, React, anything on Vite | Vitest | Do not mix with Jest in one project |
| Node backend | Jest | Vitest if the project uses Vite |
| Browser, end to end | Playwright | Over Cypress for new work: parallel runs, several origins |
| dbt models | dbt test | Do not add dbt only for its tests |
| Other data quality | Great Expectations, or plain SQL assertions | Whichever the pipeline already has |
| SQL functions | Queries that raise on a wrong result | No framework needed |
| Java | JUnit 5 and Mockito | `@ExtendWith(MockitoExtension.class)`; no JUnit 4 in new code |
| Kotlin | kotest | Property tests built in |
| Scala | ScalaTest with ScalaCheck | |
| Rust | built-in `#[test]`, and proptest | Little direct experience here |

## Which kind of test

- **Contract between systems:** an integration test with the real database or filesystem; end to end if it crosses a network.
- **Many or continuous inputs:** property tests. Good for round trips, parsers, numbers with known invariants, and data shape. Not worth it for plain CRUD, UI rendering or small settings ([`property-testing`](../_property-testing-rules.md)).
- **Everything else:** example tests with named cases.

A good test goes red when the code is undone, reads clearly without opening the code, and survives a refactor that changes no behaviour.
