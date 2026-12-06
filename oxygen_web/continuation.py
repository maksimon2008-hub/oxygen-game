"""Atmosphere and authored-marker story beats for OXYGEN's next two sectors.

This module intentionally creates no solids or gameplay geometry. It only draws
parallax set dressing over the map authored in the Level Editor.
"""
from __future__ import annotations

import math
import random

import pygame


class ContinuationScene:
    SIGNAL = 1
    SURFACE = 2
    TERMINAL_LENGTH = 2.4
    GATE_LENGTH = 3.6

    def __init__(self, width: int, height: int, graphics_mode: str = "detail"):
        self.width, self.height = width, height
        self.graphics_mode = graphics_mode
        self._backgrounds: dict[int, pygame.Surface] = {}
        self._lamp_glow: dict[int, pygame.Surface] = {}
        self._darkness = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        self._darkness.fill((1, 7, 12, 208))
        self._monitor_font = pygame.font.SysFont("consolas", 9, bold=True)
        self._monitor_message = self._monitor_font.render("AWAKENING COMPLETE", True, (110, 233, 202))
        self._fade = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        self._haze = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        self._alarm = pygame.Surface((self.width, 6), pygame.SRCALPHA)
        self._dust = [(random.Random(i + 17).randrange(0, 3600), random.Random(i + 77).randrange(42, 500), i * 0.39)
                      for i in range(32)]

    def draw(self, screen: pygame.Surface, sector: int, camera_x: float, now: float,
             powered: bool = True, player_screen: tuple[int, int] | None = None) -> None:
        if sector not in (self.SIGNAL, self.SURFACE):
            return
        layer = self._backgrounds.get(sector)
        if layer is None:
            layer = self._build(sector)
            self._backgrounds[sector] = layer
        # A cached panorama repeats in camera space at a slow parallax rate,
        # so the set dressing travels with the authored level instead of
        # remaining glued to the viewport.
        offset = int(camera_x * 0.22) % self.width
        screen.blit(layer, (-offset, 0))
        screen.blit(layer, (self.width - offset, 0))
        if sector == self.SIGNAL:
            if not powered:
                # Cached, inexpensive local-light falloff keeps the lab dark
                # without turning the whole display into a brightness filter.
                screen.blit(self._darkness, (0, 0))
                if self.graphics_mode != "performance" and player_screen:
                    glow = self._lamp_glow.get(38)
                    if glow is None:
                        glow = self._make_glow(38)
                        self._lamp_glow[38] = glow
                    screen.blit(glow, (player_screen[0] - glow.get_width() // 2,
                                       player_screen[1] - glow.get_height() // 2))
            else:
                screen.blit(self._monitor_message, (411, 382))
                # Uneven ceiling lamps: a few stay dim or pulse after recovery.
                for i, x in enumerate((120, 402, 744, 1010)):
                    if i == 1:
                        continue
                    flicker = 0.62 + 0.38 * abs(math.sin(now * (8.0 + i) + i))
                    alpha = int((28 if i == 3 else 53) * flicker)
                    glow = self._lamp_glow.get(alpha)
                    if glow is None:
                        glow = self._make_glow(alpha)
                        self._lamp_glow[alpha] = glow
                    screen.blit(glow, (x - glow.get_width() // 2, 92),
                                special_flags=pygame.BLEND_RGBA_ADD)
        if self.graphics_mode != "performance":
            cam = int(camera_x * 0.38)
            if sector == self.SIGNAL:
                # Sparse haze and dust, kept behind the authored foreground.
                self._haze.fill((0, 0, 0, 0))
                pygame.draw.ellipse(self._haze, (35, 126, 128, 13), (-70, 260 + int(math.sin(now * .2) * 5), self.width + 140, 180))
                screen.blit(self._haze, (0, 0))
                for wx, y, phase in self._dust[:12]:
                    x = int((wx - cam + math.sin(now * .27 + phase) * 10) % self.width)
                    yy = int(y + math.sin(now * .35 + phase) * 4)
                    screen.set_at((x, yy), (101, 175, 177))
            else:
                # A few grass tips move gently; all are decoration only.
                for i in range(22):
                    x = (i * 71 - cam) % self.width
                    base = 497 + (i % 3) * 11
                    bend = int(math.sin(now * .8 + i) * 3)
                    pygame.draw.line(screen, (77, 111, 73), (x, base), (x + bend, base - 14 - i % 9), 1)

    def _make_glow(self, alpha: int) -> pygame.Surface:
        radius = max(1, min(self.width, self.height) // 3)
        glow = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        for r in range(radius, 0, -6):
            a = max(0, int(alpha * (1.0 - r / radius) ** 2))
            pygame.draw.circle(glow, (94, 210, 216, a), (radius, radius), r, 7)
        return glow

    def draw_fade(self, screen: pygame.Surface, color: tuple[int, int, int], alpha: int) -> None:
        self._fade.fill((*color, max(0, min(255, int(alpha)))))
        screen.blit(self._fade, (0, 0))

    def draw_alarm(self, screen: pygame.Surface, now: float) -> None:
        self._alarm.fill((220, 57, 48, 65 + int(90 * abs(math.sin(now * 8)))))
        screen.blit(self._alarm, (0, 0))

    @staticmethod
    def draw_platform(screen: pygame.Surface, platform, camera_x: float,
                      camera_y: float, sector: int) -> None:
        """Weather gameplay solids to match the continuation's world art."""
        x = int(platform.x - camera_x)
        y = int(platform.y - camera_y)
        w, h = int(platform.w), int(platform.h)
        if x + w < -20 or x > screen.get_width() + 20 or y + h < -20 or y > screen.get_height() + 20:
            return
        base = (41, 54, 51) if sector == ContinuationScene.SIGNAL else (67, 76, 65)
        edge = (75, 105, 75) if sector == ContinuationScene.SIGNAL else (105, 120, 84)
        pygame.draw.rect(screen, (5, 13, 16), (x, y + 4, w, h), border_radius=3)
        pygame.draw.rect(screen, base, (x, y, w, h), border_radius=3)
        pygame.draw.line(screen, edge, (x + 2, y + 1), (x + w - 3, y + 1), 3)
        pygame.draw.line(screen, (19, 34, 34), (x + 2, y + 6), (x + w - 3, y + 6), 1)
        if h >= 22:
            for dx in range(22, w, 44):
                pygame.draw.line(screen, (31, 45, 43), (x + dx, y + 10), (x + dx, y + h - 4), 1)
            if w > 90:
                pygame.draw.line(screen, (84, 94, 73), (x + 16, y + 14),
                                 (x + min(w - 18, 57), y + 12), 1)

    def _build(self, sector: int) -> pygame.Surface:
        s = pygame.Surface((self.width, self.height))
        if sector == self.SIGNAL:
            s.fill((5, 15, 21))
            for y, color in ((46, (7, 23, 30)), (180, (8, 29, 34)), (365, (6, 20, 27))):
                pygame.draw.rect(s, color, (0, y, self.width, 110))
            # Distant concrete walls, broken windows and ceiling conduits.
            for i in range(10):
                x = i * 145 - 20
                h = 150 + (i * 47) % 120
                pygame.draw.rect(s, (7, 22, 27), (x, 430 - h, 108, h))
                pygame.draw.line(s, (25, 55, 59), (x + 4, 430 - h), (x + 104, 430 - h), 2)
                if i % 2 == 0:
                    pygame.draw.rect(s, (11, 40, 45), (x + 22, 430 - h + 27, 35, 30), 1)
                    pygame.draw.line(s, (13, 35, 40), (x + 22, 430 - h + 27), (x + 57, 430 - h + 57), 1)
            for y in (58, 74, 92):
                pygame.draw.line(s, (31, 59, 63), (0, y), (self.width, y), 3)
            for i in range(5):
                x = 70 + i * 220
                pygame.draw.rect(s, (9, 27, 31), (x, 355, 93, 73), border_radius=4)
                pygame.draw.rect(s, (36, 82, 83), (x, 355, 93, 73), 2, border_radius=4)
                pygame.draw.line(s, (17, 46, 48), (x + 8, 364), (x + 83, 419), 2)
                # Dropped instruments and severed cables under the dead consoles.
                pygame.draw.rect(s, (20, 42, 43), (x + 14, 412, 27, 16), 1)
                pygame.draw.circle(s, (28, 62, 59), (x + 61, 425), 5, 1)
                pygame.draw.lines(s, (24, 55, 55), False,
                                  [(x + 5, 438), (x + 31, 430), (x + 47, 444), (x + 82, 437)], 2)
            # Damp moss clings to seams; roots hang from cracked ceiling joints.
            rng = random.Random(1901)
            for _ in range(92):
                x, y = rng.randrange(self.width), rng.choice((rng.randrange(145, 210), rng.randrange(420, 498)))
                radius = rng.randrange(2, 8)
                pygame.draw.circle(s, rng.choice(((24, 57, 48), (28, 72, 54), (32, 63, 58))),
                                   (x, y), radius)
            for x in (185, 515, 880):
                pygame.draw.lines(s, (30, 66, 49), False,
                                  [(x, 0), (x + 8, 21), (x - 3, 42), (x + 11, 68), (x + 6, 94)], 3)
            for x in (250, 671, 1060):
                pygame.draw.line(s, (35, 67, 69), (x, 0), (x + 8, 82), 3)
                pygame.draw.circle(s, (87, 118, 101), (x + 8, 82), 4, 1)
            # Shallow water picks up cold monitor light along the floor.
            for x, w in ((32, 90), (302, 65), (566, 125), (928, 88)):
                pygame.draw.ellipse(s, (13, 38, 42), (x, 516, w, 9))
                pygame.draw.line(s, (27, 79, 79), (x + 11, 519), (x + w - 19, 519), 1)
            # Amber warning lamps glow as flat, cached decoration.
            for x in (94, 387, 718, 962):
                pygame.draw.circle(s, (115, 48, 34), (x, 123), 7)
                pygame.draw.circle(s, (161, 67, 45), (x, 123), 3)
        else:
            s.fill((61, 81, 87))
            for y, color in ((0, (51, 72, 81)), (120, (77, 96, 96)), (275, (101, 112, 99)), (430, (76, 91, 73))):
                pygame.draw.rect(s, color, (0, y, self.width, 160))
            # Cloud-softened shafts and long abandoned research blocks.
            for i in range(7):
                x = i * 190 - 35
                top = 215 + (i * 29) % 86
                w = 110 + (i * 23) % 65
                pygame.draw.rect(s, (48, 63, 64), (x, top, w, 221))
                pygame.draw.line(s, (108, 117, 103), (x + 5, top), (x + w - 5, top), 3)
                for wx in range(x + 14, x + w - 8, 29):
                    pygame.draw.rect(s, (36, 55, 59), (wx, top + 19, 17, 28), 1)
            for x in (95, 486, 845):
                pygame.draw.line(s, (37, 55, 57), (x, 130), (x, 478), 5)
                pygame.draw.line(s, (57, 75, 73), (x - 26, 169), (x + 26, 169), 3)
                pygame.draw.circle(s, (126, 139, 120), (x, 139), 5)
            # Far industrial access mouth, intentionally distant and non-solid.
            pygame.draw.rect(s, (30, 45, 50), (self.width - 245, 180, 193, 296))
            pygame.draw.rect(s, (86, 108, 105), (self.width - 230, 198, 163, 278), 5)
            pygame.draw.rect(s, (21, 33, 39), (self.width - 208, 221, 119, 255))
            pygame.draw.line(s, (131, 146, 132), (0, 500), (self.width, 500), 2)
            rng = random.Random(201)
            # Low, broken growth sits in the scenery layer and never collides.
            for x in range(0, self.width, 19):
                base = 498 + (x // 19 % 3) * 5
                pygame.draw.line(s, (55, 92, 63), (x, base),
                                 (x + rng.randrange(-8, 8), base - rng.randrange(10, 28)), 2)
            # A corroded service vehicle and a warning post give the open space scale.
            pygame.draw.rect(s, (43, 55, 55), (310, 442, 122, 34), border_radius=8)
            pygame.draw.rect(s, (73, 82, 73), (326, 425, 62, 24), border_radius=5)
            pygame.draw.rect(s, (31, 47, 51), (335, 429, 17, 13), 1)
            for x in (334, 407):
                pygame.draw.circle(s, (24, 34, 37), (x, 478), 10)
                pygame.draw.circle(s, (104, 111, 94), (x, 478), 4)
            pygame.draw.line(s, (87, 75, 58), (704, 411), (704, 487), 4)
            pygame.draw.polygon(s, (120, 94, 60), [(706, 417), (753, 423), (706, 437)])
            pygame.draw.line(s, (173, 139, 82), (714, 424), (741, 428), 2)
            # Narrow trees have grown through the cracked service apron.
            for x, top in ((186, 350), (594, 332), (785, 365)):
                pygame.draw.line(s, (57, 66, 49), (x, 493), (x - 8, top), 8)
                for dx, dy, radius in ((-24, 0, 20), (0, -16, 24), (20, 4, 18), (4, 14, 21)):
                    pygame.draw.circle(s, (53, 91, 61), (x - 8 + dx, top + dy), radius)
        return s
