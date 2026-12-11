#!/usr/bin/env python3
"""Catch known contradictions between the Siege Utilities overlay and scaffold."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RULES = (ROOT / "projects/siege-utilities/_rules.md").read_text()
NOTEBOOK = (ROOT / "projects/siege-utilities/skills/notebook-impact/SKILL.md").read_text()
ERROR_TESTS = (ROOT / "projects/siege-utilities/skills/error-path-tests/SKILL.md").read_text()
HOSTILE = (ROOT / "projects/siege-utilities/skills/hostile-review/SKILL.md").read_text()
SHARED_HOSTILE = (ROOT / "skills/hostile-review/SKILL.md").read_text()
HOSTILE_REFERENCE = (ROOT / "projects/siege-utilities/skills/hostile-review/reference.md").read_text()
GENERAL_TESTS = (ROOT / "skills/_writing-tests-rules.md").read_text()


def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"project_policy_coherence_test: FAIL: {message}")


# Project rules specialize shared policy; any weakening needs a declared override.
require("otherwise the general rule governs" in RULES, "project precedence must defer to shared rules")
require("*(none yet)*" in RULES, "override table must be explicit")
require("writing-tests:5" in RULES and "new or changed `except` handlers" in RULES,
        "SU-4b must align its exception-handler scope with the shared rule")
require("Every `raise` statement" not in RULES, "SU-4b must not add a per-raise-site test gate")
require("syntactic `except` or `raise` site" in RULES,
        "SU-4b must reject syntax-site counting as coverage evidence")

# Triggers in project rules must match the actual skills and avoid default full audits.
require("public function contract changes" in RULES, "notebook audit trigger must be contract-scoped")
require("every fix or feature PR" not in RULES, "notebook audit cannot be universal")
require("every PR to this repository" not in RULES, "hostile review cannot be a universal ritual")
require("risk policy" in RULES, "review depth must follow shared risk policy")
require("Do not turn an ordinary change review into a fresh audit of the whole library" in HOSTILE,
        "hostile review scope must stay proportional")
require("junior that the Lead didn't prevent" not in HOSTILE,
        "review language must focus on findings and repair")
require("Do not implement from hostile-review findings until the parent/operator has" not in SHARED_HOSTILE,
        "shared hostile-review skill must not replace standing task authority with a fresh-approval gate")
require("standing authority" in SHARED_HOSTILE and "keep independent work" in SHARED_HOSTILE,
        "shared hostile-review skill must preserve in-scope repair and forward motion")

# No keyword/count heuristic may masquerade as test behavior coverage.
require("When a library function's contract changes" in NOTEBOOK,
        "notebook skill must use the same trigger as SU-4a")
require("public contract of a library function" in NOTEBOOK,
        "notebook skill trigger must be limited to public contract changes")
require("Run this skill on every PR that changes:" not in NOTEBOOK,
        "notebook skill must not restore an unqualified universal trigger")
require("keyword patterns in test names" in ERROR_TESTS,
        "error-path skill must explicitly reject test-name heuristics")
require("scripts/check_error_path_coverage.py" not in ERROR_TESTS,
        "error-path skill must not reference a nonexistent CI coverage check")
require("Do not compare exception-site totals with test" in HOSTILE_REFERENCE,
        "hostile-review reference must not use site-count heuristics")
require("every `except` block in production code" in GENERAL_TESTS.lower(),
        "shared exception-handler policy unexpectedly disappeared")

print("project_policy_coherence_test: PASS")
