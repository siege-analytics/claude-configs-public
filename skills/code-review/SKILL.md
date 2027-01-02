---
name: code-review
description: Review a change or a whole codebase for real faults - a diff, your own work, another model's work, or a full audit. Findings help; they never hold work.
allowed-tools: Read Grep Glob Bash
---

# Code review

Find what would hurt someone, prove it, and help get the change out. A review never holds the work.

1. Know what the change is for. Read the diff, then the code around it and its callers.
2. Try to break it. Run the tests and your own small cases.
3. Report each fault with file and line, what goes wrong for whom, and a failing test or reproduction. Suggest the fix as a patch. Say how sure you are.
4. If you found nothing, say so and say what you looked at.

Leave formatting to the formatter. One passing remark on taste is enough.

## Where faults hide

- **Correctness:** edge values, empty input, time zones, off-by-one, two things at once, a retry that repeats an effect.
- **Errors:** swallowed exceptions, a wrong exception class, missing timeouts, half-finished writes.
- **Data:** join fan-out, silent type changes, dropped rows, totals that no longer add up, identifiers losing leading zeros.
- **Geography:** mixed CRS, swapped longitude and latitude, areas measured in degrees, invalid geometry.
- **Security:** injection, secrets in code or logs, missing permission checks, unsafe deserialization.
- **Contracts:** a changed signature, schema or default that callers did not expect; documents left untrue.
- **Tests:** ones that would pass with the change undone.
- **Migrations:** locks on big tables, no way back, old code running beside new.
- **Scope:** the request only half met, or things added that nobody wanted.

When a fault needs deeper grounding, read the matching shelf: [`shelves--clean-code`](../shelves/engineering-principles/clean-code/SKILL.md), [`shelves--design-patterns`](../shelves/engineering-principles/design-patterns/SKILL.md), [`shelves--refactoring-patterns`](../shelves/engineering-principles/refactoring-patterns/SKILL.md), [`shelves--data-intensive`](../shelves/systems-architecture/data-intensive/SKILL.md) for caches, derived data and retries, [`shelves--geospatial`](../shelves/geospatial/SKILL.md) for CRS and geometry.

## Your own work

Read the final diff before opening the pull request and fix what you find. For a risky change, ask another session, or a different model, to read it without telling it what you expect to hear. Carry on meanwhile.

## The whole codebase

Take the list above one line at a time. Search for the pattern, open each hit, and keep only those you can show are real. Report worst first. Fix what you may fix.

On GitHub, post comments on the pull request itself, where its author will see them.
