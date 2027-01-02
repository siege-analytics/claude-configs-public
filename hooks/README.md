# Hooks

One guard, `hooks/guard.py`, checks tool calls. It refuses only what cannot be
undone, for the reasons in [`permitted-refusals.json`](permitted-refusals.json).
Everything else is allowed, including commands it does not know.

| Reason | Category | What it prevents |
|---|---|---|
| `secret-staged` | exposing credentials or sensitive data | A key or password enters Git history, a comment or a web request and is published. |
| `data-destroyed` | destroying data, history or other people's work | Files, stored objects or table data are gone and cannot be brought back. |
| `work-destroyed` | destroying data, history or other people's work | Changes or commits that exist nowhere else are lost. |
| `history-forced` | destroying data, history or other people's work | A protected branch loses commits that others rely on. |
| `protected-branch` | pushing or committing directly to a protected branch | Unchecked work lands on a branch that others build from. |
| `promotion-source` | promoting to main from anything but develop | Work reaches main without having been integrated on develop. |
| `merge-unproven` | merging with failed or missing required checks | Broken work is merged past the checks that would have caught it. |
| `checks-skipped` | merging with failed or missing required checks | Git hooks or commit signing are silently turned off. |
| `access-changed` | changing access, credentials or repository protection | Someone gains or loses access, or a repository loses its protection. |
| `production-write` | production money or data switches | Live data or a public figure changes outside its normal route. |
| `guard-tampered` | tampering with the installed guard's code files | The other refusals stop working without anyone noticing. |

The guard reads through wrappers such as `cd x &&`, `env`, `bash -c`, pipes,
`xargs` and `find -exec`. Quoted text that is not run is not judged.

| File | Event | Effect |
|---|---|---|
| `guard.py` | `PreToolUse`, native `commit-msg` and `pre-push` | Refuses the reasons above |
| `resolver/inject-resolver.sh` | `UserPromptSubmit` | Adds the kernel and the matching skills; never refuses |
| `git/vergil-quote.sh` | `PostToolUse` | Prints a quote after a commit |

## Changing what it refuses

- `hooks/_test/guard_test.py` runs ordinary work through every registered hook
  and expects no refusal. It also fails if any other hook can refuse.
- `max_guard_lines` is the current size of the guard and its launchers. Lower
  it when they shrink. A higher number, or a new reason, needs a new entry in
  `owner_decisions` that records the owner's own decision.
- Reviews advise. They do not belong here.

## Merging

`gh pr merge N --squash --match-head-commit <full sha>` works for your own open
pull request when every required check passed on that commit. `--auto` works
while checks run. `--admin` is refused.

## When the guard cannot run

A note is printed and the work continues. Only text that plainly names a forced
push, a push to a protected branch, an administrator merge, a deletion of stored
data or a change of secrets is refused. Extra files in the installed package are
ignored.

## Limits

- The guard reads commands, file edits and manifests. It cannot see what a
  script does, so a money switch set inside a program is not seen.
- Staged files are judged by name. GitGuardian scans their content in CI.

## Install

Terminal Claude Code: [docs/core-authoring-profile.md](../docs/core-authoring-profile.md).
Craft: `bash bin/install.sh --workspace <slug>`. A direct clone: copy the block
in [`settings-snippet.json`](settings-snippet.json) into your settings with the
real path, and run `bash bin/install-hooks.sh --git-repo <repo>` for the native
Git hooks. Installers remove the registrations of hooks that the guard replaced.

## Test

```bash
bash hooks/_test/guard.test.sh
```
