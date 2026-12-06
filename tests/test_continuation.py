from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class ContinuationSourceTests(unittest.TestCase):
    def test_shared_atmosphere_scene_matches_both_builds(self):
        desktop = (ROOT / "neon_ruins_platformer/continuation.py").read_bytes()
        web = (ROOT / "oxygen_web/continuation.py").read_bytes()
        self.assertEqual(desktop, web)

    def test_campaign_names_and_marker_events_are_wired_in_both_builds(self):
        for path in ("neon_ruins_platformer/main.py", "oxygen_web/main.py"):
            source = (ROOT / path).read_text(encoding="utf-8")
            self.assertIn('"name": "LAST SIGNAL"', source)
            self.assertIn('"name": "THE SURFACE"', source)
            self.assertIn("handle_continuation_interaction", source)
            self.assertIn("ContinuationScene.GATE_LENGTH", source)
            self.assertIn('"navigation_module"', source)

    def test_browser_mobile_map_and_controller_lb_are_connected(self):
        page = (ROOT / "index.html").read_text(encoding="utf-8")
        source = (ROOT / "oxygen_web/main.py").read_text(encoding="utf-8")
        self.assertIn('id="mobile-map"', page)
        self.assertIn("window.oxygen_touch_map = true", page)
        self.assertIn("buttons[4]", page)
        self.assertIn("oxygen_pad_map", page)
        self.assertIn("mobile-map", source)
        self.assertIn("pygame.K_TAB", source)

    def test_browser_archive_includes_continuation_module(self):
        workflow = (ROOT / ".github/workflows/build-web.yml").read_text(encoding="utf-8")
        self.assertIn("oxygen_web/continuation.py", workflow)
        self.assertIn("assets/continuation.py", workflow)


if __name__ == "__main__":
    unittest.main()
