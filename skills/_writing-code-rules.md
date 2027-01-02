---
description: How production code is written - brevity, verified symbols, errors that surface, honest signatures, visible side effects, timeouts and finished migrations.
---

# Writing code

Numbers are stable because the scanner reports them. A missing number was retired.

**writing-code:1. Short docstrings.** One line by default. Longer only for public functions other projects use.

**writing-code:2. No history in comments.** No pull request, sprint or issue numbers. Describe behaviour.

**writing-code:3. No speculative abstractions.** A helper, base class or setting arrives with its second caller.

**writing-code:4. Check that a symbol exists.** Read the real signature before calling or documenting it. Do not describe planned behaviour as current.

**writing-code:5. Exercise real dependencies before saying integration works.** A mock that was called proves nothing about the service. If the service cannot be reached, write the code anyway and say what is untested.

**writing-code:6. Keep documents true.** When public behaviour changes, search the documents for its name and fix them in the same change.

**writing-code:7. Do not swallow errors.** A handler re-raises, returns a failure the caller can see and the docstring states, or does best-effort cleanup that affects nothing else. Never `except: pass`, a silent `continue`, or a logged error followed by an undocumented `None`. Check that the class you catch is the one really raised; client and server libraries often differ (Spark Connect raises different classes from local Spark).

**writing-code:8. Check optional imports before use.** Code that uses an optionally imported module first tests its availability flag and raises an error naming the package and how to install it. A private helper may rely on its caller if its docstring says so. The scanner recognises flags set in `try`, `except` and `else`, dotted modules, and one flag for several imports; it misses annotated flags, star imports, nested `try` and imports under `if`.

**writing-code:9. Use every parameter.** Or raise `NotImplementedError` naming the unsupported value, or say in the base class that it has no effect, or pass it on.

**writing-code:10. Lists of supported things are true.** Everything a validator accepts works in every implementation behind it.

**writing-code:11. Side effects leave a sign.** Return something useful or log one INFO line saying what was written, sent or skipped.

**writing-code:12. Import once** at the top of the module.

**writing-code:13. One way to fail.** A function, and its sibling functions, either raise or return a documented failure, not both.

**writing-code:14. Decide by looking, not by catching.** When the input shows which path is right, test the input instead of trying one and catching the error.

**writing-code:15. Every blocking call has a timeout.** Subprocess, HTTP, sockets and database connections: 30 seconds unless you know better, 10 for SQLite. `timeout=None` needs a comment naming what bounds it instead.

**writing-code:16. Finish migrations.** After a rename or move, a search for the old path finds nothing in code, tests, documents or settings. If a compatibility shim stays, its warning names the version that removes it, and the code still using it is listed in one place.

**writing-code:19. No bare TODO.** Fix it, or write down what is missing and why.
