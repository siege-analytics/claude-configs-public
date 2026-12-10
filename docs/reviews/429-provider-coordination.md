## Assumptions

Goal source: the operator asked to repair the local and remote CraftAgents workspaces, reduce token waste, and use runtime failures to improve the configs.

Observed local CA evidence: 175 rate-limit errors appeared across 13 sessions in about an hour, including 88 in the Siege Utilities Hub. The hub's composer disabled Send, and its model menu offered only Claude models. The local workspace has nine scheduled automation entries and none are enabled. These failures establish shared request pressure; they do not measure token usage or prove the account's quota window.

The existing `stalled-session-recovery` skill already directs agents to stop replaying a shared 429 and continue independent work. The always-on `session-coordination:7` rule mentioned live provider capacity but did not state the same response explicitly, leaving dispatch behavior less clear during a provider throttle. The change adds that instruction at the coordination point. It does not claim CraftAgents can automatically switch a live session's provider; it permits use only of an already configured and authenticated provider.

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

The provider throttle remains a CraftAgents/provider runtime condition; the rule prevents agents from amplifying it with retries or duplicate sessions but cannot restore provider capacity or re-enable CA's disabled Send control. Protected GitHub Actions validation is still pending; the current run has no jobs assigned. After its catalogs were regenerated, all local freshness checks pass.
