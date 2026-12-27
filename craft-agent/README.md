# Craft Agent enforcement

This directory holds the Craft Agent (CA) enforcement artifacts and the model
they implement. Read this before wiring a CA workspace, and before assuming a
skills sync gave you enforcement. It did not.

## The one thing to internalise

**Syncing `skills/` is not enforcement.** Skills and rules are advisory: they
tell a compliant agent what to do. A workspace that only copies `skills/` gets
a complete, current skills pane and zero compellability. The gates that make
`think`, `investigate`, pre-mortem, and self-review mandatory live in the hook
and automation wiring, not in the markdown. A sync that stops at `cp skills/`
leaves every gate dark while looking fully installed.

To wire enforcement into a CA workspace, run the installer, never a bare copy:

```bash
bash bin/install.sh --workspace <slug>     # one-shot
bash bin/harmonize.sh --workspace <slug>   # recurring / unattended (idempotent)
```

The normal installer writes managed policy to workspace
`.claude/craft-settings.json` and runs `bin/verify-enforcement.sh --settings-file`
against that file. Only after local checks pass does it apply and verify the
minimal user-level router registration with `bin/install-craft-hook-router.py`.
That helper defaults to preview when invoked directly; `--apply` writes its
registration, and `--verify-registration` checks registration without claiming a
live backend invocation. A missing helper fails the normal installation.

The scoped router keeps managed policy outside SDK project autoload settings.
Its receipt is `.claude/craft-hook-registration.json`; subsequent builds select
the fixed `craft-settings.json` filename when that receipt is present. Receipt
presence does not establish authority: the bootstrap helper verifies its content
and installed router. Unknown operator hooks remain intact. Only owned legacy
workspace registrations retire, avoiding duplicate policy when a session actually
starts in the workspace or reaches it through a session settings link.

Each enrolled workspace has a pinned router copy under
`~/.claude/hooks/siege-craft-router/<workspace-hash>.py`, with one registration
per `UserPromptSubmit`, `PreToolUse`, `PostToolUse`, and `PostToolUseFailure`.
Commands carry the canonical workspace argument; another workspace returns
before reading its policy. Managed hook commands remain in the workspace policy.
The receipt records the exact router path and digest.

Craft's SDK child was observed running under `workspace/sessions/<session-id>`.
Workspace project settings alone therefore do not establish hook discovery.
The user-level router supplies a scoped route, but registration is only a
configuration receipt; it does not prove that Craft invokes the callback. Craft
0.15.9 documents that agent-event automations such as `PreToolUse` do not run
actions, and issue #921 reports that user `settings.json` tool hooks are not
forwarded to the Claude SDK. Treat `PreToolUse`, `PostToolUse`, and
`PostToolUseFailure` in Craft as **unavailable until an exact-backend live
canary proves delivery**. A `UserPromptSubmit` canary proves only prompt-hook
delivery, not tool-hook delivery. Keep local policy/registration checks and live
backend callback canaries as separate acceptance stages.

## Native session housekeeping and messaging

Craft 0.16.5's installed application defines the following session tools. Use
these when they are exposed by your active backend. Their presence in an
application bundle alone does not prove that a particular connection exposes
or executes them. A backend without a tool can use the equivalent supported
workspace UI, or receive an explicit operator handoff to a host with that tool.
Do not rewrite session storage or use undocumented endpoints.

### Retire completed children

The accountable hub may retire its own completed children under the existing
task grant after the checks in `skills/_session-coordination-rules.md`, including
a check that their evidence is not still cited by an open PR. For each exact
child session ID:

1. Query `get_session_info` with that `sessionId` and verify the parent/child
   relationship in host metadata or the session tree. Confirm acceptance,
   terminal status, no live operation, and no unmerged local-only changes or
   unresolved return. Check `list_background_tasks` for that child when exposed.
2. Read the child's declared task, durable receipt and worktree/PR references.
   Inspect the open PR bodies, comments and reviews in its assigned repositories
   for that session ID and any paths inside its session directory. Include
   open PRs named in the task even if a different repository owns them. Use
   bounded read-only `gh pr list`, `gh pr view`, or `gh api` reads with explicit
   repository and PR selectors, paginate results when necessary. If access fails,
   ancestry is uncertain, evidence is missing, or an open PR still depends on
   its files, retain the child until disposition. A prior deletion marker is
   insufficient evidence.
3. If required evidence belongs in a durable receipt or project location,
   preserve it with the copy/verification procedure in
   `skills/stalled-session-recovery/SKILL.md`. Update references to the durable
   evidence before removing the session from the active tree.
4. With `get_session_info`, read the child's current labels and preserve them
   when adding the configured `delete-me` label. Call `set_session_labels` with
   `{"sessionId":"<exact-child-id>","labels":["<existing-label>","delete-me"]}`.
   `labels` replaces the complete array; supply every current label, including
   valued labels. Read the labels back. If already marked, leave the marker
   alone after verifying the retirement evidence. If a retained child is
   already marked, clear only `delete-me` and preserve the other labels.
5. For an unarchived completed child, call `archive_session` with
   `{"sessionId":"<exact-child-id>","archived":true}` and read back the archive
   state. An archived child only needs the marker update if eligible. The
   marker is an operator-visible deletion candidate, not an instruction to
   delete the session.

These supported controls apply to workers and reviewers as well as bounded
maintenance runs. The native label and archive operations take the selected
session's stable ID. They require no role-name rewrite or direct change to
`session.jsonl`. They are scoped to the hub's own children unless the operator
has authorized wider retirement.

### Send by stable session ID

Use `send_agent_message` from the accountable session directly with
`{"sessionId":"<exact-peer-id>","message":"<bounded result or request>"}`.
The installed native implementation returns a delivered, queued, or steered
result. An idle recipient starts a turn; a busy recipient may receive the
message into its turn or queue it. Delivery is distinct from acknowledgement
and acceptance. Use the current `get_session_info` or session tree to resolve
an ambiguous ID before sending. Retain the ID across turns. Do not spawn a
messenger simply to resolve a name or transient socket. If the active backend
lacks `send_agent_message`, use an exposed host messaging route or the durable
task-board return receipt, and record the exact missing tool.

### Read a peer's receipt

For a known, task-relevant peer, use its exact workspace/session data path.
A narrow, read-only listing is supported by the existing command classifier:

```bash
find /absolute/workspace/sessions/exact-peer-id/data -maxdepth 1 -type f -name 'receipt-*.md' -print
```

Resolve the actual path with host metadata before substituting it. Read the
specific receipt with the Read tool or a literal `cat` command. This grants
only scoped read access to evidence the peer published for the shared task. It
does not make a cross-session write permissible or authorize reading private
captures, credentials, transcripts, or unrelated sessions.

## How CA blocking works

Craft has a `UserPromptSubmit` path, but Craft 0.15.9 does not run
`PreToolUse`/`PostToolUse` agent-event automation actions, and Craft does not
forward user `settings.json` tool hooks to the Claude Agent SDK (see upstream
issue #921). Therefore a registered `PreToolUse` router is not a hard gate in
Craft unless a live canary on the exact Craft version, backend, and connection
proves that callback executes and blocks. Do not infer tool-hook support from
the Claude SDK's standalone capabilities or from successful registration.

On a host that does invoke Claude command hooks, a hook can hard-block by
emitting a single `{"continue": false, "systemMessage": "..."}` object as
its sole stdout. Mixed human text plus a later JSON line does not parse and
does not block (verified in #416); the JSON must be the only thing on stdout.

`hooks/resolver/ca-enforcement-gate.sh` is wired only to `UserPromptSubmit` in
Craft. It provides prompt-time diagnostics and does not gate tool events. It
runs the advisory gates (`think-gate-guard`,
`investigate-gate-guard`, `skill-enforcement-gate`), scans their output for
blocking signals (STALE DESIGN, BLOCKED, missing investigation, and similar),
and consults the manifest's per-runtime policy. These three prompt checks are
advisory in Craft: hard-stopping the prompt would prevent the model from
answering status questions or repairing missing artifacts. Craft 0.15.9 does
not invoke the configured tool-event callbacks, so this wrapper supplies no
tool-level enforcement in Craft. Native Git hooks and provider protections
remain independently enforceable.

Craft's SDK child legitimately carries both Craft and Claude markers. When
markers overlap, the wrapper corroborates a packaged macOS Craft ancestor using
OS process metadata for `/Applications/Craft Agents.app/Contents/MacOS/Craft Agents`.
Temporary lookalike bundle paths are rejected. Standalone spoofed markers, unavailable process metadata,
and unrecognized mixed-marker hosts retain fail-closed blocking. Other host
forms need equivalent observed ancestry support before claiming recovery parity.

The registry manifest must be installed at `hooks/enforcement-manifest.json`.
The root copy is retained for audit consumers, but does not satisfy runtime
lookup. The verifier checks this deployment boundary explicitly.

CA 0.15.9 does not execute agent-event automation actions such as `PreToolUse`
or `Stop`; scripts/webhooks are available only on supported automation events.
Push-time gates that need a hard block therefore run as native Git hooks.
The runtime-aware wrapper is registered only for `UserPromptSubmit` and
provides prompt-time diagnostics; it does not gate tool events. Shared packaged
files, router receipts, and SDK capability do not prove that Craft invoked a
tool callback on either its Pi or Claude backend.

## Rules reach the model through CLAUDE.md

CA auto-injects `CLAUDE.md` / `AGENTS.md` content from the session working
directory and its subdirectories into the system prompt. The installer wires
the always-on safety constitution into that mechanism by symlinking
`CLAUDE.md -> KERNEL.md` at the workspace root. Point the workspace Default
Working Directory at the workspace root so new sessions pick it up. The broad
`RULES_BUNDLE.md` remains compatibility/rollback material and must never be
mounted globally; detailed capabilities load deterministically on demand.
Without the kernel mount, mandatory safety policy never enters the system
prompt, no matter how current `skills/` is.

Craft also injects the user's `~/.craft-agent/preferences.json` notes into
provider system prompts, independent of the session working directory. The
installer merges one short, marked mission-continuity instruction into that
field while preserving other preference keys and notes. This is a delivery
fallback for sessions whose working directory is outside the workspace; it
does not replace the kernel or establish hook enforcement. Use
`python3 bin/install-craft-preferences.py --check` to verify it and `--apply` to
install or refresh it safely.

Kernel-only verification is deliberately strict across both root instruction
surfaces Craft auto-injects. `CLAUDE.md` must be the direct `KERNEL.md` symlink
or a byte-identical regular copy. `AGENTS.md` must be absent, empty, the direct
`KERNEL.md` symlink, or a byte-identical regular copy. The installer preserves
other operator-owned files but verification fails rather than trying to infer
whether arbitrary prose, aliases, or pasted content secretly mounts broader
policy. The same allowlist applies recursively and case-insensitively to
descendant `CLAUDE.md` and `AGENTS.md` names because those become auto-injected
instruction surfaces when a session enters their directories and APFS may
resolve case variants to the canonical names. Descendant directory symlinks
fail verification: default traversal cannot prove that an external linked tree
does not hide another instruction file. The verifier target root itself must
also be a physical directory, not a symlink, so recursive scans cannot be
skipped by BSD `find` starting-point semantics.

Before adopting this deployment in an existing workspace, run the verifier and
inspect every reported nested instruction surface, including those under
`sessions/`. These paths are intentionally not excluded: session directories
can be working roots, so non-canonical operator or session guidance must be
removed, migrated, or explicitly reconciled before a later authorized install.
The installer must not silently flatten or overwrite that content.

## Artifacts in this directory

| File | Purpose |
|---|---|
| `automations-snippet.json` | Empty compatibility artifact. The installer does not add prompt automations or modify the workspace's automation inventory. |
| `standing-order-watchdog.json` | Historical design and deprecation note. Standing-order continuation uses the same-session resolver hook; no scheduled or workspace-wide prompt session is shipped. |
| `mission-continuity-preference.txt` | Compact global preference note for Craft sessions whose working directory misses the workspace kernel. |

Generated artifacts (`enforcement-manifest.json`, `settings-enforcement.json`,
`.githooks/pre-push`) are emitted under `dist/craft-agent/` by
`build_ca_enforcement()` and deployed by `deploy_to_workspace()`.

## Standing-order continuation

Craft Agent receives a session-scoped `UserPromptSubmit` resolver hook. It can
remind the agent to continue when a new prompt starts a turn; it does not start
another turn after an assistant response, wake a stopped session, or run work
in the background. During an active turn, the agent should keep taking
authorized steps until the outcome is complete or a real action-scoped hold
remains. After a turn ends, continuation requires a supported host event or a
new prompt. Verify that event reaches the owning session before describing the
work as unattended or resumable. Do not substitute recurring LLM sweeps: they
create more sessions and can cost more than the task. The installer preserves
existing operator automations and does not enable, disable, or rewrite them.
Remove legacy workspace-wide fleet sweeps or timer-driven renewal automation
through the host's supported automation controls; installing these skills
alone does not change the live automation inventory.

### Optional named-owner outcome continuation

The Craft package includes `mission-continuation.cjs`, a finite native script
for explicit operator-authorized work in an existing workspace. It does not
install or enable an automation by default. An operator or assigned outcome
owner can configure a script action using the supported Craft automation
interface after verifying the host supplies `CRAFT_WORKSPACE_PATH`, scoped
workspace identity, and native RPC authentication. Never put credentials in
the manifest or scheduler arguments.

Store the active manifest at `<workspace>/mission-continuation/active.json`,
independent of any session directory. The manifest names the actual workspace,
a mission ID, a start and expiry (at most two hours apart), an explicit enabled
flag, a maximum of six dispatches, role-to-existing-owner bindings, and at most
six concrete work actions. Each role binds the exact session ID, model and
connection. Roots omit `parentId`. For a nested manager, bind its verified
parent with `parentId` and put that manager's session ID in the child event. Every action has a unique ID, role, bounded outcome instruction and
one of three events. Use `ready` for an already actionable outcome,
`review-file` for an assigned PR review as described below, or `child-final`
with the exact child and parent IDs, prior message timestamp and prior
final-message ID (null when none was observed). No new sessions are created. A child-final event requires a
new final message from the identified child and an idle bound owner. The runner
reserves the child, owner and exact final-message ID across finite windows.
The owner verifies that result and records the disposition in the task record.
Reconcile uncertain or refused admission there before arranging a new return.

State is keyed by mission and action, not owner generation. During a verified
owner cutover, update the workspace manifest atomically to the accepted
successor and reconcile only pending child-event bindings against actual
parentage. Keep the same mission ID and state so admitted actions cannot replay.
A retired owner is ineligible. On expiry or budget exhaustion, reconcile the
actual outcome and renew only an explicitly authorized finite window with a
new mission ID. A singleflight-held result includes lock age; an abandoned
lock requires verification that no script process is still active before
operator recovery. The script records an admission receipt only on affirmative
RPC acknowledgement, never claims that the model completed work, and does not
replay ambiguous admission. The metadata-to-send race is not atomic; verify
actual delivery and useful output through the host.

For a PR review assignment, use a `review-file` event when the reader can write
a result to its own session data directory. Bind the current parent and child,
the full PR head, and the exact filename before assigning the read. For example:

```json
{"kind":"review-file","sessionId":"reader-id","parentId":"foreman-id","head":"0123456789abcdef0123456789abcdef01234567","artifact":"review-123-01234567.md"}
```

An idle reader's regular, nonempty file triggers one notification to the idle
parent even if the parent has handled another task in the meantime. To recover an already completed review, enroll its existing file only after
checking that its exact verdict is still outstanding. The same reader, PR head
and filename identify one result even if the file is rewritten. For a required
second independent review of the same head, bind the other assigned reader.
A different file from a reused reader does not satisfy the assignment. The matcher checks
the path without reading the review text. It reserves the reader, revision and
file on disk before sending, across mission renewals and parent transfers.
A reserved or uncertain result requires reconciliation against native message
history before any manual redelivery. The owner checks the actual verdict and
current PR head and records its disposition on the existing task. Registration
or notification alone does not approve a PR.

An unavailable review artifact does not prevent other named actions from
running. Unexpected evidence lookup errors are reported for the affected action.
If mission-state persistence fails before the send, the script releases its own
known-unsent receipt and restores the action for retry. A recovered pre-send
state entry is retryable only for that same assignment after its receipt has
been released. Preserve every receipt once a send starts, including reserved or
uncertain ones, and reconcile native history before manual redelivery.

A tick reports retained receipt keys in `retainedReceipts`, including on budget
exhaustion. An existing receipt in a later window can represent an ordinary
duplicate. For a stranded `pre-send` entry, pause its matcher, wait for the
active tick to exit and compare the action, receipt, native admission history
and manager's task record. Preserve acknowledged or ambiguous receipts and
reconcile their disposition with the manager. Only if the transport evidence
establishes that no send started, save a recovery copy and remove that exact
`final-<key>.json` or `review-<key>.json` receipt. Resume the same mission and
binding. The matcher then recovers the unsent state entry on its next tick.

Before registering a `review-file` action, verify that the installed matcher
supports it. For rollback, stop the matcher through the host's automation
controls and wait for any active tick to finish. Reconcile pending review-file
assignments, receipts, native admissions and task dispositions. Retain all
receipt and mission-state files. Atomically install a manifest compatible with
the restored script, omitting unsupported review-file events while preserving
the mission ID, existing action IDs and retained admission history. Return
outstanding review results through the supported owner handoff. Then restore
the verified older script and observe compatible action delivery before
reenabling its schedule. Merely setting `enabled: false` in a manifest with
unsupported events cannot make it compatible, because validation precedes the
enabled check.

Use the host's supported script action with a bounded timeout and a metadata
check cadence appropriate to the named events. Disable the matcher when the
window is closed. An event that is not ready does not invoke an LLM. Test
`node --test craft-agent/mission-continuation.test.cjs` before deployment.

## The install / harmonise contract

Repositories with the committed `merge-then-deploy` policy require a clean
tracked source at exact remote `main`. This comparison uses Git-object bytes
and executable modes, including edits hidden by index flags or `core.fileMode`.
Ignored outputs and untracked local files are excluded from the private source
snapshot and cannot enter the deployed generation. The source and target must
be separate physical directories; managed writes may not traverse symlinks or
overwrite existing hardlinked files, including target hook settings.

The accepted revision is built in a private Git-backed snapshot and its private
artifacts are copied and byte-verified before an atomic deploy stamp is written.
The original source and remote main are rechecked before activation and before
the stamp. A failed/interrupted compatibility copy has no valid stamp. This is
artifact-byte verification; it does not make the multi-file copy atomic or prove
that a backend delivered its hooks. Full installation verification remains the
later installer stage below. Legacy repositories without that committed policy
retain the compatibility deployment path.

1. `bin/build.py --layout flat --deploy --craft-workspace <ws>` builds and
   deploys skills, hooks, `KERNEL.md`, compatibility-only `RULES_BUNDLE.md`,
   the `CLAUDE.md -> KERNEL.md` symlink, the enforcement manifest, and the
   native git hook.
2. `python3 bin/install-craft-preferences.py --apply` merges and verifies the
   cross-provider mission-continuity note in user-level Craft preferences.
3. `bin/install-hooks.sh --target-file <ws>/.claude/craft-settings.json`
   merges the base managed hook registrations while preserving operator entries.
4. `bin/wire-enforcement.py --workspace <ws> --settings-file <ws>/.claude/craft-settings.json`
   merges the runtime-aware `ca-enforcement-gate.sh` wrapper and leaves workspace
   automations untouched. Re-running the merge does not duplicate the wrapper.
5. `bin/verify-enforcement.sh --target <ws> --mode craft-agent --settings-file <ws>/.claude/craft-settings.json`
   checks local conversion behavior, registry recovery policy, wiring and native
   Git probes. Non-zero means a failed local check.
6. `bin/install-craft-hook-router.py --workspace <ws> --apply` installs the scoped
   bootstrap, followed by `--verify-registration`. Then verify a bounded live
   backend turn; registration is not callback delivery evidence.

`bin/install.sh` runs steps 1 to 5 in order. `bin/harmonize.sh` is the
idempotent wrapper a recurring job should call so that harmonisation re-wires
and re-verifies enforcement on every run instead of silently drifting to
advisory-only.

Refs: #96, #261, #380, #409, #416, #572.
