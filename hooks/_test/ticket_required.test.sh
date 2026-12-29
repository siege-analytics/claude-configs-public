#!/bin/bash
# Test: hooks/git/ticket-required.sh
#
# Exercises platform-agnostic ticket enforcement at PreToolUse on
# git commit. Blocks commits without a ticket reference, accepts
# GitHub, GitLab, Jira, URL, and [task: ...] formats.
#
# Ref: claude-configs-public#320

set -uo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_ROOT=$(cd "$SCRIPT_DIR/../.." && pwd)
HOOK="$REPO_ROOT/hooks/git/ticket-required.sh"

# shellcheck source=./run_scenarios.sh
source "$SCRIPT_DIR/run_scenarios.sh"

export GIT_CONFIG_GLOBAL=/dev/null
export GIT_CONFIG_NOSYSTEM=1
TMP=$(mktemp -d)
trap 'chmod -R u+rwX "$TMP" 2>/dev/null || true; rm -rf "$TMP"' EXIT
FIXTURE="$TMP/repo with spaces"
mkdir -p "$FIXTURE/message-dir"
git -C "$FIXTURE" init -q
git -C "$FIXTURE" remote add origin git@github.com:siege-analytics/ticket-fixture.git
printf 'file subject\n\nRefs: #994\n' > "$FIXTURE/ticketed message.txt"
printf 'file subject without reference\n' > "$FIXTURE/no-ticket.txt"
printf 'filename token is incidental\n' > "$FIXTURE/incidental-#994.txt"
printf 'quoted operator path\n\nRefs: #994\n' > "$FIXTURE/ticketed;message.txt"
printf 'quoted operator path without reference\n' > "$FIXTURE/no-ticket;message.txt"
printf 'subject only\n\n# ------------------------ >8 ------------------------\nRefs: #994\n' > "$FIXTURE/scissors-after.txt"
printf 'subject\n\nRefs: #994\n\n# ------------------------ >8 ------------------------\nignored\n' > "$FIXTURE/scissors-before.txt"
printf 'unreadable Refs: #994\n' > "$FIXTURE/unreadable.txt"
chmod 000 "$FIXTURE/unreadable.txt"
mkfifo "$FIXTURE/message-fifo"

# Unresolvable message shapes block only for a selected Task (#1913). The
# scenarios below assert that strict path; the unbound section at the end
# covers a session with no Task. Ambient session identity must not decide.
for _var in $(env | grep -oE '^(CRAFT_[A-Z_]*|CLAUDE_SESSION[A-Z_]*|CLAUDE_CODE_SESSION[A-Z_]*|CLAUDE_SIGNAL[A-Z_]*|SESSION_ID)=' | tr -d '='); do
    unset "$_var"
done
export CCP_TASK_ID='siege-analytics/ticket-fixture#994'

make_payload() {
    local command="$1"
    local cwd="${2:-$FIXTURE}"
    jq -n --arg cmd "$command" --arg cwd "$cwd" \
        '{"cwd":$cwd,"tool_input":{"command":$cmd,"cwd":$cwd}}'
}

make_top_level_cwd_payload() {
    local command="$1"
    local cwd="${2:-$FIXTURE}"
    jq -n --arg cmd "$command" --arg cwd "$cwd" \
        '{"cwd":$cwd,"tool_input":{"command":$cmd}}'
}

MULTILINE_TICKETED=$(cat <<'COMMAND'
git commit --allow-empty -m 'subject

Refs: #994'
COMMAND
)
MULTILINE_TICKETLESS_AUTHOR=$(cat <<'COMMAND'
git commit --allow-empty -m 'subject

body' --author='Refs: #994 <test@example.com>'
COMMAND
)
BACKTICK_TICKETLESS_AUTHOR=$(cat <<'COMMAND'
git commit --allow-empty -m 'use `ls` here' --author='Refs: #994 <test@example.com>'
COMMAND
)
DOLLAR_PAREN_TICKETLESS_AUTHOR=$(cat <<'COMMAND'
git commit --allow-empty -m 'cost $(x)' --author='Refs: #994 <test@example.com>'
COMMAND
)
DOLLAR_TICKETLESS_AUTHOR=$(cat <<'COMMAND'
git commit --allow-empty -m 'price $5' --author='Refs: #994 <test@example.com>'
COMMAND
)
BACKSLASH_TICKETLESS_AUTHOR=$(cat <<'COMMAND'
git commit --allow-empty -m 'C:\temp' --author='Refs: #994 <test@example.com>'
COMMAND
)
DOUBLE_EXPANSION_TICKETLESS_AUTHOR=$(cat <<'COMMAND'
git commit --allow-empty -m "home $HOME" --author='Refs: #994 <test@example.com>'
COMMAND
)
HEREDOC_TICKETED=$(cat <<'COMMAND'
git commit --allow-empty -m "$(cat <<'EOF'
subject

Refs: #994
EOF
)"
COMMAND
)
HEREDOC_TICKETLESS_AUTHOR=$(cat <<'COMMAND'
git commit --allow-empty -m "$(cat <<'EOF'
subject only
EOF
)" --author='Refs: #994 <test@example.com>'
COMMAND
)
HEREDOC_EOF_MENTION_TICKETED=$(cat <<'COMMAND'
git commit --allow-empty -m "$(cat <<'EOF'
subject

This body mentions EOF without ending it.
Refs: #994
EOF
)"
COMMAND
)
HEREDOC_EOF_MENTION_TICKETLESS=$(cat <<'COMMAND'
git commit --allow-empty -m "$(cat <<'EOF'
subject only mentions EOF inline
EOF
)" --author='Refs: #994 <test@example.com>'
COMMAND
)
HEREDOC_UNQUOTED_TICKETED=$(cat <<'COMMAND'
git commit --allow-empty -m "$(cat <<EOF
subject

Refs: #994
EOF
)"
COMMAND
)
HEREDOC_TAB_TICKETED=$(cat <<'COMMAND'
git commit --allow-empty -m "$(cat <<-'EOF'
	subject
	Refs: #994
	EOF
)"
COMMAND
)
HEREDOC_TAB_TICKETLESS=$(cat <<'COMMAND'
git commit --allow-empty -m "$(cat <<-'EOF'
	subject only
	EOF
)" --author='Refs: #994 <test@example.com>'
COMMAND
)
HEREDOC_FIRST_TERMINATOR=$(cat <<'COMMAND'
git commit --allow-empty -m "$(cat <<'EOF'
subject only
EOF
Refs: #994
EOF
)"
COMMAND
)
HEREDOC_FIRST_TERMINATOR_TRUE=$(cat <<'COMMAND'
git commit --allow-empty -m "$(cat <<'EOF'
subject only
EOF
true Refs: #994
EOF
)"
COMMAND
)
HEREDOC_INDENTED_DELIMITER=$(cat <<'COMMAND'
git commit --allow-empty -m "$(cat <<'EOF'
subject
  EOF
Refs: #994
EOF
)"
COMMAND
)
IFS= read -r -d '' HEREDOC_SINGLE_QUOTED_DOUBLE_DENY <<'COMMAND' || true
git commit --allow-empty -m '"$(cat <<"EOF"
subject only' # Refs: #994
EOF
)"'
COMMAND
IFS= read -r -d '' HEREDOC_SINGLE_QUOTED_SINGLE_DENY <<'COMMAND' || true
git commit --allow-empty -m '"$(cat <<'EOF'
subject only' # Refs: #994
EOF
)"'
COMMAND
IFS= read -r -d '' HEREDOC_SINGLE_QUOTED_LITERAL_ALLOW <<'COMMAND' || true
git commit --allow-empty -m '"$(cat <<"EOF"
Refs: #994
EOF
)"'
COMMAND

# --- BLOCKS: no ticket reference ---

expect_block "(a) bare commit, no ticket" "$HOOK" \
    "$(make_payload 'git commit -m "fix: typo in readme"')"
expect_block "(b) descriptive message, still no ticket" "$HOOK" \
    "$(make_payload 'git commit -m "refactor: extract helper for boundary lookup"')"
expect_block "(b2) incidental ticket in author does not satisfy -m" "$HOOK" \
    "$(make_payload 'git commit --author="Refs: #994 <test@example.com>" -m "subject only"')"
expect_block "(b2a) incidental ticket in pathspec does not satisfy -m" "$HOOK" \
    "$(make_payload 'git commit -m "subject only" -- path-#994.txt')"
expect_block "(b2b) quoted operator message does not fall back to incidental author" "$HOOK" \
    "$(make_payload 'git commit -m ";" --author="Refs: #994 <test@example.com>"')"
expect_pass "(b2c) quoted operator stays literal in ticketed message" "$HOOK" \
    "$(make_payload 'git commit -m "subject; Refs: #994"')"
expect_block "(b2d) malformed quoted message remains denied" "$HOOK" \
    "$(make_payload 'git commit -m "unterminated')"
expect_pass "(b3) repeated -m paragraphs use effective message" "$HOOK" \
    "$(make_payload 'git commit -m "subject" -m "Refs: #994"')"
expect_pass "(b4) attached -m uses effective message" "$HOOK" \
    "$(make_payload 'git commit -mRefs:#994')"

# --- DIRECT MESSAGE MODEL: literals, heredoc, long forms, and clusters ---

expect_block "(model1) multiline ticketless message ignores incidental author" "$HOOK" \
    "$(make_payload "$MULTILINE_TICKETLESS_AUTHOR")"
expect_pass "(model2) multiline ticketed message stays allowed" "$HOOK" \
    "$(make_payload "$MULTILINE_TICKETED")"
expect_block "(model3) single-quoted backticks ignore incidental author" "$HOOK" \
    "$(make_payload "$BACKTICK_TICKETLESS_AUTHOR")"
expect_block "(model4) single-quoted dollar parens ignore incidental author" "$HOOK" \
    "$(make_payload "$DOLLAR_PAREN_TICKETLESS_AUTHOR")"
expect_block "(model5) single-quoted dollar ignores incidental author" "$HOOK" \
    "$(make_payload "$DOLLAR_TICKETLESS_AUTHOR")"
expect_block "(model6) single-quoted backslash ignores incidental author" "$HOOK" \
    "$(make_payload "$BACKSLASH_TICKETLESS_AUTHOR")"
expect_block_because "(model7) double-quoted expansion fails closed" "$HOOK" \
    "$(make_payload "$DOUBLE_EXPANSION_TICKETLESS_AUTHOR")" \
    "outside the narrow message model"
expect_pass "(model8) canonical quoted-delimiter heredoc resolves ticketed body" "$HOOK" \
    "$(make_payload "$HEREDOC_TICKETED")"
expect_block "(model9) canonical heredoc ticketless body ignores incidental author" "$HOOK" \
    "$(make_payload "$HEREDOC_TICKETLESS_AUTHOR")"
expect_pass "(model10) --message value resolves ticketed message" "$HOOK" \
    "$(make_payload 'git commit --message "Refs: #994"')"
expect_block "(model11) --message value ignores incidental author" "$HOOK" \
    "$(make_payload 'git commit --message "subject only" --author="Refs: #994 <test@example.com>"')"
expect_pass "(model12) --message= resolves ticketed message" "$HOOK" \
    "$(make_payload 'git commit --message="Refs: #994"')"
expect_block "(model13) --message= ignores incidental author" "$HOOK" \
    "$(make_payload 'git commit --message="subject only" --author="Refs: #994 <test@example.com>"')"
expect_pass "(model14) unambiguous --mess= resolves ticketed message" "$HOOK" \
    "$(make_payload 'git commit --mess="Refs: #994"')"
expect_block "(model15) unambiguous --mess= ignores incidental author" "$HOOK" \
    "$(make_payload 'git commit --mess="subject only" --author="Refs: #994 <test@example.com>"')"
expect_pass "(model16) clustered -am resolves ticketed message" "$HOOK" \
    "$(make_payload 'git commit -am "Refs: #994"')"
expect_block "(model17) clustered -am ignores incidental author" "$HOOK" \
    "$(make_payload 'git commit -am "subject only" --author="Refs: #994 <test@example.com>"')"
expect_block_because "(model18) direct commit without modeled source fails closed" "$HOOK" \
    "$(make_payload 'git commit --author="Refs: #994 <test@example.com>"')" \
    "no modeled message source"
expect_pass "(model19) inline EOF mention stays inside quoted heredoc body" "$HOOK" \
    "$(make_payload "$HEREDOC_EOF_MENTION_TICKETED")"
expect_block "(model20) ticketless inline EOF mention ignores incidental author" "$HOOK" \
    "$(make_payload "$HEREDOC_EOF_MENTION_TICKETLESS")"
expect_block_because "(model21) unquoted heredoc delimiter fails closed" "$HOOK" \
    "$(make_payload "$HEREDOC_UNQUOTED_TICKETED")" \
    "unquoted heredoc delimiter"
expect_pass "(model22) quoted tab-stripping heredoc resolves ticketed body" "$HOOK" \
    "$(make_payload "$HEREDOC_TAB_TICKETED")"
expect_block "(model23) quoted tab-stripping ticketless body ignores author" "$HOOK" \
    "$(make_payload "$HEREDOC_TAB_TICKETLESS")"
expect_block_because "(model24) text after first heredoc terminator fails closed" "$HOOK" \
    "$(make_payload "$HEREDOC_FIRST_TERMINATOR")" \
    "text after the first heredoc terminator"
expect_block_because "(model25) command after first heredoc terminator fails closed" "$HOOK" \
    "$(make_payload "$HEREDOC_FIRST_TERMINATOR_TRUE")" \
    "text after the first heredoc terminator"
expect_pass "(model26) space-indented delimiter text remains in ticketed body" "$HOOK" \
    "$(make_payload "$HEREDOC_INDENTED_DELIMITER")"
expect_block "(model27) R20 double-quoted delimiter text inside single quote stays literal" "$HOOK" \
    "$(make_payload "$HEREDOC_SINGLE_QUOTED_DOUBLE_DENY")"
expect_block "(model28) R21 single-quoted delimiter text inside single quote stays literal" "$HOOK" \
    "$(make_payload "$HEREDOC_SINGLE_QUOTED_SINGLE_DENY")"
expect_pass "(model29) single-quoted literal heredoc-like text keeps ticket" "$HOOK" \
    "$(make_payload "$HEREDOC_SINGLE_QUOTED_LITERAL_ALLOW")"

# --- FILE MESSAGE SOURCES: paired allow/deny and fail-closed errors ---

expect_pass "(f1) -F relative ticketed file" "$HOOK" \
    "$(make_payload 'git commit -F "ticketed message.txt"')"
expect_block "(f2) -F relative ticketless file" "$HOOK" \
    "$(make_payload 'git commit -F no-ticket.txt')"
expect_pass "(f3) --file relative ticketed file" "$HOOK" \
    "$(make_payload 'git commit --file "ticketed message.txt"')"
expect_block "(f4) --file relative ticketless file" "$HOOK" \
    "$(make_payload 'git commit --file no-ticket.txt')"
expect_pass "(f5) --file= relative ticketed file" "$HOOK" \
    "$(make_payload 'git commit --file="ticketed message.txt"')"
expect_block "(f6) --file= relative ticketless file" "$HOOK" \
    "$(make_payload 'git commit --file=no-ticket.txt')"
expect_pass "(f7) attached -F relative ticketed file" "$HOOK" \
    "$(make_payload 'git commit -F"ticketed message.txt"')"
expect_block "(f7a) attached -F relative ticketless file" "$HOOK" \
    "$(make_payload 'git commit -Fno-ticket.txt')"
expect_pass "(f7b) quoted operator stays literal in ticketed file path" "$HOOK" \
    "$(make_payload 'git commit -F "ticketed;message.txt"')"
expect_block "(f7c) quoted operator stays literal in ticketless file path" "$HOOK" \
    "$(make_payload 'git commit -F "no-ticket;message.txt"')"
expect_block "(f8) ticket in filename does not satisfy ticketless file" "$HOOK" \
    "$(make_payload 'git commit -F "incidental-#994.txt"')"
expect_pass "(f9) top-level cwd fallback resolves file" "$HOOK" \
    "$(make_top_level_cwd_payload 'git commit -F "ticketed message.txt"')"
expect_block_because "(f10) missing file denies" "$HOOK" \
    "$(make_payload 'git commit -F missing.txt')" \
    "message file is not readable"
expect_block_because "(f10a) quoted operator missing file does not fall back to incidental author" "$HOOK" \
    "$(make_payload 'git commit -F ";" --author="Refs: #994 <test@example.com>"')" \
    "message file is not readable"
expect_block_because "(f11) unreadable file denies" "$HOOK" \
    "$(make_payload 'git commit -F unreadable.txt')" \
    "message file is not readable"
expect_block_because "(f12) directory source denies" "$HOOK" \
    "$(make_payload 'git commit -F message-dir')" \
    "not a regular file"
expect_block_because "(f13) FIFO source denies without reading" "$HOOK" \
    "$(make_payload 'git commit -F message-fifo')" \
    "not a regular file"
expect_block_because "(f14) stdin file source is outside narrow scope" "$HOOK" \
    "$(make_payload 'git commit -F -')" \
    "outside the narrow #994 scope"
expect_block_because "(f15) mixed -m and file source denies" "$HOOK" \
    "$(make_payload 'git commit -m "Refs: #994" -F no-ticket.txt')" \
    "cannot be combined"

# --- COMMENTS, OPTION VALUES, TRAILERS, AND CLEANUP ---

expect_block "(parse1) unquoted comment hides later ticketed -m" "$HOOK" \
    "$(make_payload 'git commit -m "subject only" # -m "Refs: #994"')"
expect_pass "(parse2) quoted hash remains message data" "$HOOK" \
    "$(make_payload 'git commit -m "subject # Refs: #994"')"
expect_block "(parse3) --author value that looks like -m is consumed" "$HOOK" \
    "$(make_payload 'git commit --author "-mRefs: #994 <test@example.com>" -m "subject only"')"
expect_pass "(parse4) consumed --author value does not hide ticketed -m" "$HOOK" \
    "$(make_payload 'git commit --author "Test <test@example.com>" -m "Refs: #994"')"
expect_block "(parse5) --date value that looks like -m is consumed" "$HOOK" \
    "$(make_payload 'git commit --date "-mRefs: #994" -m "subject only"')"
expect_pass "(parse6) consumed --date value does not hide ticketed -m" "$HOOK" \
    "$(make_payload 'git commit --date now -m "Refs: #994"')"
expect_block "(parse7) --pathspec-from-file value that looks like -m is consumed" "$HOOK" \
    "$(make_payload 'git commit --pathspec-from-file "-mRefs: #994" -m "subject only"')"
expect_pass "(parse8) consumed pathspec option does not hide ticketed -m" "$HOOK" \
    "$(make_payload 'git commit --pathspec-from-file paths.txt -m "Refs: #994"')"
expect_block_because "(parse9) -C supplied message fails closed" "$HOOK" \
    "$(make_payload 'git commit -C "Refs: #994"')" \
    "supplies a message this helper cannot model"
expect_block_because "(parse10) -c supplied message fails closed" "$HOOK" \
    "$(make_payload 'git commit -c "Refs: #994"')" \
    "supplies a message this helper cannot model"
expect_block_because "(parse11) template supplied message fails closed" "$HOOK" \
    "$(make_payload 'git commit -t "Refs: #994"')" \
    "supplies a message this helper cannot model"
expect_block_because "(parse12) fixup supplied message fails closed" "$HOOK" \
    "$(make_payload 'git commit --fixup "Refs: #994"')" \
    "supplies a message this helper cannot model"
expect_block_because "(parse13) squash supplied message fails closed" "$HOOK" \
    "$(make_payload 'git commit --squash "Refs: #994"')" \
    "supplies a message this helper cannot model"
expect_pass "(parse14) ticket trailer contributes to effective message" "$HOOK" \
    "$(make_payload 'git commit -m "subject" --trailer "Refs: #994"')"
expect_block "(parse15) ticketless trailer ignores incidental author" "$HOOK" \
    "$(make_payload 'git commit -m "subject" --trailer "Reviewed-by: Test" --author="Refs: #994 <test@example.com>"')"
expect_block "(parse16) cleanup strip removes hash-only ticket paragraph" "$HOOK" \
    "$(make_payload 'git commit --cleanup=strip -m "subject" -m "#994"')"
expect_pass "(parse17) cleanup strip preserves non-comment ticket paragraph" "$HOOK" \
    "$(make_payload 'git commit --cleanup=strip -m "subject" -m "Refs: #994"')"
expect_block "(parse18) cleanup scissors truncates ticket after marker" "$HOOK" \
    "$(make_payload 'git commit --edit --cleanup=scissors -F scissors-after.txt')"
expect_pass "(parse19) cleanup scissors preserves ticket before marker" "$HOOK" \
    "$(make_payload 'git commit --cleanup=scissors -F scissors-before.txt')"
git -C "$FIXTURE" config commit.cleanup strip
expect_block "(parse20) configured cleanup strip removes hash-only ticket paragraph" "$HOOK" \
    "$(make_payload 'git commit -m "subject" -m "#994"')"
expect_pass "(parse21) configured cleanup strip preserves non-comment ticket paragraph" "$HOOK" \
    "$(make_payload 'git commit -m "subject" -m "Refs: #994"')"
git -C "$FIXTURE" config --unset commit.cleanup
expect_pass "(parse22) cleanup scissors preserves pre-cut comment ticket like Git" "$HOOK" \
    "$(make_payload 'git commit --cleanup=scissors -m "subject" -m "#994"')"
expect_pass "(parse23) last cleanup option whitespace preserves comment ticket" "$HOOK" \
    "$(make_payload 'git commit -m "subject" -m "#994" --cleanup=strip --cleanup=whitespace')"
expect_block "(parse24) last cleanup option strip removes comment ticket" "$HOOK" \
    "$(make_payload 'git commit -m "subject" -m "#994" --cleanup=whitespace --cleanup=strip')"
expect_block "(parse25) -e defaults cleanup to strip with no-op editor" "$HOOK" \
    "$(make_payload 'git commit -e -m "subject only" -m "#994"')"
expect_block "(parse26) editor-dependent final message cannot be proven" "$HOOK" \
    "$(make_payload 'git commit --edit -m "subject" -m "Refs: #994"')"

# --- ALLOWS: GitHub/GitLab style ---

expect_pass "(c) GitHub #NNN" "$HOOK" \
    "$(make_payload 'git commit -m "fix: boundary lookup Refs: #42"')"
expect_pass "(d) GitHub repo#NNN" "$HOOK" \
    "$(make_payload 'git commit -m "fix: lookup Refs: electinfo/enterprise#42"')"
expect_pass "(e) GitLab #NNN (same pattern)" "$HOOK" \
    "$(make_payload 'git commit -m "fix: pipeline issue #15"')"

# --- ALLOWS: Jira/Linear style ---

expect_pass "(f) Jira PROJ-NNN" "$HOOK" \
    "$(make_payload 'git commit -m "fix: auth flow Part-of: PROJ-123"')"
expect_pass "(g) Linear ELE-NNN" "$HOOK" \
    "$(make_payload 'git commit -m "fix: login crash Refs: ELE-42"')"
expect_pass "(h) SU- prefix" "$HOOK" \
    "$(make_payload 'git commit -m "fix: error handling SU-7"')"

# --- ALLOWS: URL-based references ---

expect_pass "(i) Jira browse URL" "$HOOK" \
    "$(make_payload 'git commit -m "fix: auth Refs: https://jira.example.com/browse/PROJ-123"')"
expect_pass "(j) GitHub issues URL" "$HOOK" \
    "$(make_payload 'git commit -m "fix: crash Refs: https://github.com/org/repo/issues/42"')"
expect_pass "(k) GitLab merge_requests URL" "$HOOK" \
    "$(make_payload 'git commit -m "fix: pipeline Refs: https://gitlab.com/group/repo/-/merge_requests/15"')"
expect_pass "(l) Shortcut stories URL" "$HOOK" \
    "$(make_payload 'git commit -m "fix: story Refs: https://app.shortcut.com/org/stories/12345"')"
expect_pass "(m) Generic tasks URL" "$HOOK" \
    "$(make_payload 'git commit -m "fix: task Refs: https://tracker.example.com/tasks/99"')"

# --- ALLOWS: [task: ...] marker ---

expect_pass "(n) [task: spreadsheet row]" "$HOOK" \
    "$(make_payload 'git commit -m "fix: geocoder [task: Sprint Q2 sheet row 14]"')"
expect_pass "(o) [task: shared doc reference]" "$HOOK" \
    "$(make_payload 'git commit -m "chore: config update [task: geocoder refactor from shared planning doc]"')"

# --- BLOCKS: invalid [task] markers ---

expect_block "(p) bare [task] without colon" "$HOOK" \
    "$(make_payload 'git commit -m "fix: something [task]"')"
expect_block "(q) [task:] with no description" "$HOOK" \
    "$(make_payload 'git commit -m "fix: something [task:]"')"

# --- ALLOWS: overrides ---

# The bare [no-ticket] form this scenario used was blocked on purpose by #580,
# which requires the Reason/Evidence/Falsification chain. The scenario still
# pins down that a valid override opens the gate; the accepted shape changed.
expect_pass "(r) structured [no-ticket] override" "$HOOK" \
    "$(make_payload 'git commit -m "chore: formatting [no-ticket: Reason: whitespace only; Evidence: diff is all trailing spaces; Falsification: any semantic change in the diff]"')"

# The bare form is now blocked rather than allowed; assert that too, so a
# regression that re-opens it fails here rather than passing by omission.
expect_block_because "(r2) bare [no-ticket] is blocked" "$HOOK" \
    "$(make_payload 'git commit -m "chore: formatting [no-ticket]"')" \
    "'\[no-ticket\]' override now requires evidence chain"

# --- ALLOWS: non-commit commands (not in scope) ---

expect_pass "(s) git status (not a commit)" "$HOOK" \
    "$(make_payload 'git status')"
expect_pass "(t) git push (not a commit)" "$HOOK" \
    "$(make_payload 'git push origin develop')"

# Finding #7 regression matrix: routine reads must stay outside message parsing.
expect_pass "(read1) git diff tilde revision" "$HOOK" \
    "$(make_payload 'git diff HEAD~1')"
expect_pass "(read2) git log revision range" "$HOOK" \
    "$(make_payload 'git log --oneline HEAD~1..HEAD')"
expect_pass "(read3) git show reflog expression" "$HOOK" \
    "$(make_payload 'git show HEAD@{0} --stat')"
expect_pass "(read4) workflow glob" "$HOOK" \
    "$(make_payload 'ls .github/workflows/*.yml')"
expect_pass "(read5) home gitconfig" "$HOOK" \
    "$(make_payload 'cat ~/.gitconfig')"
expect_pass "(read6) expanded HOME path containing git" "$HOOK" \
    "$(make_payload 'echo $HOME/git')"
expect_pass "(read7) newline-separated git reads" "$HOOK" \
    "$(make_payload $'git status\ngit log -1 --oneline')"
expect_pass "(read8) piped git status" "$HOOK" \
    "$(make_payload 'git status --short | cat')"
expect_pass "(read9) printf HOME" "$HOOK" \
    "$(make_payload 'printf '\''%s\\n'\'' "${HOME}"')"
expect_pass "(read10) literal cd then status" "$HOOK" \
    "$(make_payload "cd '$FIXTURE' && git status")"
expect_pass "(read11) expanded cd then ls" "$HOOK" \
    "$(make_payload 'cd "$HOME" && ls')"
expect_pass "(read12) expanded cd then status" "$HOOK" \
    "$(make_payload 'cd "$HOME" && git status')"
expect_pass "(read13) caret revision" "$HOOK" \
    "$(make_payload 'git diff HEAD^ --stat')"
expect_pass "(read14) plain status" "$HOOK" \
    "$(make_payload 'git status')"
expect_pass "(read15) plain log" "$HOOK" \
    "$(make_payload 'git log -1 --oneline')"

# --- ALLOWS: amend/merge commits (skip enforcement) ---

expect_block "(u) interactive amend message cannot be proven" "$HOOK" \
    "$(make_payload 'git commit --amend')"
expect_block "(v) implicit no-edit message cannot be proven" "$HOOK" \
    "$(make_payload 'git commit --no-edit')"

# Validate against actual final Git messages, including custom comment prefixes.
# This catches cases where the parser and a synthetic expected string agree but
# Git removes the only ticket before creating the real commit.
if python3 - "$HOOK" "$TMP/actual-cleanup" <<'PY'
import json, os, pathlib, shlex, subprocess, sys

hook, base = sys.argv[1], pathlib.Path(sys.argv[2])
base.mkdir()
env = dict(os.environ, GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
cases = [
    ('default strip', {}, 'strip', False, '# Refs #994', False),
    ('semicolon strip', {'core.commentChar': ';'}, 'strip', False, '; Refs #994', False),
    ('hash retained', {'core.commentChar': ';'}, 'strip', False, '#994', True),
    ('custom scissors edit', {'core.commentChar': ';'}, 'scissors', True,
     '; ------------------------ >8 ------------------------\nRefs #994', False),
    ('custom scissors no edit', {'core.commentChar': ';'}, 'scissors', False,
     '; ------------------------ >8 ------------------------\nRefs #994', True),
    ('custom scissors trailing space', {'core.commentChar': ';'}, 'scissors', True,
     '; ------------------------ >8 ------------------------  \nRefs #994', False),
    ('custom string strip', {'core.commentString': ';;'}, 'strip', False, ';; Refs #994', False),
    ('verbatim', {'core.commentChar': ';'}, 'verbatim', False, '; Refs #994', True),
    ('comment trailer removed', {}, 'strip', False, 'ordinary prose', False, ['#994: ignored']),
    ('custom comment trailer removed', {'core.commentChar': ';'}, 'strip', False,
     'ordinary prose', False, ['; Refs: #994']),
    ('duplicate trailer suppressed', {'trailer.ifExists': 'doNothing'}, 'strip', False,
     'Refs: unrelated work', False, ['Refs: #994']),
    ('custom trailer separator', {'trailer.separators': '='}, 'strip', False,
     'ordinary prose', True, ['Refs=#994']),
    ('trailer before custom scissors', {'core.commentChar': ';'}, 'scissors', True,
     '; ------------------------ >8 ------------------------\nRefs: #994', True, ['#994: x']),
]
for i, (name, config, mode, editing, body, ticket, *extra) in enumerate(cases):
    repo = base / str(i)
    subprocess.run(['git', 'init', '-q', str(repo)], env=env, check=True)
    for key, value in dict(config, **{'user.name': 'Cleanup Fixture',
                                     'user.email': 'fixture@example.invalid',
                                     'core.editor': 'true', 'core.hooksPath': os.devnull}).items():
        subprocess.run(['git', '-C', str(repo), 'config', key, value], env=env, check=True)
    subprocess.run(['git', '-C', str(repo), 'remote', 'add', 'origin',
                    'https://github.com/siege-analytics/cleanup-fixture.git'], env=env, check=True)
    args = ['commit', '--allow-empty', '--cleanup=' + mode, '-m', 'subject', '-m', body]
    if editing:
        args.append('--edit')
    for trailer in (extra[0] if extra else []):
        args.extend(['--trailer', trailer])
    command = shlex.join(['git'] + args)
    payload = {'cwd': str(repo), 'tool_input': {'command': command, 'cwd': str(repo)}}
    result = subprocess.run(['bash', hook], cwd=repo, env=env, input=json.dumps(payload),
                            text=True, capture_output=True, timeout=15)
    subprocess.run(['git', '-C', str(repo)] + args, env=env, check=True, capture_output=True)
    final = subprocess.check_output(['git', '-C', str(repo), 'log', '-1', '--format=%B'], env=env, text=True)
    assert ('#994' in final) == ticket, (name, final)
    assert result.returncode == (0 if ticket and not editing else 2), (name, result.returncode, result.stderr, final)
# Repository trailer commands must never run during a read-only hook probe.
repo = base / 'trailer-command'; repo.mkdir()
subprocess.run(['git', 'init', '-q', str(repo)], env=env, check=True)
subprocess.run(['git', '-C', str(repo), 'remote', 'add', 'origin',
                'https://github.com/siege-analytics/cleanup-fixture.git'], env=env, check=True)
sentinel = base / 'command-executed'
subprocess.run(['git', '-C', str(repo), 'config', 'trailer.refs.cmd',
                'touch ' + shlex.quote(str(sentinel))], env=env, check=True)
command = 'git commit -m "Refs: #994" --trailer "Refs: #994"'
payload = {'cwd': str(repo), 'tool_input': {'command': command, 'cwd': str(repo)}}
result = subprocess.run(['bash', hook], cwd=repo, env=env, input=json.dumps(payload),
                        text=True, capture_output=True, timeout=15)
assert result.returncode == 2 and not sentinel.exists(), (result.returncode, result.stderr)
print('  [PASS] 13 actual-commit cleanup controls and one command-execution negative')
PY
then
    _HARNESS_PASS=$((_HARNESS_PASS + 14))
else
    _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
fi

if python3 - "$HOOK" "$TMP" <<'PY'
import json, os, pathlib, shlex, subprocess, sys
hook, base = sys.argv[1], pathlib.Path(sys.argv[2])
repo = base / 'promotion-controls'
repo.mkdir()
subprocess.run(['git', 'init', '-q', str(repo)], check=True)
subprocess.run(['git', '-C', str(repo), 'remote', 'add', 'origin',
                'https://github.com/siege-analytics/ticket-fixture.git'], check=True)
def run(message, options=''):
    path = repo / 'message.txt'; path.write_text(message)
    command = 'git commit -F ' + shlex.quote(str(path)) + ' ' + options
    payload = {'cwd': str(repo), 'tool_input': {'command': command, 'cwd': str(repo)}}
    return subprocess.run(['bash', hook], cwd=repo, input=json.dumps(payload),
                          text=True, capture_output=True, timeout=20)
for prefix in ('Refs: #994', '[task: meaningful external task]',
               'https://tracker.example/issues/994',
               '[no-ticket: Reason: fixture; Evidence: local; Falsification: tracked]'):
    result = run(prefix + '\n\n' + 'long body\n' * 30000)
    assert result.returncode == 0, (prefix, result.stderr)
for key, value in (('core.commentChar', ';'), ('core.commentString', '//')):
    subprocess.run(['git', '-C', str(repo), 'config', key, value], check=True)
result = run('subject\n\n; ------------------------ >8 ------------------------\nRefs: #994\n',
             '-e --cleanup=scissors')
assert result.returncode == 2 and 'conflicting' in result.stderr, result.stderr
print('  [PASS] four large-message controls and conflicting comment-prefix negative')
PY
then
    _HARNESS_PASS=$((_HARNESS_PASS + 5))
else
    _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
fi


if python3 - "$HOOK" "$TMP" <<'PYCONTROLS'
import json, os, pathlib, shlex, subprocess, sys
hook, base = sys.argv[1], pathlib.Path(sys.argv[2])
repo = base / 'opaque-ticket-controls'; repo.mkdir()
foreign = base / 'foreign-ticket-controls'; foreign.mkdir()
for directory, owner in ((repo, 'siege-analytics'), (foreign, 'foreign-owner')):
    subprocess.run(['git', 'init', '-q', str(directory)], check=True, timeout=10)
    subprocess.run(['git', '-C', str(directory), 'remote', 'add', 'origin',
                    'https://github.com/' + owner + '/ticket-fixture.git'], check=True, timeout=10)
commit = 'git commit -m "no reference"'
commands = [
    '(' + commit + ')',
    'for item in one; do ' + commit + '; done',
    'value=$(' + commit + ')',
    'nohup ' + commit,
    'echo input | xargs ' + commit,
    'stdbuf -oL ' + commit,
    'xcrun ' + commit,
    'arch -arm64 ' + commit,
    'caffeinate ' + commit,
    'find . -maxdepth 0 -exec ' + commit + r' \;',
    'watch ' + commit,
    'script -q /dev/null ' + commit,
    'flock lockfile ' + commit,
    'chronic ' + commit,
    'doas ' + commit,
    'parallel ' + commit + ' ::: one',
    "watch 'git commit -m no_reference'",
    "find . -exec sh -c 'git commit -m no_reference' " + r'\;',
    'printf %s "$(git commit -m no_reference)"',
    'watch "git commit -m no_reference" &',
    "env FOO=1 bash -c '(git commit -m none)'",
    "sudo sh -c '`git commit -m none`'",
    "time eval '(git commit -m none)'",
    "nice bash -c 'true;(git commit -m none)'",
]
passed = 0
def check(command, cwd, expected, extra=None):
    global passed
    payload = {'tool_name': 'Bash', 'cwd': str(cwd), 'tool_input': {'command': command}}
    result = subprocess.run(['bash', hook], input=json.dumps(payload), cwd=cwd,
                            env={**os.environ, **(extra or {})}, text=True, capture_output=True, timeout=20)
    assert result.returncode == expected, (command, expected, result.returncode, result.stderr)
    passed += 1
outside_commit = 'git -C ' + shlex.quote(str(foreign)) + ' commit -m subject'
for command_index, command in enumerate(commands):
    check(command, repo, 2)
    check(command + ' > ' + shlex.quote(str(repo / 'output')), repo, 2)
    check('printf %s ' + shlex.quote(command) + ' > ' + shlex.quote(str(repo / 'prose')), repo, 0)
    # Unsupported supplied code has unknown target state in every initial cwd.
    check(command, foreign, 2 if command_index in {0, 1, 2, 18, 20, 21, 22, 23} else 0)
    check(outside_commit + ' && ' + command, repo, 2)
check(outside_commit + ' && printf %s ' + shlex.quote('git commit example'), repo, 0)
check(outside_commit + ' && touch owned-file', repo, 0)
for resource in ('issue', 'pr'):
    prose = 'gh ' + resource + ' create --body ' + shlex.quote('see git commit docs')
    check(prose, repo, 0)
    check(prose + ' > ' + shlex.quote(str(repo / 'create-output')), repo, 0)
    check(prose + " && watch 'git commit -m no_reference'", repo, 2)
    check(prose + ' && git commit -m no_reference', repo, 2)
for resource in ('issue', 'pr'):
    prose = 'gh ' + resource + ' comment 1 --body ' + shlex.quote('please git commit later')
    check(prose, repo, 0)
    check(prose + ' > ' + shlex.quote(str(repo / 'comment-output')), repo, 0)
    check(prose + " && watch 'git commit -m no_reference'", repo, 2)
    check(prose + ' && git commit -m no_reference', repo, 2)
for command in ("sed -i '' 's/a/git commit/' notes.md", "sed -i 's|a|git commit|g' notes.md"):
    check(command, repo, 0)
    check(command + " > output", repo, 0)
    check(command + " && watch 'git commit -m none'", repo, 2)
for command in ("sed -i '' 's/a/git commit/e' notes.md", "sed -i '' 'e git commit -m none' notes.md"):
    check(command, repo, 2)
for command in (
    "watch 'git -C " + str(repo) + " commit -m subject'",
    "watch 'git -c user.name=Fixture commit -m subject'",
    "watch 'git --no-pager commit -m subject'",
    "watch 'git -C " + str(repo) + " commit -m subject' > output",
):
    check(command, repo, 2)
    check(command, foreign, 2 if '-C ' in command else 0)
for cwd in (repo, foreign):
    for operation, expected in (('commit -m subject', 2), ('status', 0), ('diff', 0), ("commit -m 'Refs: #1107'", 0)):
        check('git -C ' + shlex.quote(str(repo)) + ' ' + operation + ' # comment', cwd, expected)
    check('git -C ' + shlex.quote(str(foreign)) + ' commit -m subject # comment', cwd, 0)
for marker in ('[task:  ]', '[task: \t ]', '[no-ticket: Reason: ; Evidence: yes; Falsification: yes]',
               '[no-ticket: Reason: yes; Evidence: ; Falsification: yes]',
               '[no-ticket: Reason: yes; Evidence: yes; Falsification: ]',
               '[no-ticket: Reason: \t ; Evidence: yes; Falsification: yes]',
               '[no-ticket: Reason: yes; Evidence: \t ; Falsification: yes]',
               '[no-ticket: Reason: yes; Evidence: yes; Falsification: \t ]'):
    check('git commit -m ' + shlex.quote(marker), repo, 2)
for marker in ('[task: meaningful task]', '[no-ticket: Reason: own; Evidence: local; Falsification: tracked]'):
    check('git commit -m ' + shlex.quote(marker), repo, 0)
spaced = base / 'owned repository with spaces'
spaced.mkdir()
subprocess.run(['git', 'init', '-q', str(spaced)], check=True, timeout=10)
subprocess.run(['git', '-C', str(spaced), 'remote', 'add', 'origin',
                'https://github.com/siege-analytics/spaced.git'], check=True, timeout=10)
wrapped = 'watch ' + shlex.quote('git -C ' + shlex.quote(str(spaced)) + ' commit -m subject')
check(wrapped, repo, 2)
check(wrapped, foreign, 2)
check('git -C ' + shlex.quote(str(spaced)) + ' diff # comment', foreign, 0)
for command in ('git-commit -m subject', '/usr/bin/git-commit -m subject',
                "watch 'git-commit -m subject'", "watch '/usr/bin/git-commit -m subject'"):
    check(command, repo, 2)
    check(command, foreign, 0)
for operation in ('status', 'diff'):
    check('watch ' + shlex.quote('git -C ' + shlex.quote(str(repo)) + ' ' + operation), foreign, 0)
    check('watch ' + shlex.quote('git -C ' + shlex.quote(str(foreign)) + ' ' + operation), repo, 0)
for directory in (repo, foreign):
    subprocess.run(['git', '-C', str(directory), 'config', 'alias.ci', 'commit'], check=True, timeout=10)
check('(git ci -m subject)', repo, 2)
check('(git ci -m subject)', foreign, 2)
check('(git status)', foreign, 2)
check('(git diff)', foreign, 2)
assert passed == 193, passed
navigation_start = passed
for cwd in (repo, foreign):
    for leader in ('cd', 'cd -P', 'cd -L', 'cd --', 'command cd', 'command builtin cd', 'command command cd', 'builtin cd'):
        owned = leader + ' ' + shlex.quote(str(repo))
        outside = leader + ' ' + shlex.quote(str(foreign))
        check(owned + ' && git commit -m subject', cwd, 2)
        check(owned + " && git commit -m 'Refs: #1107'", cwd, 0)
        check(owned + ' && git status', cwd, 0)
        check(outside + ' && git commit -m subject', cwd, 0)
        check('watch ' + shlex.quote(owned + ' && git commit -m subject'), cwd, 2)
        check('watch ' + shlex.quote(outside + ' && git commit -m subject'), cwd, 0)
        check('watch ' + shlex.quote(owned + ' && git status'), cwd, 0)
        check('watch ' + shlex.quote(outside + ' && git diff'), cwd, 0)
    check('bash -c ' + shlex.quote('cd ' + shlex.quote(str(repo)) + " && git commit -m 'Refs: #1107'"), cwd, 0)
    for separator in (';', '||'):
        command = 'cd ' + shlex.quote(str(foreign)) + separator + ' git commit -m subject'
        check(command, cwd, 2)
        check('watch ' + shlex.quote(command), cwd, 2)
    missing = str(base / 'missing-directory')
    command = 'cd ' + shlex.quote(str(repo)) + ' && cd ' + shlex.quote(missing)
    for separator in (';', '||'):
        check(command + separator + ' git commit -m subject', cwd, 2)
        check('watch ' + shlex.quote(command + separator + ' git commit -m subject'), cwd, 2)
    for mutator in ('pushd ' + shlex.quote(str(repo)), 'popd',
                    'eval ' + shlex.quote('cd ' + shlex.quote(str(repo))),
                    'source /nonexistent/cwd-script', '. /nonexistent/cwd-script'):
        command = mutator + ' && git commit -m subject'
        check(command, cwd, 2)
        check('watch ' + shlex.quote(command), cwd, 2)
    for prefix in ('GIT_DIR=' + shlex.quote(str(repo / '.git')),
                   'env GIT_DIR=' + shlex.quote(str(repo / '.git')),
                   'GIT_WORK_TREE=' + shlex.quote(str(repo)) + ' GIT_DIR=' + shlex.quote(str(repo / '.git'))):
        check(prefix + ' git commit -m subject', cwd, 2)
        check('watch ' + shlex.quote(prefix + ' git commit -m subject'), cwd, 2)
    for leader in ('export GIT_DIR=' + shlex.quote(str(repo / '.git')),
                   'GIT_DIR=' + shlex.quote(str(repo / '.git'))):
        check(leader + ' && git commit -m subject', cwd, 2)
        check('watch ' + shlex.quote(leader + ' && git commit -m subject'), cwd, 2)
    for leader in ('BASH_ENV=/nonexistent/startup bash -c ', 'env BASH_ENV=/nonexistent/startup bash -c '):
        command = leader + shlex.quote('git commit -m subject')
        check(command, cwd, 2)
        check('watch ' + shlex.quote(command), cwd, 2)
    check('cd relative-name && git commit -m subject', cwd, 2, {'CDPATH': str(repo.parent)})
    check("printf %s 'cd; export GIT_DIR=owned; git commit'", cwd, 0)
    check("echo cd && git commit -m 'Refs: #1107'", cwd, 0)
    check('git status', cwd, 0)
    for external in ('/usr/bin/command', '/usr/bin/env'):
        check(external + ' cd ' + shlex.quote(str(foreign)) + ' && git commit -m subject', cwd, 2)
foreign_sub = foreign / 'sub'; foreign_sub.mkdir()
logical = repo / 'logical'; logical.symlink_to(foreign_sub, target_is_directory=True)
check('cd -L ' + shlex.quote(str(logical / '..')) + ' && git commit -m subject', foreign, 2)
check('cd -P ' + shlex.quote(str(logical / '..')) + ' && git commit -m subject', repo, 0)
check('cd ' + shlex.quote(str(logical)) + ' && cd .. && git commit -m subject', foreign, 2)
for cwd in (repo, foreign):
    binding = 'CCP_TASK_ID=' + shlex.quote('siege-analytics/fixture#1107')
    check(binding + ' git -C ' + shlex.quote(str(repo)) + " commit -m 'Refs: #1107'", cwd, 0)
    check(binding + ' git -C ' + shlex.quote(str(repo)) + ' commit -m subject', cwd, 2)
    check(binding + ' cd ' + shlex.quote(str(repo)) + " && git commit -m 'Refs: #1107'", cwd, 0)
    check(binding + ' cd ' + shlex.quote(str(repo)) + ' && git commit -m subject', cwd, 2)
    check('cd -P ' + shlex.quote(str(spaced)) + " && git commit -m 'Refs: #1107'", cwd, 0)
    check('watch ' + shlex.quote('cd ' + shlex.quote(str(spaced)) + ' && git commit -m subject'), cwd, 2)
for cwd in (repo, foreign):
    check("bash -lc 'git commit -m subject'", cwd, 2)
    check("bash -lc 'git status'", cwd, 0)
    check('bash -lc ' + shlex.quote("printf %s 'git commit'"), cwd, 0)
    check('sudo git -C ' + shlex.quote(str(foreign)) + ' commit -m subject', cwd, 2)
    check('bash -c ' + shlex.quote('git -C ' + shlex.quote(str(foreign)) + ' commit -m subject'), cwd, 0)
assert passed == 424, passed
print('  [PASS] 424 actual dispatch/data/scope controls including ' + str(passed - navigation_start) + ' target-state cases')
PYCONTROLS
then
    _HARNESS_PASS=$((_HARNESS_PASS + 424))
else
    _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
fi

# --- No Task selected (#1913) ---
unset CCP_TASK_ID
# A resolvable identity with no Task directory; unknown identity stays strict.
export CLAUDE_SESSION_ID=fixture-unbound-1913
expect_pass "(unbound1) unresolvable editor message allows without a Task" "$HOOK" \
    "$(make_payload 'git commit --amend')"
expect_block "(unbound2) file message source keeps the typed provenance proof without a Task" "$HOOK" \
    "$(make_payload 'git commit -F does-not-exist.txt')"
expect_pass "(unbound3) relative cd before a ticketed commit allows without a Task" "$HOOK" \
    "$(make_payload 'cd sub && git commit -m "fix #994"')"
expect_block "(unbound4) a resolved ticketless message still blocks" "$HOOK" \
    "$(make_payload 'git commit -m "no reference"')"
expect_block_because "(unbound5) bare [no-ticket] still blocks" "$HOOK" \
    "$(make_payload 'git commit -m "chore: formatting [no-ticket]"')" \
    "'\[no-ticket\]' override now requires evidence chain"
expect_block "(unbound6) redirected ticketless commit still blocks" "$HOOK" \
    "$(make_payload 'git commit --allow-empty -m subject > out.txt')"

if [[ "${_HARNESS_FAIL:-0}" -gt 0 ]]; then
    printf '\nFAIL: %d test(s) failed.\n' "$_HARNESS_FAIL" >&2
    exit 1
fi
printf '\nALL PASS: %d scenarios passed.\n' "${_HARNESS_PASS:-0}"
