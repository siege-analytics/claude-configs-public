#!/usr/bin/env python3
"""Exercise real shell orchestration with disposable, logged local dependencies."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def fixture(base: Path) -> tuple[Path, Path, dict]:
    repo = base / "source"
    scripts = repo / "bin"
    scripts.mkdir(parents=True)
    home = base / "operator's home"
    workspace = home / ".craft-agent/workspaces/test"
    workspace.mkdir(parents=True)
    preferences_path = home / ".craft-agent/preferences.json"
    preference_baseline = json.dumps({"name": "Operator", "notes": "Preserve this note", "theme": "dark"}) + "\n"
    preferences_path.write_text(preference_baseline)
    log = base / "commands.jsonl"
    env = dict(os.environ, HOME=str(home), CRAFT_CONFIG_DIR=str(home / ".craft-agent"),
               WIRING_LOG=str(log), PREFERENCE_BASELINE=preference_baseline)
    for name in ("install.sh", "sync-workspace-hooks.sh"):
        shutil.copy2(ROOT / "bin" / name, scripts / name)
    shutil.copy2(ROOT / "bin" / "install-craft-preferences.py", scripts / "install-craft-preferences-real.py")
    (scripts / "install-craft-preferences.py").write_text(
        'import json, os, sys\nfrom pathlib import Path\n'
        'with open(os.environ["WIRING_LOG"], "a") as output: '
        'output.write(json.dumps([Path(sys.argv[0]).name, *sys.argv[1:]])+"\\n")\n'
        'os.execv(sys.executable, [sys.executable, str(Path(__file__).with_name("install-craft-preferences-real.py")), *sys.argv[1:]])\n'
    )
    (repo / "craft-agent").mkdir()
    shutil.copy2(ROOT / "craft-agent" / "mission-continuity-preference.txt",
                 repo / "craft-agent" / "mission-continuity-preference.txt")
    driver = '''import json, os, sys
from pathlib import Path
name=Path(sys.argv[0]).name
with open(os.environ["WIRING_LOG"], "a") as output:
    output.write(json.dumps([name, *sys.argv[1:]])+"\\n")
if name=="build.py" and "--craft-workspace" in sys.argv:
    ws=Path(sys.argv[sys.argv.index("--craft-workspace")+1])
    for relative in ("skills/think/SKILL.md", "RULES_BUNDLE.md", "KERNEL.md", "RESOLVER.md", "hooks/example.sh", "bin/resolve-load-set.py", "catalog/resolver-manifest.json", "bin/review-risk.py", "catalog/review-risk-policy.json", ".githooks/pre-push"):
        path=ws/relative; path.parent.mkdir(parents=True,exist_ok=True); path.write_text("fixture\\n")
    (ws/"CLAUDE.md").symlink_to("KERNEL.md")
    (ws/"enforcement-manifest.json").write_text('{"gates": []}')
if name=="install-hooks.py":
    path=Path(sys.argv[sys.argv.index("--target-file")+1]) if "--target-file" in sys.argv else Path(os.environ["HOME"])/".claude/settings.local.json"
    path.parent.mkdir(parents=True,exist_ok=True);path.write_text("{}")
if name=="verify-enforcement.py" and os.environ.get("FAIL_VERIFY"):sys.exit(1)
'''
    for name in ("frontmatter_validation.py", "build.py", "wire-enforcement.py", "check-deploy-drift.py", "install-craft-hook-router.py", "install-hooks.py", "verify-enforcement.py", "install-codex.py"):
        (scripts / name).write_text(driver)
    for name in ("install-hooks", "verify-enforcement"):
        (scripts / (name + ".sh")).write_text(
            '#!/bin/bash\nexec "' + sys.executable + '" "$(dirname "$0")/' + name + '.py" "$@"\n'
        )
    return repo, workspace, env


def run(repo: Path, workspace: Path, env: dict, name: str, extra=None):
    args = ["--workspace", "test"] if name == "install.sh" else ["--yes", "--workspace", str(workspace)]
    args.extend(extra or [])
    return subprocess.run(["bash", str(repo / "bin" / name), *args], env=env,
                          text=True, capture_output=True, timeout=30)


def records(env: dict) -> list:
    path = Path(env["WIRING_LOG"])
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def main() -> None:
    for name in ("install.sh", "sync-workspace-hooks.sh"):
        with tempfile.TemporaryDirectory() as raw:
            repo, ws, env = fixture(Path(raw))
            result = run(repo, ws, env, name)
            assert result.returncode == 0, result.stdout + result.stderr
            rows = records(env)
            policy = str(ws / ".claude/craft-settings.json")
            for script, option in (("install-hooks.py", "--target-file"), ("wire-enforcement.py", "--settings-file"), ("verify-enforcement.py", "--settings-file")):
                row = next(row for row in rows if row[0] == script)
                assert row[row.index(option) + 1] == policy, row
            router = [row for row in rows if row[0] == "install-craft-hook-router.py"]
            preferences = [row for row in rows if row[0] == "install-craft-preferences.py"]
            assert preferences == [], preferences
            assert (Path(env["HOME"]) / ".craft-agent/preferences.json").read_text() == env["PREFERENCE_BASELINE"]
            assert router == [["install-craft-hook-router.py", "--workspace", str(ws), "--apply"],
                              ["install-craft-hook-router.py", "--workspace", str(ws), "--verify-registration"]]
            verify_index = next(i for i, row in enumerate(rows) if row[0] == "verify-enforcement.py")
            assert rows.index(router[0]) > verify_index
        with tempfile.TemporaryDirectory() as raw:
            repo, ws, env = fixture(Path(raw))
            (repo / "bin/install-craft-hook-router.py").unlink()
            result = run(repo, ws, env, name)
            assert result.returncode != 0 and "router installer missing" in result.stderr
            assert not any(row[0] == "build.py" for row in records(env)), records(env)
        with tempfile.TemporaryDirectory() as raw:
            repo, ws, env = fixture(Path(raw))
            env["FAIL_VERIFY"] = "1"
            result = run(repo, ws, env, name)
            assert result.returncode != 0, result.stdout + result.stderr
            assert not any(row[0] == "install-craft-hook-router.py" for row in records(env))
    for name in ("install.sh", "sync-workspace-hooks.sh"):
        with tempfile.TemporaryDirectory() as raw:
            repo, ws, env = fixture(Path(raw))
            result = run(repo, ws, env, name, ["--include-global-preferences"])
            assert result.returncode == 0, result.stdout + result.stderr
            preferences = [row for row in records(env) if row[0] == "install-craft-preferences.py"]
            assert preferences == [["install-craft-preferences.py", "--apply"],
                                   ["install-craft-preferences.py", "--check"]]
            installed = json.loads((Path(env["HOME"]) / ".craft-agent/preferences.json").read_text())
            assert "[Siege Configs: mission continuity]" in installed["notes"]
            assert installed["notes"].startswith("Preserve this note\n\n")
            assert installed["name"] == "Operator" and installed["theme"] == "dark"
    for opt_in in (False, True):
        with tempfile.TemporaryDirectory() as raw:
            repo, ws, env = fixture(Path(raw))
            extra = ["--no-craft-agent"] + (["--include-global-preferences"] if opt_in else [])
            result = run(repo, ws, env, "install.sh", extra)
            assert result.returncode == 0, result.stdout + result.stderr
            preferences = [row for row in records(env) if row[0] == "install-craft-preferences.py"]
            if opt_in:
                assert preferences == [["install-craft-preferences.py", "--apply"],
                                       ["install-craft-preferences.py", "--check"]]
            else:
                assert preferences == [], preferences
                assert (Path(env["HOME"]) / ".craft-agent/preferences.json").read_text() == env["PREFERENCE_BASELINE"]
            if opt_in:
                installed = json.loads((Path(env["HOME"]) / ".craft-agent/preferences.json").read_text())
                assert installed["notes"].startswith("Preserve this note\n\n")
                assert installed["name"] == "Operator" and installed["theme"] == "dark"
    with tempfile.TemporaryDirectory() as raw:
        repo, _, env = fixture(Path(raw))
        target = Path(env['HOME']) / '.codex'
        result = subprocess.run(['bash', str(repo/'bin/install.sh'), '--codex-home', str(target)],
                                env=env, capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stdout + result.stderr
        assert records(env) == [['frontmatter_validation.py', '--check-dependency'],
                                ['install-codex.py', '--codex-home', str(target)]], records(env)
        result = subprocess.run(['bash', str(repo/'bin/install.sh'), '--codex-home', str(target),
                                 '--include-global-preferences'], env=env, capture_output=True, text=True, timeout=30)
        assert result.returncode == 2, result.stdout + result.stderr
        assert '--codex-home is a separate installation target' in result.stderr
    with tempfile.TemporaryDirectory() as raw:
        repo, _, env = fixture(Path(raw))
        target = Path(env['HOME']) / '.claude'
        result = subprocess.run(['bash', str(repo/'bin/install.sh'), '--claude-home', str(target)],
                                env=env, capture_output=True, text=True, timeout=30)
        assert result.returncode == 0, result.stdout + result.stderr
        assert records(env) == [['frontmatter_validation.py', '--check-dependency'],
                                ['install-codex.py', '--claude-home', str(target)]], records(env)
        for extras in (['--workspace', 'test'], ['--no-craft-agent'], ['--include-global-preferences'],
                       ['--codex-home', str(Path(env['HOME']) / '.codex')]):
            result = subprocess.run(['bash', str(repo/'bin/install.sh'), '--claude-home', str(target), *extras],
                                    env=env, capture_output=True, text=True, timeout=30)
            assert result.returncode == 2, result.stdout + result.stderr
    print("craft_installer_wiring_test: PASS")


if __name__ == "__main__":
    main()
