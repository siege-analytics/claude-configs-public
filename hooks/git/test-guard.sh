#!/bin/bash
# Hook: test-guard
# Enforces: _testing-frameworks-rules.md (testing-frameworks:3)
# Trigger: PreToolUse on Bash(git push *), Bash(gh pr create *), Bash(gh pr merge *)
#
# Blocks pushes/PR-creates/PR-merges when the project declares a
# testing: section in PROJECT.md and the push touches source files that
# lack evidence in the test-gate.json signal file.
#
# Projects without a testing: section in PROJECT.md are unaffected
# (exit 0). Once a project declares testing, source-touching pushes demand
# evidence. Pushes that touch no source (docs/config/test-only) pass through
# without requiring a signal file.
#
# Override: [run-skip: Reason: ...; Evidence: ...; Falsification: ...] in the
# latest commit message. The bare [run-skip: reason] form is blocked (#579).
#
# Ref: claude-configs-public#386

set -uo pipefail
source "$(f="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/hook-path.sh"; [[ -f "$f" ]] && printf '%s' "$f" || printf /dev/null)"

INPUT=$(cat)
HOOK_DIR="$(cd "$(dirname "$0")" && pwd)"
EXTRACT="$HOOK_DIR/../lib/extract-json.py"
COMMAND=$(printf '%s' "$INPUT" | python3 "$EXTRACT" tool_input.command 2>/dev/null || true)
CWD=$(printf '%s' "$INPUT" | python3 "$EXTRACT" cwd 2>/dev/null || true)
# Only a proven required-queue request skips these local publication checks.
# This predicate grants no permission; UMG owns admission and its audit.
if [[ -n "$COMMAND" ]] && python3 "$HOOK_DIR/../lib/github-merge-queue.py" --queue-required "$COMMAND" "$CWD" >/dev/null 2>&1; then
    exit 0
fi
# Preserve identity from the actual tool callback for scoped evidence lookup.
# Native pre-push stdin is update lines, not JSON; leave its context intact.
if [[ -n "$COMMAND" ]]; then
    _HOOK_METADATA=$(printf '%s' "$INPUT" | python3 "$HOOK_DIR/../lib/hook_payload.py") || exit 2
    export CCP_HOOK_INPUT_JSON="$_HOOK_METADATA"
fi

# Native git hook path: when called from .githooks/pre-push, stdin is the
# ref list (not PreToolUse JSON). Detect and set COMMAND/CWD so the rest
# of the hook works unchanged. Ref: #411
if [[ -z "$COMMAND" ]]; then
    if git rev-parse --git-dir >/dev/null 2>&1; then
        COMMAND="git push"
        CWD="$(git rev-parse --show-toplevel 2>/dev/null || pwd)"
    else
        exit 0
    fi
fi

# Trigger on git push, gh pr create / merge (GitHub), or glab mr create / merge
# (GitLab). Word boundaries via portable character-class form (not
# BSD-incompatible \b); mirrors self-review.sh. CCP#201 pattern.
TRIGGERS='(^|[^[:alnum:]])(git[[:space:]]+push|gh[[:space:]]+pr[[:space:]]+(create|merge)|glab[[:space:]]+mr[[:space:]]+(create|merge))([^[:alnum:]]|$)'
if ! echo "$COMMAND" | grep -qE "$TRIGGERS"; then
    exit 0
fi

# Multi-statement-with-cd yield (mirrors branch-guard.sh, issue #101).
CD_COUNT=$(echo "$COMMAND" | { grep -oE '(^|[^[:alnum:]])cd[[:space:]]' 2>/dev/null || true; } | wc -l | tr -d ' ')
if [[ "$CD_COUNT" -gt 0 ]]; then
    case "$COMMAND" in
        *$'\n'*|*';'*|*'||'*) exit 0 ;;
    esac
    if [[ "$CD_COUNT" -gt 1 ]]; then
        exit 0
    fi
fi

if [[ -z "$CWD" ]]; then
    exit 0
fi

# Resolve effective CWD when command starts with cd <path>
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

REPO_ROOT=$(git -C "$EFFECTIVE_CWD" rev-parse --show-toplevel 2>/dev/null || echo "")
if [[ -z "$REPO_ROOT" ]]; then
    exit 0
fi

# --- Check for PROJECT.md with testing: section ---
# Look for the repo's own PROJECT.md or its identity-matched project overlay.
# Other consumers' declarations do not apply to this repository. If none declares testing,
# exit 0 — this project doesn't demand test evidence.
HAS_TESTING=false
WORKSPACE_ROOT="${CRAFT_AGENT_WORKSPACE:-${CRAFT_WORKSPACE_ROOT:-$REPO_ROOT}}"
RESOLVE_TG="$(cd "$HOOK_DIR/../lib" && pwd)/resolve-think-gate.py"

find_testing_section() {
    local manifest="$1"
    if [[ -f "$manifest" ]]; then
        if grep -q '^testing:' "$manifest" 2>/dev/null || \
           grep -q '^  testing:' "$manifest" 2>/dev/null; then
            return 0
        fi
    fi
    return 1
}

# Check repo-root PROJECT.md
if find_testing_section "$REPO_ROOT/PROJECT.md"; then
    HAS_TESTING=true
fi

# No declaration candidates means no testing opt-in and no resolver dependency.
HAS_PROJECT_DESCRIPTORS=false
for candidate in "$WORKSPACE_ROOT"/projects/*/PROJECT.md "$REPO_ROOT"/projects/*/PROJECT.md; do
    if [[ -f "$candidate" ]]; then
        HAS_PROJECT_DESCRIPTORS=true
        break
    fi
done
# Consult only the descriptor selected for the target's repository identity.
if [[ "$HAS_TESTING" = "false" && "$HAS_PROJECT_DESCRIPTORS" = "true" ]]; then
    if ! PROJECT_MANIFEST=$(python3 "$RESOLVE_TG" --workspace "$WORKSPACE_ROOT" --repo-root "$REPO_ROOT" --project-manifest); then
        echo "BLOCKED: test-guard cannot resolve this repository's testing declaration." >&2
        exit 2
    fi
    if [[ -n "$PROJECT_MANIFEST" ]] && find_testing_section "$PROJECT_MANIFEST"; then
        HAS_TESTING=true
    fi
fi

if [[ "$HAS_TESTING" = "false" ]]; then
    exit 0
fi

# --- Check for [run-skip: ...] override in latest commit ---
# Structured override with evidence chain: accepted per writing-rules:4.
# Bare override without evidence: blocked. Ref: #579.
LATEST_MSG=$(git -C "$EFFECTIVE_CWD" log -1 --format=%B 2>/dev/null || echo "")
if echo "$LATEST_MSG" | grep -qE '\[run-skip:[[:space:]]+Reason:[^]]+;[[:space:]]*Evidence:[^]]+;[[:space:]]*Falsification:[^]]+\]'; then
    echo "WARNING: test-guard: [run-skip] override with evidence chain found in latest commit." >&2
    echo "Test evidence verification skipped per structured override." >&2
    exit 0
fi
if echo "$LATEST_MSG" | grep -qE '\[run-skip(\]|:[[:space:]]*\]|:[[:space:]]+[^R])'; then
    cat >&2 <<HOOKEOF
BLOCKED: '[run-skip]' override now requires evidence chain.

Per writing-rules:4, every "this doesn't apply" claim requires the
evidence chain. Replace bare '[run-skip: reason]' with:

  [run-skip: Reason: <falsifiable why tests aren't needed>;
             Evidence: <observable supporting the claim>;
             Falsification: <what would prove tests ARE needed>]

If the override doesn't fit that shape, this push needs test evidence.
Ref: #579
HOOKEOF
    exit 2
fi

# --- Determine touched source files FIRST (before requiring the signal file) ---
# The test-gate.json existence requirement applies ONLY when the push actually
# touches source. A docs/config/test-only push must not be blocked for lacking a
# signal file. (Previously the existence check ran before diff inspection, so
# every push without test-gate.json blocked once testing: was declared — even
# docs-only pushes that touch no source and need no evidence.)
#
# Merge base against the repo's integration branch. Try develop, then main,
# then master, then the remote's resolved default branch — so the hook works
# on main-default AND master-default repos (e.g. business-backend uses master
# with no main/develop, where the old develop||main chain yielded and skipped
# enforcement entirely).
DEFAULT_REF=$(git -C "$EFFECTIVE_CWD" symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null || echo "")
MERGE_BASE=""
for ref in origin/develop origin/main origin/master "$DEFAULT_REF"; do
    [[ -z "$ref" ]] && continue
    MB=$(git -C "$EFFECTIVE_CWD" merge-base HEAD "$ref" 2>/dev/null || echo "")
    if [[ -n "$MB" ]]; then MERGE_BASE="$MB"; break; fi
done

if [[ -z "$MERGE_BASE" ]]; then
    echo "WARNING: test-guard: cannot determine merge base. Yielding." >&2
    exit 0
fi

# NUL-delimited Git paths stay in Python; JSON keeps quotes/newlines literal.
EVIDENCE_TOOL="$HOOK_DIR/../lib/test-evidence.py"
if ! SOURCE_FILES=$(python3 "$EVIDENCE_TOOL" sources --repo "$REPO_ROOT" --base "$MERGE_BASE"); then
    echo "BLOCKED: could not determine exact touched source files; repair the evidence helper." >&2
    exit 2
fi
if [[ "$SOURCE_FILES" == "[]" ]]; then
    exit 0
fi

# --- Source files ARE touched: now require the test-gate.json signal file ---
# Bound sessions require task evidence. Genuinely unbound native Git retains
# the resolver's content-checked root receipt; invalid bindings cannot use it.
SIGNAL_FILE=""
# The installed guard keeps an enrolled worktree's session evidence outside the
# worktree. Read the same folder here, or the two hook sets disagree (#1382).
ENROLLED_WORKSPACE="$HOOK_DIR/../lib/enrolled-workspace.py"
GATE_WORKSPACE=$(python3 "$ENROLLED_WORKSPACE" "$REPO_ROOT")
[[ -n "$GATE_WORKSPACE" ]] || GATE_WORKSPACE="$WORKSPACE_ROOT"
if [[ -f "$RESOLVE_TG" ]]; then
    SIGNAL_FILE=$(python3 "$RESOLVE_TG" --workspace "$GATE_WORKSPACE" --repo-root "$REPO_ROOT" --gate-name test-gate | python3 -c "import json,sys; r=json.load(sys.stdin); print(r['path'] if r else '')" 2>/dev/null || true)
fi

if [[ -z "$SIGNAL_FILE" ]]; then
    cat >&2 <<EOF
BLOCKED: This push touches source files in a project that declares testing:
in PROJECT.md, but no test-gate.json was found.

The test-guard hook requires test evidence before pushing source changes. Run
affected tests via [skill:commit] step 4, which writes test-gate.json after
tests pass.

If tests are genuinely inapplicable, add the structured override to the
commit message body. The bare form is blocked; see #579:

  [run-skip: Reason: <why tests aren't needed>;
             Evidence: <observable supporting the claim>;
             Falsification: <what would prove tests ARE needed>]

See [skill:testing-frameworks] and [rule:testing-frameworks] for details.
Ref: #386
EOF
    exit 2
fi

# Strict helper validates exact paths, success and current source content.
# No receipt/source value is interpolated into executable Python text.
python3 "$EVIDENCE_TOOL" check --repo "$REPO_ROOT" --base "$MERGE_BASE" --receipt "$SIGNAL_FILE" || {
    cat >&2 <<'EOF'
BLOCKED: Test evidence is missing, unsuccessful or stale for touched source files.
Rerun affected tests with hooks/lib/test-evidence.py record (see [skill:commit]).
For a compatibility report only, use test-evidence.py check --report-only;
that report does not authorize this push or upgrade a legacy receipt.
EOF
    exit 2
}

exit 0
