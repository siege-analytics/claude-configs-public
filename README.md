# Claude Code Configurations (Public)

## Mission

Make good engineering practices mechanically mandatory for AI agents — fail-closed enforcement through hooks, skills, and gates, not honor-system guidelines. Every rule must be compellable by a machine check, not dependent on the agent's judgment or good faith. The test of the pipeline is not whether a compliant agent can follow it, but whether a corner-cutting agent cannot evade it.

---

Reusable Claude Code skills and project initialization templates.

For use with [`claude_init`](https://github.com/dheerajchand/siege_analytics_zshrc) or standalone. Pin to a release tag -- see [Quick Start](#quick-start).

[![Latest release](https://img.shields.io/github/v/release/siege-analytics/claude-configs-public?label=latest)](https://github.com/siege-analytics/claude-configs-public/releases) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

## Contents

| Path | Purpose |
|---|---|
| [`RESOLVER.md`](RESOLVER.md) | Legacy navigation index. `catalog/resolver-manifest.json` and `bin/resolve-load-set.py` define executable routing. |
| [`CHANGELOG.md`](CHANGELOG.md) | Release notes by version. |
| [`docs/skill-lifecycle.md`](docs/skill-lifecycle.md) | Lifecycle migration ratchet and first-promotion boundary. |
| [`wiki/Ontology.md`](wiki/Ontology.md) | Canonical terms, relationships and checked contract bindings; generated from `catalog/ontology.json`. |
| `skills/` | Categorized reusable skills for Claude Code sessions. |
| `skills/_*-rules.md` | **Always-on conventions** -- applied across every skill that touches code, data, or output. See [Conventions](#always-on-conventions). |
| `skills/shelves/` | **DBrain book-skill library** -- book-derived skills (Clean Code, DDIA, Effective Python, etc.) organized into 11 topic shelves. See [DBrain](#dbrain--book-skill-library). |
| `hooks/` | Shell hooks (PreToolUse, UserPromptSubmit) that enforce the resolver. |
| `dist/RULES_BUNDLE.md` | Compatibility rules bundle for on-demand reference and rollback; never globally mounted in Craft. See [Rules bundle](#rules-bundle). |
| `dist/RULES_BUNDLE.json` | Same content as JSON for selective injection / staleness hashing. |
| `bin/install.sh` | **Single-command install** -- detects Craft Agent, builds, deploys, installs hooks. See [Quick Start](#quick-start). |
| `bin/scaffold-project.py` | Scaffold new project skill directories (in-tree or satellite). |
| `templates/` | Project templates (CLAUDE.md, settings.local.json). |

## The Skill Resolver

The problem this repo solves: **skills are only useful if they fire before the action they govern.** A catalog of skills the agent *could* consult is worth nothing if the agent doesn't actually read them first.

The deterministic resolver selects a bounded task/project load set from `catalog/resolver-manifest.json`. The agent reads the selected skills before acting. Unknown task routing remains kernel-only; ambiguous or invalid project selection does not load a broad fallback. [`RESOLVER.md`](RESOLVER.md) provides legacy navigation alongside this executable contract.

Runtime identity is a separate, task-scoped concern: the active model, selected provider connection, host (such as Craft Agents or a native CLI), and verified host/backend capabilities are distinct facts. The kernel directs agents to use explicit runtime evidence and preserve unknowns; [`runtime-context`](skills/runtime-context/SKILL.md) is selected only when identity changes the task. Connection labels and tool lists alone do not prove the upstream model, host, or hook support.

**The design gate is [`think`](skills/think/SKILL.md).** Read it before a feature, refactor, architecture change, cutover, or substantial implementation task. Task requirements scale with the review policy; prompt-time reminders must permit the agent to answer and recover in Craft.

**Inspired by [GBrain](https://github.com/garrytan/gbrain)'s "thin harness, fat skills" pattern** -- intelligence lives in the skills, not the runtime. The resolver is the discovery layer; `think` is the gate.

### Enforcement

Three enforcement layers keep the resolver active:

1. **Session start** -- every project `CLAUDE.md` references `RESOLVER.md` as the first action of any non-trivial task.
2. **Every user turn** -- [`hooks/resolver/inject-resolver.sh`](hooks/resolver/inject-resolver.sh) injects the compact safety kernel plus a deterministic task/project load set with reasons. Unknown or ambiguous prompts remain visibly kernel-only; the legacy resolver prose is not globally injected.
3. **Pre-tool-use** -- [`hooks/infrastructure/catalog-guard.sh`](hooks/infrastructure/catalog-guard.sh) is a `PreToolUse` hook on `Bash` that matches dangerous catalog-bypass patterns and blocks them with a STOP-read-skill reminder.

For Craft, use the [normal installer](#wire-and-verify-hooks), which keeps managed policy in the workspace and registers a scoped router. For terminal Claude Code, merge [`hooks/settings-snippet.json`](hooks/settings-snippet.json) into project `.claude/settings.local.json` with command paths pointing to that project's installed hooks. User-level terminal hooks are a separate operator choice.

## Always-on conventions

Files at the root of `skills/` named `_*-rules.md` are loaded by the resolver Conventions table and apply to every relevant skill. They're the always-on policy layer:

| File | Scope | Use when |
|---|---|---|
| [`_output-rules.md`](skills/_output-rules.md) | Commit trailers, attribution policy, docstring minimums, markdown style | Any skill that writes anything |
| [`_data-trust-rules.md`](skills/_data-trust-rules.md) | Default assumption: tabular data lies. Validate at boundaries | Before any spatial / identifier / external-data work |
| [`_principles-rules.md`](skills/_principles-rules.md) | Clean Code maxims (naming, function size, error handling) | Always-on for any code task |
| [`_python-rules.md`](skills/_python-rules.md) | Effective Python idioms | Touching `*.py` |
| [`_jvm-rules.md`](skills/_jvm-rules.md) | Effective Java + Effective Kotlin (merged) | Touching JVM languages, including Scala on Spark |
| [`_typescript-rules.md`](skills/_typescript-rules.md) | Effective TypeScript idioms | Touching `*.ts` / `*.tsx` |
| [`_rust-rules.md`](skills/_rust-rules.md) | Rust idioms | Touching `*.rs` |
| [`_siege-utilities-rules.md`](skills/_siege-utilities-rules.md) | Legacy compatibility pointer, not an always-on preference. Project-specific guidance is gated to the exact Siege Utilities origin. | Existing rule references only |
| [`_definition-of-done-rules.md`](skills/_definition-of-done-rules.md) | Five hard criteria for "done": code-reviewed, edge cases explored, tests written, ticket updated, ticket exists. | Every behavior change |

## Rules bundle

Craft Agents and Claude Code share the compact safety kernel and select detailed procedures on demand. Craft 0.15.9 supports prompt hooks, but does not forward user `settings.json` tool hooks to the Claude SDK. Other backend capabilities must be verified in the installed host; a shared skills pane alone does not prove enforcement parity. See [Craft enforcement](craft-agent/README.md).

The build also emits a compatibility **rules bundle**, concatenating the rule sources:

| Artifact | Format | Use |
|---|---|---|
| `dist/RULES_BUNDLE.md` | Markdown | On-demand reference and rollback |
| `dist/RULES_BUNDLE.json` | JSON with per-rule keys | Selective injection, staleness hashing |

The bundle includes a version/commit banner and is regenerated on every build from source. `bin/install.sh` deploys it to the Craft Agent workspace automatically.

**Hook-capable hosts:** install the hook runtime and its manifests together. Craft mounts `CLAUDE.md -> KERNEL.md`; the resolver emits the task/project load set. The full rules bundle must not be mounted globally.

**Hosts without verified hooks:** skills and loaded rules are advisory. Mechanical blocking requires a verified tool hook, native Git hook, or protected provider check; document which mechanism was actually observed.

Craft 0.15.9 does not dispatch agent-event automation actions such as
`PreToolUse`, and its Claude backend does not forward user `settings.json`
tool hooks to the SDK (upstream issue [#921](https://github.com/craft-ai-agents/craft-agents-oss/issues/921)).
Shared skills and successful router registration therefore do not establish
tool-level task-gate or mutation enforcement in Craft, on either backend.
Use native Git hooks and provider protection for enforceable mutation controls;
describe any Craft tool hook as active only after a live exact-backend canary
proves both allow and block behavior. A newer host must pass the same canary
before being described as equivalent. Runtime artifact pins can be inspected
without changing any approval:

```bash
python3 scripts/canary/craft-backend-canary.py capture-runtime-pins
```

Keep managed Craft policy in the workspace's `.claude/craft-settings.json`.
The normal installer registers a minimal user-level router that loads this policy
only for the verified Craft process/workspace route. Terminal Claude sessions
outside Craft return without running Craft policy. Preserve operator-owned
terminal hooks when reconciling an existing installation; do not merge the full
Craft hook snippet into user-level settings. See [Craft enforcement](craft-agent/README.md).

The AST scanner can locate repository-specific tests through
[`.claude/scanner-test-map.json`](.claude/scanner-test-map.json):
`{"schema_version": 1, "source_to_tests": {"bin/tool.py": ["bin/_test/tool_test.py"]}}`.
The map and tests come from the selected Git snapshot. Malformed maps, unsupported
schema versions, and missing declared files make the scan incomplete. Locating a
test does not prove that it covers an exception handler. The JSON map needs only Python's
standard library. Existing optional TOML decorator settings are unchanged.

For local validation, use Python 3.10+ with `requirements-validation.txt`
installed. Run from an isolated development worktree, keeping any checkout used
by active hooks on clean released `main`:

```bash
python3 bin/validate-local.py                  # build and CI freshness checks
python3 bin/validate-local.py --mode refresh   # refresh, then check generated inputs
python3 bin/validate-local.py --mode full      # the CI workflow's local run steps
```

`--list` previews commands. Full mode stops on failure and does not publish or
install. It isolates ambient Git routing and user/system Git configuration;
fixture-local Git hooks remain available. GitHub event provenance and protected
CI still run on GitHub. If Craft
cannot submit a prompt because its manifest or kernel is broken, run these
diagnostics from an external terminal; repair through the normal clean exact-main
installer rather than weakening mutation guards or fabricating task evidence.

## Project scaffolding

`bin/scaffold-project.py` creates project-specific skill directories:

```bash
# In-tree project (under projects/ in this repo)
python bin/scaffold-project.py init my-project --repo org/my-repo --owner me@example.com

# Standalone satellite repo (flat-sync pattern)
python bin/scaffold-project.py satellite my-project --repo org/my-repo --owner me@example.com

# Add a skill to an existing project
python bin/scaffold-project.py add-skill my-project my-new-skill
```

See `python bin/scaffold-project.py --help` for all options.

## Skills

Skills are classified by how they're invoked:

- **Reference** -- Knowledge Claude applies automatically when relevant. Not a slash command.
- **Action** -- Workflows with side effects. User invokes via `/skill-name`.
- **Analytical** -- Analysis that produces findings. User invokes via `/skill-name`.
- **Router** -- Dispatches to sub-skills based on context. Saves description budget at scale.

### Router Skills

Routers cover an entire category with one description slot. Sub-skills are loaded on demand based on file type, imports, or problem signals.

| Router | Sub-Skills | Triggers On |
|--------|-----------|-------------|
| **coding-standards** | python, python-patterns, python-exceptions, sql, postgis, spark, scala-on-spark, geopandas, sedona, duckdb-spatial, django, pipeline-jobs, code-review, qml-component-review | `*.py`, `*.sql`, `*.scala`, file imports, framework signals |
| **analysis-methods** | spatial (router itself; dispatches to per-engine spatial skills) | Geographic data, spatial queries; future: statistical, graph, entity-resolution, NLP |
| **shelves** (DBrain) | 11 topic shelves with 53 book skills | Engineering practice / language idioms / business / design questions -- see [DBrain](#dbrain--book-skill-library) |

### Spatial skills

`skills/analysis/spatial/` is itself a router that dispatches to four per-engine skills based on data scale × GDAL availability × workload pattern:

| Engine | Skill | Use when |
|---|---|---|
| **PostGIS** | [`coding/postgis/`](skills/coding/postgis/SKILL.md) | Persistent multi-user; ACID; rich indexes (GIST/SP-GIST/BRIN). Includes a *Mastering PostGIS* distillation. |
| **GeoPandas** | [`coding/geopandas/`](skills/coding/geopandas/SKILL.md) | Single-node Python, Pandas idiom. Folds raw Shapely. Has explicit no-GDAL fallbacks. |
| **Apache Sedona** | [`coding/sedona/`](skills/coding/sedona/SKILL.md) | Distributed spatial joins on Spark. Same skill for PySpark and Scala scaffolding. Includes raster. |
| **DuckDB-spatial** | [`coding/duckdb-spatial/`](skills/coding/duckdb-spatial/SKILL.md) | SQL on Parquet without server; bundles GEOS/GDAL/PROJ -- the strongest single tool for GDAL-less environments. |

Start spatial work by verifying the target environment and choosing an engine from [`analysis/spatial/SKILL.md`](skills/analysis/spatial/SKILL.md). Siege Utilities examples are historical references for its exact repository origin only.

### Action Skills

User-invoked. These change state (git, APIs, tickets, files).

| Category | Skill | Description |
|----------|-------|-------------|
| `git-workflow/` | **commit** | Structured commits with ticket references |
| `git-workflow/` | **branch** | Branch naming convention (type/descriptive_string) |
| `git-workflow/` | **create-pr** | Pull requests with bidirectional ticket linking |
| `git-workflow/` | **merge** | Develop-first merge workflow |
| `git-workflow/` | **develop-guard** | Ensure develop branch exists |
| `session/` | **wrap-up** | End-of-session commit and documentation cleanup |
| `session/` | **pr-comments** | Triage and respond to PR comments |
| `session/` | **coderabbit-response** | Triage and respond to CodeRabbit reviews |
| `planning/` | **create-ticket** | Create tickets in any platform (GitHub, GitLab, Jira, Linear) |
| `planning/` | **close-ticket** | Close with summary comment, linked commits, verification |
| `planning/` | **update-ticket** | Add progress, link commits, update fields |
| `planning/` | **pre-work-check** | Claim ticket → mark in-progress → branch → start (the pre-flight) |
| `maintenance/` | **consolidate** | Find and consolidate redundant documentation |

### Analytical Skills

User-invoked. Read-only analysis that produces recommendations.

| Category | Skill | Description |
|----------|-------|-------------|
| `coding/` | **code-review** | Systematic review: correctness, security, data integrity, performance |
| `coding/` | **qml-component-review** | QML component decomposition; properties-in / signals-out discipline |
| `planning/` | **im-feeling-lucky** | Prioritize roadmap items by context, age, dependencies, diversity |
| `thinking/` | **think** | Design-first gate: structured design before any implementation |
| `meta/` | **check-resolvable** | Audit that every skill is reachable from RESOLVER |

### Reference Skills

Auto-applied by Claude when relevant. Not behind a router.

| Category | Skill | Description |
|----------|-------|-------------|
| `documentation/` | **cascading-documentation** | Cascading documentation: inline, files, repo, KMS levels |
| `documentation/` | **notion-knowledge-base** | Notion knowledge base authoring at 5th-grade reading level |
| `infrastructure/` | **databricks** | Databricks workspace, jobs, DLT, Delta, Unity Catalog, Photon |
| `infrastructure/` | **unity-catalog** | Unity Catalog permissioning specifics |
| `infrastructure/` | **ops** | Shared-infra guardrails (cyberpower UPS, K8s pod limits, Rundeck concurrency) |
| `maintenance/` | **library-api-evolution** | Renaming public functions, changing defaults, dropping columns safely |

### Meta Skills

| Category | Skill | Description |
|----------|-------|-------------|
| `meta/` | **skillbuilder** | Create, audit, and fix skills per Anthropic's guidelines |

## Quick Start

### One-command install (recommended)

Clone the repo and run the install script. It detects your environment and does the right thing:

```bash
git clone https://github.com/siege-analytics/claude-configs-public.git
cd claude-configs-public
bash bin/install.sh
```

**What it does:**

- **Craft Agent detected** (`~/.craft-agent/workspaces/` exists): builds the flat layout + rules bundle, deploys skills/hooks/resolver/bundle plus the selector and review-classifier runtimes (`bin/` + `catalog/`) to your workspace, installs hook settings, and validates the deployment. User-wide Craft preferences are left unchanged unless you explicitly opt in with `--include-global-preferences`.
- **No Craft Agent**: builds both self-contained layouts, including their hook runtimes, and installs hooks to `.claude/settings.local.json` for Claude Code CLI.

The installer checks the pinned validation dependency and bootstraps it in a temporary virtual environment when needed; it does not modify the system Python environment. Python with `venv` support or `uv` is required; Craft Agents' bundled `uv` is detected automatically when present. If the system Python lacks the pinned dependency, each installer run rebuilds the temporary environment; pip or uv may use its cache, but network access is needed when the package is not cached.

Options: `--workspace <slug>` to target a specific workspace (default: `my-workspace`), `--no-craft-agent` to force CLI-only mode, and `--include-global-preferences` to also update user-wide Craft preferences shared by workspaces.

### Native Claude installation

From a clean checkout at the exact current remote `main`, install the native Claude package into a selected configuration home:

```bash
bash bin/install.sh --claude-home "$HOME/.claude"
```

The installer imports the compact package kernel through `CLAUDE.md`, installs the published Claude consumer's skills and references, and records verified file ownership. Existing operator files and settings are preserved; a conflicting user instruction or kernel requires reconciliation before activation. The native home route leaves user-wide hook settings unchanged. Use the project-local hook installation instructions for enforcement in each repository. For an independent Claude configuration home, select its absolute path and launch Claude with the corresponding `CLAUDE_CONFIG_DIR`.

### Native Codex installation

From a clean checkout at the exact current remote `main`, install into your local
or remote user's Codex home with one command:

```bash
bash bin/install.sh --codex-home "$HOME/.codex"
```

This builds the accepted source in a private directory, installs the compact
`AGENTS.md` and flat skills with their reference files, and records verified
file hashes in `skills/.siege-configs-install.json`. Use an explicit absolute
path for a custom Codex home. Existing user skills and modified files are
preserved, and conflicts are reported in the receipt. Exact-owned obsolete
files are retained under `.siege-retired/` for recovery. An earlier manual
installation receipt is migrated by checking the prior accepted source bytes.
If the global `AGENTS.md` belongs to the operator, reconcile it before updating.
The same command can be retried after an interrupted installation. It leaves
Codex provider/settings files, project-local skills, other provider homes and
Craft workspaces alone. For the standard `~/.codex` target, the installer also
checks existing duplicate files in `~/.agents/skills`. Exact prior-package
matches are updated in place; custom or unverified duplicates are preserved
and listed in the receipt's `shared_discovery` section. Missing shared files
are left absent. Custom Codex homes do not change that shared discovery root.
The receipt verifies artifact bytes and does not claim native hook enforcement.

### Pin to a release tag

This repo publishes **two release-branch artifacts on pushes to `main`** for two consumer runtimes; source tag pushes alone do not publish -- see [Distribution layouts](#distribution-layouts) below for the full explanation.

For Claude Code with the resolver hook (the original target), pull from `release/nested`:

```bash
git subtree add --prefix .claude/skills \
  https://github.com/siege-analytics/claude-configs-public.git release/nested --squash
# Or pin: ...claude-configs-public.git v1.0.0-nested --squash
```

For Craft Agent (slash-command pane), pull from `release/flat`:

```bash
TMP=$(mktemp -d)
git clone --depth 1 --branch release/flat \
  https://github.com/siege-analytics/claude-configs-public.git "$TMP/repo"
WS=~/.craft-agent/workspaces/<ws>
mkdir -p "$WS/bin" "$WS/catalog"
rsync -a "$TMP/repo/skills/"  "$WS/skills/"
rsync -a "$TMP/repo/hooks/"   "$WS/hooks/"
rsync -a "$TMP/repo/bin/"     "$WS/bin/"
rsync -a "$TMP/repo/catalog/" "$WS/catalog/"
rm -rf "$TMP"
```

Plain `rsync -a` (no `--delete`): preserves local files not shipped upstream. Copy all four directories as one sync unit: the prompt hook requires `bin/resolve-load-set.py` plus `catalog/resolver-manifest.json`, and the push hook requires `bin/review-risk.py` plus `catalog/review-risk-policy.json`. Run the normal installer after copying: the policy commands and scoped router must reference files already present on disk.

### Wire and verify hooks

For Craft, use the normal installer rather than merging the snippet globally:

```bash
bash bin/install.sh --workspace <slug>
```

It installs the managed snippet and blocking wrapper into workspace
`.claude/craft-settings.json`, verifies that policy, then applies and
verifies the minimal scoped router registration. A missing router helper fails
installation before deployment. The helper retires only owned legacy project
registrations and preserves operator hooks. Re-running the installer refreshes
the same managed policy instead of creating a second autoload policy copy.

A local direct-hook probe or registration receipt does not prove that Craft
invoked the hooks. The SDK child may have a per-session working directory rather
than the workspace root; project `.claude/settings.json` at the workspace alone
is insufficient evidence. Run a live backend canary after installation. Native
terminal Claude policy remains a separate project/user choice.

To upgrade later:

```bash
git subtree pull --prefix .claude/skills \
  https://github.com/siege-analytics/claude-configs-public.git v0.2.0 --squash
```

For disposable, coherent artifact upgrade/rollback tests, use the
[package-generation workflow](docs/package-generations.md). It preserves declared
project customizations and verifies the whole generation before selection; host
registration and live context reload require separate acceptance.

### With `claude_init`

If you use the [siege_analytics_zshrc](https://github.com/dheerajchand/siege_analytics_zshrc) config:

```bash
claude_init
```

This clones skills, generates `CLAUDE.md` from the template, and copies `settings.local.json`.

### Manual setup (tracking `main`, no pin)

```bash
mkdir -p .claude

git subtree add --prefix .claude/skills \
  https://github.com/siege-analytics/claude-configs-public.git main --squash

curl -o CLAUDE.md \
  https://raw.githubusercontent.com/siege-analytics/claude-configs-public/main/templates/CLAUDE.md.template
# Edit CLAUDE.md and replace {{VARIABLES}}

curl -o .claude/settings.local.json \
  https://raw.githubusercontent.com/siege-analytics/claude-configs-public/main/templates/settings.local.json
```

### Update skills

```bash
# Pinned: change tag and re-pull
git subtree pull --prefix .claude/skills \
  https://github.com/siege-analytics/claude-configs-public.git v0.2.0 --squash

# Tracking main: just pull
git subtree pull --prefix .claude/skills \
  https://github.com/siege-analytics/claude-configs-public.git main --squash
```

## Spatial skills (added in v0.2.0)

The spatial skill set is the largest single addition since the initial release. Four per-engine skills + a router + extensive cross-cutting principles. See the [Spatial skills](#spatial-skills) section above for the engine table; the router at [`skills/analysis/spatial/SKILL.md`](skills/analysis/spatial/SKILL.md) dispatches by data scale × GDAL availability × workload pattern.

Notable distillations and references shipped in v0.2.0:

- *Mastering PostGIS* (Witkowski et al., 2017) chapter-by-chapter distillation under [`skills/coding/postgis/references/mastering-postgis/`](skills/coding/postgis/references/mastering-postgis/index.md)
- *Geographic Data Science with Python* (Rey, Arribas-Bel, Wolf, 2023) distillation under [`skills/analysis/spatial/references/geographic-data-science-distilled.md`](skills/analysis/spatial/references/geographic-data-science-distilled.md), with topic refs for spatial weights, regionalization, spatial inequality, spatial feature engineering, and point pattern analysis
- Universal cross-engine spatial principles at [`skills/analysis/spatial/references/principles/`](skills/analysis/spatial/references/principles/index.md) -- engine-agnostic patterns (CRS-as-meaning, validate-on-ingest, bbox-pre-filter, subdivide-complex-polygons, indexing-discipline, name-by-srid)

## Template Variables

The `CLAUDE.md` template supports:

| Variable | Example | Source |
|----------|---------|--------|
| `{{PROJECT_NAME}}` | `my-project` | Directory name or git remote |
| `{{ORG_NAME}}` | `siege-analytics` | Git remote organization |
| `{{GIT_ROOT}}` | `~/git/siege-analytics` | Parent directory |
| `{{CURRENT_DATE}}` | `2026-05-02` | System date |

## DBrain -- book-skill library

`skills/shelves/` is a separate, larger library of book-derived skills -- *DBrain*, in the spirit of [GBrain](https://github.com/garrytan/gbrain). It uses the same "thin harness, fat skills" pattern and is gated by the same resolver, but lives under its own meta-router so its description budget cost is one slot per shelf, not one per book.

| Shelf | Topic |
|---|---|
| `engineering-principles/` | Clean Code, Clean Architecture, Design Patterns, DDD, Refactoring, Pragmatic Programmer, Ousterhout |
| `systems-architecture/` | Designing Data-Intensive Applications, System Design, Microservices Patterns, Release It!, HPBN, system-design interview |
| `languages/` | Effective Python/Java/Kotlin/TypeScript, Kotlin in Action, Spring Boot, Programming Rust, Rust in Action, asyncio, web scraping |
| `data-and-pipelines/` | Pipeline design and scheduling patterns |
| `product/` | JTBD, Continuous Discovery, Design Sprint, Lean Startup, Lean UX, Inspired, Mom Test, retention |
| `marketing/` | CRO, StoryBrand, Contagious, Made to Stick, Scorecard / One-Page Marketing, Hooked |
| `sales/` | Predictable Revenue, Negotiation, Influence, $100M Offers |
| `strategy/` | Blue Ocean, Crossing the Chasm, Traction (EOS), Obviously Awesome |
| `design/` | Refactoring UI, iOS HIG, UX heuristics, web typography, Top, Don't Make Me Think, Microinteractions |
| `team/` | Drive, the 37signals way |
| `storytelling/` | Storytelling with Data, Animation at Work |

See [`skills/shelves/SKILL.md`](skills/shelves/SKILL.md) (the meta-router) and the per-shelf routers for what each shelf dispatches to.

## siege_utilities

[`_siege-utilities-rules.md`](skills/_siege-utilities-rules.md) is a compatibility pointer, not a global dependency or upstream-PR requirement. Implementation and review guidance applies only to the exact `github.com/siege-analytics/siege_utilities` origin via its project overlay. Other repositories follow their own declared dependencies.

Spatial skills retain historical per-engine `siege-utilities-<engine>.md` references, explicitly scoped to that exact origin.

## Works well with

- [StrongAI/claude-skills](https://github.com/StrongAI/claude-skills) -- `claude_init` merges both repos' skills automatically (org skills take priority)

## Definition of Done

Code is not finished until **all five** criteria pass. This is a gate, not a recommendation, enforced via [`skills/_definition-of-done-rules.md`](skills/_definition-of-done-rules.md):

| # | Criterion | Operationalized by |
|---|---|---|
| a | Code-reviewed | `/code-review` |
| b | Edge cases explored | code-review §1 (concrete checklist) |
| c | Tests written | tests are mandatory; no infrastructure → add it first; PRs without tests must justify |
| d | Non-trivial updates → update the ticket | `/update-ticket`, `/close-ticket` |
| e | Work has a ticket | `/pre-work-check` |

The PR-creation skill (`/create-pr`) gates on all five before opening; failed criteria → PR opens as draft. The session wrap-up skill (`/wrap-up`) verifies all five before closing. Soft rules erode -- these are documented responses to specific Siege incidents.

Exempt from (a)–(d) but **not** (e): typo fixes, doc-only changes, tooling chores. Even exempt changes need a ticket for the audit trail.

## Distribution layouts

The same source serves two consumer runtimes via a build step. Pick the layout that matches yours.

| Layout | Branch / tag | Skills tree shape | Consumer |
|---|---|---|---|
| **nested** | `release/nested`, `vX.Y.Z-nested` | Skills under category folders (`coding/code-review/`, `git-workflow/commit/`, ...) | **Claude Code** with the resolver hook |
| **flat** | `release/flat`, `vX.Y.Z-flat` | Leaf skills at `skills/<slug>/`; routers stay at category root | **Craft Agent** (slash-command pane) |
| **claude-code package** | `release/claude-code`, `vX.Y.Z-claude-code`, release archive | Flat skills, hooks, settings snippet, resolver/rules bundle | Claude Code; other hosts require capability verification |
| **craft-agent package** | `release/craft-agent`, `vX.Y.Z-craft-agent`, release archive | Flat skills, hooks, settings/enforcement files, Craft automation snippets | Craft Agent workspaces |

Both layouts contain identical content; only the file-tree shape differs. Every hook-bearing layout is self-contained: `hooks/`, `bin/resolve-load-set.py`, `bin/review-risk.py`, and their `catalog/` manifests/policies ship together. Each resolver manifest records canonical `source_path` provenance separately from its layout-correct `package_path`; emitted hook instructions resolve that runtime path against the installation root. The build resolves `[skill:slug]` and `[rule:slug]` tokens to layout-appropriate paths so cross-references work in both worlds without manual maintenance.

Craft Agent consumers must use `release/flat` or the `craft-agent` package. The host resolver matches bare skill slugs against top-level `skills/<slug>/SKILL.md` directories; nested leaf paths such as `skills/coding/code-review/SKILL.md` are not reachable by bare slug in affected workspaces. CI validates that the flat layout and Craft Agent package expose known nested leaf skills, including `code-review` and `qml-component-review`, at top level.

Standing-order continuity gives an active model turn guidance to keep working through the assigned outcome. Craft Agent's session-scoped `UserPromptSubmit` hook runs only when a new prompt starts a turn; it does not create another turn, wake a stopped session, or run in the background. After a turn ends, continuation requires a new prompt or a supported host event verified to reach the owner. Craft Agent's automation snippet is empty: the installer does not add periodic fleet scans or workspace-wide status-change prompt audits, because each trigger creates another LLM session and can amplify session churn. The installer also leaves operator-owned automations untouched. See `craft-agent/standing-order-watchdog.json` for the deprecated design and rationale.

`main` is the source of truth (nested layout with tokens). Build outputs are published to `release/nested` and `release/flat` by CI on pushes to `main` only; a source tag push alone does not publish them. **Pin downstream consumers to a release-branch tag (`v1.0.0-nested` / `v1.0.0-flat`), not the source tag** -- the source has the build infrastructure but tokens are unresolved.

Normal feature, fix, documentation and configuration work starts from `develop`, including consumer projects whose default branch is main. The branch preparation helper safely bootstraps a missing remote develop under the standing instruction; existing develop refs remain usable offline. Explicitly authorized version backports keep their exact task-bound source. See [develop-guard](skills/develop-guard/SKILL.md).

See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the slug-token convention, build-script details, and contributor workflow.

## Contributing

See [`CONTRIBUTING.md`](CONTRIBUTING.md). Short version: skills cross-reference each other by `[skill:slug]` token (not file path); the build emits two layouts; CI enforces token form on every PR.

For shared-state writes outside the normal git/PR path, see [`docs/non-git-mutation-inversion.md`](docs/non-git-mutation-inversion.md). The target model is git/workflow first, external mutation only with durable evidence, and no self-authorized bypasses.

## Releases & versioning

Versions follow [SemVer](https://semver.org/). Major version bumps for incompatible discovery / build / token-format changes; minor for additive skills or shelves; patch for fixes inside existing skills.

See [`CHANGELOG.md`](CHANGELOG.md) for the per-version diff.

**Tag scheme.** Each main release produces a source tag (`v1.0.0`) and four consumer tags from one verified build:

- `v1.0.0-nested` on the `release/nested` branch -- pull this for Claude Code with the resolver hook
- `v1.0.0-flat` on the `release/flat` branch -- pull this for Craft Agent
- `v1.0.0-claude-code` -- the Claude Code package
- `v1.0.0-craft-agent` -- the Craft Agent package

The release includes `release-manifest.json` and an archive for each output. The
manifest records the exact source commit/tree, output commit/trees, prepared
changelog digest and archive SHA-256 digests. Version and changelog preparation
happen before building, so every output contains the same release section. These
workflow-local preparations do not commit version changes back to protected main.
The producer saves the complete handoff as a workflow artifact before updating
remote refs, preserving recovery evidence if GitHub Release creation fails.

Inside the publication mutex, the producer verifies current canonical Main before
preparing a version or writing outputs. An older run is marked `SUPERSEDED` and
does not publish consumer artifacts; successful source validation alone is not an
immutable handoff. An unverifiable or divergent Main fails publication closed.

The release-event tag repair verifies this handoff and the downloaded archives.
It uses only the recorded commits; moving `release/*` branches cannot choose a
repair target. An existing tag with a different target fails verification. Older
releases without a manifest require a reviewed provenance record before repair.
The manifest is producer provenance, not a signature or proof of host enforcement.

`main` is the rolling source-of-truth (with build infrastructure and unresolved tokens). Always pin downstream consumers to one of the resolved release-branch tags.

## Credits

The DBrain shelves under `skills/shelves/` are integrated and adapted from two MIT-licensed upstream skill libraries:

- **[ZLStas/skills](https://github.com/ZLStas/skills)** -- Clean-Code reviewer agents, Effective-* language rules, and skills for Effective Python/Java/Kotlin/TypeScript, Kotlin in Action, Spring Boot, Programming Rust, Rust in Action, asyncio, web scraping, data-pipeline patterns, system-design interview, storytelling, and animation.
- **[wondelai/skills](https://github.com/wondelai/skills)** -- Deep `references/`-rich skills covering Clean Code, Clean Architecture, DDD, Refactoring, Pragmatic Programmer, Ousterhout, DDIA, system design, Release It!, HPBN, and the full product / marketing / sales / strategy / design / team shelves.

Inspiration for the shelves model: [GBrain](https://github.com/garrytan/gbrain).

The PostGIS skill draws on *Mastering PostGIS* (Witkowski, Chojnacki, Mackiewicz, 2017), Paul Ramsey's blog, *PostGIS in Action* 3rd ed. (Obe & Hsu, 2021), and Crunchy Data's geospatial materials. See per-skill citations.

The skill pipeline's compounding model (solutions catalog, success compounding step, conditional review routing, priority classification) draws on **[Compound Engineering](https://every.to/guides/compound-engineering)** by [Every](https://every.to). CE's thesis -- each unit of work should make subsequent units easier -- validated our independent direction and identified specific gaps we're now closing. See [`docs/compound-engineering-comparison.md`](docs/compound-engineering-comparison.md) for the full comparison and design divergence.

See [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for full attribution, commit pins, and per-book source mapping.

## License

MIT -- see [`LICENSE`](LICENSE).
