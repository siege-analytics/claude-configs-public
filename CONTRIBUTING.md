# Contributing

This repo serves two runtimes from one source: Claude Code (with the resolver hook) and Craft Agent (with the skills pane). The dual-output build keeps the source single while emitting layout-appropriate artifacts.

If you're adding a skill or editing one, the only conventions you need to know are below.

## Shared terminology

Use the [shared ontology](wiki/Ontology.md) when defining policy, composition,
host behavior or verification claims. Its canonical source is
`catalog/ontology.json`; the wiki page is generated. Keep this reference on
demand rather than adding it to always-loaded instructions.

New structured contracts should register their semantic fields in
`catalog/ontology-bindings.json`, or supply a binding manifest to
`python3 bin/ontology.py --validate-bindings <path>`. Each binding declares an
artifact, JSON Pointer (with `*` for every child), canonical term ID and JSON
value type. Every wildcard branch must match; missing fields and ambiguous or
deprecated term references fail. A binding annotates existing names without
renaming runtime fields or changing their behavior. The initial checked
surfaces are the resolver manifest and generated Craft enforcement manifest;
other interfaces require explicit adoption through #851.

Use `host-capability` for runtime mechanisms and `procedure-binding` for skill
selection. Distinguish `policy-override`, `skill-replacement` and
`resident-composition`. Name the evidence stage of a verification claim:
configuration validation, artifact verification, runtime observation and
protected acceptance are separate facts.

After changing definitions or bindings, build the referenced artifacts and run:

```sh
python3 bin/build.py --layout both
python3 bin/ontology.py --write
python3 bin/_test/ontology_test.py
python3 bin/ontology.py --check
```

CI checks the registry, opted-in bindings and generated-page freshness. It does
not infer authorization or prove runtime behavior from a label. Relationships
involving `authorization-record`, `authorization-scope` or an `authority`-owned
term must match the explicit validator allowlist: currently only
`authorization-record binds authorization-scope`. That edge and its endpoints
are required. Ownership is maintenance metadata; changing it cannot qualify
another subject or remove protection from the canonical terms. Extending this
boundary requires a reviewed validator change, not a new verb in the registry.
For optional prose feedback, use `python3 bin/ontology.py --lint <path>`; warnings
remain advisory. Consumer-specific names need explicit scoped mappings, with
private operational evidence retained privately. Review an incompatible meaning
as a new term ID and migration rather than silently changing an existing ID.

## Hook installation ownership

Hook installation retires obsolete native-protocol readers only when their
resolved executable belongs to the declared managed `hooks/git` directory.
An absolute operator command is not managed merely because its filename or path
suffix resembles a shipped hook. Source settings and their snippet must agree
on registration multiplicity; duplicate managed event/matcher/command entries
are errors rather than silently collapsed set members.

## The slug-token convention

Skills cross-reference each other by **slug token**, not file path:

```markdown
<!-- YES -- works in both layouts -->
See [skill:code-review] for the review checklist.

<!-- NO -- breaks when the layout changes -->
See [`../../coding/code-review/SKILL.md`](../../coding/code-review/SKILL.md) for the review checklist.
```

Always-on rules files use a parallel form:

```markdown
<!-- YES -->
Defers to [rule:output] for commit-message conventions.

<!-- NO -->
Defers to [`../../_output-rules.md`](../../_output-rules.md).
```

The build expands tokens to layout-appropriate paths. You don't think about whether the link target is two levels up or one.

### When to use which token

| Token | Resolves to | Use for |
|---|---|---|
| `[skill:<slug>]` | `path/to/<slug>/SKILL.md` | Any other skill -- leaves, routers, shelves, books |
| `[rule:<slug>]` | `path/to/_<slug>-rules.md` | Always-on rules at `skills/_*-rules.md` |
| Plain Markdown link | (unchanged) | External URLs, GitHub issues, anything outside the skill tree |

### Forward-looking references

If you want to reference a skill that doesn't exist yet (planned, not built), use the token anyway. The build emits it as `<slug> (planned)` and logs a warning. Once the skill lands, the reference resolves automatically.

## Adding a new skill

1. **Pick a slug** -- lowercase, alphanumeric + hyphens. Globally unique across all categories. Validated by build (collisions = build failure).
2. **Decide nesting** -- slot under the appropriate category (`coding/`, `git-workflow/`, `planning/`, etc.). The build flattens leaves automatically for Craft Agent; routers stay nested.
3. **Write `SKILL.md`** with frontmatter:
   ```yaml
   ---
   name: <slug>
   description: "One-sentence description shown in skills pane and resolver."
   disable-model-invocation: true   # if user-invokable as /slug
   allowed-tools: Read Grep Bash    # tools the skill needs
   ---
   ```
4. **Add an icon** at `<skill-dir>/icon.svg` (optional but recommended for Craft Agent's pane).
5. **Reference other skills** with `[skill:<slug>]`, never paths.
6. **Add a routing entry** to `skills/RESOLVER.template.md` so the resolver dispatches to your skill.
7. **Run the build locally** to validate:
   ```bash
   python3 bin/build.py --check
   ```

## The build

`bin/build.py` produces two outputs:

- **`dist/nested/`** -- mirrors the source layout. Skills live under category folders. The resolver hook works as designed.
- **`dist/flat/`** -- leaf skills move to `skills/<slug>/SKILL.md`. Routers stay at their category root. Craft Agent's skills pane sees every leaf as a slash command.

You can build locally any time:

```bash
python3 bin/build.py              # both layouts
python3 bin/build.py --layout flat
python3 bin/build.py --check      # validate tokens, no output
```

### Validation dependency (PyYAML)

`bin/build.py`, `bin/skill-inventory.py`, and `bin/compose-project.py` validate every packaged `SKILL.md` and `_*-rules.md` frontmatter with a real YAML parser (`bin/frontmatter_validation.py`). PyYAML is a required, pinned dependency, and its hashes are pinned in [`requirements-validation.txt`](requirements-validation.txt). If PyYAML is missing, validation **fails closed** with an explicit message. There is no fallback parser and no skip switch.

The supported interpreter is **CPython 3.12**, the version CI validates. The validator is also compatible with 3.9+. For direct build or inventory commands, install the pinned requirement in the interpreter environment:

```bash
python3 -m pip install --require-hashes -r requirements-validation.txt
```

`bin/install.sh` is the pushbutton consumer installer: when PyYAML is missing or mismatched, it creates a temporary virtual environment with Python `venv` or `uv`, installs the hash-pinned dependency, and uses it for that run. It leaves the system Python unchanged and removes the temporary environment on exit. It requires Python and either `venv` support or `uv` (including Craft Agents' bundled executable), plus network access when the dependency must be downloaded. Lower-level commands such as `bin/sync-workspace-hooks.sh` and `bin/build.py --deploy` continue to fail closed unless the selected `python3` already imports the pinned version. You can check that environment with:

```bash
python3 bin/frontmatter_validation.py --check-dependency
```

The validator is self-contained and can be vendored for consumer bundle checks:

```bash
python3 bin/frontmatter_validation.py --kind skill skills/*/SKILL.md
python3 bin/frontmatter_validation.py --kind rule skills/_*-rules.md
```

Skill headers require non-empty string `name` and `description`. Rule headers are optional, but a header that is present must parse, and its `name`/`description`, when present, must be non-empty strings. Duplicate keys are rejected. So are unquoted plain scalars that YAML 1.1 and YAML 1.2 resolve differently (`yes`/`no`/`on`/`off`, dates, `1_000`, `012`, `1:20`). Quote any value containing `: `.

## Sync (don't fight habits)

`bin/sync-skill-references.py` is the canonical reference normalizer. Run it whenever you've written path-form links by habit:

```bash
python3 bin/sync-skill-references.py             # rewrite in place
python3 bin/sync-skill-references.py --dry-run   # preview changes
python3 bin/sync-skill-references.py --check     # exit 1 if any path-form refs found
```

CI runs `--check` on every PR. If it fails, run the script locally and re-push.

## CI

`.github/workflows/build-and-publish.yml` runs:

- **On every PR:** `sync-skill-references.py --check` + `build.py --check`
- **On push to main:** the validate job + publishes `dist/nested/` to `release/nested` branch and `dist/flat/` to `release/flat` branch
- **On source tag push (`vX.Y.Z`):** no build-and-publish run. After a separately published GitHub release, `publish-consumption-tags.yml` may tag already-published `release/nested` and `release/flat` as `vX.Y.Z-nested` / `vX.Y.Z-flat` for consumer pinning; the tag alone does not publish artifacts.

After merging `develop` into `main`, reconcile that resulting `main` commit
back into `develop` through the normal reviewed PR path before the next
promotion. Protected promotion checks require the current `main` commit in the
`develop` ancestry; matching trees alone do not satisfy that ancestry check.
This keeps each later `develop` → `main` promotion eligible for the main-only
release workflow without bypassing branch protection.

Run `python3 scripts/ci/back-sync-main.py` from the canonical repository after
publication. It reuses an existing exact sync PR or opens a source-identical
merge PR against `develop`; normal review and protected checks still apply.
Add `--verify` to check eligibility without creating a branch or PR.
The disposable checkout retains the caller's configured Git hooks. A native
registration bound to the original worktree may reject a new checkout; use
the existing reviewed synchronization procedure in that case.

## How downstream consumes this repo

### Claude Code with the resolver hook (nested layout)

```bash
git subtree pull --prefix .claude/skills \
  https://github.com/siege-analytics/claude-configs-public.git release/nested --squash
```

Or pin to a specific version:

```bash
git subtree pull --prefix .claude/skills \
  https://github.com/siege-analytics/claude-configs-public.git v1.0.0-nested --squash
```

### Craft Agent (flat layout)

```bash
# Sync the workspace skills/ directory from the flat release
TMP=$(mktemp -d)
git clone --depth 1 --branch release/flat \
  https://github.com/siege-analytics/claude-configs-public.git "$TMP/repo"
rsync -a "$TMP/repo/skills/" ~/.craft-agent/workspaces/my-workspace/skills/
rm -rf "$TMP"
```

Or pin to a specific version (`release/flat` → `v1.0.0-flat`).

The local workspace's `UPSTREAM-UPDATE.md` documents the canonical sync flow.

## Releases & versioning

Versions follow [SemVer](https://semver.org/):

- **Major** -- breaking changes to skill discovery, slug taxonomy, frontmatter conventions, or build outputs
- **Minor** -- new skills, new shelves, new always-on rules, additive changes
- **Patch** -- fixes to existing skills, doc corrections

A source tag on `main` does not itself publish artifacts. After the main-push publication and a separately published GitHub release, the consumption-tag workflow can mint matching tags on the already-published release branches:

- `v1.0.0` (source release) → `v1.0.0-nested` and `v1.0.0-flat` (existing release branches)

Pin downstream consumers to a release-branch tag, not the source tag -- the source tag is on `main`, which has the build infrastructure but not the resolved skills.

## Skill design guidelines

When writing a new skill or editing one:

- **One skill = one task or domain.** Don't bundle multiple workflows into a single skill; create a router instead.
- **Description is what the user sees.** It appears in slash-command autocomplete and the skills pane. Make it actionable.
- **Reference other skills by slug.** Never path. The build handles paths.
- **Keep cross-links to a minimum.** Each cross-link is a maintenance edge; only add one if loading the linked skill is genuinely useful in this skill's context.
- **Add edge-case checks** when the skill performs work -- see `[skill:code-review]` §1 for the universal edge-case checklist.
- **No co-author trailers or AI/agent attribution** in commits, PR descriptions, skill body, or anywhere else user-visible. See `[rule:output]`.

## Skill validation

For Craft Agent compatibility, every `SKILL.md` should:

- Have a top-level slug folder under `skills/<category>/<slug>/` (or in the flat output, `skills/<slug>/`)
- Have valid YAML frontmatter with `name` and `description` minimum, as non-empty strings. Quote any value containing `: `.
- Pass `bin/build.py --check`, which runs the real-YAML validator and needs PyYAML (see [Validation dependency](#validation-dependency-pyyaml))

You can also use the Craft Agent skill validator:

```python
mcp__session__skill_validate(skillSlug="<slug>")
```

## How rules get promoted into this repo

The `_*-rules.md` files at `skills/_*-rules.md` are **Tier 3** of a three-tier evidence pipeline. Evidence from downstream projects helps identify recurring patterns, but the pipeline is a way to improve confidence and traceability, not a permission gate. A verified production incident, repeated cross-workspace failure, or explicit owner direction can justify a direct Tier 3 repair; do not make the same failure recur in two project repos just to satisfy a promotion threshold.

| Tier | Lives in | Maintained by | Evidence that supports promotion |
|---|---|---|---|
| 1 -- Ledger | `<consumer-repo>/LESSONS.md` | `[skill:lessons-learned]` | Recurrence, a production incident, or a material systemic risk can justify a project rule |
| 2 -- Project rules | `<consumer-repo>/.claude/rules/<topic>.md` | `[skill:distill-lessons]` | Cross-project recurrence is strong promotion evidence; one verified systemic incident or explicit owner direction can justify direct Tier 3 repair |
| **3 -- Org rules (this repo)** | `claude-configs-public/skills/_<topic>-rules.md` | Authorized contributor PR with concise evidence and normal review | Org-wide rules |

`[skill:rules-audit]` checks cross-tier coherence and repairs authorized, well-evidenced gaps; it leaves a worklist only for genuinely unresolved decisions.

### Opening a Tier 3 PR

When you propose adding or amending a rule in any `_*-rules.md` file, the PR description should:

1. **Name the motivating evidence** -- link the issue, incident, observed session behavior, or project lesson that demonstrates the failure. Cite related Tier-1/Tier-2 records when they exist; do not create intermediary tickets or lessons solely to qualify the change.
2. **Explain the scope** -- state why the rule belongs at Tier 3 and what observed failure it prevents. Repeated evidence across projects strengthens the case but is not mandatory when a real incident or explicit owner direction already establishes it.
3. **Resolve conflicts in the same change** -- identify directly overlapping instructions and amend or retire contradictions instead of stacking another rule on top.

The change follows the normal develop → main review and release path. Authorized stewards and contributors may prepare and advance it under the standing role grant; this section does not add a human-only author, approval, or ticket gate. Required branch protection and CI still apply. Ask for an independent review of high-risk changes and carry on.

### Why keep evidence

The rules in `_*-rules.md` get loaded into every session that uses this repo. Evidence keeps rules tied to observed failures and helps us remove rules that do not solve them. Keep the evidence note concise and proportional; do not turn provenance into a prerequisite chain that delays a demonstrated repair.

The reverse pipeline (Tier 3 → Tier 2 → Tier 1) doesn't exist by design: org-wide rules don't flow downstream as new evidence; they apply uniformly. Evidence flows up; rules apply down.

## Definition of Done

This repo's own contributions are subject to the [Definition of Done](skills/_definition-of-done-rules.md) it ships:

1. **Reviewed** -- inspect the cumulative diff; ask for independent review when it is proportionate to risk, and carry on. Resolve substantive bot or reviewer findings; bot availability is not a universal gate.
2. **Edge cases explored** -- for the skill content itself: does it handle absent dependencies, partial state, alternative tools?
3. **Tests** -- for `bin/` scripts, add a smoke test if behavior is non-trivial
4. **Tracking updated** -- link the PR to an existing ticket when one exists and update its status on merge
5. **Work has a traceable reason** -- reference a ticket when available; otherwise cite the authorized request or task. Do not create a ticket solely to satisfy this rule.

The PR-creation skill (`/create-pr` in workspaces using this repo) uses these criteria to decide readiness. A useful draft may open earlier, with missing checks and follow-up stated; required CI still gates merge.
