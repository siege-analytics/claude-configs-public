# Task evidence and lifecycle

Read before creating, selecting, updating or disposing task signals. For class-of-bug fixes and claim changes also read [premise claims](premise-claims.md). A signal records task state; it does not grant authority or release a hold.

## Signal file lifecycle

The `think-gate.json` signal records current task identity, lifecycle and scope for hosts that enforce them. It does not require a separately posted design note or grant authority.

### Creating a signal file

Where the host requires a task signal, write it to
`$CRAFT_SESSION_DIR/tasks/<task-slug>/think-gate.json`, or
`<workspace>/sessions/<session-id>/tasks/<task-slug>/think-gate.json`.
Task binding identity is the explicit `task_id` when present, otherwise the
full ticket reference. A `ticket` remains the GitHub metadata reference; multiple
Tasks may reference the same ticket without sharing binding identity.
For a new Task, choose a stable, unique, non-hidden `task_id` that equals the
directory slug. This works without a ticket or hash. If using the full ticket
as the identity, use the resolver helper's `task_slug(identity)` for the new
directory. The resolver reads the identity in existing Task files; before a
file exists, it requires its directory slug to match the identity or its
deterministic slug.
Never derive a path from an unset session variable or write to the workspace root.

One session can have multiple tasks in the same repo. Declare absolute
`scope_paths` for each task (prefer isolated clone/worktree roots; optional
subdirectories/extra paths are supported). `repo_root` alone is the legacy
scope default. An explicit current-task `CCP_TASK_ID` binding is required to
activate a task gate; path similarity alone must never let an older task pause
a sibling. The host turn context supplies the binding for Write/Edit/MultiEdit/
NotebookEdit; Bash can also use a leading in-command marker,
`CCP_TASK_ID='<task-identity>' command ...`. Agent-shell exports do not reach
the Craft hook process. Once bound, canonical path-component containment,
including symlinks, checks the action against that task's scope. Binding never
expands scope. Git
mutations belong to the repository toplevel's owner, not a nested path's task.
Split actions spanning multiple tasks; prefer isolated worktrees for independent
Git activity. Paused and terminal gates are excluded from active ownership;
see the status vocabulary next to the schema below. Preserve reserved tasks/.canonical/ per-task claims:
individual gate cleanup cannot resurrect that task's stale legacy copy, and
unrelated legacy tasks remain independent.

```json
{
  "ticket": "owner/repo#NNN",
  "sessionId": "current-session-id",
  "design_note_location": "URL to ticket comment",
  "status": "implementing",
  "lastUpdated": "2026-01-15T14:30:00Z",
  "repo_root": "/path/to/repo",
  "scope_paths": ["/path/to/repo/task-worktree"],
  "tier": "B"
}
```

**Status.** Use `designing` while preparing and `implementing` for authorized
mutations. Use `reviewing` and `verifying` for their supported scoped review and
verification routes; these states do not grant general implementation authority.
Use `parked` for unfinished work paused while another Task proceeds; `paused`
and `on-hold` are accepted pause spellings. Paused Tasks are excluded from active
selection, including explicit bindings, but their gate, identity, scope, evidence
and canonical retirement claims remain. Resume the same gate by restoring the
appropriate active status within its existing grant. Do not mark unfinished work
`disposed` or complete merely to pause it. Terminal spellings are `disposed`,
`complete`, `completed`, `done` and `done-awaiting-pr`. Unknown status values do
not grant mutations or silently disappear from ambiguous selection; correct the
specific Task's status rather than borrowing another Task's authority.

**Tier (optional, #1086).** Retain this risk metadata when useful and declare a
higher tier when needed; it cannot lower the target-path risk floor or replace
the actual own-Task scope and status. Preparation companions are not universal
pre-edit prerequisites. Review risk determines proportionate validation and
publication review under [`self-review`](../self-review/SKILL.md); see
[before an edit versus before a commit](SKILL.md#before-an-edit-versus-before-a-commit).

For turn-start companion derivation, an existing `CCP_TASK_ID` in the hook's
host environment takes precedence. When it is absent, use the host's
`task_id` metadata or one unfenced, unquoted standalone prompt line
`CCP_TASK_ID=task-identity` within the hook's 1 MiB input bound. Separate a directive from preceding quoted material with a blank line; lazy quote continuations are not directives. Long prompt text is not exported to the hook environment. Use the explicit `task_id` as the binding identity when present. The `ticket`
remains the GitHub metadata reference; use its full reference as the binding
identity only when no explicit `task_id` exists. Preserve existing Task records
and their actual identities rather than fabricating a migration. This selects only an existing current-session Task for that turn's evidence derivation. It does not
bind later Write/Edit calls, expand scope or make a companion count as earned.
Without a host environment binding, conflicting metadata/prompt bindings or an
unknown selected Task derive no companions. An existing host binding selects
its Task even when metadata or prompt names another Task. Change or clear that
binding through the host's supported environment/session configuration before
the next event; unsetting it in a child shell cannot change an earlier host
callback. Do not handwrite companions to compensate. Retain other unfinished
Tasks rather than closing them to manufacture uniqueness or widening scope.

When retained as evidence, keep companion files beside this task's think gate, with the same exact identity. Investigation, pre-mortem, junior/senior and posting companions are not mandatory pre-edit gates. Never overwrite
another task's signals. Legacy session-level `think-gate.json` and repo-suffixed
session files are read as legacy tasks; new writes always use task directories.
Workspace-root files cannot authorize mutations. The sole unknown-session
root read is diagnostic-only and requires an exact canonical repo match.

Own-session lifecycle files do not require an existing task gate: the host's
current session may create/edit/remove its task gate JSON and write its own
plans/data. Bounded mkdir/rmdir may scaffold task directories. Other sessions,
workspace-root signals, symlink escapes and opaque program execution are not
exempt. Optional plain-task evidence belongs to the current host session; never borrow another task's evidence.

When the host cannot bind Write/Edit, use a Bash command with the Task identity
prefix for the same own-session lifecycle operation. For example, choose `task_id` and
directory `receipt-review`, add the canonical ticket separately when applicable,
and use two literal calls (substitute the verified absolute paths and host ID):

```bash
CCP_TASK_ID='receipt-review' mkdir -p /absolute/own-session/tasks/receipt-review
CCP_TASK_ID='receipt-review' printf '%s' '{"task_id":"receipt-review","sessionId":"current-session-id","repo_root":"/absolute/owned-worktree","scope_paths":["/absolute/owned-worktree"],"status":"reviewing"}' > /absolute/own-session/tasks/receipt-review/think-gate.json
```

A turn-start prompt directive selects evidence companions only; it does not
bind a later Write call. A Bash prefix binds that individual command and must
match the identity in the new Task record. Use the actual Task's scope and state.

Bootstrap the truthful task and scope, prepare enough to choose the approach, then transition the same gate to implementing. No ceremonial companion files are required. Dispose and clean up after completion.

**Bootstrap without a ticket or shell helper.** When the host can bind Write
to the exact Task identity, use the Write tool with the
literal, host-resolved own session path and a stable directory such as
`tasks/report-run/think-gate.json` with `task_id` set to `report-run`.
An explicit `task_id` is sufficient for an operational request; a hash-suffixed
directory and a GitHub issue are not
prerequisites. The gate's `repo_root` is the target project, not the Craft
workspace. A different task's gate never supplies or blocks this task's
authority. If the gate reports an unresolved or templated host binding, repair
that host binding before attempting lifecycle writes; no chosen path bypasses
it. A transcript displaying `{{SESSION_PATH}}` is normalization, not evidence
of a literal callback environment. Keep any optional JSON companions beside the task gate, naming the task identity. Older memories
recommending UUID-keyed workspace-root files describe retired behavior and
must not be followed.

**Gate metadata for scratch execution (#1152).** `repo_root` names the Git
repository that physically contains the mutated or executed paths, not the
repository the files came from. Scratch extracted or created under this
session's `data/` belongs to the repository that contains that directory,
which is usually the workspace repository. The exception is a repository
nested inside `data/`, which needs its own clone-rooted gate. Declare that repository as
`repo_root` and keep `scope_paths` exact to the scratch directory. "Not the
Craft workspace" means not merely because it is the session cwd. It does not
apply when the workspace really is the physical target. Do not keep the source
checkout as `repo_root` for scratch edits or tests, and do not switch one
gate's `repo_root` mid-task. A read-only source operand (for example
`git -C <source> archive`) is not a reason to set `repo_root` to the source
repository or to widen write scope over it. Its target semantics are governed
by #1166. Until that lands, a refusal there is a known gap, not something to
work around with broader scope. Work outside any Git repository keeps its normal
operational route; a non-Git directory is not given a made-up Git identity.

**Canonical issue reports from non-Git data (#1319).** An existing own-session
Task may post descriptive evidence to its exact full `owner/repo#issue` without
a Git-backed scope witness. For a report prepared outside every Git repository,
declare the truthful absolute private report directory under this session's
`data/` as `repo_root` and its actual report paths as `scope_paths`. Keep the
full canonical ticket and current host-resolved `sessionId` in that Task's own
`tasks/<stable-slug>/think-gate.json`. Record its real status, such as
`reviewing`; reporting does not require an implementing Task or code artifacts.
Do not invent a clone or dummy Git witness, or borrow another Task's artifacts.
The Git-backed scratch execution rules above still apply when a repository
physically contains the work.

Use an explicit literal repository or canonical issue URL, for example:

```bash
CCP_TASK_ID='owner/repo#803' gh issue comment 803 --repo owner/repo --body 'Review complete; the owner hold remains.'
CCP_TASK_ID='owner/repo#803' gh issue comment https://github.com/owner/repo/issues/803 --body-file /absolute/own-session/data/review/report.txt
```

A file operand must be a bounded UTF-8 regular text file (at most 1 MiB),
physically inside the current session's `data/` and claimed by the selected
Task. Sensitive credential paths, symlinks within that private path boundary,
hardlinks and foreign or unclaimed files are rejected; benign suffixes and
hidden report names do not confer or remove authority. Literal inline text
does not require a file operand, but still requires that Task's own private
data scope. A binding selects an existing Task; missing or ambiguous ownership,
foreign tickets/repositories/sessions and host overrides do not gain authority.
This route grants descriptive issue comments only, not code mutation, state
changes, review approval, merge, general API access or release of an owner hold.

A positive reader classifier runs before gate lookup. Bounded diagnostics
(syntax checks, standard test/bytecode/lint commands, document/package readers,
and Git fetch) are also allowed without artifacts during designing/reviewing.
They are an explicit investigation allowance, not proof of no side effects:
tests execute project code and tools may write caches/metadata. Arbitrary
scripts, clones, source-fixing/output-file flags and opaque execution are not
investigation exceptions. Unknown shapes are not assumed read-only. Task gates
are opt-in constraints on their own bound task; they do not create a
workspace-wide mutation stop. When a task gate has a current binding, enforce
its scope and lifecycle. When no gate applies, continue under the user's
standing task authorization and independent action-specific guards. Never
borrow another task's implementing state. In a non-git CWD, use an
in-command `cd`, `git -C`, an explicit target path, or a declared scope path.

The `lastUpdated` field (ISO 8601) is consumed by the temporal decay
check. Omitting it forces the hook to fall back to file modification
time, which is less reliable across machines and sessions.

### Task lifecycle before creating

Resolve the current host session and full task identity before writing a signal. An existing gate for that exact task may be resumed within its authorized scope. A new task uses its own task directory and declared scope; sharing a repository does not make another task's signal obsolete.

After an owned task completes, record its disposition and mark that task terminal/disposed while preserving its identity, evidence and canonical claims. Removal, when needed, is limited to that completed task's own authorized lifecycle files and must not resurrect a stale legacy signal. Never delete another active task's gate, clear a shared root signal or widen scope to make a new task pass. If ownership is ambiguous, diagnose the binding and hold only the affected mutation.

### Updating during work

Update `lastUpdated` when the task's status changes or when resuming
work after a significant pause. The hook warns at 4h (stale) and 24h
(expired) without an update.

Status transitions: `designing` then `implementing` then `done-awaiting-pr`.
Pause unfinished work with `parked`; resume the same Task at the appropriate
active status when its existing grant permits.

Keep task evidence as a current-state snapshot rather than a concatenated agent history. When updating phase notes such as `current_phase_limit`, replace superseded self-authored planning restrictions and archive useful history separately with its source and date. Preserve the task identity, declared scope, canonical claims, and the sources of current grants and actual external holds. A status change alone does not release an owner hold; a superseded agent note does not override later applicable authorization.

Within an authorized outcome, choose routine methods and diagnostic verbosity without requesting a new permission amendment (for example, changing an authorized test run from `-q` to `-vv`). Seek clarification only for a material unresolved scope or authority decision or a still-applicable external hold; keep independent authorized work moving.

### Archiving after completion

When the PR is merged and work is complete:

1. Set the completed task to a terminal status such as `disposed`, with a `disposition` summarizing outcome
2. Post the disposition to the ticket if not already there
3. Retain its terminal record/evidence, or remove only that completed task's own lifecycle files when authorized cleanup is needed. Deleting a signal is not a prerequisite to starting another task.

Signal files are scoped per session/task. Terminal records no longer compete
with active tasks or authorize mutations. Own-session cleanup remains allowed
without reactivating implementation. Keep the reserved per-task canonical claims;
remove only individual task directories after their signal files. Keep implementing status through the final
push/PR operation; if new source or Git mutations are needed after a terminal
transition, reactivate implementing with current truthful scope and readiness.
Never remove another session's signals.

## Attribution Policy

NEVER include AI or agent attribution in designs, documentation, or any output.

## Session binding compatibility

Literal unresolved placeholder identities such as `__SESSION_ID__` and `__SESSION_PATH__` are rejected, including directory basenames. Directory bindings must be absolute and cannot contain `{{`, `}}`, `${...}`, `$NAME` or `%NAME%`; a legitimate path containing those forms also fails closed and needs a different host binding. Do not create a literal placeholder directory. Native runtimes can bind `CLAUDE_SESSION_ID` or `CLAUDE_CODE_SESSION_ID`; a generic SDK UUID alone does not identify a Craft directory. Any parsed tool callback remains a host invocation even if identity fields are absent, so it cannot borrow terminal root test evidence. Truly unbound native Git stdin remains supported.

Only a fully qualified numeric `owner/repo#N` ticket uses repository-plan compatibility for optional evidence. A short `#N` is a plain task ID; no pre-mortem is required.
