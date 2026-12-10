## Assumptions

Goal source: the operator asked to repair the local and remote CraftAgents workspaces, reduce token waste, and use runtime failures to improve the configs.

Observed local CA evidence: 175 rate-limit errors appeared across 13 sessions in about an hour, including 88 in the Siege Utilities Hub. The hub's composer disabled Send, and its model menu offered only Claude models. The local workspace has nine scheduled automation entries and none are enabled. These failures establish shared request pressure; they do not measure token usage or prove the account's quota window.

The existing `stalled-session-recovery` skill already directs agents to stop replaying a shared 429 and continue independent work. The always-on `session-coordination:7` rule mentioned live provider capacity but did not state the same response explicitly, leaving dispatch behavior less clear during a provider throttle. The change adds that instruction at the coordination point. It does not claim CraftAgents can automatically switch a live session's provider; it permits use only of an already configured and authenticated provider.

## Test plan

- `uv run --with PyYAML==6.0.3 -- python3 bin/build.py --check` — passed; 199 skill and rule headers validated.
- `python3 bin/sync-skill-references.py --check` — passed; no references needed conversion.
- `bash hooks/_test/coordination_alias.test.sh` — passed.
- `git diff --check` — passed.
- Static content check confirmed the 429 stop rule and the single-probe recovery instruction are present.

No full automated suite was run; this is a prose-only rule change.

## Findings

No unresolved defects found in the scoped change. The live 429 throttle remains a CraftAgents/provider runtime condition; the rule prevents agents from amplifying it with retries or duplicate sessions but cannot restore provider capacity or re-enable CA's disabled Send control.
