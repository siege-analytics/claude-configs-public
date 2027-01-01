#!/bin/bash
# Test: hooks/git/detect-ai-fingerprints.sh
#
# Sets up an isolated temp git repo, makes commits with different message
# shapes, and asserts the hook blocks or passes as expected.

set -uo pipefail

SCRIPT_DIR=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO_ROOT=$(cd "$SCRIPT_DIR/../.." && pwd)
HOOK="$REPO_ROOT/hooks/git/detect-ai-fingerprints.sh"

# shellcheck source=./run_scenarios.sh
source "$SCRIPT_DIR/run_scenarios.sh"

# Set up an isolated git repo with the scanner reachable from this checkout.
TMP_REPO=$(mktemp -d)
trap 'rm -rf "$TMP_REPO"' EXIT
cd "$TMP_REPO"
git init -q
git config user.email "t@example.test"
git config user.name "test"

commit_with_body() {
    local subject="$1"
    local body="$2"
    echo "$RANDOM" > scratch.txt
    git add scratch.txt
    git commit -q -m "$subject" -m "$body"
}

make_payload() {
    local cmd="$1"
    printf '{"tool_input":{"command":"%s"},"cwd":"%s"}' "$cmd" "$TMP_REPO"
}

# Scenario (a): clean commit body, push -> PASS
commit_with_body "fix: clean subject" "Plain ASCII body with no banned tokens."
expect_pass "(a) clean commit body" "$HOOK" "$(make_payload 'g'$'i''t push origin main')"

# Scenario (b): em-dash in body, push -> BLOCK
commit_with_body "fix: em-dash subject" "This body has an em—dash in it."
expect_block "(b) em-dash in body" "$HOOK" "$(make_payload 'g'$'i''t push origin main')"

# Scenario (c): banned adverb in body, push -> BLOCK
commit_with_body "fix: adverb subject" "This intentionally tests the adverb rule."
expect_block "(c) banned adverb in body" "$HOOK" "$(make_payload 'g'$'i''t push origin main')"

# Scenario (d): structured Why:/How to apply: block in body -> BLOCK
commit_with_body "fix: structured" $'Body line.\n\nWhy: rationale text here.\nHow to apply: do the thing.'
expect_block "(d) structured Why/How to apply" "$HOOK" "$(make_payload 'g'$'i''t push origin main')"

# Scenario (e): non-trigger command -> PASS silently regardless of body
commit_with_body "fix: em-dash subject 2" "Another em—dash body."
expect_pass "(e) non-trigger command (git status)" "$HOOK" "$(make_payload 'g'$'i''t status')"

# Scenarios (f)-(k): changed Python tests that cannot fail (#1939). The branch
# is compared with origin/develop; only tests it touches count.
git config core.excludesFile /dev/null
PUSH="$(make_payload 'g'$'i''t push origin topic')"
commit_tests() {
    git add tests
    git commit -q -m "test: totals" -m "Plain ASCII body." || { echo "fixture setup failed" >&2; exit 1; }
}
mkdir -p tests
printf 'def test_old():\n    total([1])\n\n\ndef test_kept():\n    assert total([1]) == 1\n' > tests/test_total.py
commit_tests
git update-ref refs/remotes/origin/develop HEAD
git checkout -q -b topic
printf '\n\ndef test_good():\n    assert total([2]) == 2\n' >> tests/test_total.py
commit_tests
expect_pass "(f) old hollow test does not block a new good test" "$HOOK" "$PUSH"
printf '\n\ndef test_bad():\n    total([3])\n' >> tests/test_total.py
commit_tests
expect_block "(g) new test without an assertion" "$HOOK" "$PUSH"
mkdir -p sub
SUBDIR_PUSH=$(printf '{"tool_input":{"command":"%s"},"cwd":"%s"}' 'g'$'i''t push origin topic' "$TMP_REPO/sub")
expect_block "(g2) the same push from a subdirectory" "$HOOK" "$SUBDIR_PUSH"
expect_pass "(g3) merging another PR from this checkout" "$HOOK" "$(make_payload 'gh pr merge 5')"
commit_with_body "docs: later commit" "Plain ASCII body."
expect_block "(h) hollow test in an earlier commit of the branch" "$HOOK" "$PUSH"
printf '\n\ndef test_bad():\n    assert total([3]) == 3\n' > tests/test_total.py
commit_tests
expect_pass "(i) the same test once it checks a result" "$HOOK" "$PUSH"
printf 'def test_bad(:\n' > tests/test_total.py
commit_tests
expect_pass "(j) unparseable test is reported as not scanned, not as hollow" "$HOOK" "$PUSH"
git update-ref -d refs/remotes/origin/develop
printf 'def test_bad():\n    total([3])\n' > tests/test_total.py
commit_tests
expect_pass "(k) no shared branch to compare with" "$HOOK" "$PUSH"

# Note: the hook walks up from its OWN install location to find scan.sh,
# not from the target repo. There's no scenario for "scanner missing" --
# the scanner is always reachable from the hook's own checkout. Skipping
# that scenario.

report
