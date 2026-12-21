#!/bin/bash
# Test: hooks/git/pr-base-guard.sh
#
# Exercises the develop-guard mechanical enforcement at PreToolUse on
# the GitHub CLI PR-create command. Blocks when base is main-role and
# head is not develop-role / release/* / promote/* / hotfix/* AND no
# bypass label is present.

set -uo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_ROOT=$(cd "$SCRIPT_DIR/../.." && pwd)
HOOK="$REPO_ROOT/hooks/git/pr-base-guard.sh"

# shellcheck source=./run_scenarios.sh
source "$SCRIPT_DIR/run_scenarios.sh"

# Isolated git repo so the head-branch check has somewhere to read from.
TMP_REPO=$(mktemp -d)
trap 'rm -rf "$TMP_REPO"' EXIT
cd "$TMP_REPO"
git init -q -b main
git config user.email "t@example.test"
git config user.name "test"
echo seed > scratch.txt
git add -A
git commit -q -m "seed"

make_payload() {
    # $1 = command, $2 = HEAD branch to switch to before checking
    git checkout -q -B "$2" 2>/dev/null
    python3 -c 'import json,sys; print(json.dumps({"tool_input":{"command":sys.argv[1]},"cwd":sys.argv[2]}))' "$1" "$TMP_REPO"
}

payload_for_cwd() {
    python3 -c 'import json,sys; print(json.dumps({"tool_input":{"command":sys.argv[1]},"cwd":sys.argv[2]}))' "$1" "$2"
}

expect_route() {
    local name="$1" payload="$2" expected="$3" actual
    actual=$(printf '%s' "$payload" | PR_BASE_GUARD_CLASSIFY=1 bash "$HOOK" 2>/dev/null)
    if [[ "$actual" == "$expected" ]]; then
        _HARNESS_PASS=$((_HARNESS_PASS + 1))
        printf '  [PASS] %s (route %s)\n' "$name" "${actual:-unresolved}"
    else
        _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
        _HARNESS_FAILED_NAMES+=("$name")
        printf '  [FAIL] %s (expected route %s, got %s)\n' "$name" "${expected:-unresolved}" "${actual:-unresolved}"
    fi
}

# Mock repo-default lookup so explicit selectors can be distinguished from
# the checkout's repository. The selected repository has main; cwd defaults
# to develop. Without selector propagation these feature heads appear safe.
MOCK_BIN="$TMP_REPO/mock-bin"
mkdir -p "$MOCK_BIN"
cat > "$MOCK_BIN/gh" <<'EOF'
#!/bin/sh
selected=0
for arg in "$@"; do
    [ "$arg" = "owner/target" ] && selected=1
    [ "$arg" = "owner/develop-target" ] && selected=2
done
if [ "$selected" = 1 ]; then
    printf main
elif [ "$selected" = 2 ]; then
    printf develop
elif [ "${GH_REPO:-}" = "owner/target" ]; then
    printf main
elif [ "${GH_REPO:-}" = "owner/develop-target" ]; then
    printf develop
elif [ "${MOCK_DEFAULT:-}" = "main" ]; then
    printf main
else
    printf develop
fi
EOF
chmod +x "$MOCK_BIN/gh"
cat > "$MOCK_BIN/glab" <<'EOF'
#!/bin/sh
selected=0
for arg in "$@"; do
    [ "$arg" = "group/target" ] && selected=1
done
if [ "$selected" = 1 ]; then
    printf '{"default_branch":"main"}'
else
    printf '{"default_branch":"develop"}'
fi
EOF
chmod +x "$MOCK_BIN/glab"

# --- BLOCKS: feature head + main-role base, no bypass ---

expect_block "(a) feature/foo -> main" "$HOOK" \
    "$(make_payload 'gh pr create --base main --title x' 'feature/foo')"
expect_block "(b) feature/foo -> main with --base=main equals form" "$HOOK" \
    "$(make_payload 'gh pr create --base=main --title x' 'feature/foo')"
expect_block "(c) feature/foo -> master" "$HOOK" \
    "$(make_payload 'gh pr create --base master --title x' 'feature/foo')"
expect_block "(d) feature/foo -> production" "$HOOK" \
    "$(make_payload 'gh pr create --base production --title x' 'feature/foo')"
expect_block "(e) bugfix/123 -> main with -B short form" "$HOOK" \
    "$(make_payload 'gh pr create -B main --title x' 'bugfix/123')"
expect_block "(f) docs/architecture -> main (the actual SW#251/#252 shape)" "$HOOK" \
    "$(make_payload 'gh pr create --base main --title x' 'docs/architecture-warehouse-first')"

# --- ALLOWS: develop-role heads ---

expect_pass "(g) develop -> main (canonical promote)" "$HOOK" \
    "$(make_payload 'gh pr create --base main --title x' 'develop')"
expect_pass "(h) dev -> main (synonym)" "$HOOK" \
    "$(make_payload 'gh pr create --base main --title x' 'dev')"
expect_pass "(i) staging -> main (synonym)" "$HOOK" \
    "$(make_payload 'gh pr create --base main --title x' 'staging')"
expect_pass "(j) next -> main (synonym)" "$HOOK" \
    "$(make_payload 'gh pr create --base main --title x' 'next')"

# --- ALLOWS: release/promote/hotfix shapes ---

expect_pass "(k) release/v2.1.0 -> main" "$HOOK" \
    "$(make_payload 'gh pr create --base main --title x' 'release/v2.1.0')"
expect_pass "(l) promote/develop-to-main -> main" "$HOOK" \
    "$(make_payload 'gh pr create --base main --title x' 'promote/develop-to-main')"
expect_pass "(m) hotfix/critical-bug -> main" "$HOOK" \
    "$(make_payload 'gh pr create --base main --title x' 'hotfix/critical-bug')"

# --- ALLOWS: explicit bypass label ---

expect_pass "(n) feature/foo -> main WITH hotfix-direct-to-main label" "$HOOK" \
    "$(make_payload 'gh pr create --base main --title x --label hotfix-direct-to-main' 'feature/foo')"
expect_pass "(o) feature/foo -> main WITH --label=hotfix-direct-to-main equals form" "$HOOK" \
    "$(make_payload 'gh pr create --base main --label=hotfix-direct-to-main --title x' 'feature/foo')"

# --- ALLOWS: non-main-role base (feature -> develop) ---

expect_pass "(p) feature/foo -> develop" "$HOOK" \
    "$(make_payload 'gh pr create --base develop --title x' 'feature/foo')"
expect_pass "(q) feature/foo -> integration" "$HOOK" \
    "$(make_payload 'gh pr create --base integration --title x' 'feature/foo')"

# --- ALLOWS: non-gh-pr-create commands ---

expect_pass "(r) git status (not a PR-create)" "$HOOK" \
    "$(make_payload 'git status' 'feature/foo')"
expect_pass "(s) gh pr list (not pr create)" "$HOOK" \
    "$(make_payload 'gh pr list --base main' 'feature/foo')"
expect_pass "(t) gh pr merge (not pr create)" "$HOOK" \
    "$(make_payload 'gh pr merge 99 --base main' 'feature/foo')"

# --- YIELDS: multi-cd / chained commands (safety posture) ---

expect_pass "(u) chained command with newline yields" "$HOOK" \
    "$(make_payload $'cd /tmp\ngh pr create --base main' 'feature/foo')"

# A literal leading cd into a registered worktree of the same repository has
# an unambiguous target and should classify against that worktree's head.
# Keep the caller's commit valid and the worktree's candidate distinct so the
# self-review hook must identify which checkout actually owns the PR action.
git -C "$TMP_REPO" commit --allow-empty -q -m $'fix: reviewed outer fixture #1770\n\nReview-Tier: A\nSelf-Review: outer fixture reviewed'
OUTER_HEAD=$(git -C "$TMP_REPO" rev-parse HEAD)
TASK_WORKTREE="$TMP_REPO-task-worktree"
git -C "$TMP_REPO" worktree add -q -b bugfix/task-worktree-route "$TASK_WORKTREE" HEAD
git -C "$TASK_WORKTREE" commit --allow-empty -q -m 'unreviewed worktree candidate'
TASK_HEAD=$(git -C "$TASK_WORKTREE" rev-parse HEAD)
if [[ "$TASK_HEAD" != "$OUTER_HEAD" ]]; then
    _HARNESS_PASS=$((_HARNESS_PASS + 1))
    echo "  [PASS] (u1) linked worktree has a distinct candidate commit"
else
    _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
    _HARNESS_FAILED_NAMES+=("(u1) linked worktree has a distinct candidate commit")
    echo "  [FAIL] (u1) linked worktree unexpectedly shares the caller commit"
fi
TASK_SUBDIR="$TASK_WORKTREE/subdir"
mkdir -p "$TASK_SUBDIR"
COMPOUND_PR="cd $TASK_WORKTREE && CCP_TASK_ID=fixture-task gh pr create --repo siege-analytics/claude-configs-public --base develop --head bugfix/task-worktree-route --title x --body-file pr-body.md"
expect_route "(u2) linked worktree compound resolves to its own PR route" \
    "$(payload_for_cwd "$COMPOUND_PR" "$TASK_SUBDIR")" "not-main-role"
expect_route "(u3) direct command from linked worktree resolves to same route" \
    "$(payload_for_cwd 'CCP_TASK_ID=fixture-task gh pr create --repo siege-analytics/claude-configs-public --base develop --head bugfix/task-worktree-route --title x --body-file pr-body.md' "$TASK_SUBDIR")" "not-main-role"

PUBLICATION=$(printf '%s' "$COMPOUND_PR" | python3 "$REPO_ROOT/hooks/lib/command-text.py" --publication "$TASK_SUBDIR")
PUBLICATION_CWD=$(printf '%s' "$PUBLICATION" | python3 -c 'import json,sys; print(json.load(sys.stdin)["cwd"])')
if [[ "$(cd "$PUBLICATION_CWD" && pwd -P)" == "$(cd "$TASK_WORKTREE" && pwd -P)" && "$(git -C "$PUBLICATION_CWD" rev-parse HEAD)" == "$TASK_HEAD" && "$TASK_HEAD" != "$OUTER_HEAD" ]]; then
    _HARNESS_PASS=$((_HARNESS_PASS + 1))
    echo "  [PASS] (u4) publication review selects the distinct linked worktree commit"
else
    _HARNESS_FAIL=$((_HARNESS_FAIL + 1))
    _HARNESS_FAILED_NAMES+=("(u4) publication review selects the distinct linked worktree commit")
    printf '  [FAIL] (u4) publication cwd %s did not match %s\n' "$PUBLICATION_CWD" "$TASK_WORKTREE"
fi

OUTER_PR="CCP_TASK_ID=fixture-task gh pr create --repo siege-analytics/claude-configs-public --base develop --head bugfix/task-worktree-route --title x --body-file pr-body.md"
expect_pass "(u4a) self-review passes the valid caller commit" "$REPO_ROOT/hooks/git/self-review.sh" \
    "$(payload_for_cwd "$OUTER_PR" "$TMP_REPO")"
expect_block_because "(u4b) self-review checks the distinct worktree commit" "$REPO_ROOT/hooks/git/self-review.sh" \
    "$(payload_for_cwd "$COMPOUND_PR" "$TASK_SUBDIR")" "Self-Review:"
DIRECT_TASK_PR="CCP_TASK_ID=fixture-task gh pr create --repo siege-analytics/claude-configs-public --base develop --head bugfix/task-worktree-route --title x --body-file pr-body.md"
expect_block_because "(u4c) direct subdirectory publication checks the worktree commit" "$REPO_ROOT/hooks/git/self-review.sh" \
    "$(payload_for_cwd "$DIRECT_TASK_PR" "$TASK_SUBDIR")" "Self-Review:"

OTHER_REPO="$TMP_REPO-other"
mkdir -p "$OTHER_REPO"
git -C "$OTHER_REPO" init -q -b feature/other
git -C "$OTHER_REPO" config user.email "other@example.test"
git -C "$OTHER_REPO" config user.name "other"
echo other > "$OTHER_REPO/other.txt"
git -C "$OTHER_REPO" add other.txt
git -C "$OTHER_REPO" commit -q -m other
expect_route "(u5) separate repository cd remains unresolved" \
    "$(payload_for_cwd "cd $OTHER_REPO && CCP_TASK_ID=fixture-task gh pr create --repo owner/repo --base develop --head feature/other --title x" "$TMP_REPO")" ""
expect_route "(u6) dynamic cd remains unresolved" \
    "$(payload_for_cwd 'cd "$TASK_WORKTREE" && CCP_TASK_ID=fixture-task gh pr create --repo owner/repo --base develop --head bugfix/task-worktree-route --title x' "$TMP_REPO")" ""

# --- GitLab parity (CCP#201): glab mr create ---

expect_block "(v) glab feature/foo -> main (--target-branch)" "$HOOK" \
    "$(make_payload 'glab mr create --target-branch main --title x' 'feature/foo')"
expect_block "(w) glab feature/foo -> main (--target-branch=)" "$HOOK" \
    "$(make_payload 'glab mr create --target-branch=main --title x' 'feature/foo')"
expect_block "(x) glab feature/foo -> master (--target-branch)" "$HOOK" \
    "$(make_payload 'glab mr create --target-branch master --title x' 'feature/foo')"
expect_block "(y) glab feature/foo -> main with -b short" "$HOOK" \
    "$(make_payload 'glab mr create -b main --title x' 'feature/foo')"
expect_pass "(z) glab develop -> main" "$HOOK" \
    "$(make_payload 'glab mr create --target-branch main --title x' 'develop')"
expect_pass "(aa) glab release/v1 -> main" "$HOOK" \
    "$(make_payload 'glab mr create --target-branch main --title x' 'release/v1')"
expect_pass "(aa2) gh release-backport/slug -> main proposal shape" "$HOOK" \
    "$(make_payload 'gh pr create --base main --title x' 'release-backport/slug')"
expect_pass "(ab) glab promote/develop-to-main -> main" "$HOOK" \
    "$(make_payload 'glab mr create --target-branch main --title x' 'promote/develop-to-main')"
expect_pass "(ac) glab feature/foo -> main WITH hotfix-direct-to-main label" "$HOOK" \
    "$(make_payload 'glab mr create --target-branch main --title x --label hotfix-direct-to-main' 'feature/foo')"
expect_pass "(ad) glab feature/foo -> develop" "$HOOK" \
    "$(make_payload 'glab mr create --target-branch develop --title x' 'feature/foo')"
expect_pass "(ae) glab mr list (not mr create)" "$HOOK" \
    "$(make_payload 'glab mr list --target-branch main' 'feature/foo')"
expect_block "(ae2) glab long and short target aliases cannot disagree" "$HOOK" \
    "$(make_payload 'glab mr create --target-branch develop -b main --source-branch develop --title x' 'develop')"
expect_block "(ae3) glab long and short source aliases cannot disagree" "$HOOK" \
    "$(make_payload 'glab mr create --target-branch main --source-branch promote/foo -s feature/foo --title x' 'develop')"
expect_block "(ae4) glab -s source-branch selector blocks feature head" "$HOOK" \
    "$(make_payload 'glab mr create --target-branch main -s feature/foo --title x' 'develop')"
expect_block "(ae5) attached glab -b/-s selectors cannot hide main route" "$HOOK" \
    "$(make_payload 'glab mr create -bmain -sfeature/foo --title x' 'develop')"
expect_block "(ae6) glab -H head repository is not a source-branch selector" "$HOOK" \
    "$(make_payload 'glab mr create -b main -H group/project -s feature/foo --title x' 'develop')"
expect_block "(ae7) glab mr new alias enforces the main-route source policy" "$HOOK" \
    "$(make_payload 'glab mr new --target-branch main --source-branch feature/foo --title x' 'develop')"
expect_pass "(ae8) glab mr new alias accepts develop-to-main promotion" "$HOOK" \
    "$(make_payload 'glab mr new --target-branch main --source-branch promote/ready --title x' 'feature/foo')"

# --- #648: false positive on gh issue create with 'gh pr create' inside --body ---
#
# The bug: TRIGGER at hooks/git/pr-base-guard.sh:37 matches 'gh pr create' as a
# substring anywhere in the command, including inside a single-quoted body
# passed to `gh issue create --body`. This produces spurious blocks on
# innocent commands that just happen to reference the CLI in their body prose.

expect_pass "(af) #648: gh issue create with 'gh pr create' inside --body body" "$HOOK" \
    "$(make_payload $'gh issue create --title x --body \'use gh pr create --base main\'' 'feature/foo')"
expect_pass "(af2) quoted PR body --base main does not override real develop base" "$HOOK" \
    "$(make_payload $'gh pr create --body \'example says --base main\' --base develop --head feature/foo --title x' 'feature/foo')"

# --- #648: read --head arg instead of git branch when passed ---
#
# The bug: HEAD_BRANCH at hooks/git/pr-base-guard.sh:142 reads `git rev-parse
# --abbrev-ref HEAD` on EFFECTIVE_CWD. If the operator passes --head explicitly
# to gh, that arg must win over the cwd branch. Otherwise a cwd on a feature
# branch spuriously blocks a promote/* --head PR the operator intended.

expect_pass "(ag) #648: --head promote/foo wins over cwd feature/foo branch" "$HOOK" \
    "$(make_payload 'gh pr create --base main --head promote/foo --title x' 'feature/foo')"

expect_block "(ag2) duplicate --base selectors are ambiguous" "$HOOK" \
    "$(make_payload 'gh pr create --base develop --base main --head develop --title x' 'develop')"

expect_block "(ag3) duplicate --head selectors are ambiguous" "$HOOK" \
    "$(make_payload 'gh pr create --base main --head develop --head feature/x --title x' 'develop')"

expect_block "(ag4) long and short --base aliases cannot disagree" "$HOOK" \
    "$(make_payload 'gh pr create --base develop -B main --head develop --title x' 'develop')"

expect_block "(ag5) long and short --head aliases cannot disagree" "$HOOK" \
    "$(make_payload 'gh pr create --base main --head promote/foo -H feature/foo --title x' 'develop')"

expect_block "(ag6) quoted shell fragments cannot hide the effective --head" "$HOOK" \
    "$(make_payload 'gh pr create --base main --he"ad" feature/foo --title x' 'develop')"

expect_block "(ag7) quoted shell fragments cannot hide the PR subcommand" "$HOOK" \
    "$(make_payload 'gh pr cr"eate" --base main --head feature/foo --title x' 'develop')"

expect_block "(ag8) gh -R global repo selector cannot hide main PR route" "$HOOK" \
    "$(make_payload 'gh -R owner/repo pr create --base main --head feature/foo --title x' 'develop')"
PATH="$MOCK_BIN:$PATH" expect_block "(ag8a) -R= global repo selector is parsed" "$HOOK" \
    "$(make_payload 'gh -R=owner/target pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" expect_block "(ag8b) # inside unquoted title word remains literal" "$HOOK" \
    "$(make_payload 'gh pr create --base main --head feature/foo --title docs#intro' 'feature/foo')"
expect_block "(ag8b2) escaped title space keeps # inside the shell word" "$HOOK" \
    "$(make_payload 'gh pr create --title foo\ #bar --base main --head feature/foo' 'develop')"
expect_pass "(ag8c) real shell comment cannot add selectors" "$HOOK" \
    "$(make_payload $'gh pr create --base develop --head feature/foo --title x # --base main\n' 'feature/foo')"

expect_block "(ag9) gh --repo global selector cannot hide main PR route" "$HOOK" \
    "$(make_payload 'gh --repo owner/repo pr create --base main --head feature/foo --title x' 'develop')"

expect_pass "(ag9a) gh pr -R before create accepts a valid promotion source" "$HOOK" \
    "$(make_payload 'gh pr -R owner/repo create --base main --head promote/reviewable --title x' 'feature/foo')"

expect_block "(ag9b) gh pr --repo before create still rejects a feature source" "$HOOK" \
    "$(make_payload 'gh pr --repo owner/repo create --base main --head feature/foo --title x' 'develop')"

expect_block "(ag10) env assignment cannot hide main PR route" "$HOOK" \
    "$(make_payload 'env FOO=bar gh -R owner/repo pr create --base main --head feature/foo --title x' 'develop')"

expect_block "(ag11) env -i assignments cannot hide main PR route" "$HOOK" \
    "$(make_payload 'env -i FOO=bar gh -R owner/repo pr create --base main --head feature/foo --title x' 'develop')"

expect_block "(ag12) unknown env wrapper is rejected when target cannot be resolved" "$HOOK" \
    "$(make_payload 'env --unknown gh -R owner/repo pr create --base main --head feature/foo --title x' 'develop')"

expect_block "(ag13) env split string cannot hide the wrapped PR route" "$HOOK" \
    "$(make_payload 'env -S "gh -R owner/repo pr create --base main --head feature/foo --title x"' 'develop')"

expect_block "(ag14) unknown gh global option cannot hide a main PR route" "$HOOK" \
    "$(make_payload 'gh --future-option pr create --base main --head feature/foo --title x' 'develop')"

expect_block "(ag15) command wrapper cannot hide a main PR route" "$HOOK" \
    "$(make_payload 'command gh -R owner/repo pr create --base main --head feature/foo --title x' 'develop')"

expect_block "(ag16) exec wrapper cannot hide a main PR route" "$HOOK" \
    "$(make_payload 'exec gh -R owner/repo pr create --base main --head feature/foo --title x' 'develop')"

expect_block "(ag17) time wrapper cannot hide a main PR route" "$HOOK" \
    "$(make_payload 'time gh -R owner/repo pr create --base main --head feature/foo --title x' 'develop')"

expect_block "(ag18) timeout wrapper cannot hide a main PR route" "$HOOK" \
    "$(make_payload 'timeout 5 gh -R owner/repo pr create --base main --head feature/foo --title x' 'develop')"

expect_pass "(ag19) gh PR help is read-only and allowed from a feature branch" "$HOOK" \
    "$(make_payload 'gh pr create --help' 'feature/foo')"

expect_pass "(ag20) glab MR help is read-only and allowed from a feature branch" "$HOOK" \
    "$(make_payload 'glab mr create --target-branch main --source-branch feature/foo --help' 'feature/foo')"

expect_block "(ag21) gh pr new alias enforces the main-route source policy" "$HOOK" \
    "$(make_payload 'gh pr new --base main --head feature/foo --title x' 'develop')"

expect_pass "(ag22) gh pr new alias accepts develop-to-main promotion" "$HOOK" \
    "$(make_payload 'gh pr new --base main --head promote/reviewable --title x' 'feature/foo')"

expect_pass "(ag23) gh pr new help is read-only" "$HOOK" \
    "$(make_payload 'gh pr new --help' 'feature/foo')"

expect_pass "(ag24) gh global help before subcommand is read-only" "$HOOK" \
    "$(make_payload 'gh --help pr create' 'feature/foo')"

expect_pass "(ag25) glab global help before subcommand is read-only" "$HOOK" \
    "$(make_payload 'glab --help mr create' 'feature/foo')"

expect_pass "(ag26) gh cross-fork promotion head classifies its branch suffix" "$HOOK" \
    "$(make_payload 'gh pr create --base main --head owner:promote/reviewable --title x' 'feature/foo')"

expect_block "(ag27) gh cross-fork feature head remains blocked" "$HOOK" \
    "$(make_payload 'gh pr create --base main --head owner:feature/foo --title x' 'develop')"

expect_block "(ag28) malformed multi-colon gh head is rejected" "$HOOK" \
    "$(make_payload 'gh pr create --base main --head owner:team:promote/foo --title x' 'develop')"

expect_pass "(ah) #648: --head release/v1 wins over cwd feature/foo branch" "$HOOK" \
    "$(make_payload 'gh pr create --base main --head release/v1 --title x' 'feature/foo')"

expect_block "(ai) #648: --head feature/y on cwd promote/x still blocks (head arg wins)" "$HOOK" \
    "$(make_payload 'gh pr create --base main --head feature/y --title x' 'promote/x')"

# GitHub CLI's omitted-base precedence is explicit --base, then
# branch.<effective-head>.gh-merge-base, then repository default.
git config branch.feature/configured-main.gh-merge-base main
expect_block "(aj) configured gh-merge-base main is enforced when --base is omitted" "$HOOK" \
    "$(make_payload 'gh pr create --head feature/configured-main --title x' 'develop')"
expect_pass "(ak) explicit --base takes precedence over configured gh-merge-base" "$HOOK" \
    "$(make_payload 'gh pr create --base develop --head feature/configured-main --title x' 'develop')"
git config branch.feature/configured-main.gh-merge-base develop
PATH="$MOCK_BIN:$PATH" MOCK_DEFAULT=main expect_pass "(al) configured develop base is used for explicit --head" "$HOOK" \
    "$(make_payload 'gh pr create --head owner:feature/configured-main --title x' 'feature/cwd')"
git config branch.feature/configured-main.gh-merge-base main
expect_block "(am) explicit cross-fork head uses its branch gh-merge-base" "$HOOK" \
    "$(make_payload 'gh pr create --head owner:feature/configured-main --title x' 'develop')"
expect_block "(an) attached -B value cannot hide a main base" "$HOOK" \
    "$(make_payload 'gh pr create -Bmain --head feature/foo --title x' 'develop')"
expect_block "(ao) attached -H value cannot hide a feature head" "$HOOK" \
    "$(make_payload 'gh pr create --base main -Hfeature/foo --title x' 'develop')"
expect_pass "(ap) attached -H promotion head is accepted" "$HOOK" \
    "$(make_payload 'gh pr create --base main -Hpromote/foo --title x' 'feature/cwd')"
PATH="$MOCK_BIN:$PATH" expect_block "(aq) global -R selects the repository whose default is main" "$HOOK" \
    "$(make_payload 'gh -R owner/target pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" expect_block "(ar) subcommand --repo selects the repository whose default is main" "$HOOK" \
    "$(make_payload 'gh pr create --repo owner/target --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" expect_block "(as) subcommand -R selects the repository whose default is main" "$HOOK" \
    "$(make_payload 'gh pr create -R owner/target --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" expect_block "(at) attached subcommand -R selects the repository whose default is main" "$HOOK" \
    "$(make_payload 'gh pr create -Rowner/target --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_block "(au) inherited GH_REPO default is respected when base is omitted" "$HOOK" \
    "$(make_payload 'gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" expect_block "(av) inline GH_REPO assignment is used for omitted base" "$HOOK" \
    "$(make_payload 'GH_REPO=owner/target gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" expect_block "(aw) env GH_REPO assignment is used for omitted base" "$HOOK" \
    "$(make_payload 'env GH_REPO=owner/target gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" expect_block "(ax) env -i GH_REPO assignment is used for omitted base" "$HOOK" \
    "$(make_payload 'env -i GH_REPO=owner/target gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_pass "(ay) env -i clears inherited GH_REPO for omitted base" "$HOOK" \
    "$(make_payload 'env -i gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_pass "(az) unset clears inherited GH_REPO for omitted base" "$HOOK" \
    "$(make_payload 'unset GH_REPO; gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_block "(az1) unset -f preserves inherited GH_REPO" "$HOOK" \
    "$(make_payload 'unset -f GH_REPO; gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_pass "(az2) unset -v clears inherited GH_REPO" "$HOOK" \
    "$(make_payload 'unset -v GH_REPO; gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_pass "(az2b) unset -- clears inherited GH_REPO" "$HOOK" \
    "$(make_payload 'unset -- GH_REPO; gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_block_because "(az2a) unknown unset option cannot clear inherited GH_REPO" "$HOOK" \
    "$(make_payload 'unset -Z GH_REPO; gh pr create --head feature/foo --title x' 'feature/foo')" \
    'route parsing could not bind'
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_block_because "(az2c) unset -n remains ambiguous for repository binding" "$HOOK" \
    "$(make_payload 'unset -n GH_REPO; gh pr create --head feature/foo --title x' 'feature/foo')" \
    'route parsing could not bind'
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_block "(az3) export in a pipeline does not persist GH_REPO" "$HOOK" \
    "$(make_payload 'export GH_REPO=owner/develop-target | true; gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_block "(az4) export in a background segment does not persist GH_REPO" "$HOOK" \
    "$(make_payload 'export GH_REPO=owner/develop-target & true; gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_block "(az4a) export in an AND-list later backgrounded does not persist GH_REPO" "$HOOK" \
    "$(make_payload 'export GH_REPO=owner/develop-target && true & gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_block "(az4b) export in a compound AND-list later backgrounded does not persist GH_REPO" "$HOOK" \
    "$(make_payload 'export GH_REPO=owner/develop-target && true && true & gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" MOCK_DEFAULT=main expect_pass "(az4c) export in a foreground AND-list persists across semicolon" "$HOOK" \
    "$(make_payload 'export GH_REPO=owner/develop-target && true; gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_block "(az4d) conditional export after false AND-list cannot spoof GH_REPO" "$HOOK" \
    "$(make_payload 'false && export GH_REPO=owner/develop-target; gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_block "(az4e) conditional export after true OR-list cannot spoof GH_REPO" "$HOOK" \
    "$(make_payload 'true || export GH_REPO=owner/develop-target; gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_pass "(az4f) explicit base makes conditional repository state irrelevant" "$HOOK" \
    "$(make_payload 'false && export GH_REPO=owner/develop-target; gh pr create --base develop --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_block "(az5) unset in a pipeline does not persist GH_REPO" "$HOOK" \
    "$(make_payload 'unset -v GH_REPO | true; gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" expect_block "(ba) export GH_REPO assignment is used for omitted base" "$HOOK" \
    "$(make_payload 'export GH_REPO=owner/target; gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" expect_pass "(bb) repository default is used when no override is selected" "$HOOK" \
    "$(make_payload 'gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" expect_pass "(bc) explicit target with develop default is classified from that target" "$HOOK" \
    "$(make_payload 'gh -R owner/develop-target pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/target expect_pass "(bc2) explicit selector overrides ambient GH_REPO in target lookup" "$HOOK" \
    "$(make_payload 'gh -R owner/develop-target pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" MOCK_DEFAULT=main expect_block "(bc3) selector on preceding read does not select create target" "$HOOK" \
    "$(make_payload 'gh -R owner/develop-target pr view 1; gh pr create --head feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" MOCK_DEFAULT=main expect_block_because "(bd) unexported assignment-only GH_REPO cannot spoof the target repo" "$HOOK" \
    "$(make_payload 'GH_REPO=owner/develop-target; gh pr create --head feature/foo --title x' 'feature/foo')" \
    'route parsing could not bind'
PATH="$MOCK_BIN:$PATH" GH_REPO=owner/develop-target expect_block_because "(be) assignment-only GH_REPO with inherited export state fails closed" "$HOOK" \
    "$(make_payload 'GH_REPO=owner/target; gh pr create --head feature/foo --title x' 'feature/foo')" \
    'route parsing could not bind'
PATH="$MOCK_BIN:$PATH" expect_block "(bf) glab --repo selects the MR target repository default" "$HOOK" \
    "$(make_payload 'glab mr create --repo group/target --source-branch feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" expect_block "(bg) glab -R selects the MR target repository default" "$HOOK" \
    "$(make_payload 'glab -R group/target mr create --source-branch feature/foo --title x' 'feature/foo')"
PATH="$MOCK_BIN:$PATH" expect_block "(bh) attached glab -R selects the MR target repository default" "$HOOK" \
    "$(make_payload 'glab -Rgroup/target mr create --source-branch feature/foo --title x' 'feature/foo')"

if [[ "${_HARNESS_FAIL:-0}" -gt 0 ]]; then
    printf '\nFAIL: %d test(s) failed.\n' "$_HARNESS_FAIL" >&2
    exit 1
fi
printf '\nALL PASS: %d scenarios passed.\n' "${_HARNESS_PASS:-0}"
