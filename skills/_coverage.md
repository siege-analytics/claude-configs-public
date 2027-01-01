---
description: Coverage matrix. Maps each known failure mode (from the originating siege_utilities arcs and subsequent retrospectives) to the rule that covers it, the enforcement mechanism, the tooling status, and (for non-mechanical rows) the prevention-path that names what mechanization would require. Format is TOML; one entry per failure mode; rule_id uses the `<file-stem>:<n>` scheme. Read when auditing which rules are mechanical vs honor-system, or when surfacing tooling gaps for follow-up.
---

# Coverage matrix

This file is the audit artifact that answers "are the rules sufficient?" with grep-able truth instead of estimation. Each entry maps one failure mode to the rule(s) that cover it and the mechanical status of enforcement. The judgment column is not a permanent home: every entry that is not `mechanical` carries a `prevention_path` field naming what would mechanize it (or why mechanization is genuinely out of scope), so the matrix doubles as a worklist.

For the human-readable per-act files, see `RULES.md`. The matrix below is the machine-readable companion.

## Format

Each entry is a TOML table under `[[failure_mode]]` with these fields:

- `name` -- short identifier for the failure mode
- `description` -- one-sentence summary of the failure
- `rule_id` -- list of one or more `<file-stem>:<n>` identifiers covering this failure
- `enforcement` -- one of `scanner | hook | code-review | operator-honor` (the strongest enforcement that applies)
- `tooling_status` -- one of `mechanical | judgment | gap`. `mechanical` = automated check fires. `judgment` = rule exists; enforcement is human or agent reviewer. `gap` = no rule exists yet to prevent the failure mode (distinct from `judgment`; the matrix preserves the distinction so a row's status answers "is this prevented at all" separately from "is the prevention mechanized").
- `prevention_path` -- required when `tooling_status` is `judgment` or `gap`; either `needs: <description of the tooling that would mechanize this>` or `judgment-only: <reason mechanization is out of scope>`. Omitted when `tooling_status = "mechanical"`.
- `originating_arc` -- inline table with `session-id` (required), `pr-number` (omitted when no single landing PR), `incident-name` (omitted when no named incident). The session-id always carries the row; pr-number and incident-name are queryable when present.

## Entries

```toml
[[failure_mode]]
name = "ai-typographic-unicode"
description = "AI-typographic Unicode characters in prose: em-dash U+2014, en-dash U+2013, arrows U+2192/U+2190/U+21D2/U+21D0, curly quotes U+2018/U+2019/U+201C/U+201D, ellipsis U+2026, middle dot U+00B7, bullet U+2022, non-breaking space U+00A0. The em/en dash kernel is the historical originating finding; the broader char class was added in v2.2.0 from the dataframe_engine.py review."
rule_id = ["writing-prose:1"]
enforcement = "scanner"
tooling_status = "mechanical"
originating_arc = { session-id = "260502-vital-channel", incident-name = "initial-siege-utilities-hostile-review" }

[[failure_mode]]
name = "structured-rationale-blocks"
description = "Why: / How to apply: blocks in code comments or commit messages."
rule_id = ["writing-prose:2"]
enforcement = "scanner"
tooling_status = "mechanical"
originating_arc = { session-id = "260502-vital-channel", incident-name = "initial-siege-utilities-hostile-review" }

[[failure_mode]]
name = "self-justifying-adverbs"
description = "Words like deliberately, intentionally, explicitly, fundamentally, essentially, crucially, notably arguing with the reader."
rule_id = ["writing-prose:3"]
enforcement = "scanner"
tooling_status = "mechanical"
originating_arc = { session-id = "260502-vital-channel", incident-name = "initial-siege-utilities-hostile-review" }

[[failure_mode]]
name = "bulleted-commit-bodies"
description = "Bulleted what-this-PR-does lists or ## Summary / ## Why headers in commit bodies."
rule_id = ["writing-prose:4"]
enforcement = "scanner"
tooling_status = "mechanical"
originating_arc = { session-id = "260502-vital-channel", incident-name = "initial-siege-utilities-hostile-review" }

[[failure_mode]]
name = "multi-paragraph-docstrings-on-internal-helpers"
description = "Sphinx-style multi-paragraph docstrings on functions that are not exported API."
rule_id = ["writing-code:1"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: project-namespace + __all__ detection to identify public vs internal API; without it the rule cannot mechanically distinguish 'helper' from 'public function'"
originating_arc = { session-id = "260502-vital-channel", incident-name = "initial-siege-utilities-hostile-review" }

[[failure_mode]]
name = "history-references-in-code-comments"
description = "PR #N, Sprint X, vN.N.N hardening, TICKET-N references in code comments."
rule_id = ["writing-code:2"]
enforcement = "scanner"
tooling_status = "mechanical"
originating_arc = { session-id = "260502-vital-channel", incident-name = "initial-siege-utilities-hostile-review" }

[[failure_mode]]
name = "speculative-abstractions"
description = "Helpers, fixtures, base classes introduced with no second caller."
rule_id = ["writing-code:3"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "judgment-only: 'second caller exists' is not mechanically determinable without runtime context or whole-codebase call-graph analysis"
originating_arc = { session-id = "260502-vital-channel", incident-name = "initial-siege-utilities-hostile-review" }

[[failure_mode]]
name = "asserting-nonexistent-symbol"
description = "Code, test, or doc names a method/class/attribute that does not exist (e.g., create_presentation_from_data when the method is create_analytics_presentation)."
rule_id = ["writing-code:4"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: project-namespace detection plus symbol-existence grep at PR-open"
originating_arc = { session-id = "260502-vital-channel", incident-name = "create-presentation-from-data-typo" }

[[failure_mode]]
name = "hypothetical-code-no-installed-dep"
description = "Code shipped depending on a library that was not verified installed in the workspace; agent infers availability from imports failing in the default Python rather than checking the actual interpreter."
rule_id = ["writing-code:5"]
enforcement = "hook"
tooling_status = "mechanical"
originating_arc = { session-id = "260502-vital-channel", incident-name = "szsh-pyspark-failure" }

[[failure_mode]]
name = "doc-asserts-aspirational-behaviour"
description = "INVARIANTS.md or similar doc asserts current behaviour reflecting aspiration; code edits drift the doc out of sync silently because the agent edits code without re-reading the doc."
rule_id = ["writing-code:6"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: cross-file grep at PR-open: for each touched public symbol, list doc files referencing it, compare against PR changeset"
originating_arc = { session-id = "260502-vital-channel", incident-name = "invariants-identifier-validation-failure" }

[[failure_mode]]
name = "silent-exception-swallowing"
description = "except Exception: pass or except Exception: log.error; return None without typed failure documented in docstring. AST scanner detects four banned shapes (Pass / Return None|False / Continue / log+terminator) with carve-outs for # noqa, ImportError+flag-pattern, and Optional[T]+docstring."
rule_id = ["writing-code:7"]
enforcement = "scanner"
tooling_status = "mechanical"
originating_arc = { session-id = "260502-vital-channel", incident-name = "v1.6.0-retrospective" }

[[failure_mode]]
name = "tests-that-pass-on-broken-production"
description = "Tests that pass even when the implementation is reverted, for example because an assertion is never reached or cannot tell a wrong result apart; tests that re-implement the production algorithm in the test body."
rule_id = ["writing-tests:1"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: mutation testing, because whether a test notices a wrong result requires running the code"
originating_arc = { session-id = "260502-vital-channel", incident-name = "extended-siege-utilities-arc" }

[[failure_mode]]
name = "tests-that-cannot-fail"
description = "Changed Python tests with no assertion, an assertion that is always true, or a patch over the only function the test calls. AST scanner, run on push and in this repository's CI; untouched tests are not reported."
rule_id = ["writing-tests:1"]
enforcement = "scanner"
tooling_status = "mechanical"
originating_arc = { session-id = "claude-configs-public#1939", incident-name = "siege-utilities-mutation-audit" }

[[failure_mode]]
name = "cargo-culted-test-shapes-across-modules"
description = "Test file pasted across five similar connectors with same retry/error/timeout tests regardless of what each connector actually does."
rule_id = ["writing-tests:2"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "judgment-only: mechanical cross-file similarity detection is heuristic-laden and would generate too many false positives to be useful"
originating_arc = { session-id = "260502-vital-channel", incident-name = "vista-social-snowflake-cargo-cult" }

[[failure_mode]]
name = "skip-messages-without-remediation"
description = "pytest.skip('X not installed') with no instructions for how to unskip."
rule_id = ["writing-tests:3"]
enforcement = "scanner"
tooling_status = "mechanical"
originating_arc = { session-id = "260502-vital-channel", incident-name = "extended-siege-utilities-arc" }

[[failure_mode]]
name = "shape-correct-mock-without-real-exceptions"
description = "MagicMock() that stands in for an external library but does not use the library's real exception classes."
rule_id = ["writing-tests:4"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: import-graph analysis to detect Mock() / MagicMock() instantiations whose target is a third-party library, then verify the test file imports the library's exception module"
originating_arc = { session-id = "260502-vital-channel", incident-name = "facebook-sdk-abstractobject-failure" }

[[failure_mode]]
name = "mock-without-spec"
description = "MagicMock() without spec=<RealClass>, allowing calls to non-existent methods to silently succeed."
rule_id = ["writing-tests:4"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: AST detector for Mock() / MagicMock() calls without spec/spec_set/autospec, with fixture and patch carve-outs to avoid false positives"
originating_arc = { session-id = "260502-vital-channel", incident-name = "v1.7.0-retrospective" }

[[failure_mode]]
name = "fixture-without-real-response"
description = "Mock fixture is a hand-rolled dict instead of a real captured response from the library; production shapes diverge silently."
rule_id = ["writing-tests:4"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: fixture-shape validator that compares against committed JSON capture; requires per-project fixture-format config"
originating_arc = { session-id = "260502-vital-channel", incident-name = "facebook-sdk-plain-dict-fixture" }

[[failure_mode]]
name = "fix-declared-complete-before-scope-grep"
description = "Single-site fix declared done without grepping for the same pattern elsewhere; Paragraph-escape three-round failure."
rule_id = ["writing-claims:1"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "judgment-only: detecting 'a fix is being declared complete' from natural-language text is not reliably mechanizable; the rule's value is in operator/reviewer enforcement"
originating_arc = { session-id = "260502-vital-channel", incident-name = "paragraph-escape-three-rounds" }

[[failure_mode]]
name = "countable-claim-unverified"
description = "PR body claims 'all four engines call X' when only two do; commit body claims 'no remaining occurrences' without the grep that would falsify it."
rule_id = ["writing-claims:2"]
enforcement = "scanner"
tooling_status = "mechanical"
originating_arc = { session-id = "260502-vital-channel", incident-name = "all-four-engines-false-claim" }

[[failure_mode]]
name = "completeness-claim-unverified"
description = "'Loop closed', 'ready to ship', 'addressed all', 'no remaining' without the falsifying check; same family as countable claims but no integer is named."
rule_id = ["writing-claims:3"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: message-body detector for non-countable completeness phrases plus a same-turn evidence trailer; current scanner only emits writing-claims:2 for countable-claim patterns"
originating_arc = { session-id = "260502-vital-channel", incident-name = "v1.7.0-retrospective" }

[[failure_mode]]
name = "breaking-change-shipped-as-minor"
description = "A change rejects previously-accepted input or removes a public name; ships in a minor release with no BREAKING entry in CHANGELOG."
rule_id = ["writing-releases:1"]
enforcement = "operator-honor"
tooling_status = "gap"
prevention_path = "needs: public-surface differ that handles __all__, leading-underscore convention, and re-exports through __init__ (tracked at upstream issue #51)"
originating_arc = { session-id = "260502-vital-channel", incident-name = "groupby-agg-breaking-shipped-as-minor" }

[[failure_mode]]
name = "skip-count-silent-trend"
description = "PR adds new pytest.skip sites; CI stays green; test surface shrinks invisibly because no one is counting."
rule_id = ["writing-releases:2"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: baseline-vs-diff skip-count detector that reports added skip/xfail sites and requires release-note or test-plan evidence"
originating_arc = { session-id = "260502-vital-channel", incident-name = "v1.7.0-retrospective" }

[[failure_mode]]
name = "untested-exception-handler"
description = "An except block in production code with no test that forces the exception to fire; behaviour on failure is unverified until the first production firing reveals divergence."
rule_id = ["writing-tests:5"]
enforcement = "scanner"
tooling_status = "mechanical"
originating_arc = { session-id = "260502-vital-channel", pr-number = 55, incident-name = "gazetteer-census-fallback-schema-divergence" }

[[failure_mode]]
name = "unguarded-optional-import-callsite"
description = "Module declares X_AVAILABLE = False fallback for an optional import but a callsite uses X.foo(...) without first checking X_AVAILABLE; first call in a missing-dep environment raises NameError instead of the intended clear RuntimeError naming the package and install command."
rule_id = ["writing-code:8"]
enforcement = "scanner"
tooling_status = "mechanical"
originating_arc = { session-id = "260502-vital-channel", pr-number = 55, incident-name = "shapely-available-unguarded-callsites" }

[[failure_mode]]
name = "silently-dropped-parameter"
description = "Method or function signature accepts a parameter; the implementation neither uses it, raises NotImplementedError, documents it as a no-op, nor forwards it via **kwargs. Caller's override has no effect; the API lies about its surface."
rule_id = ["writing-code:9"]
enforcement = "scanner"
tooling_status = "mechanical"
originating_arc = { session-id = "260502-vital-channel", incident-name = "siege-utilities-dataframe-engine-hostile-review-2026-05-13" }

[[failure_mode]]
name = "capability-registry-impl-mismatch"
description = "Module exposes a central 'supported X' registry (frozenset, dict, class attr) consumed by a validator; an implementation gated by the validator does not support every registry item; caller passes validation, then dies inside the impl with a confusing AttributeError or similar."
rule_id = ["writing-code:10"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "judgment-only: cross-implementation tracing (validator -> registry -> consumers) requires symbolic execution or extensive AST graph-building, infeasible at scanner tier"
originating_arc = { session-id = "260502-vital-channel", incident-name = "siege-utilities-dataframe-engine-hostile-review-2026-05-13" }

[[failure_mode]]
name = "deprecation-without-removal-target"
description = "DeprecationWarning or PendingDeprecationWarning message string lacks a version-or-date anchor and a removal-commitment keyword in the same string; 'in a future release' / 'next minor' / 'eventually' shipped without grep-able commitment."
rule_id = ["writing-releases:3"]
enforcement = "scanner"
tooling_status = "mechanical"
originating_arc = { session-id = "260502-vital-channel", incident-name = "siege-utilities-dataframe-engine-hostile-review-2026-05-13" }

[[failure_mode]]
name = "no-silent-process"
description = "Side-effecting function/method/script/scheduled-process completes without producing an inspectable signal; auditor cannot confirm the action happened from output alone. Mutate-and-return-None is the canonical shape (e.g. PowerPoint _add_*_slide methods mutate the prs argument and return None)."
rule_id = ["writing-code:11"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: AST-walk for side-effect detection (Call to known-side-effecting builtins like open/os.write/subprocess.run, plus method calls on known-mutable types), cross-reference with return type and log calls in body. Tractable for v2.3.x scanner enhancement."
originating_arc = { session-id = "260502-vital-channel", incident-name = "operator-directive-no-silent-processes-2026-05-13", pr-number = 478 }

[[failure_mode]]
name = "duplicate-imports-at-module-scope"
description = "Module has duplicate `import X` statements or `from X import Y` repeated; or aliased import where the alias is never used. Slop from branch-merging that linters often miss."
rule_id = ["writing-code:12"]
enforcement = "scanner"
tooling_status = "mechanical"
originating_arc = { session-id = "260502-vital-channel", incident-name = "siege-utilities-spatial-data-pass-2-duplicate-imports-2026-05-13" }

[[failure_mode]]
name = "inconsistent-failure-mode-contract"
description = "A function declares two failure-indication mechanisms (return None for one failure shape, raise for another), OR sibling methods within a class follow different failure contracts (one raises, one returns None) without naming differentiation. Caller has to handle two failure paths or the API surface lies about its uniformity. Empirical note (v2.4.0): rename-over-converge option in writing-code:13's body has zero-of-five firing rate across v2.3.0 + v2.3.1 fix exercises; real-world inconsistent contracts converge cleanly. Option retained for completeness; recurrence threshold set at 5+ exercises before reconsidering removal."
rule_id = ["writing-code:13"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: control-flow analysis (Optional return + raise on different paths in same function); also cross-method analysis for sibling-method consistency; tractable for v2.3.x scanner enhancement"
originating_arc = { session-id = "260502-vital-channel", incident-name = "siege-utilities-spatial-data-pass-2-and-powerpoint-pass-4-failure-contract-2026-05-13" }

[[failure_mode]]
name = "deprecation-marker-without-runtime-warning"
description = "Function/class/module marked deprecated in tooling (RST .. deprecated:: directive in docstring, @deprecated decorator, Sphinx versionchanged note) but body lacks corresponding runtime warnings.warn(..., DeprecationWarning) call. Sphinx-rendered docs say deprecated; runtime says nothing; consumers in non-Sphinx contexts (notebook, script, REPL) see no signal."
rule_id = ["writing-releases:4"]
enforcement = "scanner"
tooling_status = "mechanical"
originating_arc = { session-id = "260502-vital-channel", incident-name = "siege-utilities-spatial-data-pass-2-rst-deprecated-markers-2026-05-13" }

[[failure_mode]]
name = "exception-as-dispatch-content-distinguishable"
description = "Function uses try/except as the dispatcher between alternative successful operations (parse-as-WKB-or-WKT, fetch-from-cache-or-source) when the input could be inspected to dispatch deterministically. Catch-all swallow returns a different valid result via alternative path; corrupt input falls through to the wrong branch and produces confusing downstream errors or silent wrong-data."
rule_id = ["writing-code:14"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: AST scanner for catch-all except whose body returns a different result without raise/re-raise (TC5 alternative-return-shape from sibling's writing-code:7 scanner test-case set). Tractable for v2.4.x scanner enhancement."
originating_arc = { session-id = "260502-vital-channel", incident-name = "rg6-content-distinguishable-triangulation-2026-05-13" }

[[failure_mode]]
name = "unbounded-blocking-io"
description = "Blocking I/O call (subprocess.run, requests.get, urllib.urlopen, socket.create_connection, sqlite3.connect, etc.) is made without a timeout kwarg. Any unbounded blocking call is a DoS primitive against the caller's process; downstream try/except wrappers do not rescue from a hang because the call never returns. Composes with writing-code:7: writing-code:15 is the upstream of writing-code:7 in the call chain (without timeout, there is nothing to swallow because the call never returns)."
rule_id = ["writing-code:15"]
enforcement = "scanner"
tooling_status = "mechanical"
originating_arc = { session-id = "260502-vital-channel", incident-name = "siege-utilities-pass-11-jdk-hang-fce3210", pr-number = 492 }

[[failure_mode]]
name = "release-not-verified-in-consumer-environment"
description = "Release stamped final based on source-side checks (build passes, tags fanned out, scanners clean) without verifying the artifact loads correctly in its consumption environment. Recurrence-2 root pattern across LESSON 323a0f5 family: source-side quality is not consumer-side verification. Composes with writing-releases:1 (which covers communication of changes) and writing-claims:1 (which gets a release-shaped blind spot without this rule). Verification ordering: AFTER tag push, BEFORE release announcement."
rule_id = ["writing-releases:5"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: per-consumer-shape verification scripts (e.g., scripts/verify_published_artifact.sh per repo) invoked at tag-push time by CI. Tractable but consumer-shape-specific (library vs skills vs schema vs CLI vs Docker each need different verification entry points); project-by-project rather than universal scanner. Tracked for v2.7.x."
originating_arc = { session-id = "260502-pure-vista", incident-name = "operator-stated-verify-it-2026-05-14" }

[[failure_mode]]
name = "acceptance-criterion-without-falsifying-observable-or-tool"
description = "Ticket AC written as prose without a paired Falsifiable-by clause and a named test tool from the touched layer's PROJECT.md testing.layers[].assertion_tools. Reviewer must infer how to check the AC; reviewer infers wrong; close-time evidence is ad-hoc or absent. Composes with testing-frameworks:1 (layer schema source) and ticket-decomposition (per-layer tool selection); composes with writing-claims:2 at close-time (paired Falsifiable-by + tool IS the same-turn evidence contract, deferred to close)."
rule_id = ["writing-tests:7"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: ticket-body scanner that greps for AC\\d+ lines and requires a matching Falsifiable-by + Tool pair within N lines, cross-referenced against the repo's PROJECT.md assertion_tools for the touched layer. Depends on stub-generation hook (epic #655 child #661) landing first so the scanner has a canonical rendered shape to check against."
originating_arc = { session-id = "260525-long-swan", incident-name = "epic-655-falsifiable-ac-2026-08-30" }
[[failure_mode]]
name = "decision-dump-without-checklist-gate"
description = "Hub asks the operator to decide on a vague bundle of topics instead of presenting the full decision checklist with the first question and collecting answers one per turn, per the ask-questions skill, before ordinary answer-based dispatch to spokes. Explicit stops or action revocations apply immediately; independent authorized work continues."
rule_id = ["session-coordination:5"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: coordinator-message scanner that detects bundled decision requests, verifies numbered checklist structure, and flags decision-dependent spoke tasking before all checklist items have recorded answers."
originating_arc = { session-id = "260905-clever-quasar", incident-name = "hub-decision-checklist-gate" }

[[failure_mode]]
name = "foreground-send-agent-message-control-surface-hijack"
description = "Hub lets foreground spoke coordination or send_agent_message churn monopolize the main session after an operator instruction, depriving the operator of a responsive control surface."
rule_id = ["session-coordination:6"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: runtime/session supervisor that measures uninterrupted foreground coordination duration or send_agent_message burst size without operator checkpoints, then requires bounded batches, sub-managers, or background delegation."
originating_arc = { session-id = "260905-clever-quasar", incident-name = "hub-control-surface-hijack" }

[[failure_mode]]
name = "default-or-rate-blind-spoke-source-selection"
description = "Hub spawns or reassigns spokes using inherited/default AI source choices without considering rate limits, provider health, model strengths/weaknesses, independence needs, tool/source access, and operator cross-system preferences."
rule_id = ["session-coordination:7"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: spawn_session wrapper or coordinator-message scanner that requires model/source/reasoning/tool-choice rationale and flags source concentration during visible rate-limit or queue pressure."
originating_arc = { session-id = "260905-clever-quasar", incident-name = "hub-spoke-source-selection" }

[[failure_mode]]
name = "stale-worker-reviewer-not-archived"
description = "Hub keeps completed workers, reviewers, or observers active after their bounded purpose is complete and their durable knowledge has been copied to the ticket, plan, PR, or successor handoff."
rule_id = ["session-coordination:8"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: session supervisor that identifies child sessions with completed status or final artifacts, verifies no open PR/blocker/CI ownership remains, and requires done/archive-candidate labeling or an explicit keep-alive reason."
originating_arc = { session-id = "260905-clever-quasar", incident-name = "hub-worker-retirement" }


[[failure_mode]]
name = "collaborator-role-contract-missing"
description = "Coordinator starts or resumes a collaborator without a durable role contract naming role, target, permission boundary, allowed/forbidden actions, output location, evidence, and terminal signal. The collaborator infers authority or blocks on ambiguity."
rule_id = ["tandem-agent:1"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: spawn_session/send_agent_message wrapper that requires role, target, permissions, output, evidence, and terminal-condition fields before dispatching collaborator work."
originating_arc = { session-id = "260905-clever-quasar", incident-name = "tandem-agent-role-contract" }

[[failure_mode]]
name = "reviewer-implements-without-authorization"
description = "Reviewer turns findings into source edits, commits, pushes, reverts, implementation PRs, or spawned implementation work without a fresh explicit implementation authorization after findings are reviewed."
rule_id = ["tandem-agent:2", "tandem-agent:3", "standing-approval:4"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: role-aware mutation gate that reads the session role contract and blocks write/push/merge tools when the current role is review-only or comment-only."
originating_arc = { session-id = "260905-clever-quasar", incident-name = "siege-utilities-reviewer-unauthorized-push" }

[[failure_mode]]
name = "coordinator-set-and-forget-collaborator"
description = "Coordinator delegates work to another session and proceeds or reports completion without checking collaborator state/result after material handoff, wait, pause, or resume point."
rule_id = ["tandem-agent:4", "session-coordination:9", "work-item-ownership:2"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: session supervisor that records spawned collaborators and requires get_session_info/list-session or inbound-message evidence before completion or next operator decision."
originating_arc = { session-id = "260905-clever-quasar", incident-name = "operator-corrected-set-and-forget-collaborator" }

[[failure_mode]]
name = "review-findings-not-durable-before-implementation"
description = "Reviewer findings remain only in private session context or transient chat, so implementer/operator cannot inspect merge blockers, follow-ups, function chains, and proving fixtures before code changes begin."
rule_id = ["tandem-agent:5"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: review-gate scanner that requires a PR/issue/plan URL with blocker/follow-up headings before implementation authorization can be recorded."
originating_arc = { session-id = "260905-clever-quasar", incident-name = "durable-review-handoff" }

[[failure_mode]]
name = "stale-review-after-implementation"
description = "Implementation changes land after review, but coordinator treats the old review as still closing the gate without re-review against the new commit range."
rule_id = ["tandem-agent:6"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "needs: review-gate signal comparing reviewed_commit to current PR head and blocking merge/status-done until re-review or explicit accept-risk is recorded."
originating_arc = { session-id = "260905-clever-quasar", incident-name = "stale-review-gate" }

[[failure_mode]]
name = "strategic-goal-lost-to-tactical-passivity"
description = "Agent treats the latest instruction as the whole job, pauses for praise or more direction, or lets a hub become a relay or approval queue while safe outcome-linked work remains."
rule_id = ["strategic-agency:1", "strategic-agency:2", "strategic-agency:3"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "The hub-concurrency-gate prevents unscoped fan-out by requiring a resolvable task and applying the existing spoke cap per task, but it cannot decide mission fit, useful progress, or whether results were integrated. Those remain review judgments grounded in acceptance evidence."
originating_arc = { session-id = "260905-clever-quasar", incident-name = "strategic-agency-doctrine" }

[[failure_mode]]
name = "guidance-seeking-treated-as-failure"
description = "Agent overcorrects toward autonomy and treats asking for advice as weakness, then guesses through a strategic fork, authorization boundary, destructive risk, user-facing change, or material tradeoff."
rule_id = ["strategic-agency:4", "session-coordination:5", "session-coordination:6"]
enforcement = "code-review"
tooling_status = "judgment"
prevention_path = "judgment-only: good guidance-seeking depends on the substance of the tradeoff and cannot be reduced to question frequency without harming operator control."
originating_arc = { session-id = "260905-clever-quasar", incident-name = "strategic-agency-doctrine" }

```

## Tooling-status summary

- `mechanical` rows: 17 (writing-prose:1, :2, :3, :4; writing-code:2, :5, :7, :9, :12, :15; writing-tests:1 cannot-fail; writing-tests:3; writing-tests:4 mock-without-spec; writing-claims:2, :3; writing-releases:2, :3, :4).
- `judgment` rows: 29 (writing-code:1, :3, :4, :6, :8, :10, :11, :13, :14; writing-tests:1, :2, :4 shape-correct-mock-without-real-exceptions, :4 mock-without-spec, :4 fixture-without-real-response, :5, :7; writing-claims:1, :3; writing-releases:2, :5; session-coordination:5, :6, :7, :8, :9; tandem-agent:1, :2, :3, :4, :5, :6; standing-approval:4; work-item-ownership:2; strategic-agency:1, :2, :3, :4; counted by failure-mode row, so dual-coverage rows list each covering rule but count once).
- `gap` rows: 1 (writing-releases:1, pending public-surface differ at upstream issue #51).

The `gap` and `judgment` categories stay distinct: `gap` means no rule exists to prevent the failure mode and only operator honor catches it; `judgment` means a rule exists with defined enforcement (code review, scanner, hook) but the enforcement is judgment-bound rather than mechanical. The distinction lets the matrix answer "is this prevented at all?" separately from "is the prevention mechanized?".

The mechanical/judgment ratio is the matrix's audit signal. Each `judgment` row that gains a `prevention_path` of the form `needs: <X>` is a candidate ratchet target; each `judgment-only: <reason>` row is acknowledged as out of scope and stays put. The single `gap` row is the operator's worklist for adding a rule (or shipping the differ tool that converts it to `mechanical`).

## Querying the matrix

Because `originating_arc` is structured, the matrix is queryable. Examples of useful greps:

- All rows from a session: `grep 'session-id = "260502-vital-channel"' _coverage.md`
- All rows from a specific incident: `grep 'incident-name = "facebook-sdk-abstractobject-failure"' _coverage.md`
- All gap rows: `grep 'tooling_status = "gap"' _coverage.md`
- All judgment-only rows (acknowledged out of scope): `grep 'judgment-only:' _coverage.md`
- All needs-tooling rows (ratchet candidates): `grep '"needs:' _coverage.md`

## Attribution

Defers to `[rule:output]`. No AI / agent attribution in this file or its updates.
