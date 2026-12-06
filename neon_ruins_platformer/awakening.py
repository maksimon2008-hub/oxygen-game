"""Procedural, cached environment for OXYGEN's first-sector awakening scene."""
from __future__ import annotations

import math
import random

import pygame


class AwakeningScene:
    """The level-one lab presentation and its small cinematic state machine.

    Static art is rasterized once when the sector loads. Each frame only blits
    the visible room and a handful of cached light sprites, which keeps the
    scene practical for the browser build as well as desktop.
    """

    FLOOR_Y = 548
    CAPSULE_X = 500
    CAPSULE_W = 190
    CAPSULE_TOP = 220
    GENERATOR_X = 2680
    MONITOR_X = 2492
    EXIT_X = 3492
    WORLD_WIDTH = 3600
    INTRO_LENGTH = 9.1
    POWER_LENGTH = 2.7

    def __init__(self, width: int, height: int, *, seen: bool = False,
                 browser: bool = False):
        self.width = width
        self.height = height
        self.browser = browser
        self.stage = "explore" if seen else "intro"
        self.timer = 0.0
        self.power = 0.0
        self.camera_x = 0.0
        self.generator_active = False
        self.message_timer = 0.0
        self.dialog_timer = 0.0
        self.background = pygame.Surface((self.WORLD_WIDTH, height))
        self._build_background()
        self._dark_overlay = pygame.Surface((width, height), pygame.SRCALPHA)
        self._lights: dict[tuple[int, tuple[int, int, int]], pygame.Surface] = {}
        self._prepare_lights()
        self.dust = self._make_dust(16 if browser else 28)
        self.shards = self._make_shards()

    @property
    def in_cinematic(self) -> bool:
        return self.stage == "intro"

    @property
    def powered(self) -> bool:
        return self.stage == "powered"

    @property
    def is_powering(self) -> bool:
        return self.stage == "powering"

    def is_near_generator(self, player_x: float) -> bool:
        return abs(player_x + 15 - self.GENERATOR_X) <= 132

    def begin_player(self, player, spawn: tuple[int, int]) -> None:
        if self.in_cinematic:
            player.x = self.CAPSULE_X + self.CAPSULE_W / 2 - player.w / 2
            player.y = self.CAPSULE_TOP + 93
            player.vx = player.vy = 0.0
            player.on_ground = False
            self.camera_x = 0.0
        else:
            player.x, player.y = float(spawn[0]), float(spawn[1])
            player.vx = player.vy = 0.0
            player.on_ground = True
            self.camera_x = max(0.0, min(player.x + player.w / 2 - self.width / 2,
                                          self.WORLD_WIDTH - self.width))

    def handle_action(self, player_x: float) -> str | None:
        if self.stage == "intro":
            self.stage = "explore"
            self.timer = 0.0
            self.message_timer = 0.0
            self.camera_x = max(0.0, min(player_x + 15 - self.width / 2,
                                          self.WORLD_WIDTH - self.width))
            return "intro_finished"
        if self.stage == "explore" and not self.generator_active and self.is_near_generator(player_x):
            self.stage = "powering"
            self.timer = 0.0
            self.power = 0.0
            return "generator_started"
        if self.stage == "powered" and self.generator_active and self.is_near_generator(player_x):
            self.generator_active = False
            self.stage = "explore"
            self.power = 0.0
            self.timer = 0.0
            self.message_timer = 2.0
            return "generator_stopped"
        return None

    def update(self, dt: float, player) -> str | None:
        self.message_timer = max(0.0, self.message_timer - dt)
        self.dialog_timer = max(0.0, self.dialog_timer - dt)
        if self.stage == "intro":
            self.timer += dt
            pan = min(1.0, self.timer / 3.2)
            ease = pan * pan * (3.0 - 2.0 * pan)
            self.camera_x = 198.0 * ease
            player.anim += dt
            if self.timer < 6.7:
                shake = math.sin(self.timer * 35.0) * max(0.0, min(1.0, (self.timer - 4.1) / 0.3)) * 4.0
                player.x = self.CAPSULE_X + self.CAPSULE_W / 2 - player.w / 2 + shake
                player.y = self.CAPSULE_TOP + 93 + math.sin(self.timer * 19.0) * max(0.0, min(1.0, (self.timer - 4.1) / 0.5)) * 2.0
            elif self.timer < 7.55:
                t = (self.timer - 6.7) / 0.85
                start_x = self.CAPSULE_X + self.CAPSULE_W / 2 - player.w / 2
                player.x = start_x + (620.0 - start_x) * t
                player.y = (self.CAPSULE_TOP + 93) + (self.FLOOR_Y - player.h - (self.CAPSULE_TOP + 93)) * t
                player.vy = 0.0
            else:
                player.x = 620.0
                player.y = float(self.FLOOR_Y - player.h)
                player.vx = player.vy = 0.0
                player.on_ground = True
            if self.timer >= self.INTRO_LENGTH:
                self.stage = "explore"
                self.timer = 0.0
                player.x, player.y = 620.0, float(self.FLOOR_Y - player.h)
                player.vx = player.vy = 0.0
                player.on_ground = True
                self.camera_x = max(0.0, min(player.x + player.w / 2 - self.width / 2,
                                              self.WORLD_WIDTH - self.width))
                return "intro_finished"
            return None
        if self.stage == "powering":
            self.timer += dt
            self.power = min(1.0, self.timer / self.POWER_LENGTH)
            if self.timer >= self.POWER_LENGTH:
                self.stage = "powered"
                self.generator_active = True
                self.power = 1.0
                self.message_timer = 5.0
                self.dialog_timer = 4.8
                return "generator_online"

        # Exploration camera is owned by the main game loop after player
        # physics. Do not smooth it here: two camera updates per frame caused
        # visible jitter when the player approached the generator.
        return None

    def player_camera_target(self, player) -> float:
        max_camera = max(0.0, self.WORLD_WIDTH - self.width)
        return max(0.0, min(player.x - self.width * 0.39, max_camera))

    def draw(self, screen: pygame.Surface, player, camera_x: float, now: float,
             font_xs: pygame.font.Font, font_s: pygame.font.Font,
             localize) -> None:
        cam = int(max(0, min(camera_x, self.WORLD_WIDTH - self.width)))
        screen.fill((2, 6, 8))
        screen.blit(self.background, (-cam, 0))
        self._draw_live_props(screen, cam, now, font_xs)

        if self.stage == "intro" and self.timer >= 7.55 and self.timer < 8.28:
            self._draw_prone_vanta(screen, int(player.x - cam), self.FLOOR_Y - 15)
        else:
            player.draw(screen, cam, 0.0)

        self._draw_capsule_glass(screen, cam, now)
        if self.stage == "intro" and self.timer >= 6.7:
            self._draw_glass_shards(screen, cam)
        self._draw_lighting(screen, cam, now)
        self._draw_dust(screen, cam, now)
        self._draw_capsule_label(screen, cam, font_xs)
        self._draw_intro_overlay(screen, font_xs, font_s, localize)

    def draw_hud(self, screen: pygame.Surface, player_x: float,
                 font_xs: pygame.font.Font, font_s: pygame.font.Font,
                 localize) -> None:
        title = font_s.render("OXYGEN  //  " + localize("AWAKENING"), True, (182, 222, 214))
        screen.blit(title, (24, 22))
        if self.stage == "intro":
            return
        if self.stage == "explore":
            objective = localize("FIND THE EMERGENCY GENERATOR")
            hint = ""
        elif self.stage == "powering":
            objective = localize("RESTORING POWER")
            hint = ""
        else:
            objective = localize("AWAKENING COMPLETE")
            hint = "" if self.is_near_generator(player_x) else localize("REACH THE OPEN AIRLOCK")
        self._draw_panel(screen, pygame.Rect(22, 52, 470, 53), (5, 15, 20, 210), (55, 96, 93, 185))
        screen.blit(font_s.render(objective, True, (191, 226, 205)), (36, 61))
        if self.stage in ("explore", "powered") and self.is_near_generator(player_x):
            self._draw_interaction_hint(screen, font_xs)
        elif hint:
            hint_surface = font_xs.render(hint, True, (120, 213, 203))
            screen.blit(hint_surface, (36, 84))
        if self.dialog_timer > 0:
            self._draw_vanta_dialog(screen, font_xs, font_s)

    def _draw_interaction_hint(self, screen: pygame.Surface,
                               font_xs: pygame.font.Font) -> None:
        if self.controller_connected():
            key_rect = pygame.Rect(36, 80, 27, 24)
            pygame.draw.rect(screen, (20, 42, 43), key_rect, border_radius=6)
            pygame.draw.rect(screen, (113, 207, 177), key_rect, 2, border_radius=6)
            label = font_xs.render("X", True, (202, 255, 226))
            screen.blit(label, label.get_rect(center=key_rect.center))
            action = "TURN GENERATOR ON" if not self.generator_active else "TURN GENERATOR OFF"
            text = font_xs.render(action, True, (120, 213, 203))
            screen.blit(text, (72, 85))
        else:
            key_rect = pygame.Rect(36, 80, 62, 24)
            pygame.draw.rect(screen, (25, 34, 36), key_rect, border_radius=4)
            pygame.draw.rect(screen, (113, 153, 145), key_rect, 1, border_radius=4)
            label = font_xs.render("ENTER", True, (207, 226, 218))
            screen.blit(label, label.get_rect(center=key_rect.center))
            action = "TURN GENERATOR ON" if not self.generator_active else "TURN GENERATOR OFF"
            text = font_xs.render(action, True, (120, 213, 203))
            screen.blit(text, (105, 85))

    @staticmethod
    def controller_connected() -> bool:
        try:
            return pygame.joystick.get_count() > 0
        except pygame.error:
            return False

    def _draw_vanta_dialog(self, screen: pygame.Surface,
                           font_xs: pygame.font.Font, font_s: pygame.font.Font) -> None:
        panel = pygame.Rect(self.width // 2 - 245, self.height - 132, 490, 94)
        self._draw_panel(screen, panel, (3, 10, 14, 232), (91, 150, 137, 220))
        name = font_xs.render("VANTA", True, (107, 218, 183))
        line = font_s.render("????????", True, (222, 235, 225))
        screen.blit(name, (panel.x + 20, panel.y + 13))
        screen.blit(line, (panel.x + 20, panel.y + 43))

    def _build_background(self) -> None:
        bg = self.background
        rng = random.Random(101001)
        for y in range(self.height):
            p = y / max(1, self.height - 1)
            color = (int(8 + 5 * p), int(17 + 10 * p), int(18 + 10 * p))
            pygame.draw.line(bg, color, (0, y), (self.WORLD_WIDTH, y))

        # Deep service hall, ribbed bulkheads and exposed ceiling runs.
        pygame.draw.rect(bg, (8, 18, 19), (0, 54, self.WORLD_WIDTH, self.FLOOR_Y - 54))
        pygame.draw.rect(bg, (18, 30, 29), (0, self.FLOOR_Y - 3, self.WORLD_WIDTH, self.height - self.FLOOR_Y + 3))
        pygame.draw.rect(bg, (32, 45, 40), (0, self.FLOOR_Y, self.WORLD_WIDTH, 8))
        pygame.draw.rect(bg, (5, 11, 12), (0, 38, self.WORLD_WIDTH, 30))
        for x in range(0, self.WORLD_WIDTH + 1, 180):
            pygame.draw.rect(bg, (19, 34, 33), (x, 65, 17, self.FLOOR_Y - 65))
            pygame.draw.line(bg, (42, 59, 52), (x + 4, 70), (x + 4, self.FLOOR_Y - 4), 2)
            pygame.draw.rect(bg, (28, 40, 35), (x - 18, 63, 54, 12))
            pygame.draw.rect(bg, (46, 60, 53), (x - 18, 63, 54, 2))
        for y, width, color in ((94, 15, (26, 43, 41)), (137, 8, (35, 53, 49)),
                                (178, 5, (36, 54, 50))):
            pygame.draw.line(bg, (4, 10, 11), (0, y + 4), (self.WORLD_WIDTH, y + 4), width + 3)
            pygame.draw.line(bg, color, (0, y), (self.WORLD_WIDTH, y), width)
            pygame.draw.line(bg, (66, 83, 69), (0, y - 2), (self.WORLD_WIDTH, y - 2), 1)
        for x in range(115, self.WORLD_WIDTH, 430):
            pygame.draw.line(bg, (33, 54, 48), (x, 57), (x + 74, 128), 6)
            pygame.draw.line(bg, (59, 78, 62), (x + 2, 57), (x + 76, 128), 2)

        # Age, dampness and cracked concrete across a broad share of the room.
        for _ in range(86):
            x = rng.randrange(0, self.WORLD_WIDTH)
            y = rng.choice((rng.randrange(75, 120), rng.randrange(185, 515)))
            length = rng.randrange(10, 54)
            color = rng.choice(((26, 48, 36), (34, 57, 39), (46, 65, 43), (18, 40, 37)))
            pygame.draw.lines(bg, color, False,
                              [(x, y), (x + length // 3, y + 8), (x + length // 2, y + 4),
                               (x + length, y + rng.randrange(-8, 16))], rng.choice((2, 3, 5)))
        for x in range(30, self.WORLD_WIDTH, 21):
            if rng.random() < 0.78:
                y = rng.randrange(70, 260)
                r = rng.randrange(5, 19)
                pygame.draw.ellipse(bg, rng.choice(((26, 67, 45), (34, 82, 47), (45, 91, 52))),
                                    (x, y, r * 2, rng.randrange(8, 20)))
                if rng.random() < 0.22:
                    pygame.draw.lines(bg, (37, 83, 52), False,
                                      [(x + r, y + 10), (x + r + 4, y + 35),
                                       (x + r - 7, y + 63), (x + r - 4, y + 90)], 3)
        # Broad, layered growth patches make the abandoned room read as reclaimed.
        for _ in range(62):
            x = rng.randrange(0, self.WORLD_WIDTH)
            y = rng.choice((rng.randrange(112, 174), rng.randrange(255, 513)))
            w, h = rng.randrange(44, 142), rng.randrange(16, 45)
            pygame.draw.ellipse(bg, rng.choice(((24, 55, 37), (31, 69, 39), (39, 73, 43), (18, 49, 45))),
                                (x, y, w, h))
            for _leaf in range(5):
                pygame.draw.circle(bg, rng.choice(((38, 79, 45), (49, 91, 48), (28, 64, 46))),
                                   (x + rng.randrange(0, w), y + rng.randrange(0, h)), rng.randrange(5, 13))
        for x in range(65, self.WORLD_WIDTH, 260):
            # Roots and thick moss hang down from cracked wall seams.
            pygame.draw.lines(bg, (27, 62, 42), False,
                              [(x, 69), (x + 16, 94), (x + 5, 132), (x + 22, 169)], 5)
            pygame.draw.lines(bg, (57, 96, 53), False,
                              [(x + 4, 71), (x + 20, 96), (x + 9, 130)], 2)
        for x in range(0, self.WORLD_WIDTH, 240):
            pygame.draw.rect(bg, (13, 23, 22), (x, self.FLOOR_Y + 10, 236, 5))
            pygame.draw.line(bg, (39, 55, 47), (x + 10, self.FLOOR_Y + 34),
                             (x + 96, self.FLOOR_Y + 34), 2)
            pygame.draw.circle(bg, (55, 68, 51), (x + 16, self.FLOOR_Y + 17), 3)
            pygame.draw.circle(bg, (55, 68, 51), (x + 218, self.FLOOR_Y + 17), 3)
        for _ in range(22):
            x = rng.randrange(0, self.WORLD_WIDTH - 90)
            y = self.FLOOR_Y + rng.randrange(13, 48)
            w, h = rng.randrange(28, 130), rng.randrange(4, 12)
            pygame.draw.ellipse(bg, (10, 36, 39), (x, y, w, h))
            pygame.draw.arc(bg, (55, 91, 78), (x + 4, y, w - 8, h), math.pi, math.tau, 1)

        # Abandoned benches, instruments and smashed CRTs.
        for x, variant in ((930, 0), (1490, 1), (2210, 2), (3185, 0)):
            self._draw_workbench(bg, x, variant)
        self._draw_capsule(bg, self.CAPSULE_X - 44, self.CAPSULE_TOP, self.CAPSULE_W + 88, 306, old=False)
        self._draw_capsule(bg, 78, 296, 122, 224, old=True)
        self._draw_capsule(bg, 3220, 302, 118, 218, old=True)
        self._draw_generator(bg, self.GENERATOR_X)
        self._draw_airlock(bg, self.EXIT_X)

        # Broken cable runs, hanging conduits and discarded equipment.
        for x, y, length, color in ((760, 458, 260, (35, 56, 49)), (1150, 430, 180, (60, 54, 39)),
                                    (1830, 473, 245, (27, 59, 58)), (2910, 451, 230, (49, 56, 42))):
            points = [(x, y), (x + length // 4, y + 18), (x + length // 2, y + 7),
                      (x + 3 * length // 4, y + 35), (x + length, y + 28)]
            pygame.draw.lines(bg, (4, 9, 10), False, points, 7)
            pygame.draw.lines(bg, color, False, points, 3)
        for x in (790, 1350, 1990, 3005):
            pygame.draw.ellipse(bg, (7, 13, 13), (x, self.FLOOR_Y - 5, 120, 16))
            pygame.draw.rect(bg, (28, 40, 36), (x + 22, self.FLOOR_Y - 29, 68, 25), border_radius=5)
            pygame.draw.rect(bg, (47, 65, 54), (x + 22, self.FLOOR_Y - 29, 68, 25), 2, border_radius=5)
            pygame.draw.line(bg, (57, 102, 71), (x + 28, self.FLOOR_Y - 28),
                             (x + 82, self.FLOOR_Y - 28), 3)

        # Soft contact shadows are baked into the static pass; their direction
        # agrees with the overhead lamp positions and they never flicker.
        for x, w, shift in ((self.CAPSULE_X - 38, 178, 92), (self.GENERATOR_X - 46, 130, -70),
                            (930, 132, 58), (1490, 132, -52), (2210, 132, -60)):
            pygame.draw.polygon(bg, (4, 9, 10),
                                [(x, self.FLOOR_Y + 1), (x + w, self.FLOOR_Y + 1),
                                 (x + w + shift, self.FLOOR_Y + 33),
                                 (x + shift * 0.45, self.FLOOR_Y + 33)])

    @staticmethod
    def _draw_workbench(surface: pygame.Surface, x: int, variant: int) -> None:
        y = 410 + (variant % 2) * 18
        pygame.draw.rect(surface, (6, 12, 14), (x - 6, 516, 200, 30))
        pygame.draw.rect(surface, (27, 41, 38), (x, y, 188, 15))
        pygame.draw.rect(surface, (68, 78, 61), (x, y, 188, 3))
        for leg_x in (x + 18, x + 163):
            pygame.draw.rect(surface, (28, 39, 36), (leg_x, y + 13, 8, 136))
            pygame.draw.line(surface, (59, 70, 56), (leg_x + 2, y + 20), (leg_x + 2, 548), 2)
        pygame.draw.rect(surface, (12, 23, 25), (x + 33, y - 48, 59, 43), border_radius=3)
        pygame.draw.rect(surface, (41, 59, 58), (x + 33, y - 48, 59, 43), 2, border_radius=3)
        pygame.draw.line(surface, (24, 40, 40), (x + 39, y - 40), (x + 84, y - 12), 2)
        pygame.draw.line(surface, (24, 40, 40), (x + 83, y - 42), (x + 41, y - 9), 2)
        pygame.draw.rect(surface, (39, 52, 45), (x + 110, y - 15, 38, 12), border_radius=2)
        pygame.draw.circle(surface, (63, 96, 71), (x + 171, y - 9), 4)
        pygame.draw.line(surface, (16, 26, 27), (x + 111, y + 23), (x + 163, y + 29), 3)

    @staticmethod
    def _draw_capsule(surface: pygame.Surface, x: int, y: int, w: int, h: int, *, old: bool) -> None:
        rect = pygame.Rect(x, y, w, h)
        body = (25, 39, 39) if not old else (23, 34, 31)
        edge = (63, 97, 91) if not old else (48, 66, 53)
        pygame.draw.ellipse(surface, (3, 8, 9), (x - 15, y + h - 24, w + 30, 48))
        pygame.draw.ellipse(surface, (15, 27, 28), rect)
        pygame.draw.ellipse(surface, body, rect.inflate(-20, -14))
        pygame.draw.ellipse(surface, edge, rect, 8 if not old else 6)
        pygame.draw.ellipse(surface, (34, 62, 59), rect.inflate(-34, -26), 3)
        pygame.draw.rect(surface, (38, 51, 47), (x + 18, y + 18, 14, h - 36), border_radius=7)
        pygame.draw.rect(surface, (45, 58, 52), (x + w - 32, y + 18, 14, h - 36), border_radius=7)
        pygame.draw.rect(surface, (33, 44, 40), (x + 4, y + h - 56, w - 8, 25), border_radius=4)
        if old:
            pygame.draw.line(surface, (70, 73, 55), (x + w // 2 - 25, y + 72),
                             (x + w // 2 + 19, y + 139), 3)
            pygame.draw.line(surface, (48, 62, 48), (x + 30, y + h - 68),
                             (x + w - 22, y + h - 88), 4)

    @staticmethod
    def _draw_generator(surface: pygame.Surface, x: int) -> None:
        pygame.draw.rect(surface, (5, 10, 12), (x - 66, 510, 142, 38))
        pygame.draw.rect(surface, (26, 40, 39), (x - 52, 306, 112, 224), border_radius=9)
        pygame.draw.rect(surface, (58, 73, 63), (x - 52, 306, 112, 224), 3, border_radius=9)
        pygame.draw.rect(surface, (13, 25, 27), (x - 35, 324, 78, 70), border_radius=5)
        pygame.draw.rect(surface, (47, 66, 62), (x - 35, 324, 78, 70), 2, border_radius=5)
        for i in range(4):
            y = 340 + i * 12
            pygame.draw.line(surface, (35, 69, 65), (x - 25, y), (x + 29, y), 2)
        pygame.draw.circle(surface, (73, 110, 76), (x + 3, 431), 29, 5)
        pygame.draw.circle(surface, (27, 54, 53), (x + 3, 431), 18, 3)
        for angle in range(0, 360, 60):
            ex = x + 3 + int(math.cos(math.radians(angle)) * 22)
            ey = 431 + int(math.sin(math.radians(angle)) * 22)
            pygame.draw.line(surface, (77, 104, 72), (x + 3, 431), (ex, ey), 3)
        pygame.draw.rect(surface, (6, 14, 17), (x - 30, 468, 61, 31), border_radius=3)
        pygame.draw.rect(surface, (57, 75, 65), (x - 30, 468, 61, 31), 2, border_radius=3)
        pygame.draw.circle(surface, (152, 49, 44), (x - 13, 482), 5)
        pygame.draw.circle(surface, (77, 101, 69), (x + 13, 482), 5)
        pygame.draw.rect(surface, (41, 57, 50), (x - 43, 524, 17, 15))
        pygame.draw.rect(surface, (41, 57, 50), (x + 31, 524, 17, 15))

    def _draw_airlock(self, surface: pygame.Surface, x: int) -> None:
        pygame.draw.rect(surface, (4, 8, 10), (x - 70, 255, 170, 295))
        pygame.draw.rect(surface, (30, 45, 43), (x - 54, 270, 137, 277), border_radius=24)
        pygame.draw.rect(surface, (64, 86, 74), (x - 54, 270, 137, 277), 5, border_radius=24)
        pygame.draw.rect(surface, (12, 22, 22), (x - 36, 289, 102, 241), border_radius=20)
        pygame.draw.line(surface, (54, 76, 66), (x + 15, 302), (x + 15, 514), 3)
        pygame.draw.circle(surface, (147, 53, 47), (x - 39, 293), 7)
        pygame.draw.rect(surface, (42, 54, 47), (x - 62, 245, 55, 10))

    def _prepare_lights(self) -> None:
        palette = ((162, 46, 42), (51, 131, 146), (128, 164, 133), (116, 190, 173))
        radii = (156, 196, 228) if not self.browser else (132, 166, 192)
        for radius in radii:
            for color in palette:
                light = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
                for step in range(44, 0, -1):
                    r = max(1, int(radius * step / 44))
                    alpha = int(64 * (1.0 - step / 45) ** 1.55)
                    pygame.draw.circle(light, (*color, alpha), (radius, radius), r)
                self._lights[(radius, color)] = light

    def _make_dust(self, amount: int) -> list[tuple[float, float, float, float, int]]:
        rng = random.Random(167001)
        return [(rng.random() * self.WORLD_WIDTH, rng.randrange(84, self.FLOOR_Y - 24),
                 rng.uniform(2.0, 9.0), rng.random() * math.tau, rng.randrange(1, 3))
                for _ in range(amount)]

    @staticmethod
    def _make_shards() -> list[tuple[float, float, float, float, float]]:
        rng = random.Random(1001)
        return [(rng.uniform(-1.0, 1.0), rng.uniform(-0.9, 0.4), rng.uniform(15, 95),
                 rng.uniform(4, 11), rng.random() * math.tau) for _ in range(22)]

    @staticmethod
    def _draw_panel(surface: pygame.Surface, rect: pygame.Rect,
                    fill: tuple[int, int, int, int], edge: tuple[int, int, int, int]) -> None:
        panel = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(panel, fill, panel.get_rect(), border_radius=6)
        pygame.draw.rect(panel, edge, panel.get_rect(), 1, border_radius=6)
        surface.blit(panel, rect)

    def _draw_live_props(self, screen: pygame.Surface, cam: int, now: float,
                         font_xs: pygame.font.Font) -> None:
        # Local red indicators continue to pulse while the room is unpowered.
        for world_x, y in ((self.CAPSULE_X + 18, 238), (self.CAPSULE_X + 162, 238),
                           (self.GENERATOR_X - 36, 316)):
            sx = int(world_x - cam)
            if -20 <= sx <= self.width + 20:
                pulse = 0.45 + 0.55 * math.sin(now * (7.5 if sx < self.width / 2 else 4.2) + world_x)
                color = (205, 61, 49) if int(pulse * 7) % 2 else (92, 33, 31)
                pygame.draw.circle(screen, color, (sx, y), 7)
                pygame.draw.circle(screen, (88, 35, 32), (sx, y), 12, 1)

        # Emergency console and the old terminal beside the generator.
        mx = int(self.MONITOR_X - cam)
        if -190 < mx < self.width + 190:
            pygame.draw.rect(screen, (7, 14, 16), (mx, 365, 176, 88), border_radius=5)
            pygame.draw.rect(screen, (48, 74, 67), (mx, 365, 176, 88), 2, border_radius=5)
            pygame.draw.rect(screen, (6, 17, 20), (mx + 10, 374, 156, 53), border_radius=3)
            if self.powered:
                scan = int((now * 23) % 34)
                text = font_xs.render("AWAKENING COMPLETE", True, (131, 229, 200))
                screen.blit(text, text.get_rect(center=(mx + 88, 397)))
                pygame.draw.line(screen, (53, 100, 88), (mx + 20, 414 + scan // 6),
                                 (mx + 150, 414 + scan // 6), 1)
            elif self.is_powering and int(now * 12) % 4:
                pygame.draw.line(screen, (116, 170, 139), (mx + 20, 395), (mx + 102, 395), 2)
                pygame.draw.line(screen, (68, 109, 91), (mx + 20, 407), (mx + 68, 407), 2)
            else:
                pygame.draw.line(screen, (35, 56, 54), (mx + 20, 391), (mx + 136, 391), 2)
                pygame.draw.line(screen, (28, 45, 44), (mx + 20, 404), (mx + 116, 404), 2)
            pygame.draw.circle(screen, (74, 134, 87) if self.powered else (149, 51, 43), (mx + 151, 440), 4)

        gx = int(self.GENERATOR_X - cam)
        if -100 < gx < self.width + 100:
            if self.stage == "explore" and self.is_near_generator(620 if cam < 0 else gx + cam - 15):
                # The ring makes the usable machine easy to read without a waypoint arrow.
                pygame.draw.circle(screen, (72, 144, 120), (gx + 3, 431), 42, 1)
            if self.power > 0:
                for i in range(3):
                    y = 342 + i * 12
                    pygame.draw.line(screen, (55, 114, 105), (gx - 25, y), (gx + 29, y), 2)
                pygame.draw.circle(screen, (83, 168, 121), (gx + 3, 431), 23, 2)
                pygame.draw.circle(screen, (118, 205, 163), (gx + 3, 431), 5)

        # The airlock changes state only once power is stable.
        ex = int(self.EXIT_X - cam)
        if -110 < ex < self.width + 110:
            color = (74, 160, 122) if self.powered else (104, 48, 43)
            pygame.draw.circle(screen, color, (ex + 16, 278), 6)
            pygame.draw.line(screen, color, (ex - 35, 285), (ex + 50, 285), 2)

    def _draw_capsule_glass(self, screen: pygame.Surface, cam: int, now: float) -> None:
        if self.stage != "intro" or self.timer >= 6.7:
            return
        x = int(self.CAPSULE_X - cam + 7)
        y = self.CAPSULE_TOP + 13
        w, h = self.CAPSULE_W - 14, 274
        glass = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.ellipse(glass, (75, 150, 161, 33), glass.get_rect())
        pygame.draw.ellipse(glass, (123, 194, 193, 95), glass.get_rect(), 2)
        pygame.draw.line(glass, (155, 215, 209, 54), (24, 34), (34, h - 44), 5)
        pygame.draw.line(glass, (96, 158, 158, 36), (w - 29, 43), (w - 39, h - 40), 3)
        screen.blit(glass, (x, y))
        crack = max(0.0, min(1.0, (self.timer - 5.1) / 0.8))
        if crack > 0:
            cx, cy = x + w // 2, y + 107
            branches = [((cx, cy), (cx - 23, cy - 30), (cx - 29, cy - 63)),
                        ((cx, cy), (cx + 25, cy - 22), (cx + 32, cy - 61)),
                        ((cx, cy), (cx + 11, cy + 29), (cx + 37, cy + 60)),
                        ((cx, cy), (cx - 17, cy + 32), (cx - 31, cy + 62))]
            for branch in branches:
                end = branch[1]
                mid = (int(cx + (end[0] - cx) * crack), int(cy + (end[1] - cy) * crack))
                pygame.draw.lines(screen, (182, 223, 212), False, [branch[0], mid], 2)
                if crack > 0.45:
                    pygame.draw.lines(screen, (144, 193, 188), False, [mid, branch[2]], 1)
            pygame.draw.circle(screen, (185, 231, 219), (cx, cy), 3)

    def _draw_glass_shards(self, screen: pygame.Surface, cam: int) -> None:
        elapsed = self.timer - 6.7
        if elapsed < 0:
            return
        cx = int(self.CAPSULE_X + self.CAPSULE_W / 2 - cam)
        cy = self.CAPSULE_TOP + 150
        fade = max(0, 210 - int(elapsed * 95))
        if fade <= 0:
            return
        for i, (dx, dy, speed, size, angle) in enumerate(self.shards):
            x = int(cx + dx * speed * elapsed * 1.25)
            y = int(cy + dy * speed * elapsed + 190 * elapsed * elapsed)
            if -20 <= x <= self.width + 20 and -30 <= y <= self.height + 30:
                length = size * (1.0 - min(0.8, elapsed * 0.09))
                points = [(x + int(math.cos(angle + a) * length),
                           y + int(math.sin(angle + a) * length)) for a in (0, 2.3, 4.3)]
                pygame.draw.polygon(screen, (112, 172, 181, fade), points)
                pygame.draw.polygon(screen, (180, 218, 210), points, 1)

    def _draw_capsule_label(self, screen: pygame.Surface, cam: int,
                            font_xs: pygame.font.Font) -> None:
        if self.CAPSULE_X + self.CAPSULE_W <= cam or self.CAPSULE_X >= cam + self.width:
            return
        x = self.CAPSULE_X - cam + 5
        plaque = pygame.Rect(x - 1, self.CAPSULE_TOP + 231, self.CAPSULE_W + 2, 30)
        pygame.draw.rect(screen, (8, 18, 20), plaque, border_radius=3)
        pygame.draw.rect(screen, (127, 174, 166), plaque, 1, border_radius=3)
        label = font_xs.render("SUBJECT 001 — VANTA", True, (220, 244, 216))
        if label.get_width() > plaque.w - 8:
            label = pygame.transform.smoothscale(label, (plaque.w - 8, label.get_height()))
        screen.blit(label, label.get_rect(center=plaque.center))

    def _draw_prone_vanta(self, screen: pygame.Surface, x: int, y: int) -> None:
        # A brief side-on pose makes the fall legible; the actual Player sprite
        # takes over as soon as the wake-up motion begins.
        pygame.draw.ellipse(screen, (4, 8, 10), (x - 5, y + 10, 56, 12))
        pygame.draw.line(screen, (17, 25, 31), (x + 2, y), (x + 39, y + 2), 13)
        pygame.draw.line(screen, (48, 67, 76), (x + 5, y - 3), (x + 36, y - 1), 3)
        pygame.draw.circle(screen, (21, 33, 39), (x + 44, y - 2), 10)
        pygame.draw.arc(screen, (183, 73, 134), (x + 38, y - 8, 14, 11), 0.2, 2.9, 2)
        pygame.draw.line(screen, (21, 31, 36), (x + 11, y + 6), (x + 2, y + 13), 5)
        pygame.draw.line(screen, (21, 31, 36), (x + 28, y + 6), (x + 38, y + 14), 5)

    def _draw_lighting(self, screen: pygame.Surface, cam: int, now: float) -> None:
        darkness = 202 - int(158 * self.power)
        self._dark_overlay.fill((1, 5, 7, darkness))
        screen.blit(self._dark_overlay, (0, 0))

        visible_lights: list[tuple[int, int, tuple[int, int, int], int, int]] = []
        emergency = 0.72 if int(now * 4.0) % 5 in (0, 1, 2) else 0.16
        visible_lights.append((self.CAPSULE_X + 96 - cam, 346, (162, 46, 42),
                               156 if not self.browser else 132, int(156 * emergency)))
        if self.stage == "intro":
            capsule_alpha = 55 if self.timer < 4.1 else int(90 + 55 * (0.5 + 0.5 * math.sin(now * 10)))
            visible_lights.append((self.CAPSULE_X + 96 - cam, 335, (75, 157, 181),
                                   122 if not self.browser else 104, capsule_alpha))
            if self.timer > 4.1 and int(now * 7.0) % 2 == 0:
                visible_lights.append((self.CAPSULE_X + 96 - cam, 246, (191, 55, 43),
                                       92 if not self.browser else 78, 70))
        if self.power > 0:
            lamps = (280, 925, 1580, 2260, 2890)
            for i, world_x in enumerate(lamps):
                sx = world_x - cam
                if -220 < sx < self.width + 220 and (i != 2 or self.power > 0.55):
                    dead = i == 1
                    flicker = 0.66 + 0.34 * math.sin(now * (7.3 + i) + i * 2.0)
                    if i == 3 and int(now * 2.8) % 11 == 0:
                        flicker *= 0.18
                    radius = 196 if not self.browser else 166
                    alpha = int((122 if not dead else 22) * self.power * flicker)
                    visible_lights.append((int(sx), 108, (51, 131, 146), radius, alpha))
            gx = int(self.GENERATOR_X - cam)
            if -200 < gx < self.width + 200:
                visible_lights.append((gx + 3, 431, (116, 190, 173),
                                       228 if not self.browser else 192,
                                       int(114 * self.power)))
        for x, y, color, radius, alpha in visible_lights:
            if alpha <= 0 or x < -radius or x > self.width + radius:
                continue
            light = self._lights.get((radius, color))
            if light is not None:
                light.set_alpha(alpha)
                screen.blit(light, (x - radius, y - radius))

        # Hard-to-soft floor shadows give nearby cabinets a grounded silhouette
        # under each local light instead of lighting the entire scene uniformly.
        # Contact and cast shadows are pre-rendered into the room surface.
        # Avoid allocating a full-screen mask in the per-frame lighting path.
        for world_x, obj_w, light_world_x in ((self.CAPSULE_X - 38, 178, 280),
                                               (self.GENERATOR_X - 46, 130, 2890),
                                               (930, 132, 925), (2210, 132, 2260)):
            left = int(world_x - cam)
            right = left + obj_w
            if right < -160 or left > self.width + 160:
                continue
            sign = 1 if light_world_x < world_x + obj_w / 2 else -1
            if left < self.width and right > 0:
                # Thin dark rays use direct geometry; the broad soft falloff is
                # baked into the static floor shadows during scene creation.
                pygame.draw.line(screen, (5, 11, 12),
                                 (left + (obj_w if sign < 0 else 0), self.FLOOR_Y + 5),
                                 (left + (obj_w if sign < 0 else 0) + sign * 44,
                                  self.FLOOR_Y + 34), 4)

    def _draw_dust(self, screen: pygame.Surface, cam: int, now: float) -> None:
        for base_x, base_y, speed, phase, size in self.dust:
            x = int((base_x + math.sin(now * 0.34 + phase) * 19 - cam) % self.WORLD_WIDTH)
            y = int(base_y + math.sin(now * 0.63 + phase) * 8)
            if 0 <= x < self.width and 0 <= y < self.height:
                alpha = 45 + int(28 * (0.5 + 0.5 * math.sin(now * 1.7 + phase)))
                pygame.draw.circle(screen, (95, 137, 121), (x, y), size)

    def _draw_intro_overlay(self, screen: pygame.Surface,
                            font_xs: pygame.font.Font, font_s: pygame.font.Font,
                            localize) -> None:
        if self.stage == "intro":
            if self.timer > 1.15:
                label = localize("PRESS ANY BUTTON TO SKIP")
                text = font_xs.render(label, True, (171, 197, 191))
                rect = text.get_rect(midbottom=(self.width // 2, self.height - 18))
                self._draw_panel(screen, rect.inflate(26, 14), (4, 11, 14, 174), (76, 106, 101, 160))
                screen.blit(text, rect)
        elif self.stage == "powering":
            progress = pygame.Rect(self.width // 2 - 150, self.height - 50, 300, 8)
            pygame.draw.rect(screen, (9, 19, 21), progress, border_radius=4)
            pygame.draw.rect(screen, (95, 174, 148),
                             (progress.x, progress.y, int(progress.w * self.power), progress.h),
                             border_radius=4)
