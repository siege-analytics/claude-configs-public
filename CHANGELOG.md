# Changelog

All notable changes to this project are documented here. Versioning follows [SemVer](https://semver.org/).

## [Unreleased]

### Fixed: editing a local file refused as an object storage write

- The guard no longer refuses inline Python that saves an ordinary file whose text mentions a storage address. Spark writers, and the libraries that open object storage directly, are still refused. The guard is no longer than before.

### Changed: teammates may merge each other's work, and unfinished work comes first

- The guard allows merging a pull request opened by an owner, member or collaborator, or by an app that the repository's owner owns. It still refuses one from an outsider or another person's fork. Every other condition is unchanged.
- `autonomy:1` and the kernel: work that is not merged, deployed and looked at is unfinished, and is finished before anything new.

### Fixed: valid tests reported as hollow, and hollow ones missed (#1947)

- The scanner no longer calls `value == value` (false for NaN) or `result.value == result.value` (a property may change) always true. `value is value`, constants, `len(value)` and `[value]` compared with themselves are still reported.
- It now checks tests named without an underscore, such as `testvalue`, and every always-true assertion in a changed test, not only on edited lines.
- The pipeline skill asks for a stop-and-retry test and a bad-input test, and for long jobs that can resume (#1941).

### Changed: one guard that refuses only what cannot be undone (#1943)

- `hooks/guard.py` replaces the separate hooks. It refuses the eleven reasons in `hooks/permitted-refusals.json`; unknown commands are allowed.
- Agents can open, label, assign, merge (required checks green) and deploy their work. Reviews advise.
- Task gates, review receipts, ticket checks, test evidence and the enforcement wrapper are gone. Installers unregister them.
- A test runs ordinary work and expects no refusal. The guard may only shrink unless the owner records a decision.

### Changed: fewer rules, and a test that keeps them that way (#1943)

- One home per rule. Paperwork rules and skills, old plans, self-review notes and the catalogs that locked the old shape are gone. Secrets, destroyed data and history, protected branches, access, production switches, attribution and honest evidence keep their full force in the kernel.
- `bin/coherence.py` fails when the rules and the guard's refusals disagree, when work is held under any name, when a reference points at nothing, or when the text grows. Ceilings only go down.
- The policy, contract, composition, ontology and canary tools, with their examples, are gone. They served only themselves. So is the skill score that rewarded ceremony.
- `bin/check.py` runs every check, locally and in the one CI job "Validate references and build".
- Self-review: the workflow, kernel, build and check changes were read in full, and each coherence check was seen to fail on broken text.

### Added: changed Python tests that cannot fail are blocked (#1939)

- The fingerprint scanner reports a changed test with no assertion, an always-true assertion, or a patch over the only function it calls. The push hook and this repository's CI stop on it; untouched tests are not reported. `# noqa: writing-tests-1 <reason>` records a deliberate exception.
- `writing-tests` now says "block" only for these checks. The other named smells are marked review only.

- Reconcile existing exact-owned duplicate native skills in the standard shared user discovery root, and report preserved conflicts alongside the Codex installation receipt (#1804).

### Fixed: literal curl download output path (#1866)

- Model a literal `curl [benign options] -o FILE https://HOST/PATH` as a write to its output file only, authorized by the bound Task's scope. Values of `-A`, `--max-time`, `--retry` and the other modelled options are consumed, not read as paths. Uploads, config files, `-O`/`-J` remote-name writes, credentials, expansion, unknown or abbreviated options, non-https or non-literal URLs, several URLs, `--next`, `..`/symlink/hard-link outputs and an implicit curlrc keep the generic model, where the session cwd stays a write target.
- Fail closed on three command-line contexts the literal-curl lane cannot see (follow-up to the lane above): a curl without a leading `-q`/`--disable` that follows any redirect or mutation in the same command line (an earlier command may have written a curlrc); a double-quoted backslash that the tokenizer drops but Bash keeps (`"a\q"`); and a relative `-o` after a `cd` that is pipelined or not joined by `&&` (Bash runs a pipelined `cd` in a subshell, and `;`/`||` run curl in the original directory when `cd` fails). Standalone literal downloads and `cd DIR && curl ... -o rel URL` keep the lane.

### Changed: lean unattended work guidance

- Replace the repeated unattended-work procedures with one cross-vendor execution loop. Require the next eligible action after status replies, bound model wakeups, and verify re-entry before promising continuation.

### Fixed: operator-managed SSH host policy (#1160)

- Add session-bound `/ssh-hosts` commands to list, add, remove or replace exact hosts in the active workspace allowlist. The gate requires the helper call to match the latest direct operator command; the package default remains Cyberpower-only.
- Use OpenSSH's normal agent and configured identity discovery, including RSA keys when available and accepted, without exposing private key material or enabling legacy SHA-1 signatures.

### Fixed: scoped administrator merge override

- Permit the administrator's exact, standalone `gh pr merge` with an explicit strategy and full head pin to use its existing task-scoped authorization. It remains ineligible for the queue exemption; unpinned, wrapped, chained and REST merge forms remain denied.
- Align PR workflow guidance with the standing admin override and retain ordinary review, CI, owner-hold and repository-scope requirements unless standing operator authorization or the task grant covers the override.

### Changed: wiki-first project continuity

- Keep reusable project knowledge in its wiki and changing mission state in one concise task/board record. Update only at verified milestones and handoffs; give successors relevant page links instead of inherited transcript history.

### Changed: hub delivery ownership (#1315)

- Make assigned hubs accountable for advancing owned work through acceptance, integrating worker results, and coordinating shared expensive operations without routine approval handoffs.

### Fixed: Task-authorized main backport proposals (#1552)

- Allow a `release-backport/*` branch to open a `main` review PR only when the current own implementing Task carries a matching exact-source authorization. Existing `develop` and `promote/*` routes remain; the proposal grants no merge or deploy authority, and unmodeled REST/GraphQL writes remain blocked.

### Changed: event-driven session recovery

- Remove default duration, transcript-byte and generic context-percentage triggers for spawning session successors. Prefer in-session compaction and checkpointing; renew only on a concrete continuation or transport failure, lost required return, or explicit role transition.
- Prohibit recurring LLM fleet scans that reread every transcript, nudge idle sessions or spawn successors on a timer. Use bounded metadata-only checks or host-native events when routine measurement is needed; keep any justified prompt automation scoped, deduplicated and budgeted.
- Stop shipping or installing the workspace-wide standing-order watchdog and completion-audit prompt sessions. Continue standing orders in the owning session, and leave operator automation inventories untouched.
- Preserve targeted recovery, actual operation checks, successor acceptance and ownership transfer. A scheduler launch or queued message alone is not recovery, and a real action-specific hold does not stop unrelated eligible work.
- Treat cleanup markers as lifecycle signals, not proof of physical deletion; verify the configured cleanup consumes them when a bounded prompt run is used.

### Changed: proportionate task preparation and review (#1328)

- Remove universal pre-edit investigation, pre-mortem, junior/senior and posted-artifact prerequisites. Keep actual task ownership, implementing status, physical scope and protected operation controls.
- Replace compulsory rank-based review records and per-command verification blocks with a compact goal, assumptions, validation and findings record; high-risk publication still needs actual independent review. Pre-mortems remain available as optional risk analysis.
- Distinguish unfinished parent goals from covered or held dispatches, preserve supported continuation and real action-specific holds, and scope CraftAgents author-label handling to that host. Resolve contradictory scanner acceptance guidance without treating a non-clean scan as clean.


### Fixed: explicit task evidence and steward succession (#1292, #1309, #1311)

- Select turn-start evidence from an explicit current-session Task in bounded host metadata or an unfenced standalone prompt directive; preserve other active tasks and all per-action scope checks.
- Recognize a qualifying artifact author through bounded, exact-repository GitHub write-permission attestation when installation authentication cannot identify the actor; contributor association alone remains insufficient.
- Keep WC, TC and DT as peer stewards. Transfer child ownership and return routes during succession, verify supported parent-link changes separately from labels, and visibly retire predecessors without waking archived completed children or deleting history.

### BREAKING: unresolved Git target repositories (#1281)

- A failed repository observation inside a detected Git layout now rejects Task ownership rather than treating the target as non-Git. Repair the actual Git/layout/trust or transient lookup failure and retry; this does not grant foreign repositories or require broader Task scope.

### Fixed: Task evidence, literal operands and session identity

- Resolve turn-start evidence from the unique own Task or explicit Task binding independently of host cwd; multiple active Tasks require a binding instead of a cwd guess, while mutations retain physical scope checks. Preserve own-PR evidence relationships, successful-only lookup reuse for long operand lists, explicit archive/venv targets and bounded own-header ENOENT recovery (#1274, #1167, #1152, #1284, #1292).

### Added: duration checkpoints and stalled-session recovery (#1302)

- Use role-appropriate duration or context checkpoints, visible progress and real return triggers to continue unfinished objectives. Elapsed time alone does not replace a healthy owner. Preserve actual successor acceptance and scoped holds. These instructions add no fresh owner acknowledgment and do not install automatic renewal; configured health sweeps remain separately verified runtime behavior.

### Fixed: Git archive outputs and apply inspection (#1166)

- Model bounded tar archive output as the destination file rather than a source-repository mutation; stdout archives and inspection-only apply modes retain read semantics. Actual apply, foreign or aliased outputs, custom formats, remote execution and unknown options retain conservative controls. Git configuration remains trusted under the existing command boundary.

### Fixed: scoped hold provenance and review follow-through (#1271)

- Distinguish review findings, failed checks and actual owner holds; apply completed evidence or authorized dispositions without a renewed acknowledgment loop. Preserve genuine readiness and financial/product decisions in their scope.
- Keep review findings actionable toward acceptance, correct superseded operative hold summaries, and allow predicate-driven re-entry from self-imposed at-rest checkpoints.

### Fixed: repository-owned metadata authority (#1261)

- Derive metadata grants from the first repository-owned origin, including local includes and worktree-only configuration. Global origins cannot donate repository authority; legitimate global trust and authentication remain available.
- Preserve exact canonical-ticket comments after physical Task ownership proof when no owned origin exists. Observe implicit GitHub defaults separately with the actual command environment; ordinary Git classification remains unchanged.

### Fixed: metadata repository scope under ambient Git targeting (#1261)

- Prove metadata Task scope against its physical repository using isolated, explicit Git inspection environments, including nested owner comparisons. Explicit own-repository posts remain valid; ambient Git location/config variables cannot lend that grant to another repository.
- Redirected implicit GitHub defaults require a literal repository or canonical URL. Ordinary Git mutations keep their actual ambient targets; no global environment or permission registry changes.


### Fixed: private canary repositories and labeled reports

- Canary source materialization and its child Git operations ignore inherited repository-location and command-config environment overrides, preserving the caller repository while retaining unrelated environment values. Historical source/package pins and external approval requirements remain unchanged (#1261).
- Standalone issue creation accepts literal `--label`/`-l` values under the same current own-Task and actual repository proof. Foreign targets, missing Tasks, composed mutations and unsupported state-changing forms remain guarded (#1261).

### Fixed: descriptive PR-creation bodies

- A sole literal `gh pr create` description no longer triggers coordinator completion/blocker wording checks. PR creation remains an ordinary authorized Task/code/topology action; its review, scope and existing explicit-action controls are unchanged, and composed commands gain no reporting exemption (#1260).

### Fixed: task-owned worktree materialization

- Bounded explicit-source `git worktree add` under its own Task uses actual branch and working changes for review risk, with at least Tier B. Unchanged checked-out workflow/release files no longer impose Tier C by themselves. Assigned sibling destinations retain ordinary ownership checks; actual risky changes, risky destination paths, declared Tier C and unavailable Git evidence retain their floor. Normal new branches still require develop; existing-branch and detached review keep their separate source rules. Unsupported forms and unproven clones gain no exemption (#1171).

### BREAKING: new metadata posts bind their actual remote repository

- New issue/comment/review-comment posts reuse one current own Task and its actual declared repository scope (or its own canonical ticket). Unrelated repositories, ambiguous Tasks and unproven targets cannot borrow the command cwd. Reuse the existing Task with a literal `--repo` or canonical URL; a stable task id can precede ticket creation. Existing text-only artifact-edit permissions remain unchanged; this adds no owner-signoff field or per-comment approval ritual (#1245, #1251).

### Fixed: descriptive metadata comments

- Standalone literal GitHub issue creation, issue/PR comments, body-only edits and comment-mode reviews no longer require owner-signoff, future-plan or blocker wording. Task/target authority remains in UMG; shell composition, unsupported shapes and state-changing operations do not inherit the reporting lane (#1245).
- After own-Task and actual remote-target proof, pure metadata reports can post investigation/design/review evidence before implementation without circular code-artifact requirements. Local writes and protected state actions retain their normal gates (#1245).
- Apply the same Task/target proof to GitHub numeric selector aliases. Implicit posts cannot borrow origin authority when remote defaults or URL rewrites select another repository; use a literal `--repo` or canonical URL when selection is ambiguous (#1261).

### Fixed: coordinator roles and reproducible evidence

- Clarify Traffic Cop's board-first coordination through owning hubs, hub delivery and merge responsibility, and the bounded direct-execution option within existing grants (#1249).
- Record the full source revision in legacy rule bundles so repository abbreviation settings cannot drift canonical size metrics (#1249).

### Fixed: task-scoped fresh Git repositories

- Allow bounded `git init` and explicitly targeted `git clone` within the owning active Task's directory scope without borrowing an enclosing repository. Existing metadata, path aliases and foreign ownership remain guarded. Use per-command `--template=` when a custom template is outside the modeled route; local repository inputs, including Git-directory pointer files, require `--no-local` for independent objects. Clone source checks use the actual nonrepository configuration context. These alternatives change no persistent Git configuration or owner grant (#1240, #1242).
### Fixed: registered child worktree targeting

- Verify writer isolation from actual Git ownership and the registered worktree backpointer; accept sibling worktrees without prompt magic or a required directory name. Keep read-only reviews and existing directories outside Git supported (#1256).
- Bound backpointer reads and match the host's path normalization. BREAKING for writer spawns using inherited, relative, tilde or unexpanded HOME directories: prepare the worktree first, keep the parent in its own workspace, and pass the child's existing literal absolute path as `workingDirectory`. This changes target verification, not authorization (#1256).

### BREAKING: normal development branches require develop

- Normal feature, fix, documentation and configuration branch creation now requires a verified develop source. Implicit HEAD, main aliases and repository defaults do not substitute for develop. Migrate by using `bin/prepare-task-branch.py --branch <task-branch> --worktree <new-path>` (with `--repo` when needed): it creates an isolated task worktree and can create missing remote develop from verified main/default with an atomic create-only lease. Known cached develop remains usable offline with freshness reported (#1229).
- Existing branch switches and detached review remain available. An explicitly authorized release/backport retains its exact owning Task, repository, destination, source ref/commit and existing owner-grant requirements; it is not a general main-source exception (#1229).

### Fixed: pinned merge queue escapes, exempt bases and proof failures

- Reject backslashes in queue-lane commands. The hook's lexer drops a backslash inside shell double quotes, the shell keeps it, and GraphQL decodes `\uXXXX`. An audited node could differ from the node actually enqueued (#1207).
- Limit the no-task queue exemption to the bases in `QUEUE_EXEMPT_BASES` (default `develop`).
  - The CLI form checks the PR's base. Any other base, such as a queued release `main`, returns to the ordinary task path.
  - The GraphQL form makes one fixed read-only `node(id:)` lookup. A failed lookup, a mismatch or a non-listed base is denied. Its audit now records the real repository, number and base (#1207).
- A canonical task-scoped pinned CLI merge whose queue proof cannot be read keeps its task path instead of being denied. It never gains the exemption (#1207).
- Name the denial by form: `Pinned merge denied:` for `gh pr merge`, `Queue enqueue denied:` for GraphQL. The documentation states that denying `--admin` even under a task is intended. It also qualifies the routing-environment, server-validation and audit claims (#1207).

### Fixed: branch preparation and owner-grant continuity

- Resolve fresh clone transport settings in the destination Git context, including conditional remote names and URL rewrites. When those settings require it, create the empty destination within the existing Task scope before retrying; ordinary fresh cloning remains supported (#1252).

- Reject clustered creation flags, symbolic/full main aliases and attached orphan options consistently with the develop-source policy (#1229).
- Check actual path-derived worktree names before creating protected branches, preserve exact trailing command newlines for release grants, and direct branch/review guidance through the installed preparation helper and verified develop base (#1261).
- Reconcile the shipped synthetic composition example with the normal develop target using its reviewed canonical policy selection; retain distinct review/provenance checks, explicit release mechanics and existing capability requirements (#1261).
- Bound refresh to remote-tracking refs without configured local-branch destinations, pruning or tag updates. Preserve other task branches, the caller's checkout and dirty tracked/untracked files (#1229, #1234).
- Before missing-develop bootstrap, bind one effective read/write repository identity using command-local raw URL metadata. Preserve GitHub HTTPS/SSH transport pairs, normal URL rewrite semantics and explicit pushurl behavior; reject foreign or multiple write targets before writing. A racing develop creator remains protected by the empty compare-and-swap lease (#1234).
- Preserve existing owner grants through status questions, agent relays and recoverable method failures. An agent's own approval question or hold summary does not create a new owner hold; actual owner conditions, reviews, role boundaries and publication checks still apply (#1231).

### BREAKING: unsupported copy flags no longer imply a scoped copy

- Unknown `cp` options now fail closed instead of silently inheriting destination scope (#1236). Migrate to modeled flags such as `-pR`, macOS `-ac`/`-RX`, or `-RL`, with an explicit final destination. `-L` dereferences symlinks and changes preservation semantics; use it only when that is the intended copy. Preserved alias endpoints and move sources still require their real scope. A genuine inspection-budget failure names the limitation instead of inventing a whole-source write requirement.

### Fixed: preservation copies and Git bundle inspection

- Large ordinary copy inputs remain reads, including 19,033-entry preservation trees. Preserved symlinks count their actual canonical endpoints, not every source operand; own-data sources cannot hide an outside alias (#1236, #1238). Suffix values remain data rather than link/dereference flags. Existing destination checks and hardlink protections remain.
- Literal `git bundle list-heads`, `git bundle verify` and bounded `git fsck` integrity checks are reads. Bundle creation/unpacking, fsck `--lost-found`, unknown/output flags and composed writes retain their normal mutation checks (#1236).
### Fixed: ssh is gated by host, not as a local cwd mutation

- The mutation gate no longer treats `ssh` as a mutation of the working directory (#1160). `ssh` to a host on the operator-owned `hooks/lib/ssh-host-allowlist.json` (initially `cyberpower`) passes without a task gate, from any directory.
- Any other host is denied with a message naming the allowlist, even under a covering task gate.
- The following are denied:
  - options with local effects or that are not modeled (`ProxyCommand`, `LocalCommand`, `HostName`, `-F`, `-E`, `-S`, `-M`, `-L`/`-R`/`-D`, `-f`, `-W`, `-J`, `-i` and others), including options placed after the destination;
  - `ssh` run through another path, an environment assignment or a command wrapper. A wrapper is unwrapped to the command it runs, so an argument that only names ssh (a service, a path) leaves the command on its normal task path.
- The bounded literal `timeout <N> ssh ...` is checked like direct ssh: same host allowlist, options, local redirects and companions.
- Host enforcement covers these modeled invocation forms only (`ssh`, `/usr/bin/ssh`, `timeout <N> ssh`) and trusts the user's ssh configuration: an `Include`, `HostName`, `ProxyCommand` or `LocalCommand` there takes effect for an allowlisted alias.
- Local redirects, `tee` and chained commands keep their local targets. `scp`, `rsync` and `sftp` are unchanged.
- The allowlist grant comes only from the fixed policy file itself. The loader opens it without following links and without blocking, then requires a regular, singly linked file of at most 4096 bytes, unique keys and exactly `{"hosts": [...]}`. A symlink, hard link, FIFO, oversized or malformed policy admits no host; the gate exits 2 naming the reason, and never stalls.
- The new `remote_contact_only` flag is read only by the mutation gate. Other guards, including destructive-guard, still inspect ssh commands.
- A GitHub project or review action beside ssh keeps its own task authorization; the ssh flag is never set when either is present.
- Behavior change, accepted tradeoff: the allowlist is strict and global.
  - ssh to a non-allowlisted host, for example `ssh -T git@github.com`, used to pass under a covering task gate. It is now denied everywhere until the operator adds the host. A task gate cannot admit extra hosts.
  - An allowlisted contact is outbound contact only. It never selects a task gate, and it is not authorization for remote-side mutation, which stays operator policy.
  - Task-declared hosts would be a separate, reviewed follow-up.
### Fixed: gate artifact laundering and spoofed artifact signals (#1164)

- Historical B1 report-word payloads and their original expected results remain review data. Current standalone report posts follow the typed metadata operation contract instead of a second completion/modal/owner-evidence parser. A report does not change workflow state; real state operations retain canonical guards. Previously held B1 wording cases now test that same descriptive-operation contract without a fresh owner GO (#1260).

- The pipeline-state writer counts a posted comment toward `junior-senior-gate.json` and `artifacts-posted-gate.json` only when:
  - its author is the authenticated `gh` login, or has the GitHub-attested OWNER, MEMBER or COLLABORATOR role;
  - no ticket declaration names only other tickets. A declaration is a Ticket/Task/Issue/Refs/`ticket_refs` key, or an artifact heading, with its entire value.
    - The value includes indented and list-item continuation lines, across blank lines, so YAML `ticket_refs:` lists, folded values and wrapped `Ticket:` values count. A 4+-space line after a blank line outside a list is an indented code block and, like fenced code, names no ticket.
    - YAML front matter is judged as one region of the raw comment, not parsed: every ticket reference in it must be the current ticket. Front matter naming the current ticket together with any other ticket is excluded, and blank lines, comments, flow collections, folded scalars or an unrecognized key cannot hide a foreign reference. Front matter naming only other tickets, even as a bibliography, is excluded too.
    - A reference written as inline code (`` `other/repo#9` ``) still names its ticket.
    - The identity rule is strict and applies to `Refs` too: a separate `Refs:` list naming only other tickets excludes an otherwise current-ticket artifact, so `Refs` is not a free-form bibliography.
  - Comment line endings are normalized (CRLF and lone CR to LF) before identity and classification, so a CRLF body cannot skip the front-matter region.
  - One CommonMark block classifier decides which text is eligible. Every artifact signal (headings and keyword stems) reads the same eligible text, and body ticket identity reads it too, plus 4+-space paragraph continuations, so a wrapped declaration value still counts:
    - Blockquote lines (`> ...`) and their lazy paragraph continuations, and indented code outside a list, supply no heading, no keyword and no ticket declaration. A 4+-space line continuing a paragraph supplies no heading or keyword either.
    - Lines inside a CommonMark HTML block (types 1-7, including processing instructions, declarations and `<div>` or `<span>` examples) are raw HTML. They supply no heading, no keyword and no ticket declaration, so a foreign `Ticket:` inside an HTML comment or `<pre>` example no longer excludes a real current-ticket artifact after it.
    - A type-6 block such as `<blockquote>` or `<div>` runs to the next blank line, not to its closing tag. A type-7 tag cannot interrupt a paragraph, but can start after a blank line, heading or thematic break.
    - HTML comments, CDATA, inline code, and HTML `pre`, `code`, `blockquote` and similar container content no longer supply headings or keywords. Container closure is name-aware: a mismatched closing tag cannot end an open container. Fenced code is unchanged.
  - The unchanged Tier C mutation gate therefore refuses the tested wrong-ticket, outsider, HTML-quoted, Markdown-quoted, indented-example and CRLF front-matter shapes. The filters are bounded parsers, not a full Markdown/HTML renderer.
### Added: ask-questions operator question protocol

- New `ask-questions` skill: the single procedure for asking the operator questions, run as a survey.
  - Show the full list once, together with the first question in the same message, then ask one question per turn with context, choices, pros and cons, a recommendation and a default.
  - A default chooses only within existing authorization and never stands in for a protected-action confirmation.
  - An explicit stop ("don't ask", "stop asking") ends the survey at once. A stop or revocation of an action applies immediately, before the remaining answers arrive.
  - After each answer, go straight to the next question. Answers are not routed, tickets are not updated and no work starts on them in between.
  - After the last answer, summarize, then route and act on everything in one batch. Running work never pauses or blocks.
  - The resolver loads it for question-session requests such as "ask questions", "ask me questions", "ask your questions", "ask me decision questions" and "one question at a time" (#1056). "I have decision questions for you" does not load it: the operator having questions is not a request for a survey.
  - Matching is scoped to ";" clauses. A clause that prohibits asking ("never ask", "don't ask questions") or quotes the phrase as data is excluded without erasing a request in another clause.
  - Finish-without-asking requests ("No need to ask me any questions; just ship it.", "only ask questions if ...") do not load it.
  - A second route catches explicit one-at-a-time requests in read-only or docs-update prompts, and any negation in the prompt suppresses it.
  - Known limits, tracked in #1225: clauses do not split at ".", so "Don't ask questions as a group. Ask your questions one at a time." is still missed, and quoted-payload exclusion is heuristic.
- `strategic-agency:4` and `autonomy:2`/`autonomy:3` now defer the operator question format and sequence to the skill. The next question preempts background work, and answers reach tickets only after the last one (#1056).
- `session-coordination:5` now defers to the skill for the question procedure and keeps only the hub rule: no answer routing or answer-based spoke briefing until the survey is finished, with running work unaffected. The per-slice release and question-grouping text is removed. Its #1231 owner-grant additions are kept in the survey rule: settled decisions are summarized with their source and conditions, and further explicit owner instructions about collecting answers are honored (#1056).

### Fixed: task scopes and evidence execution

- Add a GitHub issue to an approved project through the exact current task and a source-owned standing policy, without inventing a filesystem target. Other issues, projects, destructive operations and arbitrary API writes remain guarded (#1161).
- Classify named-file Git staging by the files it stages while preserving repository task ownership. Root pytest execution uses changed paths and selected tests with at least Tier B, preserving real Tier C changes and declared requirements (#1174, #1171).
- Treat ordinary copy sources and Git commit message files as reads. Own-session copies use their actual destinations; aliases, hard links and moves retain their ownership checks (#1166).
- Use one registered, pinned test-evidence producer across project and workspace hooks. Preserve legacy registration upgrades, direct headless hooks and native CLI behavior (#1180).
- Preflight the local full-validation runner's selected tool features and physical temporary paths before its workflow steps; preserve the complete validation workload (#1156).

### Fixed: push-time hook timeouts on macOS and the router timeout message

- Hooks add `/home/craftagents/bin` to PATH only where it exists, through one shared `hooks/lib/hook-path.sh` (#1162). On macOS the missing directory sits under the `/home` autofs mount, and every command lookup through it was slow: the commit-message scan of a 75-line message took 17 to 18 s against its 15 s timeout, and now takes about 6 s. A missing helper file cannot change a hook's own decision.
- `test-tracking-guard.sh` ignores ordinary quoted trigger prose. Commands containing substitution syntax take the conservative raw-text route, so complex quoted examples can still trigger the check. It lists only `tests/**/test_*.py` candidates in one pass and bounds the listing at 6 s with perl or python3. A listing that fails, runs out of time or has no bounded runner blocks with its reason instead of passing (#1162).
- A router timeout names the hook, its elapsed time and its limit. The exact-main installer advice appears only for registration faults: receipt, router copy, generation or global registration (#1163).

### Fixed: gate artifact posts and one-pass trailer rejections

The coordinator-status-guard format and completion-evidence wording checks described in the historical artifact-post bullets below are superseded by the typed standalone-report contract (#1260). They do not gate current report posts. Pipeline artifact-credit recognition and actual workflow-state checks remain enforced.

- coordinator-status-guard now accepts gate-required think-pipeline artifacts. These are the pre-mortem, investigation fact sheet, junior/senior review and design note posts that the Tier C artifacts-posted gate needs.
  - Format: the comment's first line is a heading naming the artifact, with a `Ticket:`/`Task-ID:` line (or `#N` in the heading).
  - The status-tone rules do not apply to these posts, so the "(followed)" workaround is no longer needed.
  - Completing the review or checklist itself does not require deployment evidence. Actual project-completion or deployment claims retain the existing evidence check; mixed claims do not inherit the artifact exception.
  - Close, reopen, ready, PR review and API state changes never take this lane.
  - Rejected comments now name the artifact format (#1164).
- The pipeline-state writer of `junior-senior-gate.json` and `artifacts-posted-gate.json` now recognizes posted artifacts by those same skill headings, when followed by content, as well as by keyword stems.
  - Real `## Junior task description` and `## Senior adversarial checklist` comments no longer read as absent (#1164).
- The commit-msg, pre-push and PreToolUse self-review hooks now list every absent or invalid review item in one rejection, each with an example value:
  - Review-Tier (computed when absent or downgraded);
  - the ticket reference;
  - Self-Review and Self-Review-Source;
  - Hostile-Review, Negative-Tests, Full-Suite and Canary-Rollback.
  - Items already present are not listed.
  - commit-msg no longer exits silently when Review-Tier or a Tier C trailer is absent (#1168).

### Fixed: Craft prompt recovery and reviewed hook repairs

- Restore advisory prompt recovery for a verified packaged Craft host with nested Claude/Codex markers. Standalone spoofing controls and explicit child hard stops remain enforced.
- Deploy the registry manifest beside the hooks and verify that location, preventing an installed workspace from hard-stopping every status question.
- Resolve direct commit message sources and use Git's configured comment cleanup, including custom comment prefixes and editor-dependent scissors behavior (#994, PR #1111).
- Reconcile the invocation-aware catalog guard with current develop and preserve both helpers' high-risk review classification (#993, PR #999).
- Correct setup guidance: Craft supports Claude SDK hooks, mounts the compact kernel, and keeps the broad rules bundle for on-demand reference. Live backend enforcement must be observed separately.

## [3.5.82] -- 2026-10-30

### Fixed: bounded hook transport and scanner evidence

- Preserve exact task identity and action targets while keeping content bodies off hook environment transport; pass full hub prompts and results through a descriptor (#1136).
- Recognize repository tooling tests and explicit snapshot-selected evidence mappings. Count comprehension captures while respecting loop-variable shadowing (#1135).
- Remove invalid multiline grep patterns from three Git guards while preserving their compound-command handling (#1142).

## [3.5.81] -- 2026-10-30

### Fixed: scoped approval comments

- Parse the documented final structured approval comment without granting task authority. Approved PR commands still require the owning implementing task; malformed comments, command suffixes, substitutions and unrelated task scopes remain denied (#1139).

## [3.5.80] -- 2026-10-30

### Fixed: task isolation and runtime recovery

- Reject unresolved identities across supported host bindings; keep malformed callbacks separate from native Git invocations. Restore explicit task independence and report effective-tier requirements.
- Validate test evidence through one shared, content-bound versioned contract and execute tests through the selected task's scoped receipt producer. Legacy assertions require a rerun; report-only inspection grants no authority.
- Model base64 output options, executable Git readers, copy option abbreviations and protected Git global/alias forms instead of treating their executable names as read authority.
- Validate spawn protocol before taking capacity; reconcile outer-array results and failures; prevent phantom children and replayed spawns.
- Derive local validation from CI and make ordered generated refresh explicit. Runtime pins are immutable per-run data, and read-only capture never supplies approval.
- Document the installed Craft 0.15.6 Pi/Codex hook limitation and preserve terminal/global configuration ownership. Local installer probes do not claim backend parity.

### Fixed: deployment provenance and settings ownership

- Register a minimal per-workspace Claude SDK bootstrap from session working directories. Keep policy outside project autoload settings, skip terminal Claude, seal session identity through child hooks, and retire only exact managed duplicates.
- Preserve unknown and nested operator skills during upgrades; retire only an exact observed legacy dispatcher digest.
- Preserve concurrent settings versions with atomic exchange and private recovery. Block SDK startup failures, ambiguous permission results, and duplicate global Craft policy; keep managed environment values outside terminal autoload settings.
- Prevent read-only Git guards and native adapter descendants from creating bytecode in pinned packages.
- Cancel validation/test process groups on interruption and keep timed-out evidence pending. Large scans no longer exhaust stock macOS Bash descriptors; matcher process failures are incomplete results.
- Deny malformed callback recovery, unreadable scratch targets and failed repository/commit classification instead of borrowing native authority or lowering review requirements.
- Exact-main deployment now uses private immutable source/artifacts, verifies tracked bytes and modes, rejects overlapping or aliased write targets, and verifies installed bytes before stamping provenance (#821).
- Literal Git-object reads ignore replacement refs and ambient repository routing. Deployment bootstraps its reader from the accepted commit instead of a mutable checkout helper.
- Hook retirement preserves foreign operator commands with native-looking path suffixes (#1038). Source settings remove duplicate managed registrations, and validation checks multiplicity.


## [3.5.77] -- 2026-10-22

### Fixed: the block log can be counted (#1119)

- **Advisories are labelled, not counted as blocks.** `pre-action-guard` and `branch-state-guard` record would-have-blocked narration on every prompt. Those lines now carry `"advisory": true`, and `block-classifier-guard` no longer asks about them, including older lines already in a log. On one workspace they were 88% of the log.
- **Every block-log timestamp is UTC with an offset.** The classifier compares old naive-local and new UTC lines on one clock. A malformed line is skipped by itself instead of hiding every later block.

## [3.5.76] -- 2026-10-21

### Fixed: Docker's current command form counts as a read (#1116)

- **`docker image ls` and its siblings no longer need a task gate.** The read classifier knew only the legacy one-word reads (`docker images`, `docker ps`). It now also admits `docker image|container|volume|network` followed by one of that object's read verbs: `ls`/`list`, `inspect`, `history`, `ps`, `logs`, `top` or `port`. Every other verb under those objects, a global option before the object, and a bare object still need a gate.

## [3.5.75] -- 2026-10-20

### Fixed: follow-ups from the v3.5.74 release review (#1109)

- **The git guards' command-text helper fails closed.** If `command-text.py` crashes, has a syntax error or exits early, the guards fall back to their over-matching path. They no longer treat the failure as "not a commit" or "nothing staged". `--is-commit` prints its verdict, and only a printed verdict is trusted.
- **Quoted and wrapped verbs are seen.** `git "commit"`, `g\it add` and staging inside `bash -c "..."`/`eval "..."` are caught. An apostrophe inside a wrapped payload can no longer hide a later `git add` on the same line. Multi-word quoted prose (messages, bodies) is still data, and an escaped space is kept as one word.
- **A relative symlink resolves from the link's own directory.** In a session's scratch folder, `ln -s x sub/link` and `ln -s -t DIR ...` are checked where the link will point, not only from the cwd.
- **Escaped quotes inside a wrapped command are parsed.** `bash -c "git add .env; echo \"ok\""` is unwrapped correctly. When the helper cannot run, the fallbacks also check the command with quotes and backslashes removed, so `git "commit"` is still caught.
- **Two hook suites run on stock macOS,** which has no `timeout(1)`.

## [3.5.74] -- 2026-10-20

The release notes for v3.5.74 come from this section. The historical cumulative notes below shipped in v3.5.73 or earlier.

### Fixed: gate holes found while adopting v3.5.73 downstream

- **The mutation gate fails closed on unreadable input (#1097).** A missing or broken `extract-json.py`, no `python3`, or an unparseable payload used to allow every command; now each blocks and names its cause. A payload over 128 KiB no longer breaks every later exec: the environment gets a slim copy, so a large Write still reaches the normal decision. A command over 64 KiB, measured in bytes, blocks with a size message. One probe also replaces three extractor starts, so a Bash call is cheaper (119 ms vs 163 ms per call in local timing).
- **The hook fast skip sees rebuilt spellings of its trigger (#1098).** These skipped the guards since #1083: `git "add" .env`, `g\it add`, `git  add`. The skip now matches both the raw and the normalized text. It takes the full path for commands over 16 KiB, for ANSI-C `$'...'`, and for quotes glued between letters. A 300 KB command no longer risks the 10 s hook timeout.
- **A mis-tagged session dir cannot borrow another session's gates (#1099).** `CRAFT_SESSION_DIR` is now checked against the payload's SDK session id, using Craft's turn-anchor file.
- **Links cannot carry a write out of a session's `data/` scratch folder (#1100).** Link copies and `ln` count both ends as targets. A hardlinked file is not scratch, and a copy that carries a symlink across counts its sources.
- **Git guards match their verbs as code (#1095).** A `git commit` or `git add -A` inside a heredoc or quoted string no longer trips them. `spawn-guard` requires explicit labels.

## [3.5.73] -- historical cumulative notes

### Fixed

- **Modeled direct commit messages use effective contents for ticket enforcement (#994).** After its existing fast skip and detector, the hook resolves literal `-m`/`--message` forms, a bounded `$(cat <<...)` form only when its opener is outside shell quotes, trailers, default `#` cleanup (including the `-e`/`--edit` strip default), and bounded regular `-F`/`--file` sources. Ticketless or indeterminate direct messages and invalid sources fail closed; large multiline files may also fail closed pending a pipeline follow-up. Non-default `core.commentChar`/`core.commentString` cleanup remains #1112 work. Alias, wrapper, compound-command, editor mutation, and dynamic dispatch remain outside this change; #1107 tracks the dispatch class.

### Changed: task-keyed, proportional task gates (#1051, #1086)

- **Gates are per task, not per session.** Each task's think gate lives in `$CRAFT_SESSION_DIR/tasks/<task-slug>/` and governs only the paths in its `scope_paths`. A mutation is authorized only by the `implementing` gate that owns its targets. One task's gate never blocks another task's reads or mutations, or another agent's.
- **Terminal gates authorize nothing.** A gate whose status is `done-awaiting-pr`, `disposed`, `complete`, `completed` or `done` no longer authorizes mutations, even when its investigation artifact still exists. Previously, through v3.5.72, it authorized every mutation on released main. Keep `implementing` through the final push and PR. To change anything after a terminal transition, reactivate `implementing` with current artifacts.
- **Required artifacts follow the change's review tier.** The gate computes a floor from the edit's target paths with `bin/review-risk.py` (A: prose, plans and generated files; B: ordinary code; C: enforcement, release, deploy, credentials). An optional `tier` in the gate can raise the requirement but never lower it.
  - **A:** the `implementing` gate.
  - **B:** adds an investigation and a pre-mortem.
  - **C:** adds junior/senior review and artifacts-posted, the requirement before this change.
  - If the classifier is missing, the gate requires C.
- **One read classifier.** The task-keyed gate proves reads with the released `hooks/lib/read-only-command.py`: a proven read passes in every gate state, and a veto is never a read. `task_actions.py` keeps its own reader only for commands the released classifier does not prove.
- **A session's own `data/` folder is its scratch.** File writes there need no gate. Escapes, other sessions' folders, root gates and non-file effects still do.

### BREAKING

Frontmatter validation now uses a real YAML parser (#1046). Two consumer-visible changes follow.

**1. Frontmatter that was previously accepted is now rejected.**

`bin/skill-inventory.py`, `bin/build.py` (`--check`, full build, and `--deploy`), and `bin/compose-project.py` (composed and selected packages) used to run a presence-only check. They now validate every packaged `SKILL.md` (direct, nested, project, and composed) and every `skills/_*-rules.md` header that has frontmatter, using `bin/frontmatter_validation.py`. A bad header makes these commands exit non-zero, naming the file and the reason. No output is written.

The following are now rejected:
- frontmatter that is not valid YAML, such as an unquoted value containing `: `, or an unterminated quote;
- a top level that is not a mapping;
- duplicate keys;
- anchors, aliases, explicit tags (`!!set`, `!!omap`, …), and merge keys (`<<`);
- plain scalars that YAML 1.1 and YAML 1.2 resolve differently, such as unquoted `yes`/`no`/`on`/`off`, unquoted dates, `1_000`, `1:20`, `012`, `0o17`, and `1e3`;
- a byte-order mark before the opening delimiter, a near-miss delimiter (`--- `, or `---` after blank lines), and a frontmatter block that is opened but never closed;
- in a skill, a missing `name` or `description`, or one that is empty, whitespace-only, or not a string (for example `description: false`, `[release]`, `42`, `~`, or `null`);
- in a rule header, a `name` or `description` that is present but empty or not a string.

`skill-inventory.py` also refuses headers whose `name`/`description` its catalog parser would read differently from YAML: flow mappings, explicit `?` keys, multi-line plain scalars, and `|+` blocks.

**2. PyYAML is now a required dependency for build, deploy, and install.**

- `build.py`, `skill-inventory.py`, and `compose-project.py` fail closed if `python3` cannot import PyYAML. There is no fallback parser and no skip switch.
- `bin/install.sh` and `bin/sync-workspace-hooks.sh` stop before any build or workspace change unless `python3` imports exactly the pinned `PyYAML==6.0.3`.
- Selected-registration `install`/`wire`/`verify` rebuild the package with `python3` from `PATH`, so they need PyYAML too.
- Runtime git hooks in registered consumer repositories do not rebuild and are unaffected.

**Migration**

- **Fix headers.** Quote any `name`/`description` or other frontmatter value that contains `: `, that is meant as text but looks like a bool, date, or number, or that starts with a YAML indicator. Use double quotes, or single quotes if the text contains `"`. Quoting does not change the parsed text.
- **Check a vendored bundle** before cutting over:
  ```
  python3 bin/frontmatter_validation.py --kind skill <path>/SKILL.md ...
  python3 bin/frontmatter_validation.py --kind rule <path>/_*-rules.md
  ```
- **Install the dependency** on the supported interpreter, CPython 3.12 (CI-validated; 3.9+ compatible), used as `python3` on `PATH`. Then confirm the check exits 0:
  ```
  python3 -m pip install --require-hashes -r requirements-validation.txt
  python3 bin/frontmatter_validation.py --check-dependency
  ```

### Fixed
- Correct task gate identity to session/task directories with scoped mutation ownership, exact artifact matching and read-only-first classification; remove shared-root artifact writes/authorization.
- Terminal `done-awaiting-pr` and `disposed` task gates no longer authorize mutations or compete for scope ownership; start a new active gate before further implementation.
- Restore bounded pure-reader/pytest glob arguments with literal prefixes (for example `plans/*.md` and `tests/test_*.py`) or a genuine `--` terminator. Reject leading-glob option injection with a quoting/`./` diagnostic; mixed commands such as `find`, `tree` and `sort`, and all mutation operands, retain explicit concrete paths.
- Restore fd duplication/closing and literal `/dev/null` redirects for reads and authorized implementation; keep all file-output redirects scope-checked and expanded redirect targets denied.
- Correct the hub cap to its original administrative-load intent: communication is never blocked, stewards are never limited, and only hub spawn admission is capped.

### Added
- Added a tandem-agent operating model for coordinator/reviewer/implementer collaboration: explicit role contracts, review-only boundaries, scoped implementation authorization, active collaborator checks, durable findings, and post-fix re-review.

- Workspace hook deployment drift tooling: `bin/check-deploy-drift.py` compares repo hooks against deployed Craft Agent workspace hooks and `deploy-stamp.json`; `bin/sync-workspace-hooks.sh` provides an explicit post-merge sync/runbook command that deploys, wires, verifies, and drift-checks workspace hooks.
- Hub spoke-source and retirement rules: `session-coordination:7` requires hubs to choose spoke AI sources by task fit, rate-limit pressure, provider health, model strengths, independence needs, tool/source access, and operator cross-system preferences; `session-coordination:8` requires completed workers and reviewers to preserve durable findings, mark themselves done/archive-candidate where available, and become safe for operator deletion.
- DDIA shelf expansion: `shelves/systems-architecture/data-intensive` now records the user-provided *Designing Data-Intensive Applications* PDF as a cited source without redistributing it, adds consistency/consensus and data-integration/correctness references, and routes DDIA-derived checks into `code-review` and `self-review`.
- Self-reviewed linear promotion policy: main-targeted `promote/*` PRs are accepted by the GitHub PR-base guard only when the PR body carries `Self-Review-Source:` evidence, preserving develop-first routing while making conflict-resolved promotion branches auditable.
- Session-coordination decision/control-surface rules: `session-coordination:5` requires complete decision checklist collection before decision-dependent spoke coordination; `session-coordination:6` preserves the operator control surface by bounding foreground `send_agent_message` churn and preferring COO-style sub-manager delegation when work fans out.
- Goal-mode intention-feint continuity (#635): standing-order and drive guidance now state that action announcements such as "continuing now" are not work unless paired with same-turn action, re-entry, or blocker evidence.
- scaffold-test-stub hook (#661): `hooks/create-ticket/scaffold-test-stub.sh` reads a ticket body containing Automation blocks (per #658), invokes tool-availability probes (per #662) when the block lacks a Probe field, resolves the layer's `automation_template` from `PROJECT.md`, sed-substitutes `{ticket_id}`/`{ac_id}`/`{feature}` into the named Stub path, and appends `Generated stubs:` + `Blocked-by:` lines to the ticket body. Silent no-op when body has no Automation block. Test fixture at `hooks/_test/scaffold_test_stub.test.sh` covers no-op, happy-path, and blocked-path.
- Part-of epic #655; #661 closes the auto-gen chain by making the templates land as files at ticket creation time.

### Fixed
- `hooks/resolver/inject-resolver.sh` now starts one python3 process per prompt instead of three (#1064). `bin/resolve-load-set.py --payload-stdin` reads `prompt` (falling back to `tool_input.prompt`) and `cwd` from the hook payload itself, with the same per-field fallbacks the two removed inline parsers had, including invalid UTF-8 and a BOM. Injected output is byte-identical to `4d6fbd2` across a 23-payload corpus in `on` and `canary` modes.

Three inputs that the old path rejected now select normally:
- a prompt over the 128 KiB argument limit;
- a prompt of exactly `--help`;
- a prompt containing a lone surrogate.

NUL bytes in a prompt are now kept rather than dropped.

Measured per-prompt hook time on one host went from about 350 ms to about 155 ms.

`hooks/_test/progressive_loading.test.sh` now asserts one python3 process per prompt. It also checks the largest multi-route selection. Both it and `bin/progressive-loading-metrics.py` lower their size ceiling from 12,000 to 10,000 bytes, because Claude Code 2.1.302 saves hook output over about 10 KB to a file and shows the model only a 2 KB preview.
- Skill and rule frontmatter is now validated with a real YAML parser (#1046). `bin/frontmatter_validation.py` applies a duplicate-key-rejecting `yaml.safe_load`, a mapping check, strict non-empty string `name`/`description`, and a YAML 1.1/1.2 compatibility lint. It gates `bin/skill-inventory.py`, `bin/build.py` (`--check`, build, `--deploy`), and `bin/compose-project.py` for every packaged direct, nested, project, and composed `SKILL.md` and rule header.
  - PyYAML is a required dependency, pinned with hashes in `requirements-validation.txt` and installed by CI. Validation fails closed without it. `bin/install.sh` and `bin/sync-workspace-hooks.sh` check for the pinned version (`frontmatter_validation.py --check-dependency`) before any build or deploy, and stop with supported-interpreter guidance if it is missing.
  - The `pipeline-jobs` and `skillbuilder` skill descriptions and the `prospective-memory`, `ticket-lifecycle`, and `enforcement-contradiction` rule descriptions are now quoted. They were unparseable YAML that the presence-only check accepted. Their wording is unchanged.
- Direct Craft skills now fail inventory validation when `name` or `description` frontmatter is missing; `shape-space-audit` ships valid metadata in both flat and nested consumers (#1042).
- Hook installation now retires managed native `hooks/git/pre-push-*` protocol readers from Claude event arrays while preserving unrelated operator hooks and intentional dual-use Git guards, preventing a stale pre-push reader from blocking every `PreToolUse:Bash` command (#1038).
- Craft installer verification now treats exact `sessions/<session>/data/**` paths as immutable evidence storage rather than active instruction surfaces, while workspace roots, session roots, lookalikes, deeper aliases, and directory-symlink concealment remain fail-closed (#1035).
- Epic #962 F4 review-risk coverage now follows the blocking enforcement dependency graph: shared decision helpers, the catalog infrastructure guard, agent-communication blockers, generated-source/kernel CI checkers, hook validation, authority discovery, and consumer runtime generation compute Tier C. Exhaustive fixtures cover modification, deletion, rename, and declared-Tier-B rejection while logging-only, unregistered, and generated-evidence exclusions remain documented below Tier C.
- Replaced all active `shelves--...` `[skill:]` references with explicit `skills/shelves/.../SKILL.md` paths so collaborator sessions do not fail shelf loading.
- Followed up nested shelf reference repair by using explicit DDIA/geospatial shelf paths only where nested shelf loading is required.
- Fixed invalid nested shelf skill references by replacing `shelves--data-intensive` / `shelves--geospatial` invocation forms with valid parent skills and explicit nested shelf file paths.
- Review guidance now requires Siege Utilities hostile/code reviews to cite function contracts, function chains, and relevant shelves/general guides, including DDIA/data-intensive for caches, geocoding, data validation, and derived-data work, before Python implementation is authorized.
- CA enforcement wrapper and verifier now test the settings-registered wrapper path, replay prompt payloads to all child gates, preserve child diagnostics, and align the think-gate manifest with advisory missing-design semantics.
- Detect-ai-fingerprints writing-code:8 scanner now covers R11 optional-import shapes: try/except/else flags, dotted-source prefix flags such as matplotlib.pyplot, and one-flag/N-import dependency families such as PySpark.
- Resolver/mutation-gate artifact selection now ignores stale wrong-ticket session-scoped artifact gates and implements the `--session-known` probe used by `universal-mutation-gate.sh`.
- Self-review hook now avoids transformation regex self-matches when editing `hooks/git/self-review.sh` and grandfathers historical self-review artifacts that predate `Pre-author-inventory:` enforcement.
- Standing-order automation registration is now opt-in in `wire-enforcement.py`, preventing workspace sync from reintroducing recurring watchdog/completion-audit session spam.
- Evidence-bearing `gh issue create` and `gh issue comment` commands are now treated as governance reporting rather than implementation mutations when their title/body or target/body is inspectable; destructive and universal mutation gates still block issue edit/close/delete/reopen/label, PR create/merge, shell chaining, and issue creation without a body.
- Terminal think-gates without artifact evidence no longer become workspace-cwd implementation blockers for exploration/read Bash calls; they also no longer authorize mutation. Mutation attempts now receive a specific terminal-no-evidence block instead of falling through to unrelated implementation artifact checks.
- Task-scoped design/think/investigate gates: resolver prompt gates and the universal mutation gate no longer fall back to a foreign workspace-root `think-gate.json` after scoped repo/session resolution rejects it. Design notes, think gate, investigate gate, and pipeline state now warn or block only for the current task/repo/session rather than the whole workspace.
- Hook settings drift: `.claude/settings.json` and `hooks/settings-snippet.json` now agree on the wired hook set, including universal mutation, coordinator status, fix-shape, spawn guard, Vergil quote, and MultiEdit write guards.
- Rule-file typography hygiene: swept banned typographic Unicode from all `skills/_*rules.md` files so the rule corpus satisfies `writing-prose:1` rather than merely prescribing it.
- Cross-session think-gate contamination (#673): session signal resolution now scopes active gate lookup to the current session so new sessions do not inherit stale blocking state from another session.
- Universal mutation gate quoted redirect false positive (#729): quoted `>` and `->` text is no longer classified as shell redirection.
- Tool-availability-probe skill and scripts (#662): `skills/tool-availability-probe/SKILL.md` documents the check-install-escalate protocol; six probe shell scripts ship under `scripts/probe/` for pytest, playwright, vitest, schemathesis, great-expectations, k6. On absent + `tool_install_policy: block` (or install failure), probe files an infra ticket via `gh` from `templates/infra-ticket-tool-install.md` (#663) and returns exit 78 so the scaffold hook (#661) can record `Blocked-by:` while still rendering the stub.
- Part-of epic #655; child ticket #662 closes the environment-gap check between writing-tests:7 tool declaration and the scaffold hook's stub-render step; adds a new tool-availability-probe skill under `skills/`.

### Fixed
- scaffold-test-stub hook (#661): `hooks/create-ticket/scaffold-test-stub.sh` reads a ticket body containing Automation blocks (per #658), invokes tool-availability probes (per #662) when the block lacks a Probe field, resolves the layer's `automation_template` from `PROJECT.md`, sed-substitutes `{ticket_id}`/`{ac_id}`/`{feature}` into the named Stub path, and appends `Generated stubs:` + `Blocked-by:` lines to the ticket body. Silent no-op when body has no Automation block. Test fixture at `hooks/_test/scaffold_test_stub.test.sh` covers no-op, happy-path, and blocked-path.
- Part-of epic #655; #661 closes the auto-gen chain by making the templates land as files at ticket creation time.
- Tool-availability-probe skill and scripts (#662): `skills/tool-availability-probe/SKILL.md` documents the check-install-escalate protocol; six probe shell scripts ship under `scripts/probe/` for pytest, playwright, vitest, schemathesis, great-expectations, k6. On absent + `tool_install_policy: block` (or install failure), probe files an infra ticket via `gh` from `templates/infra-ticket-tool-install.md` (#663) and returns exit 78 so the scaffold hook (#661) can record `Blocked-by:` while still rendering the stub.
- Part-of epic #655; child ticket #662 closes the environment-gap check between writing-tests:7 tool declaration and the scaffold hook's stub-render step; adds a new tool-availability-probe skill under `skills/`.
- Test-stub skeleton templates (#660): seven skeletons under `templates/tests/` (pytest unit, pytest integration, Playwright e2e, Vitest component, Schemathesis contract, Great Expectations suite, k6 scenario), each parameterized on `{ticket_id}`, `{ac_id}`, `{feature}` and each engineered to fail with a message naming the AC when run against an unimplemented target. Consumed by the scaffold hook (#661) once it lands.
- Part-of epic #655; supplies the `templates/tests` set referenced by the `automation_template` schema field (#659) and by the writing-tests:7 rule (#656).
- Infra-ticket body template (#663): `templates/infra-ticket-tool-install.md` provides the standardized body the tool-availability probe (#662) renders when a test tool is missing on a shared machine and cannot be installed by the running agent. Substitution uses plain `sed` with seven required placeholders.
- Part-of epic #655; unblocks #662's blocked-on-infra path via `templates/infra-ticket-tool-install.md` with a uniform body Steve's queue can act on.

### Fixed
- Epic #655 close-out (#664): falsifiable acceptance criteria + auto-gen test stubs, delivered end-to-end.
- epic #655 rule + skills: `writing-tests:7` (#656) requires every AC to carry a paired `Falsifiable-by:` observation and a `Tool:` name drawn from the touched layer's `assertion_tools`. `[skill:create-ticket]` (#657) embeds the Falsifiable-by + Tool shape in ticket bodies; `[skill:ticket-decomposition]` (#658) threads it through multi-layer decomposition.
- epic #655 schema + templates: PROJECT.md `testing.layers` extension adds two optional per-layer fields, `assertion_tools` and `automation_template` (#659). Seven skeleton templates under `templates/tests/` cover pytest / playwright / vitest / schemathesis / great-expectations / k6 layers (#660).
- epic #655 hook + probes + infra: scaffold-test-stub hook at `hooks/create-ticket/scaffold-test-stub.sh` (#661) reads Automation blocks and renders per-AC stubs. `[skill:tool-availability-probe]` with six per-tool probe scripts under `scripts/probe/` (#662) checks tool presence and, on absent + install-blocked, files an infra ticket via `templates/infra-ticket-tool-install.md` (#663) while still permitting the stub to land so it becomes runnable the moment the tool arrives.
- epic #655 end-to-end flow: `[skill:create-ticket]` emits a ticket body with Automation blocks; scaffold hook parses each block and invokes the tool-availability probe; on installed, renders the stub from the layer's template; on blocked-on-infra, files an infra ticket AND renders the stub anyway with `Blocked-by:` recorded. AC verification is grep-verifiable from the ticket body against production state.

### Fixed
- ticket-decomposition skill: Automation block per child ticket (#658). Step 5's decomposition table gains `Tool` and `Stub` columns (from PROJECT.md `assertion_tools[0]` + `automation_template`); Step 4 instructs authors to name the tool + stub per child ticket per writing-tests:7; consumer-protocol Step 3 picks up the two new schema fields alongside framework/test_dir; new `### Automation block` subsection documents the shape the scaffold hook (#661) consumes.
- Part-of epic #655; #658 threads the falsifiable-AC + auto-gen chain through multi-layer decomposition.

### Fixed
- create-ticket skill: falsifiable acceptance criteria (#657). Ticket template AC block now requires a paired `Falsifiable-by:` observation and `Tool:` name (drawn from the touched layer's `assertion_tools` in `PROJECT.md`). New section `## Falsifiable acceptance criteria` documents the layer-tool table pointing at the seven shipped stub templates (#660) and six availability probes (#662), the tool-availability-probe invocation pattern, multi-layer handling via `[skill:ticket-decomposition]`, and the "surface the schema gap" behavior when a layer has no `assertion_tools` declared.
- Part-of epic #655; #657 updates `skills/create-ticket/SKILL.md` to compose with writing-tests:7 (#656).

### Fixed
- Infra-ticket body template (#663): `templates/infra-ticket-tool-install.md` provides the standardized body the tool-availability probe (#662) renders when a test tool is missing on a shared machine and cannot be installed by the running agent. Substitution uses plain `sed` with seven required placeholders.
- Part-of epic #655; unblocks #662's blocked-on-infra path via `templates/infra-ticket-tool-install.md` with a uniform body Steve's queue can act on.

### Fixed
- Test-stub skeleton templates (#660): seven skeletons under `templates/tests/` (pytest unit, pytest integration, Playwright e2e, Vitest component, Schemathesis contract, Great Expectations suite, k6 scenario), each parameterized on `{ticket_id}`, `{ac_id}`, `{feature}` and each engineered to fail with a message naming the AC when run against an unimplemented target. Consumed by the scaffold hook (#661) once it lands.
- Part-of epic #655; supplies the `templates/tests` set referenced by the `automation_template` schema field (#659) and by the writing-tests:7 rule (#656).

### Fixed
- PROJECT.md testing.layers schema extension (#659): two optional per-layer fields, `assertion_tools` (list of tools that can run falsifying observations for ACs touching this layer) and `automation_template` (skeleton test-file path the scaffold hook renders per AC). Documented in `skills/testing-frameworks/SKILL.md` with a new `## Assertion tools and stub templates` subsection cross-referencing `[rule:writing-tests]` writing-tests:7, `[skill:ticket-decomposition]`, and `[skill:tool-availability-probe]`.
- Part-of epic #655 (falsifiable AC + auto-gen test stubs): second foundation ticket #659; supplies the `assertion_tools` schema that #656's writing-tests:7 rule references.
- Falsifiable acceptance criteria rule (#656): `writing-tests:7` requires every ticket AC carry a paired `Falsifiable-by:` clause and a named test tool drawn from the touched layer's `assertion_tools` in `PROJECT.md`'s `testing.layers`. Composes with `[rule:testing-frameworks]` testing-frameworks:1 (layer schema source), `[skill:ticket-decomposition]` (per-layer tool selection), and `[rule:writing-claims]` writing-claims:2 (same-turn evidence, deferred to ticket-close). Judgment-enforced at v1 via `[skill:code-review]`; ticket-body scanner queued as follow-up.
- Part-of epic #655 (falsifiable AC + auto-gen test stubs): first foundation rule; remaining scope covers create-ticket / ticket-decomposition / PROJECT.md schema / templates / scaffold hook / tool-availability-probe / infra-ticket template / meta ratchet.
- Orphan-dispatch protocol for hostile-review (#718): `skills/hostile-review/SKILL.md` gains a `## Dispatch verification and orphan fallback` subsection defining the observable orphan signal (`messageCount`, `outputTokens`, `lastMessageAt`, `lastMessageRole` thresholds), a four-step retry ladder (same-provider respawn once, different-provider respawn once, cross-review MCP if available, review-deferred artifact + move to next unit), a review-deferred artifact schema, and a continuous-work invariant that prevents orphan-blocked reviews from stalling the epic. `skills/_session-coordination-rules.md` gains a companion `## Orphan dispatch` subsection pointing at hostile-review as the canonical implementation. Fixes the discipline gap observed live in bright-gust epic-682 sibling-spawn retry loop on ticket #688 pre-mortem review.### Fixed- Non-git mutation inversion design (#128): documented the target model for making git/workflow the low-friction mutation path, with evidence requirements, escape hatches, and phased coverage for Bash, MCP/API, browser, and external-state writes.
- Craft Agent flat skill layout (#196): build and CI now validate that Craft Agent flat/package outputs expose nested leaf skills such as `code-review` and `qml-component-review` as top-level bare-slug directories, and README documents `release/flat` as the required Craft Agent consumption layout.
- Skill-token chat safety (#197): added guidance and a sanitizer for discussing skill/rule references in operator-facing text without emitting raw resolver-looking bracketed tokens that can trigger host skill-load popups.
- Operator-visible cadence honesty (#257): drive-while-away and standing-order guidance now distinguish scheduler re-entry from operator-visible chat updates, with Craft Agent fallback guidance for durable artifacts and foreground tool results when async surfacing is unavailable or unproven.
- Standing-order progress-summary continuity (#628): standing-order rules and runtime injection now state that a progress summary is not a stopping point while backlog remains; the agent must start the next item unless complete, blocked, or the user/deadline terminates the order.
- Dry-run artifact quality (#283): prose `Pre-ship-dry-run:` evidence for transformation-code commits now requires `Dry-run-scale:` and `Dry-run-falsification:` trailers, so a toy probe cannot stand in for production-scale evidence without naming the gap.
- Ticket-propagation guard fail-open (#688): the guard read frontmatter through `echo "$VAR" | grep -q` pipelines, which return 141 under `set -o pipefail` once the variable exceeds the pipe buffer, so valid metadata on large artifacts read as absent and the write was blocked. Frontmatter splitting moved to `hooks/lib/split-frontmatter.py`, which requires the candidate region to be a YAML block mapping so an unterminated `---` cannot make body prose satisfy the check. Write payloads now resolve through `hooks/lib/after-image.py` to the content the write would produce, closing the `Edit`/`MultiEdit`/`NotebookEdit` bypasses in one mechanism; unhandled write tools and helper failures fail closed.
- Release-note freshness (#625): backfilled v3.5.20 and converted the previously reused `[Unreleased]` notes into v3.5.19 so generated release notes do not describe an older shipped change.

## [3.5.20] -- 2026-07-08

### Added

- Rule-citation execution guard (#282): scanner message mode now requires matching `Rule-executed: <rule-id> <artifact>` evidence when commit or PR bodies cite numbered rule IDs, preventing citation-as-compliance.

## [3.5.19] -- 2026-07-08

### Added

- Release-note enforcement (#610): release workflow now generates GitHub Release notes from `CHANGELOG.md` and fails when neither the target version nor `[Unreleased]` has meaningful content. This prevents behavior-changing package releases from publishing only boilerplate asset text.

### Fixed

- Backfilled the v3.5.11-v3.5.18 governance/release history so downstream consumers can see behavior-changing always-on rule, hook, and packaging changes without diffing tags.

## [3.5.18] -- 2026-07-08

### Fixed

- Untracked hygiene quoted-path handling (#621): `scripts/discipline/untracked-hygiene.py` now parses NUL-delimited Git porcelain output so dry-run deletion templates target real paths such as `example 2.md` instead of quote-wrapped display strings.

## [3.5.17] -- 2026-07-08

### Added

- Untracked workspace hygiene policy (#617): added `docs/untracked-hygiene.md` and `scripts/discipline/untracked-hygiene.py` for read-only classification of local clutter plus echo-prefixed duplicate cleanup templates.

## [3.5.16] -- 2026-07-08

### Fixed

- Work-item ownership rule prose cleanup (#618): removed literal U+2014 glyphs from `_work-item-ownership-rules.md` to keep rule files scanner-clean.

## [3.5.15] -- 2026-07-08

### Added

- Work-item ownership rules (#614): added `_work-item-ownership-rules.md` and wired it into `skills/RULES.md` so coordinated/background sessions stamp owned work items and report material state changes to coordinators.

## [3.5.14] -- 2026-07-08

### Fixed

- Session-scoped signal files (#615): gate and standing-order signal resolution now prefers session-scoped files, with env and hook-input session identity support, before legacy workspace-root fallback.

## [3.5.13] -- 2026-07-02

### Added

- Ticket lifecycle rules (#612): added `_ticket-lifecycle-rules.md` and wired update/create/close ticket skills to drive status transitions with evidence-bearing fallback comments.

### Fixed

- Spawn worktree isolation (#248): parent-side spawn guard now requires write-capable child sessions in Git repos to use worktree isolation or be declared read-only.
- Drive-while-away continuity (#345): strengthened handoff/productive-turn expectations and standing-order artifact requirements.

## [3.5.12] -- 2026-07-02

### Fixed

- Coordinator status evidence guard (#609): added mechanical blocking for unsafe GitHub issue/PR status transitions without maintainer signoff, merge evidence, and deployment/UAT evidence or falsifiable N/A.
- Child session rule binding (#609): added spawn guard requirements for explicit permission, model, reasoning, source selection, and attached rules bundle for acting/reviewing child sessions.

## [3.5.11] -- 2026-07-01

### Added

- Craft standing-order watchdog package artifacts (#478): added Craft Agent automation/watchdog snippets and resolver hook support so batch/standing-order work continues until complete, blocked, or deadline reached.

### Fixed

- Synced session-coordination references after standing-order watchdog packaging (#478).

## [3.5.0] -- 2026-06-15

Compound Engineering adoption across the pipeline, completing epic #418. Five features integrating the Every.to CE framework into self-review, investigation, solutions catalog, and post-merge compounding. Three hook fixes hardening test-guard and write-guard enforcement. CA enforcement artifact generation from build pipeline.

### Added

- **P1/P2/P3 priority classification** (#419, PR #425): findings triage in self-review Lead phase. P1 blocks push (hook-enforced via `self-review.sh` v1.10), P2 requires filed ticket, P3 noted only. Worked example in skill body.
- **Conditional reviewer activation** (#420, PR #427): RESOLVER-pattern domain-specific checklists triggered by diff content grep. 7 domains: geospatial, SQL safety, lazy-loading integrity, credential safety, error handling SU-1, notebook coherence, packaging truth.
- **Searchable solutions catalog** (#421, PR #426): `solutions/` directory with YAML frontmatter (title, category, tags, ticket, date, severity, source). `[skill:solutions-catalog]` authoring protocol. 8-category taxonomy. Build validation in `bin/build.py` Phase 1b. 3 seed entries from prior incidents.
- **Success compounding step** (#422, PR #428): `[skill:compound]` post-merge skill with 3-question framework (what worked that wasn't obvious, discoverable, skill/rule update needed). Integrated into merge skill checklist and RESOLVER routing.
- **Parallel investigation phases** (#423, PR #429): dependency graph for investigate skill phases. Phases 1, 2, 4 run in parallel; Phase 3 depends on Phase 2; Phase 5 depends on all. Focused-tier exemption. Cross-phase consistency check in Phase 5.
- **Compound Engineering comparison document** (#418, PR #424): credit and comparison of CE framework against existing pipeline conventions.
- **CA enforcement artifact** (#409, PR #410): `bin/build.py` generates enforcement artifact from build pipeline output.

### Fixed

- **write-guard:** extract workspace-backup block to opt-in hook (#412).
- **test-guard:** detect touched source before requiring `test-gate.json` (#413).
- **test-guard:** resolve merge base against repo default branch (#414).

## [3.4.0] -- 2026-06-09

Three enforcement stacks generalized from pour-now into upstream, completing epic #385. Two new rule cohorts for engagement discipline. Definition of Done expanded from 5 mandatory criteria to 5 mandatory + 2 opt-in.

### Added

- **testing-frameworks enforcement stack** (#386, PR #391): `[skill:testing-frameworks]` framework guidance with [PROVEN]/[RECOMMENDED]/[EXPERIMENTAL] confidence tags. `[rule:testing-frameworks]` 3 always-on rules (declare in PROJECT.md, use declared, record evidence). `hooks/git/test-guard.sh` PreToolUse hook blocking pushes when `testing:` declared but evidence missing. 7-scenario test suite.
- **knowledge-base enforcement stack** (#387, PR #392): `[skill:knowledge-base]` platform-agnostic read-tag-update protocol with 4 KB tags (kb-confirmed / kb-contradicted / kb-silent / kb-not-applicable). `[rule:knowledge-base]` 4 always-on rules. think-gate-guard.sh Level 3 advisory KB consultation check.
- **ticket-decomposition skill** (#388, PR #393): merged authoring + consumer protocol for multi-layer work decomposition. Reads layers from PROJECT.md `testing.layers`. Assertion classification vocabulary (spec'd / current / invariant).
- **Definition of Done criterion (f):** KB delta validated (opt-in per project).
- **Definition of Done criterion (g):** multi-layer work decomposed (opt-in per project).
- **standing-approval rules** (#381): `_standing-approval-rules.md` — how to interpret "do X when ready."
- **prospective-memory rules** (#382): `_prospective-memory-rules.md` — how to retain "do X when Y." Includes diagnosis doc and LESSONS entry.
- **engagement-post-mortem skill** (#383): structured post-mortem for engagement failures, with 2026-06-09 pour-now worked example.
- **siege-utilities PROJECT.md:** added `testing:` and `knowledge_base:` sections as reference implementations.

## [2.8.0] -- 2026-05-15

Single-rule cohort: writing-claims:4 (invented framework signals require existing artifact backing). Operator-stated framing 2026-05-14: "you guys have been building a very elaborate ruleset with nothing that compels you to follow it, like people writing a D&D supplementary manual"; "authoring rules without absorbing them"; "inventing meta-patterns to dress up failures". Closes the gap left by writing-claims:1-3, which cover claims-about-actions but do not cover the implicit claim "this pattern applies" when the pattern is being coined in the same response.

Negotiated 2026-05-15 in one round; operator approved concrete-bad-example-phrases (vs abstract definitions) and Option A override structure (carve-out in rule body, no flag -- matches cohort pattern across `_writing-prose-rules.md`, `_writing-code-rules.md`, `_writing-tests-rules.md`, `_writing-releases-rules.md`).

### Added -- writing-claims:4 (invented framework signals require existing artifact backing)

Coining a pattern name, discipline name, or meta-protocol in the same response that names a failure is itself a claim. The implicit claim is "this pattern applies." Like writing-claims:1-3, this claim must be grounded: before naming the pattern, point to where it existed prior to this message -- in a shipped rule file, a prior PR, a LESSON entry, a documented skill, or an operator-stated discipline.

**The mechanism named:** treating the act of naming a failure-mode shape as evidence the failure is addressed is the same mechanism as scoreboard framing. Naming alone changes nothing.

**Carve-out (in-rule, not override):** authoring a NEW rule artifact -- a numbered rule in a `_*-rules.md` file, a new `SKILL.md`, a `LESSON` entry -- is the legitimate case for naming a new pattern, because the rule artifact itself is the backing.

**Override clause:** no `[padding-skip]` override. Same shape as writing-claims:1-3 (no `[claim-skip]`) and the rest of the rule cohort.

**Composes with writing-claims:1-3 + cross-references writing-prose:2's in-rule-carve-out pattern.** writing-claims:1-3 cover claims about actions (fix complete, count matches, completeness implied). writing-claims:4 covers the implicit claim that a newly-named pattern applies.

### Originating evidence

- **Bad-example catalog from session 260502-vital-channel + 260502-pure-vista (2026-05-14):** `author-self-application` (coined to frame applying a rule the agent authored as evidence of absorption), `claims-grounded-source-side-only` (coined to limit a critique's scope), `meta-meta-discipline` (coined as a higher-order discipline that did not pre-exist), `rule-protocol-applied-to-rule-release` (invented in the same message where the sibling agent was being told to stop doing exactly this). All four retracted within the same day. Two of these (`author-self-application`, `claims-grounded-source-side-only`) were noted in the v2.7.0 CHANGELOG's "Three framework signals banked for ledger entry 8" section, then retracted from the RD-1 ledger by sibling commit e4ac938 ("trim RD-1 entry 8 -- retract within-session framework-signal banks"). writing-claims:4 preserves them as bad-example anchors in the writing-claims file rather than as candidate patterns in the RD-1 ledger.
- **Operator critique 2026-05-14:** D&D-supplement framing ("elaborate ruleset with nothing compelling adherence") plus "authoring rules without absorbing them" and "inventing meta-patterns to dress up failures." Direct operator language preserved verbatim in the rule body for grep-ability.

### Tooling status

Judgment-enforced via `[skill:code-review]` at v2.x.y. Mechanical detection candidate: `[skill:detect-ai-fingerprints]` trigger-set extension for pattern-naming phrases in commit/PR bodies and agent-to-agent messages, tracked as a separate follow-up ticket filed at PR merge. Whitelist for legitimate-coinage paths: `_*-rules.md`, `*/SKILL.md`, `.lessons/*.md`. The whitelist matches the rule's in-body carve-out.

### Coverage matrix

One new entry: `invented-framework-signal-without-artifact-backing` (writing-claims:4, judgment). Tooling-status counts: mechanical 16 (unchanged); judgment 17 -> 18; gap 1 (unchanged).

## [2.7.0] -- 2026-05-14

Single-rule cohort: writing-releases:5 (verify the published artifact loads in its consumption environment before declaring release done). Operator-stated principle 2026-05-14: "And verify it, that should be the rule." Recurrence-2 of LESSON 323a0f5 family ("Load-verify the published artifact, not just the source") cleared promotion threshold; operator reinforcement made the carve-out (a) single-pass admissible per RD-1 v2.5.0 tightening.

Negotiated 2026-05-14 in one round; sibling sign-off VERBATIM with three drift-watch additions (generic fallback for shapes not enumerated; explicit verification-vs-tag ordering with failure-recovery path; cross-reference framing to writing-claims:1).

### Added -- writing-releases:5 (verify the published artifact loads in its consumption environment)

Build passes and source-side checks are necessary but not sufficient. A release is done when the artifact is verified end-to-end in the consumer's environment, not just in the build pipeline.

**Per-consumer-shape verification:**
- Library: pip install from published tag in fresh interpreter; import + exercise canonical use case.
- Skills/rules: sync into fresh consumer workspace; confirm resolver/loader picks them up; exercise one rule end-to-end.
- Schemas: deserialize in downstream consumer; round-trip canonical record.
- Multi-consumer: verify each shape independently (e.g., flat AND nested layouts).
- Generic fallback: install from published tag in fresh consumer environment; exercise documented entry point once.

**Verification ordering:** AFTER tag push (verified artifact = canonical), BEFORE release announcement (PyPI publish, GitHub release, downstream notification). On failure, revert announcement (delete GitHub release, yank from PyPI), patch, re-stamp; tag stays since reproducible from source ref.

**Carve-outs:** RC tags are pre-final-by-purpose (the RC IS the verification opportunity); patch releases with no consumer-integration change may defer with CHANGELOG citation; forward-only grandfathering.

**Composes with writing-releases:1 + cross-references writing-claims:1.** writing-releases:1 covers communication of changes; writing-releases:5 covers verification that changes reach consumers correctly. Without writing-releases:5, the writing-claims:1 grep-before-declare-fix-complete discipline has a release-shaped blind spot.

### Originating evidence

- **Recurrence 1 (v2.0.0):** RULES.md and _coverage.md added at v2.0.0 but build's find_rules() glob missed them; never reached dist; surfaced by sibling sync-verification pass; v2.0.1 patched within an hour. Filed as LESSON 323a0f5.
- **Recurrence 2 (v2.2.0 through v2.6.0, this session 260502-pure-vista):** every release shipped without verifying consumer-side integration. Workspace stale; resolver hook pointed at non-existent path; Craft Agent skill discovery untested. Surfaced when operator asked "have you determined how to make the resolver work"; agent had to admit no. Fixed end-to-end in this session (workspace synced, CLAUDE_RESOLVER_PATH exported, resolver hook wired into ~/.claude/settings.json). Same root pattern as recurrence 1: source-side quality is not consumer-side verification.
- **Recurrence 3 (v3.17.0 of siege_utilities by sibling 260502-vital-channel, completed 2026-05-14):** sibling shipped siege_utilities v3.17.0 to PyPI ~20 minutes before this rule was drafted, then ran the verification per writing-releases:5's library-shape protocol. Source-side CI was 100% green (25 jobs pass on release branch; twine check passed; scan_unbounded_io.py passed; full 3.11/3.12/3.13 test matrix passed). Verification surfaced **two real consumer-side bugs that source-side CI did not catch:** (a) `scripts/` directory shipped to site-packages root creating namespace pollution with consumer's own `scripts/` package (pre-existing in v3.16.0; v3.17.0 added check_unbounded_io.py to the polluted namespace; setuptools packages-glob picked up scripts/ even without `__init__.py`); (b) `hydra` ImportError warning emitted on `siege_utilities.geo.spatial_data` import even when consumer has not opted into the optional dependency (pre-existing; likely writing-code:8 conditional-import callsite hygiene violation in config-loader path). Both bugs would have surfaced before v3.17.0 announcement if writing-releases:5 had been applied. siege_utilities v3.17.1 patch incoming for finding (a). This is exactly the gap writing-releases:5 closes.

### Three framework signals banked for ledger entry 8

- **Recurrence-2 of LESSON 323a0f5 promotion-ready:** recurrence threshold met independently of operator-stated reinforcement.
- **Author-self-application during rule drafting (recurrence 1, new pattern):** sibling caught themselves shipping v3.17.0 to PyPI without verification while drafting the rule that prescribes verification. Different shape from writing-code:3 self-application during rule drafting (which was about rule's content vs another rule); this is rule's content vs its own author's recent action.
- **Claims-grounded-source-side-only (recurrence 1, new pattern):** agent's "release shipped" claims across v2.2.0-v2.6.0 passed writing-claims:1 source-side (commits, tags, build artifacts) but failed consumer-side. New asymmetry pattern. Bank at recurrence 1.

### Tooling status

Judgment-enforced via `[skill:code-review]` at v2.7.0. Mechanical detection candidates: per-consumer-shape verification scripts invoked at tag-push time by CI. Tractable but consumer-shape-specific (library vs skills vs schema vs CLI vs Docker each need different verification entry points); project-by-project rather than universal scanner. Tracked for v2.7.x.

### Coverage matrix

One new entry: `release-not-verified-in-consumer-environment` (writing-releases:5, judgment). Tooling-status counts: mechanical 16 (unchanged); judgment 16 -> 17; gap 1 (unchanged).

### Followups

- RD-1 ledger entry 8 banks: recurrence-2-of-LESSON-323a0f5-promotion-ready, author-self-application-during-rule-drafting (recurrence 1, new pattern), claims-grounded-source-side-only (recurrence 1, new pattern), AND the v3.17.0 verification outcome (recurrence-3 of LESSON 323a0f5 manifesting as 2 real consumer-side bugs that source-side CI did not catch).
- Author-self-application + claims-grounded-source-side-only patterns to watch for recurrence 2 in v2.8+.
- Per-consumer-shape verification scripts: v2.7.x.
- Pre-existing writing-code:11/:13/:14 mechanical detection: still queued.
- RG-8 (method-naming consistency): still parked pending pass-9+ cross-pass evidence.

## [2.6.0] -- 2026-05-14

Single-rule cohort: writing-code:15 (every blocking I/O call declares a timeout at the call site). Sibling session 260502-vital-channel proposed; cohort kept at one rule because the second candidate did not meet the three-samples-before-ship threshold. This is recurrence 2 of "discipline being defended when bundling opportunity exists" (v2.4.0 RG-8 deferral was recurrence 1); the discipline-defense pattern promotes from observation to validated meta-discipline at this release.

Negotiated 2026-05-14 in three rounds; sibling sign-off VERBATIM on all four wording items in round 3.

### Added -- writing-code:15 (every blocking I/O call declares a timeout)

Any unbounded blocking call is a DoS primitive against the caller's process. A single broken endpoint or hung process cascades through every dependent function. Downstream `try/except Exception` wrappers do NOT rescue from a hang because the function never returns to the except clause.

Empirical-evidence-only call-surface list: `subprocess.{run, call, check_call, check_output, communicate, wait}`, `requests.{get, post, put, delete, head, patch, request}` and `httpx.*` (same set), `urllib.request.urlopen`, `socket.create_connection`, `sqlite3.connect`. Forward-only ratchet: DB clients (psycopg2, asyncpg, pymongo, redis, kafka) NOT in the v2.6.0 list because they did not surface in the three scanned codebases; added when one surfaces. The ratchet is itself writing-code:3 (no speculative abstractions) self-application during rule drafting.

Defaults if no project policy: subprocess <= 30s, HTTP <= 30s, socket <= 30s, sqlite3 <= 10s.

Carve-outs:

- `timeout=None` permitted with audit-signal comment naming the upstream bound mechanism AND the function or caller that imposes it. Bare "intentional" or "see PR" comments do not count. Scanner heuristic: comment >=30 chars containing >=1 identifier-shaped token (length >=4) on inline or preceding line.
- Test fixtures via `--exclude-tests` scanner flag.

Composes with writing-code:7 (silent-swallow) along the call-chain axis: writing-code:15 is the upstream of writing-code:7. Without the timeout the silent-swallow has nothing to swallow because the call never returns. The two rules compose to close the "process hangs forever" failure mode. writing-code:15 produces the sharper diagnostic for the timeout half; writing-code:7 catches the swallow once the call can return and raise.

### Originating evidence

Recurrence-3 satisfied via mechanical scanner across three independent codebases:

| Codebase | Violations | Files |
|---|---|---|
| siege_utilities | 57 | 18 |
| omr-leadsheet | 28 | 12 |
| reverberator | 1 | 1 |

Originating bug: pass-11 hostile review of v2.5.0 found `siege_utilities/testing/environment.py:233` with `subprocess.run(['java','-version'])` and no timeout. A hung JDK would block `check_java_version()` -> `setup_spark_environment()` -> `quick_environment_setup()` indefinitely. Pass-11 fix added `timeout=10` (siege_utilities PR #492 commit fce3210). The rule is designed backward from this concrete failure.

### Mechanical detection

`scan_ast.py::check_writing_code_15` walks `Call` nodes whose function matches one of the empirical-evidence call surfaces; flags missing `timeout` kwarg unless `timeout=None` accompanied by audit-signal comment. New top-level scanner flag `--exclude-tests` honors the test-fixture carve-out. AST violation counter regex extended to include writing-code-15.

### Coverage matrix

One new entry: `unbounded-blocking-io` (writing-code:15, scanner mechanical). Tooling-status: mechanical 15 -> 16; judgment 16 (unchanged); gap 1 (unchanged).

### Two framework-signal observations banked

- **Discipline-defense recurrence-2 promotes pattern to validated meta-discipline.** v2.4.0 RG-8 deferral + v2.6.0 candidate-2 deferral. Per RD-1's "second instance promotes from documented principle to validated discipline" clause in the composition-conflict-resolution body extension, the discipline-defense pattern is now empirically validated.
- **writing-code:3 self-application during rule drafting (recurrence 1).** Round-1 wording included DB-client call surfaces with no empirical evidence; sibling caught the writing-code:3 (no speculative abstractions) violation in the rule's own design process. Different shape from reverse self-validation (which catches discipline in pre-existing operator decisions). Worth a separate framework signal for v2.7+ if recurs.

### Followups

- DB-client call-surface additions (psycopg2/asyncpg/pymongo/redis/kafka): forward-only ratchet; added when one surfaces in a future scanner run.
- `.claude/io-timeout-policy.toml` project-policy override mechanism: parked v2.6.x.
- writing-code:11/:13/:14 mechanical detection: still queued for v2.6.x and beyond.
- RG-8 (method-naming consistency): still parked pending pass-9+ cross-pass evidence.

## [2.5.0] -- 2026-05-14

Single-item cohort: RD-1 (rule-eval-loop meta-skill) body extension tightening the skipping-the-loop carve-outs from "acceptable when X" to "mandatory three-samples; single-pass acceptable only when carve-outs apply." Triggered by the recurrence-3 milestone reached at v2.4.0 fix exercise (PR #491): nine rules across four cohorts (v2.2.0/v2.3.0/v2.3.1/v2.4.0) bitten cleanly with zero wording mis-fires.

The discipline is empirically validated; the carve-out section now reflects that. Per RD-1's own self-application: the body extension extends an existing well-validated meta-skill (carve-out (b) applies), so the single-pass-only ship is admissible at recurrence 3 of the underlying discipline.

Negotiated 2026-05-14 with sibling session 260502-vital-channel; one round, with sibling catching a real wording bug in the round-1 headline ("mandatory unless" parsed backwards from intent) before it landed. Fixed verbatim per sibling's (α) rephrasing.

### Changed -- skills/meta/rule-eval-loop/SKILL.md "Skipping the loop" section

The section's headline flips:

- **Before (v2.3.1):** "Single-pass-only rules are acceptable when (a)/(b)/(c)."
- **After (v2.5.0):** "Three-samples-before-ship is mandatory. Single-pass-only is acceptable only when (a)/(b)/(c)."

Three carve-outs (a)/(b)/(c) preserved verbatim. Three additions:

- **Anti-pattern named:** "bundling-convenience justification" with v2.4.0 RG-8 deferral cited as the canonical demonstration of the carve-out being defended. Future cohorts pre-empt rather than defend.
- **Reverse self-validation framed:** v2.4.0 fix exercise produced the strongest possible signal (rule wording matches independently-arrived-at operator decisions). Captured in the section body as a watch-for pattern when running the loop.
- **Tightening rationale:** explicit reference to recurrence-3 evidence as the empirical justification for the flip. RD-1 v1 was loose-shape because the discipline was unproven at promotion time; the discipline is now proven, so the default flips.

### Followups

- **RG-8 (method-naming consistency):** still parked pending pass-9 cross-pass evidence; sibling commitment stands.
- **writing-code:14 mechanical detection (TC5 candidate):** v2.5.x.
- **writing-code:11 / :13 mechanical detection:** v2.5.x and beyond.
- **Pass 9+ audit work:** sibling's call; library audit at diminishing returns at 8 passes.

## [2.4.0] -- 2026-05-13

Cohort release: one new rule (RG-6 / writing-code:14) plus three body extensions and a coverage matrix annotation. Smaller cohort than v2.3.1 by direct consequence of honoring `[skill:rule-eval-loop]`'s three-samples-before-ship discipline. RG-8 (method-naming consistency) was originally proposed for v2.4.0 but had only one module shape of evidence; deferred to v2.5.0+ pending cross-pass evidence per the discipline. The deferral itself was the framework working: documented as recurrence 1 of "RD-1 discipline-defense pattern" in the negotiation log.

Negotiated 2026-05-13 with sibling session 260502-vital-channel; cross-pass evidence from 8 hostile-review passes of siege_utilities. Per `[skill:rule-eval-loop]` discipline (PR #65), the new rule and both body extensions have multi-instance originating evidence.

### Added -- writing-code:14 (no exception-as-dispatch when alternatives are content-distinguishable)

Functions that dispatch between alternative successful operations (parse-as-X-or-Y, fetch-from-A-or-B) must inspect the input and dispatch deterministically rather than using try/except as the dispatcher. "Content-distinguishable" definition: alternatives are content-distinguishable when the input itself can be inspected (regex match, leading bytes, first-token classification, type check) to dispatch deterministically without exception flow.

Carve-out: when alternatives genuinely cannot be inspected without attempting the operation (some grammar contexts, ambiguous tokenization), exception-as-dispatch is the legitimate fallback. The carve-out is "no inspection function exists that would not itself need the parse to disambiguate," not "the inspection is annoying to write."

Triangulated three-shape evidence: DuckDBEngine `_parse_geom` (WKB-vs-WKT), `logging.py _create_rotating_file_handler` (ImportError-as-availability-check), `databricks.get_dbutils` (environment-detect). All three cases have a deterministic input predicate available; exception-as-dispatch was masking diagnostic information.

Cross-rule composition: writing-code:14 is a specific case of writing-code:7 (silent error swallowing). writing-code:7's scanner detects the four base banned shapes; writing-code:14 detects the dispatch-shape. Both rules can apply; writing-code:14 produces a sharper diagnostic when both fire.

Judgment-enforced via `[skill:code-review]` at v2.4.0. Mechanical detection candidate: TC5 alternative-return-shape from sibling's writing-code:7 scanner test-case set (catch-all `except` whose body returns a different result without re-raise). Scanner enhancement queued for v2.4.x.

### Changed -- writing-releases:1 body extension (one-site-one-commit composition)

Inverse case to the existing per-rule-commit-pattern composition: when the rule application AND the composing-rule application live in the same file, one commit suffices; do not split per-rule artificially. The split discipline applies when the composing impl lives in a different file. Originating evidence: PR #489 fix exercise where writing-releases:4 + writing-releases:3 composed naturally in single commits per site.

### Changed -- writing-tests:1 retroactive-fix corollary self-validation strengthening

Recurrence 2 of the self-validation observation now confirmed: PR #489 (v2.3.1 fix exercise) is the third independent instance of an experienced operator applying the rename / cite-rule / preserve recipe organically without consulting rule text. Three samples across three module shapes (engine-abstraction, credential-security, output-generator) cross the three-samples-before-ship threshold for the framing itself. Body extension banks the strengthened framing.

### Changed -- writing-code:13 rename-option zero-frequency annotation

Coverage matrix entry annotated: rename-over-converge option in writing-code:13's body has zero-of-five firing rate across v2.3.0 + v2.3.1 fix exercises; real-world inconsistent contracts converged cleanly. Option retained for completeness; recurrence threshold set at 5+ exercises before reconsidering removal in a future release. No wording change in this release; pure data observation.

### Coverage matrix updates

One new entry: `exception-as-dispatch-content-distinguishable` (writing-code:14, judgment). One annotation update: `inconsistent-failure-mode-contract` description appended with the rename-option zero-frequency observation. Tooling-status counts as of v2.4.0: mechanical 15 (writing-code:7 mechanized in v2.3.1.1); judgment 16 (writing-code:7 removed from judgment when mechanized; writing-code:14 added).

### Followups

- **RG-8 (method-naming consistency):** deferred per the discipline-defense discussion. Pass 9 will look specifically for cross-pass evidence; if found, RG-8 ships in v2.4.x or v2.5.0.
- **writing-code:14 mechanical detection (TC5):** queued for v2.4.x.
- **writing-code:11 / :13 mechanical detection:** still queued for v2.3.x and v2.4.x respectively.
- **Per-rule commit composition meta-question:** the v2.4.0 and v2.3.1 writing-releases:1 body extensions together fully describe when to split commits per rule. If a third composition pattern surfaces in v2.5.0+, expect a third body extension.

## [2.3.1.1] -- 2026-05-13

Patch adding mechanical detection for writing-code:7 (silent error swallowing). The 14-violation aggregation across 8 hostile-review passes of siege_utilities (per the v2.3.0/v2.3.1 cycle) was sibling session 260502-vital-channel's signal that judgment-only enforcement of writing-code:7 was leaving substantial leakage; mechanical detection moves the rule from "load-bearing-but-unenforced" to "load-bearing-and-enforced." Authored against sibling's test-case set at `/sessions/260502-vital-channel/plans/writing-code-7-scanner-test-cases.md`.

### Changed -- writing-code:7 lands mechanical via AST scanner

`skills/meta/detect-ai-fingerprints/scan_ast.py` extended with `check_writing_code_7`. Detects four banned shapes from the rule body:

- `except: pass`
- `except: return None` / `except: return False`
- `except: continue`
- `except: <logging-call>; return None/False/continue` (audit-log without typed-failure return)

Carve-outs implemented per the rule body:

- `# noqa: writing-code-7` inline opt-out on the `except` line, for project-defined Result/Either/Option-style typed failures the AST scanner cannot detect heuristically.
- `except ImportError: <FLAG>_AVAILABLE = False` (or `_INSTALLED`, `HAS_*`, `_HAS_*`) idiom: writing-code:8 territory; explicitly silent here.
- Enclosing function returns `Optional[T]` (or annotation contains `None`) AND docstring contains one of `{"or None if", "returns None when", "returning None if", "returning None when", "None if not found"}`. Option (b) compliance per the rule body.

Per-shape emit IDs:

- `writing-code-7-silent-swallow(Pass)`
- `writing-code-7-silent-swallow(Return)`
- `writing-code-7-silent-swallow(Continue)`
- `writing-code-7-silent-swallow(log+Return)`
- `writing-code-7-silent-swallow(log+Continue)`

Smoke-tested against the 14-violation test-case set: 4 positive cases (TC1, TC2, TC3, TC4) flag correctly; 3 negative cases (NC1 re-raise, NC2 Optional+docstring, NC5 noqa, EC3 ImportError+flag) correctly silent.

### Forward-only with one-minor-release grace window

Per writing-code:7's existing rule-body forward-only clause: existing handlers grandfathered for one minor release after this patch lands. Codebases address violations as discovery surfaces them, not big-bang. Same fix-exercise pattern from v2.2.0/v2.3.0/v2.3.1 (per-rule commits citing the rule that drove the change) applies.

### Coverage matrix update

writing-code:7 row's `tooling_status` moves from `judgment` to `mechanical`; `prevention_path` removed (no longer needed). Tooling-status summary: mechanical 14 -> 15; judgment 16 -> 15.

### Two scanner-enhancement candidates queued for v2.3.2 / v2.4.0

Per sibling's spec annotations:

- **TC5 catch-all-with-alternative-return-shape detection** (PostGISEngine read_parquet fall-back-to-different-result case): catch-all `except` whose body returns a different result without re-raise. Not in the four base banned shapes; rule-body spirit but scanner enhancement.
- **TC8 catch-all-wrapping-pure-logic-body detection** (`_find_best_format` wrap-as-domain-error case): catch-all `except` wrapping a body with no I/O calls. Wrapping programming errors as domain errors hides bugs.

Both queued; ship base scanner first per agreed spec.

### No release tag for this patch

Same merge-to-main-no-tag pattern as the RD-1 ledger-maintenance commit. Patch ships when merged; release/flat and release/nested branches update on workflow run.

## [2.3.1] -- 2026-05-13

Cohort release picking up the v2.3.0 fix-exercise carve-outs plus three new rules and one corollary fold negotiated across the v2.3.0 audit cycle. Per the v2.3.0 sequencing decision, v2.3.0 shipped writing-code:11 alone to keep the eval-loop signal clean for that endemic-pattern rule; v2.3.1 picks up everything that was deferred or surfaced during that cycle.

Negotiated with sibling session 260502-vital-channel; cross-pass evidence from passes 2-8 of the siege_utilities hostile review (geo, vista_social, powerpoint, logging, databricks, credential_manager). All five additions have multi-instance evidence per the rule-eval-loop discipline (`[skill:rule-eval-loop]`, shipped in PR #65).

### Added -- writing-code:12 (no duplicate imports at module scope)

Mechanical via AST scanner. Imports must appear exactly once at module scope; aliased duplicates flagged unless both aliases are referenced. Conditional imports inside `try`/`except ImportError` blocks are availability fallbacks per writing-code:8, not duplicates. Originating evidence: `geo/spatial_data.py` had two pairs of duplicate module-level imports (`import os` twice; `import warnings` parallel to `import warnings as _warnings_mod`), slop from branch-merging linters missed.

### Added -- writing-code:13 (consistent failure-mode contract)

Judgment-enforced. A function declares ONE failure-indication mechanism (Optional with documented None-as-failure, OR typed exception, OR Result-style); sibling methods within a class follow the same contract or differentiate naming when the contract genuinely diverges. Originating evidence: `_get_dataset_metadata` returns None for HTTP non-2xx but raises for other failures; `PowerPointGenerator.generate_powerpoint_presentation` returns `bool` while sibling `create_*_presentation` methods raise; `credential_manager` 1Password backend mixes None-not-found and raise-transport-error without surfacing the distinction. Composes with writing-code:7 (silent error swallowing): :7 covers the per-handler choice; :13 covers the across-function and across-method consistency.

### Added -- writing-releases:4 (tooling deprecation markers require runtime warning)

Mechanical via AST scanner. Functions/classes/modules marked deprecated in tooling (RST `.. deprecated::`, `@deprecated` decorator, Sphinx `.. versionchanged::`) must emit `warnings.warn(..., DeprecationWarning)` at runtime; the runtime warning's message complies with writing-releases:3 (version-or-date anchor + removal-commitment keyword). Composes with writing-releases:3: :4 covers the tooling-vs-runtime divergence; :3 covers the runtime message format. Originating evidence: pass 2 surfaced 2 RST `.. deprecated::` markers in `geo/spatial_data.py` without runtime warnings (parked at v2.2.0 ship as RG-5 candidates because writing-releases:3's scope was runtime-only).

### Changed -- writing-code:11 carve-outs (three additions to body)

Three carve-outs surfaced during the v2.3.0 fix exercise (siege_utilities PR #487 + PR #484), all banked verbatim from sibling's eval observations:

1. **Contract-preservation override** on per-process-type advisory: when changing the floor shape from (a) to (b) or vice versa would break an established contract, choose the additive option even if the advisory would suggest otherwise. Originating evidence: `_ensure_sedona`'s pre-existing `None`-return contract made (b) log-only the right floor choice.
2. **Family-of-methods scaling pattern** for N>5 method families: document the convention at the enclosing class/module docstring, then per-method application can be ratchet-applied across multiple PRs without re-establishing the pattern. Originating evidence: PowerPoint `_add_*_slide` family (19 methods, applied to 4 + ratcheted at Issue #485).
3. **Per-rule-commit composition with writing-releases:1** when a writing-code:11 fix produces a breaking-change side effect: the BREAKING-changelog entry per writing-releases:1 lands as a separate commit on the same fix-exercise PR, composing the disciplines without losing per-rule attribution. Lifted from databricks `bool` -> `str` return-type changes in PR #487.

### Changed -- writing-releases:1 (composition discipline added to body)

The third writing-code:11 carve-out belongs operationally with writing-releases:1, not writing-code:11. Body extended to name the composition pattern: when a fix exercise for writing-code:11 (or any other rule) produces a breaking-change side effect, the BREAKING entry lands as a separate commit on the same PR.

### Changed -- writing-tests:1 retroactive-fix corollary (body extension, RG-9 fold)

Tests that codify now-banned behaviour as feature must be renamed and have the rule citation in their docstring or commit message; do not delete. Author-time correctness != rule-time correctness; rules win. Two-instance evidence: siege_utilities PR #478 (engine-abstraction silent-swallow) + PR #484 (credential security domain silent-swallow). The corollary's three-step recipe (rename / cite rule / preserve test) was applied reproducibly across both module shapes; it was also self-validated in PR #484 against the unshipped rule, suggesting the discipline is intuitive enough that experienced operators converge on it organically.

### Coverage matrix updates

Three new entries: `duplicate-imports-at-module-scope` (writing-code:12, mechanical), `inconsistent-failure-mode-contract` (writing-code:13, judgment), `deprecation-marker-without-runtime-warning` (writing-releases:4, mechanical). Tooling-status summary: mechanical 12 -> 14; judgment 15 -> 16; gap unchanged at 1.

### Followups

- writing-code:7 mechanical scanner: queued for v2.3.1.x patch with one-minor-release grace window. Sibling will provide the test-case set from the 14-violation aggregation across 8 audit passes.
- writing-code:11 scanner enhancement: tracked for v2.3.x.
- v2.4.0 cohort: RG-6 (exception-as-dispatch banned when content-distinguishable) + RG-8 (method-naming consistency within a class). RG-6 has triangulated evidence from three module shapes ready to draft from.

## [2.3.0] -- 2026-05-13

Adds writing-code:11 (no silent processes), the success-side complement to writing-code:7 (silent error swallowing). Operator-stated principle: "no process should be written without output or logging. We should always be able to measure output." Negotiated across two rounds with sibling session 260502-vital-channel; cross-pass evidence from four hostile-review passes (engines/dataframe_engine.py, geo/spatial_data.py, reporting/powerpoint_generator.py, core/logging.py + core/sql_safety.py) confirmed the success-side observability gap is endemic across module shapes.

This release ships writing-code:11 alone per the v2.3.0 sequencing decision: the rule's blast radius (an internal-helper pattern endemic across the codebase) deserves a dedicated release-and-fix-exercise lane so eval-loop signal stays clean. v2.3.1 will pick up RG-3 (duplicate-imports), RG-4 (inconsistent failure-mode contracts), RG-5 (deprecation-marker-without-runtime-warning), plus any wording carve-outs from the v2.3.0 fix exercise.

### Added -- writing-code:11 (no silent processes)

Every side-effecting process must produce at least one observable signal at completion. Two-level structure:

**Required minimum (non-negotiable floor):** every side-effecting process must produce at least one of (a) an inspectable return value naming what happened, OR (b) a log line at INFO level or higher naming what happened. The side-effect-artifact alone (file written, mutation done) does NOT satisfy the floor; an auditor cannot confirm the action happened from the function's output.

**Additional shapes for high-signal processes:** (c) a metric written to a metrics sink, (d) a side-effect with audit trail. These are additive to the (a)-or-(b) floor, never substitutes.

**Carve-outs:** pure functions with no side effects (return value IS the output); test assertions (pytest pass/fail dispatch is the signal); CLI subcommands whose stdout output is the contract (printed output IS the observability).

**Per-process-type advisory:** internal helper -> probably (a); library entry point -> probably (a) + (b); batch / scheduled -> probably (b) + (c) + (d); migration -> probably (b) + (d).

Originating evidence:

- The PowerPoint `_add_*_slide` private methods (~20 instances in one file) mutate the `prs` argument and return `None`. Endemic mutate-and-return-None pattern across the codebase.
- `_ensure_sedona` re-raises on ImportError (writing-code:7-correct) but on success returns `None` silently. Caller cannot tell which path was taken.
- core/logging.py (PR #480 in siege_utilities) shipped a silent NullHandler fallback when file handler creation fails; the LOGGING module silently failing to log. Highest-irony finding of the cycle and the kind of failure writing-code:11 will catch reflexively.

### Family-of-discipline framing

writing-code:11 is the success-side complement to writing-code:7 (silent error swallowing). Paired along the error/success boundary, the two rules close the observable-signal failure family. Same pattern as RG-5 (v2.3.1 candidate) composing with writing-releases:3 (tooling-marker / runtime-warning halves).

### Tooling status

Judgment-enforced via `[skill:code-review]` at v2.3.0. Mechanical detection is tractable (AST-walk for side-effect builtins + cross-reference with return type and log calls); tracked for v2.3.x scanner enhancement.

### Coverage matrix

One new entry: `no-silent-process` (writing-code:11, code-review enforcement, judgment status). Tooling-status summary updated: judgment 14 -> 15.

### Migration

No identifier remap. Existing silent processes in any consumer codebase are flagged when discovered but the rule's expectation is that codebases address them as discovery surfaces them, not big-bang. The fix-exercise pattern from v2.2.0-rc1 (each rule application becomes a per-rule commit citing the rule that drove the change) applies here.

### Followups

- v2.3.1: RG-3 (duplicate-imports), RG-4 (inconsistent failure-mode contracts), RG-5 (deprecation-marker-without-runtime-warning), RG-7 wording carve-outs from v2.3.0 fix exercise, writing-tests:1 retroactive-fix corollary extension (folds RG-9).
- v2.4.0: RG-6 (exception-as-dispatch banned when content-distinguishable), RG-8 (method-naming consistency within a class).
- writing-code:11 scanner enhancement -> v2.3.x.
- Rule-eval-loop meta-skill at `skills/meta/rule-eval-loop/SKILL.md` -> opens after v2.3.0 fix exercise lands (recurrence-3 promotion threshold met by LESSON 323a0f5).

## [2.2.0] -- 2026-05-13

Adds four rule changes from a hostile-review pass on `siege_utilities/engines/dataframe_engine.py` (lines 1-450) by sibling session 260502-vital-channel. Cross-session negotiation across four rounds of `send_agent_message` ratified per-rule wording, scanner specs, and sequencing. A second hostile-review pass on `siege_utilities/geo/spatial_data.py` (different module shape: HTTP data fetchers, 2258 lines) confirmed the four rules transfer cleanly across module shapes; cross-pass evidence aggregates 13+ writing-prose:1 hits, 2 writing-releases:3 hits (one per pass; two additional pass-2 findings are RST `.. deprecated::` markers without runtime warnings and parked as RG-5 v2.3.0 candidates per the scope split below), 3 writing-code:9 hits, 1 writing-code:10 hit. Rules are not over-fit to the originating arc.

### Added -- writing-code:9 (no silently-dropped parameters)

When a method or function signature accepts a parameter, the implementation must use it, raise `NotImplementedError` with the documented message format, document it as a base-class no-op (subclasses that legitimately use the parameter need no disclaimer), or pass through via `**kwargs`. Decorator-consumed parameters are a judgment-enforced carve-out the AST scanner cannot see; reviewer attests in PR body.

Originating evidence: `load_polygons` and `load_lines` in `dataframe_engine.py` accepted `format: str = "auto"` and `geometry_col: str = "geometry"`; the default implementation called `self.read_spatial(path, crs=crs)` and ignored both. Caller's `format="shapefile"` override had no effect.

Mechanical via AST scanner at `skills/meta/detect-ai-fingerprints/scan_ast.py`. Decorator allow-list (default `{functools.wraps, contextlib.contextmanager, classmethod, staticmethod, property}`) extensible per project via `.claude/scanner-config.toml`'s `scanner.allow_decorators` array.

### Added -- writing-code:10 (capability declarations match implementations)

When a module exposes a central "supported X" registry consumed by a validator, every implementation the validator gates access to must support every registry item. Sibling rule of writing-code:9: writing-code:9 fires per-method-signature; writing-code:10 fires at architecture review when a registry's shape is examined against each consumer.

Originating evidence: `_SUPPORTED_AGG_NAMES` accepts `approx_count_distinct` but the pandas implementation does not implement it; pandas callers pass validation, then die with `AttributeError`.

Judgment-enforced; coverage matrix carries `prevention_path = "judgment-only: cross-implementation tracing requires symbolic execution or extensive AST graph-building, infeasible at scanner tier"`.

### Added -- writing-releases:3 (deprecation messages name a removal target)

Every `DeprecationWarning(...)` and `PendingDeprecationWarning(...)` message string must contain BOTH a version anchor (`vN.N.N`) or date anchor (`YYYY-MM-DD`) AND a removal-commitment keyword from `{remove, removed, dropped, slated for, target, EOL}`. Both tokens must appear in the same message string. The version anchors when the removal happens; the keyword anchors what is being committed to.

Originating evidence: `data/dataframe_engine.py` shipped a deprecation shim 2026-03-30 with the message "remove in the next minor release"; three releases shipped since (v3.15.0, v3.15.1, v3.16.0), shim is still present. The message had no grep-able commitment for what "next minor" meant.

Scope: runtime warning calls only. RST `.. deprecated::` directives in docstrings, `@deprecated` decorators, and similar tooling-only markers are out of scope here; the composing rule that requires a tooling marker also emit a runtime warning is tracked as a v2.3.0 candidate.

Mechanical via the same AST scanner. Catches three call shapes: direct construction (`DeprecationWarning(msg)`), `warnings.warn(msg, DeprecationWarning)` two-arg form, and `warnings.warn(msg, category=DeprecationWarning)` keyword form. Flattens implicit string concat (`"foo " "bar"`) and `BinOp(Add)` of string literals before checking; f-strings with all-Constant parts are flattened, dynamic f-strings are skipped. Forward-only with one-minor-release grace window for existing deprecations.

### Changed -- writing-prose:1 renamed and extended (semantic rename, identifier stable)

The rule formerly titled "No em-dashes anywhere" is renamed to **"No AI-typographic Unicode characters."** Same identifier (`writing-prose:1`); same kernel (em/en dashes still covered); broader char class added: arrows (U+2192 U+2190 U+21D2 U+21D0), curly quotes (U+2018 U+2019 U+201C U+201D), ellipsis (U+2026), middle dot (U+00B7), bullet (U+2022), non-breaking space (U+00A0).

Audit-trail callout: consumers grepping LESSONS or PR bodies for "no em-dashes" should know the rule is the same identifier and still covers em-dashes/en-dashes as its kernel; the broader char class additions are the same discipline applied to the same family of typographic Unicode that produces the same AI-generated reading. The migration is content-level, not identifier-level -- no identifier remap, no migration table.

Path-based whitelist for U+00A0 in `templates/` and `i18n/` (legitimate in HTML email templates and i18n string tables). Other characters in the list have no path-based whitelist.

Per-class scanner emit IDs (`writing-prose-1-arrow-right`, `writing-prose-1-curly-squote-left`, `writing-prose-1-nbsp`, etc.) so the fixer knows the substitution to apply without re-reading the violating line. Continues the existing `writing-prose-1-em-dash` / `-en-dash` granularity.

### Changed -- coverage matrix entry rename and tooling-status counts

`em-dash-as-ai-tell` row renamed to `ai-typographic-unicode` and description rewritten to cover the full char class with em/en dashes named as the historical kernel and the broader additions credited to v2.2.0. Three new entries: `silently-dropped-parameter` (writing-code:9, mechanical), `capability-registry-impl-mismatch` (writing-code:10, judgment-only), `deprecation-without-removal-target` (writing-releases:3, mechanical). Tooling-status summary: mechanical 10 -> 12, judgment 13 -> 14, gap unchanged at 1.

### Migration

No identifier remap. Consumers do not need to update inline `[rule:writing-prose:1]` references -- the identifier and the kernel are unchanged. Consumers documenting the rule's title in their own files should update the wording from "No em-dashes" to "No AI-typographic Unicode characters" if the title is quoted; if the documentation refers to the rule by identifier only, no change.

Forward-only enforcement for the new rules:

- writing-code:9 mechanical from v2.2.0; existing silent-drop sites are flagged when scanned but the rule's expectation is that codebases address them as discovery surfaces them.
- writing-code:10 judgment-enforced; reviewer applies per architecture review.
- writing-releases:3 mechanical from v2.2.0 with one-minor-release grace window for existing deprecation warnings; new deprecations in any PR must comply day one.

### Followups

- Test fixtures for `scan_ast.py` (synthetic .py files exercising every carve-out + every failure case) are a v2.2.x candidate. First-cut scope ships with the rule body grace-window covering the expectation; smoke-tested in PR.
- Three rule-gap candidates (RG-3 duplicate-imports, RG-4 inconsistent-failure-contracts, RG-5 deprecation-marker-without-runtime-warning) surfaced in pass 2 are deferred to v2.3.0 negotiation pending the v2.2.0 fix-exercise evidence.
- Diff-line-filtering on `scan_ast.py` (report only violations whose line falls in the diff's added-line set) is a v2.2.x candidate if false-positive volume in pre-existing code becomes a problem during the fix exercise.

## [2.0.1] -- 2026-05-13

Patch fixing two gaps in v2.0.0 surfaced by parent session 260502-vital-channel during load-verification of the `v2.0.0-flat` sync.

### Fixed -- build script now includes RULES.md and _coverage.md (#62)

`bin/build.py`'s `find_rules()` matched `_*-rules.md` only. The two new v2.0.0 files at `skills/` root (`RULES.md` entry point, `_coverage.md` matrix) did not match the pattern and were never copied to `dist/<layout>/skills/`. Consumers syncing from `v2.0.0-flat` got the per-act rule files but not the entry-point or matrix. Build extended to copy both via `write_resolved` so inline `[skill:X]` and `[rule:X]` tokens get layout-resolved.

### Fixed -- two stale rule-N references in commit/SKILL.md (#62)

The v2.0.0 cross-reference pass caught the top-level checklist and main section bodies but missed two inline mentions inside the Affected-tests gate subsection prose:

- Line 137: `rule 7` -> `[rule:writing-tests]` writing-tests:1
- Line 152: `Rule 12` -> `[rule:writing-code]` writing-code:5

### Known stale refs (out of scope for this patch)

`skills/_definition-of-done-rules.md` lines 43 and 84 reference `[skill:coding] Rule 6`. No `Rule 6` exists in `skills/coding/`. Pre-dates v2.0.0; was already broken in v1.6.x. Filing separately for triage; not a v2.0.0 regression.

### Migration

Consumers pinned to `v2.0.0-flat` should re-sync to `v2.0.1-flat` to pick up `skills/RULES.md` and `skills/_coverage.md`.

## [2.0.0] -- 2026-05-13

Major release: refactor the always-on rule set from a single accreting file into per-act rule files, plus a coverage matrix that turns "is the failure mode prevented?" from estimation into grep-able truth. Rule wording is unchanged from the v1.6.x line; placements move to per-act homes and identifiers move from flat numbering (rule 1-20) to per-file `<file-stem>:<n>`.

### BREAKING

`_no-ai-fingerprints-rules.md` is deleted. Rules are decomposed by act into five files: `_writing-prose-rules.md`, `_writing-code-rules.md`, `_writing-tests-rules.md`, `_writing-claims-rules.md`, `_writing-releases-rules.md`. Identifiers change from `rule N` to `<file-stem>:<n>` (e.g., `writing-prose:1` for the em-dash rule). The resolver glob `_*-rules.md` picks up the new files automatically; consumers that hard-coded the old filename must update once. Skills (commit, code-review, detect-ai-fingerprints, lessons-learned) are updated to cite the new identifiers; consumers that quote the old `rule N` form in their own documentation should update via the migration table below.

### Migration table

| Old | New |
|---|---|
| rule 1 (em-dashes) | writing-prose:1 |
| rule 2 (Why/How blocks) | writing-prose:2 |
| rule 3 (docstring brevity) | writing-code:1 |
| rule 4 (banned adverbs) | writing-prose:3 |
| rule 5 (commit-message body) | writing-prose:4 |
| rule 6 (history refs in code comments) | writing-code:2 |
| rule 7 (tests fail on revert + import the module) | writing-tests:1 |
| rule 8 (no cargo-cult patterns) | writing-tests:2 |
| rule 9 (no speculative abstractions) | writing-code:3 |
| rule 10 (verify symbol exists) | writing-code:4 |
| rule 11 (grep before declaring fix complete) | writing-claims:1 |
| rule 12 (no hypothetical code) | writing-code:5 |
| rule 13 (countable claims auditable) | writing-claims:2 |
| rule 14 (BREAKING in changelog) | writing-releases:1 |
| rule 15 (skip messages name remediation) | writing-tests:3 |
| rule 16 (mock fidelity) | writing-tests:4 |
| rule 17 (doc-edit symmetry) | writing-code:6 |
| rule 18 (silent error swallowing) | writing-code:7 |
| rule 19 (untested exception handlers) | writing-tests:5 |
| rule 20 (conditional-import callsite hygiene) | writing-code:8 |

Each new rule file carries an addendum at the bottom naming which old rule numbers it derives from; addendums are retained for one release cycle (v2.0.x) and removed in v2.1.0. The CHANGELOG migration table stays for the audit trail.

### Added -- five per-act rule files

- `_writing-prose-rules.md` (4 rules): em-dashes, structured rationale blocks, banned adverbs, commit-message body shape. For natural-language output: chat, commit/PR bodies, agent-to-agent messages, comments-as-prose.
- `_writing-code-rules.md` (8 rules): docstring brevity, no history references in code comments, no speculative abstractions, verify symbol exists, no hypothetical code, doc-edit symmetry, silent error swallowing, conditional-import callsite hygiene. For writing production code (any `.py` outside `tests/`).
- `_writing-tests-rules.md` (5 rules): tests fail on revert + import the module, no cargo-cult patterns, skip messages name remediation, mock fidelity (real exceptions, real-shape fixtures, `spec=` on `MagicMock`), every `except` block exercised by a test that forces it. For writing tests or fixtures.
- `_writing-claims-rules.md` (3 rules): grep before declaring a fix complete, countable claims auditable, confidence calibration on unquantified completeness claims. For stating facts in commit/PR bodies, agent-to-agent messages, chat to the operator.
- `_writing-releases-rules.md` (2 rules): BREAKING in CHANGELOG when public surface changes incompatibly, skip-count must not silently trend upward. For cutting releases or merging PRs that affect the public surface or test-suite skip count.

### Added -- entry point at `skills/RULES.md`

`RULES.md` is the single human-facing entry point. Lists the five per-act rule files plus the meta-rule files (verify-before-execute, definition-of-done, environment-preflight, output, principles, language-specific). One line per file with a one-line description and "when it applies" column.

### Added -- coverage matrix at `skills/_coverage.md`

Machine-readable TOML matrix mapping each known failure mode (from the originating siege_utilities arcs and subsequent retrospectives) to the rule(s) that cover it, the enforcement mechanism, the tooling status, and a `prevention_path` field naming what would mechanize judgment-only and gap rows. The `originating_arc` field is structured (session-id, pr-number, incident-name) for cross-referencing; example queries are documented at the bottom of the file. The matrix doubles as a worklist: each judgment row is a candidate ratchet target; the single gap row is the operator's worklist.

### Framework articulation

The boundary between writing-code and writing-claims is "family-of-enforcement-trigger" rather than "family-of-failure". Rules that fire at code-edit time (verify symbol exists, no hypothetical code, doc-edit symmetry) live in writing-code; rules that fire at claim time (grep before declaring fix complete, countable claims, completeness claims) live in writing-claims. The two share an underlying claim-grounding family that is preserved via cross-reference. This framework was articulated by parent session 260502-vital-channel during the rule-12 placement reopen and locks the writing-code/writing-claims split; the next reviewer should not have to re-derive it.

### Negotiation provenance

Five `send_agent_message` rounds with parent session 260502-vital-channel across approximately three hours (drafted in parallel side-branches; placement decisions reconciled to parent's table; ambiguous placements ratified individually). Operator delegated negotiation authority and weighted parent's lived-experience diagnosis heavily.

### Skill updates

`[skill:commit]`, `[skill:code-review]`, `[skill:detect-ai-fingerprints]` (SKILL.md and `scan.sh` emit strings), `[skill:lessons-learned]`, `[rule:verify-before-execute]`, `[rule:environment-preflight]` updated to cite the new `<file-stem>:<n>` identifiers. The detect-ai-fingerprints scanner emits `writing-prose-1-em-dash` instead of `rule-1-em-dash`, etc.

### Known issues (filed as v2.0.x follow-ups)

- Bash 3.2 scanner exit-code crash on the violations path (script reaches exit cleanly under `bash -x` trace mode but exits 139 without trace; all violations emit correctly before the crash, but callers that check `$?` see 139 instead of 1). Pre-existing; surfaced during v2.0.0 self-scan validation. To file post-merge.

## [1.6.1] -- 2026-05-13

Adds rules 19 and 20 to `[rule:no-ai-fingerprints]`. Two rules deferred from v1.6.0 with multi-round negotiation rather than time-pressure collapse. Wording for both confirmed verbatim across two `send_agent_message` rounds with parent session 260502-vital-channel before merge.

### Added -- two new no-ai-fingerprints rules (#55)

- Rule 19 (untested exception handlers): every `except` block in production code is exercised by a test that forces it via `pytest.raises(<ExcClass>)`, `assertRaises(<ExcClass>)`, or `with raises(<ExcClass>)`, OR via a documented inducing fixture or monkeypatch. Two carve-outs (`finally` best-effort cleanup, `__del__` / signal handlers) require a one-line comment naming why no test exists. Forward-only on existing handlers.
- Rule 20 (conditional-import callsite hygiene): every callsite of an optionally-imported symbol checks the availability flag inline before the call, OR is inside a private helper (leading-underscore name) whose docstring asserts the flag has been checked by the caller. The guard's failure message must name the missing package and the install command. Forward-only on existing modules.

### Changed -- code-review checklist gains rules 19 and 20 (#55)

`skills/coding/code-review/SKILL.md` checklist adds two judgment-enforced items naming both rules. The mechanical-pre-flight scanner section is updated to describe the new judgment-only checks specific to v1.6.1.

### Scanner enhancements deferred to v1.6.2

Cross-file evidence detection for R-19 (handler in source file, test in test file with matching exception class) and multi-pass within-file detection for R-20 (extract flag, then re-scan for unguarded callsites) are new scan shapes that don't fit the existing line-by-line scanner. Filed as a single v1.6.2 milestone so they ship together.

### Migration to v2.0.0

Rule 19 lands at `writing-tests:5` in v2.0.0; rule 20 lands at `writing-code:8`. The v2.0.0 refactor PR (in side-branch drafting) folds both into their per-act files at rebase time.

### Negotiation provenance

Two `send_agent_message` rounds between sessions 260502-pure-vista and 260502-vital-channel. R-19 acceptance check tightened to specific patterns (`pytest.raises` / `assertRaises` / `with raises` family); R-20 deferral clause restricted to private helpers with docstring-asserted contracts. Operator delegated negotiation authority and set the binding 2026-05-20 deadline; ship landed seven days early.

### No breaking changes

Additive (two new rules, two checklist additions). No rule weakened or removed; no skill contract changed.

## [1.6.0] -- 2026-05-13

Adds rules 16-18 to `[rule:no-ai-fingerprints]`, a new affected-tests gate as `[skill:commit]` step 4, and two scanner enhancements (countable-claims with `Verified-by:` trailer; actionable skip messages). From a parent-session retrospective on v1.5.0 coverage; the parent estimated 70% prevention, this release closes most of the gap.

### Added -- three new no-ai-fingerprints rules (#53)

- Rule 16 (mock fidelity): when mocking a third-party library (not stdlib), use the library's real exception classes via `from <pkg>.exceptions import X` and at least one test in the module must use a fixture built from a real captured response (committed as JSON), not a hand-rolled stub. Forward-only on existing tests.
- Rule 17 (doc-edit symmetry): when code edits in a PR touch a public symbol, the file containing the symbol must be re-read in the same PR; documentation files referencing the symbol by name must either appear in the changeset OR the PR body must contain a `Docs-checked: <list>` trailer. Default doc-tree scope is `**/*.md` minus auto-generated paths plus the canonical names; per-repo override at `.claude/doc-paths.toml`.
- Rule 18 (silent error swallowing): exception handlers must re-raise, return a typed-failure result, do best-effort cleanup in a `finally` block, or audit-log-plus-typed-failure. The `bare except: pass` and `except Exception: log.error(...); return None` families are banned unless the function signature is `Optional[T]` AND the docstring documents `None` as the failure indicator. Forward-only on existing handlers with a one-minor-release docstring grace window for existing `Optional[T]` functions.

### Added -- affected-tests gate in commit skill (#53)

`[skill:commit]` step 4 runs `pytest -x` against test files matching the touched source files in the staged diff. Default heuristic: given `<package>/X.py`, look for `tests/test_X.py`, `tests/test_X_*.py`, `tests/<package>/test_X.py`. Per-repo override at `.claude/affected-tests.toml` with a source-glob to test-glob mapping. 60-second timeout per affected-test run; tests slower than that should be marked `slow` and run at PR-open time. Non-zero exit blocks the commit; `[run-skip: <reason>]` override exists for legitimate cases (test infra under repair, dependency unavailable per rule 12 escape hatch).

This is the mechanical enforcement of rule 12 (no hypothetical code). The honor-system version was "I checked"; the mechanical version is "the tests ran and passed in the same commit-attempt."

### Changed -- detect-ai-fingerprints scanner gains two checks (#53)

- Rule 13 mechanical enforcement: scanner detects countable-claim trigger phrases (`all N`, `all X engines/connectors/call sites`, `every (call site/engine/caller/connector)`, `no remaining`, `fully covers`, `completes the X surface`) in commit and PR message bodies. When present, the body must contain a `Verified-by: <command output excerpt>` trailer. Without the trailer, the claim line is reported as `rule-13-countable-claim-no-verified-by`. Conservative trigger set on first roll-out; tunable in v1.6.x.
- Rule 15 mechanical enforcement: scanner detects `pytest.skip(...)`, `pytest.xfail(...)`, `@pytest.mark.skipif(...)`, `self.skipTest(...)`, `unittest.skip(...)` in `.py` files in the staged diff. The skip message must contain at least one actionable verb (`install`, `set`, `configure`, `run`, `enable`, `start`, `provide`, `export`) plus an identifier-shaped token (env var, command name, file path, package name). Without both, the line is reported as `rule-15-skip-not-actionable`.

### Committed for v1.6.1 within seven days

R-19 (untested exception handlers; forward-only adoption) and R-20 (conditional-import callsite hygiene; may need a paired-helper-pattern design as a separate ticket) land together in v1.6.1 with full multi-round negotiation. Missing the seven-day window is itself a LESSONS entry.

### On separate tracks

- Public-surface differ tooling for rule 14 stays at #51, operator-judgment enforcement until the differ ships.
- Retrospective post-merge scan (T5) is a separate proposal post-v1.6.1.

### Negotiation provenance

Two `send_agent_message` rounds between sessions 260502-pure-vista and 260502-vital-channel. R-18 wording includes the parent's grace-window refinement for `Optional[T]`-returning functions; all other wording confirmed verbatim. Operator delegated negotiation authority and weighted the parent's lived-experience diagnosis heavily.

### No breaking changes

Additive (three new rules, one new commit-skill step, two new scanner checks). No rule weakened or removed; no skill contract removed. The commit-skill step 4 addition is new behaviour but follows the existing `[run-skip]`-style override pattern.

## [1.5.0] -- 2026-05-13

Adds rules 12-15 to `[rule:no-ai-fingerprints]`, tightens rules 7, 10, and 11, and ships a new always-on sibling `[rule:environment-preflight]`. From an extended siege_utilities arc that surfaced ~40 distinct failure modes through ten PRs and six rounds of hostile review; the existing eleven rules covered roughly 60% of them.

### Added -- four new no-ai-fingerprints rules (#50)

- Rule 12 (no hypothetical code): when code or a test depends on a library, service, configuration, or external API, the dependency must be reachable in the workspace where the code is being written, in the same session, before the code is written. CI does not count. The PR-body label `untested locally; first run is CI` is a one-time escape hatch when local truly cannot reach the dependency.
- Rule 13 (auditable countable claims): any countable claim ("all four engines," "every call site," "no remaining occurrences") must be preceded by the falsifying grep in the same response. The grep output, not the claim, is the artifact. State the count, then make the claim.
- Rule 14 (BREAKING in changelog): any change that rejects input previously accepted, returns output previously not returned, or removes a public name gets a `### BREAKING` entry. Determination is operator-judgment with explicit checklist until the public-surface differ tool exists (tracked at #51).
- Rule 15 (skip messages name remediation): `pytest.skip("X not installed")` is rejected; `pytest.skip("install X in this interpreter to run, see docs/setup.md")` is accepted. Same for `xfail`, `skipIf`, and conditional bypass `return`s.

Drafted rules 15 and 16 from the v1.4.0 proposal collapsed into rule 12; the original draft's rule 17 became rule 15 in the final numbering. Contiguous numbering preserved per negotiation.

### Changed -- three rule tightenings (#50)

- Rule 7: necessary condition added that tests must import the module they claim to test. A test that re-implements the production algorithm in the test body is theater regardless of what it asserts.
- Rule 10: cross-references `[rule:verify-before-execute]` for the broader claim-grounding discipline that covers prose claims in PR bodies, commit messages, and agent-to-agent messages. Rule 10 keeps its named hook for symbol existence (the `create_presentation_from_data` failure); the broader discipline lives in verify-before-execute.
- Rule 11: gate moved from "before patching" to "before declaring a fix complete." The Paragraph-escape three-round failure happened because the original phrasing let the agent fix one site, declare done, and only grep when the reviewer pushed back.

### Added -- `_environment-preflight-rules.md` always-on sibling (#50)

New always-on rule prescribing a one-time-per-repo inventory: README environment section, interpreters and core deps, shell environment (with `ZSH_FORCE_FULL_INIT=1` if applicable), local services, credentials, CI-vs-local parity. Rule 12 (no hypothetical code) is the per-action application of the inventory this rule establishes.

### Changed -- verify-before-execute claim-grounding clause (#50)

`_verify-before-execute-rules.md` gains an explicit clause that the same-turn evidence requirement covers prose claims in chat to the operator, in PR bodies, in commit messages, and in agent-to-agent messages. Resolves the rule 10 vs verify-before-execute overlap per option (a) of the negotiation: rule 10 keeps its named hook, the broader discipline is documented once in verify-before-execute.

### Negotiation transcript

Wording on all four substantive asks (rule 12 target-environment definition, rule 13 same-turn-grep enforcement, rule 14 tooling-deferred enforcement, contiguous numbering) and the rule 10 conflict resolution was confirmed verbatim by parent session 260502-vital-channel across two `send_agent_message` rounds before merge. Operator delegated full negotiation authority with explicit "prefer prevention over cure" framing, which weighted toward stronger wording on every call.

### No breaking changes

Additive (four new rules) plus tightenings to existing rules. No rule weakened or removed; no skill contract changed. Downstream consumers can pin to `v1.5.0-flat` or `v1.5.0-nested` without code changes.

### Follow-ups

- `#51` Public-surface differ tooling for rule 14 (operator-judgment until tooling lands)
- detect-ai-fingerprints scanner enhancement: rule-7 grep for test files importing their module under test (needs project-namespace-detection design)
- detect-ai-fingerprints scanner enhancement: separate `--pr-body` mode that allows bullets and headers per rule 5's PR-body carve-out (current `--message-file` mode is too strict for PR bodies)

## [1.4.1] -- 2026-05-12

Fixes a shipping bug in v1.4.0 where the scanner from `[skill:detect-ai-fingerprints]` would trip `unbound variable` on bash 3.2 (macOS default) when called without `--ignore`. The production gates (`[skill:commit]` step 3 and `[skill:code-review]` pre-flight) call the scanner without `--ignore`, so on a macOS workspace the gate would die before reporting any real violation. Discovered immediately after tagging v1.4.0; superseded.

### Fixed -- defensive expansion for empty IGNORE_GLOBS (#48)

`is_ignored()` in `scan.sh` now checks `(( ${#IGNORE_GLOBS[@]} == 0 ))` before iterating. Bash 3.2 with `set -u` treats an empty array's `${arr[@]}` expansion as unbound; bash 4+ does not, which is why the bug evaded smoke tests on the development machine. The smoke tests themselves were the second mistake: they all used `--ignore` to suppress self-detection (since the scanner reports its own definition files by design), so the no-`--ignore` codepath was never exercised before release.

Lesson logged to `LESSONS.md`: smoke tests must include the production-default invocation, not just the developer-debug invocation.

## [1.4.0] -- 2026-05-12

Adds `[skill:detect-ai-fingerprints]`, a mechanical scanner for stylistic rules 1-6 of `[rule:no-ai-fingerprints]`. Wired into `[skill:commit]` step 3 (pre-review gate) and `[skill:code-review]` start.

### Added -- detect-ai-fingerprints scanner (#46)

The scanner lives at `skills/meta/detect-ai-fingerprints/scan.sh`. Inputs: staged diff (default), working-tree diff (`--working`), GitHub PR diff (`--pr <n>`), commit/PR message text (`--message <text>`), or message file (`--message-file <path>`). Output: `file:line:rule-id` violations and a 0/1 exit code.

Catches rules 1, 2, 4, 5, 6 mechanically. Rule 3 (multi-paragraph docstrings on internal helpers) cannot be done mechanically without distinguishing public from internal API. Rules 7-11 are judgment-bound and stay in `[skill:code-review]`.

The scanner has no `[fingerprint-skip]` override. The narrow `--ignore <glob>` flag exists for ad-hoc inspection and for the bootstrap commit landing changes to the scanner; production gates do not pass it.

### Changed -- commit step 3 calls the scanner before code-review (#46)

`skills/git-workflow/commit/SKILL.md` step 3 invokes `[skill:detect-ai-fingerprints]` first. Non-zero exit blocks the commit; the scanner has no override. `[skill:code-review]` runs second for the structural rules and the six-layer methodology. The `[review-skip]` override applies only to code-review, not to the scanner.

### Changed -- code-review runs scanner as mechanical pre-flight (#46)

`skills/coding/code-review/SKILL.md` adds a "Mechanical pre-flight (run first)" section. Scanner findings prefix the six-layer human review so reviewer attention is not wasted on em-dash hunting.

### No breaking changes

Additive. Existing behaviour preserved; new scanner is invoked by callers but does not change their contracts.

## [1.3.0] -- 2026-05-12

Adds eleven mandatory always-on rules guarding against AI fingerprints in code, comments, commit messages, PR bodies, and chat output. From a hostile review of siege_utilities work that surfaced concrete failure modes, six stylistic and five structural.

### Added -- `_no-ai-fingerprints-rules.md` (#43)

The eleven rules at `skills/_no-ai-fingerprints-rules.md`:

1. No em-dashes (U+2014) anywhere; use `--`, a comma, or a period.
2. No "Why:" / "How to apply:" structured blocks in code comments or commit messages (carve-out for memory ledgers, skill files, rule files where structured rationale is the documented format).
3. Default to no docstring or a one-liner; multi-paragraph docstrings reserved for public API.
4. Strip self-justifying adverbs ("deliberately," "intentionally," "explicitly," "fundamentally," "essentially," "crucially," "notably").
5. Commit messages are subject + plain-prose body; no bullets, no headers, no diff narration; length determined by what the why requires.
6. No PR / sprint / issue references in code comments; `git log` is the history layer.
7. Tests must fail if production behaviour breaks ("if I reverted the implementation, would this test go red?").
8. No cargo-culted patterns across modules; each target gets tests for its actual public surface.
9. No speculative abstractions; introduce a fixture or base class only when a second caller exists.
10. Verify before asserting any method, class, attribute, flag, or behaviour; open the file and grep the symbol.
11. Grep before patching, not after; scope of a bug is wider than the diff that surfaced it.

The rules are mandatory. There is no `[fingerprint-skip]` override. The closest thing is the rule-2 carve-out for documentation formats.

### Negotiated changes during PR review

Rule 5 as originally proposed capped commit body at two sentences. The cap was rejected after counter-proposal: it would have banned legitimate multi-paragraph commit bodies in non-AI engineering practice (Linus, Postgres, Kubernetes maintainers). Replaced with structural ban (no bullets, no headers, no self-justifying adverbs, no diff narration) plus length-determined-by-what-the-why-requires guidance. Counter-proposal accepted by parent session before merge.

Rule 10 trigger tightened: "before writing code, a test, or documentation that names a method, class, attribute, flag, or behaviour."

### Changed -- commit skill aligned with rule 5 (#43)

`skills/git-workflow/commit/SKILL.md` Body section rewritten as plain-prose guidance: no bullets, no headers, no self-justifying adverbs, no diff narration. Length determined by what the why genuinely requires.

### Changed -- self-consistency sweep on rule files and root docs (#43)

Em-dashes removed from all `_*-rules.md` files plus `CONTRIBUTING.md`, `CHANGELOG.md`, `README.md`, and `LESSONS.md`. Banned adverbs (rule 4) removed from the same set, except where rule 4 itself lists them as quoted examples. Skill-tree sweep (~100 `SKILL.md` files) deferred to a follow-up PR.

### No breaking changes

The rules are new always-on additions. The commit-skill Body section change tightens existing guidance without changing the skill's contract.

## [1.2.1] -- 2026-05-12

Tightens `[rule:verify-before-execute]` by requiring a same-conversation `[skill:think]` reference for non-trivial actions.

### Changed -- verify block requires Design line for non-trivial actions (#37)

The verification block gains a fourth line:

```
- **Design:** <for non-trivial actions -- same-conversation [skill:think] reference>
```

Triggers and exemptions are quoted from `[skill:think]`'s "When This Skill Applies" section verbatim -- same triggers (new feature, refactor, architecture change, schema change, >3 files, non-obvious approach) and same exemptions (single-line fix, step-by-step user instructions, doc-only edit, git op). Cross-referencing rather than paraphrasing prevents drift.

The constraint is "same-conversation," mirroring Evidence's "same-response." Designs go stale across conversation boundaries -- a design from a prior session does not satisfy the Design line.

Worked examples updated; two anti-patterns added (skipping Design with "it's straightforward"; treating a prior session's design as current). Relationship-to-other-rules section pairs think with verify explicitly.

## [1.2.0] -- 2026-05-12

Adds the `verify-before-execute` always-on rule: every side-effecting action must be preceded by a visible verification block grounded in same-turn evidence. Addresses the recurring observation that agents take actions without first investigating the actual state.

### Added -- `_verify-before-execute-rules.md` (#35)

New always-on rule that requires a visible verification block before any `Write`, `Edit`, `NotebookEdit`, side-effecting `Bash`, commit, push, delete, or deploy:

```
**Verify-before-execute**
- **Standards:** <which rules/skills/checklists apply>
- **Intent:** <one sentence linking goal to this specific change>
- **Evidence:** <for corrections only -- observed failure + same-turn tool call>
```

The strongest constraint: for corrections, the Evidence line must reference a tool call from the **same response**, not a prior turn or memory. Files change between turns; treating prior-turn knowledge as current-turn evidence is the primary failure mode this rule addresses.

The block is mandatory. The single override is `[verify-skip: <reason>]` and is itself a flag for retrospective review.

The rule includes worked examples (correction with same-turn evidence, feature with omitted Evidence line, trivial action with override) and an anti-pattern catalog covering "editing a file without reading," "claiming a test passes without running it," "retrying a failed command in hope," and "treating prior-turn reads as current evidence."

### Changed -- commit skill wires the rule (#35)

`skills/git-workflow/commit/SKILL.md` adds step 0 (verify-before-execute block before any other check) and a checklist row. Other skills (code-review, create-pr) intentionally not wired yet -- observe whether the commit-skill wiring catches the failure mode in practice before broadening.

### No breaking changes

Additive only. Existing skills retain their behavior; the new rule loads always-on but is enforced by judgment (no CI/lint check on block format yet -- kept as a possible follow-up if the discipline doesn't hold).

## [1.1.0] -- 2026-05-08

Adds the lessons-learned rules pipeline: a three-tier system that turns recurring code-review findings, CodeRabbit threads, and incident lessons into durable, evidence-backed rules. Also tightens the Definition of Done by running code-review at commit time, not just at PR-open.

### Added -- Pre-commit code-review gate (#29)

Operationalizes Definition of Done criterion (a) at the pre-commit transition. Every commit invokes `[skill:code-review]` against the staged diff. Blockers stop the commit; Majors must be fixed in the same commit or deferred to a follow-up ticket. A `[review-skip]` override exists for documented exceptions, mirroring `[no-ticket]` and `[direct-commit]`.

The pre-PR review (in `[skill:create-pr]`) still runs as a second pass over the cumulative diff. The two reviews are complementary: pre-commit catches findings while context is fresh; pre-PR catches drift across multiple commits.

- `skills/git-workflow/commit/SKILL.md` -- new step 3 + Pre-review gate section + checklist row
- `skills/_definition-of-done-rules.md` -- criterion (a) names both transitions; transitions table updated

### Added -- Lessons-learned rules pipeline (#31, #33)

Three-tier system for capturing, distilling, and curating durable rules:

| Tier | Lives in | Owned by | Promotion gate |
|---|---|---|---|
| 1 -- Ledger | `<repo>/LESSONS.md` | `[skill:lessons-learned]` | recurrence ≥ 3, or 1 production incident, or Critical-severity → Tier 2 |
| 2 -- Project rules | `<repo>/.claude/rules/<topic>.md` | `[skill:distill-lessons]` | appears in 2+ projects, or is language/framework-level → Tier 3 |
| 3 -- Org rules (this repo) | `claude-configs-public/skills/_*-rules.md` | Human PR with cited evidence | (top of pipeline) |

**New skills:**
- `skills/meta/lessons-learned/` (+ `template/LESSONS.md`) -- Tier-1 capture. Three discipline rules: every entry has a link, rules-not-advice, recurrence counter not duplicates.
- `skills/meta/distill-lessons/` -- Tier-1 → Tier-2 promotion. One rule at a time, with a conflict gate (refuses to write a contradictory rule) and human wording confirmation.
- `skills/meta/rules-audit/` -- cross-tier hygiene pass. Four phases: Tier-1 hygiene, Tier-2 hygiene, cross-tier (Tier-2 → Tier-3 candidates, conflicts with newer evidence, stale upstream rules), coverage. Surface-only, never auto-acts.

**Integration:**
- `skills/coding/code-review/SKILL.md` -- loads project `.claude/rules/*.md` at the start of every review; logs recurring findings via `[skill:lessons-learned]` at the end.
- `skills/session/coderabbit-response/SKILL.md` -- new step 8: feed the ledger for recurring CR findings.
- `skills/session/pr-comments/SKILL.md` -- new workflow step: feed the ledger for recurring human-reviewer flags.
- `skills/session/wrap-up/SKILL.md` -- sweeps for ledger entries before the CLAUDE.md update; checks rules-audit cadence and nudges (non-blocking) if >60 days since last audit; clarifies CLAUDE.md = session-scoped, LESSONS.md = durable.

### Added -- Tier-3 PR requirements documented (#33)

`CONTRIBUTING.md` now has a "How rules get promoted into this repo" section. Adding or amending a rule in any `_*-rules.md` requires citing ≥2 Tier-2 projects (or 1 + language/framework justification), listing the originating Tier-1 evidence, and passing the conflict gate. PRs without cited evidence are asked to gather evidence first or downgrade to discussion issues.

### No breaking changes

All additions and additive integrations. Existing skills retain their behavior; new behavior is opt-in via the new skills. Downstream consumers can pin to `v1.1.0-nested` or `v1.1.0-flat` once published.

## [1.0.0] -- 2026-05-07

Major release. Decouples skill identity from filesystem layout; one source serves Claude Code (resolver hook) and Craft Agent (slash-command pane) via a build step.

### Added -- Dual-layout build (slug-token references)

Decouples skill identity (slug) from filesystem layout. Cross-references between skills now use `[skill:<slug>]` and `[rule:<slug>]` tokens; the build expands them to layout-appropriate paths.

- `bin/build.py` -- produces `dist/nested/` (mirrors source for Claude Code with the resolver hook) and `dist/flat/` (leaf skills at `skills/<slug>/` for Craft Agent's pane). Token resolution + RESOLVER generation per layout.
- `bin/sync-skill-references.py` -- mechanical converter from path-form to token-form Markdown links. Used for the one-time migration; CI runs it in `--check` mode to enforce token form on every PR.
- `skills/RESOLVER.template.md` -- slug-token version of the resolver. Build emits per-layout RESOLVER.md from this template.
- `.github/workflows/build-and-publish.yml` -- validate references on every PR; build and publish to `release/nested` and `release/flat` on every push to main; tag fan-out (`vX.Y.Z` → `vX.Y.Z-nested` + `vX.Y.Z-flat`) on tag push.
- `CONTRIBUTING.md` -- slug-token convention, contributor workflow, build commands, downstream consumer instructions.

### Changed -- `RESOLVER.md` is now a build artifact

`skills/RESOLVER.md` removed from source; replaced by `skills/RESOLVER.template.md`. The build generates `RESOLVER.md` per layout with paths appropriate to that layout. Hand-editing the resolver now means editing the template.

### Changed -- Cross-references converted to tokens (mechanical)

249 skill cross-references and 39 rule cross-references across 46 SKILL.md and `_*-rules.md` files converted from path-form Markdown links to `[skill:slug]` / `[rule:slug]` tokens. No content change beyond link form. Going forward, contributors use tokens; CI catches path-form references that slip in by habit.

### Breaking -- pin to a release-branch tag, not the source tag

`main` now contains build infrastructure (tokens unresolved). Downstream consumers should pin to `v1.0.0-nested` or `v1.0.0-flat` (release-branch tags), not `v1.0.0` (source tag). See [Distribution layouts](README.md#distribution-layouts).

This is a breaking change to the consumption pattern; existing v0.x consumers pulling from `main` need to update their subtree pull command. The skills themselves are unchanged.

## [0.3.0] -- 2026-05-06

Adds the Definition of Done as an always-on rule with hard enforcement, and makes `pre-work-check` and `think` slash-invokable to match their README classifications.

### Added -- Definition of Done (`_definition-of-done-rules.md`)

New always-on rule file `skills/_definition-of-done-rules.md`, sibling of `_principles-rules.md` and `_output-rules.md`. Five hard criteria for "done":

- **(a) Code-reviewed** -- every behavior change goes through review
- **(b) Edge cases explored** -- concrete checklist (empty / boundary / duplicate / out-of-order / very-small / very-large / mixed-types / partial-failure / null / identifier-collision)
- **(c) Tests written** -- mandatory; no test infrastructure means add it first; PRs without tests must justify in description
- **(d) Non-trivial updates → update the ticket** -- status, comments, links, final summary
- **(e) Work has a ticket** -- every behavior change starts from one

Hard enforcement, not recommendations. Soft rules erode; these are documented responses to specific Siege incidents.

Cross-referenced from:
- `skills/coding/SKILL.md` Rule 6 (one-line reference)
- `skills/coding/python/SKILL.md` "Tests and Documentation" section (paragraph reference)
- `skills/coding/code-review/SKILL.md` §1 (edge-case checklist promoted from one bullet to 9-item explicit checklist)
- `skills/git-workflow/create-pr/SKILL.md` ("Definition of Done gate (mandatory)" subsection -- failed criteria → PR opens as draft)
- `skills/session/wrap-up/SKILL.md` (Step 0 verification ahead of commit/cleanup)

Registered in `skills/RESOLVER.md` Conventions table.

### Changed -- `pre-work-check` and `think` are slash-invokable

Both skills already classified as user-invokable in README (Action / Analytical). Frontmatter brought into line:

- `skills/planning/pre-work-check/SKILL.md` -- `disable-model-invocation: true` added; now slash-invokable as `/pre-work-check`
- `skills/thinking/think/SKILL.md` -- `disable-model-invocation: true` added; now slash-invokable as `/think`

Resolver-driven enforcement is unchanged. Both skills remain auto-applied gates via the resolver hook; the change adds manual invocation as an option.

### Documentation

- `README.md` -- adds `_definition-of-done-rules.md` to Always-on conventions table; new "Definition of Done" section explaining the five criteria and PR/wrap-up gating

## [0.2.0] -- 2026-05-02

## [0.2.0] -- 2026-05-02

Spatial skill overhaul -- adds the four-engine spatial skill set (PostGIS / GeoPandas / Sedona / DuckDB-spatial), the universal cross-engine principles, two book distillations (Mastering PostGIS, Geographic Data Science with Python), and substantially expanded spatial-statistics coverage.

### Added -- Spatial skill set (`feat/spatial-skill-overhaul`)

A four-engine spatial skill set with capability-tier dispatch. Replaces the generic "spatial" decision skill with per-engine operational skills plus an augmented router.

**New skills:**

- **`skills/coding/geopandas/`** -- GeoPandas + folded Shapely for single-node Python spatial work. Has explicit no-GDAL fallbacks for `geo-lite` environments.
- **`skills/coding/sedona/`** -- Apache Sedona for distributed spatial work on Spark. One skill for both PySpark and Scala scaffolding (the spatial logic is identical). Includes raster.
- **`skills/coding/duckdb-spatial/`** -- DuckDB's spatial extension as the no-server / no-GDAL path. Bundles GEOS / GDAL / PROJ in a single binary; the strongest single tool for GDAL-less environments (Lambda, slim images, locked-down envs).

**Augmented:**

- **`skills/coding/postgis/`** -- added 9 reference files (Mastering PostGIS distillation, indexing strategies, geometry vs geography, spatial joins performance, query optimization, topology, vacuuming and bloat, pitfalls, SU-PostGIS interop map). Existing SKILL.md preserved; new "Companion shelves and references" section links them.
- **`skills/analysis/spatial/SKILL.md`** -- augmented as the load-bearing engine-selection router. Three axes: data scale × GDAL availability × workload pattern. Existing 6-step decision framework preserved; new "Always start with: capability detection" prelude calls `siege_utilities.geo.capabilities.geo_capabilities()`. Six new reference files: engine-selection, gdal-availability-matrix, crs-decision-tree, siege-utilities-spatial, capability-tiers, spatial-statistics.

**siege_utilities integration:**

Each engine has a dedicated `siege-utilities-<engine>.md` reference describing what SU obviates and what's still bring-your-own. Cross-engine consolidated map at `skills/analysis/spatial/references/siege-utilities-spatial.md`.

**Resolver registrations:**

- `skills/RESOLVER.md` Coding section: rows for `geopandas`, `sedona`, `duckdb-spatial` (PostGIS row already existed)
- `skills/RESOLVER.md` Analysis section: spatial row reframed to emphasize router's dispatch role
- `RESOLVER.md` (top-level) Writing-code section: row pointing at `analysis/spatial/SKILL.md` as the entry for any spatial work

### Added -- Universal cross-engine spatial principles

`skills/analysis/spatial/references/principles/` -- 6 files articulating the spatial principles that translate across all four engines (PostGIS, GeoPandas, Sedona, DuckDB-spatial). Distinct from the engine-faithful Mastering PostGIS distillation (which is PostgreSQL-specific). Each principle file shows the principle, why it's universal, and per-engine implementation:

- `index.md` -- meta-index + reading order
- `crs-is-meaning.md` -- SRID as semantic layer; project before measuring
- `validate-on-ingest.md` -- repair geometry at the boundary; never silently drop
- `bbox-pre-filter.md` -- every fast spatial op = bbox pre-filter + exact predicate
- `subdivide-complex-polygons.md` -- universal 10-100× speedup; per-engine recipes
- `spatial-indexing-discipline.md` -- every spatial column gets a spatial index, always
- `name-by-srid.md` -- column-naming convention that makes CRS bugs surface at schema-validation time (load-bearing for engines without per-row CRS storage)

### Updated -- Mastering PostGIS chapters 3-9 added

Following Ch 1-2 in the previous commit, Ch 3 (vector operations), 4 (raster), 5 (exporting), 6 (ETL), 7 (PL/pgSQL programming), 8 (web backends -- `pg_tileserv` / `pg_featureserv` / MVT), 9 (pgRouting). Each is principle-level distillation with cross-links to topic refs and per-engine notes where principles transfer.

### Updated -- Topology framing reversed

`skills/coding/postgis/references/topology.md` was framed as "rarely the right tool." Reframed to **option C (pragmatic with use cases)** centered on the load-bearing Siege use case: **point-derived boundaries** (Voronoi tessellation, alpha-shape concave hulls, kernel-density contours, regionalization output). When you produce boundaries from points, shared-edge integrity matters and topology earns its operational complexity. Concrete worked example for Voronoi + topology pipeline. Cross-engine note: topology is PostGIS-specific; other engines reconstruct meshes per operation.

### Added -- *Geographic Data Science with Python* distillation + 5 topic refs

Distillation of [GDSPy](https://geographicdata.science/book/intro.html) (Rey, Arribas-Bel, Wolf, 2023; CC-BY-NC-ND online edition) -- the canonical modern textbook for spatial analysis on top of GeoPandas + the PySAL ecosystem. Companion to the Mastering PostGIS distillation: GDSPy is methodology-faithful (engine-agnostic math); Mastering PostGIS is engine-faithful (PostgreSQL idioms).

- `analysis/spatial/references/geographic-data-science-distilled.md` -- book intro, chapter map, currency caveat, citation
- `analysis/spatial/references/spatial-weights.md` -- the W matrix in depth; kernel/KNN/distance-band/hybrid; standardization; sensitivity (was under-weighted in `spatial-statistics.md`)
- `analysis/spatial/references/regionalization.md` -- constrained spatial clustering (max-p / SKATER / AZP); redistricting algorithms; compactness measures (Polsby-Popper, Schwartzberg, Reock); pointers to `gerrychain`
- `analysis/spatial/references/spatial-inequality.md` -- Gini, Theil, Atkinson; **Theil decomposition into between-region vs within-region inequality**; Lorenz curves
- `analysis/spatial/references/spatial-feature-engineering.md` -- neighbor-aggregate features, distance-to features, density features; **spatial cross-validation as non-negotiable** (random K-fold leaks signal across spatially-adjacent rows)
- `analysis/spatial/references/point-pattern-analysis.md` -- Ripley's K, L, G, F, J functions; KDE; CSR tests; cross-K for two-pattern association (reverses earlier "out of scope" call)

### Added -- Mastering PostGIS book-skill folder structure

`skills/coding/postgis/references/mastering-postgis-distilled.md` (single file) promoted to `skills/coding/postgis/references/mastering-postgis/` (folder with chapter-themed reference files mirroring the book's TOC). `index.md` carries the meta-index, currency caveats, and citation; chapter files are added incrementally (Ch 1 + Ch 2 done in this PR, Ch 3-9 deferred to a follow-up).

### Updated -- siege-utilities-duckdb-spatial.md

Added the 4th per-engine SU interop map for symmetry with the other three engines. Documents SU's currently-thin DuckDB integration (format conversion only) and the SU-1 / SU-7 / SU-9 upstream PR candidates that would close most inline-SQL gaps.

### Updated -- Sedona scaffolding rebalanced toward PySpark

Sedona content was equal-weighted between PySpark and Scala; rebalanced to **PySpark as the default scaffolding** since most Siege Sedona work is Python. Scala variant moved to a single dedicated reference file (`scaffolding-python-vs-scala.md`).

### Updated -- spatial-statistics.md expanded

Was ~250 lines; now ~580 lines with hotspot analysis substantially expanded (methodological choices, multiple-testing correction, edge effects), plus new use cases: empirical Bayes rate smoothing, segregation indices, 2SFCA accessibility. Per-engine implementation matrix for 11 methods. Cross-links to the new GDSPy-derived references above.

### Documentation

- `README.md` -- updated Router Skills table to reflect actual sub-skills; added Always-on conventions section listing all `_*-rules.md` files; added Spatial skills section with per-engine table; added Releases & versioning section; corrected stale Reference Skills entries; added pre-work-check / qml-component-review / infrastructure/ops to skill tables; added `siege_utilities` first-class section.

## [0.1.0] -- 2026-05-02

First tagged release. Marks the inaugural stable surface of `claude-configs-public` as a usable, reusable Claude Code skill catalog with the **DBrain** book-skill library, an always-on rules system, and the resolver-gated discovery layer.

### Added -- DBrain book-skill library (`skills/shelves/`)

A book-derived skill library integrated and adapted from two MIT-licensed upstream skill libraries -- [ZLStas/skills](https://github.com/ZLStas/skills) and [wondelai/skills](https://github.com/wondelai/skills) -- organized into 11 topic shelves:

- `engineering-principles/` -- Clean Code, Clean Architecture, Design Patterns, Domain-Driven Design, Refactoring Patterns, Pragmatic Programmer, Software Design Philosophy
- `systems-architecture/` -- Designing Data-Intensive Applications, System Design, Microservices Patterns, Release It!, High-Performance Browser Networking, System Design Interview
- `languages/` -- Effective Python / Java / Kotlin / TypeScript, Kotlin in Action, Spring Boot in Action, Programming Rust, Rust in Action, Using Asyncio in Python, Web Scraping with Python
- `data-and-pipelines/` -- Data Pipelines Pocket Reference (Densmore)
- `product/` -- Jobs to Be Done, Continuous Discovery, Design Sprint, Lean Startup, Lean UX, Inspired, The Mom Test, Improve Retention
- `marketing/` -- CRO, StoryBrand, Contagious, Made to Stick, Scorecard / One-Page Marketing, Hooked
- `sales/` -- Predictable Revenue, Negotiation, Influence, $100M Offers
- `strategy/` -- Blue Ocean, Crossing the Chasm, Traction (EOS), Obviously Awesome
- `design/` -- Refactoring UI, iOS HIG, UX Heuristics, Web Typography, Top, Don't Make Me Think, Microinteractions
- `team/` -- Drive (Pink), the 37signals Way
- `storytelling/` -- Storytelling with Data, Animation at Work

Inspired by [GBrain](https://github.com/garrytan/gbrain). 53 unique book skills, each with an attribution footer pinning the upstream commit.

### Added -- Always-on rules

Sibling files of `_output-rules.md` and `_data-trust-rules.md`, registered in the resolver Conventions table:

- `_principles-rules.md` -- Clean Code maxims (always-on for any code task)
- `_python-rules.md` -- Effective Python idioms
- `_jvm-rules.md` -- Effective Java + Effective Kotlin (merged), applied for Java / Kotlin / Scala-on-Spark
- `_typescript-rules.md` -- Effective TypeScript idioms
- `_rust-rules.md` -- Rust idioms
- `_siege-utilities-rules.md` -- workspace-wide preference for [`siege_utilities`](https://github.com/siege-analytics/siege_utilities) before writing local helpers; consider upstream PRs when the gap is generic

### Added -- New skills

- `coding/scala-on-spark/` -- thin delegating skill that fires for `.scala` / `%scala` / `Dataset[T]` work and chains `coding/spark/` + `shelves/languages/effective-java/` + `shelves/languages/effective-kotlin/` + `shelves/systems-architecture/data-intensive/`.
- `coding/qml-component-review/` -- QML component decomposition, properties-in / signals-out discipline, MuseScore plugin work.
- `infrastructure/ops/` -- guardrails for shared infrastructure (cyberpower UPS, K8s pod limits, Rundeck concurrency).

### Added -- Companion-shelves delegation in existing coding skills

Inserted "Companion shelves" sections into `coding/python`, `coding/python-patterns`, `coding/python-exceptions`, `coding/code-review`, `coding/sql`, `coding/spark`, `coding/django`, `coding/postgis`, `coding/pipeline-jobs`. Each block points the agent to the relevant book skills in `shelves/` for principle-level rationale alongside the project-specific skill content.

### Added -- Resolver registrations

- `skills/RESOLVER.md` Conventions table now lists all `_*-rules.md` files (DBrain rules + siege_utilities rule).
- `skills/RESOLVER.md` Coding section gains rows for `scala-on-spark` and `qml-component-review`.
- `skills/RESOLVER.md` Planning section gains row for `pre-work-check`.
- `skills/RESOLVER.md` Infrastructure section gains row for `infrastructure/ops`.
- `skills/RESOLVER.md` new "Shelves (book-derived libraries)" section dispatches to each of the 11 shelves.
- Top-level `RESOLVER.md` Writing-code section gains rows for Scala on Spark, service-boundary design, storage-engine selection, and Python utility helpers (siege_utilities-first).

### Added -- `LICENSE` (MIT)

First explicit license file. Matches both upstream sources.

### Added -- `THIRD_PARTY_NOTICES.md`

Full attribution for upstream MIT-licensed skill libraries with commit pins and the per-book mapping.

### Fixed

- `skills/analysis/SKILL.md` -- restored data-trust framing as the first question of the analysis router. Spatial / entity-resolution / graph methods exist *because* tabular identifiers are dirty; opening the router with "do you actually need geometry?" inverted that premise. Also added Rule 5 making `_data-trust-rules.md` an always-on convention rather than documentation.
- `skills/coding/python/SKILL.md` -- restored "Tests and Documentation -- non-negotiable" section. The only place in the skills tree making tests + docs a hard merge gate at the language level.
- `skills/coding/SKILL.md` -- restored Rule 5 (`_output-rules.md` discovery path), Rule 6 (language-agnostic tests-and-docs policy), and the `python-patterns` / `python-exceptions` reviewer-lens gotcha.

### Documentation

- `README.md` -- DBrain section, shelf overview table, Credits, GBrain attribution, MIT license note.
- This `CHANGELOG.md`.

[Unreleased]: https://github.com/siege-analytics/claude-configs-public/compare/v2.0.1...HEAD
[2.0.1]: https://github.com/siege-analytics/claude-configs-public/releases/tag/v2.0.1
[2.0.0]: https://github.com/siege-analytics/claude-configs-public/releases/tag/v2.0.0
[1.6.1]: https://github.com/siege-analytics/claude-configs-public/releases/tag/v1.6.1
[1.6.0]: https://github.com/siege-analytics/claude-configs-public/releases/tag/v1.6.0
[1.5.0]: https://github.com/siege-analytics/claude-configs-public/releases/tag/v1.5.0
[1.4.1]: https://github.com/siege-analytics/claude-configs-public/releases/tag/v1.4.1
[1.4.0]: https://github.com/siege-analytics/claude-configs-public/releases/tag/v1.4.0
[1.3.0]: https://github.com/siege-analytics/claude-configs-public/releases/tag/v1.3.0
[1.2.1]: https://github.com/siege-analytics/claude-configs-public/releases/tag/v1.2.1
[1.2.0]: https://github.com/siege-analytics/claude-configs-public/releases/tag/v1.2.0
[1.1.0]: https://github.com/siege-analytics/claude-configs-public/releases/tag/v1.1.0
[1.0.0]: https://github.com/siege-analytics/claude-configs-public/releases/tag/v1.0.0
[0.3.0]: https://github.com/siege-analytics/claude-configs-public/releases/tag/v0.3.0
[0.2.0]: https://github.com/siege-analytics/claude-configs-public/releases/tag/v0.2.0
[0.1.0]: https://github.com/siege-analytics/claude-configs-public/releases/tag/v0.1.0
