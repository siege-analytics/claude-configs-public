# Native Task bootstrap and read-only multi-line probe review for #1866

## Assumptions

- Goal: a Craft-hosted session can create its own planned Task with the installed
  `bin/new-task-gate.py` from the native Bash process, and a newline-separated
  diagnostic probe of independent reads (`cd`, `echo`, `gh auth status 2>&1 | head`,
  `git --version`) is classified read-only. No arbitrary session ID, cross-session
  write, credential output, mutating expansion, shared gate or helper-identity
  spoofing is introduced, other guards stay independent, and every new check fails
  closed.
- Evidence that defined the defects: the issue comment on #1866 and two live
  reproductions in a Local Craft session. The installed helper run without the
  session directory exited 2 with `new-task-gate: verified current-session directory required`;
  the four-line probe was refused by destructive-guard, branch-guard and
  ticket-required (`directory control flow is unproved`) and by task-mutation-guard
  (`GitHub mutation requires a supported Task-scoped route`).
- Cause of A (from source): the router verifies the session from the hook payload and
  seals its own environment; the native Bash process has only the SDK id
  (`CLAUDE_CODE_SESSION_ID`) and no `CRAFT_AGENT_WORKSPACE`. The resolver then falls back
  to a bare SDK UUID under `cwd/sessions/<uuid>`. Cause of B: `read-only-command.py`
  returned "unproven" for any multi-line command, so the Git guards and the Task guard
  fell through to stricter paths.
- Not a sandbox: Task scope constrains modeled shapes. Variable or command-substitution
  indirection to the helper path, arbitrary Python and a scaffold with no session
  headers and no workspace variable are outside this change and documented.

## Test plan

- New real-subprocess and real-hook suite `hooks/_test/native_session_bootstrap_1866.py`
  (24 tests): an installed-layout copy of the scaffold, a scrubbed native environment,
  and every Bash PreToolUse hook from the settings snippet run against each shape.
  Positive: SDK-id-only bootstrap writes one planned record in the own session only;
  matching directory and SDK-id-in-native-variables still work; own `data/` clones
  are allowed; read-only probes pass all guards. Adverse: unknown, malformed,
  ambiguous or foreign SDK ids; foreign directory or identity variables; router-sealed
  variables; disagreeing workspaces; symlinked or misnamed sessions; repositories or
  scopes in any other session tree; mutating, token-printing and
  substitution-bearing multi-line commands; and dozens of non-literal helper
  executions and heredoc-hiding shapes at the hook, with the reads, stages and
  commit messages that merely name the helper kept allowed.
- Mutation check: with the five source files reverted to base, the first 17 tests
  produced 26 failing assertions across 8 tests; only refusal-only controls pass on both.
- Classifier suite `hooks/_test/read_allowlist.test.sh` extended with the multi-line
  probe, the unproven line shapes and every `gh auth status` token form.
- Existing suites: all 93 `hooks/_test/*.test.sh` files with a scrubbed environment and
  Python 3.11, plus the build-dependent suites after `bin/build.py`, the review-risk,
  kernel-budget, generated-authority, inventory and hook-validation checks.

## Findings

- Defect A repaired: the helper binds the SDK id to the one session whose strict header
  or anchors name it, inside the workspace it is installed in, and refuses any
  contradicting id, directory, workspace or router-sealed variable. The hook refuses any
  execution of the helper that is not the exact literal form.
- Defect B repaired: a multi-line command is read-only only if every non-blank line
  (at most 32, 8 KiB) is itself a complete proven read; any line that needs another,
  comment, keyword or unknown verb leaves the whole command unproven.
- Pre-existing credential exposure found and fixed: `gh auth status -t/--show-token`
  was classified read-only and prints the token. `gh auth status` is now proven only
  with `-a`, `--no-refresh` and an exact `-h/--hostname HOST`.
- Baseline failures, identical on the untouched base: `broad_staging`,
  `ca_enforcement_runtime`, `commit_detector` and `sensitive_files` hook suites
  (9, 8, 4 and 16 failing assertions), and `project_settings_bootstrap_test` (6).
  Nothing was weakened.
- Documented limits: indirection through a variable, command substitution or stdin
  into a shell, arbitrary Python, and no binding when the scaffold sits outside a
  workspace with session headers and no workspace variable is set.
- Live host proof: the unpatched installed helper reproduced defect A exactly in this
  Craft session. The patched helper is not installed here (installation is out of
  scope), so the fix is proven against an installed-layout fixture, not the live host.

## Independent review

A separate strong read-only reviewer examined the exact diff in six rounds and
reproduced every reported issue before it was fixed additively; the verdict record is
`plans/1866-native-bootstrap-independent-review.md`.
