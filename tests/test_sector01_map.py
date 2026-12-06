"""Structural regression checks for the OXYGEN AWAKENING opening sector."""
from __future__ import annotations

import ast
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCES = (ROOT / "neon_ruins_platformer" / "main.py", ROOT / "oxygen_web" / "main.py")


def read_first_level(path: Path) -> tuple[str, dict]:
    source = path.read_text(encoding="utf-8")
    tree = ast.parse(source, filename=str(path))
    assignment = next(node for node in tree.body
        if isinstance(node, ast.Assign) and any(
            isinstance(target, ast.Name) and target.id == "LEVELS" for target in node.targets))
    return source, ast.literal_eval(assignment.value)[0]


class AwakeningSectorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.desktop_source, cls.level = read_first_level(SOURCES[0])
        cls.web_source, cls.web_level = read_first_level(SOURCES[1])

    def test_desktop_and_web_opening_maps_are_identical(self):
        self.assertEqual(self.level, self.web_level)

    def test_level_one_is_a_walkable_lab_without_platformer_combat(self):
        self.assertEqual(self.level["name"], "AWAKENING")
        self.assertEqual(self.level["subtitle"], "SUBJECT 001 // VANTA")
        self.assertEqual(self.level["width"], 3600)
        self.assertEqual(self.level["spawn"], (620, 505))
        self.assertTrue(self.level["walk_only"])
        self.assertEqual(self.level["platforms"], [[0, 548, 3600, 72]])
        for key in ("coins", "drones", "seekers", "spiders", "turrets", "saws",
                    "spikes", "checkpoints", "secrets", "moving_platforms", "lasers"):
            self.assertEqual(self.level[key], [], f"AWAKENING should not contain {key}")
        self.assertEqual(len(self.level["rooms"]), 1)

    def test_scene_and_vanta_are_wired_into_both_game_builds(self):
        for source in (self.desktop_source, self.web_source):
            self.assertIn("from awakening import AwakeningScene", source)
            self.assertIn("self.awakening_scene.draw(", source)
            self.assertIn("self.awakening_scene.draw_hud(", source)
            self.assertIn('"runner" if index in (0, 1, 2) else self.character_id', source)
            self.assertIn('self.awakening_scene.powered', source)

    def test_required_scene_details_are_present(self):
        scene_source = (ROOT / "neon_ruins_platformer" / "awakening.py").read_text(encoding="utf-8")
        self.assertIn("SUBJECT 001 — VANTA", scene_source)
        self.assertIn("AWAKENING COMPLETE", scene_source)
        self.assertIn("def _draw_lighting", scene_source)
        self.assertIn("def _draw_capsule_glass", scene_source)
        self.assertIn("def _draw_glass_shards", scene_source)
        self.assertIn("self._dark_overlay", scene_source)
        self.assertIn("self.background = pygame.Surface", scene_source)

    def test_mobile_interaction_button_is_connected(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        web_source = self.web_source
        self.assertIn("oxygen_touch_interact = false", html)
        self.assertIn('getAttribute("data-action") === "interact"', html)
        self.assertIn('action.setAttribute("data-action", "interact")', web_source)
        self.assertIn("mobile_interact = bool(browser_window.oxygen_touch_interact)", web_source)
        self.assertIn('"SKIP"', web_source)
        self.assertIn('"USE"', web_source)

    def test_ru_awaking_prompts_are_translated(self):
        translations = json.loads((ROOT / "oxygen_web" / "locales" / "ru.json").read_text(encoding="utf-8"))
        for phrase in ("AWAKENING", "FIND THE EMERGENCY GENERATOR",
                       "E  //  ACTIVATE GENERATOR", "PRESS ANY BUTTON TO SKIP", "SKIP", "USE"):
            self.assertIn(phrase, translations)

    def test_browser_package_includes_the_shared_scene_module(self):
        workflow = (ROOT / ".github" / "workflows" / "build-web.yml").read_text(encoding="utf-8")
        self.assertIn("oxygen_web/awakening.py", workflow)
        self.assertIn("assets/awakening.py", workflow)


if __name__ == "__main__":
    unittest.main()
