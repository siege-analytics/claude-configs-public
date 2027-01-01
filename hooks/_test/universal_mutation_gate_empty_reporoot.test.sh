#!/usr/bin/env bash
# siege#926: on an empty REPO_ROOT (workspace-root, non-git CWD) a KNOWN
# session must resolve its OWN session-dir gate (and its own artifacts), and
# must NEVER inherit the shared workspace-root singleton or another session's
# gate. Ordinary writes without a selected Task proceed; no global block applies.
set -euo pipefail

# #1051: isolate from the invoking runtime's session/task metadata.
unset CRAFT_SESSION_ID CRAFT_AGENT_SESSION_ID CLAUDE_SESSION_ID SESSION_ID
unset CRAFT_SESSION_DIR CLAUDE_SIGNAL_DIR CRAFT_SIGNAL_DIR CRAFT_AGENT_SIGNAL_DIR CRAFT_AGENT_SESSION_DIR CLAUDE_SESSION_DIR CCP_HOOK_INPUT_JSON CCP_TASK_ID

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
HOOK="$ROOT/hooks/bash/task-mutation-guard.sh"
RESOLVER="$ROOT/hooks/lib/resolve-think-gate.py"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

SID="261001-empty-reporoot"
OTHER_SID="261001-other-session"
TICKET="TEST-926-empty-reporoot-fixture"     # unique: never appears in real plans/
WS="$TMP/workspace"                           # NOT a git repo -> empty REPO_ROOT
mkdir -p "$WS/sessions/$SID" "$WS/sessions/$OTHER_SID" "$WS/sessions/$SID/plans"

fail() { echo "FAIL: $1" >&2; exit 1; }

# Scrub the live session's env so the resolver does not pick up THIS session's
# real CRAFT_SESSION_DIR/ID (which would shadow the fixtures). Each case sets
# CRAFT_SESSION_ID explicitly (or leaves it unset for the "unknown" case).
SCRUB=(env -u CRAFT_SESSION_DIR -u CRAFT_SESSION_ID -u CLAUDE_SESSION_ID -u SESSION_ID
       -u CLAUDE_SIGNAL_DIR -u CRAFT_SIGNAL_DIR -u CRAFT_AGENT_SIGNAL_DIR
       -u CRAFT_AGENT_SESSION_DIR -u CLAUDE_SESSION_DIR)

# The scenario is only valid if the workspace-root CWD is not a git repo.
if git -C "$WS" rev-parse --show-toplevel >/dev/null 2>&1; then
  fail "test precondition: \$WS must not be inside a git repo (empty REPO_ROOT)"
fi

payload() { printf '{"tool_input":{"command":"%s"},"cwd":"%s"}\n' "$1" "$WS"; }

write_json() {
  python3 - "$1" "$2" <<'PY'
import json, sys
open(sys.argv[1], 'w').write(json.dumps(json.loads(sys.argv[2]), indent=2) + '\n')
PY
}

write_premortem() {
  cat > "$WS/sessions/$SID/plans/pre-mortem-926test.md" <<EOF2
---
ticket_refs:
  - $TICKET: fixture
---
# Pre-mortem $TICKET

### Tiger 1
Severity: LOW
Mitigation: fixture.
EOF2
}

session_think_gate() {
  write_json "$WS/sessions/$SID/think-gate.json" \
    "{\"ticket\": \"$TICKET\", \"task\": \"$TICKET\", \"sessionId\": \"$SID\", \"session\": \"$SID\", \"status\": \"implementing\", \"scope_paths\": [\"$WS\"]}"
}
session_artifacts() {
  write_json "$WS/sessions/$SID/investigate-gate.json" \
    "{\"ticket\": \"$TICKET\", \"task\": \"$TICKET\", \"sessionId\": \"$SID\", \"findings\": [{\"id\": \"F1\"}]}"
  write_json "$WS/sessions/$SID/junior-senior-gate.json" \
    "{\"ticket\": \"$TICKET\", \"task\": \"$TICKET\", \"sessionId\": \"$SID\", \"junior_found\": true, \"senior_found\": true}"
  write_json "$WS/sessions/$SID/artifacts-posted-gate.json" \
    "{\"ticket\": \"$TICKET\", \"task\": \"$TICKET\", \"sessionId\": \"$SID\", \"investigate_posted\": true, \"premortem_posted\": true}"
  write_premortem
}
resolver() { "${SCRUB[@]}" CRAFT_SESSION_ID="$1" python3 "$RESOLVER" "${@:2}"; }
resolver_nosession() { "${SCRUB[@]}" python3 "$RESOLVER" "$@"; }
run_gate() { "${SCRUB[@]}" CRAFT_SESSION_ID="$1" CRAFT_AGENT_WORKSPACE="$WS" bash "$HOOK" <<<"$(payload "$2")"; }
run_gate_task() { "${SCRUB[@]}" CCP_TASK_ID="$1" CRAFT_SESSION_ID="$2" CRAFT_AGENT_WORKSPACE="$WS" bash "$HOOK" <<<"$(payload "$3")"; }
run_gate_nosession() { "${SCRUB[@]}" CRAFT_AGENT_WORKSPACE="$WS" bash "$HOOK" <<<"$(payload "$1")"; }

# --- resolver unit checks ------------------------------------------------
known="$(resolver "$SID" --workspace "$WS" --session-known)"
[[ "$known" == "1" ]] || fail "--session-known should be 1 with CRAFT_SESSION_ID"
unknown="$(resolver_nosession --workspace "$WS" --session-known)"
[[ "$unknown" == "0" ]] || fail "--session-known should be 0 with no session env ($unknown)"

session_think_gate
sg="$(resolver "$SID" --workspace "$WS" --session-gate --gate-name think-gate)"
grep -q "sessions/$SID/think-gate.json" <<<"$sg" || fail "--session-gate should resolve the session's own think-gate ($sg)"

# shared-root singleton for a DIFFERENT ticket must NOT be returned by --session-gate
write_json "$WS/think-gate.json" "{\"ticket\": \"STRANGER\", \"status\": \"implementing\", \"scope_paths\": [\"$WS\"]}"
rm -f "$WS/sessions/$SID/think-gate.json"
sg_none="$(resolver "$SID" --workspace "$WS" --session-gate --gate-name think-gate)"
[[ "$sg_none" == "null" ]] || fail "--session-gate must NOT fall back to the shared root ($sg_none)"
rm -f "$WS/think-gate.json"

# unknown session -> no session gate
session_think_gate
sg_unknown="$(resolver_nosession --workspace "$WS" --session-gate --gate-name think-gate)"
[[ "$sg_unknown" == "null" ]] || fail "--session-gate for an unknown session must be null ($sg_unknown)"

# --- Git mutations need an actual repository owner, not a workspace fallback.
# This fixture intentionally has NO Git repository. Preserve the empty-root
# filesystem compatibility case below without blessing an unresolvable Git root.
session_artifacts
if out="$(run_gate_task "$TICKET" "$SID" "git checkout -b feature/empty-reporoot-unresolved" 2>&1)"; then
  fail "a Git mutation with no resolvable repository owner must BLOCK"
fi
grep -qi 'cannot resolve repository toplevel' <<<"$out" \
  || fail "expected unresolved Git-owner diagnostic ($out)"

# --- KNOWN-GOOD: known session + own implementing gate + artifacts -> PASS
run_gate "$SID" "touch '$WS/empty-reporoot-good.txt'" \
  || fail "known session with its own implementing gate + artifacts must PASS on empty REPO_ROOT"

# --- #926 follow-up: non-git prompt CWD may target an owned real worktree.
WT="$TMP/worktree"
git init -q "$WT"
write_json "$WS/sessions/$SID/think-gate.json" \
  "{\"ticket\": \"$TICKET\", \"sessionId\": \"$SID\", \"status\": \"implementing\", \"repo_root\": \"$WT\", \"scope_paths\": [\"$WT\"]}"
run_gate "$SID" "git -C '$WT' checkout -b feature/empty-cwd-owned-worktree" \
  || fail "non-git CWD with an implementing worktree owner must allow git -C mutation"
session_think_gate

# Missing optional preparation artifacts do not block an owned implementing task.
rm -f "$WS/sessions/$SID/"{investigate-gate,junior-senior-gate,artifacts-posted-gate}.json "$WS/sessions/$SID/plans/pre-mortem-926test.md"
run_gate "$SID" "touch '$WS/empty-reporoot-noart.txt'" \
  || fail "known session with an owned implementing task needs no ceremonial companions"

# --- No Task is bound: do not inherit the shared-root singleton or block work.
rm -f "$WS/sessions/$SID/think-gate.json"
write_json "$WS/think-gate.json" "{\"ticket\": \"STRANGER\", \"status\": \"implementing\", \"scope_paths\": [\"$WS\"]}"
run_gate "$SID" "touch '$WS/empty-reporoot-bleed.txt'" \
  || fail "known session with no Task gate must proceed without inheriting the shared-root singleton"
rm -f "$WS/think-gate.json"

# --- KNOWN-BAD 3: another session's gate must not resolve for our session
write_json "$WS/sessions/$OTHER_SID/think-gate.json" \
  "{\"ticket\": \"OTHER\", \"sessionId\": \"$OTHER_SID\", \"session\": \"$OTHER_SID\", \"status\": \"implementing\", \"scope_paths\": [\"$WS\"]}"
run_gate "$SID" "touch '$WS/empty-reporoot-cross.txt'" \
  || fail "another session's Task gate must not block independent work"

# --- Unknown session + shared singleton: no workspace-wide block is applied.
write_json "$WS/think-gate.json" "{\"ticket\": \"STRANGER\", \"status\": \"implementing\", \"scope_paths\": [\"$WS\"]}"
run_gate_nosession "touch '$WS/empty-reporoot-unknown.txt'" \
  || fail "unknown session with no Task binding must proceed without consulting a shared singleton"
rm -f "$WS/think-gate.json"

# --- designing status still allows a non-mutation command (regression guard)
write_json "$WS/sessions/$SID/think-gate.json" \
  "{\"ticket\": \"$TICKET\", \"sessionId\": \"$SID\", \"session\": \"$SID\", \"status\": \"designing\"}"
run_gate "$SID" "ls -la" || fail "a non-mutation read must pass under designing even on empty REPO_ROOT"

echo "task_mutation_guard_empty_reporoot.test: PASS"
