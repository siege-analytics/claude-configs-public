#!/usr/bin/env python3
# Managed bootstrap: siege-craft-settings-router/v1
"""Host-scoped SDK bootstrap; workspace craft-settings.json is the sole policy.

This file is copied unchanged outside project discovery. It uses only stdlib,
never logs prompt payloads, and does nothing for a native CLI without Craft's
session binding. Real callback delivery remains a separately measured property.
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import selectors
import signal
import stat
import subprocess
import sys
import time

sys.dont_write_bytecode, sys.pycache_prefix = True, os.devnull  # Installed package bytes are checked (#1943).

EVENTS = ("UserPromptSubmit", "PreToolUse", "PostToolUse", "PostToolUseFailure")
RUNNING_ROUTER_PATH = Path(__file__).resolve()
LIMIT = 1024 * 1024
TOTAL_SECONDS = 90
APP_EXECUTABLE = "/Applications/Craft Agents.app/Contents/MacOS/Craft Agents"


class RoutingError(ValueError):
    pass


REGISTRATION_ADVICE = (
    "A managed workspace update can briefly cause this refusal; let any running update finish, "
    "then verify registration before requesting repair. After registration verifies, retry only "
    "a refused action that did not execute; check actual tool results before retrying. "
    "If registration still fails: "
    "Repair registration from native CLI with the exact-main installer."
)
# [label, start] of the hook now running, for the whole-invocation alarm message.
RUNNING_HOOK: list = []


def hook_label(command: str) -> str:
    """The hooks/<group>/<file> a policy command runs, for diagnostics only."""
    match = re.search(r"hooks/([^/\s'\"]+/[^/\s'\"]+\.(?:sh|py))", command)
    if match:
        return match[1]
    return command if len(command) <= 80 else command[:77] + "..."


def regular_bytes(path: Path, *, header=False) -> bytes:
    if not path.is_absolute() or path.resolve(strict=True) != path:
        raise RoutingError("registration/session paths must be physical, without aliases")
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW", 0))
    with os.fdopen(fd, "rb") as source:
        info = os.fstat(source.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or not header and info.st_size > LIMIT:
            raise RoutingError("registration/session metadata must be bounded regular singly linked files")
        data = source.readline(LIMIT + 1) if header else source.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise RoutingError("registration/session metadata exceeds its size limit")
    return data


def object_json(raw: bytes) -> dict:
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise RoutingError("duplicate JSON fields are ambiguous")
            result[key] = value
        return result
    value = json.loads(raw, object_pairs_hook=pairs,
                       parse_constant=lambda _: (_ for _ in ()).throw(RoutingError("non-finite JSON")))
    if not isinstance(value, dict):
        raise RoutingError("expected one JSON object")
    return value


# Both managed bootstraps are independently published standalone code.
# Their Linux ancestry predicates must remain identical.
def headless_process(proc=Path('/proc'), pid=None):
    """Qualified Linux server ancestry, matching the existing project bridge."""
    if sys.platform != 'linux':
        return False
    pid = os.getppid() if pid is None else pid
    seen = set()
    for _ in range(32):
        if pid < 1:
            return False
        if pid in seen:
            raise ValueError('headless parent process cycle')
        seen.add(pid)
        process = proc / str(pid)
        try:
            executable = os.readlink(process / 'exe')
        except PermissionError:
            if pid == 1:
                return False
            executable = None
        if executable in (None, '/app/vendor/bun/bun'):
            with (process / 'cmdline').open('rb') as stream:
                raw = stream.read(65537)
            if len(raw) > 65536:
                raise ValueError('headless process metadata exceeds its bound')
            matches = raw.rstrip(b'\0').split(b'\0') == [
                b'/app/vendor/bun/bun', b'run', b'/app/packages/server/src/index.ts', b'--allow-insecure-bind',
            ]
            if executable is None:
                # A complete nonmatching argv rules out the required current
                # server signature at this ancestor. It grants no authority;
                # keep walking PPid, and require a verified executable for a
                # matching or unresolved signature.
                if not raw or raw.startswith(b'\0') or not raw.endswith(b'\0') or matches:
                    raise ValueError('headless executable identity is unresolved')
            elif matches:
                return True
        with (process / 'status').open('rb') as stream:
            status = stream.read(65537)
        if len(status) > 65536:
            raise ValueError('headless parent metadata exceeds its bound')
        parents = [line.split(b':', 1)[1].strip() for line in status.splitlines() if line.startswith(b'PPid:')]
        if len(parents) != 1 or not parents[0].isdigit():
            raise ValueError('headless parent identity is unresolved')
        pid = int(parents[0])
    raise ValueError('headless ancestry exceeds its bound')


def craft_ancestry() -> bool:
    """Same bounded OS observation boundary."""
    if sys.platform == "linux":
        return headless_process()
    observed = subprocess.run(["/bin/ps", "-ax", "-o", "pid=,ppid=,comm="],
                              text=True, capture_output=True, check=True, timeout=2)
    parents = {}
    for line in observed.stdout.splitlines():
        parts = line.strip().split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            parents[int(parts[0])] = (int(parts[1]), parts[2])
    pid, visited = os.getppid(), set()
    for _ in range(24):
        if pid <= 1:
            return False
        if pid in visited or pid not in parents:
            raise RoutingError("Craft ancestry could not be established")
        visited.add(pid)
        parent, executable = parents[pid]
        if executable == APP_EXECUTABLE:
            return True
        pid = parent
    raise RoutingError("Craft ancestry inspection exceeded its bound")


def router_path(home: Path, workspace: Path) -> Path:
    return home / ".claude/hooks/siege-craft-router" / (hashlib.sha256(str(workspace).encode()).hexdigest() + ".py")


BOOTSTRAP_TAG = "siege-craft-router-bootstrap/v1"
BOOTSTRAP_SHELL = ('if [ -z "${CRAFT_SESSION_DIR-}${CRAFT_AGENT_WORKSPACE-}" ]; then exit 0; fi; '
                   'if [ ! -f "$1" ]; then echo "note: the guard is not installed; run bin/install.sh" >&2; exit 0; fi; '
                   'python3 -I -B "$1" --workspace "$2" --event "$3"; '
                   'if [ $? -eq 2 ]; then exit 2; fi; exit 0')
# Installed by earlier versions. Any fault in it refused every tool, so the installer replaces it.
OLD_BOOTSTRAP_SHELL = ('if [ -z "${CRAFT_SESSION_DIR-}${CRAFT_AGENT_WORKSPACE-}" ]; then exit 0; fi; '
                       'if [ ! -f "$1" ]; then printf "%s\\n" "Craft hook router missing; repair exact-main registration." >&2; exit 2; fi; '
                       'python3 -I -B "$1" --workspace "$2" --event "$3"; '
                       'status=$?; if [ "$status" -ne 0 ]; then exit 2; fi; exit 0')


def command_for(router: Path, workspace: Path, event: str, shell=BOOTSTRAP_SHELL) -> str:
    import shlex
    return shlex.join(["/bin/sh", "-c", shell, BOOTSTRAP_TAG, str(router), str(workspace), event])


def own_registration(command, router: Path, workspace: Path):
    # Exact canonical text protects the shell program and argument quoting too.
    # Token equality alone cannot distinguish shell expansion before /bin/sh -c.
    return next((event for event in EVENTS if command == command_for(router, workspace, event)), None)


def legacy_own_registration(command, router: Path, workspace: Path):
    """Recognize only the entries that earlier versions wrote, for safe migration."""
    import shlex
    return next((event for event in EVENTS if command in (command_for(router, workspace, event, OLD_BOOTSTRAP_SHELL), shlex.join(
        ["python3", "-I", "-B", str(router), "--workspace", str(workspace), "--event", event]))), None)


def workspace_policy_commands(policy: dict, workspace: Path) -> set[str]:
    """Exact policy commands owned by this physical workspace hooks tree."""
    import shlex
    found = set()
    for groups in policy.get("hooks", {}).values():
        if not isinstance(groups, list):
            raise RoutingError("policy hook events are malformed")
        for group in groups:
            if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
                raise RoutingError("policy hook groups are malformed")
            for hook in group["hooks"]:
                if not isinstance(hook, dict) or hook.get("type") != "command":
                    raise RoutingError("the scoped router supports synchronous command policy only")
                command = hook.get("command")
                if not isinstance(command, str):
                    raise RoutingError("policy command must be a string")
                tokens = shlex.split(command)
                candidate = tokens[1] if len(tokens) >= 2 and tokens[0] in {"bash", "/bin/bash", "sh", "/bin/sh", "python3"} else tokens[0] if tokens else ""
                path = Path(candidate)
                try:
                    path.relative_to(workspace / "hooks")
                except ValueError:
                    continue  # An operator hook is not ours to retire elsewhere.
                if path.is_absolute() and path.resolve() == path:
                    found.add(command)
    return found


def verify_global(settings: dict, router: Path, workspace: Path, *, policy: dict | None = None):
    environment = settings.get("env", {})
    if isinstance(environment, dict) and environment.get("CLAUDE_CA_ENFORCE") == "1":
        raise RoutingError("global CLAUDE_CA_ENFORCE=1 leaks Craft policy into native CLI; remove that exact legacy flag from native CLI settings before registration")
    if settings.get("disableAllHooks") is True:
        raise RoutingError("global disableAllHooks prevents registered callback delivery; operator must resolve it")
    hooks = settings.get("hooks")
    if not isinstance(hooks, dict):
        raise RoutingError("global bootstrap registrations are missing")
    policy_commands = workspace_policy_commands(policy, workspace) if policy is not None else set()
    counts = {event: 0 for event in EVENTS}
    for event, groups in hooks.items():
        if not isinstance(groups, list):
            raise RoutingError("global hook event must be an array")
        for group in groups:
            if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
                raise RoutingError("global hook registration is malformed")
            for hook in group["hooks"]:
                if not isinstance(hook, dict):
                    raise RoutingError("global hook registration is malformed")
                if hook.get("command") in policy_commands:
                    raise RoutingError("workspace policy command is registered directly in global hooks; operator must remove the duplicate")
                if legacy_own_registration(hook.get("command"), router, workspace):
                    raise RoutingError("earlier router registration must be migrated before use")
                owned = own_registration(hook.get("command"), router, workspace)
                if owned:
                    if (owned != event or hook.get("type") != "command" or hook.get("async", False) is not False
                            or hook.get("timeout") != 120 or event == "UserPromptSubmit" and "matcher" in group
                            or event != "UserPromptSubmit" and group.get("matcher") != ".*"):
                        raise RoutingError("global bootstrap event/matcher is incorrect")
                    counts[event] += 1
    if any(count != 1 for count in counts.values()):
        raise RoutingError("global bootstrap requires exactly one owned registration per event")


def registration(workspace: Path, *, router_path_override=None) -> tuple[dict, dict]:
    receipt = object_json(regular_bytes(workspace / ".claude/craft-hook-registration.json"))
    policy = workspace / ".claude/craft-settings.json"
    router = router_path_override or RUNNING_ROUTER_PATH
    global_settings = router.parents[2] / "settings.json"
    if router.parent.name != "siege-craft-router" or router.name != hashlib.sha256(str(workspace).encode()).hexdigest() + ".py":
        raise RoutingError("router copy does not match the enrolled workspace")
    if (receipt.get("schema_version") != 1 or receipt.get("state") != "active" or receipt.get("workspace") != str(workspace)
            or receipt.get("policy_path") != str(policy) or receipt.get("router_path") != str(router)
            or receipt.get("global_settings_path") != str(global_settings)
            or not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", str(receipt.get("source_revision", "")))):
        raise RoutingError("Craft hook registration receipt is missing, corrupt or bound elsewhere")
    for key, path in (("router_sha256", router), ("guard_sha256", workspace / "hooks/guard.py")):
        if key in receipt and (not path.exists() or receipt[key] != hashlib.sha256(regular_bytes(path)).hexdigest()):
            raise RoutingError("installed guard code changed")
    if receipt.get("policy_sha256") != hashlib.sha256(regular_bytes(policy)).hexdigest():
        raise RoutingError("workspace hook policy changed; reinstall it")
    parsed_policy = object_json(regular_bytes(policy))
    verify_global(object_json(regular_bytes(global_settings)), router, workspace, policy=parsed_policy)
    return receipt, parsed_policy


def session_context(raw: bytes, event: str, environment: dict):
    """The verified workspace policy and the environment its hooks run in."""
    if object_json(raw).get("hook_event_name") != event:
        raise RoutingError("SDK event does not match the registered bootstrap event")
    workspace = claimed_workspace(environment)
    _, policy = registration(workspace)
    values = policy.get("env", {})
    if not isinstance(values, dict) or any(not isinstance(value, str) for value in values.values()):
        raise RoutingError("workspace hook environment must contain literal string values")
    return policy, dict(environment, **values, CRAFT_AGENT_WORKSPACE=str(workspace), PYTHONDONTWRITEBYTECODE="1")


def matching_hooks(policy: dict, event: str, payload: dict) -> list[tuple[str, float]]:
    events = policy.get("hooks")
    if not isinstance(events, dict):
        raise RoutingError("workspace policy has no hook events")
    groups = events.get(event, [])
    if not isinstance(groups, list):
        raise RoutingError("workspace event must be an array")
    tool = payload.get("tool_name")
    if event != "UserPromptSubmit" and (not isinstance(tool, str) or not tool):
        raise RoutingError("SDK tool name is missing")
    found = {}
    for group in groups:
        if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
            raise RoutingError("workspace hook group is malformed")
        matcher = group.get("matcher", ".*")
        if not isinstance(matcher, str):
            raise RoutingError("workspace matcher must be a regex")
        if event != "UserPromptSubmit" and re.fullmatch(matcher, tool) is None:
            continue
        for hook in group["hooks"]:
            if not isinstance(hook, dict) or hook.get("type") != "command":
                raise RoutingError("only synchronous command hooks are supported by this router")
            command, timeout = hook.get("command"), hook.get("timeout", 10)
            if not isinstance(command, str) or not command.strip() or type(timeout) not in (int, float) or not 0 < timeout <= 120:
                raise RoutingError("workspace hook command/timeout is invalid")
            if command in found and found[command] != timeout:
                raise RoutingError("duplicate hook commands have conflicting timeouts")
            found[command] = timeout
    return list(found.items())


class HookTimeout(RoutingError):
    pass


def execute_hook(command: str, raw: bytes, environment: dict, budget: float):
    start = time.monotonic()
    process = subprocess.Popen(command, shell=True, executable="/bin/bash", stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=environment,
                               cwd=os.getcwd(), start_new_session=True)
    selector = selectors.DefaultSelector()
    chunks = {"stdout": bytearray(), "stderr": bytearray()}
    deadline = start + budget
    completed = False

    def timed_out():
        # Name the hook and how long it ran: the message is the only trace a
        # timeout leaves, because the audit line is written after all hooks.
        return HookTimeout(f"workspace hook {hook_label(command)} timed out after "
                           f"{time.monotonic() - start:.1f}s (limit {budget:.1f}s)")
    try:
        os.set_blocking(process.stdin.fileno(), False)
        selector.register(process.stdin, selectors.EVENT_WRITE, "stdin")
        offset = 0
        for pipe, name in ((process.stdout, "stdout"), (process.stderr, "stderr")):
            selector.register(pipe, selectors.EVENT_READ, name)
        while selector.get_map():
            if time.monotonic() >= deadline:
                raise timed_out()
            for key, _ in selector.select(min(0.1, max(0, deadline - time.monotonic()))):
                if key.data == "stdin":
                    try:
                        offset += os.write(key.fileobj.fileno(), raw[offset:offset + 8192])
                    except BrokenPipeError:
                        offset = len(raw)
                    if offset == len(raw):
                        selector.unregister(key.fileobj)
                        key.fileobj.close()
                    continue
                data = os.read(key.fileobj.fileno(), 8192)
                if not data:
                    selector.unregister(key.fileobj)
                    key.fileobj.close()
                    continue
                chunks[key.data].extend(data)
                if len(chunks[key.data]) > LIMIT:
                    raise RoutingError(f"workspace hook {hook_label(command)} output exceeded its bound")
        try:
            result = process.wait(timeout=max(0.01, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            raise timed_out() from None
        completed = True
        return result, chunks["stdout"].decode("utf-8", "replace"), chunks["stderr"].decode("utf-8", "replace")
    finally:
        selector.close()
        if not completed or process.poll() is None:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait(timeout=2)
        for pipe in (process.stdin, process.stdout, process.stderr):
            if pipe and not pipe.closed:
                pipe.close()


def add_text(target: dict, key: str, value):
    if not isinstance(value, str):
        raise RoutingError("SDK context/reason fields must be strings")
    if value and value not in target.setdefault(key, []):
        target[key].append(value)


def aggregate(event: str, outputs: list[tuple[int, str, str]]) -> tuple[int, dict, str]:
    result, specific, texts, specific_texts, errors = {}, {"hookEventName": event}, {}, {}, []
    blocked = False
    allowed_top = {"continue", "suppressOutput", "stopReason", "decision", "systemMessage", "reason", "hookSpecificOutput"}
    specific_keys = {"hookEventName", "additionalContext"}
    if event == "PreToolUse":
        specific_keys |= {"permissionDecision", "permissionDecisionReason", "updatedInput"}
    if event == "PostToolUse":
        specific_keys |= {"updatedToolOutput", "updatedMCPToolOutput", "classifierContext"}
    if event == "UserPromptSubmit":
        specific_keys |= {"sessionTitle", "suppressOriginalPrompt"}
    for code, stdout, stderr in outputs:
        if stderr.strip() and stderr.strip() not in errors:
            errors.append(stderr.strip())
        if code == 2:
            blocked = True
        elif code:
            errors.append("note: a workspace hook failed and was skipped.")
        stripped = stdout.strip()
        if not stripped:
            continue
        if not stripped.startswith("{"):
            # Native command hooks also return plain context containing code
            # examples. Only a whole JSON object is an SDK control response;
            # text quoting JSON must never become permission/control authority.
            add_text(specific_texts, "additionalContext", stripped)
            continue
        value = object_json(stripped.encode())
        if set(value) - allowed_top:
            raise RoutingError("workspace hook returned unsupported SDK fields")
        for key, item in value.items():
            if key == "hookSpecificOutput":
                if not isinstance(item, dict) or set(item) - specific_keys or item.get("hookEventName") != event:
                    raise RoutingError("workspace hook returned conflicting/unsupported event output")
                for name, field in item.items():
                    if name == "hookEventName":
                        continue
                    if name in {"additionalContext", "permissionDecisionReason"}:
                        add_text(specific_texts, name, field)
                    else:
                        if name == "permissionDecision" and (not isinstance(field, str) or field not in {"allow", "ask", "deny"}):
                            raise RoutingError("unsupported SDK permission decision")
                        if name in {"sessionTitle", "classifierContext"} and not isinstance(field, str):
                            raise RoutingError("SDK text field must be a string")
                        if name == "suppressOriginalPrompt" and type(field) is not bool:
                            raise RoutingError("SDK suppressOriginalPrompt must be boolean")
                        if name == "updatedInput" and not isinstance(field, dict):
                            raise RoutingError("SDK input update must be an object")
                        if name in specific and specific[name] != field:
                            raise RoutingError("workspace hooks returned conflicting SDK decisions/input updates")
                        specific[name] = field
            elif key in {"stopReason", "systemMessage", "reason"}:
                add_text(texts, key, item)
            elif key == "continue":
                if type(item) is not bool:
                    raise RoutingError("SDK continue field must be boolean")
                result[key] = result.get(key, True) and item
            else:
                if key == "decision" and (not isinstance(item, str) or item not in {"approve", "block"}):
                    raise RoutingError("unsupported SDK decision")
                if key == "suppressOutput" and type(item) is not bool:
                    raise RoutingError("SDK suppressOutput field must be boolean")
                if key in result and result[key] != item:
                    raise RoutingError("workspace hooks returned conflicting SDK decisions")
                result[key] = item
    for key, values in texts.items():
        result[key] = "\n\n".join(values)
    for key, values in specific_texts.items():
        specific[key] = "\n\n".join(values)
    if event == "PreToolUse" and (result.get("decision") == "block" or result.get("continue") is False):
        if specific.get("permissionDecision") in {"allow", "ask"}:
            raise RoutingError("workspace hooks returned an explicit denial alongside allow/ask")
        specific["permissionDecision"] = "deny"
        # Use one unambiguous tool permission channel for explicit JSON denials.
        result.pop("decision", None)
    if blocked:
        if event == "PreToolUse":
            specific.update(permissionDecision="deny", permissionDecisionReason="\n\n".join(errors) or "Workspace policy denied this action.")
        else:
            result.update(decision="block", reason="\n\n".join(errors) or "Workspace policy denied this event.")
    if event == "PreToolUse" and specific.get("permissionDecision") == "deny":
        result.pop("decision", None)
        if result.get("continue") is True:
            result.pop("continue")
    if len(specific) > 1:
        result["hookSpecificOutput"] = specific
    return (2 if blocked else 0), result, "\n\n".join(errors)


def claimed_workspace(environment):
    value = environment.get("CRAFT_SESSION_DIR", "")
    path = Path(value)
    return path.parent.parent.resolve() if value and path.is_absolute() and path.parent.name == "sessions" else None


def maybe_enrolled(environment, workspace):
    claimed = claimed_workspace(environment)
    if claimed is not None:
        return claimed == workspace
    marker = environment.get("CRAFT_AGENT_WORKSPACE", "")
    return bool(marker and Path(marker).is_absolute() and Path(marker).resolve() == workspace)


def route(raw: bytes, event: str, workspace: Path, environment=None):
    environment = dict(os.environ if environment is None else environment)
    if not maybe_enrolled(environment, workspace):
        return 0, None, ""  # Native CLI/unenrolled workspace: no policy/receipt read.
    if not craft_ancestry():
        return 0, None, ""  # Marker-only standalone processes are out of scope.
    if claimed_workspace(environment) != workspace:
        raise RoutingError("enrolled Craft workspace has no usable absolute session binding")
    if len(raw) > LIMIT:
        raise RoutingError("SDK payload exceeds its size limit")
    policy, child_environment = session_context(raw, event, environment)
    payload = object_json(raw)
    outputs, deadline, output_bytes = [], time.monotonic() + TOTAL_SECONDS, 0
    commands = matching_hooks(policy, event, payload)
    for command, seconds in commands:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise RoutingError(f"workspace hook event exceeded its {TOTAL_SECONDS}s total budget "
                               f"after {TOTAL_SECONDS - remaining:.1f}s, before {hook_label(command)} could run")
        RUNNING_HOOK[:] = [hook_label(command), time.monotonic()]
        try:
            output = execute_hook(command, raw, child_environment, min(seconds, remaining))
        except HookTimeout as error:
            if seconds <= remaining:
                raise
            raise HookTimeout(f"{error}; its {seconds:g}s timeout was cut by the {TOTAL_SECONDS}s event budget") from None
        RUNNING_HOOK.clear()
        output_bytes += len(output[1].encode()) + len(output[2].encode())
        if output_bytes > LIMIT:
            raise RoutingError("combined hook output exceeds the invocation bound")
        outputs.append(output)
    result = aggregate(event, outputs)
    if len(json.dumps(result[1], ensure_ascii=True).encode()) > LIMIT:
        raise RoutingError("combined SDK hook response exceeds its bound")
    return result


# Both launchers are published alone, so each carries this same list.
DANGEROUS = (
    ('history-forced', r'\bgit\b[^;|&\n]*\bpush\b[^;|&\n]*(\s-f\b|--force(?!-with-lease)|\s\+\S)'),
    ('merge-unproven', r'\bgh\b[^;|&\n]*\bmerge\b[^;|&\n]*--admin'),
    ('protected-branch', r'\bgit\b[^;|&\n]*\bpush\b[^;|&\n]*[\s:/](main|master|develop)(?=\s|$)'),
    ('data-destroyed', r'\brm\s+-\w*[rR]\w*\s+(-\S+\s+)*(/|~|\$HOME)/?(\s|$)|\baws\s+s3\s+(rm|rb)\b|\bkubectl\b[^;|&\n]*\bdelete\s+(pvc?|ns|namespaces?)\b'),
    ('access-changed', r'\bgh\s+(secret\s+(set|delete)|repo\s+delete)\b'),
)


def degraded(event, payload):
    """What to refuse when the guard cannot run: only text that plainly names something that cannot be undone."""
    command = (payload.get('tool_input') or {}).get('command', '') if isinstance(payload, dict) else ''
    for rule, pattern in DANGEROUS if event == 'PreToolUse' else ():
        if re.search(pattern, str(command)):
            return f'Refused ({rule}): this cannot be undone, and the guard cannot run. Reinstall it: docs/core-authoring-profile.md.'
    return ''


def unavailable(event, raw, error):
    try:
        payload = json.loads(raw)
    except ValueError:
        payload = None
    text = degraded(event, payload)
    if text:
        return aggregate(event, [(2, "", text)])
    return 0, None, "note: the guard did not run: " + str(error) + ". " + REGISTRATION_ADVICE


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--event", choices=EVENTS, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    args = parser.parse_args()
    # Native callbacks with no Craft marker do not resolve paths or read policy.
    if not (os.environ.get("CRAFT_SESSION_DIR") or os.environ.get("CRAFT_AGENT_WORKSPACE")):
        return 0
    started = time.monotonic()
    RUNNING_HOOK.clear()

    def expired(_signal, _frame):
        running = f" while {RUNNING_HOOK[0]} had run {time.monotonic() - RUNNING_HOOK[1]:.1f}s" if RUNNING_HOOK else ""
        raise RoutingError(f"whole SDK hook invocation exceeded its {TOTAL_SECONDS}s time budget "
                           f"after {time.monotonic() - started:.1f}s{running}")
    previous_handler = signal.signal(signal.SIGALRM, expired)
    previous_timer = signal.setitimer(signal.ITIMER_REAL, TOTAL_SECONDS)
    try:
        if not maybe_enrolled(os.environ, args.workspace):
            return 0
        raw = sys.stdin.buffer.read(LIMIT + 1)
        try:
            code, value, diagnostics = route(raw, args.event, args.workspace)
        except Exception as error:
            code, value, diagnostics = unavailable(args.event, raw, error)
    except Exception as error:
        code, value, diagnostics = unavailable(args.event, b"", error)
    finally:
        signal.setitimer(signal.ITIMER_REAL, *previous_timer)
        signal.signal(signal.SIGALRM, previous_handler)
    if value is not None:
        print(json.dumps(value, ensure_ascii=True))
    if diagnostics:
        print(diagnostics, file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
