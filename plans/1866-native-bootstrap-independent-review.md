# Independent review record for #1866 native Task bootstrap and read-only probes

A separate, strictly read-only reviewer examined the exact working-tree diff against
develop `aa0302cb88bccde8496def30ffe969fa6a5e92e8` in seven rounds, running the
change's own suites and its own reproductions against the real hooks. Every
finding below was reproduced by the reviewer before being fixed additively, and each
fix was re-reviewed. No secret value appeared in any report.

## Round 1

- High, confirmed: `CCP_HOOK_INPUT_JSON` in a native environment made the resolver's
  import-time correction rewrite the already-bound session. Fixed: router-sealed
  variables are refused before binding, and the helper re-verifies the session after
  the resolver loads.
- High, confirmed: an SDK id that did not bind fell back to a raw named session
  directory. Fixed: with an SDK id present, an unmatched or ambiguous id plus any
  named directory or identity is refused.
- Medium, confirmed: the hook refusal covered only one spelling; a native-host
  `CLAUDE_SESSION_ID` equal to the SDK id was falsely refused; prose and commit
  messages were over-blocked; own-session `data/` clones were refused. All fixed.
- Multi-line probe: about sixty inputs (quoting, continuations, heredocs, grouping,
  assignments, CR, size limits) found no wrong proof.

## Rounds 2 to 7

- Round 2: a variable such as `CLAUDE_SESSION_DIR` without any Craft marker skipped the
  binding, and shell keywords, `bash -lc`, `eval`, `source`, `uv run` forms were
  missed while wrapper arguments were over-blocked. Fixed with a command-word parser
  and a binding gate based on real session headers.
- Round 3: shell groups, `case`, `bash -c -e`, `env -S`, `time -p` and `find -exec`
  forms. Fixed.
- Rounds 4 to 6: successive attempts to treat heredoc bodies as data each let a real
  command hide (opener not first word, `<<` inside quotes, `cat=x bash`, `cat \<<`,
  continuation, a git alias, an empty body, an unclosed earlier quote). Resolved by
  removing the heredoc stripping entirely and always inspecting bodies, accepting one
  documented over-block: a heredoc body line that itself starts with the helper at a
  command position is refused.
- Round 7 verdict: **no must-fix.** The empty-body and unclosed-quote reproductions
  exit 2 through the real task-mutation hook, the removed function has no remaining
  reference, and the 24-test suite passes.

## Residual limits the reviewer agreed are documented, not defects

- Indirection through a variable or command substitution, stdin piped into a shell
  (`cat <<EOF | bash`), `find -exec H {} +`, `ssh`, `docker exec`, and unusual
  interpreter names are not visible to the hook; Task scope is not an operating-system
  sandbox.
- A scaffold that is not installed beside a workspace with real session headers and
  has no workspace variable gets no binding and keeps the original refusal.
- `python3 -c` text that names the helper path is refused even when it only reads.
