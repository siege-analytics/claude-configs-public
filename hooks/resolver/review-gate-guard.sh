#!/bin/bash
# UserPromptSubmit hook — review-gate enforcement.
#
# Reads the selected session/task review-gate.json (legacy session read supported) and checks whether the
# branch has new commits since the last review. If so, emits a
# re-review directive.
#
# Signal file schema:
#   {
#     "ticket": "owner/repo#NNN",
#     "branch": "feat/my-feature",
#     "reviewed_commit": "abc1234def5678...",
#     "skill": "hostile-review",
#     "provider": "openai",
#     "verdict": "request-changes",
#     "findings_location": "URL or file path",
#     "created": "2026-06-25T00:00:00Z",
#     "lastChecked": "2026-06-25T00:00:00Z"
#   }
#
# Behavior:
#   No signal file           → silent (no output)
#   verdict = approve        → "Review approved. Gate clear."
#   Branch matches + no new  → "Review current. Proceed."
#   Branch matches + new     → note that the review is behind; it never blocks
#   Branch does not match    → advisory note
#
# Works in both Craft Agent and pure Claude Code:
#   - All runtimes: <session>/tasks/<task-slug>/review-gate.json
#
# Ref: claude-configs-public#468

set -euo pipefail

HOOK_INPUT_JSON=$(cat 2>/dev/null || true)

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
_METADATA_INPUT="$HOOK_INPUT_JSON"
[[ -n "$_METADATA_INPUT" ]] || _METADATA_INPUT='{}'
if ! _HOOK_METADATA=$(printf '%s' "$_METADATA_INPUT" | python3 "$SCRIPT_DIR/../lib/hook_payload.py"); then
    echo "Hook input metadata unavailable; prompt diagnostics remain advisory." >&2
    exit 0
fi
export CCP_HOOK_INPUT_JSON="$_HOOK_METADATA"
WORKSPACE_ROOT="${CRAFT_AGENT_WORKSPACE:-$(cd "$SCRIPT_DIR/../.." && pwd)}"
RESOLVE_TG="$SCRIPT_DIR/../lib/resolve-think-gate.py"

# Current task only; no raw workspace or repo-local fallback.
REPO_ROOT=$(printf '%s' "$HOOK_INPUT_JSON" | python3 "$SCRIPT_DIR/../lib/extract-json.py" cwd 2>/dev/null || pwd)
SIGNAL_FILE=$(python3 "$RESOLVE_TG" --workspace "$WORKSPACE_ROOT" --repo-root "${REPO_ROOT:-$PWD}" --gate-name review-gate | python3 -c "import json,sys; r=json.load(sys.stdin); print(r['path'] if r else '')" 2>/dev/null || true)

if [ -z "$SIGNAL_FILE" ] || [ ! -f "$SIGNAL_FILE" ]; then
    exit 0
fi

RESULT=$(python3 -c "
import json, sys, subprocess

try:
    data = json.load(open('$SIGNAL_FILE'))
except Exception as e:
    print(f'WARN: review-gate signal file is malformed: {e}')
    sys.exit(0)

verdict = data.get('verdict', '')
branch = data.get('branch', '')
reviewed_commit = data.get('reviewed_commit', '')
ticket = data.get('ticket', 'unknown')
skill = data.get('skill', 'unknown')
provider = data.get('provider', 'unknown')
findings = data.get('findings_location', '')

if verdict == 'approve':
    print(f'Review for {ticket} approved ({provider}/{skill}). Gate clear.')
    sys.exit(0)

if not branch or not reviewed_commit:
    print(f'review-gate.json for {ticket} missing branch or reviewed_commit.')
    sys.exit(0)

# Get current branch
try:
    current = subprocess.check_output(
        ['git', 'rev-parse', '--abbrev-ref', 'HEAD'],
        text=True, timeout=5
    ).strip()
except Exception:
    current = ''

if current != branch:
    print(f'Review gate is for branch \"{branch}\" but current branch is \"{current}\".')
    print(f'Gate does not apply to this branch.')
    sys.exit(0)

# Check if HEAD has moved since the review
try:
    head = subprocess.check_output(
        ['git', 'rev-parse', 'HEAD'],
        text=True, timeout=5
    ).strip()
except Exception:
    print('Could not determine HEAD. Skipping review-gate check.')
    sys.exit(0)

if head.startswith(reviewed_commit) or reviewed_commit.startswith(head):
    print(f'Review for {ticket} is current (no new commits since review). Proceed.')
    sys.exit(0)

# HEAD differs from reviewed commit — new code since review
try:
    new_count = subprocess.check_output(
        ['git', 'rev-list', '--count', reviewed_commit + '..HEAD'],
        text=True, timeout=5
    ).strip()
except Exception:
    new_count = '?'

print(f'Review is behind: {new_count} new commit(s) on \"{branch}\" since last review.')
print(f'  Reviewed commit: {reviewed_commit[:12]}')
print(f'  Current HEAD:    {head[:12]}')
print(f'  Original review: {provider}/{skill} (verdict: {verdict})')
if findings:
    print(f'  Prior findings:  {findings}')
print()
print(f'Ask for a review of the current code and carry on; it does not hold a push, merge or deployment:')
print(f'  - Use cross-review with skill=\"{skill}\" on the changed files')
print(f'  - Or use the cross-review MCP source directly')
print(f'  - Update review-gate.json with the new reviewed_commit after re-review')
" 2>&1)

if [ -n "$RESULT" ]; then
    cat <<EOF
<review-gate>
$RESULT
</review-gate>
EOF
fi

exit 0
