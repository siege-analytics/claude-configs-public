---
name: skillbuilder
description: "Create, check and fix skills: when one is worth having, its frontmatter, its limits and how it gets loaded."
allowed-tools: Read Grep Glob Write Edit
---

# Skillbuilder

First look for a skill to change, shorten or delete. A skill earns its place with knowledge the model lacks: a house convention, a trap, a working command. Not with a list of steps anyone would take, and never with paperwork ([`writing-rules`](../_writing-rules-rules.md)).

## Files

```text
skills/<name>/SKILL.md        needed; under 500 lines, and most need far fewer
skills/<name>/references/     optional long tables and examples, linked from SKILL.md
skills/<name>/scripts/        optional helpers
```

## Frontmatter

| Field | Use |
|---|---|
| `name` | Lowercase letters, numbers, hyphens; 64 characters at most |
| `description` | What it does and when to use it, the use first. 250 characters at most: longer is cut in listings |
| `allowed-tools` | Tools it may use without asking |
| `user-invocable: false` | Knowledge the model applies by itself; hidden from the slash menu |
| `disable-model-invocation: true` | Only the user can start it |
| `argument-hint` | Shown when it takes arguments; the body reads them as `$ARGUMENTS` |
| `paths` | Loads only for matching files |
| `context: fork`, `agent`, `model`, `effort` | Run it apart, or with another model |
| `routed-by` | The skill that leads here. Ours, not part of the specification |

An exclamation mark before a command in backticks puts that command's output into the skill when it loads.

## Loading

`catalog/resolver-manifest.json` decides which skills a prompt loads automatically. Add a route with words people really type, and a case in `bin/_test/resolve_load_set_test.py`. Link other skills and rules in this repository with their reference tokens; `bin/build.py` turns them into paths.

In chat, tickets and pull requests write "the merge skill", not the bracketed token: some hosts try to load it. See `docs/skill-token-chat-safety.md`.

## Before you finish

Run `python3 bin/check.py`. If the total grew past its ceiling, remove something; the ceiling is the owner's own to raise. Keep private names, paths and credentials out: this repository is public.
