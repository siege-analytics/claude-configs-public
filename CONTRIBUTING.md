# Contributing

Work from `develop`, open pull requests against `develop`, and put many related fixes in one. `develop` is promoted to `main`, and only `main` releases.

Read the [rules about rules](skills/_writing-rules-rules.md) first. In short: remove before you add, one home per rule, no paperwork.

## References

Skills and rules point to each other by token, and the build turns tokens into paths:

| Token | Leads to |
|---|---|
| `[skill:NAME]` | that skill's `SKILL.md` |
| `[rule:NAME]` | that rule |
| `[refusal:NAME]` | an entry in the guard's list |

`python3 bin/sync-skill-references.py` converts ordinary links between skills into tokens.

## Check your change

```bash
python3 -m pip install --require-hashes -r requirements-validation.txt
python3 bin/skill-inventory.py  # refresh the catalog of skills
python3 bin/check.py           # everything CI runs
```

`bin/coherence.py` fails when a rule claims a refusal the guard does not have, asks for paperwork, points at something missing, or makes the whole bigger than its ceiling. Ceilings only go down. Raising one is the owner's own decision.

## Adding a skill

See [the skillbuilder skill](skills/skillbuilder/SKILL.md). The frontmatter is checked with a real YAML parser: quote any value that contains a colon and a space.

## Releases

A push to `main` builds, tags and publishes. Versions follow SemVer: major for incompatible changes to names or packages, minor for additions, patch for corrections. Add your change to the `Unreleased` section of the [changelog](CHANGELOG.md).

Afterwards bring `main` back into `develop`, so that the next promotion has it as an ancestor:

```bash
python3 scripts/ci/back-sync-main.py
```
