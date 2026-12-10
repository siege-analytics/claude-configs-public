## Assumptions

Goal source: the operator asked to repair the local and remote CraftAgents workspaces, reduce token waste, and use runtime failures to improve the configs.

Observed local CA evidence: 175 rate-limit errors appeared across 13 sessions in about an hour, including 88 in the Siege Utilities Hub. The hub's composer disabled Send, and its model menu offered only Claude models. The local workspace has nine scheduled automation entries and none are enabled. These failures establish shared request pressure; they do not measure token usage or prove the account's quota window.

Follow-up diagnostic evidence: the local CraftAgents app owned 34 Claude SDK child processes at inspection; they were sleeping then, and one had an established outbound TLS connection. This is process/session accumulation, not token usage. The local and canonical ElectInfo automation files each showed zero enabled entries. The Claude Usage app timed out.

The existing `stalled-session-recovery` skill already directs agents to stop replaying a shared 429 and continue independent work. The always-on `session-coordination:7` rule now states that response at the coordination point. A second gap was status and health work consuming provider-backed turns: the coordination rule directs metadata-only checks to host metadata/scripts and prohibits waking or creating a session solely to report, inspect, inventory, or supervise. It requires distinct unfinished output before adding a session.

New local instrumentation evidence points to repeated in-session coordination and polling as another possible source of cost. Nineteen local sessions had messages within the prior 24 hours. In a roughly five-hour window, the Siege Utilities Hub session logged 10,512 transcript events, including 1,507 agent-message tool calls, 3,314 shell calls, and 140 shell `sleep` calls. Its agent messages averaged about 850 characters. A SU reviewer logged 481 `gh` calls; another review session logged 2,385 shell calls and 37 errors. These counts show substantial tool/context churn, not exact provider billing or proof that every call was wasteful.

The same 19 local sessions had a median age of 16.2 days and a maximum of 51 days. Eighteen exposed a context meter: median use was 54.4%, and six were at or above 70%. Their selected models were Opus 5.5 (8), Fable 5.2 (6), and Sonnet 5.5 (5); all 19 were using Claude models. Seven had nonzero input-token counters, while several of the highest-activity entries inspected showed zero input tokens. CA token and cost fields are therefore incomplete/inconsistent instrumentation here, not a reliable invoice or Claude quota measure. These findings make aged context, high model tier, and repeated coordination plausible combined contributors, without assigning an exact share to any one factor.

The Storeminder comparison rules out a simple “hubs cause burn” explanation: the live Storeminder UI showed 2,741 sessions, 165 in progress, and a newly created Opus 4.8 “Dheeraj Hub 4” with 12 child sessions. In the visible report work, that hub coordinated with a Vertex/Gemini 3.8 Flash execution session; the UI did not expose provider usage, so it cannot prove that Storeminder's per-session burn is lower. By contrast, all 19 recently active local sessions were on Claude models, including six Fable and eight Opus sessions. The next diagnostic comparison should capture provider-reported usage over the same bounded real task in each workspace, along with model, task output, tool-call counts, and session age. Current evidence makes old context, high-cost model routing, and repeated coordination polling plausible combined contributors, not established exclusive causes.

The coordination rule now also bounds manual polling: one start, event/bounded wait, at most two unchanged manual checks without a new signal, then advance independent work. It prohibits repeated sleep/status/message loops and requires each repeated tool call to support a distinct decision or implementation step. This is instruction-level prevention; it does not claim CraftAgents can enforce provider budgets or automatically switch a live session's provider.

## Test plan

- `uv run --with PyYAML==6.0.3 -- python3 bin/build.py --check` — passed; 199 skill and rule headers validated.
- `python3 bin/sync-skill-references.py --check` — passed; no references needed conversion.
- `bash hooks/_test/coordination_alias.test.sh` — passed.
- `uv run --with PyYAML==6.0.3 -- python3 bin/validate-local.py --mode refresh` — passed; all generated catalogs and freshness checks are current.
- `uv run --with PyYAML==6.0.3 -- python3 bin/validate-local.py --mode full` — prior attempts passed several functional suites but did not complete; one run was stopped during the long repo-wide hook corpus. Do not report full validation as passed.
- The main-promotion topology check rejected the original 429-rule commit because its already-published commit message lacks a `#ticket` reference. Rewriting shared `develop` history would be disruptive; promotion requires the pre-authorized repository-admin override after local validation. This is a metadata-policy rejection, not a source/test failure.
- `git diff --check` — passed.
- Static content check confirmed the 429 stop rule and the single-probe recovery instruction are present.

## Findings

The provider throttle remains a CraftAgents/provider runtime condition; the rules prevent retries, duplicate sessions, status-only sessions, and unbounded manual polling, but cannot restore provider capacity or re-enable CA's disabled Send control. This change has not yet demonstrated lower usage. Runtime acceptance requires a bounded real task with before/after provider usage records, plus verifying no status-only session launches or polling loops. PR #1621 delivered the first rule change to `develop`; this evidence-driven polling follow-up requires its own CI run and develop-to-main promotion before deployment.
