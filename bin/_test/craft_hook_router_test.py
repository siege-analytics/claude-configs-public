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

    def install_policy(self, hooks):
        self.policy_path.write_text(json.dumps({"hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": hooks}]}}))
        receipt = json.loads(self.receipt_path.read_text())
        receipt["policy_sha256"] = hashlib.sha256(self.policy_path.read_bytes()).hexdigest()
        self.receipt_path.write_text(json.dumps(receipt))

    def slow_hook(self, name="slow-fixture.sh"):
        script = self.workspace / "hooks/git" / name
        script.write_text("#!/bin/bash\nsleep 5\n")
        return f"bash {shlex.quote(str(script))}"

    def test_a_broken_registration_never_locks_a_session(self):
        danger = json.dumps({**json.loads(self.payload()), "tool_input": {"command": "git push --force origin main"}}).encode()
        def faults():
            yield "receipt", lambda: self.receipt_path.write_text("{")
            yield "no receipt", self.receipt_path.unlink
            yield "policy", lambda: self.policy_path.write_text(self.policy_path.read_text() + "\n")
            yield "guard", lambda: (self.workspace / "hooks/guard.py").write_text("changed")
        for name, damage in faults():
            shutil.copy2(ROOT / "hooks/guard.py", self.workspace / "hooks/guard.py")
            self.activate()
            damage()
            with self.subTest(name):
                code, stdout, stderr = self.main(self.payload())
                self.assertEqual((code, "deny" in stdout), (0, False), stderr)
                self.assertIn("note: the guard did not run", stderr)
                self.assertIn('"deny"', self.main(danger)[1])
            if name == "policy":
                self.policy_path.write_text(self.policy_path.read_text()[:-1])

    def test_missing_or_crashing_router_is_a_note(self):
        missing = self.fixture.base / "missing router's $literal.py"
        command = r.command_for(missing, self.workspace, "PreToolUse")
        for text in (None, 'raise RuntimeError("synthetic startup failure")\n'):
            if text:
                missing.write_text(text)
            result = subprocess.run(command, shell=True, input="{}", env=self.env, text=True, capture_output=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
        missing.write_text("raise SystemExit(2)\n")
        self.assertEqual(subprocess.run(command, shell=True, input="{}", env=self.env, text=True, capture_output=True, timeout=10).returncode, 2)

    def test_installer_replaces_the_old_wrapper_that_locked_sessions(self):
        settings = copy.deepcopy(self.original_global)
        old = r.command_for(self.target, self.workspace, "PreToolUse", r.OLD_BOOTSTRAP_SHELL)
        settings["hooks"]["PreToolUse"].append({"matcher": ".*", "hooks": [{"type": "command", "command": old, "timeout": 120}]})
        self.fixture.user_settings.write_text(json.dumps(settings))
        self.activate()
        commands = [h["command"] for g in json.loads(self.fixture.user_settings.read_text())["hooks"]["PreToolUse"] for h in g["hooks"]]
        self.assertNotIn(old, commands)
        self.assertEqual(commands.count(r.command_for(self.target, self.workspace, "PreToolUse")), 1)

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

    def test_hook_label_names_policy_hook_files(self):
        self.assertEqual(r.hook_label("bash /w/hooks/git/detect-ai-fingerprints.sh"), "git/detect-ai-fingerprints.sh")
        self.assertEqual(r.hook_label("python3 '/w s/hooks/lib/x.py' --flag"), "lib/x.py")
        self.assertEqual(r.hook_label("sleep 5"), "sleep 5")
        self.assertEqual(len(r.hook_label("x" * 200)), 80)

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
