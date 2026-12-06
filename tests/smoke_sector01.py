"""Headless runtime smoke test for the OXYGEN AWAKENING opening scene."""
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


def load_module(path: Path, module_name: str):
    sys.path.insert(0, str(path.parent))
    sys.modules.pop("autumn_hills", None)
    sys.modules.pop("awakening", None)
    sys.modules.pop("continuation", None)
    spec = importlib.util.spec_from_file_location(module_name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot load OXYGEN module: {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[module_name] = module
    spec.loader.exec_module(module)
    return module


def smoke_build(relative_path: str, module_name: str) -> None:
    module = load_module(ROOT / relative_path, module_name)
    game = None
    with tempfile.TemporaryDirectory(prefix="oxygen-awakening-") as temp_dir:
        try:
            game = module.Game()
            game.save_path = Path(temp_dir) / "savegame.json"
            game.save_data = game.load_save_data()
            game.load_level(0)
            assert game.mode == "playing"
            assert game.level.name == "AWAKENING"
            assert game.player.character_id == "runner", "VANTA must lead the opening sector."
            assert game.awakening_scene.in_cinematic
            assert len(game.level.coins) == 0
            assert len(game.level.drones) == 0
            assert len(game.level.spikes) == 0
            if relative_path == "oxygen_web/main.py":
                assert len(game.level.cassettes) == 0

            # Advance the camera and cutscene, then test natural completion and skip.
            for _ in range(32):
                game.update(1 / 30)
            assert game.camera_x > 0
            game.draw_world()
            game.draw_hud()
            if relative_path == "oxygen_web/main.py":
                game.handle_awakening_action()
            else:
                for _ in range(round(module.AwakeningScene.INTRO_LENGTH * 30) + 1):
                    game.update_awakening_scene(1 / 30)
            assert not game.awakening_scene.in_cinematic
            assert game.player.on_ground
            assert game.save_data["awakening_seen"]

            # Camera follow must carry VANTA into the generator area without
            # resetting to the cinematic pan position after each frame.
            game.player.x = module.AwakeningScene.GENERATOR_X - 320
            for _ in range(90):
                game.update(1 / 60)
            player_screen_x = game.player.x + game.player.w / 2 - game.camera_x
            assert game.camera_x > 500 and module.WIDTH * 0.25 <= player_screen_x <= module.WIDTH * 0.75, (
                f"Camera did not follow VANTA to the generator area: "
                f"camera={game.camera_x:.1f}, player-screen-x={player_screen_x:.1f}"
            )
            assert game.awakening_door_solid in game.level.solids, (
                "The airlock must remain blocked until generator power is restored."
            )

            # Walk to the generator, activate it, and verify the exit unlock.
            game.player.x = module.AwakeningScene.GENERATOR_X - 15
            game.handle_awakening_action()
            assert game.awakening_scene.is_powering
            assert game.awakening_door_solid in game.level.solids
            game.update_awakening_scene(module.AwakeningScene.POWER_LENGTH + 0.1)
            assert game.awakening_scene.powered
            assert game.awakening_scene.generator_active
            assert game.awakening_door_solid is None
            assert game.awakening_door_platform is None
            game.draw_world()
            game.draw_hud()

            # Finish through the normal sector progression path.
            game.player.x = module.AwakeningScene.EXIT_X - 24
            game.player.y = module.AwakeningScene.FLOOR_Y - game.player.h
            game.player.on_ground = True
            game.update(1 / 60)
            assert game.mode == "level_result"
            assert Path(temp_dir, "savegame.json").exists()

            # Verify generated UI state remains valid in the browser module.
            if relative_path == "oxygen_web/main.py":
                game.load_level(0)
                assert game.awakening_scene.in_cinematic is False
                assert game.awakening_scene.stage == "explore"
                assert game.awakening_scene.is_near_generator(
                    module.AwakeningScene.GENERATOR_X - 15)
        finally:
            if game is not None:
                try:
                    module.pygame.quit()
                except Exception:
                    pass
            module.pygame.quit()


if __name__ == "__main__":
    smoke_build("neon_ruins_platformer/main.py", "oxygen_desktop_smoke")
    smoke_build("oxygen_web/main.py", "oxygen_web_smoke")
    print("OXYGEN AWAKENING headless runtime smoke test: OK")
