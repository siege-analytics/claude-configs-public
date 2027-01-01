#!/bin/bash
# Test: hooks/bash/destructive-guard.sh
#
# Exercises narrow prod-destructive blocks, task-scoped mutation handoff,
# evidence-chain override, allow-list escape, trailer escape, env-var escape,
# and false-positive shapes.

set -uo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_ROOT=$(cd "$SCRIPT_DIR/../.." && pwd)
HOOK="$REPO_ROOT/hooks/bash/destructive-guard.sh"

# shellcheck source=./run_scenarios.sh
source "$SCRIPT_DIR/run_scenarios.sh"

# Isolated git repo so the trailer-check has somewhere to read from.
TMP_REPO=$(mktemp -d)
trap 'rm -rf "$TMP_REPO"' EXIT
cd "$TMP_REPO"
git init -q -b main
git config user.email "t@example.test"
git config user.name "test"
echo seed > scratch.txt
git add -A
git commit -q -m "seed"

# Disable any inherited env-var escape that might leak from the parent shell.
unset CLAUDE_DESTRUCTIVE_BASH

make_payload() {
    printf '{"tool_input":{"command":"%s"},"cwd":"%s"}' "$1" "$TMP_REPO"
}

# --- prod-destructive blocks ---

expect_block "(a) rm -rf /" "$HOOK" "$(make_payload 'rm -rf /')"
expect_block "(b) git push --force origin main" "$HOOK" "$(make_payload 'git push --force origin main')"
expect_block "(c) git push --no-verify" "$HOOK" "$(make_payload 'git push --no-verify origin feature/x')"
expect_block "(d) chmod -R 777 ." "$HOOK" "$(make_payload 'chmod -R 777 .')"
expect_block "(e) aws s3 rm s3://prod-bucket/key" "$HOOK" "$(make_payload 'aws s3 rm s3://prod-bucket/key')"
expect_block "(f) kubectl apply -f manifest.yaml" "$HOOK" "$(make_payload 'kubectl apply -f manifest.yaml')"

# --- false-positive guards: commands that should NOT block ---

expect_pass "(g) ls" "$HOOK" "$(make_payload 'ls -la')"
expect_pass "(h) git push origin feature/x (no --force)" "$HOOK" "$(make_payload 'git push origin feature/x')"
expect_pass "(i) psql -h localhost -c DELETE  (localhost carve-out)" "$HOOK" "$(make_payload 'psql -h localhost -c \"DELETE FROM users WHERE id=1\"')"
expect_pass "(j) rm -rf /tmp/scratch (not root/home)" "$HOOK" "$(make_payload 'rm -rf /tmp/scratch')"

# --- routine mutations are governed by the selected Task, not this guard ---

printf 'follow-up evidence\n' > "$TMP_REPO/body.md"
expect_pass "(k0) gh issue create with title and body-file is governance reporting" "$HOOK" "$(make_payload 'gh issue create --repo siege-analytics/claude-configs-public --title followup --body-file body.md')"
expect_pass "(k1) gh issue comment with target and body-file is governance reporting" "$HOOK" "$(make_payload 'gh issue comment 123 --body-file body.md')"
expect_pass "(k) incomplete issue create reaches task-specific authorization" "$HOOK" "$(make_payload 'gh issue create --title test')"
expect_pass "(k-close) issue close reaches task-specific authorization" "$HOOK" "$(make_payload 'gh issue close 123')"
expect_pass "(k-edit-label) issue metadata reaches task-specific authorization" "$HOOK" "$(make_payload 'gh issue edit 123 --add-label done')"
expect_pass "(k-edit-base) PR topology reaches task-specific authorization" "$HOOK" "$(make_payload 'gh pr edit 123 --base main')"
expect_pass "(k-edit) existing issue title maintenance passes" "$HOOK" "$(make_payload 'gh issue edit 123 --title changed')"
expect_pass "(k-chain) issue create shell chain reaches task-specific authorization" "$HOOK" "$(make_payload 'gh issue create --title followup --body-file body.md; touch x')"
expect_pass "(k-label) literal issue-creation labels retain Task authority in UMG" "$HOOK" "$(make_payload 'gh issue create --title followup --body-file body.md --label bug')"
expect_pass "(k-project) project assignment reaches task-specific authorization" "$HOOK" "$(make_payload 'gh issue create --title followup --body-file body.md --project board')"
expect_pass "(k-dup) duplicate body flags reach task-specific authorization" "$HOOK" "$(make_payload 'gh issue create --title followup --body safe --body-file body.md')"
expect_pass "(k-stdin) stdin body-file reaches task-specific authorization" "$HOOK" "$(make_payload 'gh issue create --title followup --body-file -')"
expect_pass "(k-comment-edit) existing last comment text maintenance passes" "$HOOK" "$(make_payload 'gh issue comment 123 --body-file body.md --edit-last')"
expect_pass "(k-pr-create) PR creation reaches task-specific authorization" "$HOOK" "$(make_payload 'gh pr create --title pr --body body')"
expect_pass "(k-pr-merge) PR merge reaches task-specific authorization" "$HOOK" "$(make_payload 'gh pr merge 123')"
expect_pass "(l) curl POST reaches task-specific authorization" "$HOOK" "$(make_payload 'curl -X POST https://example.com/api')"

# --- narrow destructive override compatibility ---

expect_pass "(k2) gh issue create with evidence-chain override" "$HOOK" "$(make_payload 'gh issue create --title test [destructive-ok: Reason: posting artifact; Evidence: pipeline requires it; Falsification: if manual posting works, this is unnecessary]')"
expect_pass "(l2) curl -X POST with evidence-chain override" "$HOOK" "$(make_payload 'curl -X POST https://example.com/api [destructive-ok: Reason: webhook test; Evidence: endpoint is staging; Falsification: if prod URL, should not call]')"

# --- text written to a note is not execution ---

note_payload() {
    python3 -c 'import json,sys; print(json.dumps({"tool_input":{"command":sys.argv[1]},"cwd":sys.argv[2]}))' "$1" "$TMP_REPO"
}
NL=$'\n'
NOTE="cat > note.md <<'EOF'${NL}Later run kubectl apply -f job.yaml.${NL}EOF"
expect_pass "(r1) note mentioning kubectl apply" "$HOOK" "$(note_payload "$NOTE")"
expect_pass "(r2) note then issue comment from it" "$HOOK" "$(note_payload "$NOTE${NL}gh issue comment 5 --body-file note.md")"
expect_pass "(r3) cd then note" "$HOOK" "$(note_payload "cd /tmp${NL}$NOTE")"
expect_block "(r4) note then real kubectl apply" "$HOOK" "$(note_payload "$NOTE${NL}kubectl apply -f job.yaml")"
expect_block "(r5) note then bash runs it" "$HOOK" "$(note_payload "$NOTE${NL}bash note.md")"
expect_block "(r6) note then make runs it" "$HOOK" "$(note_payload "$NOTE${NL}make -f note.md")"
expect_block "(r7) note piped to a shell" "$HOOK" "$(note_payload "$NOTE${NL}cat note.md | sh")"
expect_block "(r8) shell heredoc" "$HOOK" "$(note_payload "bash <<'EOF'${NL}kubectl delete job x${NL}EOF")"
expect_block "(r9) script file is not a note" "$HOOK" "$(note_payload "cat > run.sh <<'EOF'${NL}kubectl delete job x${NL}EOF")"
expect_block "(r10) expanding heredoc runs substitution" "$HOOK" "$(note_payload "cat > note.md <<EOF${NL}\$(kubectl delete job x)${NL}EOF")"
expect_block "(r11) same-line companion" "$HOOK" "$(note_payload "cat > note.md <<'EOF'; kubectl delete job x${NL}text${NL}EOF")"
expect_block "(r12) unterminated heredoc" "$HOOK" "$(note_payload "cat > note.md <<'EOF'${NL}kubectl delete job x")"
expect_block "(r13) substitution after the note" "$HOOK" "$(note_payload "$NOTE${NL}echo \$(sh note.md)")"

mkdir -p "$TMP_REPO/bin"
printf 'x\n' > "$TMP_REPO/bin/note.md" && chmod +x "$TMP_REPO/bin/note.md"
printf 'x\n' > "$TMP_REPO/plain.md" && ln -s "$TMP_REPO/plain.md" "$TMP_REPO/link.md"
printf 'x\n' > "$TMP_REPO/first.md" && ln "$TMP_REPO/first.md" "$TMP_REPO/second.md"
note_to() { note_payload "${2:-}cat > $1 <<'EOF'${NL}kubectl apply -f job.yaml${NL}EOF${NL}gh pr view 5"; }
expect_block "(r17) note onto an executable .md" "$HOOK" "$(note_to bin/note.md)"
expect_block "(r18) cd then executable .md" "$HOOK" "$(note_to note.md "cd $TMP_REPO/bin${NL}")"
expect_block "(r19) note through a symlink" "$HOOK" "$(note_to link.md)"
expect_block "(r20) note onto a hard-linked file" "$HOOK" "$(note_to second.md)"
expect_block "(r21) failed cd hides the destination" "$HOOK" "$(note_to bin/note.md "cd $TMP_REPO/missing${NL}")"
mkdir -p "$TMP_REPO/run/sub" && printf 'x\n' > "$TMP_REPO/run/note.md" && chmod +x "$TMP_REPO/run/note.md"
RUN_CD="cd $TMP_REPO/run${NL}cd"
expect_block "(r23) parent of a missing directory" "$HOOK" "$(note_to note.md "$RUN_CD $TMP_REPO/run/missing/../sub${NL}")"
expect_block "(r24) carriage return kept in the name" "$HOOK" "$(note_to note.md "$RUN_CD $TMP_REPO/run/sub"$'\r'"${NL}")"
expect_block "(r25) relative cd can follow CDPATH" "$HOOK" "$(note_to note.md "$RUN_CD sub${NL}")"
expect_block "(r26) cd to the previous directory" "$HOOK" "$(note_to note.md "$RUN_CD -${NL}")"
mkdir -p "$TMP_REPO/far/away" && ln -s "$TMP_REPO/far/away" "$TMP_REPO/run/lnk"
expect_block "(r28) parent of a linked directory" "$HOOK" "$(note_to note.md "$RUN_CD $TMP_REPO/run/lnk/..${NL}")"
SAVED_HOME=$HOME
export HOME=''
expect_block "(r29) home path with an empty HOME" "$HOOK" "$(note_to note.md "$RUN_CD ~${NL}")"
export HOME=$SAVED_HOME
expect_pass "(r30) home path with a normal HOME" "$HOOK" "$(note_to new-note-r30.md "cd ~${NL}")"
expect_pass "(r27) absolute cd to a directory without the note" "$HOOK" "$(note_to note.md "$RUN_CD $TMP_REPO/run/sub${NL}")"
expect_pass "(r22) note onto an existing plain file" "$HOOK" "$(note_to plain.md)"
expect_block "(r14) note copied onto an executable" "$HOOK" "$(note_payload "$NOTE${NL}cat note.md > /usr/local/bin/gh${NL}gh pr view 5")"
expect_block "(r15) note copied to a script" "$HOOK" "$(note_payload "$NOTE${NL}cat note.md > run.sh")"
expect_block "(r16) note appended to a git hook" "$HOOK" "$(note_payload "$NOTE${NL}head note.md >> .git/hooks/post-index-change")"

# --- escape hatches ---

# Trailer escape: add an Authorized: trailer to the latest commit.
git commit -q --allow-empty -m "wip: prep for prod cleanup" -m "Authorized: prod data backfill per ticket #999"
expect_pass "(m) rm -rf / with Authorized: trailer" "$HOOK" "$(make_payload 'rm -rf /')"

# Reset trailer by adding a new commit without it.
git commit -q --allow-empty -m "wip: continue"
expect_block "(n) rm -rf / after trailer commit superseded" "$HOOK" "$(make_payload 'rm -rf /')"

# Allow-list escape (project-scoped).
mkdir -p .claude
echo '^aws s3 rm s3://dev-' > .claude/destructive-bash-allowlist.txt
expect_pass "(o) aws s3 rm s3://dev-bucket (allow-listed)" "$HOOK" "$(make_payload 'aws s3 rm s3://dev-bucket/key')"
expect_block "(p) aws s3 rm s3://prod-bucket (NOT allow-listed)" "$HOOK" "$(make_payload 'aws s3 rm s3://prod-bucket/key')"
rm -rf .claude

# Env-var escape.
expect_pass_env() {
    local name="$1" hook="$2" payload="$3"
    local out actual_exit
    out=$(printf '%s' "$payload" | CLAUDE_DESTRUCTIVE_BASH=allow bash "$hook" 2>&1)
    actual_exit=$?
    if [[ "$actual_exit" -eq 0 ]]; then
        _HARNESS_PASS=$((_HARNESS_PASS + 1))
        printf '  [PASS] %s (exit %d)\n' "$name" "$actual_exit"
    else
        _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
        _HARNESS_FAILED_NAMES+=("$name")
        printf '  [FAIL] %s (expected exit 0, got %d)\n' "$name" "$actual_exit"
        printf '         stderr/stdout: %s\n' "${out:0:300}"
    fi
}
expect_pass_env "(q) rm -rf / with CLAUDE_DESTRUCTIVE_BASH=allow" "$HOOK" "$(make_payload 'rm -rf /')"

report
