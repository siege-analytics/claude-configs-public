#!/usr/bin/env bash
set -uo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
T="$(mktemp -d)"; trap 'rm -rf "$T"' EXIT
cp -R "$ROOT/hooks" "$T/hooks"
mkdir -p "$T/.claude"
chmod +x "$T/hooks/lib/ssh-hosts"
CLI="$T/hooks/lib/ssh-hosts"
POLICY="$T/.claude/ssh-host-allowlist.json"
PASS=0; FAIL=0
check() {
    local name="$1" expected="$2"; shift 2
    local output rc
    output="$("$CLI" "$@" 2>&1)"; rc=$?
    if [[ "$rc" == "$expected" ]]; then PASS=$((PASS+1)); printf '[PASS] %s\n' "$name"
    else FAIL=$((FAIL+1)); printf '[FAIL] %s (exit %s): %s\n' "$name" "$rc" "$output"; fi
}
check 'initial list preserves the shipped cyberpower entry' 0 list
check 'add creates an exact host entry' 0 add build-box.example
grep -q 'build-box.example' "$POLICY" && { PASS=$((PASS+1)); echo '[PASS] add persisted the host'; } || { FAIL=$((FAIL+1)); echo '[FAIL] add persisted the host'; }
check 'add is idempotent' 0 add BUILD-BOX.example
check 'remove deletes only the exact host' 0 remove build-box.example
grep -q 'build-box.example' "$POLICY" && { FAIL=$((FAIL+1)); echo '[FAIL] remove deleted the host'; } || { PASS=$((PASS+1)); echo '[PASS] remove deleted the host'; }
check 'replace installs the complete exact list' 0 replace node-a.example node-b.example
grep -q 'cyberpower' "$POLICY" && { FAIL=$((FAIL+1)); echo '[FAIL] replace retained a superseded host'; } || { PASS=$((PASS+1)); echo '[PASS] replace replaced the old list'; }
check 'replace with no hosts clears the list' 0 replace
grep -q '"hosts":\[\]' "$POLICY" && { PASS=$((PASS+1)); echo '[PASS] clear wrote an empty list'; } || { FAIL=$((FAIL+1)); echo '[FAIL] clear wrote an empty list'; }
"$CLI" replace base.example >/dev/null
"$CLI" add parallel-a.example >/dev/null & p1=$!
"$CLI" add parallel-b.example >/dev/null & p2=$!
wait "$p1"; rc1=$?
wait "$p2"; rc2=$?
if [[ "$rc1" == 0 && "$rc2" == 0 ]] && grep -q 'parallel-a.example' "$POLICY" && grep -q 'parallel-b.example' "$POLICY"; then
    PASS=$((PASS+1)); echo '[PASS] concurrent adds preserve both authorized hosts'
else
    FAIL=$((FAIL+1)); echo '[FAIL] concurrent adds preserve both authorized hosts'
fi
rm -rf "$T/hooks"
cp -R "$ROOT/hooks" "$T/hooks"
chmod +x "$T/hooks/lib/ssh-hosts"
CLI="$T/hooks/lib/ssh-hosts"
if "$CLI" list | grep -q 'parallel-a.example' && "$CLI" list | grep -q 'parallel-b.example'; then
    PASS=$((PASS+1)); echo '[PASS] workspace host list survives managed hook replacement'
else
    FAIL=$((FAIL+1)); echo '[FAIL] workspace host list survives managed hook replacement'
fi
check 'wildcard host rejected' 2 add '*.example'
check 'path argument rejected' 2 add ../outside
check 'URI argument rejected' 2 add ssh://example.org
rm -f "$POLICY"; ln -s "$T/outside" "$POLICY"
check 'symlink policy cannot be replaced' 2 add safe.example
echo "Summary: $PASS passed, $FAIL failed"
(( FAIL == 0 ))
