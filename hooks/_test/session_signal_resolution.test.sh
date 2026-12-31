#!/usr/bin/env bash
set -uo pipefail

# #1051: isolate from the invoking runtime's session/task metadata.
unset CRAFT_SESSION_ID CRAFT_AGENT_SESSION_ID CLAUDE_SESSION_ID SESSION_ID
unset CRAFT_SESSION_DIR CLAUDE_SIGNAL_DIR CRAFT_SIGNAL_DIR CRAFT_AGENT_SIGNAL_DIR CRAFT_AGENT_SESSION_DIR CLAUDE_SESSION_DIR CCP_HOOK_INPUT_JSON CCP_TASK_ID

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
source "$ROOT/hooks/_test/run_scenarios.sh"
RESOLVER="$ROOT/hooks/lib/resolve-think-gate.py"
STANDING="$ROOT/hooks/resolver/standing-order-guard.sh"

TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$TMP/sessions/session-a" "$TMP/repo" "$TMP/foreign-repo" "$TMP/hooks"
cp -R "$ROOT/hooks/lib" "$TMP/hooks/lib"
mkdir -p "$TMP/hooks/resolver" "$TMP/hooks/bash"
cp "$STANDING" "$TMP/hooks/resolver/standing-order-guard.sh"
cp "$ROOT/hooks/resolver/investigate-gate-guard.sh" "$TMP/hooks/resolver/investigate-gate-guard.sh"
cp "$ROOT/hooks/resolver/pipeline-state-guard.sh" "$TMP/hooks/resolver/pipeline-state-guard.sh"
cp "$ROOT/hooks/bash/task-mutation-guard.sh" "$TMP/hooks/bash/task-mutation-guard.sh"
TMP_STANDING="$TMP/hooks/resolver/standing-order-guard.sh"
TMP_INVESTIGATE="$TMP/hooks/resolver/investigate-gate-guard.sh"
TMP_PIPELINE="$TMP/hooks/resolver/pipeline-state-guard.sh"
TMP_MUTATION="$TMP/hooks/bash/task-mutation-guard.sh"

git -C "$TMP/repo" init -q -b main
git -C "$TMP/repo" config user.email "t@example.test"
git -C "$TMP/repo" config user.name "test"
printf 'seed\n' > "$TMP/repo/file.txt"
git -C "$TMP/repo" add file.txt
git -C "$TMP/repo" commit -q --no-verify -m seed

cat >"$TMP/think-gate.json" <<'JSON'
{"ticket":"#root","repo_root":"/tmp/not-this-repo","status":"implementing"}
JSON
cat >"$TMP/sessions/session-a/think-gate.json" <<JSON
{"ticket":"#session","repo_root":"$TMP/repo","status":"implementing"}
JSON

resolved=$(CRAFT_AGENT_SESSION_ID=session-a python3 "$RESOLVER" --workspace "$TMP" --repo-root "$TMP/repo" 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["ticket"])')
if [[ "$resolved" == "#session" ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] session think-gate beats workspace root (exit 0)\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("session think-gate beats workspace root")
  printf '  [FAIL] session think-gate beats workspace root (got %s)\n' "$resolved"
fi

resolved_from_hook_json=$(CCP_HOOK_INPUT_JSON='{"sessionId":"session-a"}' python3 "$RESOLVER" --workspace "$TMP" --repo-root "$TMP/repo" 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["data"]["ticket"])')
if [[ "$resolved_from_hook_json" == "#session" ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] hook JSON session id beats workspace root (exit 0)\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("hook JSON session id beats workspace root")
  printf '  [FAIL] hook JSON session id beats workspace root (got %s)\n' "$resolved_from_hook_json"
fi

cat >"$TMP/standing-order.json" <<'JSON'
{"active":true,"deadline":"2099-01-01T00:00:00Z","directive":"ROOT DIRECTIVE","work_queue":["root"]}
JSON
cat >"$TMP/sessions/session-a/standing-order.json" <<'JSON'
{"active":true,"deadline":"2099-01-01T00:00:00Z","directive":"SESSION DIRECTIVE","work_queue":[]}
JSON

out=$(CLAUDE_SIGNAL_DIR="$TMP/sessions/session-a" bash "$STANDING" 2>&1)
if echo "$out" | grep -q "SESSION DIRECTIVE" && ! echo "$out" | grep -q "ROOT DIRECTIVE"; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] session standing-order beats workspace root (exit 0)\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("session standing-order beats workspace root")
  printf '  [FAIL] session standing-order beats workspace root\n'
  printf '         output: %s\n' "${out:0:300}"
fi

if [[ "$out" == *"parent acceptance criteria"* && "$out" == *"delegate and verify pickup"* ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] empty queue retains parent acceptance and pickup instructions\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("empty queue retains parent acceptance and pickup instructions")
  printf '  [FAIL] empty queue retains parent acceptance and pickup instructions\n'
fi

out=$(printf '%s' '{"sessionId":"session-a"}' | env -u CLAUDE_SIGNAL_DIR -u CRAFT_AGENT_SIGNAL_DIR -u CRAFT_AGENT_SESSION_DIR -u CLAUDE_SESSION_DIR -u CRAFT_AGENT_SESSION_ID -u CLAUDE_SESSION_ID -u SESSION_ID bash "$TMP_STANDING" 2>&1)
if echo "$out" | grep -q "SESSION DIRECTIVE" && ! echo "$out" | grep -q "ROOT DIRECTIVE"; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] standing-order hook JSON session id beats workspace root (exit 0)\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("standing-order hook JSON session id beats workspace root")
  printf '  [FAIL] standing-order hook JSON session id beats workspace root\n'
  printf '         output: %s\n' "${out:0:300}"
fi

# Cross-session --all contamination: a brand-new session with NO gate of
# its own must not inherit a foreign session's stale, non-terminal
# workspace-root think-gate. Reproduces a bug where a foreign session's
# think-gate-<slug>.json got picked up by --all for every other session
# in a shared workspace and blocked their Bash calls on an unrelated
# ticket's missing artifacts.
cat >"$TMP/think-gate-foreign.json" <<'JSON'
{"ticket":"#foreign","repo_root":"/tmp/foreign-repo","status":"implementing","session":"session-foreign"}
JSON

resolved_all_new_session=$(CRAFT_AGENT_SESSION_ID=session-brand-new python3 "$RESOLVER" --workspace "$TMP" --all 2>/dev/null | python3 -c '
import json, sys
gates = json.load(sys.stdin)
tickets = [g["data"].get("ticket") for g in gates]
print(",".join(tickets) if tickets else "NONE")
')
if [[ "$resolved_all_new_session" != *"#foreign"* ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] new session --all does not inherit foreign session think-gate\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("new session --all does not inherit foreign session think-gate")
  printf '  [FAIL] new session --all does not inherit foreign session think-gate (got: %s)\n' "$resolved_all_new_session"
fi

# The owning session's own --all resolution must still see its gate.
resolved_all_owning_session=$(CRAFT_AGENT_SESSION_ID=session-foreign python3 "$RESOLVER" --workspace "$TMP" --all 2>/dev/null | python3 -c '
import json, sys
gates = json.load(sys.stdin)
tickets = [g["data"].get("ticket") for g in gates]
print(",".join(tickets) if tickets else "NONE")
')
if [[ "$resolved_all_owning_session" != *"#foreign"* ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] owning session --all ignores workspace-root think-gate\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("owning session --all ignores workspace-root think-gate")
  printf '  [FAIL] owning session --all ignores workspace-root think-gate (got: %s)\n' "$resolved_all_owning_session"
fi

# Task-scoped prompt gates: a workspace-root singleton for a different repo must
# not make the current repo look like it has an active design/investigation
# pipeline. This is the prompt-gate version of the cross-session contamination
# bug: warnings are allowed for the owning task only, not as workspace-global
# state for every session.
cat >"$TMP/think-gate.json" <<JSON
{"ticket":"#foreign-root","repo_root":"$TMP/foreign-repo","status":"implementing"}
JSON
payload_current_repo=$(printf '{"cwd":"%s","tool_input":{"command":"user prompt"}}' "$TMP/repo")

out=$(printf '%s' "$payload_current_repo" | CRAFT_AGENT_SESSION_ID=session-brand-new bash "$TMP_INVESTIGATE" 2>&1)
if [[ -z "$out" ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] investigate gate ignores foreign workspace-root think-gate\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("investigate gate ignores foreign workspace-root think-gate")
  printf '  [FAIL] investigate gate used foreign workspace-root think-gate\n'
  printf '         output: %s\n' "${out:0:300}"
fi

out=$(printf '%s' "$payload_current_repo" | CRAFT_AGENT_SESSION_ID=session-brand-new bash "$TMP_PIPELINE" 2>&1)
if [[ -z "$out" ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] pipeline gate ignores foreign workspace-root think-gate\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("pipeline gate ignores foreign workspace-root think-gate")
  printf '  [FAIL] pipeline gate used foreign workspace-root think-gate\n'
  printf '         output: %s\n' "${out:0:300}"
fi

# Current-task gates still fire: once the workspace singleton belongs to the
# current repo, investigate-gate should surface the missing investigation for
# that task.
mkdir -p "$TMP/sessions/session-brand-new/tasks/current"
cat >"$TMP/sessions/session-brand-new/tasks/current/think-gate.json" <<JSON
{"ticket":"#current","repo_root":"$TMP/repo","status":"implementing"}
JSON
out=$(printf '%s' "$payload_current_repo" | CRAFT_AGENT_SESSION_ID=session-brand-new bash "$TMP_INVESTIGATE" 2>&1)
if [[ -z "$out" ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] legacy investigation callback adds no current-task preparation requirement\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("legacy investigation callback adds no current-task preparation requirement")
  printf '  [FAIL] legacy investigation callback emitted a preparation requirement\n'
  printf '         output: %s\n' "${out:0:300}"
fi

rm -f "$TMP/sessions/session-brand-new/tasks/current/think-gate.json"
mutation_payload=$(printf '{"cwd":"%s","tool_input":{"command":"git commit -m x"}}' "$TMP/repo")
cat >"$TMP/think-gate.json" <<JSON
{"ticket":"#foreign-root","repo_root":"$TMP/foreign-repo","status":"implementing"}
JSON
out=$(printf '%s' "$mutation_payload" | CRAFT_AGENT_WORKSPACE="$TMP" CRAFT_AGENT_SESSION_ID=session-brand-new bash "$TMP_MUTATION" 2>&1)
code=$?
if [[ "$code" -eq 0 && -z "$out" ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] task mutation guard ignores foreign workspace-root gate for ordinary local work\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("task mutation guard ignores foreign workspace-root gate for ordinary local work")
  printf '  [FAIL] task mutation guard stopped ordinary local work (exit %s)\n' "$code"
  printf '         output: %s\n' "${out:0:400}"
fi

# Same repo but foreign session is the sharper task-scoping case. A local
# .think-gate.json from another session must not be revived after resolver
# rejection. With no current Task binding, ordinary local work continues.
rm -f "$TMP/think-gate.json"
cat >"$TMP/repo/.think-gate.json" <<JSON
{"ticket":"#same-repo-foreign-session","repo_root":"$TMP/repo","session":"session-other","status":"implementing"}
JSON
out=$(printf '%s' "$payload_current_repo" | CRAFT_AGENT_SESSION_ID=session-brand-new bash "$TMP_INVESTIGATE" 2>&1)
if [[ -z "$out" ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] investigate gate ignores same-repo foreign-session local gate\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("investigate gate ignores same-repo foreign-session local gate")
  printf '  [FAIL] investigate gate used same-repo foreign-session local gate\n'
  printf '         output: %s\n' "${out:0:300}"
fi

out=$(printf '%s' "$payload_current_repo" | CRAFT_AGENT_SESSION_ID=session-brand-new CLAUDE_THINK_GATE="$TMP/repo/.think-gate.json" bash "$TMP_PIPELINE" 2>&1)
if [[ -z "$out" ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] pipeline gate validates env override against current session\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("pipeline gate validates env override against current session")
  printf '  [FAIL] pipeline gate trusted foreign env override\n'
  printf '         output: %s\n' "${out:0:300}"
fi

out=$(printf '%s' "$mutation_payload" | CRAFT_AGENT_WORKSPACE="$TMP" CRAFT_AGENT_SESSION_ID=session-brand-new bash "$TMP_MUTATION" 2>&1)
code=$?
if [[ "$code" -eq 0 && -z "$out" ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] task mutation guard ignores foreign-session gate for ordinary local work\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("task mutation guard ignores foreign-session gate for ordinary local work")
  printf '  [FAIL] task mutation guard stopped ordinary local work (exit %s)\n' "$code"
  printf '         output: %s\n' "${out:0:400}"
fi

cat >"$TMP/sessions/session-brand-new/tasks/current/think-gate.json" <<JSON
{"ticket":"#same-repo-current-session","repo_root":"$TMP/repo","session":"session-brand-new","status":"implementing"}
JSON
out=$(printf '%s' "$payload_current_repo" | CRAFT_AGENT_SESSION_ID=session-brand-new bash "$TMP_INVESTIGATE" 2>&1)
if [[ -z "$out" ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] legacy investigation callback leaves same-repo task admission to the mutation guard\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("legacy investigation callback leaves same-repo task admission to the mutation guard")
  printf '  [FAIL] legacy investigation callback emitted output for an owned task\n'
  printf '         output: %s\n' "${out:0:300}"
fi

# Terminal-status gates are not active Task bindings. They neither block nor
# authorize ordinary local work; independent action-specific guards still run.
cat >"$TMP/sessions/session-brand-new/tasks/current/think-gate.json" <<JSON
{"ticket":"#closed-no-artifacts","repo_root":"$TMP/repo","session":"session-brand-new","status":"complete"}
JSON
read_payload=$(printf '{"cwd":"%s","tool_input":{"command":"rg closed-no-artifacts ."}}' "$TMP/repo")
out=$(printf '%s' "$read_payload" | CRAFT_AGENT_WORKSPACE="$TMP" CRAFT_AGENT_SESSION_ID=session-brand-new bash "$TMP_MUTATION" 2>&1)
code=$?
if [[ "$code" -eq 0 && -z "$out" ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] terminal gate without artifacts allows non-mutating exploration\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("terminal gate without artifacts allows non-mutating exploration")
  printf '  [FAIL] terminal gate without artifacts blocked exploration (exit %s)\n' "$code"
  printf '         output: %s\n' "${out:0:400}"
fi

out=$(printf '%s' "$mutation_payload" | CRAFT_AGENT_WORKSPACE="$TMP" CRAFT_AGENT_SESSION_ID=session-brand-new bash "$TMP_MUTATION" 2>&1)
code=$?
# Terminal records are excluded from ownership and are never a shared-root
# gate. The ordinary local action proceeds through its other configured guards.
if [[ "$code" -eq 0 && -z "$out" ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] terminal gate without artifacts does not block ordinary local work\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("terminal gate without artifacts does not block ordinary local work")
  printf '  [FAIL] terminal gate without artifacts blocked local work (exit %s)\n' "$code"
  printf '         output: %s\n' "${out:0:400}"
fi

# #873 P2 (defect D3): session-unknown fail-safe on the workspace singleton.
# When the session id cannot be resolved, a GENERIC singleton (no repo_root, or
# a non-matching repo_root) must NOT bind -- that was the cross-project bleed.
# A singleton carrying an explicit matching repo_root still binds.
P2TMP=$(mktemp -d)
mkdir -p "$P2TMP/repo"
git -C "$P2TMP/repo" init -q -b main
git -C "$P2TMP/repo" config user.email t@e.test; git -C "$P2TMP/repo" config user.name t
printf 'x\n' > "$P2TMP/repo/f"; git -C "$P2TMP/repo" add f; git -C "$P2TMP/repo" commit -q --no-verify -m s

# Generic singleton: no repo_root. Session unknown -> must NOT bind.
cat >"$P2TMP/think-gate.json" <<'JSON'
{"ticket":"#generic","status":"implementing"}
JSON
no_sid_generic=$(env -u CRAFT_SESSION_ID -u CRAFT_AGENT_SESSION_ID -u CLAUDE_SESSION_ID -u SESSION_ID -u CCP_HOOK_INPUT_JSON \
  python3 "$RESOLVER" --workspace "$P2TMP" --repo-root "$P2TMP/repo" 2>/dev/null)
if [[ "$no_sid_generic" == "null" || -z "$no_sid_generic" ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] unknown session does not bind a no-repo generic singleton (D3)\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("unknown session binds generic singleton (D3 regression)")
  printf '  [FAIL] unknown session bound a generic singleton: %s\n' "${no_sid_generic:0:200}"
fi

# Singleton WITH a matching repo_root: must still bind even when session unknown.
cat >"$P2TMP/think-gate.json" <<JSON
{"ticket":"#matched","status":"implementing","repo_root":"$P2TMP/repo"}
JSON
no_sid_matched=$(env -u CRAFT_SESSION_ID -u CRAFT_AGENT_SESSION_ID -u CLAUDE_SESSION_ID -u SESSION_ID -u CCP_HOOK_INPUT_JSON \
  python3 "$RESOLVER" --workspace "$P2TMP" --repo-root "$P2TMP/repo" 2>/dev/null | python3 -c 'import json,sys
d=sys.stdin.read().strip()
print(json.loads(d)["data"]["ticket"] if d and d!="null" else "NONE")' 2>/dev/null)
if [[ "$no_sid_matched" == "#matched" ]]; then
  _HARNESS_PASS=$((_HARNESS_PASS + 1))
  printf '  [PASS] unknown session still binds a repo-matched singleton (D3)\n'
else
  _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
  _HARNESS_FAILED_NAMES+=("unknown session fails to bind repo-matched singleton")
  printf '  [FAIL] repo-matched singleton not bound under unknown session (got %s)\n' "$no_sid_matched"
fi
rm -rf "$P2TMP"

report
