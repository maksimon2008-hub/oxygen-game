"""Headless smoke checks for the editor-authored continuation sectors."""
from __future__ import annotations

import importlib.util
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
ROOT = Path(__file__).resolve().parents[1]


def smoke(relative_path: str, module_name: str) -> None:
    path = ROOT / relative_path
    sys.path.insert(0, str(path.parent))
    for imported in ("continuation", "awakening", "autumn_hills"):
        sys.modules.pop(imported, None)
    spec = importlib.util.spec_from_file_location(module_name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    game = None
    try:
        with tempfile.TemporaryDirectory(prefix="oxygen-continuation-") as temp_dir:
            game = module.Game()
            game.save_path = Path(temp_dir) / "savegame.json"
            game.save_data = game.load_save_data()
            game.save_data["navigation_module"] = False
            game.load_level(1)
            assert game.mode == "playing"
            assert game.level.name == "LAST SIGNAL"
            assert game.player.character_id == "runner"
            assert game.level.checkpoints, "Place an archive terminal with a Checkpoint marker."
            assert not game.navigation_unlocked
            assert not game.level.coins and not game.level.drones

            terminal = game.level.checkpoints[0]
            game.player.x = terminal.x - game.player.w / 2
            game.player.y = terminal.y - game.player.h
            game.handle_continuation_interaction()
            assert not game.navigation_unlocked, "Terminal must require a nearby dash first."
            game.continuation_dash_used = True
            game.continuation_last_dash_x = terminal.x
            game.handle_continuation_interaction()
            assert not game.navigation_unlocked, "The archive transfer should take time."
            game.update(module.ContinuationScene.TERMINAL_LENGTH + 0.05)
            assert game.navigation_unlocked and game.save_data["navigation_module"]

            game.handle_event(module.pygame.event.Event(
                module.pygame.KEYDOWN, key=module.pygame.K_TAB, mod=0, unicode="\t"))
            assert game.map_open, "TAB should open the acquired map."
            game.draw_sector_map()
            game.handle_event(module.pygame.event.Event(
                module.pygame.KEYDOWN, key=module.pygame.K_ESCAPE, mod=0, unicode=""))
            assert not game.map_open

            game.continuation_gate_elapsed = 0.0
            game.update(module.ContinuationScene.GATE_LENGTH + 0.1)
            assert game.level_index == 2 and game.mode == "playing"
            assert game.level.name == "THE SURFACE"
            assert game.navigation_unlocked
            game.draw_world()
            game.draw_continuation_hud()

            game.restart_level()
            assert game.level_index == 2 and game.navigation_unlocked
            assert game.continuation_gate_elapsed < 0
    finally:
        if game is not None:
            module.pygame.quit()
        else:
            import pygame
            pygame.quit()


if __name__ == "__main__":
    smoke("neon_ruins_platformer/main.py", "oxygen_desktop_continuation_smoke")
    smoke("oxygen_web/main.py", "oxygen_web_continuation_smoke")
    print("OXYGEN continuation headless smoke test: OK")
