---
name: detect-ai-fingerprints
description: "Scan changed text and code for common machine-written habits and mistakes: typography, filler words, swallowed errors, missing timeouts, tests that cannot fail."
allowed-tools: Bash Read
---

# Detect AI fingerprints

A mechanical scan for a few of the writing rules. A clean scan is not a review; a finding is a place to look.

```bash
bash <this-skill-dir>/scan.sh                                  # staged changes
bash <this-skill-dir>/scan.sh --working                        # unstaged changes
bash <this-skill-dir>/scan.sh --pr 43                          # a pull request
bash <this-skill-dir>/scan.sh --changed-tests origin/develop   # only tests that cannot fail
bash <this-skill-dir>/scan.sh --message "text"                 # a message
bash <this-skill-dir>/scan.sh --commit-message-file FILE       # first line is the subject
```

Exit 0 is clean, 1 means findings, 2 means the scan could not finish and says nothing either way. Output is `file:line:rule: excerpt`. `--ignore GLOB` leaves files out.

Text checks read added lines. Code checks read whole changed Python files, so a finding may be older than your change: fix it if it is quick or your change depends on it, otherwise leave it.

## What it finds

| Rule | Finds | Exception |
|---|---|---|
| writing-prose:1 to 4 | Typography, `Why:` blocks, filler adverbs, headings and bullets in commit messages | |
| writing-code:2 | Ticket, sprint and version history in code comments | |
| writing-code:4 | Django ORM keywords that are not fields, for models in the same file | |
| writing-code:7 | Swallowed exceptions | `# noqa: writing-code-7 cleanup` or similar |
| writing-code:8 | Optional imports used without checking their flag | |
| writing-code:9 | Parameters with defaults that are never used | Say so in the docstring |
| writing-code:15 | Blocking calls without a timeout | A comment beside `timeout=None` |
| writing-tests:1 | Changed tests with no assertion, one that is always true, or a patch over what they test | `# noqa: writing-tests-1` and a reason of three words or more |
| writing-tests:3 | Skip messages that do not say how to unskip | |
| writing-tests:5 | `except` branches no test reaches | `# noqa: writing-tests-5 cleanup` or similar |
| writing-releases:3 | Deprecation messages without a removal version or date | |
| SU-4c | The whole siege_utilities suite called from inside a test | |

Limits worth knowing: models from other files are not resolved; helpers that check things are recognised by name; a checking helper in production code is not recognised; removing an assertion from a shared helper is not charged to the tests that use it.

Files that quote the banned words, such as the rules and this scanner, are reported too. That is expected.

Projects can name decorators that consume parameters in `.claude/scanner-config.toml`, under `allow_decorators`.
