# Contributing a Project

This directory holds **project-specific** rules and skills that supplement the general set published in `skills/`. Project content is owned by a single repository, scoped to that repository, and prefix-flattened at publish time so the flat slug fully encodes the project namespace.

## File layout

```
projects/
  <project-slug>/
    PROJECT.md              # Manifest (frontmatter + key invariants prose)
    _rules.md               # Project-specific rules + Overrides table
    skills/
      <skill-name>/
        SKILL.md            # Project-specific skill
        [supporting files]
```

A project's slug must be lowercase, hyphen-separated, and **must not contain `--`** (the project separator).

## Prefix-flatten convention

When `bin/build.py` produces `dist/{nested,flat}/`, project content is published using a `--` separator that prefixes the project slug onto every skill and rule. This gives every project a unique, addressable namespace in the flat catalog with no implicit shadowing.

| Source | Flat publish path | Resolver token |
|---|---|---|
| `projects/siege-utilities/skills/review/SKILL.md` | `siege-utilities--review/SKILL.md` | `[skill:siege-utilities--review]` |
| `projects/siege-utilities/_rules.md` | `_siege-utilities--rules.md` | `[rule:siege-utilities-]` |
| `projects/siege-utilities/PROJECT.md` | `projects/siege-utilities/PROJECT.md` (verbatim) | — (not routing) |

Project skills land at the same depth as general flat skills (`skills/<slug>/`), so downstream consumers honoring the depth-2 catalog convention see them automatically.

## PROJECT.md frontmatter

Required:

```yaml
---
name: <human-readable name>
description: <one-paragraph what the project is>
repo: <github org/repo, e.g. siege-analytics/siege_utilities>
scope:
  - <glob pattern>     # documentary: which subpaths this project's skills typically fire on
  - <glob pattern>
owners:
  - <email>
---
```

Optional:

- `status: active | archived | retired` — defaults to `active`. `archived` keeps the project visible in the resolver catalog but routing entries are dormant; `retired` means the directory should be removed (kept here only during transition).
- `retired_at: YYYY-MM-DD`, `successor: <project-slug>` — for archived/retired projects, documents when and what replaced it.

Below the frontmatter, narrate the project's strategic goal, key invariants, and anything a contributor needs to know to author skills/rules consistent with the project's standards.

## `_rules.md` structure

Required sections:

1. **Overrides table.** Lists every project rule that weakens a general rule, with justification. May be empty (`*(none yet)*`). An undeclared weakening is void — the general rule wins.
2. **Project rules.** Each rule numbered with a stable identifier (e.g., `SU-1`, `SU-2`) so downstream skills can cite them precisely.
3. **Branch/merge conventions** for the project repo, if they differ from general practice.
4. **What to look for in a review** of this project.

## SKILL.md frontmatter for project skills

Same shape as general skills (`name`, `description`, optional `disable-model-invocation`, `user-invocable`, `allowed-tools`, `globs`). At build time the publisher injects:

```yaml
project: <project-slug>
```

so the runtime can introspect provenance without parsing the slug. Don't write `project:` by hand — it's added at publish time and any pre-existing value is preserved.

## Routing

Add the project and its routes to `projects` in `catalog/resolver-manifest.json`. They load only when the repository matches exactly.

## Cross-references within a project

If a project skill references a sibling project skill or its project rules, use the full prefixed slug in the token. The build does not auto-prefix tokens inside project SKILL.md files — be explicit:

```markdown
This skill chains with [skill:siege-utilities--notebook-impact].
The invariants below come from [rule:siege-utilities-].
```

If a project skill references a **general** skill or rule, use the unprefixed slug as normal: `[skill:think]`, `[rule:output]`.

## Enforcement surface

The build script (`bin/build.py`) is the only mechanical enforcement point. It validates some invariants at build time; others are author conventions that the build cannot check. The table below distinguishes the two.

### Build-enforced (fails the build)

| Invariant | Check |
|---|---|
| PROJECT.md has required frontmatter (`name`, `description`, `repo`, `owners`) | `parse_project_manifest()` raises `BuildError` on missing fields |
| `status:` is one of `active`, `archived`, `retired` | `parse_project_manifest()` validates against `VALID_STATUSES` |
| No two projects claim the same `repo:` (even across archived projects) | `validate_project_manifests()` enforces uniqueness |
| Only `active` projects are published to `dist/` | `validate_project_manifests()` partitions by status; archived/retired are excluded |
| Project slug does not contain `--` | `find_project_skills()` raises `BuildError` |
| Skill slug does not contain `--` | `find_project_skills()` raises `BuildError` |
| Project skill flat slug does not collide with a general skill slug | `build_layout()` raises `BuildError` on overlap |
| Project rule flat slug does not collide with a general rule slug | `build_layout()` raises `BuildError` on overlap |
| `[skill:...]` and `[rule:...]` tokens reference existing slugs | Unresolved tokens rendered as `` `<slug>` (planned) `` and listed in forward-looking-references summary (warning, not hard failure) |
| Retired projects without `successor:` field | Warning printed (not hard failure) |
| Nested `SKILL.md` inside a project skill directory | `copy_project_skill_dir()` raises `BuildError` |

## Validation

Run `python3 bin/build.py --check` before opening a PR. The build fails on any build-enforced invariant above. Additionally, it reports forward-looking references (unresolved `[skill:...]` or `[rule:...]` tokens) as warnings.
