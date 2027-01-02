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
        assert (migrated / "hooks/guard.py").is_file() and (migrated / "hooks/permitted-refusals.json").is_file()
        assert (migrated / "bin" / "resolve-load-set.py").is_file()
        assert (migrated / "catalog" / "resolver-manifest.json").is_file()
        assert operator_hook.read_text() == "#!/bin/sh\n# operator-owned hook\n"
        manifest = migrated / "hooks" / "enforcement-manifest.json"
        assert manifest.read_bytes() == (migrated / "enforcement-manifest.json").read_bytes()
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
             "--prompt", "[skill:merge] [skill:code-review]", "--repo", "other/repo",
             "--inventory", str(fixture_inventory_path)],
            text=True, capture_output=True, check=True, timeout=60,
        )
        boundary_result = json.loads(boundary.stdout)
        actual_characters = sum(
            len((oversized / "skills" / slug / "SKILL.md").read_text())
            for slug in ("merge", "code-review")
        )
        assert actual_characters > 80000
        assert boundary_result["state"] == "over-budget" and boundary_result["selected"] == []
        assert boundary_result["selected_content"]["characters"] == actual_characters
        # A later deployment deletes an unchanged file that it wrote and that no longer ships.
        stamp = migrated / "deploy-stamp.json"
        revision = subprocess.check_output(["git", "-C", str(ROOT), "rev-list", "-1", "HEAD", "--", "hooks/git/test-guard.sh"], text=True, timeout=20).strip()
        if revision:
            previous = revision + "^"
            stamp.write_text(json.dumps({"commit": previous}))
            old = subprocess.check_output(["git", "-C", str(ROOT), "show", previous + ":hooks/git/test-guard.sh"], timeout=20)
            (migrated / "hooks/git/test-guard.sh").write_bytes(old)
            (migrated / "hooks/git/self-review.sh").write_text("# changed by the operator\n")
            deploy(migrated)
            assert not (migrated / "hooks/git/test-guard.sh").exists()
            assert (migrated / "hooks/git/self-review.sh").exists() and operator_hook.is_file()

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
