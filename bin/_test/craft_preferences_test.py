#!/usr/bin/env python3
"""Verify the Craft preference installer is safe, preserving, and repeatable."""
import json
import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "bin/install-craft-preferences.py"
MARKER = "[Siege Configs: mission continuity]"
spec = importlib.util.spec_from_file_location("craft_preferences_installer", SCRIPT)
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


def run(config_dir: Path, *args: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, HOME=str(config_dir.parent / "isolated-home"),
               CRAFT_CONFIG_DIR=str(config_dir))
    return subprocess.run([sys.executable, str(SCRIPT), *args], env=env,
                          text=True, capture_output=True, timeout=10)


def main() -> None:
    managed_note = installer.expected_note()
    assert "does not create a background wake after a turn ends" in managed_note
    watchdog = json.loads((ROOT / "craft-agent/standing-order-watchdog.json").read_text())
    mechanism = watchdog["runtime_split"]["craft_agent"]["mechanism"]
    assert "does not schedule another turn" in mechanism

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

        # A save that arrives after the installer moves the old file aside
        # wins without destroying either the competing save or recovery.
        preferences.write_text(json.dumps({"notes": "operator notes"}) + "\n")
        installer.CONFIG_DIR = config
        installer.PREFERENCES = preferences
        value, original = installer.read_preferences()
        value["notes"] = installer.merged_notes(value["notes"], installer.expected_note())
        real_link = os.link
        competing = json.dumps({"notes": "concurrent operator save"}) + "\n"

        def concurrent_link(source, destination, *args, **kwargs):
            if Path(destination) == preferences and Path(source).name.startswith(".preferences-"):
                preferences.write_text(competing)
            return real_link(source, destination, *args, **kwargs)

        os.link = concurrent_link
        try:
            try:
                installer.write_atomic(value, original)
            except RuntimeError as exc:
                assert "saved during install" in str(exc), exc
            else:
                raise AssertionError("concurrent preference save was overwritten")
        finally:
            os.link = real_link
        assert preferences.read_text() == competing
        recoveries = list(config.glob(".preferences-recovery-*.json"))
        assert len(recoveries) == 1
        assert json.loads(recoveries[0].read_text()) == {"notes": "operator notes"}

        recovered = run(config, "--apply")
        assert recovered.returncode == 2 and "preserved both current preferences" in recovered.stderr
        preferences.unlink()
        recovered = run(config, "--apply")
        assert recovered.returncode == 0, recovered.stdout + recovered.stderr
        assert not list(config.glob(".preferences-recovery-*.json"))

        installed = json.loads(preferences.read_text())
        installed["notes"] = "  " + MARKER + " outdated\nPersonal note  \n"
        preferences.write_text(json.dumps(installed) + "\n")
        assert run(config, "--apply").returncode == 0
        notes = json.loads(preferences.read_text())["notes"]
        assert notes.count(MARKER) == 1 and notes.startswith(MARKER)
        assert notes.endswith("Personal note  \n")
    print("craft_preferences_test: PASS")


if __name__ == "__main__":
    main()
