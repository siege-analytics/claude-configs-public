#!/usr/bin/env python3
"""Install the compact, cross-backend Craft mission-continuity instruction."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile
import time
import uuid


ROOT = Path(__file__).resolve().parents[1]
NOTE_FILE = ROOT / "craft-agent" / "mission-continuity-preference.txt"
CONFIG_DIR = Path(os.environ.get("CRAFT_CONFIG_DIR", Path.home() / ".craft-agent"))
PREFERENCES = CONFIG_DIR / "preferences.json"
MARKER = "[Siege Configs: mission continuity]"


def expected_note() -> str:
    note = NOTE_FILE.read_text(encoding="utf-8").strip()
    if not note.startswith(MARKER) or "\n" in note:
        raise ValueError("managed Craft preference must be one line beginning with its marker")
    return note


def read_preferences() -> tuple[dict, bytes | None]:
    if PREFERENCES.is_symlink():
        raise ValueError("Craft preferences must not be a symlink")
    if not PREFERENCES.exists():
        return {}, None
    raw = PREFERENCES.read_bytes()
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("Craft preferences root must be a JSON object")
    notes = value.get("notes", "")
    if not isinstance(notes, str):
        raise ValueError("Craft preferences notes must be a string")
    return value, raw


def merged_notes(notes: str, managed: str) -> str:
    lines = notes.split("\n")
    hits = [i for i, line in enumerate(lines) if line.lstrip().startswith(MARKER)]
    if len(hits) > 1:
        raise ValueError("multiple managed continuity markers found; refusing ambiguous edit")
    if hits:
        lines[hits[0]] = managed
    else:
        if notes == "":
            lines = [managed]
        else:
            lines.extend(("", managed))
    return "\n".join(lines)


def restore_recovery(recovery: Path) -> None:
    """Restore a displaced preferences file without overwriting a concurrent save."""
    try:
        os.link(recovery, PREFERENCES)
    except FileExistsError as exc:
        raise RuntimeError(
            f"preferences were recreated during recovery; preserved both files at "
            f"{PREFERENCES} and {recovery}"
        ) from exc
    recovery.unlink()


def recover_interrupted_install() -> None:
    recoveries = sorted(CONFIG_DIR.glob(".preferences-recovery-*.json"))
    if not recoveries:
        return
    if len(recoveries) > 1:
        paths = ", ".join(str(path) for path in recoveries)
        raise RuntimeError(f"multiple interrupted preference recoveries need inspection: {paths}")
    recovery = recoveries[0]
    if PREFERENCES.exists() or PREFERENCES.is_symlink():
        raise RuntimeError(
            f"interrupted install preserved both current preferences and recovery copy: "
            f"{PREFERENCES}, {recovery}"
        )
    restore_recovery(recovery)


def write_atomic(value: dict, original: bytes | None) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    recover_interrupted_install()
    if PREFERENCES.exists() != (original is not None):
        raise RuntimeError("Craft preferences changed during install; rerun to merge the latest file")
    if original is not None and PREFERENCES.read_bytes() != original:
        raise RuntimeError("Craft preferences changed during install; rerun to merge the latest file")
    mode = PREFERENCES.stat().st_mode & 0o777 if PREFERENCES.exists() else 0o600
    value["updatedAt"] = int(time.time() * 1000)
    fd, temporary = tempfile.mkstemp(prefix=".preferences-", dir=CONFIG_DIR)
    recovery = CONFIG_DIR / f".preferences-recovery-{uuid.uuid4().hex}.json"
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        if original is not None:
            # Rename the exact current file aside. If a concurrent writer saved
            # first, its bytes are observed below and restored without clobbering.
            try:
                os.rename(PREFERENCES, recovery)
            except FileNotFoundError as exc:
                raise RuntimeError("Craft preferences changed during install; rerun to merge the latest file") from exc
            displaced = recovery.read_bytes()
            if displaced != original:
                restore_recovery(recovery)
                raise RuntimeError("Craft preferences changed during install; rerun to merge the latest file")

        # Hard-link creation is atomic and refuses to replace a file the app
        # saved while the original was displaced. The recovery copy remains if
        # another writer wins this race, so neither version is lost.
        try:
            os.link(temporary, PREFERENCES)
        except FileExistsError as exc:
            raise RuntimeError(
                f"Craft preferences were saved during install; preserved original at {recovery}; rerun to merge"
            ) from exc
        if recovery.exists():
            recovery.unlink()
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--apply", action="store_true", help="merge the managed note, preserving other preferences")
    mode.add_argument("--check", action="store_true", help="verify the managed note is installed")
    args = parser.parse_args()
    try:
        if args.apply:
            CONFIG_DIR.mkdir(parents=True, exist_ok=True)
            recover_interrupted_install()
        elif any(CONFIG_DIR.glob(".preferences-recovery-*.json")):
            raise RuntimeError("an interrupted preference install needs recovery before checking")
        managed = expected_note()
        value, original = read_preferences()
        notes = value.get("notes", "")
        desired = merged_notes(notes, managed)
        if desired == notes:
            print(f"Craft mission-continuity preference current: {PREFERENCES}")
            return 0
        if args.check:
            print("Craft mission-continuity preference missing or outdated", file=__import__("sys").stderr)
            return 1
        value["notes"] = desired
        write_atomic(value, original)
        print(f"Craft mission-continuity preference installed: {PREFERENCES}")
        return 0
    except (OSError, ValueError, json.JSONDecodeError, RuntimeError) as exc:
        print(f"Craft preference install failed: {exc}", file=__import__("sys").stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
