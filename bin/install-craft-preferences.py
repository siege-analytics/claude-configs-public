#!/usr/bin/env python3
"""Install the compact, cross-backend Craft mission-continuity instruction."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import tempfile
import time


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
    lines = notes.splitlines()
    hits = [i for i, line in enumerate(lines) if line.startswith(MARKER)]
    if len(hits) > 1:
        raise ValueError("multiple managed continuity markers found; refusing ambiguous edit")
    if hits:
        lines[hits[0]] = managed
    else:
        lines.extend(("", managed) if any(line.strip() for line in lines) else (managed,))
    return "\n".join(lines).strip()


def write_atomic(value: dict, original: bytes | None) -> None:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    if PREFERENCES.exists() != (original is not None):
        raise RuntimeError("Craft preferences changed during install; rerun to merge the latest file")
    if original is not None and PREFERENCES.read_bytes() != original:
        raise RuntimeError("Craft preferences changed during install; rerun to merge the latest file")
    mode = PREFERENCES.stat().st_mode & 0o777 if PREFERENCES.exists() else 0o600
    value["updatedAt"] = int(time.time() * 1000)
    fd, temporary = tempfile.mkstemp(prefix=".preferences-", dir=CONFIG_DIR)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, mode)
        if PREFERENCES.exists() != (original is not None):
            raise RuntimeError("Craft preferences changed during install; rerun to merge the latest file")
        if original is not None and PREFERENCES.read_bytes() != original:
            raise RuntimeError("Craft preferences changed during install; rerun to merge the latest file")
        os.replace(temporary, PREFERENCES)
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
