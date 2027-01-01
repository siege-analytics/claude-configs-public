#!/usr/bin/env bash
# Mechanical scanner for AI-fingerprint rules across the per-act rule files.
# Prose-side (this file, regex): writing-prose:1-4 (broader Unicode class),
# writing-code:2 (history references in code comments), writing-tests:3
# (skip messages must be actionable), writing-claims:2 (countable claims
# need Verified-by trailer), rule-citation Rule-executed evidence (#282).
# Code-side (delegated to scan_ast.py, AST): writing-code:4 (Django ORM
# kwargs, same-file), writing-code:7 (silent swallow), writing-code:8
# (optional-import callsite guards), writing-code:9 (silently-dropped
# params, scoped visitor), writing-code:15 (unbounded blocking I/O,
# incl. Popen chains + Session/Client instance methods + invalid literal
# timeouts), writing-tests:1 (tests that cannot fail: no assertion, always-true
# assertion, patched subject; changed tests only), writing-tests:5 (untested named
# exception handlers, cross-file, incl. except* PEP 654), writing-releases:3 (deprecation msg format).
# Not mechanized (judgment-bound): writing-code:1/3/5/6, writing-tests:2/4, whether a
# writing-tests:1 assertion is strong enough,
# writing-claims:1/3, writing-releases:1/2.
# Selects index/PR objects or working-tree input based on flags.
# Reports violations as <file>:<line>:<rule>:<excerpt>. Exit 0 clean, 1 findings,
# 2 usage/input/configuration/process errors (incomplete scan).
#
# Usage:
#   scan.sh                       # scan staged diff (git diff --cached)
#   scan.sh --pr <number>         # scan a GitHub PR (requires gh)
#   scan.sh --working             # scan working-tree diff (git diff)
#   scan.sh --changed-tests <base> # only writing-tests:1, on tests HEAD changes since <base>
#   scan.sh --message <text>      # scan a commit/PR message body for writing-prose / writing-claims violations
#   scan.sh --message-file <path> # scan a commit/PR message body from a file
#   scan.sh --commit-message-file <path> # scan full commit message; line 1 subject is exempt
#
# Modifiers (combine with any mode):
#   --ignore <glob>               # skip files matching this glob (repeatable). For ad-hoc and
#                                 # inspection use; production gates (commit, code-review) do
#                                 # NOT pass --ignore. The narrow legitimate use is scanning
#                                 # the scanner's own definition files, which contain the rule
#                                 # source, regex, and worked examples by design.
#
# Coverage (as of Round 4, 2026-09-07): see the top-of-file docstring
# above for the authoritative list. Coverage note is also stored at the
# COVERAGE_NOTE variable near the exit block.

set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

EM_DASH=$'\xe2\x80\x94'   # U+2014
EN_DASH=$'\xe2\x80\x93'   # U+2013
# writing-prose:1 v2.2.0 broader AI-typographic Unicode class.
ARROW_R=$'\xe2\x86\x92'           # U+2192 right
ARROW_L=$'\xe2\x86\x90'           # U+2190 left
ARROW_R_DBL=$'\xe2\x87\x92'       # U+21D2 right-double
ARROW_L_DBL=$'\xe2\x87\x90'       # U+21D0 left-double
CURLY_SQUOTE_L=$'\xe2\x80\x98'    # U+2018
CURLY_SQUOTE_R=$'\xe2\x80\x99'    # U+2019
CURLY_DQUOTE_L=$'\xe2\x80\x9c'    # U+201C
CURLY_DQUOTE_R=$'\xe2\x80\x9d'    # U+201D
ELLIPSIS=$'\xe2\x80\xa6'          # U+2026
MIDDLE_DOT=$'\xc2\xb7'            # U+00B7
BULLET=$'\xe2\x80\xa2'            # U+2022
NBSP=$'\xc2\xa0'                  # U+00A0 (path-whitelisted in templates/ and i18n/)

# Path-based whitelist for U+00A0 (legitimate in HTML email templates and i18n string tables).
nbsp_whitelisted() {
    local file="$1"
    [[ "$file" == templates/* || "$file" == */templates/* || "$file" == i18n/* || "$file" == */i18n/* ]]
}

# Helper: check a content string for every typographic Unicode char and emit per-class violations.
# Args: file line_no content
check_typographic() {
    local file="$1" line_no="$2" content="$3" count i
    # Per-class checks. Each char class emits a distinct rule ID so the fixer
    # knows the substitution to apply without re-reading the line.
    for pair in \
        "$EM_DASH:em-dash" \
        "$EN_DASH:en-dash" \
        "$ARROW_R:arrow-right" \
        "$ARROW_L:arrow-left" \
        "$ARROW_R_DBL:arrow-right-double" \
        "$ARROW_L_DBL:arrow-left-double" \
        "$CURLY_SQUOTE_L:curly-squote-left" \
        "$CURLY_SQUOTE_R:curly-squote-right" \
        "$CURLY_DQUOTE_L:curly-dquote-left" \
        "$CURLY_DQUOTE_R:curly-dquote-right" \
        "$ELLIPSIS:ellipsis" \
        "$MIDDLE_DOT:middle-dot" \
        "$BULLET:bullet"; do
        local ch="${pair%:*}" id="${pair##*:}"
        count=$(grep -o -- "$ch" <<< "$content" | wc -l | tr -d ' ')
        for ((i = 0; i < count; i++)); do
            emit "$file" "$line_no" "writing-prose-1-${id}" "$content"
        done
    done
    # NBSP with path-based whitelist.
    if ! nbsp_whitelisted "$file"; then
        count=$(grep -o -- "$NBSP" <<< "$content" | wc -l | tr -d ' ')
        for ((i = 0; i < count; i++)); do
            emit "$file" "$line_no" "writing-prose-1-nbsp" "$content"
        done
    fi
}

ADVERBS_RE='\b(deliberately|intentionally|explicitly|fundamentally|essentially|crucially|notably)\b'
HISTORY_RE='\b(PR #[0-9]+|Sprint [A-Za-z0-9]+|v[0-9]+\.[0-9]+\.[0-9]+ (hardening|follow-up|fix)|issue #[0-9]+|ticket [A-Z]+-[0-9]+)\b'
WHY_BLOCK_RE='^[[:space:]]*(\*\*|##+ )?(Why|How to apply)[:\*]'
# writing-claims:2 / :3: countable-claim and completeness trigger phrases. Conservative on first roll-out.
COUNTABLE_RE='\b(all [0-9]+|all [a-z]+ engines?|all [a-z]+ connectors?|all call sites?|every (call site|engine|caller|connector)|no remaining|fully covers|completes the [a-z]+ surface)\b'
# writing-claims:2 / :3: required Verified-by trailer when a countable claim is present.
VERIFIED_BY_RE='^[[:space:]]*Verified-by:[[:space:]]+'
RULE_ID_RE='\b(writing-(prose|code|tests|claims|releases|rules)|verify-before-execute|definition-of-done|ticket-lifecycle|environment-preflight|output|data-trust|siege-utilities|session-coordination|work-item-ownership|authoring-against-state):[0-9]+\b'
RULE_EXECUTED_RE='^[[:space:]]*Rule-executed:[[:space:]]+((writing-(prose|code|tests|claims|releases|rules)|verify-before-execute|definition-of-done|ticket-lifecycle|environment-preflight|output|data-trust|siege-utilities|session-coordination|work-item-ownership|authoring-against-state):[0-9]+)[[:space:]]+[^[:space:]]+'
# writing-tests:3: actionable-skip-message verbs. Heuristic; tune over time.
SKIP_VERBS_RE='\b(install|set|configure|run|enable|start|provide|export)\b'
# writing-tests:3: a skip message is matched against pytest.skip / pytest.xfail / unittest skip.
SKIP_CALL_RE='(pytest\.skip|pytest\.xfail|@pytest\.mark\.skipif|self\.skipTest|unittest\.skip)\([^)]*'

violations=0
declare -a IGNORE_GLOBS=()

is_ignored() {
    local file="$1" pat
    # Defensive expansion: empty array under `set -u` on bash 3.2 (macOS default)
    # would error on `${IGNORE_GLOBS[@]}` directly.
    if (( ${#IGNORE_GLOBS[@]} == 0 )); then
        return 1
    fi
    for pat in "${IGNORE_GLOBS[@]}"; do
        # shellcheck disable=SC2053
        if [[ "$file" == $pat ]]; then
            return 0
        fi
    done
    return 1
}

emit() {
    local file="$1" line="$2" rule="$3" excerpt="$4"
    if is_ignored "$file"; then
        return
    fi
    printf '%s:%s:%s: %s\n' "$file" "$line" "$rule" "$excerpt"
    violations=$((violations + 1))
}

# Capture match streams without loop process substitutions. Stock macOS Bash
# retains those descriptors until the enclosing function returns on large diffs.
match_lines() {
    local matches status
    matches=$(grep "$@")
    status=$?
    if (( status > 1 )); then
        echo "scan incomplete: lexical matcher failed (exit $status)" >&2
        return 2
    fi
    [[ -z "$matches" ]] || printf '%s\n' "$matches"
    return 0
}

# --- Diff scanner: reads unified diff from a process substitution (NOT a pipe).
# Caller MUST invoke as: scan_diff_stdin < <(git diff ...) so the violations
# counter survives. A bare pipeline puts the while loop in a subshell and
# loses the counter.
scan_diff_stdin() {
    local current_file="" line_no=0
    while IFS= read -r line || [[ -n "$line" ]]; do
        if [[ "$line" =~ ^\+\+\+\ b/(.+)$ ]]; then
            current_file="${BASH_REMATCH[1]}"
            line_no=0
            continue
        fi
        if [[ "$line" =~ ^@@\ -[0-9,]+\ \+([0-9]+) ]]; then
            line_no="${BASH_REMATCH[1]}"
            continue
        fi
        # Only consider added lines (skip the +++ header handled above).
        if [[ "$line" == +* && "$line" != +++* ]]; then
            local content="${line:1}"
            if is_ignored "$current_file"; then
                line_no=$((line_no + 1))
                continue
            fi

            # writing-prose:1: AI-typographic Unicode characters (every match per line, per class).
            check_typographic "$current_file" "$line_no" "$content"

            # writing-prose:3: every banned-adverb match on the line.
            local matches
            matches=$(match_lines -oiE "$ADVERBS_RE" <<< "$content") || return 2
            while IFS= read -r adverb; do
                [[ -n "$adverb" ]] && emit "$current_file" "$line_no" "writing-prose-3-adverb($adverb)" "$content"
            done <<< "$matches"

            # writing-code:2: history references in code comments (heuristic: line begins with # or //).
            if [[ "$content" =~ ^[[:space:]]*(#|//)[^!] ]]; then
                matches=$(match_lines -oE "$HISTORY_RE" <<< "$content") || return 2
                while IFS= read -r ref; do
                    [[ -n "$ref" ]] && emit "$current_file" "$line_no" "writing-code-2-history-ref($ref)" "$content"
                done <<< "$matches"
            fi

            # writing-tests:3: pytest.skip / xfail / skipif / skipTest must name the remediation.
            # Heuristic: extract the call's argument string and check for an actionable
            # verb plus an identifier-shaped token. False positives expected; tune via
            # observed friction.
            if [[ "$current_file" == *.py ]]; then
                local skip_arg
                skip_arg=$(grep -oE "$SKIP_CALL_RE" <<< "$content" | head -1)
                if [[ -n "$skip_arg" ]]; then
                    local skip_msg
                    skip_msg=$(echo "$skip_arg" | sed -E 's/^[^(]+\([^"'\'']*["'\'']?//; s/["'\'']?[[:space:]]*$//')
                    if [[ -n "$skip_msg" ]]; then
                        local has_verb has_id
                        has_verb=$(echo "$skip_msg" | grep -oiE "$SKIP_VERBS_RE" | head -1)
                        # An identifier-shaped token: env var (UPPER), command name, package name, file path.
                        has_id=$(echo "$skip_msg" | grep -oE '([A-Z][A-Z0-9_]+|[a-z][a-z0-9_-]*\.(py|sh|md)|/[a-z]|[a-z][a-z0-9_-]+/)' | head -1)
                        if [[ -z "$has_verb" || -z "$has_id" ]]; then
                            emit "$current_file" "$line_no" "writing-tests-3-skip-not-actionable" "$content"
                        fi
                    fi
                fi
            fi

            # siege-utilities SU-4: run_comprehensive_test() dispatches the whole
            # pytest suite; calling it from inside a test re-enters the suite
            # (explosive recursion). Flag any call under a tests/ directory in a
            # test_*.py file. Comment-stripped so a comment mentioning the symbol
            # does not false-positive. Non-test / non-siege code is untouched.
            case "/$current_file" in
                */tests/*)
                    tt_base="${current_file##*/}"
                    if [[ "$tt_base" == test_*.py ]]; then
                        tt_code="${content%%#*}"
                        if grep -qE 'run_comprehensive_test[[:space:]]*\(' <<< "$tt_code"; then
                            emit "$current_file" "$line_no" "siege-utilities-SU4-suite-runner-in-test" "$content"
                        fi
                    fi
                    ;;
            esac

            line_no=$((line_no + 1))
            continue
        fi
        # Context lines advance the new-side line counter.
        if [[ "$line" == " "* ]]; then
            line_no=$((line_no + 1))
        fi
    done
}

# --- Message scanner: reads a commit/PR message body from stdin or a file.
# Caller MUST invoke as scan_message_stdin "<file>" [full] < "<file>" (or process sub).
# Default mode treats input as body-only and scans line 1. The optional `full`
# mode treats line 1 as a commit subject and skips the conventional blank
# separator on line 2; hooks that pass `git log --pretty=%B` use that mode.
scan_message_stdin() {
    local virtual_file="${1:-<message>}" message_shape="${2:-body}" line_no=0 line
    # writing-claims:2 / :3 need a pass over the whole message: collect countable-claim lines,
    # then check whether the message contains a Verified-by: trailer. If claims
    # are present without the trailer, each claim line gets a writing-claims:2 / :3 violation.
    local has_verified_by=0
    local executed_rule_ids=" "
    declare -a claim_lines=()
    declare -a claim_excerpts=()
    declare -a rule_citation_lines=()
    declare -a rule_citation_excerpts=()
    declare -a rule_citation_ids=()
    declare -a message_lines=()

    while IFS= read -r line || [[ -n "$line" ]]; do
        message_lines+=("$line")
    done

    local idx start_idx=0
    if [[ "$message_shape" == "full" ]]; then
        start_idx=1
        if (( ${#message_lines[@]} >= 2 )) && [[ -z "${message_lines[1]}" ]]; then
            start_idx=2
        fi
    fi

    for (( idx = start_idx; idx < ${#message_lines[@]}; idx++ )); do
        line="${message_lines[$idx]}"
        line_no=$((idx + 1))

        # writing-claims:2 / :3 trailer detection (any line in body counts).
        if [[ "$line" =~ ^[[:space:]]*Verified-by:[[:space:]]+ ]]; then
            has_verified_by=1
        fi

        # Rule-citation execution guard (#282): citation is not compliance.
        if grep -qE "$RULE_EXECUTED_RE" <<< "$line"; then
            executed_id=$(sed -E 's/^[[:space:]]*Rule-executed:[[:space:]]+([^[:space:]]+).*/\1/' <<< "$line")
            [[ -n "$executed_id" ]] && executed_rule_ids+="$executed_id "
        fi
        local matches
        matches=$(match_lines -oE "$RULE_ID_RE" <<< "$line") || return 2
        while IFS= read -r cited_id; do
            if [[ -n "$cited_id" ]]; then
                rule_citation_lines+=("$line_no")
                rule_citation_excerpts+=("$line")
                rule_citation_ids+=("$cited_id")
            fi
        done <<< "$matches"

        # writing-claims:2 / :3 claim detection (collect for end-of-message decision).
        if grep -qiE "$COUNTABLE_RE" <<< "$line"; then
            claim_lines+=("$line_no")
            claim_excerpts+=("$line")
        fi

        # writing-prose:1: AI-typographic Unicode characters anywhere in the message.
        check_typographic "$virtual_file" "$line_no" "$line"

        # writing-prose:2: structured rationale blocks.
        if grep -qE "$WHY_BLOCK_RE" <<< "$line"; then
            emit "$virtual_file" "$line_no" "writing-prose-2-structured-rationale" "$line"
        fi

        # writing-prose:3: every adverb match.
        matches=$(match_lines -oiE "$ADVERBS_RE" <<< "$line") || return 2
        while IFS= read -r adverb; do
            [[ -n "$adverb" ]] && emit "$virtual_file" "$line_no" "writing-prose-3-adverb($adverb)" "$line"
        done <<< "$matches"

        # writing-prose:4: bullets in commit body.
        if [[ "$line" =~ ^[[:space:]]*[-*\+][[:space:]] ]]; then
            emit "$virtual_file" "$line_no" "writing-prose-4-bullet" "$line"
        fi

        # writing-prose:4: section headers in commit body.
        if [[ "$line" =~ ^##+\  ]]; then
            emit "$virtual_file" "$line_no" "writing-prose-4-header" "$line"
        fi
    done

    # Rule-citation execution guard (#282): each cited rule ID needs a matching executed-artifact pointer.
    if (( ${#rule_citation_lines[@]} > 0 )); then
        local j cited
        for (( j = 0; j < ${#rule_citation_lines[@]}; j++ )); do
            cited="${rule_citation_ids[$j]}"
            if [[ "$executed_rule_ids" != *" $cited "* ]]; then
                emit "$virtual_file" "${rule_citation_lines[$j]}" "writing-claims-rule-citation-no-rule-executed($cited)" "${rule_citation_excerpts[$j]}"
            fi
        done
    fi

    # writing-claims:2 / :3 end-of-message decision: claims present without a Verified-by trailer.
    if (( ${#claim_lines[@]} > 0 && has_verified_by == 0 )); then
        local i
        for (( i = 0; i < ${#claim_lines[@]}; i++ )); do
            emit "$virtual_file" "${claim_lines[$i]}" "writing-claims-2-countable-claim-no-verified-by" "${claim_excerpts[$i]}"
        done
    fi
}

# --- Argument dispatch.
mode="staged"
arg=""

while (( $# > 0 )); do
    case "$1" in
        --pr)
            mode="pr"
            arg="${2:?--pr requires a PR number}"
            shift 2
            ;;
        --working)
            mode="working"
            shift
            ;;
        --changed-tests)
            mode="range"
            arg="${2:?--changed-tests requires a base revision}"
            shift 2
            ;;
        --message)
            mode="message-inline"
            arg="${2:?--message requires text}"
            shift 2
            ;;
        --message-file)
            mode="message-file"
            arg="${2:?--message-file requires a path}"
            shift 2
            ;;
        --commit-message-file)
            mode="commit-message-file"
            arg="${2:?--commit-message-file requires a path}"
            shift 2
            ;;
        --ignore)
            IGNORE_GLOBS+=("${2:?--ignore requires a glob}")
            shift 2
            ;;
        -h|--help)
            sed -n '2,37p' "$0"
            exit 0
            ;;
        *)
            echo "unknown argument: $1" >&2
            exit 2
            ;;
    esac
done

case "$mode" in
    staged|working|pr|range)
        if ! command -v python3 >/dev/null 2>&1; then
            echo "scan-source-error: python3 is required; scan incomplete" >&2
            exit 2
        fi
        snapshot_tmp=$(mktemp -d) || exit 2
        trap 'rm -rf "$snapshot_tmp"' EXIT
        snapshot="$snapshot_tmp/selection"
        if ! python3 -I -B "$SCRIPT_DIR/scan_snapshot.py" --mode "$mode" --pr "$arg" --base "$arg" --output "$snapshot"; then
            echo "scan incomplete: source selection failed" >&2
            exit 2
        fi
        if [[ -n "${SCANNER_SELECTION_OUTPUT:-}" ]]; then
            cp "$snapshot/selection.json" "$SCANNER_SELECTION_OUTPUT" || exit 2
        fi
        # Inherited tests must not block unrelated work, so writing-tests:1
        # reports only tests that this diff touches.
        ast_args=(--changed-diff "$snapshot/python-diff")
        if [[ "$mode" == "range" ]]; then
            ast_args+=(--hollow-tests-only)
        else
            scan_diff_stdin < "$snapshot/diff" || exit 2
        fi
        : > "$snapshot/selected-python-paths"
        while IFS= read -r -d '' f; do
            is_ignored "$f" && continue
            printf '%s\0' "$f" >> "$snapshot/selected-python-paths"
        done < "$snapshot/python-paths"
        # Related tests and scanner config share the selected source tree. Only
        # the trusted scanner is executed; selected Python is parsed as data.
        if [[ -f "$snapshot/source/.claude/scanner-config.toml" ]]; then
            ast_out=$(cd "$snapshot/source" && python3 -I -B "$SCRIPT_DIR/scan_ast.py" "${ast_args[@]}" --config .claude/scanner-config.toml --files-from "$snapshot/selected-python-paths" 2>&1)
            ast_status=$?
        else
            ast_out=$(cd "$snapshot/source" && python3 -I -B "$SCRIPT_DIR/scan_ast.py" "${ast_args[@]}" --files-from "$snapshot/selected-python-paths" 2>&1)
            ast_status=$?
        fi
        [[ -n "$ast_out" ]] && printf '%s\n' "$ast_out"
        ast_n=$(printf '%s\n' "$ast_out" | grep -cE ':writing-(code-(4|7|8|9|15)|tests-(1|5)|releases-3)' || true)
        if [[ "$ast_status" -gt 1 ]] || { [[ "$ast_status" -eq 1 ]] && [[ "$ast_n" -eq 0 ]]; }; then
            echo "scan incomplete: AST scanner failed (exit $ast_status)" >&2
            exit 2
        fi
        violations=$((violations + ast_n))
        ;;
    message-inline)
        scan_message_stdin "<inline-message>" <<< "$arg" || exit 2
        ;;
    message-file)
        if [[ ! -f "$arg" || ! -r "$arg" ]]; then
            echo "scan-input-error: message file is missing or unreadable: $arg" >&2
            exit 2
        fi
        scan_message_stdin "$arg" < "$arg" || exit 2
        ;;
    commit-message-file)
        if [[ ! -f "$arg" || ! -r "$arg" ]]; then
            echo "scan-input-error: commit message file is missing or unreadable: $arg" >&2
            exit 2
        fi
        scan_message_stdin "$arg" full < "$arg" || exit 2
        ;;
esac

COVERAGE_NOTE='scanned: writing-prose:1-4 (stylistic; broader Unicode class), writing-code:2 (history references in code comments), writing-code:4 (Django ORM kwarg validation, same-file models; AST), writing-code:7 (silent error swallowing; AST), writing-code:8 (optional-import callsite guards; AST), writing-code:9 (silently-dropped parameters; AST scoped visitor), writing-code:15 (unbounded blocking I/O; AST, incl. Popen chains, Session/Client instance methods, invalid literal timeouts), writing-tests:1 (changed Python tests that cannot fail: no assertion, always-true assertion, patched subject; AST), writing-tests:3 (skip messages must be actionable), writing-tests:5 (untested named exception handlers, cross-file; AST), writing-claims:2 (countable claims need Verified-by trailer), rule citations in messages require Rule-executed evidence (#282), writing-releases:3 (deprecation messages need version+removal-keyword anchors; AST). Not mechanized (judgment-bound): writing-code:1/3/5/6, writing-tests:2/4, writing-tests:1 assertion strength, writing-claims:1/3, writing-releases:1/2.'

if [[ "$mode" == "range" ]]; then
    COVERAGE_NOTE='scanned: writing-tests:1 only (changed Python tests that cannot fail: no assertion, always-true assertion, patched subject). No other rule ran.'
fi

if (( violations > 0 )); then
    # Summary to stderr to avoid bash 3.2 SIGSEGV on stdout buffer flush
    # at exit time when many violations are buffered.
    echo >&2
    echo "$COVERAGE_NOTE" >&2
    echo "violations: $violations" >&2
    exit 1
fi

echo "clean. $COVERAGE_NOTE"
exit 0
