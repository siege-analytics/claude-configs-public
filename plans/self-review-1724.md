## Assumptions

Goal source: claude-configs-public#1724. Craft session creation takes a model
and a provider connection as separate values. The existing cross-review spawn
example uses `llmConnection`; Craft's connection reference describes slugs,
and the session keeps its connection after its first message. The guard can
validate presence and whitespace, but does not have a reliable workspace
configuration lookup to confirm that a slug is configured. Runtime-context
therefore requires checking the new session before handing it work.

## Test plan

`bash hooks/_test/spawn_guard.test.sh`: 17 scenarios passed, including omitted,
blank, padded, and valid provider connection values.
`python3 hooks/_test/spawn_worktree_isolation.py`: 15 tests passed.
`bash -n hooks/agent-comms/spawn-guard.sh` and `git diff --cached --check`
passed. `python3 bin/build.py --layout both --dist
/tmp/claude-configs-1724-dist` validated and built both consumer layouts.
The package build reports 155 existing D/F skill-quality warnings; they are
outside this change.

## Findings

No blocker found. The guard now rejects missing, blank and surrounding-
whitespace connection values. It cannot establish whether an otherwise clean
slug exists in the selected Craft workspace; callers must verify the created
session's provider before transferring work.

## Independent review

An independent review of the updated staged diff found no blocker. It checked
the spawn contract against the existing `llmConnection` example and Craft
connection documentation, and verified the new padded-slug regression case.
Its remaining configuration-lookup limitation is recorded above.
