#!/usr/bin/env bash
# Hook: spawn-guard
# Enforces: RESOLVER.md spawn-protocol and session-coordination spawn discipline.
# Trigger: PreToolUse on mcp__session__spawn_session
#
# Blocks child-session spawns that rely on inherited defaults or omit the rule
# bundle/prompt contract needed to bind non-Claude runtimes in prose. This is a
# parent-side guard: it fires before an unhooked child runtime exists.
#
# Ref: claude-configs-public#609

set -uo pipefail
source "$(f="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/../lib/hook-path.sh"; [[ -f "$f" ]] && printf '%s' "$f" || printf /dev/null)"
export PATH="$PATH:/usr/local/bin:/opt/homebrew/bin"

INPUT=$(cat)

python3 - 3<<<"$INPUT" <<'PY'
import json
import os
import re
import stat
import subprocess
import sys

try:
    with os.fdopen(3, "rb") as stream:
        payload = json.load(stream)
except Exception:
    sys.exit(0)

tool_input = payload.get("tool_input") or {}
if tool_input.get("help") is True:
    sys.exit(0)

prompt = str(tool_input.get("prompt") or "")
name = str(tool_input.get("name") or "")
model = str(tool_input.get("model") or "")
raw_connection = tool_input.get("llmConnection")
connection = raw_connection.strip() if isinstance(raw_connection, str) else ""
permission = str(tool_input.get("permissionMode") or "")
thinking = str(tool_input.get("thinkingLevel") or "")
parent_directory = payload.get("cwd") or os.getcwd()
if not isinstance(parent_directory, str):
    parent_directory = os.getcwd()
# Craft selects worktreePath before workingDirectory and starts coding mode
# there. Validate exactly the effective path rather than the ignored field.
raw_worktree = tool_input.get("worktreePath")
path_field = "worktreePath" if raw_worktree is not None else "workingDirectory"
raw_working_directory = raw_worktree if raw_worktree is not None else tool_input.get("workingDirectory")
literal_absolute_directory = (
    isinstance(raw_working_directory, str)
    and os.path.isabs(raw_working_directory)
    and not re.search(r"\$\{HOME\}|\$HOME(?=/|$)", raw_working_directory)
)
# The host lexically normalizes before the OS follows symlinks. Do the same.
working_directory = os.path.realpath(os.path.normpath(raw_working_directory)) if literal_absolute_directory else None
labels_key_present = "labels" in tool_input
raw_labels = tool_input.get("labels")
valid_labels = (
    isinstance(raw_labels, list)
    and bool(raw_labels)
    and all(isinstance(label, str) and label.strip() for label in raw_labels)
)
labels = " ".join(raw_labels) if valid_labels else ""
attachments = tool_input.get("attachments") or []
source_key_present = "enabledSourceSlugs" in tool_input
sources = tool_input.get("enabledSourceSlugs")

haystack = "\n".join([prompt, name, labels]).lower()
attachment_text = "\n".join(
    str(item.get("path") or item.get("name") or item) if isinstance(item, dict) else str(item)
    for item in attachments
).lower()

errors = []

if permission != "allow-all":
    errors.append("permissionMode must be explicit allow-all for spawned sessions that may act or reply")

if not labels_key_present or not valid_labels:
    errors.append("labels must be an explicit nonempty array of nonempty role-label strings; never inherit parent identity")

if not model:
    errors.append("model must be explicit; do not rely on inherited defaults")

if not connection:
    errors.append("llmConnection must be explicit; model selection does not select the Craft provider connection")
elif connection != raw_connection:
    errors.append("llmConnection must be the exact configured connection slug without surrounding whitespace")

# Use the assigned role and objective, not incidental terms in a long brief.
# Regression tests, self-review and fixing review findings are ordinary work.
strong_roles = {"review", "reviewer", "review-only", "cross-review", "independent-review",
                "hostile-review", "adversarial-review", "security", "security-review", "audit", "bypass", "approval"}
role_labels = {re.sub(r"^role::?", "", label.strip().lower()) for label in raw_labels} if valid_labels else set()
review_title = re.sub(
    r"\b(?:self[- ]review|review[- ]fix(?:es)?|"
    r"(?:fix|implement|address|resolve|apply|respond[- ]to)[- ]+(?:review[- ](?:findings|comments|notes|response|follow[- ]up)))\b",
    "", name.lower())
# Older callers use generic worker labels. Recognize a direct assignment
# after context or policy-binding clauses, without treating later testing and
# review instructions as the worker's role.
review_directive = False
risk_directive = False
routine_directive = False
assignment_prefix = re.compile(
    r"^(?:please\s+|(?:your (?:task|role|assignment) is(?: to)?|you are responsible for|you (?:are|will)|you're|act as)\s+|"
    r"(?:perform|conduct|do|provide|carry out|undertake|run|return|report)\s+|(?:an?|the)\s+)+"
)
review_objective = re.compile(
    r"^(?:(?:independent(?:ly)?|hostile|adversarial(?:ly)?|security|read-only|code|cross-provider|formal)\s+)*"
    r"(?:review(?:er)?|audit|approve|request_changes)\b"
)
risk_objective = re.compile(
    r"^(?:implement|fix|change|repair|assess|investigate|analyze|review|audit)\s+(?:(?:an?|the)\s+)?"
    r"(?:security|bypass|credential|authentication|authorization)\b"
)
# Relay tasks transmit existing results; they do not supply a new verdict.
relay_objective = re.compile(
    r"^(?:relay|forward|transmit|deliver|send|notify|pass along)\b"
)
routine_objective = re.compile(
    r"^(?:implement|fix|edit|write|modify|test|extract|collect|label|create|"
    r"summarize|research|inventory|status update|bookkeeping|housekeeping|self[- ]review|regression tests?)\b"
)
for clause in re.split(r"(?<=[.!?])\s+|[\r\n]+", prompt):
    clause = clause.strip().lower()
    if not clause or re.match(r"^(?:ccp_task_id\b|model escalation:)", clause):
        continue
    if re.match(r"^(?:use|read|follow|consult|load|apply)\b", clause) and any(
        token in clause for token in ("resolver.md", "rules_bundle", "rules bundle", "spawn-protocol", "session-coordination")
    ):
        continue
    objective = re.sub(r"^(?:[-*]\s+)?(?:task|objective|assignment|role):\s*", "", clause)
    objective = assignment_prefix.sub("", objective)
    if objective in {"worker", "implementation worker", "research worker", "implementation", "research"}:
        continue
    if re.match(r"^(?:review your own|self[- ]review)\b", objective):
        routine_directive = True
        break
    review_directive = bool(review_objective.match(objective) or re.search(
        r"\b(?:and|then)\s+(?:independently|adversarially)\s+review\b", objective))
    risk_directive = bool(risk_objective.match(objective) or re.match(
        r"^(?:security|bypass|credential|authentication|authorization) (?:audit|review|assessment|analysis|fix|guard|policy|risk)\b", objective) or (
        re.match(r"^(?:test|verify|check|assess|investigate|determine|demonstrate|reproduce|attempt)\b", objective)
        and re.search(r"\bbypass(?:ed|ing|es)?\b", objective)
    ))
    relay_directive = bool(relay_objective.match(objective))
    routine_directive = bool(relay_directive or routine_objective.match(objective) or re.match(r"^(?:unit |integration )?tests?\b", objective))
    if relay_directive and not review_directive and not risk_directive:
        # Relaying a prior review/security result is routine; an instruction
        # to perform a new review or assess a bypass still requires high effort.
        additional = re.search(
            r"\b(?:and|then)\s+(?:(?:independently|adversarially)\s+)?"
            r"(?:review|audit|approve|request_changes|assess|investigate|verify)\b", objective
        )
        if additional:
            review_directive = True
            routine_directive = False
    elif routine_directive:
        # A routine leading verb alone is insufficient: "write a hostile
        # review" and "research whether a guard can be bypassed" are real
        # review/security assignments. Remove only recognizable follow-through
        # phrases before checking the rest of the primary task sentence.
        task_intent = re.sub(
            r"\b(?:self[- ]review|review[- ]fix(?:es)?|"
            r"(?:implement|fix|address|resolve|apply|incorporate|respond to|based on) (?:the )?"
            r"(?:(?:existing|previous|prior|independent|hostile|security|code) )*review[- ](?:findings|comments|notes|response|follow[- ]up)|"
            r"(?:obtain|request|seek|get|arrange|await|pass|undergo|with) (?:an? |the )?"
            r"(?:(?:independent|hostile|security|code) )*review|"
            r"(?:do not|never|without) bypass(?:ing)?|"
            r"(?:preserve|retain|respect) (?:existing )?security (?:controls|gates|policies|invariants))\b",
            "", objective
        )
        review_artifact = re.match(
            r"^(?:write|create|draft|prepare)\s+(?:(?:an?|the|independent|hostile|adversarial|security|code|formal)\s+)*"
            r"(?:review|audit)\b", task_intent
        )
        risk_inquiry = re.match(r"^(?:research|test|verify|check|assess|investigate|determine|demonstrate|reproduce|attempt)\b", task_intent) and re.search(
            r"\bbypass(?:ed|ing|es)?\b", task_intent
        )
        additional_review = re.search(
            r"\b(?:and|then)\s+(?:(?:independently|adversarially)\s+)?(?:review|audit|approve|request_changes)\b",
            task_intent,
        )
        if review_artifact or risk_inquiry or additional_review:
            review_directive = True
            routine_directive = False
    if review_directive or risk_directive or routine_directive:
        break
# Ambiguous legacy requests retain the old stronger-reasoning requirement.
# Only a clearly assigned routine objective earns the incidental-word exception.
legacy_review = not routine_directive and re.search(
    r"\b(?:review|hostile|security|bypass(?:ed|ing|es)?|regression|audit|approve|request_changes)\b", haystack)
review_like = bool(role_labels & strong_roles or review_directive or risk_directive or legacy_review
                   or (not routine_directive and re.search(
                       r"\b(?:review(?:er)?|hostile|security|bypass|audit|approval|approve|request_changes)\b", review_title)))
strong_effort = {"high", "xhigh", "max"}
if review_like:
    if thinking not in strong_effort:
        errors.append("independent review/security/bypass assignments require thinkingLevel high, xhigh, or max")
    if re.search(r'\b(mini|haiku|flash|lite|gpt-4o)\b', model.lower()):
        errors.append("independent review/security/bypass assignments must not use non-reasoning or weak models when stronger reasoning-capable models are available")
elif not thinking:
    errors.append("thinkingLevel must be explicit, even if set to off for simple non-review work")
elif model.lower().startswith("claude-") and (re.search(r"(?:^|-)opus(?:-|$)", model.lower()) or thinking in strong_effort):
    # The connection remains explicit and model availability is host-specific.
    # A declared escalation is budget guidance, never a task authority grant.
    escalation = re.search(r"(?mi)^Model escalation:[ \t]*(\S[^\r\n]*)$", prompt)
    if not escalation or escalation.group(1).strip().lower() in {"none", "n/a", "<reason>"}:
        errors.append("routine Claude work defaults to an available Sonnet model at medium (low/off for simple work); discretionary Opus or high effort requires a concise Model escalation: reason tied to observed failure, material risk, or model availability")

if not source_key_present:
    errors.append("enabledSourceSlugs must be explicit; use [] only when no external sources are needed")

rules_bound = any(token in haystack or token in attachment_text for token in [
    "rules_bundle", "rules bundle", "resolver.md", "spawn-protocol", "session-coordination"
])
if not rules_bound:
    errors.append("prompt/attachments must carry RULES_BUNDLE/RESOLVER/session-coordination rules for the child runtime")

write_like = bool(re.search(r'\b(implement|fix|edit|write|commit|push|pr|pull request|modify|change files)\b', haystack))
read_only_declared = bool(re.search(r'\b(do not modify|no file edits|read-only|passive analysis|reviewer, not an implementer)\b', haystack))
def git_workspace(directory):
    """Read actual Git ownership, never infer isolation from words or paths."""
    # This gate is scoped to actual Git workspaces. Plain existing directories
    # need no Git executable or metadata service to retain their normal route.
    current = os.path.realpath(directory)
    while not os.path.lexists(os.path.join(current, ".git")):
        parent = os.path.dirname(current)
        if parent == current:
            return None
        current = parent
    env = dict(os.environ, LC_ALL="C", GIT_OPTIONAL_LOCKS="0")
    for key in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE"):
        env.pop(key, None)

    def query(*args):
        return subprocess.run(
            ["git", "-C", directory, "rev-parse", *args],
            check=False, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            text=True, timeout=2, env=env,
        )

    inside = query("--is-inside-work-tree")
    if inside.returncode:
        raise ValueError("Git workspace metadata could not be read")
    if inside.stdout.strip() != "true":
        raise ValueError("target is not a Git working tree")
    values = []
    for option in ("--show-toplevel", "--absolute-git-dir", "--git-common-dir"):
        result = query(option)
        if result.returncode or not result.stdout:
            raise ValueError("Git worktree ownership could not be resolved")
        values.append(os.path.realpath(os.path.join(directory, result.stdout.rstrip("\n"))))
    return tuple(values)


if write_like and not read_only_declared:
    try:
        if working_directory is None:
            raise ValueError("write-capable child requires an explicit absolute workingDirectory or worktreePath; pass the actual existing path instead of relative, tilde, unexpanded HOME, or inherited defaults")
        if not os.path.exists(working_directory):
            raise ValueError(f"{path_field} does not exist; prepare it before spawning the writer")
        if not os.path.isdir(working_directory):
            raise ValueError(f"{path_field} is not a directory")
        target = git_workspace(working_directory)
        if raw_worktree is not None and target is None:
            raise ValueError("worktreePath must identify a Git worktree; use workingDirectory for non-Git tasks")
        if target is not None:
            root, git_dir, common_dir = target
            if git_dir == common_dir:
                raise ValueError(f"{path_field} is a primary Git checkout, not an isolated linked worktree")
            # Git's per-worktree backpointer binds this admin directory to its
            # registered root. Copying a .git pointer elsewhere proves nothing.
            descriptor = os.open(os.path.join(git_dir, "gitdir"), os.O_RDONLY | os.O_NONBLOCK)
            try:
                metadata = os.fstat(descriptor)
                if not stat.S_ISREG(metadata.st_mode) or not 0 < metadata.st_size <= 4096:
                    raise ValueError("registered worktree backpointer must be a small regular file")
                pointer = os.read(descriptor, 4097)
                if not pointer or len(pointer) > 4096:
                    raise ValueError("registered worktree backpointer is empty or oversized")
            finally:
                os.close(descriptor)
            registered = os.path.realpath(os.path.join(git_dir, os.fsdecode(pointer).rstrip("\n")))
            if registered != os.path.realpath(os.path.join(root, ".git")) or os.path.commonpath([working_directory, root]) != root:
                raise ValueError(f"{path_field} does not match the registered Git worktree root")
            parent = git_workspace(os.path.realpath(parent_directory))
            if parent is not None and parent[0] == root:
                raise ValueError(f"child {path_field} reuses the parent's Git worktree")
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        errors.append(str(error) + "; prepare a separate registered Git worktree and pass its workingDirectory or worktreePath before spawning, or keep a read-only assignment")

if re.search(r'\bsend_agent_message\b|\bset_session_status\b|\breply back\b|\breturn findings\b', haystack):
    if "send_agent_message" not in haystack:
        errors.append("sessions expected to communicate back must name send_agent_message in the prompt")
    if "set_session_status" not in haystack and "status" not in haystack:
        errors.append("sessions expected to communicate back must include a status-setting requirement")

if errors:
    print("BLOCKED: spawn_session call violates spawn-protocol.", file=sys.stderr)
    print("", file=sys.stderr)
    for err in errors:
        print(f"  - {err}", file=sys.stderr)
    print("", file=sys.stderr)
    print("Required: explicit permissionMode=allow-all, nonempty role labels, model, llmConnection, thinkingLevel, enabledSourceSlugs,", file=sys.stderr)
    print("and a prompt/attachment that binds child sessions to RULES_BUNDLE/RESOLVER/session-coordination rules.", file=sys.stderr)
    print("Independent review/security/bypass assignments require high-or-higher reasoning. Ordinary Claude workers use economical models and proportional effort.", file=sys.stderr)
    sys.exit(2)

sys.exit(0)
PY
