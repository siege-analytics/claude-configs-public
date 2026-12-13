#!/usr/bin/env python3
"""Regression tests for the compact-kernel Craft Agent auto-mount."""
import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("progressive_build", ROOT / "bin" / "build.py")
build = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = build
spec.loader.exec_module(build)


def deploy(workspace: Path) -> None:
    with redirect_stdout(io.StringIO()):
        build.deploy_to_workspace(workspace)


def main() -> None:
    if not (ROOT / "dist" / "flat" / "skills" / "KERNEL.md").is_file():
        raise AssertionError("full build required before progressive mount test")
    with tempfile.TemporaryDirectory() as raw:
        base = Path(raw)

        malformed = base / "broken-policy.json"
        original_malformed = b'{"operator": incomplete'
        malformed.write_bytes(original_malformed)
        try:
            build._merge_ca_enforcement_settings(ROOT / "dist/craft-agent/settings-enforcement.json", malformed)
        except build.BuildError as exc:
            assert "refusing to overwrite" in str(exc), str(exc)
        else:
            raise AssertionError("malformed operator policy was overwritten")
        assert malformed.read_bytes() == original_malformed

        migrated = base / "migrated"
        migrated.mkdir()
        (migrated / ".claude").mkdir()
        (migrated / ".claude" / "settings.json").write_text("{}\n")
        operator_hook = migrated / "hooks" / "operator-owned" / "keep.sh"
        operator_hook.parent.mkdir(parents=True)
        operator_hook.write_text("#!/bin/sh\n# operator-owned hook\n")
        (migrated / "CLAUDE.md").symlink_to("RULES_BUNDLE.md")
        deploy(migrated)
        assert (migrated / "CLAUDE.md").is_symlink()
        assert (migrated / "CLAUDE.md").readlink() == Path("KERNEL.md")
        assert (migrated / "KERNEL.md").is_file()
        assert (migrated / "RULES_BUNDLE.md").is_file()
        assert (migrated / "bin" / "review-risk.py").is_file()
        assert (migrated / "catalog" / "review-risk-policy.json").is_file()
        assert (migrated / "bin" / "resolve-load-set.py").is_file()
        assert (migrated / "catalog" / "resolver-manifest.json").is_file()
        assert operator_hook.read_text() == "#!/bin/sh\n# operator-owned hook\n"
        manifest = migrated / "hooks" / "enforcement-manifest.json"
        assert manifest.read_bytes() == (migrated / "enforcement-manifest.json").read_bytes()
        policy = subprocess.run(
            ["bash", "-c", '. "$1"; gate_runtime_policy_strict think-gate craft',
             "registry-probe", str(migrated / "hooks/lib/gate-registry.sh")],
            text=True, capture_output=True, check=True,
            env={key: value for key, value in os.environ.items()
                 if key != "CCP_ENFORCEMENT_MANIFEST"}, timeout=60,
        )
        assert policy.stdout.strip() == "advisory", policy.stdout + policy.stderr
        hook = migrated / "hooks" / "resolver" / "inject-resolver.sh"
        routed = subprocess.run(
            ["bash", str(hook)],
            input=json.dumps({"prompt": "review this Python module", "cwd": str(migrated)}),
            text=True, capture_output=True, check=True, timeout=60,
        )
        assert "load: coding" in routed.stdout and "load: python" in routed.stdout
        # The boundary fixture must remain oversized when real skills shrink.
        oversized = base / "oversized-package"
        shutil.copytree(migrated, oversized, symlinks=True)
        oversized_merge = oversized / "skills/merge/SKILL.md"
        oversized_merge.write_text("# Synthetic budget fixture\n" + "x" * 80001)
        oversized_manifest = json.loads((oversized / "catalog/resolver-manifest.json").read_text())
        fixture_inventory = {"items": list(oversized_manifest["known_by_source"].values())}
        for item in fixture_inventory["items"]:
            if item["slug"] == "merge":
                item["characters"] = len(oversized_merge.read_text())
                item["estimated_tokens"] = (item["characters"] + 3) // 4
        fixture_inventory_path = base / "oversized-inventory.json"
        fixture_inventory_path.write_text(json.dumps(fixture_inventory))
        boundary = subprocess.run(
            [sys.executable, str(oversized / "bin" / "resolve-load-set.py"),
             "--prompt", "[skill:merge] [skill:self-review]", "--repo", "other/repo",
             "--inventory", str(fixture_inventory_path)],
            text=True, capture_output=True, check=True, timeout=60,
        )
        boundary_result = json.loads(boundary.stdout)
        actual_characters = sum(
            len((oversized / "skills" / slug / "SKILL.md").read_text())
            for slug in ("merge", "self-review")
        )
        assert actual_characters > 80000
        assert boundary_result["state"] == "over-budget" and boundary_result["selected"] == []
        assert boundary_result["selected_content"]["characters"] == actual_characters
        verified = subprocess.run(
            ["bash", str(ROOT / "bin" / "verify-enforcement.sh"),
             "--target", str(migrated), "--mode", "craft-agent"],
            text=True, capture_output=True, timeout=60,
        )
        assert verified.returncode == 0, verified.stdout + verified.stderr

        # Preserved-session snapshots are evidence, not active project
        # workspaces. Their historical instructions must not block installing
        # the current workspace kernel, but aliases and lookalike paths stay
        # guarded.
        archived_policy = migrated / "preserved-sessions/20261202/session-a/data/repo/CLAUDE.md"
        archived_policy.parent.mkdir(parents=True)
        archived_policy.write_text("historical project instructions\n")
        archived_verified = subprocess.run(
            ["bash", str(ROOT / "bin" / "verify-enforcement.sh"),
             "--target", str(migrated), "--mode", "craft-agent"],
            text=True, capture_output=True, timeout=60,
        )
        assert archived_verified.returncode == 0, archived_verified.stdout + archived_verified.stderr

        # Command substitution must preserve a trailing newline that belongs
        # to the resolved directory name; otherwise `data\n` is mistaken for
        # the excluded `data` ancestor.
        trailing_newline_data = migrated / "preserved-sessions/20261202/session-trailing/data\n"
        trailing_newline_data.mkdir(parents=True)
        trailing_newline_alias = migrated / "trailing-newline-alias"
        trailing_newline_alias.symlink_to(trailing_newline_data, target_is_directory=True)
        trailing_newline_verified = subprocess.run(
            ["bash", str(ROOT / "bin" / "verify-enforcement.sh"),
             "--target", str(migrated), "--mode", "craft-agent"],
            text=True, capture_output=True, timeout=60,
        )
        assert trailing_newline_verified.returncode == 0, (
            trailing_newline_verified.stdout + trailing_newline_verified.stderr
        )
        trailing_newline_alias.unlink()
        shutil.rmtree(migrated / "preserved-sessions/20261202/session-trailing")

        newline_policy = migrated / "preserved-sessions/20261202/session-c/data\n-active/CLAUDE.md"
        newline_policy.parent.mkdir(parents=True)
        newline_policy.write_text("a newline-containing lookalike is active policy\\n")
        newline_verified = subprocess.run(
            ["bash", str(ROOT / "bin" / "verify-enforcement.sh"),
             "--target", str(migrated), "--mode", "craft-agent"],
            text=True, capture_output=True, timeout=60,
        )
        newline_output = newline_verified.stdout + newline_verified.stderr
        assert newline_verified.returncode != 0 and (
            "-active/CLAUDE.md must be empty, equal verified KERNEL.md, or resolve directly to it"
            in newline_output
        ), newline_output
        shutil.rmtree(migrated / "preserved-sessions/20261202/session-c")

        archive_alias = migrated / "archive-evidence-alias"
        archive_alias.symlink_to(migrated / "preserved-sessions/20261202/session-a/data", target_is_directory=True)
        aliased_archive = subprocess.run(
            ["bash", str(ROOT / "bin" / "verify-enforcement.sh"),
             "--target", str(migrated), "--mode", "craft-agent"],
            text=True, capture_output=True, timeout=60,
        )
        assert aliased_archive.returncode != 0 and "descendant directory symlink" in (
            aliased_archive.stdout + aliased_archive.stderr
        ), (
            aliased_archive.stdout + aliased_archive.stderr
        )
        archive_alias.unlink()

        # An archive link back to active project storage must not make a
        # separate alias to that scanned storage look like excluded evidence.
        reverse_target = migrated / "projects/reverse-target"
        reverse_target.mkdir(parents=True)
        project_alias = migrated / "project-alias"
        project_alias.symlink_to(reverse_target, target_is_directory=True)
        reverse_archive_data = migrated / "preserved-sessions/20261202/session-b/data"
        reverse_archive_data.parent.mkdir(parents=True)
        reverse_archive_data.symlink_to(reverse_target, target_is_directory=True)
        reverse_alias_verified = subprocess.run(
            ["bash", str(ROOT / "bin" / "verify-enforcement.sh"),
             "--target", str(migrated), "--mode", "craft-agent"],
            text=True, capture_output=True, timeout=60,
        )
        assert reverse_alias_verified.returncode == 0, (
            reverse_alias_verified.stdout + reverse_alias_verified.stderr
        )
        project_alias.unlink()
        reverse_archive_data.unlink()
        shutil.rmtree(migrated / "preserved-sessions/20261202/session-b")
        shutil.rmtree(migrated / "projects")

        lookalike_policy = migrated / "preserved-sessions-old/20261202/session-a/data/CLAUDE.md"
        lookalike_policy.parent.mkdir(parents=True)
        lookalike_policy.write_text("not an excluded archive\n")
        lookalike_verified = subprocess.run(
            ["bash", str(ROOT / "bin" / "verify-enforcement.sh"),
             "--target", str(migrated), "--mode", "craft-agent"],
            text=True, capture_output=True, timeout=60,
        )
        assert lookalike_verified.returncode != 0 and "must be empty" in (
            lookalike_verified.stdout + lookalike_verified.stderr
        ), (
            lookalike_verified.stdout + lookalike_verified.stderr
        )
        shutil.rmtree(migrated / "preserved-sessions-old")

        malformed_archive = migrated / "preserved-sessions/not-a-date/session-a/data/CLAUDE.md"
        malformed_archive.parent.mkdir(parents=True)
        malformed_archive.write_text("not an archived session path\n")
        malformed_verified = subprocess.run(
            ["bash", str(ROOT / "bin" / "verify-enforcement.sh"),
             "--target", str(migrated), "--mode", "craft-agent"],
            text=True, capture_output=True, timeout=60,
        )
        assert malformed_verified.returncode != 0 and "not-a-date/session-a/data/CLAUDE.md" in (
            malformed_verified.stdout + malformed_verified.stderr
        ), (
            malformed_verified.stdout + malformed_verified.stderr
        )
        malformed_data = migrated / "preserved-sessions/not-a-date/session-b/data"
        malformed_data.mkdir(parents=True)
        malformed_alias = migrated / "malformed-date-alias"
        malformed_alias.symlink_to(malformed_data, target_is_directory=True)
        malformed_alias_verified = subprocess.run(
            ["bash", str(ROOT / "bin" / "verify-enforcement.sh"),
             "--target", str(migrated), "--mode", "craft-agent"],
            text=True, capture_output=True, timeout=60,
        )
        malformed_alias_output = malformed_alias_verified.stdout + malformed_alias_verified.stderr
        assert malformed_alias_verified.returncode != 0 and "not-a-date/session-a/data/CLAUDE.md" in (
            malformed_alias_output
        ) and "descendant directory symlink" not in malformed_alias_output, malformed_alias_output
        malformed_alias.unlink()
        shutil.rmtree(migrated / "preserved-sessions/not-a-date")

        active_policy = migrated / "projects/active/CLAUDE.md"
        active_policy.parent.mkdir(parents=True)
        active_policy.write_text("active project instructions\n")
        active_verified = subprocess.run(
            ["bash", str(ROOT / "bin" / "verify-enforcement.sh"),
             "--target", str(migrated), "--mode", "craft-agent"],
            text=True, capture_output=True, timeout=60,
        )
        assert active_verified.returncode != 0 and "projects/active/CLAUDE.md" in (
            active_verified.stdout + active_verified.stderr
        ), (
            active_verified.stdout + active_verified.stderr
        )
        shutil.rmtree(migrated / "projects")

        # A session worktree is an independent project root. Preserve its
        # tracked, unchanged root instructions without treating them as a
        # second workspace policy mount.
        project_root = migrated / "sessions/session-a/work/enterprise"
        project_root.mkdir(parents=True)
        project_instruction = project_root / "CLAUDE.md"
        project_instruction.write_text("# Enterprise project context\n")
        subprocess.run(["git", "init", "-q", str(project_root)], check=True, timeout=20)
        subprocess.run(
            ["git", "-C", str(project_root), "add", "CLAUDE.md"],
            check=True, timeout=20,
        )
        subprocess.run(
            ["git", "-C", str(project_root), "-c", "user.name=Verifier test",
             "-c", "user.email=verifier@example.invalid", "-c", "commit.gpgsign=false",
             "commit", "-q", "-m",
             "Track project instructions"],
            check=True, timeout=20,
        )
        tracked_project_verified = subprocess.run(
            ["bash", str(ROOT / "bin" / "verify-enforcement.sh"),
             "--target", str(migrated), "--mode", "craft-agent"],
            text=True, capture_output=True, timeout=60,
        )
        assert tracked_project_verified.returncode == 0, (
            tracked_project_verified.stdout + tracked_project_verified.stderr
        )
        relative_target_verified = subprocess.run(
            ["bash", str(ROOT / "bin" / "verify-enforcement.sh"),
             "--target", ".", "--mode", "craft-agent"],
            cwd=migrated, text=True, capture_output=True, timeout=60,
        )
        assert relative_target_verified.returncode == 0, (
            relative_target_verified.stdout + relative_target_verified.stderr
        )

        # The exception is narrow: a child instruction or untracked file in a
        # session checkout remains an active nested policy surface.
        child_instruction = project_root / "docs/CLAUDE.md"
        child_instruction.parent.mkdir()
        child_instruction.write_text("child instructions are not root project policy\n")
        untracked_project_verified = subprocess.run(
            ["bash", str(ROOT / "bin" / "verify-enforcement.sh"),
             "--target", str(migrated), "--mode", "craft-agent"],
            text=True, capture_output=True, timeout=60,
        )
        assert untracked_project_verified.returncode != 0 and "docs/CLAUDE.md" in (
            untracked_project_verified.stdout + untracked_project_verified.stderr
        ), (
            untracked_project_verified.stdout + untracked_project_verified.stderr
        )
        child_instruction.unlink()
        shutil.rmtree(project_root / "docs")
        project_instruction.write_text("# Locally modified project instructions\n")
        modified_project_verified = subprocess.run(
            ["bash", str(ROOT / "bin" / "verify-enforcement.sh"),
             "--target", str(migrated), "--mode", "craft-agent"],
            text=True, capture_output=True, timeout=60,
        )
        assert modified_project_verified.returncode != 0 and "enterprise/CLAUDE.md" in (
            modified_project_verified.stdout + modified_project_verified.stderr
        ), (
            modified_project_verified.stdout + modified_project_verified.stderr
        )
        shutil.rmtree(migrated / "sessions")

        legacy_settings = migrated / ".claude/settings.json"
        legacy_settings.write_text('{"operator": "preserve"}\n')
        scoped_settings = migrated / ".claude/craft-settings.json"
        foreign = {"matcher": "operator", "timeout": 77, "hooks": [
            {"type": "command", "command": "/operator/ca-enforcement-gate.sh", "operator": True},
            {"type": "command", "command": "echo ca-enforcement-gate; true"},
            {"type": "command", "command": "unterminated'"},
        ]}
        scoped_settings.write_text(json.dumps({"hooks": {"UserPromptSubmit": [foreign]}}))
        # Presence chooses a fixed filename; no unverified receipt field can
        # choose a path or authorize policy. The router verifies authority.
        (migrated / ".claude/craft-hook-registration.json").write_text('{"policy": "/outside"}')
        for _ in range(2):
            deploy(migrated)
        assert legacy_settings.read_text() == '{"operator": "preserve"}\n'
        scoped = subprocess.run(
            ["bash", str(ROOT / "bin/verify-enforcement.sh"), "--target", str(migrated),
             "--mode", "craft-agent", "--settings-file", str(scoped_settings)],
            text=True, capture_output=True, timeout=60,
        )
        assert scoped.returncode == 0, scoped.stdout + scoped.stderr
        scoped_entries = json.loads(scoped_settings.read_text())["hooks"]["UserPromptSubmit"]
        assert len(scoped_entries) == 2 and scoped_entries[0] == foreign, scoped_entries
        missing_option = subprocess.run(
            ["bash", str(ROOT / "bin/verify-enforcement.sh"), "--settings-file"],
            text=True, capture_output=True, timeout=10,
        )
        assert missing_option.returncode == 2 and "requires a path" in missing_option.stderr

        operator_link = base / "operator-link"
        operator_link.mkdir()
        (operator_link / "CLAUDE.md").symlink_to("CUSTOM.md")
        deploy(operator_link)
        assert (operator_link / "CLAUDE.md").readlink() == Path("CUSTOM.md")

        operator_file = base / "operator-file"
        operator_file.mkdir()
        (operator_file / "CLAUDE.md").write_text("operator policy\n")
        deploy(operator_file)
        assert (operator_file / "CLAUDE.md").read_text() == "operator policy\n"

    print("progressive_mount_test: PASS")


if __name__ == "__main__":
    main()
