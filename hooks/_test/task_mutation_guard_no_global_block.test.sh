#!/usr/bin/env bash
set -uo pipefail

# A task-local guard must never become a workspace-wide stop when task context
# or the guard helper itself is unavailable. Specific action and host guards
# remain installed and are exercised by their own suites.
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
mkdir -p "$T/ws/sessions/s1" "$T/repo" "$T/home"
git -C "$T/repo" init -q
payload() { python3 -c 'import json,sys; print(json.dumps({"tool_name":"Bash","hook_event_name":"PreToolUse","session_id":"s1","tool_input":{"command":sys.argv[1]},"cwd":sys.argv[2]}))' "$1" "$T/repo"; }
run_guard() {
    local tree="${2:-$ROOT/hooks}"
    local task_id="${3:-}"
    printf '%s' "$1" | env -i PATH="$PATH" HOME="$T/home" \
        CRAFT_AGENT_WORKSPACE="$T/ws" CRAFT_SESSION_DIR="$T/ws/sessions/s1" \
        CCP_TASK_ID="$task_id" \
        bash "$tree/bash/task-mutation-guard.sh" >/dev/null 2>"$T/err"
}
expect_pass() {
    local name="$1"; shift
    if run_guard "$@"; then printf '  [PASS] %s\n' "$name"
    else printf '  [FAIL] %s (exit %s; %s)\n' "$name" "$?" "$(head -c 180 "$T/err")"; exit 1; fi
}

echo "--- no universal mutation gate ---"
expect_pass "ordinary local mutation with no task gate" "$(payload 'touch new-file')"
expect_pass "ordinary local redirect with no task gate" "$(payload 'echo value > output.txt')"

echo "--- missing task-check machinery does not block unrelated work ---"
cp -R "$ROOT/hooks" "$T/no-resolver"
rm "$T/no-resolver/lib/resolve-think-gate.py"
expect_pass "missing resolver continues to independent guards" "$(payload 'touch after-resolver-loss')" "$T/no-resolver"
if run_guard "$(payload 'touch selected-task-edit')" "$T/no-resolver" "example/project#42"; then
    echo "[FAIL] an explicitly selected Task must not bypass its broken resolver" >&2
    exit 1
fi
grep -q "Task 'example/project#42' is explicitly selected" "$T/err" || {
    echo "[FAIL] selected-task resolver failure did not name the task-local block" >&2
    cat "$T/err" >&2
    exit 1
}
echo "  [PASS] a broken resolver blocks only the explicitly selected Task"

echo "Results: no workspace-wide task-mutation stop"
