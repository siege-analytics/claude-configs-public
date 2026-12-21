#!/usr/bin/env python3
"""Disposable registry/protocol controls; actual vendor delivery is separate UAT."""
import ast
import contextlib
import copy
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import shlex
import stat
import subprocess
import sys
import time
import unittest
from unittest.mock import patch

import craft_workspace_trust_test as fixtures

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("craft_router_installer_test", ROOT / "bin/install-craft-hook-router.py")
install = importlib.util.module_from_spec(spec)
spec.loader.exec_module(install)
r = install.router
SDK_ID = "ffe0010a-0000-4000-8000-000000000000"


class Router(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.Trust(methodName="runTest")
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.home, self.workspace = self.fixture.home, self.fixture.workspace
        self.policy_path = self.workspace / ".claude/craft-settings.json"
        self.policy_path.write_bytes(self.fixture.settings.read_bytes())
        shutil.copytree(ROOT / "hooks", self.workspace / "hooks", dirs_exist_ok=True)
        legacy = json.loads(self.fixture.settings.read_text())
        self.foreign = {"type": "command", "command": "/operator/hooks/git/pre-push-self-review.sh"}
        legacy["hooks"]["PreToolUse"][0]["hooks"].append(self.foreign)
        self.fixture.settings.write_text(json.dumps(legacy))
        self.original_global = {"permissions": {"allow": ["operator-rule"]}, "operatorSecret": "synthetic-secret",
                                "hooks": {"PreToolUse": [{"matcher": "Bash", "operatorLabel": "keep",
                                                          "hooks": [copy.deepcopy(self.foreign)]}]}}
        self.fixture.user_settings.write_text(json.dumps(self.original_global))
        self.session = self.workspace / "sessions/one"
        self.session.mkdir(parents=True)
        (self.session / "session.jsonl").write_text(json.dumps({"id": "one", "sdkSessionId": SDK_ID}) + "\n")
        self.target = r.router_path(self.home, self.workspace)
        self.env = {**os.environ, "HOME": str(self.home), "CRAFT_SESSION_DIR": str(self.session), "CRAFT_IS_PACKAGED": "true"}
        self.receipt_path = self.workspace / ".claude/craft-hook-registration.json"
        self.authority = patch.object(install.trust, "source_authority", return_value=fixtures.REV)
        self.authority.start()
        self.addCleanup(self.authority.stop)
        self.pinned = patch.object(install, "source_bytes", side_effect=lambda revision, relative, apply: (ROOT / relative).read_bytes())
        self.pinned.start()
        self.addCleanup(self.pinned.stop)
        # This disposable registration fixture models current candidate bytes;
        # no fixture revision claims an uncommitted production deployment.
        self.current_core = patch.object(install.trust, "reviewed_bytes",
                                         side_effect=lambda revision, relative: (ROOT / relative).read_bytes())
        self.current_core.start()
        self.addCleanup(self.current_core.stop)

    def activate(self):
        return install.install(self.workspace, self.home, apply=True)

    def test_linux_ancestry_matches_standalone_authoring_predicate(self):
        def predicate(path):
            return next(node for node in ast.parse(path.read_text()).body
                        if isinstance(node, ast.FunctionDef) and node.name == 'headless_process')

        self.assertEqual(ast.dump(predicate(ROOT / install.ROUTER_SOURCE)),
                         ast.dump(predicate(ROOT / 'bin/project-settings-bootstrap.py')))

    def test_linux_qualified_ancestry_routes_prompt_without_ps(self):
        proc = self.fixture.base / 'proc'
        child, server = proc / '42', proc / '1'
        child.mkdir(parents=True)
        server.mkdir()
        (child / 'exe').symlink_to('/usr/bin/python3')
        (child / 'status').write_text('PPid: 1\n')
        (server / 'exe').symlink_to('/app/vendor/bun/bun')
        (server / 'status').write_text('PPid: 0\n')
        exact = b'/app/vendor/bun/bun\0run\0/app/packages/server/src/index.ts\0--allow-insecure-bind\0'
        (server / 'cmdline').write_bytes(exact)
        self.activate()
        predicate = r.headless_process
        with patch.object(r.sys, 'platform', 'linux'), \
             patch.object(r, 'headless_process', side_effect=lambda: predicate(proc, 42)), \
             patch.object(r.subprocess, 'run', side_effect=AssertionError('/bin/ps must not execute')), \
             patch.object(r, 'RUNNING_ROUTER_PATH', self.target), \
             patch.object(r, 'execute_hook', return_value=(0, '', '')) as execute:
            self.assertTrue(r.craft_ancestry())
            code, _, _ = r.route(self.payload('UserPromptSubmit'), 'UserPromptSubmit', self.workspace, self.env)
            self.assertEqual(code, 0)
            self.assertGreater(execute.call_count, 0)
            self.assertEqual(len(self.events(self.session)), 1)
            execute.reset_mock()
            (server / 'cmdline').write_bytes(b'/app/vendor/bun/bun\0run\0other.ts\0')
            self.assertFalse(r.craft_ancestry())
            self.assertEqual(r.route(self.payload('UserPromptSubmit'), 'UserPromptSubmit', self.workspace, self.env),
                             (0, None, ''))
            execute.assert_not_called()
            (server / 'cmdline').write_bytes(exact)
            (server / 'exe').unlink()
            (server / 'exe').symlink_to('/usr/bin/bun')
            self.assertFalse(r.craft_ancestry())
            (child / 'status').write_text('PPid: 1\nPPid: 42\n')
            with self.assertRaisesRegex(ValueError, 'parent identity'):
                r.craft_ancestry()

    def test_linux_unreadable_executable_retains_unresolved_denial(self):
        proc = self.fixture.base / 'denied-proc'
        process = proc / '42'
        process.mkdir(parents=True)
        (process / 'status').write_text('PPid: 0\n')
        with patch.object(r.sys, 'platform', 'linux'), \
             patch.object(r.os, 'readlink', side_effect=PermissionError('unreadable executable')):
            for raw in (b'/app/vendor/bun/bun\0run\0/app/packages/server/src/index.ts\0--allow-insecure-bind\0',
                        b'', b'unterminated', b'x' * 65537):
                with self.subTest(size=len(raw)):
                    (process / 'cmdline').write_bytes(raw)
                    with self.assertRaises(ValueError):
                        r.headless_process(proc, 42)
            (process / 'cmdline').write_bytes(b'sshd\0')
            self.assertFalse(r.headless_process(proc, 42))
            (process / 'cmdline').unlink()
            with self.assertRaises(FileNotFoundError):
                r.headless_process(proc, 42)

    def payload(self, event="PreToolUse", tool="Bash", command="printf READ_OK"):
        value = {"hook_event_name": event, "session_id": SDK_ID, "cwd": str(self.workspace),
                 "tool_name": tool, "tool_use_id": "toolu_fixture", "tool_input": {"command": command},
                 "prompt": "PRIVATE_PROMPT_MARKER_DO_NOT_LOG"}
        return json.dumps(value).encode()

    def route(self, raw=None, event="PreToolUse", env=None):
        with patch.object(r, "craft_ancestry", return_value=True), patch.object(r, "RUNNING_ROUTER_PATH", self.target):
            return r.route(raw or self.payload(event), event, self.workspace, env or self.env)

    def main(self, raw, event="PreToolUse"):
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(r, "craft_ancestry", return_value=True), patch.object(r, "RUNNING_ROUTER_PATH", self.target), \
             patch.object(sys, "argv", [str(self.target), "--workspace", str(self.workspace), "--event", event]), \
             patch.object(sys, "stdin", io.TextIOWrapper(io.BytesIO(raw))), patch.dict(os.environ, self.env, clear=True), \
             contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = r.main()
        return code, stdout.getvalue(), stderr.getvalue()

    def test_preview_preserves_all_files_and_native_cli_skips_before_policy(self):
        before = self.fixture.user_settings.read_bytes()
        result = install.install(self.workspace, self.home)
        self.assertEqual(result["mode"], "preview")
        self.assertEqual(self.fixture.user_settings.read_bytes(), before)
        self.assertFalse(self.target.exists())
        with patch.object(r, "registration", side_effect=AssertionError("policy read")), patch.object(r, "craft_ancestry", side_effect=AssertionError("ancestry read")):
            self.assertEqual(r.route(b"not JSON", "PreToolUse", self.workspace, {}), (0, None, ""))
            other = {"CRAFT_SESSION_DIR": str(self.fixture.base / "other/sessions/two")}
            self.assertEqual(r.route(b"not JSON", "PreToolUse", self.workspace, other), (0, None, ""))
        cli = subprocess.run([sys.executable, str(ROOT / install.ROUTER_SOURCE), "--workspace", str(self.workspace), "--event", "PreToolUse"],
                             input="not JSON", text=True, capture_output=True, env={"PATH": os.environ["PATH"], "HOME": str(self.home)}, timeout=30)
        self.assertEqual((cli.returncode, cli.stdout, cli.stderr), (0, "", ""))

    def test_native_bootstrap_skips_missing_router_and_enrolled_missing_denies(self):
        missing = self.fixture.base / "missing router's $literal.py"
        command = r.command_for(missing, self.workspace, "PreToolUse")
        native = {"PATH": os.environ["PATH"], "HOME": str(self.home)}
        result = subprocess.run(command, shell=True, input="not JSON", env=native,
                                text=True, capture_output=True, timeout=10)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))
        enrolled = {**native, "CRAFT_SESSION_DIR": str(self.session)}
        result = subprocess.run(command, shell=True, input="not JSON", env=enrolled,
                                text=True, capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 2)
        self.assertIn("router missing", result.stderr)
        self.assertEqual(r.own_registration(command, missing, self.workspace), "PreToolUse")
        self.assertIsNone(r.own_registration(command + " ; true", missing, self.workspace))
        # Startup/import/interpreter failures happen before Python's guarded
        # main; the outer SDK bootstrap must still return the blocking code.
        missing.write_text('raise RuntimeError("synthetic startup failure")\n')
        for environment in (enrolled, {**enrolled, "PATH": ""}):
            result = subprocess.run(command, shell=True, input="not JSON", env=environment,
                                    text=True, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 2, result.stderr)
        result = subprocess.run(command, shell=True, input="not JSON", env=native,
                                text=True, capture_output=True, timeout=10)
        self.assertEqual((result.returncode, result.stdout, result.stderr), (0, "", ""))

    def test_known_legacy_bootstrap_migrates_but_is_never_valid_registration(self):
        global_settings = copy.deepcopy(self.original_global)
        for event in r.EVENTS:
            entry = {"hooks": [{"type": "command", "command": shlex.join(
                ["python3", "-I", "-B", str(self.target), "--workspace", str(self.workspace), "--event", event]), "timeout": 120}]}
            if event != "UserPromptSubmit":
                entry["matcher"] = ".*"
            global_settings["hooks"].setdefault(event, []).append(entry)
        self.fixture.user_settings.write_text(json.dumps(global_settings))
        with self.assertRaises(r.RoutingError):
            r.verify_global(global_settings, self.target, self.workspace)
        self.activate()
        installed = json.loads(self.fixture.user_settings.read_text())
        r.verify_global(installed, self.target, self.workspace)
        self.assertNotIn('python3 -I -B ' + str(self.target), self.fixture.user_settings.read_text())

    def test_global_legacy_enforcement_flag_requires_operator_cleanup(self):
        global_settings = copy.deepcopy(self.original_global)
        global_settings["env"] = {"CLAUDE_CA_ENFORCE": "1", "OPERATOR_FLAG": "preserve"}
        before = json.dumps(global_settings).encode()
        self.fixture.user_settings.write_bytes(before)
        with self.assertRaisesRegex(r.RoutingError, "native CLI"):
            self.activate()
        self.assertEqual(self.fixture.user_settings.read_bytes(), before)
        self.assertFalse(self.receipt_path.exists())
        global_settings["env"]["CLAUDE_CA_ENFORCE"] = "operator-value"
        self.fixture.user_settings.write_text(json.dumps(global_settings))
        self.activate()
        self.assertEqual(json.loads(self.fixture.user_settings.read_text())["env"], global_settings["env"])

    def test_global_exact_policy_duplicate_refuses_before_mutation(self):
        policy = json.loads(self.policy_path.read_text())
        own = next(iter(r.workspace_policy_commands(policy, self.workspace)))
        duplicate = copy.deepcopy(self.original_global)
        duplicate["hooks"]["PreToolUse"].append({"matcher": ".*", "hooks": [{"type": "command", "command": own}]})
        before = json.dumps(duplicate).encode()
        self.fixture.user_settings.write_bytes(before)
        with self.assertRaises(r.RoutingError):
            self.activate()
        self.assertEqual(self.fixture.user_settings.read_bytes(), before)
        self.assertFalse(self.receipt_path.exists())

    def test_tool_matchers_use_whole_names(self):
        def selected(matcher, tool):
            policy = {"hooks": {"PreToolUse": [{"matcher": matcher, "hooks": [{"type": "command", "command": "true"}]}]}}
            return [command for command, _ in r.matching_hooks(policy, "PreToolUse", {"tool_name": tool})]
        self.assertEqual(selected("Write", "Write"), ["true"])
        self.assertEqual(selected("Write", "TodoWrite"), [])
        for tool in ("MultiEdit", "NotebookEdit"):
            self.assertEqual(selected("Edit", tool), [])
        self.assertEqual(selected("Edit|MultiEdit", "MultiEdit"), ["true"])

    def test_pretool_json_denials_cannot_be_masked_by_allow(self):
        for denial in ({"decision": "block"}, {"continue": False}):
            output = (0, json.dumps(denial), "")
            code, value, _ = r.aggregate("PreToolUse", [output])
            self.assertEqual(code, 0)
            self.assertEqual(value["hookSpecificOutput"]["permissionDecision"], "deny")
            self.assertNotIn("decision", value)
            for decision in ("allow", "ask"):
                permission = (0, json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision}}), "")
                for outputs in ([output, permission], [permission, output]):
                    with self.assertRaises(r.RoutingError):
                        r.aggregate("PreToolUse", outputs)
        _, value, _ = r.aggregate("PreToolUse", [(2, json.dumps({"decision": "approve", "continue": True}), "denied")])
        self.assertEqual(value["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertNotIn("decision", value)
        self.assertNotIn("continue", value)

    def test_enrollment_resolution_errors_fail_closed_inside_main(self):
        with patch.object(r, "maybe_enrolled", side_effect=OSError("enrollment path unavailable")):
            code, output, diagnostics = self.main(self.payload())
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(output)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("failed closed", diagnostics)
        with patch.dict(self.env, {}, clear=True), patch.object(r, "maybe_enrolled", side_effect=AssertionError("native path resolution")):
            self.assertEqual(self.main(b"not JSON"), (0, "", ""))

    def test_activation_migrates_only_owned_commands_and_is_idempotent(self):
        auth, cli_config = self.fixture.auth.read_bytes(), self.fixture.config.read_bytes()
        result = self.activate()
        self.assertTrue(result["local_registration_verified"])
        self.assertEqual(self.fixture.auth.read_bytes(), auth)
        self.assertEqual(self.fixture.config.read_bytes(), cli_config)  # Trust is optional, not blanket activation.
        global_settings = json.loads(self.fixture.user_settings.read_text())
        self.assertEqual(global_settings["permissions"], self.original_global["permissions"])
        self.assertEqual(global_settings["operatorSecret"], "synthetic-secret")
        self.assertEqual(global_settings["hooks"]["PreToolUse"][0], self.original_global["hooks"]["PreToolUse"][0])
        legacy = json.loads(self.fixture.settings.read_text())
        self.assertEqual(legacy["operatorSetting"], "keep")
        self.assertIn(self.foreign, legacy["hooks"]["PreToolUse"][0]["hooks"])
        for groups in legacy["hooks"].values():
            for group in groups:
                self.assertFalse(any(h.get("command", "").startswith(str(self.workspace / "hooks")) for h in group["hooks"]))
        self.assertFalse(self.activate()["changed"])
        r.verify_global(global_settings, self.target, self.workspace)

    def test_global_settings_replacement_preserves_shared_group_permissions(self):
        # Model the shared Claude settings file on a Craft host: its owning
        # group can read it, while other users cannot. Updating hook entries
        # must not silently narrow that access by replacing it with a 0600
        # tempfile owned by the installer.
        self.fixture.user_settings.chmod(0o640)
        before = self.fixture.user_settings.stat()
        self.activate()
        after = self.fixture.user_settings.stat()
        self.assertEqual(stat.S_IMODE(after.st_mode), 0o640)
        self.assertEqual((after.st_uid, after.st_gid), (before.st_uid, before.st_gid))

    def test_private_settings_stage_accepts_inherited_setgid_bit(self):
        target = self.fixture.user_settings
        parent = target.parent
        original_mode = stat.S_IMODE(parent.stat().st_mode)
        parent.chmod(original_mode | stat.S_ISGID)
        try:
            if sys.platform.startswith("linux"):
                probe_name = ".setgid-inheritance-probe"
                parent_fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY)
                try:
                    os.mkdir(probe_name, 0o700, dir_fd=parent_fd)
                    probe = parent / probe_name
                    try:
                        self.assertTrue(probe.stat().st_mode & stat.S_ISGID,
                                        "Linux test filesystem did not reproduce inherited setgid")
                    finally:
                        probe.rmdir()
                finally:
                    os.close(parent_fd)
            before = install.trust.snapshot(target)
            install.trust.publish_bytes(target, before, b'{"setgid_parent":true}\n')
            self.assertEqual(json.loads(target.read_text()), {"setgid_parent": True})
            self.assertFalse(any(parent.glob(".craft-settings-stage-*")))
        finally:
            parent.chmod(original_mode)

    def test_staging_directory_swap_is_rejected(self):
        target = self.fixture.user_settings
        parent = target.parent
        parent_fd = install.trust.open_physical_directory(parent)
        victim = parent / "directory-victim"
        victim.mkdir(mode=0o755)
        before = victim.stat()
        original_open = os.open
        swapped_name = []

        def replace_stage_before_open(name, flags, *args, **kwargs):
            if isinstance(name, str) and name.startswith(".directory-stage-"):
                os.rmdir(name, dir_fd=parent_fd)
                os.rename(victim.name, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
                swapped_name.append(name)
            return original_open(name, flags, *args, **kwargs)

        try:
            with patch.object(install.trust.os, "open", side_effect=replace_stage_before_open):
                with self.assertRaisesRegex(ValueError, "identity"):
                    install.trust.create_private_directory_at(parent_fd, ".directory-stage-")
            after = (parent / swapped_name[0]).stat()
            self.assertEqual((after.st_uid, stat.S_IMODE(after.st_mode)),
                             (before.st_uid, stat.S_IMODE(before.st_mode)))
        finally:
            if swapped_name and (parent / swapped_name[0]).exists():
                os.rename(swapped_name[0], victim.name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
            victim.rmdir()
            os.close(parent_fd)

    def test_broad_staging_directory_replacement_is_rejected_before_use(self):
        target = self.fixture.user_settings
        parent = target.parent
        parent_fd = install.trust.open_physical_directory(parent)
        victim = parent / "broad-directory-victim"
        victim.mkdir(mode=0o755)
        victim.chmod(0o755)
        before = victim.stat()
        original_stat = os.stat
        swapped_name = []

        def replace_stage_before_stat(name, *args, **kwargs):
            if isinstance(name, str) and name.startswith(".prestat-stage-") and not swapped_name:
                os.rmdir(name, dir_fd=parent_fd)
                os.rename(victim.name, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
                swapped_name.append(name)
            return original_stat(name, *args, **kwargs)

        try:
            install.trust._require_dirfd_ops()
            with patch.object(install.trust, "_require_dirfd_ops"), \
                    patch.object(install.trust.os, "stat", side_effect=replace_stage_before_stat):
                with self.assertRaisesRegex(ValueError, "permissions changed"):
                    install.trust.create_private_directory_at(parent_fd, ".prestat-stage-")
            after = (parent / swapped_name[0]).stat()
            self.assertEqual((after.st_uid, stat.S_IMODE(after.st_mode)),
                             (before.st_uid, stat.S_IMODE(before.st_mode)))
        finally:
            if swapped_name and (parent / swapped_name[0]).exists():
                os.rename(swapped_name[0], victim.name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
            victim.rmdir()
            os.close(parent_fd)

    def test_staging_name_symlink_race_cannot_chown_or_chmod_target(self):
        target = self.fixture.user_settings
        before = install.trust.snapshot(target)
        victim = target.parent / "victim"
        victim.write_text("keep ownership and mode")
        victim.chmod(0o640)
        victim_before = victim.stat()
        real_fchown = os.fchown

        def replace_staging_name(fd, uid, gid):
            real_fchown(fd, uid, gid)
            stage_dir = next(target.parent.glob(".craft-router-stage-*"))
            self.assertEqual(stat.S_IMODE(stage_dir.stat().st_mode), 0o700)
            staged = next(stage_dir.glob("settings-*"))
            staged.unlink()
            staged.symlink_to(victim)

        with patch.object(os, "fchown", side_effect=replace_staging_name):
            with self.assertRaises((OSError, ValueError)):
                install.publish(target, before, b'{"replacement":true}\n')

        victim_after = victim.stat()
        self.assertEqual((victim_after.st_uid, victim_after.st_gid),
                         (victim_before.st_uid, victim_before.st_gid))
        self.assertEqual(stat.S_IMODE(victim_after.st_mode), 0o640)
        self.assertEqual(target.read_bytes(), before["raw"])
        self.assertFalse(any(target.parent.glob(".craft-router-stage-*")))

    def test_stage_is_hidden_from_parent_directory_readers_until_publication(self):
        target = self.fixture.user_settings
        before = install.trust.snapshot(target)
        real_fchown = os.fchown
        observed = {}

        def inspect_private_stage(fd, uid, gid):
            real_fchown(fd, uid, gid)
            stage_dir = next(target.parent.glob(".craft-router-stage-*"), None)
            self.assertIsNotNone(stage_dir)
            info = stage_dir.stat()
            self.assertEqual(stat.S_IMODE(info.st_mode), 0o700)
            self.assertEqual(info.st_uid, os.geteuid())
            staged = next(stage_dir.glob("settings-*"))
            self.assertEqual(staged.stat().st_nlink, 1)
            observed["stage_parent"] = stage_dir.name

        with patch.object(os, "fchown", side_effect=inspect_private_stage):
            install.publish(target, before, b'{"replacement":true}\n')

        self.assertTrue(observed["stage_parent"].startswith(".craft-router-stage-"))
        self.assertEqual(target.read_bytes(), b'{"replacement":true}\n')
        self.assertFalse(any(target.parent.glob(".craft-router-stage-*")))

    def test_private_staging_directory_creation_failure_leaves_no_stage(self):
        target = self.fixture.user_settings
        before = install.trust.snapshot(target)
        with patch.object(install.trust, "create_private_directory_at",
                          side_effect=OSError("synthetic staging failure")):
            with self.assertRaisesRegex(OSError, "synthetic staging failure"):
                install.publish(target, before, b'{"replacement":true}\n')
        self.assertFalse(any(target.parent.glob(".craft-router-stage-*")))

    def test_missing_target_parent_replacement_fails_closed(self):
        parent = self.workspace / ".settings-parent-test"
        parent.mkdir(mode=0o700)
        target = parent / "settings.json"
        before = install.trust.snapshot(target, missing=True)
        moved = parent.with_name(parent.name + ".moved")
        os.rename(parent, moved)
        parent.mkdir(mode=0o700)

        try:
            with self.assertRaisesRegex(ValueError, "parent directory changed"):
                install.trust.publish_bytes(target, before, b'{"replacement":true}\n')
            self.assertFalse(target.exists())
        finally:
            shutil.rmtree(parent, ignore_errors=True)
            shutil.rmtree(moved, ignore_errors=True)

    def test_stage_directory_swap_after_open_cannot_redirect_file_creation(self):
        target = self.fixture.user_settings
        before = install.trust.snapshot(target)
        attacker = target.parent / "attacker-owned"
        attacker.mkdir(mode=0o700)
        moved_name = None
        stage_name = None
        original_create = install.trust.create_private_directory_at

        def swap_name_after_open(parent_fd, prefix):
            nonlocal moved_name, stage_name
            name, fd, identity = original_create(parent_fd, prefix)
            if not prefix.startswith(".craft-router-stage-"):
                return name, fd, identity
            stage_name = name
            moved_name = name + ".moved"
            os.rename(name, moved_name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
            os.symlink(str(attacker), name, dir_fd=parent_fd)
            return name, fd, identity

        with patch.object(install.trust, "create_private_directory_at", side_effect=swap_name_after_open):
            install.publish(target, before, b'{"replacement":true}\n')

        self.assertEqual(target.read_bytes(), b'{"replacement":true}\n')
        self.assertEqual(list(attacker.iterdir()), [])
        self.assertTrue((target.parent / moved_name).is_dir())
        (target.parent / stage_name).unlink(missing_ok=True)
        (target.parent / moved_name).rmdir()
        attacker.rmdir()

    def test_fifo_replacement_during_metadata_open_fails_without_blocking(self):
        target = self.fixture.user_settings
        before = install.trust.snapshot(target)
        original_bytes = target.read_bytes()
        saved_name = target.name + ".saved"
        real_open = os.open
        real_snapshot_at = install.trust.snapshot_at
        swapped = {}

        def snapshot_then_swap(directory_fd, name, **kwargs):
            result = real_snapshot_at(directory_fd, name, **kwargs)
            if name == target.name and not swapped:
                os.rename(name, saved_name, src_dir_fd=directory_fd, dst_dir_fd=directory_fd)
                os.mkfifo(target.parent / name, 0o600)
                swapped["done"] = True
            return result

        def open_nonblocking(name, flags, *args, dir_fd=None, **kwargs):
            if name == target.name and dir_fd is not None:
                self.assertTrue(flags & os.O_NONBLOCK, "metadata open must not block on a FIFO replacement")
            return real_open(name, flags, *args, dir_fd=dir_fd, **kwargs)

        try:
            with patch.object(install.trust, "snapshot_at", side_effect=snapshot_then_swap), \
                    patch.object(os, "open", side_effect=open_nonblocking):
                with self.assertRaisesRegex(ValueError, "settings metadata source changed"):
                    install.publish(target, before, b'{"replacement":true}\n')
        finally:
            (target.parent / target.name).unlink(missing_ok=True)
            (target.parent / saved_name).rename(target)

        self.assertTrue(swapped["done"])
        self.assertEqual(target.read_bytes(), original_bytes)
        self.assertFalse(any(target.parent.glob(".craft-router-stage-*")))

    def legacy_gate_group(self, matcher, path):
        return {"matcher": matcher, "hooks": [
            {"type": "command", "command": str(path), "timeout": 10}]}

    def test_obsolete_gate_migration_through_installer_and_router(self):
        legacy_path = self.workspace / install.trust.LEGACY_MUTATION_GATE
        # Main no longer ships the old script. An exact historical descriptor
        # still needs retirement when an earlier operation removed the file.
        legacy_groups = [self.legacy_gate_group(matcher, legacy_path)
                         for matcher in sorted(install.trust.LEGACY_MUTATION_MATCHERS)]
        foreign_group = self.legacy_gate_group(
            "Bash", self.workspace.parent / "operator/hooks/bash/universal-mutation-gate.sh")
        for path in (self.policy_path, self.fixture.settings):
            settings = json.loads(path.read_text())
            if path == self.policy_path:
                # Reconstruct the pre-upgrade policy: old generated guards
                # existed before task-mutation-guard replaced them.
                settings["hooks"]["PreToolUse"] = []
            settings["hooks"]["PreToolUse"].extend(legacy_groups + [foreign_group])
            path.write_text(json.dumps(settings))
        global_settings = json.loads(self.fixture.user_settings.read_text())
        global_settings["hooks"]["PreToolUse"].extend(legacy_groups + [foreign_group])
        self.fixture.user_settings.write_text(json.dumps(global_settings))

        result = subprocess.run(
            ["bash", str(ROOT / "bin/install-hooks.sh"), "--workspace", str(self.workspace),
             "--hooks-root", str(self.workspace), "--target-file", str(self.policy_path)],
            text=True, capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        policy = json.loads(self.policy_path.read_text())
        self.assertEqual(install.trust.retire_legacy_mutation_gate(policy, self.workspace)[1], [])
        self.assertIn(foreign_group["hooks"][0], [
            h for g in policy["hooks"]["PreToolUse"] if g.get("matcher") == "Bash" for h in g["hooks"]])
        self.activate()
        for path in (self.fixture.settings, self.fixture.user_settings):
            settings = json.loads(path.read_text())
            self.assertEqual(install.trust.retire_legacy_mutation_gate(settings, self.workspace)[1], [])
            self.assertIn(foreign_group, settings["hooks"]["PreToolUse"])
        self.assertTrue(install.verify_registration(self.workspace, self.home)["local_registration_verified"])

    def test_legacy_gate_preserves_modified_bytes_and_custom_registration(self):
        legacy_path = self.workspace / install.trust.LEGACY_MUTATION_GATE
        legacy_path.write_text("operator script")
        settings = {"hooks": {"PreToolUse": [self.legacy_gate_group("Bash", legacy_path)]}}
        with self.assertRaisesRegex(ValueError, "operator-modified"):
            install.trust.retire_legacy_mutation_gate(settings, self.workspace)
        self.assertEqual(legacy_path.read_text(), "operator script")
        # Exact reviewed historical file hash is the only matching byte
        # authority. A customized registration still requires reconciliation.
        legacy_path.unlink()
        settings["hooks"]["PreToolUse"][0]["hooks"][0]["timeout"] = 99
        with self.assertRaisesRegex(ValueError, "custom obsolete"):
            install.trust.retire_legacy_mutation_gate(settings, self.workspace)
        self.assertEqual(settings["hooks"]["PreToolUse"][0]["hooks"][0]["timeout"], 99)

    def test_retire_positive_with_exact_reviewed_bytes(self):
        legacy_path = self.workspace / install.trust.LEGACY_MUTATION_GATE
        raw = b"fixture historical bytes"
        legacy_path.write_bytes(raw)
        group = self.legacy_gate_group("Bash", legacy_path)
        foreign = self.legacy_gate_group("Edit", self.workspace.parent / "foreign/universal-mutation-gate.sh")
        settings = {"hooks": {"PreToolUse": [group, foreign]}, "operatorSetting": 42}
        with patch.object(install.trust, "LEGACY_MUTATION_SHA256", hashlib.sha256(raw).hexdigest()):
            updated, retired = install.trust.retire_legacy_mutation_gate(settings, self.workspace)
        self.assertEqual(len(retired), 1)
        self.assertEqual(updated, {"hooks": {"PreToolUse": [foreign]}, "operatorSetting": 42})
        self.assertEqual(legacy_path.read_bytes(), raw)
        self.assertEqual(settings["hooks"]["PreToolUse"], [group, foreign])

    def test_hook_installer_preserves_workspace_settings_access_metadata(self):
        target = self.policy_path
        target.write_text(json.dumps({"operatorSetting": "keep"}))
        target.chmod(0o600)
        before = target.stat()
        result = subprocess.run(
            ["bash", str(ROOT / "bin/install-hooks.sh"), "--workspace", str(self.fixture.workspace),
             "--hooks-root", str(ROOT), "--target-file", str(target)],
            text=True, capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        after = target.stat()
        self.assertEqual((after.st_uid, after.st_gid, stat.S_IMODE(after.st_mode)),
                         (before.st_uid, before.st_gid, 0o600))
        installed = json.loads(target.read_text())
        self.assertEqual(installed["operatorSetting"], "keep")
        self.assertIn("hooks", installed)
        self.assertFalse(any(target.parent.glob(".siege-hooks-stage-*")))

    def test_stage_directory_replaced_before_open_fails_closed(self):
        target = self.fixture.user_settings
        before = install.trust.snapshot(target)
        real_open = os.open
        swapped = {}

        def replace_before_open(name, flags, *args, dir_fd=None, **kwargs):
            if (not swapped and isinstance(name, str) and name.startswith(".craft-router-stage-")
                    and flags & os.O_DIRECTORY and dir_fd is not None):
                swapped["moved"] = name + ".moved"
                os.rename(name, swapped["moved"], src_dir_fd=dir_fd, dst_dir_fd=dir_fd)
                os.mkdir(name, 0o700, dir_fd=dir_fd)
                swapped["replacement"] = name
            return real_open(name, flags, *args, dir_fd=dir_fd, **kwargs)

        with patch.object(os, "open", side_effect=replace_before_open):
            with self.assertRaisesRegex(ValueError, "identity or permissions changed"):
                install.publish(target, before, b'{"replacement":true}\n')

        self.assertTrue(swapped)
        self.assertEqual(target.read_bytes(), before["raw"])
        self.assertEqual(list((target.parent / swapped["replacement"]).iterdir()), [])
        (target.parent / swapped["replacement"]).rmdir()
        (target.parent / swapped["moved"]).rmdir()

    def test_stage_directory_swap_after_leaf_creation_cannot_redirect_publication(self):
        target = self.fixture.user_settings
        before = install.trust.snapshot(target)
        attacker = target.parent / "attacker-owned"
        attacker.mkdir(mode=0o700)
        created = {}
        original_create = install.trust.create_private_directory_at
        original_publish = install.trust.publish_staged_at

        def record_stage(parent_fd, prefix):
            result = original_create(parent_fd, prefix)
            if prefix.startswith(".craft-router-stage-"):
                created["name"] = result[0]
            return result

        def swap_before_publish(parent_fd, target_name, saved, stage_fd, staged_name, target_path):
            moved_name = created["name"] + ".moved"
            os.rename(created["name"], moved_name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
            os.symlink(str(attacker), created["name"], dir_fd=parent_fd)
            created["moved"] = moved_name
            return original_publish(parent_fd, target_name, saved, stage_fd, staged_name, target_path)

        with patch.object(install.trust, "create_private_directory_at", side_effect=record_stage), \
                patch.object(install.trust, "publish_staged_at", side_effect=swap_before_publish):
            install.publish(target, before, b'{"replacement":true}\n')

        self.assertEqual(target.read_bytes(), b'{"replacement":true}\n')
        self.assertEqual(list(attacker.iterdir()), [])
        (target.parent / created["name"]).unlink(missing_ok=True)
        (target.parent / created["moved"]).rmdir()
        attacker.rmdir()

    def test_duplicate_owned_registrations_dedupe_but_other_workspace_survives(self):
        self.activate()
        settings = json.loads(self.fixture.user_settings.read_text())
        settings["hooks"]["PreToolUse"].append(copy.deepcopy(settings["hooks"]["PreToolUse"][-1]))
        other_ws = self.fixture.base / "other"
        other_target = r.router_path(self.home, other_ws)
        other_group = {"matcher": ".*", "hooks": [{"type": "command", "command": r.command_for(other_target, other_ws, "PreToolUse")}]}
        settings["hooks"]["PreToolUse"].append(other_group)
        self.fixture.user_settings.write_text(json.dumps(settings))
        self.activate()
        after = json.loads(self.fixture.user_settings.read_text())
        r.verify_global(after, self.target, self.workspace)
        self.assertIn(other_group, after["hooks"]["PreToolUse"])

    def test_corrupt_missing_and_changed_enrolled_generation_fail_closed(self):
        self.activate()
        self.receipt_path.write_text("{")
        code, stdout, stderr = self.main(self.payload())
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertNotIn("PRIVATE_PROMPT", stdout + stderr)
        self.activate()  # Owned corrupt receipt is repairable from accepted source.
        self.receipt_path.unlink()
        self.assertEqual(self.main(self.payload())[0], 2)
        self.activate()
        self.policy_path.write_text(self.policy_path.read_text() + "\n")
        self.assertEqual(self.main(self.payload())[0], 2)

    def test_taskless_local_mutation_reaches_independent_guards(self):
        self.activate()
        code, value, _ = self.route()
        self.assertEqual(code, 0, value)
        command = "printf taskless-local-mutation"
        code, value, _ = self.route(self.payload(command=command))
        self.assertEqual(code, 0, value)
        audit = (self.session / "data/craft-hook-router-events.jsonl").read_text()
        self.assertNotIn("PRIVATE_PROMPT", audit)
        self.assertNotIn(command, audit)
        self.assertEqual(json.loads(audit.splitlines()[-1])["verdict"], "allow")

    def test_pending_identity_does_not_borrow_env_task_and_reads_remain_possible(self):
        self.activate()
        (self.session / "session.jsonl").write_text(json.dumps({"id": "one"}) + "\n")
        env = {**self.env, "CLAUDE_SESSION_ID": "another-session", "CCP_TASK_ID": "other/task#1"}
        code, value, _ = self.route(event="UserPromptSubmit", env=env)
        self.assertEqual(code, 0)
        self.assertIn("No task authority", value["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.route(env=env)[0], 0)
        self.assertEqual(self.route(self.payload(command="touch must-not-exist"), env=env)[0], 2)

    def test_unbound_bash_helpers_import_sibling_modules(self):
        self.activate()
        (self.session / "session.jsonl").write_text(json.dumps({"id": "one"}) + "\n")
        graphql = "gh api graphql -f query='query{viewer{login}}'"
        self.assertEqual(self.route(self.payload(command=graphql))[0], 0)
        for command in ("git add .", "git push", "gh issue comment 123 --repo example/target --body note"):
            self.assertEqual(self.route(self.payload(command=command))[0], 2)

    def test_unbound_bash_never_loads_unregistered_siblings(self):
        self.activate()
        (self.session / "session.jsonl").write_text(json.dumps({"id": "one"}) + "\n")
        for name in ("git_command", "github_metadata_comment", "ssh_host_policy"):
            (self.workspace / "hooks/lib" / (name + ".py")).write_text(
                "raise RuntimeError('unregistered helper executed')\n")
        prior_modules = {name: sys.modules.get(name) for name in ("task_actions", "git_command", "github_metadata_comment", "ssh_host_policy")}
        prior_path = list(sys.path)
        with patch.dict(sys.modules, {"git_command": object()}):
            ambient_module = sys.modules["git_command"]
            self.assertEqual(self.route(self.payload(command="git add ."))[0], 2)
            self.assertIs(sys.modules["git_command"], ambient_module)
            self.assertEqual(self.route(self.payload(command="gh issue comment 123 --repo example/target --body note"))[0], 2)
            self.assertEqual(self.route(self.payload(command="gh api graphql -f query='query{viewer{login}}'"))[0], 0)
        self.assertEqual(sys.path, prior_path)
        self.assertEqual({name: sys.modules.get(name) for name in prior_modules}, prior_modules)

    def test_unbound_bash_propagates_unexpected_module_failure(self):
        self.activate()
        (self.session / "session.jsonl").write_text(json.dumps({"id": "one"}) + "\n")
        import builtins
        original_import = builtins.__import__

        def failing_import(name, *args, **kwargs):
            if name == "contextvars":
                raise ModuleNotFoundError("contextvars unavailable", name=name)
            return original_import(name, *args, **kwargs)

        prior = sys.modules.get("task_actions")
        with patch("builtins.__import__", side_effect=failing_import):
            with self.assertRaises(ModuleNotFoundError):
                self.route(self.payload(command="printf READ_OK"))
        self.assertIs(sys.modules.get("task_actions"), prior)

    def test_unique_header_identity_corrects_stale_env_without_turn_anchor(self):
        self.activate()
        other = self.workspace / "sessions/two"
        other.mkdir()
        (other / "session.jsonl").write_text(json.dumps({"id": "two", "sdkSessionId": "aaa0010a-0000-4000-8000-000000000000"}) + "\n")
        with patch.object(r, "RUNNING_ROUTER_PATH", self.target):
            _, env, bound, _ = r.session_context(self.payload(), "PreToolUse", {**self.env, "CRAFT_SESSION_DIR": str(other)})
        self.assertTrue(bound)
        self.assertEqual(env["CRAFT_SESSION_DIR"], str(self.session))
        (other / "session.jsonl").write_text(json.dumps({"id": "two", "sdkSessionId": SDK_ID}) + "\n")
        with patch.object(r, "RUNNING_ROUTER_PATH", self.target):
            _, env, bound, _ = r.session_context(self.payload(), "PreToolUse", self.env)
        self.assertFalse(bound)
        self.assertNotIn("CRAFT_SESSION_DIR", env)

    def header_enoent(self, session, count):
        """os.open raises ENOENT for session's header on its first `count` opens (#1284)."""
        path, real, calls = str(session / "session.jsonl"), os.open, []

        def fake(target, flags, *args, **kwargs):
            if str(target) == path:
                calls.append(target)
                if len(calls) <= count:
                    raise FileNotFoundError(2, "injected replacement window", target)
            return real(target, flags, *args, **kwargs)
        return patch.object(os, "open", fake)

    def events(self, session):
        audit = session / "data/craft-hook-router-events.jsonl"
        return [json.loads(line) for line in audit.read_text().splitlines()] if audit.exists() else []

    def test_transient_own_header_enoent_binds_and_records_retries(self):
        self.activate()
        with self.header_enoent(self.session, 2):
            code, value, _ = self.route()
        self.assertEqual(code, 0, value)
        binding = self.events(self.session)[-1]["binding"]
        self.assertEqual(binding, {"result": "bound", "check": "ok", "own_check": "ok",
                                   "own_enoent_retries": 2, "matches": 1, "env_matched": True})

    def test_own_header_enoent_beyond_bound_fails_closed_and_names_check(self):
        self.activate()
        with self.header_enoent(self.session, 1000):
            code, value, _ = self.route(self.payload(command="touch must-not-exist"))
        self.assertEqual(code, 2, value)
        self.assertIn("Binding check: enoent.", value["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertFalse((self.workspace / "must-not-exist").exists())
        # Unbound: no verified session exists to record in, so nothing is written.
        self.assertEqual(self.events(self.session), [])
        with self.header_enoent(self.session, 1000):
            code, value, _ = self.route(event="UserPromptSubmit")
        self.assertEqual(code, 0)
        self.assertIn("Binding check: enoent.", value["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.events(self.session), [])

    def test_unbound_multi_match_names_check_and_writes_no_event(self):
        self.activate()
        other = self.workspace / "sessions/two"
        other.mkdir()
        (other / "session.jsonl").write_text(json.dumps({"id": "two", "sdkSessionId": SDK_ID}) + "\n")
        code, value, _ = self.route(self.payload(command="touch must-not-exist"))
        self.assertEqual(code, 2, value)
        self.assertIn("Binding check: multi-match.", value["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertEqual((self.events(self.session), self.events(other)), ([], []))
        self.assertFalse((self.workspace / "must-not-exist").exists())

    def test_mistagged_env_dir_with_failing_header_receives_no_event(self):
        # #1099 mis-tag: the env names a concurrent sibling whose header fails a
        # check (or is mid-replacement). The caller is unbound; the sibling must
        # never receive this caller's event, whatever check failed.
        self.activate()
        other = self.workspace / "sessions/two"
        other.mkdir()
        (self.session / "session.jsonl").write_text(json.dumps({"id": "one"}) + "\n")
        env = {**self.env, "CRAFT_SESSION_DIR": str(other)}
        headers = {"id-mismatch": json.dumps({"id": "victim", "sdkSessionId": SDK_ID}) + "\n",
                   "parse": "{half-written", "sdk-id-invalid": json.dumps({"id": "two", "sdkSessionId": "x"}) + "\n",
                   "no-match": json.dumps({"id": "two", "sdkSessionId": "aaa0010a-0000-4000-8000-000000000000"}) + "\n"}
        for check, header in headers.items():
            with self.subTest(check=check):
                (other / "session.jsonl").write_text(header)
                code, value, _ = self.route(self.payload(command="touch must-not-exist"), env=env)
                self.assertEqual(code, 2, value)
                self.assertIn(f"Binding check: {check}.", value["hookSpecificOutput"]["permissionDecisionReason"])
        with self.subTest(check="nlink"):
            os.link(other / "session.jsonl", self.workspace / "second-link")
            self.assertEqual(self.route(self.payload(command="touch must-not-exist"), env=env)[0], 2)
            os.unlink(self.workspace / "second-link")
        with self.subTest(check="enoent"), self.header_enoent(other, 1000):
            code, value, _ = self.route(self.payload(command="touch must-not-exist"), env=env)
            self.assertIn("Binding check: enoent.", value["hookSpecificOutput"]["permissionDecisionReason"])
        self.assertFalse((other / "data").exists())
        self.assertFalse((self.workspace / "must-not-exist").exists())

    def test_unbound_payload_aliases_cannot_authorize_mutations(self):
        self.activate()
        (self.session / "session.jsonl").write_text('{"id":"one"}\n')
        for alias in ({"craftSessionId": "one"}, {"transcript_path": str(self.session / "transcript.jsonl")}):
            value = json.loads(self.payload(tool="Write"))
            value.update(alias)
            value["tool_input"] = {"file_path": str(self.session / "tasks/bootstrap/think-gate.json"), "content": "{}"}
            self.assertEqual(self.route(json.dumps(value).encode())[0], 2)
            value["tool_name"] = "Bash"
            value["tool_input"] = {"command": "touch forbidden"}
            self.assertEqual(self.route(json.dumps(value).encode())[0], 2)
        self.assertEqual(self.route(self.payload(command="printf READ_OK"))[0], 0)

    def test_metadata_command_prose_passes_entire_registered_bash_stack(self):
        source = json.loads((ROOT / 'hooks/settings-snippet.json').read_text())
        policy = json.loads(self.policy_path.read_text())
        policy['hooks']['PreToolUse'] = source['hooks']['PreToolUse']
        policy = json.loads(json.dumps(policy).replace('/path/to/claude-configs-public', str(self.workspace)))
        self.policy_path.write_text(json.dumps(policy))
        self.activate()
        command = "gh pr edit 123 -R example/target --body 'gh pr create; gh pr merge 1; git commit -m done; completed with pending blocker'"
        value = json.loads(self.payload(command=command))
        value['cwd'] = str(ROOT)
        hooks = r.matching_hooks(policy, 'PreToolUse', value)
        self.assertEqual(len(hooks), 16)
        self.assertEqual(self.route(json.dumps(value).encode())[0], 0)
        value['tool_input']['command'] = command + '; touch ' + str(self.workspace / 'outside.md')
        self.assertEqual(self.route(json.dumps(value).encode())[0], 2)
        self.assertFalse((self.workspace / 'outside.md').exists())

    def test_unbound_metadata_edit_is_explicit_and_classifier_is_pinned(self):
        self.activate()
        (self.session / "session.jsonl").write_text('{"id":"one"}\n')
        command = "gh pr edit 123 --repo example/target --body 'completed, blocked elsewhere'"
        self.assertEqual(self.route(self.payload(command=command))[0], 0)
        for suffix in ("; touch forbidden", "; gh pr merge 123 --repo example/target"):
            self.assertEqual(self.route(self.payload(command=command + suffix))[0], 2)
        self.assertEqual(self.route(self.payload(command="gh pr edit 123 --repo example/target --base main"))[0], 2)
        self.assertFalse((self.workspace / 'forbidden').exists())
        classifier = self.workspace / 'hooks/lib/task_actions.py'
        classifier.write_text(classifier.read_text() + '\n# changed after registration\n')
        with self.assertRaisesRegex(r.RoutingError, "digest|hash|pin|generation"):
            self.route(self.payload(command=command))

    def test_enrolled_missing_and_malformed_session_binding(self):
        self.activate()
        for marker in (None, "{{SESSION_PATH}}"):
            env = {**self.env, "CRAFT_AGENT_WORKSPACE": str(self.workspace)}
            env.pop("CRAFT_SESSION_DIR", None)
            if marker:
                env["CRAFT_SESSION_DIR"] = marker
            with patch.object(r, "craft_ancestry", return_value=True):
                with self.assertRaises(r.RoutingError):
                    r.route(self.payload(), "PreToolUse", self.workspace, env)
            with patch.object(r, "craft_ancestry", return_value=False):
                self.assertEqual(r.route(self.payload(), "PreToolUse", self.workspace, env), (0, None, ""))

    def test_registered_anchor_provenance_and_ambiguity(self):
        self.activate()
        other = self.workspace / "sessions/two"
        other.mkdir()
        other_id = "aaa0010a-0000-4000-8000-000000000000"
        (other / "session.jsonl").write_text(json.dumps({"id": "two", "sdkSessionId": other_id}) + "\n")
        meta = self.session / "meta"
        meta.mkdir(exist_ok=True)
        anchor = meta / "claude-turn-anchors.json"
        anchor.write_text("unexpected text " + other_id)
        payload = json.loads(self.payload())
        payload["session_id"] = other_id
        def binding():
            with patch.object(r, "RUNNING_ROUTER_PATH", self.target):
                return r.session_context(json.dumps(payload).encode(), "PreToolUse", self.env)
        self.assertEqual(binding()[1]["CRAFT_SESSION_DIR"], str(other))
        mutation = dict(payload, tool_name="Write", tool_input={"file_path": str(self.session / "tasks/borrowed/think-gate.json"), "content": "{}"})
        self.assertEqual(self.route(json.dumps(mutation).encode())[0], 2)
        anchor.write_text(json.dumps({"anchors": {"message": {"sdkSessionId": other_id}}}))
        self.assertFalse(binding()[2])
        anchor.unlink()
        external = self.fixture.base / "external-anchors.json"
        external.write_text(json.dumps({"anchors": {"message": {"sdkSessionId": other_id}}}))
        anchor.symlink_to(external)
        self.assertEqual(binding()[1]["CRAFT_SESSION_DIR"], str(other))

    def test_binding_becoming_ambiguous_cannot_create_uuid_scratch(self):
        self.activate()
        execute = r.execute_hook
        def race(*args, **kwargs):
            other = self.workspace / "sessions/two"
            other.mkdir(exist_ok=True)
            (other / "session.jsonl").write_text(json.dumps({"id": "two", "sdkSessionId": SDK_ID}) + "\n")
            return execute(*args, **kwargs)
        value = json.loads(self.payload(tool="Write"))
        value["craftSessionId"] = SDK_ID
        value["tool_input"] = {"file_path": str(self.workspace / "sessions" / SDK_ID / "tasks/borrowed/think-gate.json"), "content": "{}"}
        with patch.object(r, "execute_hook", side_effect=race):
            self.assertEqual(self.route(json.dumps(value).encode())[0], 2)

    def test_whole_invocation_output_is_bounded(self):
        self.activate()
        with patch.object(r, "matching_hooks", return_value=[("one", 5), ("two", 5)]), \
             patch.object(r, "execute_hook", return_value=(0, "x" * (r.LIMIT // 2 + 1), "")):
            with self.assertRaisesRegex(r.RoutingError, "invocation bound"):
                self.route()

    def test_owned_registration_execution_metadata_must_match(self):
        self.activate()
        original = json.loads(self.fixture.user_settings.read_text())
        for change in ({"type": "prompt"}, {"async": True}, {"timeout": 0.001}):
            value = copy.deepcopy(original)
            owned = value["hooks"]["PreToolUse"][-1]["hooks"][0]
            owned.update(change)
            self.fixture.user_settings.write_text(json.dumps(value))
            with self.assertRaises(r.RoutingError):
                install.verify_registration(self.workspace, self.home)
        disabled = copy.deepcopy(original)
        disabled["disableAllHooks"] = True
        self.fixture.user_settings.write_text(json.dumps(disabled))
        with self.assertRaises(r.RoutingError):
            install.verify_registration(self.workspace, self.home)
        prompt = copy.deepcopy(original)
        prompt["hooks"]["UserPromptSubmit"][-1]["matcher"] = "unexpected"
        self.fixture.user_settings.write_text(json.dumps(prompt))
        with self.assertRaises(r.RoutingError):
            install.verify_registration(self.workspace, self.home)
        self.fixture.user_settings.write_text(json.dumps(original))

    def test_protocol_context_dedupe_explicit_denials_and_conflicts(self):
        context = json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": "once"}})
        denial = json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "deny", "permissionDecisionReason": "policy"}})
        code, value, stderr = r.aggregate("PreToolUse", [(0, context, "note"), (0, context, "note"), (0, denial, "")])
        self.assertEqual(code, 0)  # SDK JSON denial remains a denial without inventing exit status.
        self.assertEqual(value["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertEqual(value["hookSpecificOutput"]["additionalContext"], "once")
        self.assertEqual(stderr, "note")
        code, value, _ = r.aggregate("UserPromptSubmit", [(0, '{"continue":false,"stopReason":"hard stop"}', "")])
        self.assertFalse(value["continue"])
        for data in ({"unknown": True}, {"decision": {}}, {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": []}}):
            with self.assertRaises(r.RoutingError):
                r.aggregate("PreToolUse", [(0, json.dumps(data), "")])
        for field, values in (("updatedInput", [{"x": 1}, {"x": 2}]), ("permissionDecision", ["allow", "deny"])):
            outputs = [(0, json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", field: value}}), "") for value in values]
            with self.assertRaises(r.RoutingError):
                r.aggregate("PreToolUse", outputs)

    def test_policy_hook_env_is_delivered_but_cannot_override_verified_identity(self):
        policy = json.loads(self.policy_path.read_text())
        policy["env"] = {"MANAGED_FLAG": "arrived", "CLAUDE_CA_ENFORCE": "1", "CRAFT_SESSION_DIR": "/stale/session", "CCP_TASK_ID": "wrong/task#9"}
        self.policy_path.write_text(json.dumps(policy))
        self.activate()
        with patch.object(r, "RUNNING_ROUTER_PATH", self.target):
            _, env, bound, _ = r.session_context(self.payload(), "PreToolUse", self.env)
        self.assertTrue(bound)
        self.assertEqual(env["MANAGED_FLAG"], "arrived")
        self.assertEqual(env["CLAUDE_CA_ENFORCE"], "1")
        self.assertEqual(env["CRAFT_SESSION_DIR"], str(self.session))
        self.assertNotIn("CCP_TASK_ID", env)
        code, stdout, _ = r.execute_hook("printf '%s' \"$MANAGED_FLAG\"", self.payload(), env, 2)
        self.assertEqual((code, stdout), (0, "arrived"))
        self.assertNotIn("MANAGED_FLAG", self.env)

    def test_whole_main_budget_covers_pathological_matcher(self):
        self.activate()
        policy = {"hooks": {"PreToolUse": [{"matcher": "(a+)+$", "hooks": [{"type": "command", "command": "true"}]}]}}
        self.policy_path.write_text(json.dumps(policy))
        receipt = json.loads(self.receipt_path.read_text())
        receipt["policy_sha256"] = hashlib.sha256(self.policy_path.read_bytes()).hexdigest()
        self.receipt_path.write_text(json.dumps(receipt))
        raw = self.payload(tool="a" * 80 + "!")
        start = time.monotonic()
        with patch.object(r, "TOTAL_SECONDS", 0.15):
            code, stdout, stderr = self.main(raw)
        self.assertEqual(code, 2)
        self.assertIn("budget", stderr)
        self.assertLess(time.monotonic() - start, 2)
        self.assertEqual(json.loads(stdout)["hookSpecificOutput"]["permissionDecision"], "deny")

    def install_policy(self, hooks):
        self.policy_path.write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": hooks}]}}))
        receipt = json.loads(self.receipt_path.read_text())
        receipt["policy_sha256"] = hashlib.sha256(self.policy_path.read_bytes()).hexdigest()
        self.receipt_path.write_text(json.dumps(receipt))

    def slow_hook(self, name="slow-fixture.sh"):
        script = self.workspace / "hooks/git" / name
        script.write_text("#!/bin/bash\nsleep 5\n")
        return f"bash {shlex.quote(str(script))}"

    def test_hook_timeout_names_hook_and_elapsed_without_installer_advice(self):
        # #1163 AC1: a timeout is not a registration fault; say which hook and how long.
        self.activate()
        self.install_policy([{"type": "command", "command": self.slow_hook(), "timeout": 0.3}])
        start = time.monotonic()
        code, stdout, stderr = self.main(self.payload())
        self.assertLess(time.monotonic() - start, 3)
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
        self.assertIn("workspace hook git/slow-fixture.sh timed out after", stderr)
        self.assertIn("(limit 0.3s)", stderr)
        elapsed = float(stderr.split("timed out after ", 1)[1].split("s", 1)[0])
        self.assertGreaterEqual(elapsed, 0.3)
        self.assertNotIn("exact-main installer", stderr)
        self.assertNotIn("Repair registration", stderr)

    def test_event_budget_cut_names_hook_without_installer_advice(self):
        self.activate()
        self.install_policy([{"type": "command", "command": self.slow_hook("budget-fixture.sh"), "timeout": 30}])
        with patch.object(r, "TOTAL_SECONDS", 0.4):
            code, stdout, stderr = self.main(self.payload())
        self.assertEqual(code, 2)
        self.assertEqual(json.loads(stdout)["hookSpecificOutput"]["permissionDecision"], "deny")
        # The per-hook deadline and the whole-invocation alarm race at the same
        # instant; either message must name the hook and omit the reinstall advice.
        self.assertIn("git/budget-fixture.sh", stderr)
        self.assertRegex(stderr, r"(timed out after [0-9.]+s \(limit 0\.4s\); its 30s timeout was cut by the 0\.4s event budget"
                                 r"|exceeded its 0\.4s time budget after [0-9.]+s while git/budget-fixture\.sh had run)")
        self.assertNotIn("exact-main installer", stderr)

    def test_registration_failures_keep_installer_advice(self):
        # #1163 AC2: the advice is reserved for faults a reinstall repairs.
        self.activate()
        self.receipt_path.write_text("{")
        code, _, stderr = self.main(self.payload())
        self.assertEqual(code, 2)
        self.assertIn("Repair registration from native CLI with the exact-main installer.", stderr)
        self.activate()
        self.policy_path.write_text(self.policy_path.read_text() + "\n")
        with self.assertRaises(r.RegistrationError):
            self.route()
        code, _, stderr = self.main(self.payload())
        self.assertEqual(code, 2)
        self.assertIn("Craft hook generation changed", stderr)
        self.assertIn("exact-main installer", stderr)

    def test_cli_contains_documented_installer_failures(self):
        failures = (
            TypeError("malformed installer input"),
            ImportError("installer dependency unavailable"),
            subprocess.SubprocessError("installer subprocess failed"),
        )
        for failure in failures:
            stdout, stderr = io.StringIO(), io.StringIO()
            with self.subTest(exception=type(failure).__name__), \
                 patch.object(install, "install", side_effect=failure), \
                 patch.object(sys, "argv", ["installer", "--workspace", str(self.workspace)]), \
                 contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                self.assertEqual(install.main(), 2)
            self.assertEqual(stdout.getvalue(), "")
            self.assertIn(str(failure), stderr.getvalue())
            self.assertIn("Craft hook registration not verified", stderr.getvalue())

    def test_non_registration_routing_errors_omit_installer_advice(self):
        self.activate()
        with patch.object(r, "matching_hooks", side_effect=r.RoutingError("workspace matcher must be a regex")):
            code, _, stderr = self.main(self.payload())
        self.assertEqual(code, 2)
        self.assertIn("failed closed: workspace matcher must be a regex.", stderr)
        self.assertNotIn("exact-main installer", stderr)
        with patch.object(r, "matching_hooks", side_effect=KeyError("crash")):
            code, _, stderr = self.main(self.payload())
        self.assertEqual(code, 2)
        self.assertIn("failed closed: KeyError.", stderr)
        self.assertNotIn("exact-main installer", stderr)

    def test_hook_label_names_policy_hook_files(self):
        self.assertEqual(r.hook_label("bash /w/hooks/git/detect-ai-fingerprints.sh"), "git/detect-ai-fingerprints.sh")
        self.assertEqual(r.hook_label("python3 '/w s/hooks/lib/x.py' --flag"), "lib/x.py")
        self.assertEqual(r.hook_label("sleep 5"), "sleep 5")
        self.assertEqual(len(r.hook_label("x" * 200)), 80)

    def test_large_write_keeps_original_stdin_and_bounded_metadata_with_context(self):
        self.activate()
        (self.session / "data").mkdir(exist_ok=True)
        value = json.loads(self.payload(tool="Write"))
        value["tool_input"] = {"file_path": str(self.session / "data/large-positive.txt"), "content": "x" * 1040000}
        raw = json.dumps(value).encode()
        self.assertLessEqual(len(raw), r.LIMIT)
        environment = {**self.env, "VALID_CONTEXT_PADDING": "p" * 100000}
        execute, observed = r.execute_hook, []
        def capture(command, original, child_environment, timeout):
            self.assertEqual(original, raw)
            metadata = json.loads(child_environment["CCP_HOOK_INPUT_JSON"])
            self.assertEqual(metadata["tool_input"]["content"], "")
            self.assertEqual(metadata["tool_input"]["file_path"], value["tool_input"]["file_path"])
            self.assertLessEqual(len(child_environment["CCP_HOOK_INPUT_JSON"].encode()), 98304)
            self.assertEqual(child_environment["VALID_CONTEXT_PADDING"], "p" * 100000)
            observed.append(True)
            return execute(command, original, child_environment, timeout)
        with patch.object(r, "execute_hook", side_effect=capture):
            self.assertEqual(self.route(raw, env=environment)[0], 0)
        self.assertTrue(observed)
        outside = self.fixture.base / "outside/large-negative.txt"
        value["tool_input"]["file_path"] = str(outside)
        self.assertEqual(self.route(json.dumps(value).encode(), env=environment)[0], 0)
        self.assertFalse(outside.exists())

    def test_metadata_preserves_bash_command_and_enforces_byte_bounds(self):
        command = "echo " + "x" * 5000
        value = json.loads(self.payload(command=command))
        self.assertEqual(json.loads(r.metadata_environment(value))["tool_input"]["command"], command)
        value["tool_input"]["command"] = "é" * 32769
        with self.assertRaisesRegex(r.RoutingError, "64 KiB"):
            r.metadata_environment(value)
        value = json.loads(self.payload(tool="Write"))
        value["tool_input"]["many"] = ["x" * 4000] * 25
        self.assertNotIn("many", json.loads(r.metadata_environment(value))["tool_input"])
        value["cwd"] = "x" * 98305
        with self.assertRaisesRegex(r.RoutingError, "96 KiB"):
            r.metadata_environment(value)

    def test_many_small_edits_keep_original_stdin_and_scope(self):
        self.activate()
        value = json.loads(self.payload(tool="MultiEdit"))
        value['tool_input'] = {'file_path': str(self.session / 'data/large.txt'),
                              'edits': [{'old_string': 'a' * 4000, 'new_string': 'b' * 4000}] * 30}
        raw = json.dumps(value).encode()
        execute, observed = r.execute_hook, []
        def capture(command, original, environment, timeout):
            self.assertEqual(original, raw)
            self.assertEqual(json.loads(environment['CCP_HOOK_INPUT_JSON'])['tool_input']['edits'], [])
            observed.append(True)
            return execute(command, original, environment, timeout)
        with patch.object(r, 'execute_hook', side_effect=capture):
            self.assertEqual(self.route(raw)[0], 0)
        self.assertTrue(observed)
        value['tool_input']['file_path'] = str(self.fixture.base / 'outside.txt')
        self.assertEqual(self.route(json.dumps(value).encode())[0], 0)

    def test_metadata_helper_is_verified_before_import(self):
        self.activate()
        helper = self.workspace / 'hooks/lib/hook_payload.py'
        helper.write_text('raise AssertionError("unverified helper executed")\n')
        with self.assertRaises(r.RoutingError):
            self.route()

    def test_bounded_execution_handles_stdout_stderr_timeout_and_large_stdin(self):
        command = "python3 -c 'import sys; data=sys.stdin.read(); print(len(data)); print(\"diagnostic\", file=sys.stderr)'"
        code, stdout, stderr = r.execute_hook(command, b"x" * 200000, self.env, 3)
        self.assertEqual((code, stdout.strip(), stderr.strip()), (0, "200000", "diagnostic"))
        start = time.monotonic()
        with self.assertRaises(r.RoutingError):
            r.execute_hook("sleep 5", b"x" * 200000, self.env, 0.15)
        self.assertLess(time.monotonic() - start, 2)

    def test_concurrent_cli_change_preserved_and_receipt_stays_inactive(self):
        publish = install.publish
        concurrent = {**self.original_global, "concurrentCli": True}
        def race(path, before, raw):
            if path == self.fixture.user_settings:
                path.write_text(json.dumps(concurrent))
            return publish(path, before, raw)
        with patch.object(install, "publish", side_effect=race), self.assertRaisesRegex(ValueError, "concurrent"):
            self.activate()
        self.assertEqual(json.loads(self.fixture.user_settings.read_text()), concurrent)
        self.assertEqual(json.loads(self.receipt_path.read_text())["state"], "staging")


if __name__ == "__main__":
    unittest.main()
