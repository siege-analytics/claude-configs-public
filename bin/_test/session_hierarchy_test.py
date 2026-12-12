#!/usr/bin/env python3
"""Keep commissioned workspace roles and worker ownership consistent."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]


class SessionHierarchyTest(unittest.TestCase):
    def test_coordination_and_recovery_agree_on_threading(self):
        coordination = (ROOT / "skills/_session-coordination-rules.md").read_text().lower()
        recovery = (ROOT / "skills/stalled-session-recovery/SKILL.md").read_text().lower()
        kernel = (ROOT / "skills/KERNEL.md").read_text().lower()

        for role in ("workspace config", "deep think", "traffic cop", "stewards", "domain hub leads"):
            with self.subTest(role=role):
                self.assertIn(role, coordination)
                self.assertIn("workspace root", coordination)

        self.assertIn("child of the hub accountable for that worker's current deliverable", coordination)
        self.assertIn("commissioned workspace roles\nare root peers", recovery)
        self.assertIn("workers belong under their accountable hub", recovery)
        self.assertIn("do not flatten ownership links just to reduce nesting", recovery)
        self.assertIn("peer roles at the workspace root", kernel)

        contradictions = (
            "do not impose a workspace-wide hierarchy",
            "it does not require a hub hierarchy",
            "no fixed hierarchy",
            "do not recreate the hub/steward tree",
        )
        for phrase in contradictions:
            with self.subTest(contradiction=phrase):
                self.assertNotIn(phrase, coordination + recovery + kernel)

    def test_automatic_rotation_is_bounded_without_pausing_the_mission(self):
        coordination = (ROOT / "skills/_session-coordination-rules.md").read_text().lower()
        recovery = (ROOT / "skills/stalled-session-recovery/SKILL.md").read_text().lower()

        for text in (coordination, recovery):
            with self.subTest(policy="shared bounded renewal contract"):
                self.assertIn("successor budget", text)
                self.assertIn("expiry", text)
                self.assertIn("deduplicat", text)
                self.assertIn("budget exhaustion", text)

        self.assertIn("keeps advancing", coordination)
        self.assertIn("keep the current owner working", recovery)
        self.assertIn("count every successor for that outcome across d, cold-resume", recovery)
        self.assertIn("same per-outcome budget", recovery)
        self.assertIn("one recorded emergency successor", recovery)


if __name__ == "__main__":
    unittest.main()
