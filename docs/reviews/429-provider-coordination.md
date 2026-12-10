## Assumptions

Goal source: the operator asked to repair the local and remote CraftAgents workspaces, reduce token waste, and use runtime failures to improve the configs.

Observed local CA evidence: 175 rate-limit errors appeared across 13 sessions in about an hour, including 88 in the Siege Utilities Hub. The hub's composer disabled Send, and its model menu offered only Claude models. The local workspace has nine scheduled automation entries and none are enabled. These failures establish shared request pressure; they do not measure token usage or prove the account's quota window.

Follow-up diagnostic evidence: the local CraftAgents app currently owns 34 Claude SDK child processes. They were sleeping at inspection time, and one had an established outbound TLS connection; this is process/session accumulation, not a token-use measurement. The local and canonical ElectInfo automation files each show zero enabled entries. The Claude Usage app timed out, and no per-session provider usage records were available, so the reported quota increase cannot yet be attributed to a session or automation. The configs must not present process counts, 429 counts, or transcript bytes as token burn.

The existing `stalled-session-recovery` skill already directs agents to stop replaying a shared 429 and continue independent work. The always-on `session-coordination:7` rule now states that response at the coordination point. A second gap was status and health work consuming provider-backed turns: the coordination rule now directs metadata-only checks to host metadata/scripts and prohibits waking or creating a session solely to report, inspect, inventory, or supervise. It requires distinct unfinished output before adding a session. This is an instruction-level prevention; it does not claim CraftAgents can enforce provider budgets or automatically switch a live session's provider.

## Test plan

- `uv run --with PyYAML==6.0.3 -- python3 bin/build.py --check` — passed; 199 skill and rule headers validated.
- `python3 bin/sync-skill-references.py --check` — passed; no references needed conversion.
- `bash hooks/_test/coordination_alias.test.sh` — passed.
- `uv run --with PyYAML==6.0.3 -- python3 bin/validate-local.py --mode refresh` — passed; all generated catalogs and freshness checks are current.
- `uv run --with PyYAML==6.0.3 -- python3 bin/validate-local.py --mode full` — run twice. Each attempt passed the composition, package-selection, selected-registration, resident-delivery, ontology, generated-source-authority, kernel-budget, review-risk, and progressive-loading functional tests before stopping at a stale generated catalog. The stale generated-source-authority and progressive-loading metrics were regenerated. The full mode was not rerun after the final catalog refresh.
- The main-promotion topology check rejected the original 429-rule commit because its already-published commit message lacks a `#ticket` reference. Rewriting shared `develop` history would be disruptive; promotion requires the pre-authorized repository-admin override after local validation. This is a metadata-policy rejection, not a source/test failure.
- `git diff --check` — passed.
- Static content check confirmed the 429 stop rule and the single-probe recovery instruction are present.

## Findings

The provider throttle remains a CraftAgents/provider runtime condition; the rules prevent retries, duplicate sessions, and provider-backed status overhead, but cannot restore provider capacity or re-enable CA's disabled Send control. This change has not yet demonstrated lower usage. Runtime acceptance requires a bounded real task with before/after provider usage records, plus verifying no status-only session launches. The latest local full validation is in progress. PR #1621's currently pushed head passed protected CI; this follow-up edit is not yet on that head and must receive its own CI run before merge or deployment.
