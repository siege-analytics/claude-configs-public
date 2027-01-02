---
description: Attribution ban, author identity, commit and prose style, docstrings, logging and Markdown for everything that gets written.
---

# Output

## Attribution

**Never add AI or agent attribution, and never add a `Co-Authored-By` line.** Not in code, commits, pull requests, tickets, documents or changelogs. This is the one statement of the rule; everything else defers to it. Set `includeCoAuthoredBy: false` in Craft, and empty `attribution.commit` and `attribution.pr` in Claude Code, so that hosts do not add it.

If one slipped into your own unmerged commits, reword those commits and keep their content. Never rewrite a protected branch or someone else's work for it.

## Author identity

Use the Git identity already configured. In Craft, session labels choose it, through `-c user.name` and `-c user.email`:

| Session label | `user.name` | `user.email` |
|---|---|---|
| _(none)_ | `Craft Agent` | `agents-noreply@craft.do` |
| `dheeraj` | `Dheeraj Chand` | `dheeraj@siegeanalytics.com` |
| `steve` | `Steve Blackmon` | `steve@blackmon.org` |

## Prose

- **writing-prose:1. Plain typing.** No em or en dashes, arrows, curly quotes, ellipsis, middle dot, bullet or non-breaking-space characters (U+2013, U+2014, U+2190, U+2192, U+21D0, U+21D2, U+2018 to U+201D, U+2026, U+00B7, U+2022, U+00A0). Non-breaking spaces are fine in HTML templates and translations.
- **writing-prose:2. No "Why:" or "How to apply:" blocks** in comments or commits. One sentence, or nothing.
- **writing-prose:3. No words that argue for themselves:** deliberately, intentionally, explicitly, fundamentally, essentially, crucially, notably.
- **writing-prose:4. Commit messages are a subject and plain prose.** `type(scope): imperative summary` under 72 characters, where type is feat, fix, refactor, test, docs, chore, perf or revert. The body says why, as briefly as it can, and names the ticket if there is one. No headings and no list of what changed.
- **writing-prose:5. Promise only what something will carry out.** "I'll check later" needs a scheduled wake-up or a running job behind it.

## Code text

- Comments only where the reason is not obvious. Behaviour, never history.
- Public Python functions: one imperative line, then NumPy sections where they help. Say what columns and types a data function returns; for geometry, say the CRS, geometry types and units.
- Annotate public functions with modern syntax: `int | None`, `list[str]`.
- Use the project's logger, with the input that caused the event. Never log secrets or personal data.
- Markdown: do not skip heading levels, give every code block a language, use relative links inside a repository.
