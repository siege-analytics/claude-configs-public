# Independent review: a stray cache in the installed package (#1943)

| Commit | Verdict |
|---|---|
| da5ae0e9cacdf041d5d0e2251633edf513f57b0c | FAIL |
| 8303f505a67825367057425cc95662d5a5f8120e | PASS |

Current verdict: PASS. No critical findings are open at the second commit. Four minor findings (P3) remain.

## What was checked and how

First commit:

- Read the diff, the launcher, the enrollment tool, the changed hooks and the list of files that the exporter puts in the package.
- Copied `hooks`, `bin` and `skills` to a scratch folder. Planted a harmful cache, of the kind Python runs without comparing it to the source, for every Python file. Started every hook script with four commands, every Python file in `hooks` and `skills` with and without `-I -B`, and every Python file in `bin` with `--help`. The environment was bare. Each cache left a marker if it ran.
- Called `verify_package` directly on 17 file shapes, and with forged file lists.
- Ran the documented new-Task command from a copy with one stray cache at a time.

Second commit:

- Read the whole difference between the two commits, except the generated catalog.
- Repeated all three experiments on a fresh copy.
- Built the real package with `bin/build.py` from a clone, and repeated the cache experiment on it, without its test folder. This covers all six shipped files in `bin`.
- Ran the two new tests from a clone with a scratch home folder. Both passed.
- Searched for other ways of loading Python code that the new source check would not see. Found none.
- Looked for stored hashes of the six changed program files that would now be wrong. Found none in `hooks`, `bin`, `skills`, `catalog` or `bundles`.

## Findings from the first commit

Closed P1, `bin/new-task-gate.py:11-20` ran a stray cache from the package.

- Original finding: the file set only `dont_write_bytecode`. That stops writing, not reading. It then imported `task_gate_bootstrap` and loaded `resolve-think-gate.py` before anything set `pycache_prefix`. The exporter ships it, `skills/think/SKILL.md` tells agents to run it, and as an agent command it does not get the launcher's environment. `verify_package` accepted a package with a planted cache, and the documented command then ran that cache, with and without `-I -B`. The old strict check had refused in this state, so it was also a regression.
- Now: line 11 turns off reading before the first package import. The same experiment, with a cache for each module in `hooks/lib` in turn, runs none of them, with and without `-I -B`. In the built package no planted cache ran from any file outside the test folder.

Closed P2, `hooks/lib/enrolled-workspace.py` had the same gap when started by hand.

- Now: it turns off reading at the top of the file. The planted cache of `bin/project-settings-bootstrap.py` no longer runs.

Closed P2, a symbolic link or special file gave a message without a name or a way to recover.

- Now: the message names the full path and says how to recover. Checked with a linked file, a linked cache, a linked cache folder and a named pipe. The test now checks the message for a linked cache.
- Small remainder: an unreadable file still gives a plain permission error, with the name but no package-specific recovery step.

Closed P2, the tests proved less than the self-review claimed.

- Now: the test reads every shipped Python file outside the test folder and fails if one loads another package file before it turns caches off. It also plants caches for the shipped `bin` files and starts `new-task-gate.py` in a bare environment, with and without `-I -B`.
- Limit: the source check reads Python files only. Python code inside shell scripts is covered by starting the hooks, not by this check.

Open P3, a folder that can be entered but not listed hides code from the hash.

- `rglob` skips such a folder without an error. A package folder `lib/tempfile` with mode 0311 and an `__init__.py` is still accepted, and its code runs in place of the standard module. This is older than both commits and needs a deliberate act by someone who can already write to the package.

Open P3, a `.DS_Store` file still locks every session. The message names it. This follows the stated rule.

Open P3, old logs are not moved. Unclassified blocks in the old place are no longer read.

## New finding at the second commit

Open P3, the shipped test files in `hooks/_test` still run a stray cache when a person starts them from the installed package.

- The package contains this folder. For example, `hooks/_test/lean_publication_review.py` ran a planted cache of `task_actions`. No hook or launcher step that was seen starts them from there, and the new test says that it leaves them out. Leaving the folder out of the package would remove the question.

## Questions settled

These answers hold for both commits.

- Ignored pattern: only files named `*.pyc` or `*.pyc.<digits>` directly inside `__pycache__` are ignored. Python source, `.so`, `.pyo`, an upper case folder name, a folder named `x.pyc` with code in it, and symbolic links all refuse. A hard link or a named pipe with a cache name is ignored. That is harmless as long as no reader uses caches.
- Hooks: no hook script, started in a bare environment, ran a planted cache.
- Launcher: it turns off reading before it loads package code, and it passes the setting to its hooks.
- Older record: without a file list, a stray cache still refuses.
- File list: it cannot make a wrong hash pass. An empty or forged list was still refused.
- Writes: no new file appeared in the package in any completed run.
- Log and tally: the writers and the readers use the same path expression. No other reader was found.

## Not checked

- The full test suite. Only the two new tests were run, and only on the second commit.
- No real install and no live session. The installed package was not touched.
- Linux, the headless server mode and the desktop application mode were only read.
- Hooks were started with four shell commands. Code that loads a module only for other commands or tools was checked by reading only.
- Shipped `bin` files other than `new-task-gate.py` were started only with `--help`. Skill scripts were started without useful arguments.
- The run over the shipped test folder was stopped early, so its list of affected test files is not complete.
- Some `bin` tools outside the package also run stray caches. They are not shipped, so this does not affect the installed package.
