#!/usr/bin/env bash
set -uo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
source "$ROOT/hooks/_test/run_scenarios.sh"
HOOK="$ROOT/hooks/agent-comms/spawn-guard.sh"

payload() {
  python3 - "$1" "$ROOT" <<'PY'
import json, sys
print(json.dumps({"cwd": sys.argv[2], "tool_input": json.loads(sys.argv[1])}))
PY
}

expect_pass \
  "help request passes" \
  "$HOOK" \
  "$(payload '{"help": true}')"

expect_block \
  "review spawn missing explicit contract blocks" \
  "$HOOK" \
  "$(payload '{"name":"GPT review","prompt":"Review this diff and return findings.","model":"pi/gpt-5.5"}')"

expect_block \
  "session spawn without explicit provider connection blocks" \
  "$HOOK" \
  "$(payload '{"name":"Data extraction","prompt":"Use RESOLVER.md and spawn-protocol. Extract local facts; no reply tools needed.","permissionMode":"allow-all","labels":["research"],"model":"pi/gpt-6.2-astra","thinkingLevel":"medium","enabledSourceSlugs":[]}')"

expect_block \
  "session spawn with blank provider connection blocks" \
  "$HOOK" \
  "$(payload '{"name":"Data extraction","prompt":"Use RESOLVER.md and spawn-protocol. Extract local facts; no reply tools needed.","permissionMode":"allow-all","labels":["research"],"model":"pi/gpt-6.2-astra","llmConnection":"  ","thinkingLevel":"medium","enabledSourceSlugs":[]}')"

expect_block \
  "session spawn with padded provider connection blocks" \
  "$HOOK" \
  "$(payload '{"name":"Data extraction","prompt":"Use RESOLVER.md and spawn-protocol. Extract local facts; no reply tools needed.","permissionMode":"allow-all","labels":["research"],"model":"pi/gpt-6.2-astra","llmConnection":" chatgpt-plus ","thinkingLevel":"medium","enabledSourceSlugs":[]}')"

expect_block \
  "review spawn missing labels blocks" \
  "$HOOK" \
  "$(payload '{"name":"Review","prompt":"Review with RULES_BUNDLE and send_agent_message findings then set_session_status needs-review.","permissionMode":"allow-all","model":"pi/gpt-5.5","thinkingLevel":"high","enabledSourceSlugs":[]}')"

expect_block \
  "review spawn with empty labels blocks" \
  "$HOOK" \
  "$(payload '{"name":"Review","prompt":"Review with RULES_BUNDLE and send_agent_message findings then set_session_status needs-review.","permissionMode":"allow-all","labels":[],"model":"pi/gpt-5.5","thinkingLevel":"high","enabledSourceSlugs":[]}')"

expect_block \
  "review spawn with non-array labels blocks" \
  "$HOOK" \
  "$(payload '{"name":"Review","prompt":"Review with RULES_BUNDLE and send_agent_message findings then set_session_status needs-review.","permissionMode":"allow-all","labels":"content","model":"pi/gpt-5.5","thinkingLevel":"high","enabledSourceSlugs":[]}')"

expect_block \
  "review spawn with weak model blocks" \
  "$HOOK" \
  "$(payload '{"name":"Review","prompt":"Review with RULES_BUNDLE and send_agent_message findings then set_session_status needs-review.","permissionMode":"allow-all","labels":["content","research"],"model":"pi/gpt-5.4-mini","thinkingLevel":"high","enabledSourceSlugs":[]}')"

expect_block \
  "review spawn without rules binding blocks" \
  "$HOOK" \
  "$(payload '{"name":"Review","prompt":"Review and send_agent_message findings then set_session_status needs-review.","permissionMode":"allow-all","labels":["content","research"],"model":"pi/gpt-5.5","thinkingLevel":"high","enabledSourceSlugs":[]}')"

expect_block \
  "review spawn with non-reasoning model blocks" \
  "$HOOK" \
  "$(payload '{"name":"Review","prompt":"Review with RULES_BUNDLE and send_agent_message findings then set_session_status needs-review.","permissionMode":"allow-all","labels":["content","research"],"model":"gpt-4o","thinkingLevel":"high","enabledSourceSlugs":[]}')"

expect_pass \
  "review spawn with explicit provider connection and rules contract passes" \
  "$HOOK" \
  "$(payload '{"name":"GPT-5.5 review","prompt":"Review using RULES_BUNDLE and session-coordination. Send findings by send_agent_message and call set_session_status needs-review.","permissionMode":"allow-all","labels":["content","research"],"model":"pi/gpt-5.5","llmConnection":"chatgpt-plus","thinkingLevel":"high","enabledSourceSlugs":[]}')"

expect_pass \
  "non-review work with explicit off reasoning and sources passes" \
  "$HOOK" \
  "$(payload '{"name":"Data extraction","prompt":"Use RESOLVER.md and spawn-protocol. Extract local facts; no reply tools needed.","permissionMode":"allow-all","labels":["research"],"model":"claude-sonnet-5","llmConnection":"claude-max","thinkingLevel":"off","enabledSourceSlugs":[]}')"

payload_with_root() {
  python3 - "$ROOT" "$1" <<'PY'
import json, sys
root, kind = sys.argv[1:3]
prompts = {
  "no-worktree": "Use RESOLVER.md and spawn-protocol. Implement fix 248 and commit changes.",
  "with-worktree": "Use RESOLVER.md and spawn-protocol. Create a git worktree first, then implement fix 248 and commit changes there.",
  "read-only": "Use RESOLVER.md and spawn-protocol. Review only; do not modify files and send_agent_message findings then set_session_status needs-review.",
}
models = {"read-only": "claude-opus-4-8"}
thinking = {"read-only": "high"}
print(json.dumps({"cwd": root, "tool_input": {
  "name": "Read-only review" if kind == "read-only" else "Implementation",
  "prompt": prompts[kind],
  "permissionMode": "allow-all",
  "model": models.get(kind, "claude-sonnet-5"),
  "llmConnection": "claude-max",
  "thinkingLevel": thinking.get(kind, "medium"),
  "enabledSourceSlugs": [],
  "labels": ["content", "research"] if kind == "read-only" else ["implementation"],
  "workingDirectory": root,
}}))
PY
}

expect_block \
  "write-capable git child without worktree blocks" \
  "$HOOK" \
  "$(payload_with_root no-worktree)"

expect_block \
  "write-capable git child with inherited working directory blocks" \
  "$HOOK" \
  "$(payload '{"name":"Implementation","prompt":"Use RESOLVER.md and spawn-protocol. Implement fix 248 and commit changes.","permissionMode":"allow-all","labels":["implementation"],"model":"claude-sonnet-5","thinkingLevel":"medium","enabledSourceSlugs":[]}')"

expect_block \
  "worktree promise does not isolate a write-capable child" \
  "$HOOK" \
  "$(payload_with_root with-worktree)"

expect_pass \
  "read-only git child without worktree passes" \
  "$HOOK" \
  "$(payload_with_root read-only)"

python3 "$ROOT/hooks/_test/spawn_worktree_isolation.py" || exit 1

report
