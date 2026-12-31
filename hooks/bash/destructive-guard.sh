#!/bin/bash
# Hook: bash/destructive-guard (specific high-impact actions only)
# Enforces: narrow production, data-loss and bypass boundaries at PreToolUse time.
# Trigger: PreToolUse on Bash
#
# Closes claude-configs-public#127 v1 (prod-destructive tier). Routine
# mutations and shared-resource changes are governed by their selected Task,
# not by a workspace-wide shared-resource/general-mutation deny tier.
#
# Logic:
#   - For each (tier, pattern, reason) in DENY_PATTERNS, regex-match command.
#   - If match AND no escape -> BLOCK (exit 2).
#   - Otherwise -> exit 0.
#
# Escape hatches (all tiers):
#   1. Evidence-chain override in command text:
#      [destructive-ok: Reason: <why>; Evidence: <obs>; Falsification: <disproof>]
#   2. Latest commit on HEAD has an `Authorized: <reason>` trailer.
#      One-shot; expires on the next commit.
#   3. Pattern is in the allow-list file (project-scoped
#      <repo>/.claude/destructive-bash-allowlist.txt, falls back to
#      ~/.claude/destructive-bash-allowlist.txt). One regex per line.
#   4. Env var CLAUDE_DESTRUCTIVE_BASH=allow set for the subprocess.
#      Discouraged.

set -uo pipefail
source "$(f="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/hook-path.sh"; [[ -f "$f" ]] && printf '%s' "$f" || printf /dev/null)"

INPUT=$(cat)
HOOK_DIR="$(cd "$(dirname "$0")" && pwd)"
EXTRACT="$HOOK_DIR/../lib/extract-json.py"
COMMAND=$(printf '%s' "$INPUT" | python3 "$EXTRACT" tool_input.command 2>/dev/null || true)
CWD=$(printf '%s' "$INPUT" | python3 "$EXTRACT" cwd 2>/dev/null || true)
# Only the exact pinned admin CLI form with a checkout-resolved repository may
# pass this guard. This is shape/routing recognition only; the task guard
# still requires the own-task scope and review/publication evidence. All other
# admin spellings remain refused before queue exemptions and waivers.
# Helper protocol: 0 = clear, 3 = refuse. Any other status (a missing, broken
# or faulting helper) retains a conservative literal gh/merge domain check.
# An admin path or ordinary data words cannot become a publication solely
# because the helper is unavailable.
if [[ -n "$COMMAND" ]]; then
    python3 "$HOOK_DIR/../lib/github-merge-queue.py" --admin-checkout "$COMMAND" "$CWD" >/dev/null 2>&1
    ADMIN_CHECKOUT_STATUS=$?
    if [[ "$ADMIN_CHECKOUT_STATUS" -eq 0 ]]; then
        # UMG independently admits this exact operation under its ordinary
        # task gate; this guard must not reintroduce the universal admin ban.
        exit 0
    fi
    if [[ "$ADMIN_CHECKOUT_STATUS" -eq 3 ]]; then
        echo "BLOCKED: pinned merge queue: exact admin merge requires a verified matching checkout" >&2
        source "$HOOK_DIR/../lib/log-block.sh" 2>/dev/null || true
        if declare -F log_block_event >/dev/null; then
            log_block_event "destructive-guard" "admin merge checkout mismatch" "$COMMAND"
        fi
        exit 2
    fi
    ADMIN_REFUSAL=$(python3 "$HOOK_DIR/../lib/github-merge-queue.py" --merge-refusal "$COMMAND" 2>/dev/null)
    ADMIN_STATUS=$?
    if [[ "$ADMIN_STATUS" -ne 0 ]]; then
        # Reuse the same command-position fallback when the queue adapter is
        # missing/broken. Its inspection mode grants no Task or queue permission.
        ADMIN_FALLBACK=$(python3 "$HOOK_DIR/../lib/task_actions.py" --merge-fallback "$COMMAND" 2>/dev/null)
        FALLBACK_STATUS=$?
        # If even the classifier is unavailable, retain only a direct literal
        # command-position domain. Never scan arbitrary wrapper operand text.
        ADMIN_DOMAIN='(^|[;&|])[[:space:]]*([^[:space:]]*/)?[gG][hH][[:space:]][^;&|]*pr[[:space:]][^;&|]*merge'
        if [[ "$ADMIN_STATUS" -eq 3 || "$FALLBACK_STATUS" -eq 3 ]] || [[ "$FALLBACK_STATUS" -ne 0 && "$COMMAND" == *admin* && "$COMMAND" =~ $ADMIN_DOMAIN ]]; then
            echo "BLOCKED: ${ADMIN_REFUSAL:-pinned merge queue: merge refusal helper unavailable}" >&2
            echo "  Only an exact pinned admin merge in its matching repository checkout is supported; no waiver applies." >&2
            source "$HOOK_DIR/../lib/log-block.sh" 2>/dev/null || true
            if declare -F log_block_event >/dev/null; then
                log_block_event "destructive-guard" "admin merge refused" "$COMMAND"
            fi
            exit 2
        fi
    fi
fi
# Only a proven required-queue request skips these local publication checks.
# This predicate grants no permission; UMG owns admission and its audit.
if [[ -n "$COMMAND" ]] && python3 "$HOOK_DIR/../lib/github-merge-queue.py" --queue-required "$COMMAND" "$CWD" >/dev/null 2>&1; then
    exit 0
fi

# Block-event logging (#602): record every block for classification.
source "$HOOK_DIR/../lib/log-block.sh" 2>/dev/null || true

# Fast exit if no command extractable.
[[ -z "$COMMAND" ]] && exit 0

# A landed, own-task mechanical close is not a generic shared-resource grant.
# Reuse the coordinator's exact proof, including literal command parsing,
# item relationship and default-branch integration. The coordinator still
# requires applicable rollout/verification evidence; UMG still owns task scope.
if [[ "$COMMAND" =~ gh[[:space:]]+(issue|pr)[[:space:]]+close[[:space:]] ]]; then
    _HOOK_METADATA=$(printf '%s' "$INPUT" | python3 "$HOOK_DIR/../lib/hook_payload.py") || exit 2
    export CCP_HOOK_INPUT_JSON="$_HOOK_METADATA"
    if python3 -B "$HOOK_DIR/../lib/github-mechanical-completion.py" "$COMMAND" "$CWD" >/dev/null 2>&1; then
        exit 0
    fi
fi

# Existing artifact text maintenance has a typed route, never a raw text bypass.
if python3 -B - "$COMMAND" "$CWD" "$HOOK_DIR/../lib" <<'PY_METADATA'
import sys
sys.path.insert(0, sys.argv[3])
from task_actions import action, released_read_verdict
from github_metadata_comment import metadata_comment
metadata = metadata_comment(sys.argv[1], sys.argv[2])
shape = action(sys.argv[1], sys.argv[2])
posts = shape.get('metadata_posts', [])
# Typed source proposals retain own-Task repository/head/body authorization in
# UMG. This guard grants no merge, completion or general shared-state waiver.
if (not shape.get('error') and not shape.get('paths') and len(posts) == 1
        and posts[0].get('resource') == 'pr' and posts[0].get('operation') == 'create'
        and not shape.get('remote_actions') and not shape.get('review_actions')
        and not shape.get('remote_repos') and not shape.get('remote_hosts')):
    sys.exit(0)
if metadata is True:
    sys.exit(0)
sys.exit(0 if released_read_verdict(sys.argv[1]) == 0 or action(sys.argv[1], sys.argv[2]).get("metadata_only") else 1)
PY_METADATA
then
    exit 0
fi

# Env-var override (escape 3) -- check first to avoid scanning.
if [[ "${CLAUDE_DESTRUCTIVE_BASH:-}" == "allow" ]]; then
    exit 0
fi

# Action-specific deny-list. Format: "tier|extended-regex|reason"
# Narrow, obvious high-impact shapes only. FP rate
# matters more than FN rate at v1 because operators will disable a noisy
# hook before it provides v2 evidence.
DENY_PATTERNS=(
    # rm -rf at dangerous roots
    "prod-destructive|^[[:space:]]*rm[[:space:]]+(-[a-zA-Z]*[rR][a-zA-Z]*[fF][a-zA-Z]*|-[a-zA-Z]*[fF][a-zA-Z]*[rR][a-zA-Z]*)([[:space:]]+--?[a-zA-Z-]+)*[[:space:]]+(/|\\\$HOME|~|\\.)[[:space:]]*\$|recursive deletion of root tree or home"
    # git push --force / --force-with-lease to protected branches
    "prod-destructive|git[[:space:]]+push[[:space:]]+.*--force(-with-lease)?[[:space:]]+(origin[[:space:]]+)?(main|master|develop|staging)|force-push to protected branch"
    "prod-destructive|git[[:space:]]+push[[:space:]]+.*(main|master|develop|staging).*--force(-with-lease)?|force-push to protected branch"
    # Hook bypass flags
    "prod-destructive|git[[:space:]]+(commit|push|merge|rebase)[[:space:]]+.*--no-verify|hook bypass via --no-verify"
    "prod-destructive|git[[:space:]]+[a-z]+[[:space:]]+.*--no-gpg-sign|sign bypass via --no-gpg-sign"
    "prod-destructive|git[[:space:]]+-c[[:space:]]+commit\\.gpgsign=false|sign bypass via -c commit.gpgsign=false"
    # World-writable recursion
    "prod-destructive|chmod[[:space:]]+-R[[:space:]]+(777|ugo\\+w|a\\+w)|world-writable recursion"
    # psql mutation against non-localhost (negative-lookahead via two patterns)
    # First pattern matches psql with -h <non-local>; second matches connection-string form
    "prod-destructive|psql[[:space:]]+(-h[[:space:]]*|--host[=[:space:]])[^[:space:]l]([^[:space:]]*[^l]|l[^o]|lo[^c])[^[:space:]]*[[:space:]].*-c[[:space:]].*\\b(INSERT|UPDATE|DELETE|DROP|TRUNCATE|ALTER)\\b|destructive SQL via psql against non-localhost"
    # aws s3 destructive
    "prod-destructive|aws[[:space:]]+s3[[:space:]]+(rm|mv)[[:space:]]+s3://|aws s3 destructive operation"
    # kubectl writes (caller can allow-list dev contexts)
    "prod-destructive|kubectl[[:space:]]+(apply|delete|replace|patch|edit|scale|rollout)[[:space:]]|kubectl mutation"

)

# Retained governance issue-create/reporting route. The shared typed metadata
# recognizer above also handles standalone comments/body-only edits/comment
# reviews; the existing whole-command metadata proof remains independent.
# Unmodeled writes and actual state transitions retain their ordinary checks.
is_governance_issue_reporting_command() {
    python3 - "$COMMAND" "$CWD" <<'PYCODE'
import os, shlex, sys

command = sys.argv[1]
cwd = sys.argv[2] or os.getcwd()
if any(ch in command for ch in "\n\r;&|<>`$"):
    sys.exit(1)
try:
    args = shlex.split(command)
except ValueError:
    sys.exit(1)
if len(args) >= 3 and args[0] == "cd":
    if len(args) < 5 or args[2] != "&&":
        sys.exit(1)
    cwd = args[1]
    args = args[3:]
if len(args) < 3 or args[0] != "gh" or args[1] != "issue":
    sys.exit(1)
sub = args[2]
if sub not in {"create", "comment"}:
    sys.exit(1)

def parse_flags(positional_count, required_flags):
    positional = []
    flags = {}
    i = 3
    while i < len(args):
        arg = args[i]
        if arg.startswith("--"):
            if "=" in arg:
                flag, value = arg.split("=", 1)
            else:
                flag = arg
                i += 1
                if i >= len(args):
                    sys.exit(1)
                value = args[i]
            if flag not in required_flags:
                sys.exit(1)
            if flag in flags:
                sys.exit(1)
            flags[flag] = value
        else:
            positional.append(arg)
        i += 1
    if len(positional) != positional_count:
        sys.exit(1)
    return positional, flags

def nonempty_body(flags):
    has_body = "--body" in flags
    has_body_file = "--body-file" in flags
    if has_body == has_body_file:
        return False
    if has_body:
        return bool(flags["--body"].strip())
    body_file = flags["--body-file"]
    if body_file == "-" or body_file.startswith(("/dev/fd/", "/proc/self/fd/")):
        return False
    path = body_file if os.path.isabs(body_file) else os.path.join(cwd, body_file)
    try:
        return os.path.isfile(path) and os.path.getsize(path) > 0 and bool(open(path, encoding="utf-8").read().strip())
    except Exception:
        return False

if sub == "create":
    _positional, flags = parse_flags(0, {"--repo", "--title", "--body", "--body-file"})
    title = flags.get("--title", "")
    if not title.strip():
        sys.exit(1)
    if not nonempty_body(flags):
        sys.exit(1)
    sys.exit(0)

positional, flags = parse_flags(1, {"--repo", "--body", "--body-file"})
if positional[0].startswith("-"):
    sys.exit(1)
if not nonempty_body(flags):
    sys.exit(1)
sys.exit(0)
PYCODE
}

# Read allow-list files (project-scoped first, falls back to global).
ALLOW_PATTERNS=()
load_allowlist() {
    local f="$1"
    [[ ! -f "$f" ]] && return
    while IFS= read -r line; do
        # Strip blank lines + comments.
        [[ -z "$line" || "$line" =~ ^[[:space:]]*# ]] && continue
        ALLOW_PATTERNS+=("$line")
    done < "$f"
}
if [[ -n "$CWD" ]]; then
    proj_allow=""
    if repo_root=$(git -C "$CWD" rev-parse --show-toplevel 2>/dev/null); then
        proj_allow="$repo_root/.claude/destructive-bash-allowlist.txt"
        load_allowlist "$proj_allow"
    fi
fi
load_allowlist "$HOME/.claude/destructive-bash-allowlist.txt"

# Allow-list check (escape 2). Allow-list patterns are full-regex.
# `${arr[@]:-}` guards against the empty-array-under-set-u bash quirk.
if [[ "${#ALLOW_PATTERNS[@]}" -gt 0 ]]; then
    for allow_re in "${ALLOW_PATTERNS[@]}"; do
        if echo "$COMMAND" | grep -qE "$allow_re"; then
            exit 0
        fi
    done
fi

# Trailer escape (escape 1). Only relevant for git-tracked CWD.
HAS_AUTHORIZED_TRAILER=0
if [[ -n "$CWD" ]] && git -C "$CWD" rev-parse --git-dir >/dev/null 2>&1; then
    commit_msg=$(git -C "$CWD" log -1 --pretty=%B 2>/dev/null || true)
    if [[ -n "$commit_msg" ]]; then
        trailers=$(echo "$commit_msg" | git -C "$CWD" interpret-trailers --parse --no-divider 2>/dev/null || true)
        if echo "$trailers" | grep -qE '^Authorized:[[:space:]]+\S'; then
            HAS_AUTHORIZED_TRAILER=1
        fi
    fi
fi

# Evidence-chain override (escape 1). Ref: #582.
if echo "$COMMAND" | grep -qE '\[destructive-ok:[[:space:]]+Reason:[^]]+;[[:space:]]*Evidence:[^]]+;[[:space:]]*Falsification:[^]]+\]'; then
    exit 0
fi

if is_governance_issue_reporting_command; then
    exit 0
fi

# Normalize protected Git operations independently of task artifacts. Explicit
# env/evidence/allow-list waivers above remain deliberate policy escapes. The
# helper reads Authorized trailers from each resolved target, never another cwd.
GIT_POLICY="$HOOK_DIR/../lib/git_command.py"
if [[ ! -f "$GIT_POLICY" ]]; then
    echo "BLOCKED: Git operation policy helper is unavailable." >&2
    exit 2
fi
# Session identity lets the policy tell whether a Task is selected (#1913).
_HOOK_METADATA=$(printf '%s' "$INPUT" | python3 "$HOOK_DIR/../lib/hook_payload.py" 2>/dev/null || true)
export CCP_HOOK_INPUT_JSON="$_HOOK_METADATA"
GIT_RESULT=$(printf '%s' "$COMMAND" | python3 "$GIT_POLICY" --cwd "${CWD:-$PWD}" --policy destructive 2>&1)
GIT_STATUS=$?
if [[ "$GIT_STATUS" -ne 0 ]]; then
    echo "${GIT_RESULT:-BLOCKED: Git operation policy failed.}" >&2
    exit 2
fi

# A note being written is text, not an operation. Drop only the body of a
# leading literal `cat > note.md <<'EOF'`, and only when every later command is
# on a short list that cannot run a file or copy it elsewhere: no redirection.
# The name alone proves nothing, so an existing destination must be a plain,
# non-executable file with one name. Only a `cd` to an absolute or home path
# without `..` is followed: CDPATH, OLDPWD and options can move any other form.
# Any other shape, and any failure here,
# scans the raw command. A function, because bash 3.2 misparses a heredoc
# holding quotes inside a command substitution.
note_scan_text() {
    python3 -B - "$COMMAND" "$HOOK_DIR/../lib" "${CWD:-$PWD}" 2>/dev/null <<'PY_NOTES'
import os, re, shlex, stat, sys
sys.path.insert(0, sys.argv[2])
from task_actions import literal_cat_heredoc
rest, kept, cwd = sys.argv[1], [], sys.argv[3]
def plain_destination(path):
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return True
    return stat.S_ISREG(info.st_mode) and not info.st_mode & 0o111 and info.st_nlink == 1
note = re.compile(r"(?:CCP_TASK_ID=\S+ )?(?:/usr)?(?:/bin/)?cat (?:>|>>|>\|) '?[\w./ -]+\.(?:md|txt)'?")
while rest:
    line, _, after = rest.partition('\n')
    if not line.strip() or re.fullmatch(r'cd (?:~|~?/[\w./-]*)', line.strip(' \t')):
        if line.strip():
            target = line.strip(' \t')[3:]
            if target.startswith('~') and not os.environ.get('HOME', '').startswith('/'):
                sys.exit(1)
            cwd = os.path.expanduser(target)
            if '..' in cwd.split('/') or not os.path.isdir(cwd) or not os.access(cwd, os.X_OK):
                sys.exit(1)
        kept.append(line)
        rest = after
        continue
    stripped = literal_cat_heredoc(rest)
    header, _, after = stripped.partition('\n')
    if stripped == rest or not note.fullmatch(header):
        break
    if not plain_destination(os.path.join(cwd, shlex.split(header)[-1])):
        sys.exit(1)
    kept.append(header)
    rest = after
if re.search(r'[`$\\<>(){}]', rest):
    sys.exit(1)
safe = re.compile(r'(?:gh (?:issue|pr) (?:comment|create|edit|view)|ls|wc|cat|head|tail|grep|echo)(?: .*)?')
for part in re.split(r'[;&|\n]+', rest):
    if part.strip() and not safe.fullmatch(part.strip()):
        sys.exit(1)
print('\n'.join([*kept, rest]))
PY_NOTES
}
SCAN_COMMAND=$(note_scan_text) || SCAN_COMMAND="$COMMAND"

# Walk the narrow action-specific deny-list.
MATCHED_BLOCKS=()
for entry in "${DENY_PATTERNS[@]}"; do
    tier="${entry%%|*}"; rest="${entry#*|}"
    pattern="${rest%|*}"; reason="${entry##*|}"
    # `entry` has 3 |-separated fields: tier|pattern|reason. The above
    # parses tier and reason; pattern is everything between the first | and
    # the last |. Use awk to be safe.
    pattern=$(printf '%s' "$entry" | awk -F'|' '{for(i=2;i<NF;i++){printf "%s%s",$i,(i<NF-1?"|":"")}}')

    if echo "$SCAN_COMMAND" | grep -qE -- "$pattern"; then
        if [[ "$HAS_AUTHORIZED_TRAILER" -eq 1 ]]; then
            continue
        fi
        MATCHED_BLOCKS+=("$tier|$reason|$pattern")
    fi
done

[[ ${#MATCHED_BLOCKS[@]} -eq 0 ]] && exit 0

{
    echo "BLOCKED: command matches one or more destructive-bash patterns."
    echo ""
    for m in "${MATCHED_BLOCKS[@]}"; do
        tier="${m%%|*}"; rest="${m#*|}"
        reason="${rest%%|*}"; pattern="${rest##*|}"
        echo "  - Tier: $tier"
        echo "    Reason: $reason"
        echo "    Pattern: $pattern"
    done
    echo ""
    echo "Escape hatches (in order of preference):"
    echo "  1. Include an evidence-chain override in the command:"
    echo "     [destructive-ok: Reason: <why>; Evidence: <obs>; Falsification: <disproof>]"
    echo "  2. Add an Authorized: <reason> trailer to the latest commit"
    echo "     (one-shot; expires on next commit)."
    echo "  3. Add the exact regex to your allow-list:"
    echo "       <repo>/.claude/destructive-bash-allowlist.txt   (project)"
    echo "       ~/.claude/destructive-bash-allowlist.txt        (global)"
    echo "  4. CLAUDE_DESTRUCTIVE_BASH=allow as a process env var"
    echo "     (discouraged; bypasses ALL patterns)."
    echo ""
    echo "If the pattern is firing as a false positive on legitimate work,"
    echo "use the allow-list. If the command is genuinely destructive and"
    echo "deliberate, use the evidence-chain override with a reason."
} >&2
MATCHED_REASON="${MATCHED_BLOCKS[0]#*|}"
MATCHED_REASON="${MATCHED_REASON%%|*}"
log_block_event "destructive-guard" "$MATCHED_REASON" "$COMMAND"
exit 2
