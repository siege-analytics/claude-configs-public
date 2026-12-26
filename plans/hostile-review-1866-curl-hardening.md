---
propagation-deferred: the draft PR body for the #1866 curl hardening follow-up carries this review; no separate ticket comment is posted
---

# Independent review: curl lane hardening follow-up (#1866)

Reviewer: a separate read-only agent that did not write the change. Method: it read the exact diff, ran real classifier and real hook probes from scratch scripts outside the repository, measured shell behavior, and ran the curl test file. It wrote nothing to the repository or to GitHub.

## Round 1 verdict: FAIL (two confirmed defects)

1. `ls || cd S && curl -q -sS -o rel URL` (cwd outside the Task scope) was authorized: the `cd` is skipped when the left side succeeds, so curl writes in the original directory. Cause: only the operator after a `cd` was considered.
2. `curl -sS -o S/out URL | printf x > S/.curlrc` with HOME in scope was authorized: the later pipeline element starts together with curl and wrote the curlrc it reads (the reviewer measured 20 of 20 trials; re-measured by the author).

Areas it checked with nothing found: earlier writers joined by `;`, `&&`, `||`, `|`; `HOME=`, `CURL_HOME=`, `XDG_CONFIG_HOME=`, `env`, `export`, `set -a`, `alias`, `source`, `nohup`, `xargs`, `find -exec`; subshell and brace groups; `$'..'` and `$".."`; double-quoted backslash in the output; `cd` followed by newline, `;` or `||`; ordinary literal downloads and `cd DIR && curl` staying in the lane; test binding of the tokenizer parity test.

## Round 2 verdict on the final bytes: PASS

Both defects were fixed additively (`previous_op == '||'`; a curl that is not the last pipeline element declines without `-q`) and covered by new tests. The reviewer re-probed `&&` after a skippable left side, `!`, `if`/`while`/`for`/`case`/`time`/`coproc`/`wait`, background `&`, curl on the left of `&&`/`||`, `xargs`/`find -exec`, redirects on the curl command itself, lossy words in other arguments, and closure and `previous_op`/`follow` plumbing. No confirmed defect.

## Residual and accepted

- Over-cautious refusals: a curl without `-q` that feeds a pipe, and a `cd` preceded by an earlier skippable `||` anywhere in the same chain.
- The reader allowlist is assumed not to write a curlrc.
- The generic model has the same three gaps for other commands; out of scope here.
