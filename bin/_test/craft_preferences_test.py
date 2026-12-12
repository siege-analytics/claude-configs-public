#!/usr/bin/env python3
"""Verify the Craft preference installer is safe, preserving, and repeatable."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "bin/install-craft-preferences.py"
MARKER = "[Siege Configs: mission continuity]"


def run(config_dir: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, CRAFT_CONFIG_DIR=str(config_dir))
    return subprocess.run([sys.executable, str(SCRIPT), *args], env=env,
                          text=True, capture_output=True, timeout=10)


def main() -> None:
    with tempfile.TemporaryDirectory() as raw:
        config = Path(raw) / "config"
        config.mkdir()
        preferences = config / "preferences.json"
        preferences.write_text(json.dumps({"name": "Dheeraj", "notes": "Existing note", "theme": "dark"}) + "\n")
        preferences.chmod(0o640)

        first = run(config, "--apply")
        assert first.returncode == 0, first.stdout + first.stderr
        value = json.loads(preferences.read_text())
        assert value["name"] == "Dheeraj" and value["theme"] == "dark"
        assert value["notes"].startswith("Existing note\n\n"), value["notes"]
        assert value["notes"].count(MARKER) == 1
        assert preferences.stat().st_mode & 0o777 == 0o640

        before_repeat = preferences.read_bytes()
        second = run(config, "--apply")
        assert second.returncode == 0, second.stdout + second.stderr
        assert preferences.read_bytes() == before_repeat, "idempotent apply rewrote the preference file"
        assert run(config, "--check").returncode == 0

        value["notes"] = value["notes"].replace(MARKER, MARKER + " outdated")
        preferences.write_text(json.dumps(value) + "\n")
        assert run(config, "--check").returncode == 1
        assert run(config, "--apply").returncode == 0
        updated = json.loads(preferences.read_text())
        assert updated["notes"].startswith("Existing note\n")
        assert updated["notes"].count(MARKER) == 1

        updated["notes"] += "\n" + updated["notes"].split(MARKER, 1)[1].join((MARKER, MARKER))
        preferences.write_text(json.dumps(updated) + "\n")
        ambiguous = run(config, "--apply")
        assert ambiguous.returncode == 2 and "multiple managed" in ambiguous.stderr

        preferences.write_text("[]\n")
        malformed = run(config, "--apply")
        assert malformed.returncode == 2 and "root must be a JSON object" in malformed.stderr

        preferences.unlink()
        missing = run(config, "--check")
        assert missing.returncode == 1
        assert not preferences.exists(), "--check mutated missing preferences"
    print("craft_preferences_test: PASS")


if __name__ == "__main__":
    main()
