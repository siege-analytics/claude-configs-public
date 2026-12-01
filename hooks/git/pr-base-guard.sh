#!/bin/bash
# Hook: pr-base-guard
# Enforces: skills/git-workflow/develop-guard/SKILL.md, skills/git-workflow/branch/SKILL.md
# Trigger: PreToolUse on Bash(gh pr create *)
#
# Blocks PR-creation invocations whose effective --base is a main-role
# branch (main, master, prod, ...) unless the head branch is a
# develop-role / release/* / promote/* / hotfix/* shape, or the command
# includes the --label hotfix-direct-to-main bypass.
#
# This is the local mechanical enforcement of the curation invariant
# documented in develop-guard/SKILL.md. The skill is the prose layer;
# the agent's recurring failure to consult it before `gh pr create`
# motivated this hook (siege-analytics/claude-configs-public#198).
#
# Same false-positive recovery posture as branch-guard.sh / self-review.sh:
# yield on multi-cd commands, cross-repo cd, etc. (issues #98, #101).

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
_FAST_RE='(^|[^[:alnum:]])(gh[[:space:]]+pr[[:space:]]+create|glab[[:space:]]+mr[[:space:]]+create)([^[:alnum:]]|$)'
if [[ $_FAST_FULL == 0 && "$INPUT" =~ $_FAST_FIRST && "$_FAST_ESC" != *'\'* ]] && ! [[ "$_FAST_CMDS" =~ $_FAST_RE || "$_FAST_BUILT" =~ $_FAST_RE ]]; then exit 0; fi
HOOK_DIR="$(cd "$(dirname "$0")" && pwd)"
EXTRACT="$HOOK_DIR/../lib/extract-json.py"
COMMAND=$(printf '%s' "$INPUT" | python3 "$EXTRACT" tool_input.command 2>/dev/null || true)
CWD=$(printf '%s' "$INPUT" | python3 "$EXTRACT" cwd 2>/dev/null || true)

if [[ -z "$COMMAND" ]]; then
    exit 0
fi

# Match `gh pr create` (GitHub) or `glab mr create` (GitLab) as the invoked
# subcommand, not as substring in a quoted body. #648 caught a false positive
# where `gh issue create --body 'use gh pr create --base main'` tripped this
# hook because TRIGGER matched the string inside the quoted body.
#
# The fix: strip single-quoted and double-quoted string content before matching,
# so only the actual command surface is scanned. Portable word-boundary form
# (BSD grep does not support `\b`); see issue #106 fix for self-review.
#
# Both platforms use the same develop-first rule (CCP#201); the parser below
# switches on which CLI matched to handle the per-CLI flag shapes (--base
# vs --target-branch).
COMMAND_UNQUOTED=$(printf '%s' "$COMMAND" | sed -E "s/'[^']*'//g; s/\"[^\"]*\"//g")
TRIGGER='(^|[^[:alnum:]])(gh[[:space:]]+pr[[:space:]]+create|glab[[:space:]]+mr[[:space:]]+create)([^[:alnum:]]|$)'
if ! echo "$COMMAND_UNQUOTED" | grep -qE "$TRIGGER"; then
    exit 0
fi

# Duplicate routing selectors are ambiguous: provider parsers may use the
# first or last occurrence, while the guard's route check must bind one target
# and source. Fail closed instead of letting a valid-looking first selector
# hide a later main target or feature head.
DUPLICATE_ROUTE_SELECTOR=$(python3 -c 'import shlex,sys
try: t=shlex.split(sys.argv[1])
except ValueError: print("yes"); raise SystemExit
gh=len(t)>1 and t[0:2]==["gh","pr"]; glab=len(t)>1 and t[0:2]==["glab","mr"]
aliases={"--base":"base","-B":"base","--head":"head","-H":"head"} if gh else ({"--target-branch":"base","-b":"base","--source-branch":"head","-H":"head"} if glab else {})
counts={"base":0,"head":0}
for x in t[2:]:
 for f,canonical in aliases.items():
  if x == f or x.startswith(f+"="): counts[canonical]+=1
print("yes" if any(n>1 for n in counts.values()) else "no")' "$COMMAND_UNQUOTED" 2>/dev/null || echo yes)
if [[ "$DUPLICATE_ROUTE_SELECTOR" == "yes" ]]; then
    echo "BLOCKED: PR base/head selectors must each appear once; duplicate selectors make the effective source or target ambiguous." >&2
    exit 2
fi

# Yield on multi-statement-with-cd shapes (mirrors branch-guard.sh / self-review.sh).
CD_COUNT=$(echo "$COMMAND" | { grep -oE '(^|[^[:alnum:]])cd[[:space:]]' 2>/dev/null || true; } | wc -l | tr -d ' ')
if [[ "$CD_COUNT" -gt 0 ]]; then
    if [[ "$CD_COUNT" -gt 1 ]] || [[ "$COMMAND" == *$'\n'* || "$COMMAND" == *';'* || "$COMMAND" == *'||'* ]]; then
        exit 0
    fi
fi

# Resolve effective repo dir (follow leading-cd pattern from branch-guard).
EFFECTIVE_CWD="$CWD"
if [[ "$COMMAND" =~ ^[[:space:]]*cd[[:space:]]+([^[:space:];&]+) ]]; then
    CD_TARGET="${BASH_REMATCH[1]}"
    CD_TARGET="${CD_TARGET%\"}"; CD_TARGET="${CD_TARGET#\"}"
    CD_TARGET="${CD_TARGET%\'}"; CD_TARGET="${CD_TARGET#\'}"
    case "$CD_TARGET" in
        /*) ;;
        *) CD_TARGET="$CWD/$CD_TARGET" ;;
    esac
    if [[ -d "$CD_TARGET" ]]; then
        OUTER_TOP=$(git -C "$CWD" rev-parse --show-toplevel 2>/dev/null || echo "")
        TARGET_TOP=$(git -C "$CD_TARGET" rev-parse --show-toplevel 2>/dev/null || echo "")
        if [[ -z "$TARGET_TOP" ]]; then
            exit 0
        fi
        if [[ "$OUTER_TOP" != "$TARGET_TOP" ]]; then
            exit 0
        fi
        EFFECTIVE_CWD="$CD_TARGET"
    else
        exit 0
    fi
fi

if [[ -z "$EFFECTIVE_CWD" ]]; then
    exit 0
fi

# Extract the PR/MR target branch from the command. Both CLIs have
# their own flag shape:
#   gh pr create:   --base / --base= / -B  (GitHub)
#   glab mr create: --target-branch / --target-branch= / -b  (GitLab)
# We only need the next bare word; both CLIs accept branch names with
# no special characters in the role synonyms we care about.
PR_BASE=""
if echo "$COMMAND" | grep -qE '(^|[^[:alnum:]])glab[[:space:]]+mr[[:space:]]+create([^[:alnum:]]|$)'; then
    # GitLab path
    if [[ "$COMMAND_UNQUOTED" =~ --target-branch[[:space:]]+([A-Za-z0-9_/.-]+) ]]; then
        PR_BASE="${BASH_REMATCH[1]}"
    elif [[ "$COMMAND_UNQUOTED" =~ --target-branch=([A-Za-z0-9_/.-]+) ]]; then
        PR_BASE="${BASH_REMATCH[1]}"
    elif [[ "$COMMAND_UNQUOTED" =~ (^|[[:space:]])-b[[:space:]]+([A-Za-z0-9_/.-]+) ]]; then
        PR_BASE="${BASH_REMATCH[2]}"
    fi
    # Fall back to glab's default-branch query.
    if [[ -z "$PR_BASE" ]]; then
        PR_BASE=$(cd "$EFFECTIVE_CWD" && glab repo view --output json 2>/dev/null | python3 "$EXTRACT" default_branch 2>/dev/null || echo "")
        if [[ -z "$PR_BASE" ]]; then
            exit 0
        fi
    fi
else
    # GitHub path (default)
    if [[ "$COMMAND_UNQUOTED" =~ --base[[:space:]]+([A-Za-z0-9_/.-]+) ]]; then
        PR_BASE="${BASH_REMATCH[1]}"
    elif [[ "$COMMAND_UNQUOTED" =~ --base=([A-Za-z0-9_/.-]+) ]]; then
        PR_BASE="${BASH_REMATCH[1]}"
    elif [[ "$COMMAND_UNQUOTED" =~ (^|[[:space:]])-B[[:space:]]+([A-Za-z0-9_/.-]+) ]]; then
        PR_BASE="${BASH_REMATCH[2]}"
    fi
    # Fall back to gh's default-branch query.
    if [[ -z "$PR_BASE" ]]; then
        PR_BASE=$(cd "$EFFECTIVE_CWD" && gh repo view --json defaultBranchRef --jq '.defaultBranchRef.name' 2>/dev/null || echo "")
        if [[ -z "$PR_BASE" ]]; then
            exit 0
        fi
    fi
fi

# Main-role synonyms (mirror skills/git-workflow/develop-guard/SKILL.md).
case "$PR_BASE" in
    main|master|prod|production|trunk|stable|release)
        ;;
    *)
        # Base is not main-role; no enforcement applies.
        [[ "${PR_BASE_GUARD_CLASSIFY:-}" == "1" ]] && echo "not-main-role"
        exit 0
        ;;
esac

# At this point: base is a main-role branch. Allow if head is
# develop-role, release/*, promote/*, hotfix/*, or the command carries
# the hotfix-direct-to-main bypass label.

# Bypass label check first (cheap; doesn't need git).
if echo "$COMMAND_UNQUOTED" | grep -qE '(^|[^[:alnum:]])--label[[:space:]]+hotfix-direct-to-main([^[:alnum:]]|$)'; then
    [[ "${PR_BASE_GUARD_CLASSIFY:-}" == "1" ]] && echo "main-route-allowed"
    exit 0
fi
if echo "$COMMAND_UNQUOTED" | grep -qE '(^|[^[:alnum:]])--label=hotfix-direct-to-main([^[:alnum:]]|$)'; then
    [[ "${PR_BASE_GUARD_CLASSIFY:-}" == "1" ]] && echo "main-route-allowed"
    exit 0
fi

# Resolve the head branch. Per #648: prefer the explicit --head arg (or
# glab's -H / --source-branch) if present. Only fall back to the cwd branch
# when no head arg is passed. Reading git-rev-parse unconditionally caused
# a false-block when the operator invoked `gh pr create --head promote/foo`
# from a feature branch: the cwd branch was reported (feature/*) but the
# operator's intent was promote/foo, which is an allowed shape.
HEAD_BRANCH=""
if echo "$COMMAND_UNQUOTED" | grep -qE '(^|[^[:alnum:]])glab[[:space:]]+mr[[:space:]]+create([^[:alnum:]]|$)'; then
    # GitLab: -H / --source-branch
    if [[ "$COMMAND_UNQUOTED" =~ --source-branch[[:space:]]+([A-Za-z0-9_/.-]+) ]]; then
        HEAD_BRANCH="${BASH_REMATCH[1]}"
    elif [[ "$COMMAND_UNQUOTED" =~ --source-branch=([A-Za-z0-9_/.-]+) ]]; then
        HEAD_BRANCH="${BASH_REMATCH[1]}"
    elif [[ "$COMMAND_UNQUOTED" =~ (^|[[:space:]])-H[[:space:]]+([A-Za-z0-9_/.-]+) ]]; then
        HEAD_BRANCH="${BASH_REMATCH[2]}"
    fi
else
    # GitHub: --head / -H (no --head= form is documented but accept it for symmetry)
    if [[ "$COMMAND_UNQUOTED" =~ --head[[:space:]]+([A-Za-z0-9_/.-]+) ]]; then
        HEAD_BRANCH="${BASH_REMATCH[1]}"
    elif [[ "$COMMAND_UNQUOTED" =~ --head=([A-Za-z0-9_/.-]+) ]]; then
        HEAD_BRANCH="${BASH_REMATCH[1]}"
    elif [[ "$COMMAND_UNQUOTED" =~ (^|[[:space:]])-H[[:space:]]+([A-Za-z0-9_/.-]+) ]]; then
        HEAD_BRANCH="${BASH_REMATCH[2]}"
    fi
fi
if [[ -z "$HEAD_BRANCH" ]]; then
    HEAD_BRANCH=$(git -C "$EFFECTIVE_CWD" rev-parse --abbrev-ref HEAD 2>/dev/null || echo "")
fi
if [[ -z "$HEAD_BRANCH" ]]; then
    exit 0
fi

# Allow develop-role heads (canonical promote) and release/promote/hotfix shapes.
case "$HEAD_BRANCH" in
    develop|dev|development|next|integration|staging|develop-next)
        [[ "${PR_BASE_GUARD_CLASSIFY:-}" == "1" ]] && echo "main-route-allowed"
        exit 0
        ;;
    release/*|promote/*|hotfix/*)
        [[ "${PR_BASE_GUARD_CLASSIFY:-}" == "1" ]] && echo "main-route-allowed"
        exit 0
        ;;
esac

# Block. Print the develop-guard skill's remediation; the message is
# the operator-facing surface for this hook and must point at the
# canonical skill, not just complain.
# Detect which CLI matched to surface the right remediation flag name.
if echo "$COMMAND" | grep -qE '(^|[^[:alnum:]])glab[[:space:]]+mr[[:space:]]+create([^[:alnum:]]|$)'; then
    REMEDIATION_FLAG="--target-branch develop"
    CLI_LABEL="glab mr create"
else
    REMEDIATION_FLAG="--base develop"
    CLI_LABEL="gh pr create"
fi

cat >&2 <<EOF
BLOCKED: $CLI_LABEL targets main-role branch '$PR_BASE' but head '$HEAD_BRANCH'
is not develop-role / promote / release / hotfix, and the command does
not carry the 'hotfix-direct-to-main' label.

Per skills/git-workflow/develop-guard/SKILL.md (the curation invariant):
main-role is the curated best of all work; develop-role is the origin
where experiments compete for promotion. Feature/task/bugfix PRs/MRs
target the develop-role branch, not main.

Remediation:
  - Re-target the PR/MR: \`$REMEDIATION_FLAG\` (or your repo's develop-role synonym).
  - If this is a deliberate release/promote/hotfix shape, rename the head
    branch to match \`release/*\` / \`promote/*\` / \`hotfix/*\`.
  - If this is a deliberate hotfix that must bypass develop, add
    \`--label hotfix-direct-to-main\` (audit trail in the PR/MR's label
    history; matches the server-side guard in pr-base-guard.yml and
    templates/gitlab-pr-base-guard.yml).

See develop-guard/SKILL.md for the full decision tree.
EOF
exit 2
