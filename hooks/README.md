# Hooks

Claude Code and native Git hooks that enforce the rules described in the skills.
Hooks are narrow control points: a task-scoped hook may constrain only the
matching task, while branch, destructive-action and other guards enforce their
own specific boundaries. No workspace-wide mutation gate may stop unrelated work.

## Relationship to Skills

Each hook enforces one or more skills. The hook blocks the bad
behavior; the skill explains the correct behavior.

| Hook | Enforces | Blocks |
|------|----------|--------|
| `git/branch-guard.sh` | develop-guard, branch, commit (step 0) | Commits to main, develop, master, staging |
| `git/ticket-required.sh` | commit (ticket enforcement) | Modeled direct literal commits whose explicit message lacks a ticket reference after Git's configured comment cleanup; scissors truncates only when editing. The bounded cat-substitution form is recognized only outside shell quotes. Indeterminate messages, invalid sources, and the known large-multiline limit fail closed. |
| `git/no-attribution.sh` | commit (early attribution check), all CLAUDE.md | Literal commit commands with a `Co-Authored-By` trailer or AI/agent attribution |
| `.githooks/commit-msg` | native Git commit-msg | Any final commit message containing a `Co-Authored-By` trailer, including `git commit -F` and editor messages |
| `git/no-sensitive-files.sh` | commit (sensitive files) | Staging .env, credentials, keys |
| `git/no-broad-staging.sh` | commit (staging patterns) | `git add -A`, `git add .`, `git add --all` |
| `git/self-review.sh` | `skills/self-review/SKILL.md`, `feedback_self_code_review` memory | `git push` and ordinary `gh pr create` when latest commit lacks required review trailers or the source artifact lacks required sections. A main-role PR creation skips this metadata check only when `pr-base-guard.sh` accepts the source route, so the PR can collect review and hosted checks. A merge must be one direct `gh pr merge` invocation per call with a full 40-character `--match-head-commit` SHA; then the hook skips local-`HEAD` metadata validation because its target is the PR's remote head. Exact-head review, required CI, branch protection and queue controls govern merge admission. See skill for the contract. |
| `git/survey-context.sh` | `skills/survey-context/SKILL.md` v2.1 + v2.2 Definition-of-Done | `git push`, `gh pr create`, `gh pr merge` when the pushed diff touches a file listed as the Definition for an entity in the project's `.agents/skills/survey-context/config.md` catalog, OR a file matching the entity doc's optional `**Watched paths:**` glob list, and the corresponding doc page is untouched. Trailer escape: `Doc-Update-Source: <ref>`. Silent skip when the project hasn't adopted the doc layer. BLOCK message distinguishes `[v2.1 definition-file match]` from `[v2.2 watched-path match]`. v2.2 is operator-curated globs (evidence-collection minimal); symbol-based AST detection deferred to v2.3. |
| `git/detect-ai-fingerprints.sh` | `skills/meta/detect-ai-fingerprints/SKILL.md` at push time (v1: commit-body only) | `git push`, `gh pr create`, `gh pr merge` when `scan.sh --message-file` on the latest commit body returns non-zero. Catches em-dashes (U+2014), en-dashes (U+2013), banned adverbs, structured `Why:` / `How to apply:` blocks, headers/bullets in commit bodies, history references, and countable-claim trailers. v1 scope is commit body only; staged-diff / PR-diff scanning would surface historical violations and needs a separate phasing decision. Closes the gap where the scanner existed but no hook called it (#120). |
| `git/decomposition-guard.sh` | `skills/ticket-decomposition/SKILL.md`, `skills/testing-frameworks/SKILL.md` (testing.layers `source:` globs) | **Warns** (V1 non-blocking, always exit 0) on `git push`, `gh pr create`/`merge`, `glab mr create`/`merge` when the pushed diff's touched source files span more than one architectural layer per the project's `testing.layers` `source:` globs in PROJECT.md. Each file maps to exactly one layer (longest-literal-prefix wins); files matching no `source:` glob (tests, docs, config) are layer-neutral and never counted. Override: `[multi-layer-ok: <reason>]` trailer in the latest commit body. Silent no-op when the project declares no `source:` globs. Mechanical backstop for the one-ticket/PR-per-layer doctrine; promotes to a block after the false-positive rate is observed. |
| `write/branch-guard.sh` | git-workflow/develop-guard at write time (not just commit time) | `Write` tool calls to files in a git repo on `main`/`master`/`develop`/`staging`, or in detached HEAD. Carve-outs: session-managed `plans/` and `data/` dirs, `~/.claude/`, `~/.craft-agent/`, files outside any git repo. Composes with `write/write-guard.sh` (path-pattern-based). Closes the git-perimeter coverage gap for silent file mutations that bypass push-time hooks. |
| `bash/destructive-guard.sh` | narrow destructive Bash patterns at PreToolUse | Blocks independently dangerous shapes such as recursive deletion of root/home, force-push to protected branches, hook/signature bypass, world-writable recursion, non-local SQL writes, cloud object deletion, and Kubernetes changes. Routine GitHub/HTTP/resource mutations are not globally denied here; task and action-specific hooks decide them. |
| `bash/task-mutation-guard.sh` | a selected Task's own `think-gate.json` lifecycle and path scope | Enforces only the explicitly bound Task: implementing status, current-session ownership, and that Task's declared scope. No selected Task gate means no workspace-wide stop; unrelated Task gates cannot stop the action. A malformed selected binding fails closed only for that Task. Missing hook context without a selected Task is logged and passed to independent action-specific guards. |
| `bash/coordinator-status-guard.sh` | coordinator status evidence gate (#609) | Blocks `gh issue`, `gh pr`, and matching `gh api` status-transition comments/issue closes without required evidence. Verified own draft review requests and landed mechanical closes can replace invented owner wording (#1218); applicable merge/branch and deploy/UAT/rollout evidence remains required. Also blocks completion claims that still name unresolved blockers, blocked-state updates without an explicit failure reason, future-plan gate comments that substitute promises for evidence, and uninspectable status bodies from stdin, shell expansion, unreadable body files, API payload files, or editor/web-supplied bodies. |
| `agent-comms/spawn-guard.sh` | child-session rule binding and worktree gate (#609, #248, #1724) | Blocks `mcp__session__spawn_session` calls that rely on inherited defaults or omit the child rule contract. Requires explicit allow-all permission, model, `llmConnection`, thinking level, enabled source list, and RULES_BUNDLE/RESOLVER/session-coordination binding in prompt or attachments. Independent review/security/bypass roles or primary assignments require high-or-higher reasoning and non-weak reasoning-capable models. Routine Claude work defaults to Sonnet medium (low/off for simple work); discretionary Opus or high effort requires a concise `Model escalation: <reason>` declaration. Incidental self-review, regression tests, fixing review findings, and relaying an existing verdict do not force a higher tier. Write-capable child sessions in a Git repo must target a separate registered linked worktree, verified from Git metadata rather than prompt phrases or directory naming. Prepare it before spawning and pass its explicit absolute workingDirectory or worktreePath; Craft gives worktreePath precedence when both are present. Sibling paths are valid. Explicit read-only review and existing non-Git work directories retain their existing routes. |
| `write/ticket-propagation-guard.sh` | artifact-to-ticket propagation (#251) | `Write`/`Edit` to `plans/*.md` or `docs/investigations/*.md` when the body contains org-qualified ticket references (`siege-analytics/repo#N`, `electinfo/repo#N`, or full GitHub URLs) but the YAML frontmatter lacks `ticket_refs:` (with entries) or `propagation-deferred: <reason>` (non-empty, non-boolean). Escapes: `scratch-*` filename prefix for exploratory drafts; `propagation-deferred:` with a real reason for workspace-only artifacts. First content-aware Write guard in the stack. |
| `agent-comms/no-slug-form-outbound.sh` | parser-drop guard (LESSON 323a0f5) | `mcp__session__send_agent_message` calls whose body contains `[skill:slug]` or `[rule:slug]` literal forms (host parser silently drops the carrier message). Use the angle-bracket form `[skill:<name>]` instead. |
| `resolver/standing-order-guard.sh` | RESOLVER.md universal check #12 (standing-order continuity) | Injects shift-work directive on every `UserPromptSubmit` when a session-scoped `standing-order.json` exists and `active` is true. Resolution order: explicit env override, signal/session directory, `<workspace>/sessions/<session-id>/` using env or hook input JSON session id, then legacy `<workspace>/standing-order.json`. Ensures standing orders survive loop prompts, stacked messages, and context compaction without cross-session overwrites. Fail-open: silent when no signal file or `active: false`. Craft Agent uses this same-session hook; the package ships no periodic prompt-session watchdog. |
| `resolver/pre-action-guard.sh` | branch skill, commit skill (branch + ticket enforcement in Craft Agent) | Injects branch and ticket warnings on every `UserPromptSubmit` when cwd is a git repo on a protected branch (main, develop, master, staging, etc.) or in detached HEAD. Closes the enforcement gap where PreToolUse hooks (branch-guard, ticket-required) do not fire in Craft Agent sessions. Advisory, not blocking — fires every turn so the directive is present before every action. Fail-open: silent when not in a git repo or on a feature branch. Ref: #261. |
| `resolver/think-gate-guard.sh` | think skill (RESOLVER.md universal check #0) | Reads a session-scoped `think-gate.json` / `think-gate-<repo>.json` first using env or hook input JSON session id, then only legacy session-level reads; workspace-root files never authorize mutation, and verifies falsifiable claims against the codebase. Each claim is a grep-checkable assertion about code state that encodes a design premise. All claims pass: "Design for #N is current. Proceed." Any claim fails: "STALE DESIGN: [assertion] no longer holds. Re-examine." No signal file: "No design note registered." **Level 1.5 scope check (#323):** cross-checks signal file ticket against current branch name - detects stale signals from prior tasks. **Level 1.75 temporal decay (#328):** parses `lastUpdated` (ISO 8601) or falls back to file mtime; warns at 4h stale, 24h expired, 4h archive prompt for done signals. Claims require `repo_root` in the signal file to resolve relative paths across repos. Timeout: 10s. Ref: #262, #323, #328, #615. |
| `resolver/investigate-gate-guard.sh` | investigate skill (mid-pipeline enforcement) | Checks for session-scoped `investigate-gate.json` beside the active `think-gate.json`, then repo/workspace fallbacks. If a design is registered but investigation is missing, injects BLOCK directive. **Level 2:** spot-checks file:line citations in `verifiedShapes`. **Level 2.5 scope check (#323):** cross-checks signal ticket against branch name. **Level 2.75 temporal decay (#328):** parses `lastUpdated`/`timestamp` or falls back to mtime; warns at 4h stale, 24h expired. **Level 3:** disposition validation (Sagan assumption universe enforcement). Ref: #255, #323, #328, #615. |

## Installation

For workspace consumers (Craft Agent and similar) the canonical install
sequence -- rsync `hooks/` from `release/flat`, then merge the snippet,
then verify a hook fires -- is documented in the top-level
[README "Wire and verify hooks" section](../README.md#wire-and-verify-hooks).
Order matters: the snippet's `command` paths reference on-disk hook
scripts, so the rsync must precede the settings.json merge.

The steps below cover direct-clone installs (the historical pattern),
where the repo is cloned to a fixed path and the snippet's
`/path/to/claude-configs-public` placeholder is rewritten to that path.

### 1. Make scripts executable

```bash
chmod +x hooks/bash/*.sh hooks/git/*.sh hooks/agent-comms/*.sh hooks/infrastructure/*.sh hooks/resolver/*.sh hooks/write/*.sh
```

### 2. Add hooks to your project settings

Copy the hooks block from the unified [`settings-snippet.json`](settings-snippet.json) (at the
hooks root) into your project's `.claude/settings.json` (or
`settings.local.json`). The unified snippet wires the `UserPromptSubmit`
resolver injector, the `Bash`-matcher hooks (catalog-guard, branch-guard,
no-attribution, ticket-required, no-sensitive-files, no-broad-staging),
and the `mcp__session__send_agent_message`-matcher agent-comms hook
(no-slug-form-outbound).

Replace `/path/to/claude-configs-public` with the actual path:

```bash
sed 's|/path/to/claude-configs-public|<absolute path to this repo>|g' \
    hooks/settings-snippet.json
```

### 2a. This repo's own `.claude/settings.json` is generated, not edited

`hooks/settings-snippet.json` is canonical. This repository's
`.claude/settings.json` is generated from it by:

```bash
bash bin/install-hooks.sh --relative
```

Do not hand-edit `.claude/settings.json`. Adding a hook to the snippet and not
regenerating is how this repository came to wire 27 of the snippet's 35
`(event, matcher, path)` triples, with a whole `NotebookEdit` matcher group
absent so that notebook writes passed every write guard. `bin/validate-hooks.py`
now compares the two files on triples and fails the build when they disagree.

### 3. Or install globally

Add to `~/.claude/settings.json` to enforce across all projects.

### 4. Verify a hook fires

```bash
# Should print BLOCKED... and exit 2
echo '{"tool_input":{"message":"see [skill:think]"}}' \
  | hooks/agent-comms/no-slug-form-outbound.sh
echo "exit=$?"
```

Exit 0 here means the script ran without finding a literal slug-form
token (so the test input was wrong); exit 2 means the hook blocked as
expected. To test settings.json wiring end-to-end, attempt a real
`mcp__session__send_agent_message` call with a literal `[skill:foo]` in
the body -- the call should be blocked with the same stderr.

## How Hooks Work

- `PreToolUse` hooks run before Claude Code executes a tool. They receive JSON on stdin with the tool name and arguments. Exit 0 = allow, Exit 2 = block (message shown to agent). Hooks cannot be bypassed by the agent — they are system-level.
- `UserPromptSubmit` hooks run on every user turn. `resolver/inject-resolver.sh` injects `skills/KERNEL.md` plus the deterministic load set selected from `catalog/resolver-manifest.json`; it does not inject the broad legacy resolver. Unknown/ambiguous inputs remain visibly kernel-only, project overlays require a matching Git remote, and shelves never self-select. Set `CLAUDE_PROGRESSIVE_LOADING=canary` to report `candidate:` routes without activating them, or `kernel-only` to disable selection without broad fallback. The hook also scans for plan artifacts (think-*.md, investigate-*.md, pre-mortem-*.md) and warns when the downstream pipeline is incomplete (#253). Set `CRAFT_AGENT_PLANS_PATH` to a session plans directory for Craft Agent sessions; the hook also checks `$CWD/plans/` by default.

## Testing

```bash
# Test branch guard
echo '{"cwd":"/tmp","tool_input":{"command":"git commit -m test"}}' | \
    ./hooks/git/branch-guard.sh
echo "Exit: $?"

# Test attribution blocker
echo '{"tool_input":{"command":"git commit -m \"Co-Authored-By: Claude\""}}' | \
    ./hooks/git/no-attribution.sh
echo "Exit: $?"
```

## Adding New Hooks

1. Create a script in the appropriate subdirectory (`git/`, or a new category)
2. Follow the pattern: read JSON from stdin, parse with `hooks/lib/extract-json.py` (NOT jq -- not universally installed), exit 0 or 2
3. Document which skill(s) it enforces in the header comment
4. Add to `settings-snippet.json`
5. Update this README

## Task-keyed gate authority (#1051)

### Mechanical review requests and closes (#1218)

The coordinator guard can verify one literal `gh pr ready N --repo owner/repo`
against the current session's own task, live author, local branch/head and
fixing or canonical Refs/References relationship (including comma-separated ticket lists). This requests review; it does not authorize merging.
For a mechanical close, put `Fixed by PR #N` or `Superseded by PR #N` on the
first comment line, followed by applicable rollout/verification evidence or
reasoned N/A. The guard reads GitHub rather than trusting that nomination:
merged PR/commit, actual base ancestry and exact canonical reference/fixing
or supersession relationship are required. No magic Fixes keyword is required
for an issue when its landed PR declares a Refs/Fixes/Supersedes relation to that issue.
A landed fixing/superseding PR may have another author; only a target own PR
requires the current GitHub actor. Issue fixes must also be reachable from the repository's default integration
branch. PR supersession requires the same actual base. Network/proof failures
deny with the missing evidence class and a repair instruction.

This proof replaces invented owner wording only. The task-scoped mutation guard, existing
role boundaries, explicit holds, required delivery verification, merge/queue
policy and protection controls continue to apply. Unsupported command shapes
retain the existing evidence path; no live settings are changed. From a native
session directory, use the supported literal prefix `cd /absolute/task/worktree
&& gh ...` (one line), which selects the bound task worktree for the existing
task scope. Extra commands, expansions and arbitrary wrappers cannot ride
that proof. A `--repo` selector alone does not grant unrelated cwd file scope.
Canonical relationships inside code fences, quoted examples or hypothetical
sections are not evidence.
Mechanical proof and review-task binding share the pure
`task_actions.github_ticket_reference` parser. A bare `#N` belongs to the
actual PR repository; a central ticket in another repository needs an explicit
`owner/repo#N` or canonical issue URL. Parsing a relationship supplies data,
not a task grant or network authorization.

Gate identity is `(session, full ticket reference or explicit task_id)`. New
signals live in `sessions/<id>/tasks/<task-slug>/{think,investigate,junior-senior,artifacts-posted,review,test}-gate.json`.
The think gate declares absolute `scope_paths` (legacy default: `repo_root`).
A leading Bash `CCP_TASK_ID='org/repo#N' command ...` marker disambiguates but
cannot expand the task's scope. Agent-shell exports do not change the Craft
hook process environment; Write/Edit/MultiEdit/NotebookEdit have no inline
binding channel and require unambiguous path ownership. Otherwise canonical target paths/effective CWD
select the most-specific scope. True ties name competing tasks and block only
mutations. Split multi-owner actions. Artifact identity matching is exact:
`org/repo#2` is neither `org/repo#20` nor `other/repo#2`.

Positively recognized read-only shell commands/pipelines bypass gate lookup,
including `cmp`, quoted `grep`, `jq .field file.json`, `awk -F: '{print $1}' file`,
`awk 'NR<10' file`, and a finite loop over literal repository slugs:

```bash
for r in electinfo/enterprise electinfo/airflow; do gh pr list --repo "$r" --json number,title; done
```

A newline-separated diagnostic probe is read-only only line by line (#1866):
every non-blank line (at most 32, 8 KiB in all) must itself be a complete,
proven read, such as `cd /abs/repo`, `echo "== git"`, `gh auth status 2>&1 | head -20`
and `git --version`. One line that needs another (an open quote, a `\`
continuation, a `#` comment, a heredoc or substitution) or any compound keyword
(`for`/`do`/`done`) leaves the whole command unproven, so `ls` then `bash evil.sh`
is still refused. `gh auth status` is proven only with `-a`, `--no-refresh` and an
exact `-h/--hostname HOST`; `-t/--show-token`, `--json` and `gh auth token` never are.

A literal `cat > notes.md <<'EOF'` here-document keeps its file write under the
Task guard. Command-shaped text in the input body does not trigger a publication
check. Executable substitutions in expanding here-documents retain inspection.

To run a longer sequence of verified reads from a protected-branch checkout,
store it in the current session's own `data/` directory. Compute its SHA-256
with `shasum -a 256 <absolute-file>`, then use a literal installed helper path,
literal script path and the exact digest:

```bash
python3 /absolute/installed/hooks/lib/read-only-command.py --run-script /absolute/session/data/readers.sh --sha256 EXACT_SHA256
```

The helper accepts one literal supported read command per line (including the
finite repo-list loop above), up to 100 commands and 64 KiB. Blank and comment
lines are permitted. It reads and hashes the script again at execution, validates
all commands before running any, and invokes the verified arguments directly
with a two-minute total execution budget. Use direct read filters for ordinary JSON, text and hash inspection. Arbitrary
Python inline programs, Python heredocs, opaque shell scripts and unsupported
shell expansions still require their established authorization route. A task gate
constrains only a matching task and declared scope;
an unrelated or gate-less task does not inherit a global mutation stop.
Write/Edit/MultiEdit/NotebookEdit targets use the same task authority. Git
mutations use the repository toplevel's owner, never a nested directory's gate;
explicit output paths are also checked. Terminal `disposed`, `complete`, and
`done-awaiting-pr` gates cannot authorize mutations or compete with active tasks,
and a per-task canonical claim suppresses only that task’s stale legacy copy after cleanup.

**Native Task bootstrap (#1866):** the installed `bin/new-task-gate.py` runs in the
host's native Bash process, which has the SDK id (`CLAUDE_CODE_SESSION_ID`) but not
the router's verified session directory or workspace. With that id present, the
helper binds only the one `sessions/<id>/` whose strict header or anchors name it,
inside the workspace it is installed in; the SDK id may fill in a missing directory
but never override one. When an SDK id and any session or workspace variable are
present in a workspace with real session headers, a foreign, unknown, malformed or
ambiguous id, a symlinked or misnamed session, a conflicting directory, id or
workspace variable, any router-sealed variable (`CCP_HOOK_INPUT_JSON` and similar),
and a `--repo`/`--scope` inside any session tree other than this session's own
`data/` are refused with nothing written. The hook refuses any execution of the
helper that is not the exact literal form (env prefix, `cd &&`, shell keyword,
wrapper, `bash -lc`, `eval`, `source`, `python3 -B`, `uv run`), because the helper
reads its session from the process environment; reading, staging or naming the file
in a commit message, a quoted argument or a wrapped argument is unaffected. Heredoc
bodies are never trusted as data, so a body line that itself starts with the helper
at a command position (`python3 <helper> ...` or `new-task-gate.py ...`) is refused;
mention the helper mid-sentence instead. This is not an
operating-system sandbox: indirection through a variable or command substitution,
or arbitrary Python, is outside the modeled shapes. A scaffold that is not installed
beside a workspace's `sessions/` and has no workspace variable gets no binding and
keeps the original refusal.

**Own-session lifecycle:** before task lookup, allow the host-resolved current
session's `tasks/**/<name>-gate.json` files, `plans/**`, and `data/**`. Bounded
`mkdir`/`rmdir` can scaffold individual task directories; keep the `tasks/` root
and its reserved `.canonical/` per-task claims (removal is not exempt). This permits bootstrap, artifact
writes, state transitions and cleanup, not other sessions' signals or workspace
root singletons. Symlink escapes, recursive removal of the session/tasks root,
and arbitrary program execution are not exempted.

**Designing/reviewing policy:** pure reads and bounded standard investigation
commands (syntax checks, tests/bytecode, non-fixing linters, document readers,
package queries, and `git fetch`) are permitted without implementation artifacts.
Diagnostic execution is separately marked `investigation`, not certified pure
`read_only`: tests may execute project code and tools may write caches/metadata.
This compatibility allowance is not a sandbox. Explicit source-edit/output-file
options, arbitrary scripts/clones, opaque execution and unrecognized forms remain
gated or fail closed when targets cannot be resolved. Source mutations still
require the implementing owner and complete artifacts.

Legacy session tasks remain supported, even beside unrelated canonical tasks.
A task seen in canonical storage gets an atomic denial-only claim keyed by its
full session/task identity under `tasks/.canonical/`; cleanup cannot resurrect
that task’s stale legacy copies. Claims grant no authority and carry no gate
status. Other legacy tasks and partial companion-writer migration remain
independent. The reserved claim store is outside the lifecycle exemption. Writers always use canonical task directories,
including atomic pipeline-state artifact writes. Root singletons are ignored,
except `find_gate_for_repo`'s diagnostic-only unknown-session legacy read,
which requires exact canonical repo matching and **never authorizes mutations**.
Root overrides and repo dotfiles cannot resurrect rejected authority.

## Hub administrative load, not communication limits

The original intent is to bound a hub's **administration**, never lateral or
vertical communication. Blocking `send_agent_message` was a defect, corrected
here: all messaging is nonblocking, including parent/operator, own
workers/reviewers/sub-hubs, adopted sessions, other hubs and stewards. Retained
per-task `open_threads`/staleness data is advisory audit only; it is not a roster
of administered spokes. A threshold audit never exits 2 on messaging.

Only `role::hub` senders are capped at **spawn admission**. Steward roles come
from the single declared list `hooks/lib/hub-concurrency-policy.json`:
`role::traffic-cop`, `role::workspace-config`, `role::deep-think`, `role::steward`.
Stewards, workers/reviewers and unresolved roles are never limited; unknown
roles/policy emit an audit event. Role labels are read from session metadata
(`sessions/<id>/session.jsonl` header, or `session.json`), never message prose.
Relationships use `parentSessionId`/`parent_session_id`; optional declared
adoption uses `adoptedSessionIds`. Real Craft headers have `isArchived` and
`sessionStatus`, not task keys. A `CCP_TASK_ID=<full-task-id>` line in the actual
spawn `tool_input.prompt` binds accounting; absent that marker, use the sender's
sole active canonical task gate. Messaging may use the same line in `message`
for advisory accounting only. Shell exports are not an input channel. Missing or
ambiguous tasks are audited/fail open, never collapsed into one enforced legacy
bucket. Message prose cannot create parent/adoption relationships.

`hub-threads.json` holds advisory threads plus `administered_spokes` and
`pending_spawns`. Spawn PreToolUse checks witnessed recorded spokes per task;
older parent/adoption metadata counts only with an actual unique active task
gate identifying its task. Unwitnessed taskless historical children are not
silently assigned to the current task. An allowed admission reserves a slot under a file
lock. PostToolUse reconciles the request via `tool_use_id` (fallback: tool-input
hash), recording returned `tool_response.sessionId` (also structured/MCP JSON text responses) and releasing explicit failures. Unresolved result shapes retain their reservation with an audit rather than silently losing administration.
Unreconciled reservations expire after ten minutes. `isArchived` and concluded
`sessionStatus` values (including `needs-review`, `retired`, and `archived`)
release witnessed spokes; the central policy lists concluded statuses. A blocked spawn says to drain/retire a concluded spoke
or delegate administration; communication stays unrestricted. There is no
host adoption API hook here: arbitrary manual adoption is not claimed as an
intercepted operation; declared adoptions with a uniquely identified task count
on the next spawn check. The cap is self-service, metadata-labelled load shedding,
not a non-spoofable security authority.

Overrides for fixture/host adapters: `HUB_THREADS_FILE`, `HUB_THREAD_CAP`,
`HUB_THREAD_STALE_SECONDS`. Audit records are beside that session state at
`hub-threads.json.audit.jsonl`; errors fail open because this cap sheds load,
not mutation authorization. Existing #896/#898/#915 tests retain bookkeeping,
continuation and prune coverage; their messaging-block assertions migrate to
nonblocking audit assertions, with cap blocking tested at spawn instead.

### Runtime identity and target-repository diagnostics (#1051)

`repo_root` is the task's **TARGET repository clone/worktree**, not the
session's CWD and not the Craft workspace (which may itself be a configs
checkout with a different git origin). `scope_paths` declares the actual
mutation paths. From a workspace CWD use explicit target paths or `git -C`;
CWD must not overwrite a correctly targeted gate. Companion signals record
the same target repo. A rejected repo scope reports the gate path, its
`repo_root`/origin, and the expected target repo/origin; fix that metadata,
never restore workspace-root artifact copies to bypass it.

Craft identity precedence is explicit: hook-host `CRAFT_SESSION_DIR` (then
Craft id variables), then a compatibility Craft-path/Craft-specific payload id,
then explicitly supplied native runtime identity. A generic SDK UUID or ordinary
Claude-project transcript path is not a mapped Craft directory. Unresolved
lookup emits an actionable `Session id unresolved` diagnostic.

Observed runtime evidence has `CRAFT_SESSION_DIR`, no `CRAFT_SESSION_ID`, SDK
UUID payload ids, and `~/.claude/projects/<sanitized>/<uuid>.jsonl` transcripts.
The old UUID-as-known-id precedence caused the hook/shell split; absence of the
host directory variable was not evidenced. Defaults in the real-hook tests use
this observed context. Missing identity and conflicting overrides are deliberate
negative/override fixtures only. Set variables in the **hook host**, not a child
shell. A successful shell resolver run is not hook-host execution evidence.
The compatibility transcript fallback remains a separately documented follow-up.

### Operator-owned PR lifecycle and pinned approval

The host operator may install a private, mode-0600 `~/.claude/github-pr-policy.json` outside the scaffold. Its shape is `{"schema_version":1,"grants":[{"repository":"owner/repo","actors":["review-app[bot]"],"authors":["operator-login"]}]}`. Use exact GitHub repository and login identities verified for that host. Without a matching grant, existing same-actor lifecycle checks apply and the new approval route is unavailable. The Task guard rejects modeled direct writes and explicit subtree mutations targeting the policy file. Host filesystem permissions retain their own boundary. The scaffold production promotion remains governed by its existing review and merge rules.

A repository grant lets an existing implementing Task mark an operator-authored PR ready or close a demonstrably superseded PR when the existing exact worktree/ticket/head or supersession proofs pass. Merges continue to require the existing pinned merge path, protected checks and source evidence. An independent reviewer Task with role `reviewer` or `review-only`, an explicit `authorized_by` and `review_head` matching the full reviewed SHA may submit one approval with the exact command:

```sh
CCP_TASK_ID='owner/repo#123' gh api repos/owner/repo/pulls/456/reviews -f event=APPROVE -f commit_id=0123456789abcdef0123456789abcdef01234567
```

The REST `commit_id` pins the review to the inspected commit. This path requires an open ready PR, a distinct authenticated actor, matching operator policy, one Task bound to the actual PR or linked issue, and the current remote head. An unpinned CLI approval, alternate actor/environment wrapper or combined command is unsupported. GitHub's own access and review restrictions still apply. The scope-proved proposal lane also accepts up to ten distinct literal `--label` values; issue creation supports a literal title and body file in an existing Task checkout, including a single literal `cd` prefix.

If an installation token receives 403 for `commits/<sha>/status` or `check-runs`, determine the exact failing endpoint and live installation repository list before changing any hook. Use the already authorized CI provider's exact-SHA run evidence where available; a provider ACL refusal requires installation access (Commit statuses or Checks read, and Pull requests write for PR mutations). Adding a repo to a hook policy cannot make a GitHub installation token valid for a repo outside that installation.

Commit-message guards reject concrete private local Craft/Codex/Claude session paths. Store review evidence in a repository-relative artifact or a durable ticket URL and cite that reference in `Self-Review-Source`.
