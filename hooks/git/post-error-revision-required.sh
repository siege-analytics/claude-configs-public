#!/bin/bash
# Hook: post-error-revision-required
# Advises on: writing-rules:6 + the post-error-revision skill.
# Trigger:  PreToolUse on Bash(git commit *), Bash(git revert *),
#           Bash(gh pr create *).
#
# Fires when the command is a revert OR a regression-fix commit OR a
# revert-titled PR creation. Recommends linking the existing work record
# and concise post-error evidence; missing paperwork does not block repair.
#
# When the Post-error-revision: trailer's value resolves to a local
# file path, the hook additionally delegates to
# scripts/discipline/check-post-error-revision.sh for block-structure
# validation. URL values are not fetched (network-free hook).
#
# Override markers are legacy. They are not needed for this advisory.

set -uo pipefail
source "$(f="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/hook-path.sh"; [[ -f "$f" ]] && printf '%s' "$f" || printf /dev/null)"

INPUT=$(cat)
# Fast skip (#1083): exit before starting python3 when the tool payload's
# command cannot match this hook's trigger. Only taken when tool_input's first
# key is a non-empty "command" (an empty or missing command keeps the git-push
# fallback) and the command uses no JSON escape other than \n \t \r \" \\ \/
# (\u, \f, \b could hide letters or whitespace). \n \t \r become spaces, so an
# escaped newline before the trigger still counts as a boundary. Git-hook
# invocations (refs on stdin, no JSON) take the full path.
_FAST_CMDS=$(printf '%s' "$INPUT" | grep -oE '"command"[[:space:]]*:[[:space:]]*"(\\.|[^"\\])*"' 2>/dev/null || true)
# A long command takes the full path (#1098): bash substitutions slow down
# superlinearly under a UTF-8 locale, and past the hook timeout a skip check
# would let the command through. 16 KiB keeps the check in milliseconds.
_FAST_FULL=0; (( ${#_FAST_CMDS} > 16384 )) && { _FAST_FULL=1; _FAST_CMDS=""; }
_FAST_ESC="${_FAST_CMDS//'\\'/}"; _FAST_ESC="${_FAST_ESC//'\"'/}"; _FAST_ESC="${_FAST_ESC//'\/'/}"
_FAST_ESC="${_FAST_ESC//'\n'/}"; _FAST_ESC="${_FAST_ESC//'\t'/}"; _FAST_ESC="${_FAST_ESC//'\r'/}"
_FAST_CMDS="${_FAST_CMDS//'\n'/ }"; _FAST_CMDS="${_FAST_CMDS//'\t'/ }"; _FAST_CMDS="${_FAST_CMDS//'\r'/ }"
# The shell rebuilds words from quotes and backslashes (#1098): `git "add"`,
# `g\it add` and `git  add` all run git add. Match the trigger against the text
# as written and against a copy with quote and backslash characters dropped and
# blanks squeezed; skip only if neither matches. A command containing ANSI-C
# $'...' (which can spell any byte) takes the full path.
[[ "$_FAST_CMDS" == *"\$'"* ]] && _FAST_FULL=1
# A quote or backslash between two letters or digits (`pr"x"`, `x\git`) joins
# words; only the full path's quote handling decides what that runs. In the
# JSON text a shell `"` or `\` is itself escaped, hence the leading backslash.
[[ "$_FAST_CMDS" == *[[:alnum:]]\\[\"\\][[:alnum:]]* || "$_FAST_CMDS" == *[[:alnum:]]\'[[:alnum:]]* ]] && _FAST_FULL=1
_FAST_BUILT="${_FAST_CMDS//[\"\'\\]/}"
while [[ "$_FAST_BUILT" == *"  "* ]]; do _FAST_BUILT="${_FAST_BUILT//  / }"; done
_FAST_FIRST='"tool_input"[[:space:]]*:[[:space:]]*[{][[:space:]]*"command"[[:space:]]*:[[:space:]]*"[^"]'
_FAST_RE='(git[[:space:]]+(revert|commit)|gh[[:space:]]+pr[[:space:]]+create)'
if [[ $_FAST_FULL == 0 && "$INPUT" =~ $_FAST_FIRST && "$_FAST_ESC" != *'\'* ]] && ! [[ "$_FAST_CMDS" =~ $_FAST_RE || "$_FAST_BUILT" =~ $_FAST_RE ]]; then exit 0; fi
HOOK_DIR="$(cd "$(dirname "$0")" && pwd)"
EXTRACT="$HOOK_DIR/../lib/extract-json.py"
COMMAND=$(printf '%s' "$INPUT" | python3 "$EXTRACT" tool_input.command 2>/dev/null || true)

if [[ -z "$COMMAND" ]]; then
    exit 0
fi

# Detect whether this command is in scope.
IS_REVERT=0
IS_REGRESSION_FIX=0
IS_REVERT_PR=0

if echo "$COMMAND" | grep -qE '^git[[:space:]]+revert\b'; then
    IS_REVERT=1
fi

# Regression-fix commit: message contains "fix(...): regression" OR the
# word "revert" in a `git commit -m` body (auto-generated revert
# messages start with "Revert ").
if echo "$COMMAND" | grep -qE '^git[[:space:]]+commit\b'; then
    if echo "$COMMAND" | grep -qiE 'fix\([^)]+\):[[:space:]]+regression|Revert[[:space:]]+"|: revert '; then
        IS_REGRESSION_FIX=1
    fi
fi

# PR-create with revert / regression title.
if echo "$COMMAND" | grep -qE '^gh[[:space:]]+pr[[:space:]]+create\b'; then
    if echo "$COMMAND" | grep -qiE -- '--title[[:space:]]+["'\''][^"'\'']*(Revert|regression)'; then
        IS_REVERT_PR=1
    fi
fi

if [[ $IS_REVERT -eq 0 && $IS_REGRESSION_FIX -eq 0 && $IS_REVERT_PR -eq 0 ]]; then
    exit 0
fi

# In scope. Check for the evidence-bearing override marker first.
if echo "$COMMAND" | grep -qE '\[no-post-error-revision:[[:space:]]+Reason:[^]]+;[[:space:]]*Evidence:[^]]+;[[:space:]]*Falsification:[^]]+\]'; then
    exit 0
fi

# Bare overrides carry no useful evidence; remind, but allow the repair.
if echo "$COMMAND" | grep -qE '\[no-post-error-revision(\]|:[[:space:]]*\])'; then
    cat >&2 <<HOOKEOF
NOTE: '[no-post-error-revision]' is a legacy marker and is not needed.

Keep any useful explanation in the existing task or PR. This reminder does
not block the commit or fix.
HOOKEOF
    exit 0
fi

# Optional references help carry the learning forward.
HAS_REFS=0
HAS_PER=0
if echo "$COMMAND" | grep -qE 'Refs:[[:space:]]+'; then HAS_REFS=1; fi
if echo "$COMMAND" | grep -qE 'Post-error-revision:[[:space:]]+\S'; then HAS_PER=1; fi

if [[ $HAS_REFS -eq 0 || $HAS_PER -eq 0 ]]; then
    cat >&2 <<HOOKEOF
REMINDER: this revert / regression-fix may benefit from a durable learning note.

Keep the correction in the existing issue, PR, commit, or task. Do not create
a ticket solely for this note. Continue the authorized repair; this reminder
does not block the commit or PR.

Optional trailers:
  Refs: <ticket-reference> Post-error revision dated YYYY-MM-DD
  Post-error-revision: <link to the note, when useful>
HOOKEOF
    exit 0
fi

# If the Post-error-revision: trailer points at a local file, validate
# its block structure via the canonical script.
PER_VALUE=$(echo "$COMMAND" | grep -oE 'Post-error-revision:[[:space:]]+\S+' | head -1 | sed -E 's/^Post-error-revision:[[:space:]]+//')

CHECK_SCRIPT="$(dirname "$0")/../../scripts/discipline/check-post-error-revision.sh"

if [[ -f "$PER_VALUE" && -x "$CHECK_SCRIPT" ]]; then
    CHECK_OUTPUT=$("$CHECK_SCRIPT" "$PER_VALUE" 2>&1)
    CHECK_STATUS=$?
    if [[ "$CHECK_STATUS" -ne 0 ]]; then
        printf 'WARNING: Optional post-error note did not validate; the current fix may proceed.\n%s\n' "${CHECK_OUTPUT/#BLOCK:/Note:}" >&2
    fi
fi

# If the value is a GitHub issue URL, verify the ticket has a post-error
# revision comment. Best-effort: warns if gh is unavailable or API fails.
if echo "$PER_VALUE" | grep -qE 'github\.com/.+/issues/[0-9]+'; then
    REPO_SLUG=$(echo "$PER_VALUE" | grep -oE 'github\.com/[^/]+/[^/]+' | sed 's|github.com/||')
    ISSUE_NUM=$(echo "$PER_VALUE" | grep -oE 'issues/[0-9]+' | grep -oE '[0-9]+')
    if [ -n "$REPO_SLUG" ] && [ -n "$ISSUE_NUM" ] && command -v gh >/dev/null 2>&1; then
        HAS_PER_COMMENT=$(gh api "repos/$REPO_SLUG/issues/$ISSUE_NUM/comments" \
            --jq '[.[] | select(.body | test("## Post-error revision"; "i"))] | length' \
            2>/dev/null || echo "error")
        if [ "$HAS_PER_COMMENT" = "0" ]; then
            cat >&2 <<HOOKEOF
NOTE: No Post-error revision comment was found on $REPO_SLUG#$ISSUE_NUM.
Add the learning to the existing issue, PR or task when useful. This does not
block the current fix.
HOOKEOF
        elif [ "$HAS_PER_COMMENT" = "error" ]; then
            cat >&2 <<HOOKEOF
WARNING: Could not verify Post-error-revision ticket via GitHub API.
Manual verification recommended: check $PER_VALUE for a
"## Post-error revision" section.
HOOKEOF
        fi
    fi
fi

exit 0
