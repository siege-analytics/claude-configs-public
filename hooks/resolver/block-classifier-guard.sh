#!/bin/bash
# UserPromptSubmit hook — enforcement block classifier.
#
# When enforcement gates block commands, they log the block event to
# enforcement-blocks.jsonl (via hooks/lib/log-block.sh). This hook
# checks for unclassified block events and injects an advisory diagnostic
# reminder into the agent's context.
#
# A useful classification is:
#   - "normal": artifacts not produced, gate working correctly
#   - "contradiction": enforcement system has a bug (taxonomy class 1-7)
#
# Classification is recorded by writing to block-classification.json.
# The hook checks this file to determine which blocks are resolved.
#
# This surfaces an advisory diagnostic reminder. Classification helps repair
# the gate; an unclassified block does not stop the assigned mission or other
# eligible work. Ref: #602 and the autonomy/standing-approval rules.
#
# Classification is self-attested and diagnostic; it is not a permission
# check or condition for continuing eligible work.
#
# Always active — no env var required.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
WORKSPACE_ROOT="${CRAFT_AGENT_WORKSPACE:-${CCP_HOOK_STATE_DIR:-${CLAUDE_SESSION_DIR:-${HOME:-/dev/null}/.local/state/siege/hooks}}}"
BLOCKS_LOG="$WORKSPACE_ROOT/enforcement-blocks.jsonl"
CLASSIFICATION_FILE="$WORKSPACE_ROOT/block-classification.json"

if [ ! -f "$BLOCKS_LOG" ]; then
    exit 0
fi

UNCLASSIFIED=$(python3 -c "
import json, sys, os
from datetime import datetime, timedelta, timezone

blocks_log = sys.argv[1]
classification_file = sys.argv[2]

classified_ids = set()
if os.path.isfile(classification_file):
    try:
        data = json.load(open(classification_file))
        for c in data.get('classifications', []):
            classified_ids.add(c.get('block_id', ''))
    except Exception:
        pass

unclassified = []
try:
    # 4-hour window: blocks older than this are no longer actionable.
    # The context has changed and re-classification serves no purpose.
    # Compare aware datetimes. Entries before #1119 carry naive local time;
    # read those as local so old and new lines compare on one clock.
    cutoff = datetime.now(timezone.utc) - timedelta(hours=4)
    with open(blocks_log) as f:
        for i, line in enumerate(f):
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
                # Advisory audit records are not blocks (#1119). Older lines
                # predate the flag and are recognised by their invariant.
                if event.get('advisory') is True or str(event.get('invariant', '')).endswith('(advisory)'):
                    continue
                block_id = f\"{event.get('gate_id', '')}:{event.get('timestamp', '')}\"
                if block_id in classified_ids:
                    continue
                ts = datetime.fromisoformat(event['timestamp'])
                if ts.tzinfo is None:
                    ts = ts.astimezone()
                if ts < cutoff:
                    continue
                unclassified.append({
                    'block_id': block_id,
                    'gate_id': event.get('gate_id', ''),
                    'invariant': event.get('invariant', ''),
                    'command': event.get('command', '')[:80]
                })
            # One malformed line must not hide the lines after it.
            except (json.JSONDecodeError, KeyError, ValueError, TypeError, AttributeError, OverflowError):
                continue
except Exception:
    pass

if unclassified:
    print(json.dumps(unclassified[-3:]))
else:
    print('[]')
" "$BLOCKS_LOG" "$CLASSIFICATION_FILE" 2>/dev/null)

if [ -z "$UNCLASSIFIED" ] || [ "$UNCLASSIFIED" = "[]" ]; then
    exit 0
fi

BLOCK_COUNT=$(echo "$UNCLASSIFIED" | python3 -c "import json,sys; print(len(json.load(sys.stdin)))" 2>/dev/null || echo "0")

if [ "$BLOCK_COUNT" = "0" ]; then
    exit 0
fi

BLOCK_DETAILS=$(echo "$UNCLASSIFIED" | python3 -c "
import json, sys
blocks = json.load(sys.stdin)
for b in blocks:
    print(f\"  Gate: {b['gate_id']}\")
    print(f\"  Invariant: {b['invariant']}\")
    print(f\"  Command: {b['command']}\")
    print()
" 2>/dev/null || echo "  (unable to parse block details)")

cat <<EOF
<system-reminder>
$BLOCK_COUNT recent enforcement block(s) lack an optional diagnostic label.

$BLOCK_DETAILS
Classify each block when its cause is clear, then repair the cause within the
existing grant or meet the actual prerequisite. This reminder is not a
permission or stop-work gate. Continue the standing mission and every
independent eligible action; do not wait for a ticket, evidence packet, or
renewed authorization already covered by the existing grant.

1. **Normal gate failure**: You have not produced the required artifacts.
   Meet the actual prerequisite before retrying the dependent action.

2. **Enforcement contradiction** (classes 1-7): The enforcement system
   itself may have a defect. Diagnose the exact failure point and repair it
   within the current role/grant; keep concise evidence in the existing task.

Optional diagnostic record (`block-classification.json`):
  {
    "classifications": [
      {
        "block_id": "<gate_id>:<timestamp>",
        "classification": "normal" | "contradiction",
        "class": null | 1-7,
        "evidence": "<brief cause or observation, when useful>"
      }
    ]
  }

Classification is diagnostic state, not permission to continue or a condition
for continuing. A real owner hold and required protections still apply to the
actions they cover.
Ref: #602
</system-reminder>
EOF
