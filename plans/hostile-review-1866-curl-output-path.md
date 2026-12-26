---
propagation-deferred: the draft PR body for the #1866 curl output-path repair carries this review; no separate ticket comment is posted
---

# Independent review: literal curl download output path (#1866)

Reviewer: a separate read-only agent that did not write the change. Method: it read the exact patch (470 lines at review time), called `action(command, cwd)` from `hooks/lib/task_actions.py` on about 200 command strings without executing any of them, tested real filesystem edge cases (FIFO, directory, hard link, symlinks, `/dev` targets) in a scratch directory, and mutated two rules in a scratch copy to check that the new tests bind to the parser. It wrote nothing to the repository or to GitHub.

## Verdict on the exact patch

PASS. No blocker and nothing important. In no probe did the new route authorize more than one in-scope output file.

Areas checked with nothing found: upload, config-file and remote-name shapes (`-T`, `-d`, `-F`, `-X` other than GET, `-K`, `-O`, `-J`, `--next`, `--url`); shell metacharacters (substitution, backticks, variables, globs, brace groups, here-strings, redirects); environment tampering (`CURL_HOME`, `HOME`, `export`, `source`, `alias`, wrappers); output edge cases; URL regex gaps (userinfo, IPv6, braces, brackets, whitespace, empty port); curlrc and the first-argument `-q` rule; regressions against the baseline classifier; and test binding (dropping the curlrc check or the `..` rule each failed exactly one test).

## Nits and how they were handled

1. Unquoted `~` in a consumed `-A` value would send the home path as the User-Agent. Fixed: values starting with `~` or `=` are not modelled.
2. zsh `=cmd` expansion in `-o`. Fixed: a leading `=` in the output path is not modelled. The generic route had the same gap before this change.
3. The secret screen is keyword-only. Fixed in part: anchored token-shape patterns (`ghp_`, `github_pat_`, `AKIA`, `eyJ`, `sk-`, `xox`) were added. A literal secret cannot be proved absent; this is documented.
4. The curlrc check reads the hook's environment and sees nothing created inside the same command. Fixed by a code comment; accepted limit.
5. Test gaps (`-q` not first, option-looking `-A` value, `-A ~`, `-o =x`, individual flag positives). Fixed: cases added.

## Verdict on the fix delta

PASS. The reviewer read the 51-line delta and the regex: the anchored token patterns only add refusals and cannot open a bypass; `risk-assessment.css` is not matched; the `~`/`=` guard covers text and header values and `-o`. Residual, accepted: a secret directly preceded by a word character slips the anchored patterns. The reviewer did not rerun the suite; the author did, on the final bytes (17 of 17 curl tests passing).
