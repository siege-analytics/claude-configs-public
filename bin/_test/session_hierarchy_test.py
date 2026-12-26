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
        self.assertIn("keep genuinely independent outcome hubs as peers at workspace root; spokes sit", coordination)
        self.assertIn("spokes sit\nunder their current outcome hub", coordination)
        self.assertIn("wc, dt, tc, and steward labels do not create", coordination)
        self.assertNotIn("compare transcript size/density against comparable healthy sessions", recovery)
        self.assertIn("put each spoke under the ad-hoc hub that owns its current deliverable", recovery)
        self.assertIn("genuinely independent outcome\nowners remain peers at workspace root", recovery)
        self.assertIn("wc, dt, tc, and steward labels confer no\nparent authority and do not require permanent shells", recovery)
        self.assertIn("do not flatten useful ownership links", recovery)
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

    def test_metadata_dispatch_bootstraps_the_acting_sessions_own_task(self):
        update_ticket = (ROOT / "skills/update-ticket/SKILL.md").read_text().lower()
        coordination = (ROOT / "skills/_session-coordination-rules.md").read_text().lower()

        self.assertIn("read [task evidence and lifecycle](../think/task-evidence.md)", update_ticket)
        self.assertIn("create its own signal", update_ticket)
        self.assertIn("verify the resolver selects that exact task", update_ticket)
        self.assertIn("the acting session reads [task evidence and lifecycle](think/task-evidence.md)", coordination)
        self.assertIn("a parent cannot create or lend a child session's gate", coordination)
        self.assertIn("do not create a task solely for an action that does not require one", coordination)

    def test_craft_retirement_uses_processing_and_exact_readback(self):
        controls = (ROOT / "skills/stalled-session-recovery/host-controls.md").read_text().lower()

        self.assertIn("craft 0.16.4 host", controls)
        self.assertIn("a resident agent object exists; it does not mean a turn is processing", controls)
        self.assertIn("list_background_tasks` reports tracked operations, not child sessions", controls)
        self.assertIn("one finite, paginated metadata-only `list_sessions` pass", controls)
        self.assertIn("match exact `parentsessionid` values", controls)
        self.assertIn("use its native `archive_session` action once", controls)
        self.assertIn("live `isprocessing` state", controls)
        self.assertIn("then set the existing `delete-me` label and verify both values", controls)

    def test_craft_hub_mode_and_continuation_preserve_live_ownership(self):
        coordination = (ROOT / "skills/_session-coordination-rules.md").read_text().lower()
        self.assertIn("`codingmode: false` for a hub or coordinator", coordination)
        self.assertIn("verify callable list, get-info,", coordination)
        self.assertIn("update\nthe canonical dispatch roster", coordination)
        self.assertIn("native continuation does not transfer child parentage", coordination)
        self.assertIn("an archived predecessor can still receive messages", coordination)
        self.assertIn("preserve that work and make the active predecessor visible", coordination)

    def test_coding_mode_returns_use_the_declared_receipt(self):
        coordination = (ROOT / "skills/_session-coordination-rules.md").read_text().lower()
        tandem = (ROOT / "skills/_tandem-agent-rules.md").read_text().lower()
        review = (ROOT / "skills/cross-review/SKILL.md").read_text().lower()
        self.assertIn("choose an explicit receipt\nreturn path at dispatch", coordination)
        self.assertIn("the hub reads that exact receipt", coordination)
        self.assertIn("do not spawn a messenger", coordination)
        self.assertIn("where exposed, or their explicitly authorized own-session receipt", tandem)
        self.assertIn("designate the reviewer's own permitted", review)
        self.assertIn("do not send a messenger", review)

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
