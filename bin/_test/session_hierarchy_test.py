#!/usr/bin/env python3
"""Keep optional coordination roles and outcome ownership consistent."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]


class SessionHierarchyTest(unittest.TestCase):
    def test_coordination_and_recovery_agree_on_threading(self):
        coordination = (ROOT / "skills/_session-coordination-rules.md").read_text().lower()
        recovery = (ROOT / "skills/stalled-session-recovery/SKILL.md").read_text().lower()
        kernel = (ROOT / "skills/KERNEL.md").read_text().lower()

        self.assertIn("a coordinator, hub,", coordination)
        self.assertIn("role is optional", coordination)
        self.assertIn("parentage records ownership and return routing", coordination)
        self.assertIn("wc, dt, tc, steward, and hub/domain-lead peer sessions at workspace", coordination)
        self.assertIn("hub leads coordinate their workers as peers", coordination)
        self.assertIn("do not nest them beneath tc,", coordination)
        self.assertIn("wc must not parent peers", coordination)
        self.assertNotIn("compare transcript size/density against comparable healthy sessions", recovery)
        self.assertIn("implementation workers\nbelong under the owner of their current deliverable", recovery)
        self.assertIn("steward, and hub/domain-lead peer sessions at workspace root", recovery)
        self.assertIn("hub leads must not be nested under another peer or hub", recovery)
        self.assertIn("do not flatten useful\n   ownership links", recovery)
        self.assertIn("keep peer roles at workspace root", kernel)
        self.assertIn("wc must not parent peers", kernel)

        contradictions = (
            "every workspace must have a workspace config",
            "every workspace must have a deep think",
            "every workspace must have a traffic cop",
            "always spawn a hub or steward",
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
