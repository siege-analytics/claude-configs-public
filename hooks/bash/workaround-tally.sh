#!/bin/bash
# PreToolUse hook — workaround tally.
#
# Detects repeated "fix-it" commands (rm -rf, git checkout --, git clean)
# and logs each to <workspace>/workaround-tally.json. When the same
# pattern appears 3+ times in a session, blocks with a directive to
# file a ticket instead of repeating the workaround.
#
# The tally file is also read by the UserPromptSubmit resolver hook
# (pre-action-guard.sh) for environments where PreToolUse doesn't fire.
#
# Trigger: PreToolUse on Bash commands
# Ref: claude-configs-public#312

set -uo pipefail
source "$(f="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/hook-path.sh"; [[ -f "$f" ]] && printf '%s' "$f" || printf /dev/null)"

INPUT=$(cat)
HOOK_DIR="$(cd "$(dirname "$0")" && pwd)"
EXTRACT="$HOOK_DIR/../lib/extract-json.py"
COMMAND=$(printf '%s' "$INPUT" | python3 "$EXTRACT" tool_input.command 2>/dev/null || true)

if [[ -z "$COMMAND" ]]; then
    exit 0
fi

# Never beside the hooks: an installed package is checked byte by byte (#1943).
WORKSPACE_ROOT="${CRAFT_AGENT_WORKSPACE:-${CCP_HOOK_STATE_DIR:-${CLAUDE_SESSION_DIR:-${HOME:-/dev/null}/.local/state/siege/hooks}}}"
(umask 077; mkdir -p "$WORKSPACE_ROOT") 2>/dev/null || true
TALLY_FILE="${WORKSPACE_ROOT}/workaround-tally.json"
THRESHOLD=3

python3 -c "
import json, sys, os, re, hashlib
from datetime import datetime

command = '''$COMMAND'''

WORKAROUND_PATTERNS = [
    (r'rm\s+(-rf?|--recursive)\s+', 'rm -rf'),
    (r'git\s+checkout\s+--\s+', 'git checkout --'),
    (r'git\s+clean\s+-[fd]', 'git clean'),
    (r'git\s+stash\s+(push|drop)', 'git stash'),
    (r'git\s+reset\s+--hard', 'git reset --hard'),
]

matched = None
for pattern, label in WORKAROUND_PATTERNS:
    if re.search(pattern, command):
        target = re.sub(r'\s+', ' ', command.strip())
        if len(target) > 120:
            target = target[:120]
        sig = hashlib.md5(target.encode()).hexdigest()[:8]
        matched = {'label': label, 'command': target, 'sig': sig}
        break

if not matched:
    sys.exit(0)

tally_file = '$TALLY_FILE'
threshold = $THRESHOLD

try:
    with open(tally_file) as f:
        tally = json.load(f)
except (FileNotFoundError, json.JSONDecodeError):
    tally = {'patterns': {}}

sig = matched['sig']
if sig not in tally['patterns']:
    tally['patterns'][sig] = {
        'label': matched['label'],
        'first_command': matched['command'],
        'count': 0,
        'timestamps': [],
    }

entry = tally['patterns'][sig]
entry['count'] += 1
entry['timestamps'].append(datetime.now().isoformat())
if len(entry['timestamps']) > 10:
    entry['timestamps'] = entry['timestamps'][-10:]

with open(tally_file, 'w') as f:
    json.dump(tally, f, indent=2)

if entry['count'] >= threshold:
    print(f\"\"\"BLOCKED: This workaround has been used {entry['count']} times this session.

Pattern: {entry['label']}
Command: {entry['first_command']}
First seen: {entry['timestamps'][0]}
Count: {entry['count']}

Repeated workarounds mask bugs. Instead of running this command again:
1. File a ticket for the root cause
2. Investigate why this keeps happening
3. Fix the underlying issue

To override: include [workaround-acknowledged: #<ticket> Reason: <why>; Evidence: <obs>; Falsification: <disproof>] in the command.
\"\"\", file=sys.stderr)
    sys.exit(2)
" 2>&1

EXIT_CODE=$?

if [[ $EXIT_CODE -ne 0 ]]; then
    # Structured override with evidence chain: accepted per writing-rules:4.
    if echo "$COMMAND" | grep -qE '\[workaround-acknowledged:[[:space:]]+#[0-9]+[[:space:]]+Reason:[^]]+;[[:space:]]*Evidence:[^]]+;[[:space:]]*Falsification:[^]]+\]'; then
        exit 0
    fi
    # Bare override (ticket ref only, no evidence chain): blocked. Ref: #581.
    if echo "$COMMAND" | grep -qE '\[workaround-acknowledged:[[:space:]]+#[0-9]+\]'; then
        cat >&2 <<HOOKEOF
BLOCKED: '[workaround-acknowledged]' override now requires evidence chain.

Format: [workaround-acknowledged: #<ticket> Reason: <why this workaround is acceptable>; Evidence: <what you observed>; Falsification: <what would prove the workaround is wrong>]

Example: [workaround-acknowledged: #123 Reason: build cache corrupted by prior run; Evidence: stale .pyc files from wrong branch; Falsification: if fresh checkout also fails, root cause is not cache]
HOOKEOF
        exit 2
    fi
fi

exit $EXIT_CODE
