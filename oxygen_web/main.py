"""OXYGEN — a neon platformer made with Pygame.

Controls:
    A / D or Left / Right : move
    Space / W / Up        : jump (hold for a higher jump)
    Left Shift / X        : air dash (VANTA)
    Space in air           : second jump (ECHO)
    J / C / left mouse     : pulse shot (CIPHER)
    Escape                : pause menu / return to main menu
    R                     : restart current level
    Enter                 : start / continue
"""

from __future__ import annotations

import asyncio
import json
import math
from array import array
import random
import shutil
import sys
from time import perf_counter
from functools import lru_cache
from dataclasses import dataclass
from pathlib import Path

import pygame

from autumn_hills import AutumnHillsScene
from awakening import AwakeningScene
from continuation import ContinuationScene

# -----------------------------------------------------------------------------
# Configuration
# -----------------------------------------------------------------------------
WIDTH, HEIGHT = 1100, 620
TARGET_FPS = 180  # Match high-refresh displays; dt remains capped for stable gameplay.
TITLE = "OXYGEN"

CURRENT_LANGUAGE = "en"
_LOCALIZATION_CACHE: dict[str, str] = {}
_LOCALIZATION_SORTED: tuple[tuple[str, str], ...] = ()

_LOCALIZATION_FRAGMENT_REPLACEMENTS = (
    ("NOT ENOUGH COINS", "НЕДОСТАТОЧНО МОНЕТ"),
    ("MAX LEVEL", "МАКС. УРОВЕНЬ"),
    ("AVAILABLE CURRENCY", "ДОСТУПНЫЕ СРЕДСТВА"),
    ("WALLET", "КОШЕЛЁК"), ("COINS", "МОНЕТЫ"),
    ("SECTOR", "СЕКТОР"), ("LEVEL", "УРОВЕНЬ"),
    ("DEATHS", "СМЕРТИ"), ("SECRETS", "СЕКРЕТЫ"),
    ("TIME", "ВРЕМЯ"), ("COST", "ЦЕНА"),
    ("UNLOCKED", "ОТКРЫТО"), ("LOCKED", "ЗАКРЫТО"),
    ("INSTALLED", "УСТАНОВЛЕНО"), ("PAID", "ВЫПЛАЧЕНО"),
    ("CHECKPOINT // SAVED", "ЧЕКПОИНТ // СОХРАНЕНО"),
    ("EXP ARCHIVE", "АРХИВ EXP"),
    ("EXP CASSETTE", "КАССЕТА EXP"),
    ("RECOVERED", "НАЙДЕНА"),
    ("AUDIO NOT INSTALLED", "АУДИО ПОКА НЕ ДОБАВЛЕНО"),
    ("SIGNAL REQUIRED", "НУЖЕН СИГНАЛ"),
    ("AWAKENS", "ПРОБУЖДАЕТСЯ"), ("DESTROYED", "УНИЧТОЖЕН"),
    ("RETURN TO MAIN MENU", "В ГЛАВНОЕ МЕНЮ"),
    ("CURRENT RUNNER:", "ТЕКУЩИЙ БОЕЦ:"),
    ("TALK TO", "ПОГОВОРИТЬ С"), ("ENTER MOD BAY", "ОТКРЫТЬ МОДУЛЬНУЮ СТАНЦИЮ"),
    ("DEPLOY TO NEXT SECTOR", "ПЕРЕЙТИ В СЛЕДУЮЩИЙ СЕКТОР"),
    ("EXIT SEALED", "ВЫХОД ЗАПЕЧАТАН"), ("DEFEAT", "ПОБЕДИ"),
    ("WAVE", "ВОЛНА"), ("SCRAP YARD", "СВАЛКА"),
    ("SIGNAL RESTORED", "СИГНАЛ ВОССТАНОВЛЕН"),
    ("BUFFER READY", "БУФЕР ГОТОВ"),
    ("CHARGE", "ЗАРЯД"),
    ("NEXT RUN", "СЛЕДУЮЩИЙ ВЫХОД"),
    ("ALREADY INSTALLED", "УЖЕ УСТАНОВЛЕНО"),
    ("MODULES", "МОДУЛЕЙ"),
    ("OPERATIVE", "БОЕЦ"),
    ("SERVICE OXYGEN FILTER", "ОБСЛУЖИТЬ КИСЛОРОДНЫЙ ФИЛЬТР"),
    ("OXYGEN FILTER", "КИСЛОРОДНЫЙ ФИЛЬТР"),
    ("CHOOSE RUNNER AND DEPLOY", "ВЫБРАТЬ БОЙЦА И ВЫЙТИ НА ЗАДАНИЕ"),
    ("OPEN ABILITY MODULES", "ОТКРЫТЬ МОДУЛИ СПОСОБНОСТЕЙ"),
    ("DOUBLE COINS FOR 20 SECONDS", "УДВОЕНИЕ МОНЕТ НА 20 СЕКУНД"),
    ("COINS x2", "МОНЕТЫ x2"),
    ("ACHIEVEMENT UNLOCKED", "ДОСТИЖЕНИЕ ОТКРЫТО"),
    ("FILTER SERVICED", "ФИЛЬТР ОБСЛУЖЕН"),
    ("FILTER NEEDS 8 COINS FOR MAINTENANCE", "ДЛЯ ОБСЛУЖИВАНИЯ ФИЛЬТРА НУЖНО 8 МОНЕТ"),
    ("OXYGEN BUFFER READY", "КИСЛОРОДНЫЙ БУФЕР ГОТОВ"),
    ("OXYGEN BUFFER CHARGED", "КИСЛОРОДНЫЙ БУФЕР ЗАРЯЖЕН"),
    ("NEXT DEPLOYMENT", "СЛЕДУЮЩИЙ ВЫХОД"),
    ("COIN CACHE", "МОНЕТНЫЙ ТАЙНИК"),
    ("COST", "ЦЕНА"),
)

def set_language(language: str) -> None:
    """Load translations once; never rebuild the replacement order while drawing."""
    global CURRENT_LANGUAGE, _LOCALIZATION_CACHE, _LOCALIZATION_SORTED
    CURRENT_LANGUAGE = "ru" if str(language).lower() == "ru" else "en"
    _LOCALIZATION_CACHE = {}
    if CURRENT_LANGUAGE == "ru":
        path = Path(__file__).with_name("locales") / "ru.json"
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                _LOCALIZATION_CACHE = {str(k): str(v) for k, v in loaded.items()}
        except (OSError, json.JSONDecodeError):
            _LOCALIZATION_CACHE = {}
    _LOCALIZATION_SORTED = tuple(
        sorted(_LOCALIZATION_CACHE.items(), key=lambda item: len(item[0]), reverse=True)
    )
    _localize_text.cache_clear()

def localize(value: object) -> str:
    return _localize_text(str(value))

@lru_cache(maxsize=2048)
def _localize_text(text: str) -> str:
    if CURRENT_LANGUAGE != "ru":
        return text
    direct = _LOCALIZATION_CACHE.get(text)
    if direct is not None:
        return direct
    for source, translated in _LOCALIZATION_FRAGMENT_REPLACEMENTS:
        text = text.replace(source, translated)
    # The longer dictionary entries are pre-sorted once when the language changes.
    for source, translated in _LOCALIZATION_SORTED:
        if len(source) >= 7 and source in text:
            text = text.replace(source, translated)
    return text

BG_TOP = (7, 10, 25)
BG_BOTTOM = (15, 20, 43)
WHITE = (235, 248, 255)
MUTED = (133, 157, 183)
CYAN = (63, 245, 226)
CYAN_DARK = (20, 130, 135)
PINK = (255, 70, 150)
YELLOW = (255, 218, 104)
RED = (255, 76, 91)


def make_synth_sfx(duration: float, start_freq: float, end_freq: float,
                   volume: float = 0.35, waveform: str = "sine",
                   noise: float = 0.0, seed: int = 167) -> pygame.mixer.Sound:
    """Build a tiny synthesized SFX in memory (no extra asset downloads)."""
    sample_rate = 22050
    count = max(1, int(sample_rate * duration))
    samples = array("h")
    rng = random.Random(seed)
    phase = 0.0
    for i in range(count):
        t = i / max(1, count - 1)
        frequency = start_freq + (end_freq - start_freq) * t
        phase += (2.0 * math.pi * frequency) / sample_rate
        if waveform == "square":
            tone = 1.0 if math.sin(phase) >= 0 else -1.0
        elif waveform == "triangle":
            tone = (2.0 / math.pi) * math.asin(math.sin(phase))
        elif waveform == "saw":
            tone = 2.0 * ((phase / (2.0 * math.pi)) % 1.0) - 1.0
        else:
            tone = math.sin(phase)
        attack = min(1.0, i / max(1.0, sample_rate * 0.008))
        release = min(1.0, (count - i) / max(1.0, sample_rate * 0.035))
        envelope = attack * release
        sample = (tone + rng.uniform(-1.0, 1.0) * noise) * volume * envelope
        samples.append(int(max(-1.0, min(1.0, sample)) * 32767))
    return pygame.mixer.Sound(buffer=samples.tobytes())

THEMES = [
    {"accent": (62, 242, 224), "accent2": (255, 79, 161), "sky": (8, 17, 36)},
    {"accent": (174, 111, 255), "accent2": (63, 222, 255), "sky": (18, 11, 39)},
    {"accent": (255, 185, 76), "accent2": (255, 76, 132), "sky": (30, 13, 28)},
    {"accent": (166, 255, 84), "accent2": (59, 225, 180), "sky": (10, 26, 28)},
    {"accent": (255, 91, 91), "accent2": (255, 194, 79), "sky": (29, 9, 24)},
    {"accent": (68, 190, 255), "accent2": (162, 112, 255), "sky": (5, 19, 39)},
    {"accent": (255, 92, 194), "accent2": (91, 230, 255), "sky": (26, 8, 35)},
    {"accent": (118, 255, 144), "accent2": (255, 196, 88), "sky": (6, 27, 27)},
    {"accent": (255, 129, 74), "accent2": (174, 120, 255), "sky": (31, 13, 20)},
    {"accent": (232, 245, 255), "accent2": (95, 120, 255), "sky": (7, 10, 31)},
    {"accent": (165, 255, 99), "accent2": (98, 217, 232), "sky": (5, 13, 22)},
]


CHARACTERS = {
    "runner": {
        "name": "VANTA",
        "role": "THE RUNNER",
        "ability": "AIR DASH",
        "description": "Burst through danger. Fast, sharp, unstoppable.",
        "accent": (73, 247, 226),
        "accent2": (255, 76, 153),
        "hint": "SHIFT / X  DASH",
    },
    "jumper": {
        "name": "ECHO",
        "role": "THE PHASER",
        "ability": "DOUBLE JUMP",
        "description": "Jump again in mid-air to reach higher routes.",
        "accent": (177, 118, 255),
        "accent2": (90, 225, 255),
        "hint": "SPACE  DOUBLE JUMP",
    },
    "shooter": {
        "name": "CIPHER",
        "role": "THE GUNNER",
        "ability": "PULSE SHOT",
        "description": "Fire energy bolts to destroy enemies from range.",
        "accent": (255, 191, 82),
        "accent2": (255, 86, 125),
        "hint": "J / C / LMB  SHOOT",
    },
    "flyer": {
        "name": "AERIS",
        "role": "THE ASCENDED",
        "ability": "FLIGHT + BLAST",
        "description": "Take to the air and fire rapid energy bolts.",
        "accent": (112, 190, 255),
        "accent2": (190, 245, 255),
        "hint": "HOLD SPACE  FLY  //  J  SHOOT",
    },
}
CHARACTER_IDS = tuple(CHARACTERS.keys())

RADIO_TRANSMISSIONS = [
    "RADIO // ...IF ANYONE HEARS THIS, DO NOT ANSWER THE SECOND SIGNAL.",
    "UNKNOWN VOICE // THE SHELTER IS NOT THE ONLY PLACE STILL LIT.",
    "STATIC // 167 IS NOT A FREQUENCY. REPEAT: NOT A FREQUENCY.",
    "DISTANT TRANSMISSION // WE COUNTED SIX. THERE WERE SEVEN.",
    "RADIO // CARRIER LOST. SOMETHING IS LISTENING."
]


ACHIEVEMENTS = [
    ("first_blood", "FIRST CONTACT", "Defeat your first enemy."),
    ("coin_runner", "COIN RUNNER", "Earn 50 coins from all sources."),
    ("hidden_paths", "OFF THE MAP", "Discover a secret room."),
    ("wall_dancer", "WALL DANCER", "Perform 10 wall jumps."),
    ("machine_breaker", "MACHINE BREAKER", "Defeat 25 enemies."),
    ("core_down", "CORE DOWN", "Defeat THE CORE in sector 05."),
    ("signal_complete", "OXYGEN RESTORED", "Complete all ten sectors."),
    ("contract_runner", "GOOD NEIGHBOR", "Complete a safehouse contract."),
    ("warden_down", "WARDEN FALLEN", "Defeat the OXYGEN WARDEN in sector 10."),
    ("perfect_signal", "PERFECT FREQUENCY", "Earn an S rank in five sectors."),
]

SKILL_NODES = [
    ("wall_mastery", "WALL MASTERY", 35, "Grip walls longer and leap farther."),
    ("coin_echo", "COIN ECHO", 30, "Attract nearby coins from a short distance."),
    ("signal_shield", "SIGNAL SHIELD", 50, "Increase maximum health from 3 to 4."),
    ("air_overdrive", "AIR OVERDRIVE", 45, "Improve airborne steering and momentum."),
]

QUESTS = [
    {"id": "engineer_hunt", "npc": "ENGINEER RHEA", "role": "FIELD TECHNICIAN",
     "title": "CLEAR THE PERIMETER", "metric": "kills", "target": 20,
     "reward": 70, "brief": "The old sentries are still active. Disable twenty hostile machines."},
    {"id": "archivist_memory", "npc": "QUARTERMASTER NOX", "role": "SUPPLY KEEPER",
     "title": "SALVAGE THE GRID", "metric": "coins_collected", "target": 35,
     "reward": 65, "brief": "Recover thirty-five coin charges from the ruins. We need power for the shelter."},
    {"id": "drifter_secrets", "npc": "THE DRIFTER", "role": "TUNNEL RUNNER",
     "title": "OFF THE MAP", "metric": "secrets", "target": 3,
     "reward": 80, "brief": "Find three hidden rooms. I marked their echoes, not their doors."},
    {"id": "restore_lights", "npc": "MARA", "role": "SHELTER ELECTRICIAN",
     "title": "BRING BACK THE LIGHTS", "metric": "kills", "target": 12,
     "reward": 55, "brief": "The backup grid is almost dead. Clear twelve machines and I can reroute power to the lamps."},
]


ABILITY_MODS = {
    "runner": [
        ("phase_burn", "PHASE BURN", 45, "Dash hits deal extra damage to the Core."),
        ("long_dash", "AFTERIMAGE DRIVE", 55, "Dash lasts longer and recharges faster."),
    ],
    "jumper": [
        ("third_step", "THIRD PULSE", 55, "Unlock one extra mid-air jump."),
        ("shock_stomp", "SHOCK LANDING", 50, "Stomps deal +1 damage to enemies."),
    ],
    "shooter": [
        ("piercing_rounds", "PIERCING ROUNDS", 60, "Shots can pass through one enemy."),
        ("quick_charge", "QUICK CHARGE", 55, "Reduce shot cooldown from 1.3s to 0.95s."),
    ],
    "flyer": [
        ("ion_wings", "ION WINGS", 60, "Increase flight fuel capacity by 35%."),
        ("starfall", "STARFALL CORE", 70, "Energy shots deal extra damage to the Core."),
    ],
}

@dataclass
class Platform:
    x: int
    y: int
    w: int
    h: int

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(self.x, self.y, self.w, self.h)


@dataclass
class MovingPlatform:
    x: float
    y: float
    w: int
    h: int
    axis: str
    travel: float
    speed: float
    phase: float = 0.0
    origin_x: float = 0.0
    origin_y: float = 0.0
    delta_x: float = 0.0
    delta_y: float = 0.0

    prev_x: float = 0.0
    prev_y: float = 0.0

    def __post_init__(self) -> None:
        self.origin_x = float(self.x)
        self.origin_y = float(self.y)
        self.prev_x = float(self.x)
        self.prev_y = float(self.y)

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(round(self.x), round(self.y), self.w, self.h)

    @property
    def previous_rect(self) -> pygame.Rect:
        return pygame.Rect(round(self.prev_x), round(self.prev_y), self.w, self.h)

    def update(self, elapsed: float) -> None:
        old_x, old_y = self.x, self.y
        self.prev_x, self.prev_y = old_x, old_y
        offset = math.sin(elapsed * self.speed + self.phase) * self.travel
        if self.axis == "vertical":
            self.x, self.y = self.origin_x, self.origin_y + offset
        else:
            self.x, self.y = self.origin_x + offset, self.origin_y
        self.delta_x = self.x - old_x
        self.delta_y = self.y - old_y


@dataclass
class BreakawayPlatform:
    """A temporary bridge that warns, collapses, then rebuilds itself."""
    x: int
    y: int
    w: int
    h: int = 18
    warning_time: float = 0.92
    restore_time: float = 2.75
    state: str = "ready"
    timer: float = 0.0

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(self.x, self.y, self.w, self.h)

    @property
    def solid(self) -> bool:
        return self.state in ("ready", "warning")

    def trigger(self) -> None:
        if self.state == "ready":
            self.state = "warning"
            self.timer = self.warning_time

    def update(self, dt: float) -> None:
        if self.state == "warning":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "broken"
                self.timer = self.restore_time
        elif self.state == "broken":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "restoring"
                self.timer = 0.36
        elif self.state == "restoring":
            self.timer -= dt
            if self.timer <= 0:
                self.state = "ready"
                self.timer = 0.0


@dataclass
class LaserBarrier:
    """A timed laser gate with a visible warning and a genuine safe window."""
    x: int
    y: int
    w: int
    h: int
    period: float = 2.8
    phase_offset: float = 0.0
    state: str = "warning"

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(self.x, self.y, self.w, self.h)

    @property
    def active(self) -> bool:
        return self.state == "active"

    def update(self, elapsed: float) -> None:
        phase = (elapsed + self.phase_offset) % max(0.5, self.period)
        warning = 0.42
        active = min(1.22, max(0.72, self.period * 0.43))
        if phase < warning:
            self.state = "warning"
        elif phase < warning + active:
            self.state = "active"
        else:
            self.state = "safe"


@dataclass
class SawHazard:
    """A lethal rotating blade: fixed to the floor or hung as a pendulum."""
    x: float
    y: float
    radius: int = 26
    kind: str = "fixed"
    length: float = 0.0
    swing: float = 0.52
    speed: float = 1.25
    phase: float = 0.0
    center_x: float = 0.0
    center_y: float = 0.0
    angle: float = 0.0
    rotation: float = 0.0

    def __post_init__(self) -> None:
        if self.kind == "swing":
            self.angle = math.sin(self.phase) * self.swing
            self.center_x = self.x + math.sin(self.angle) * self.length
            self.center_y = self.y + math.cos(self.angle) * self.length
        else:
            self.center_x, self.center_y = self.x, self.y

    def update(self, elapsed: float) -> None:
        self.rotation = elapsed * 8.5 + self.phase * 3.0
        if self.kind == "swing":
            self.angle = math.sin(elapsed * self.speed + self.phase) * self.swing
            self.center_x = self.x + math.sin(self.angle) * self.length
            self.center_y = self.y + math.cos(self.angle) * self.length

    @property
    def rect(self) -> pygame.Rect:
        diameter = self.radius * 2
        return pygame.Rect(round(self.center_x - self.radius),
                           round(self.center_y - self.radius), diameter, diameter)

    def collides(self, target: pygame.Rect) -> bool:
        closest_x = max(target.left, min(self.center_x, target.right))
        closest_y = max(target.top, min(self.center_y, target.bottom))
        dx, dy = self.center_x - closest_x, self.center_y - closest_y
        hit_radius = max(13, self.radius - 4)
        return dx * dx + dy * dy <= hit_radius * hit_radius


@dataclass
class Coin:
    x: float
    y: float
    phase: float = 0.0
    collected: bool = False


@dataclass
class Drone:
    x: float
    y: float
    left: float
    right: float
    speed: float = 105.0
    direction: int = 1
    phase: float = 0.0
    alive: bool = True
    hp: int = 3
    alert: float = 0.0
    tracks_player: bool = True

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(int(self.x - 19), int(self.y - 15), 38, 30)

    def update(self, dt: float, solids: list[pygame.Rect] | None = None,
               target_x: float | None = None, target_y: float | None = None) -> None:
        if not self.alive:
            return
        self.phase += dt * 5.0
        old_x = self.x
        can_track = False
        # Only hunter-class drones react to the runner. The rest keep their
        # patrol route even when the player passes nearby.
        if self.tracks_player and target_x is not None and target_y is not None:
            dx, dy = target_x - self.x, target_y - self.y
            distance = math.hypot(dx, dy)
            line_blocked = bool(
                solids and any(solid.clipline((round(self.x), round(self.y)),
                                              (round(target_x), round(target_y)))
                               for solid in solids)
            )
            can_track = distance < 340 and abs(dy) < 185 and not line_blocked

        if can_track:
            self.alert = min(1.0, self.alert + dt * 3.2)
            if abs(target_x - self.x) > 10:
                self.direction = 1 if target_x > self.x else -1
            move_speed = self.speed * (1.0 + 0.38 * self.alert)
        else:
            self.alert = max(0.0, self.alert - dt * 1.8)
            move_speed = self.speed

        self.x += move_speed * self.direction * dt
        if self.x < self.left:
            self.x = self.left
            self.direction = 1
        elif self.x > self.right:
            self.x = self.right
            self.direction = -1
        if solids:
            candidate = self.rect
            if any(candidate.colliderect(solid) for solid in solids):
                self.x = old_x
                self.direction *= -1
                self.alert = min(self.alert, 0.35)


@dataclass
class Seeker:
    """A roaming hunter orb that homes in on the player at close range."""
    x: float
    y: float
    left: float
    right: float
    speed: float = 112.0
    phase: float = 0.0
    alive: bool = True
    vx: float = 0.0
    vy: float = 0.0
    hp: int = 3

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(int(self.x - 16), int(self.y - 16), 32, 32)

    def update(self, dt: float, target_x: float, target_y: float,
               solids: list[pygame.Rect] | None = None) -> None:
        if not self.alive:
            return
        self.phase += dt * 3.2
        dx = target_x - self.x
        dy = (target_y + 20) - self.y
        distance = math.hypot(dx, dy)
        # Hunters only home in when a clear corridor exists. They patrol instead
        # of phasing through walls when the player is on the other side.
        line_blocked = False
        if solids and distance < 390:
            line_blocked = any(solid.clipline((round(self.x), round(self.y)),
                                              (round(target_x), round(target_y + 20)))
                               for solid in solids)

        if distance < 390 and distance > 1 and not line_blocked:
            desired_vx = dx / distance * self.speed
            desired_vy = dy / distance * self.speed * 0.78
            blend = min(1.0, dt * 2.6)
            self.vx += (desired_vx - self.vx) * blend
            self.vy += (desired_vy - self.vy) * blend
        else:
            midpoint = (self.left + self.right) * 0.5
            amplitude = max(12.0, (self.right - self.left) * 0.42)
            desired_x = midpoint + math.sin(self.phase * 0.48) * amplitude
            desired_y = 255.0 + math.sin(self.phase * 1.7) * 34.0
            self.vx += (max(-self.speed * 0.55, min(self.speed * 0.55,
                            (desired_x - self.x) * 1.4)) - self.vx) * min(1.0, dt * 2.0)
            self.vy += ((desired_y - self.y) * 2.0 - self.vy * 1.8) * min(1.0, dt)

        next_x = max(self.left, min(self.right, self.x + self.vx * dt))
        next_y = max(135.0, min(440.0, self.y + self.vy * dt))
        if solids:
            test_x = pygame.Rect(round(next_x - 16), round(self.y - 16), 32, 32)
            if any(test_x.colliderect(solid) for solid in solids):
                self.vx *= -0.35
            else:
                self.x = next_x
            test_y = pygame.Rect(round(self.x - 16), round(next_y - 16), 32, 32)
            if any(test_y.colliderect(solid) for solid in solids):
                self.vy *= -0.35
            else:
                self.y = next_y
        else:
            self.x, self.y = next_x, next_y


@dataclass
class Spider:
    """A vertical wall-crawler that patrols between two heights."""
    x: float
    y: float
    top: float
    bottom: float
    speed: float = 82.0
    phase: float = 0.0
    alive: bool = True
    hp: int = 3

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(int(self.x - 16), int(self.y - 13), 32, 26)

    def update(self, dt: float, solids: list[pygame.Rect] | None = None) -> None:
        if not self.alive:
            return
        previous_y = self.y
        self.phase += dt * 2.0
        midpoint = (self.top + self.bottom) * 0.5
        amplitude = max(0.0, (self.bottom - self.top) * 0.5)
        candidate_y = midpoint + math.sin(self.phase) * amplitude
        if solids:
            current_rect = self.rect
            candidate_rect = pygame.Rect(int(self.x - 16), int(candidate_y - 13), 32, 26)
            # A crawler may touch the wall it is attached to, but it cannot
            # enter a *new* solid tile while moving along the surface.
            entered_solid = any(candidate_rect.colliderect(solid)
                                and not current_rect.colliderect(solid)
                                for solid in solids)
            if entered_solid:
                self.phase = math.pi - self.phase
                candidate_y = previous_y
        self.y = candidate_y


@dataclass
class Turret:
    """A stationary sentry that periodically fires an aimed energy bolt."""
    x: float
    y: float
    cooldown: float = 1.1
    alive: bool = True
    hp: int = 3
    phase: float = 0.0

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(int(self.x - 18), int(self.y - 20), 36, 40)

    def update(self, dt: float, target_x: float, target_y: float,
               solids: list[pygame.Rect] | None = None) -> Projectile | None:
        if not self.alive:
            return None
        self.phase += dt * 2.5
        self.cooldown -= dt
        dx, dy = target_x - self.x, target_y - self.y
        distance = math.hypot(dx, dy)
        line_blocked = bool(solids and any(
            solid.clipline((round(self.x), round(self.y)),
                           (round(target_x), round(target_y))) for solid in solids))
        if self.cooldown <= 0 and 40 < distance < 760 and not line_blocked:
            self.cooldown = 2.0
            speed = 360.0
            return Projectile(self.x, self.y, dx / distance * speed,
                              dy / distance * speed, (255, 105, 125),
                              damage=1, life=2.6, radius=7)
        if self.cooldown <= 0 and line_blocked:
            self.cooldown = 0.25
        return None


@dataclass
class Projectile:
    x: float
    y: float
    vx: float
    vy: float
    color: tuple[int, int, int]
    damage: int = 1
    life: float = 1.65
    alive: bool = True
    radius: int = 6
    pierce: int = 0
    last_hit_target: int = 0

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(int(self.x - self.radius), int(self.y - self.radius),
                           self.radius * 2, self.radius * 2)

    def update(self, dt: float) -> None:
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.life -= dt
        if self.life <= 0:
            self.alive = False


class Boss:
    """A configurable multi-phase boss with telegraphed attacks."""
    def __init__(self, variant="core", x=4130.0, base_y=242.0,
                 left=3990.0, right=4250.0, hp=36, name="THE CORE"):
        self.variant = variant
        self.name = name
        self.x = float(x)
        self.base_y = float(base_y)
        self.y = self.base_y
        self.left = float(left)
        self.right = float(right)
        self.hp = int(hp)
        self.max_hp = int(hp)
        self.active = False
        self.defeated = False
        self.phase = 0.0
        self.invuln = 0.0
        self.flash = 0.0
        self.state = "idle"
        self.state_timer = 0.0
        self.attack_timer = 1.5
        self.attack_count = 0
        self.charge_vx = 0.0
        self.shots: list[Projectile] = []

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(int(self.x - 48), int(self.y - 52), 96, 104)

    def take_hit(self, damage: int = 1) -> bool:
        if self.defeated or self.invuln > 0:
            return False
        self.hp = max(0, self.hp - damage)
        self.invuln = 0.16
        self.flash = 0.16
        if self.hp <= 0:
            self.defeated = True
            self.state = "defeated"
            self.shots.clear()
            return True
        return False

    def update(self, dt: float, target_x: float, target_y: float) -> None:
        if not self.active or self.defeated:
            return
        self.phase += dt
        self.invuln = max(0.0, self.invuln - dt)
        self.flash = max(0.0, self.flash - dt)
        self.y = self.base_y + math.sin(self.phase * 2.3) * 8
        phase_two = self.hp <= self.max_hp // 2

        if self.state == "idle":
            self.attack_timer -= dt
            drift = math.sin(self.phase * 0.8) * (42 if not phase_two else 60)
            self.x += drift * dt
            self.x = max(self.left, min(self.right, self.x))
            if self.attack_timer <= 0:
                self.attack_count += 1
                slam_interval = 4 if self.variant == "warden" else 3
                if phase_two and self.attack_count % slam_interval == 0:
                    self.state = "windup_slam"
                    self.state_timer = 0.76 if self.variant == "warden" else 0.68
                else:
                    distance = abs(target_x - self.x)
                    self.state = "windup_charge" if distance < 245 else "windup_volley"
                    self.state_timer = 0.62 if not phase_two else 0.43
        elif self.state.startswith("windup"):
            self.state_timer -= dt
            if self.state_timer <= 0:
                if self.state == "windup_charge":
                    self.state = "charge"
                    direction = 1 if target_x >= self.x else -1
                    self.charge_vx = direction * (560 if not phase_two else 760)
                    self.state_timer = 0.43 if not phase_two else 0.52
                elif self.state == "windup_slam":
                    self.fire_ground_pulse()
                    self.state = "recover"
                    self.state_timer = 0.92
                else:
                    self.fire_volley(target_x, target_y, phase_two)
                    self.state = "recover"
                    self.state_timer = 0.72 if not phase_two else 0.48
        elif self.state == "charge":
            self.x += self.charge_vx * dt
            if self.x < self.left or self.x > self.right:
                self.x = max(self.left, min(self.right, self.x))
                self.charge_vx *= -0.35
            self.state_timer -= dt
            if self.state_timer <= 0:
                self.state = "recover"
                self.state_timer = 0.55
        elif self.state == "recover":
            self.state_timer -= dt
            if self.state_timer <= 0:
                self.state = "idle"
                self.attack_timer = 0.95 if not phase_two else 0.48

        for shot in self.shots:
            shot.update(dt)
        self.shots = [shot for shot in self.shots if shot.alive]

    def fire_volley(self, target_x: float, target_y: float, phase_two: bool) -> None:
        dx = target_x - self.x
        dy = target_y - (self.y - 8)
        base_angle = math.atan2(dy, dx)
        speed = 350 if not phase_two else 420
        spread = (-0.22, 0.0, 0.22) if not phase_two else (-0.30, -0.10, 0.10, 0.30)
        for angle_offset in spread:
            angle = base_angle + angle_offset
            shot_color = (255, 75, 116) if self.variant == "core" else (91, 225, 255) if self.variant == "warden" else (255, 205, 91)
            self.shots.append(Projectile(
                self.x, self.y - 8, math.cos(angle) * speed,
                math.sin(angle) * speed, shot_color, damage=1,
                life=2.4, radius=8))

    def fire_ground_pulse(self) -> None:
        """Send two readable floor-level waves outward; the player can jump them."""
        color = ((255, 88, 88) if self.variant == "core"
                 else (255, 190, 89) if self.variant == "arena"
                 else (91, 225, 255))
        ground_y = 482 if self.variant == "arena" else 457
        speed = 355 if self.variant == "warden" else 330
        for direction in (-1, 1):
            self.shots.append(Projectile(
                self.x + direction * 28, ground_y, direction * speed, 0.0,
                color, damage=1, life=2.7, radius=10
            ))


class OxygenWarden(Boss):
    """Final sector boss: a suspended signal guardian with a denser volley."""
    def __init__(self, world_width: int):
        super().__init__(variant="warden", x=world_width - 455, base_y=190,
                         left=world_width - 665, right=world_width - 285,
                         hp=72, name="OXYGEN WARDEN")
        self.attack_timer = 1.25

    def fire_volley(self, target_x: float, target_y: float, phase_two: bool) -> None:
        dx = target_x - self.x
        dy = target_y - (self.y + 4)
        angle = math.atan2(dy, dx)
        speed = 390 if not phase_two else 485
        offsets = (-0.48, -0.24, 0.0, 0.24, 0.48) if not phase_two else (-0.65, -0.43, -0.22, 0.0, 0.22, 0.43, 0.65)
        for offset in offsets:
            a = angle + offset
            self.shots.append(Projectile(
                self.x, self.y + 4, math.cos(a) * speed, math.sin(a) * speed,
                (91, 225, 255), damage=1, life=2.8, radius=8))


@dataclass
class HealingCrystal:
    x: float
    y: float
    phase: float = 0.0

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(round(self.x - 13), round(self.y - 13), 26, 26)

    def update(self, dt: float) -> None:
        self.phase += dt * 2.2

    def draw(self, surface: pygame.Surface, camera_x: float, camera_y: float = 0.0) -> None:
        sx = int(self.x - camera_x)
        sy = int(self.y + math.sin(self.phase) * 5 - camera_y)
        if sx < -40 or sx > WIDTH + 40:
            return
        glow = pygame.Surface((64, 64), pygame.SRCALPHA)
        pygame.draw.circle(glow, (62, 242, 224, 35), (32, 32), 28)
        surface.blit(glow, (sx - 32, sy - 32))
        pygame.draw.polygon(surface, (54, 246, 220),
                            [(sx, sy - 15), (sx + 11, sy), (sx, sy + 15), (sx - 11, sy)])
        pygame.draw.polygon(surface, (205, 255, 250),
                            [(sx, sy - 9), (sx + 5, sy), (sx, sy + 9), (sx - 5, sy)])
        pygame.draw.circle(surface, WHITE, (sx, sy), 3)


@dataclass
class CoinDoubler:
    x: float
    y: float
    phase: float = 0.0
    collected: bool = False

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(round(self.x - 15), round(self.y - 15), 30, 30)

    def update(self, dt: float) -> None:
        self.phase += dt * 3.0

    def draw(self, surface: pygame.Surface, camera_x: float, camera_y: float = 0.0) -> None:
        sx, sy = int(self.x - camera_x), int(self.y + math.sin(self.phase) * 5 - camera_y)
        if sx < -45 or sx > WIDTH + 45:
            return
        draw_glow(surface, sx, sy, (255, 207, 93), 36)
        pygame.draw.polygon(surface, (255, 192, 70),
                            [(sx, sy - 17), (sx + 15, sy), (sx, sy + 17), (sx - 15, sy)])
        pygame.draw.polygon(surface, (255, 248, 205),
                            [(sx, sy - 9), (sx + 7, sy), (sx, sy + 9), (sx - 7, sy)])
        draw_text(surface, pygame.font.SysFont("consolas", 12, bold=True), "x2",
                  (13, 26, 45), (sx, sy - 7), center=True, shadow=False)


class SafehouseWorld:
    """Small collision map for the refuge, including the elevated filter route."""
    width = WIDTH
    index = 0
    wall_jump_enabled = False

    def __init__(self):
        # Shared player physics checks this collection after hard landings.
        # The refuge has no launch pads, so expose an empty collection here.
        self.launch_pads = []
        self.solids = [
            pygame.Rect(25, 500, 1050, 50),
            pygame.Rect(25, 72, 18, 428),
            pygame.Rect(1057, 72, 18, 428),
            # Compact maintenance lift route stays left of the MOD BAY.
            pygame.Rect(330, 425, 120, 14),
            pygame.Rect(405, 345, 120, 14),
            pygame.Rect(480, 265, 120, 14),
            pygame.Rect(485, 185, 210, 16),
            pygame.Rect(43, 72, 1014, 12),
        ]


@dataclass
class Checkpoint:
    x: int
    y: int
    active: bool = False

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(self.x - 12, self.y - 58, 24, 58)


class Particle:
    def __init__(self, x: float, y: float, color: tuple[int, int, int],
                 vx: float, vy: float, life: float, size: float = 3.0):
        self.x, self.y = x, y
        self.vx, self.vy = vx, vy
        self.life = life
        self.max_life = life
        self.color = color
        self.size = size

    def update(self, dt: float) -> bool:
        self.life -= dt
        self.x += self.vx * dt
        self.y += self.vy * dt
        self.vy += 260 * dt
        self.vx *= 0.985
        return self.life > 0

    def draw(self, surface: pygame.Surface, camera_x: float, camera_y: float = 0.0) -> None:
        k = max(0.0, self.life / self.max_life)
        r = max(1, int(self.size * k))
        pygame.draw.circle(surface, self.color,
                           (int(self.x - camera_x), int(self.y - camera_y)), r)


# -----------------------------------------------------------------------------
# Level data — all geometry is generated from these simple coordinates.
# -----------------------------------------------------------------------------
LEVELS = [
    {
        "name": "AWAKENING",
        "subtitle": "SUBJECT 001 // VANTA",
        "width": 3600,
        "top_bound": 0,
        "camera_top": 0,
        "camera_bottom": 0,
        "fall_limit": 880,
        "spawn": (620, 505),
        "wall_jump": False,
        "walk_only": True,
        "no_cassettes": True,
        "rooms": ((0, 3600, 0, 548, "AWAKENING LAB"),),
        "platforms": [[0, 548, 3600, 72]],
        "moving_platforms": [],
        "pit_floors": [],
        "breakaway_platforms": [],
        "launch_pads": [],
        "lasers": [],
        "coins": [],
        "drones": [],
        "seekers": [],
        "spiders": [],
        "turrets": [],
        "saws": [],
        "spikes": [],
        "checkpoints": [],
        "secrets": [],
        "exit": (3492, 466),
    },
    {
        "name": "LAST SIGNAL",
        "subtitle": "ARCHIVE // RESTORE THE NAVIGATION MODULE",
        "width": 3900,
        "spawn": (80, 410),
        "platforms": [
            (0, 475, 400, 100), (520, 475, 440, 100),
            (1080, 475, 480, 100), (1700, 475, 420, 100),
            (2250, 475, 470, 100), (2870, 475, 1030, 100),
            (220, 385, 150, 18), (455, 315, 150, 18),
            (745, 370, 155, 18), (1030, 305, 150, 18),
            (1260, 370, 155, 18), (1515, 305, 160, 18),
            (1840, 375, 155, 18), (2070, 310, 155, 18),
            (2390, 370, 155, 18), (2650, 305, 150, 18),
            (2990, 380, 160, 18), (3235, 315, 170, 18),
            (3500, 375, 155, 18),
        ],
        "coins": [
            (255, 347), (490, 277), (785, 332), (1065, 267),
            (1300, 332), (1555, 267), (1880, 337), (2110, 272),
            (2430, 332), (2690, 267), (3030, 342), (3275, 277),
            (3540, 337), (580, 425), (1150, 425), (1770, 425),
            (2300, 425), (2920, 425), (3650, 425),
        ],
        "drones": [(820, 340, 750, 895), (1380, 435, 1120, 1540),
                   (1940, 340, 1830, 2040), (2480, 340, 2380, 2570),
                   (3330, 285, 3250, 3390)],
        "spikes": [(650, 452, 70), (1320, 452, 70), (3020, 452, 72)],
        "checkpoints": [(1330, 475), (2650, 475)],
        "exit": (3770, 393),
    },
    {
        "name": "THE SURFACE",
        "subtitle": "ONE MORE STEP INTO THE UNKNOWN",
        "width": 4350,
        "spawn": (80, 410),
        "platforms": [
            (0, 475, 480, 100), (620, 475, 440, 100),
            (1210, 475, 410, 100), (1760, 475, 470, 100),
            (2390, 475, 390, 100), (2920, 475, 460, 100),
            (3520, 475, 830, 100),
            (280, 390, 160, 18), (545, 315, 155, 18),
            (810, 370, 155, 18), (1080, 300, 155, 18),
            (1350, 365, 160, 18), (1580, 300, 155, 18),
            (1900, 375, 150, 18), (2150, 305, 155, 18),
            (2500, 370, 155, 18), (2740, 300, 155, 18),
            (3040, 375, 160, 18), (3290, 305, 155, 18),
            (3650, 370, 165, 18), (3910, 300, 165, 18),
            (4160, 375, 145, 18),
        ],
        "coins": [
            (315, 352), (580, 277), (845, 332), (1115, 262),
            (1395, 327), (1620, 262), (1940, 337), (2190, 267),
            (2540, 332), (2780, 262), (3080, 337), (3330, 267),
            (3690, 332), (3950, 262), (4200, 337),
            (100, 425), (710, 425), (1300, 425), (1830, 425),
            (2450, 425), (3000, 425), (3590, 425), (4280, 425),
        ],
        "drones": [(900, 340, 820, 955), (1450, 335, 1340, 1550),
                   (2020, 340, 1900, 2110), (2600, 335, 2500, 2700),
                   (3190, 340, 3090, 3290), (3990, 265, 3900, 4060)],
        "spikes": [(700, 452, 70), (1400, 452, 72),
                   (3060, 452, 72), (4050, 452, 70)],
        "checkpoints": [(1480, 475), (2960, 475)],
        "exit": (4265, 393),
    },
    {
        "name": "THE HOLLOW ENGINE",
        "subtitle": "SOMETHING IS STILL BREATHING",
        "width": 4050,
        "spawn": (80, 410),
        "platforms": [
            (0, 475, 430, 100), (565, 475, 415, 100),
            (1115, 475, 460, 100), (1710, 475, 430, 100),
            (2275, 475, 470, 100), (2890, 475, 390, 100),
            (3415, 475, 635, 100),
            (180, 385, 155, 18), (415, 315, 150, 18),
            (690, 365, 155, 18), (950, 300, 155, 18),
            (1245, 370, 155, 18), (1490, 305, 160, 18),
            (1815, 375, 155, 18), (2070, 305, 155, 18),
            (2395, 365, 155, 18), (2660, 300, 155, 18),
            (3020, 375, 155, 18), (3260, 305, 155, 18),
            (3590, 370, 160, 18), (3840, 305, 155, 18),
        ],
        "coins": [
            (220, 347), (455, 277), (730, 327), (990, 262),
            (1285, 332), (1535, 267), (1855, 337), (2110, 267),
            (2435, 327), (2700, 262), (3060, 337), (3300, 267),
            (3635, 332), (3885, 267), (100, 425), (620, 425),
            (1170, 425), (1760, 425), (2320, 425), (2940, 425),
            (3470, 425), (3980, 425),
        ],
        "drones": [(760, 335, 700, 860), (1330, 435, 1180, 1500),
                   (1985, 340, 1880, 2070), (2500, 335, 2420, 2610),
                   (3150, 340, 3030, 3220), (3750, 275, 3670, 3890)],
        "seekers": [(1040, 220, 940, 1130), (2220, 205, 2110, 2340),
                    (3380, 220, 3290, 3500)],
        "spikes": [(700, 452, 70), (1280, 452, 70), (3020, 452, 70)],
        "checkpoints": [(1380, 475), (2750, 475)],
        "exit": (3960, 393),
    },
    {
        "name": "BLACK SUN",
        "subtitle": "THE LAST LIGHT FIGHTS BACK",
        "width": 4550,
        "spawn": (80, 410),
        "platforms": [
            (0, 475, 470, 100), (620, 475, 400, 100),
            (1160, 475, 430, 100), (1730, 475, 420, 100),
            (2290, 475, 420, 100), (2860, 475, 410, 100),
            (3410, 475, 410, 100), (3960, 475, 590, 100),
            (250, 385, 155, 18), (500, 310, 155, 18),
            (760, 365, 155, 18), (1010, 295, 155, 18),
            (1290, 360, 155, 18), (1530, 295, 155, 18),
            (1850, 365, 155, 18), (2100, 295, 155, 18),
            (2410, 365, 155, 18), (2660, 295, 155, 18),
            (2980, 365, 155, 18), (3230, 295, 155, 18),
            (3525, 365, 155, 18), (3770, 295, 155, 18),
            (4080, 365, 155, 18), (4320, 300, 155, 18),
        ],
        "coins": [
            (290, 347), (540, 272), (800, 327), (1050, 257),
            (1330, 322), (1570, 257), (1890, 327), (2140, 257),
            (2450, 327), (2700, 257), (3020, 327), (3270, 257),
            (3565, 327), (3810, 257), (4120, 327), (4360, 262),
            (100, 425), (680, 425), (1220, 425), (1790, 425),
            (2350, 425), (2920, 425), (3470, 425), (4020, 425),
            (4470, 425),
        ],
        "drones": [(850, 335, 780, 940), (1410, 335, 1320, 1510),
                   (1960, 335, 1880, 2070), (2520, 335, 2430, 2650),
                   (3090, 335, 3000, 3200), (3650, 335, 3550, 3760),
                   (4210, 270, 4130, 4330)],
        "seekers": [(1080, 190, 970, 1160), (2215, 205, 2110, 2320),
                    (3330, 190, 3230, 3440), (3900, 205, 3800, 4020)],
        "spikes": [(760, 452, 68), (1320, 452, 68),
                   (3010, 452, 70)],
        "checkpoints": [(1550, 475), (3090, 475)],
        "exit": (4470, 393),
    },
]

# The web chapter extension starts at sector 02. Sector 01 is the separate
# non-combat AWAKENING scene and must remain identical to the desktop build.

LEVELS[1]["width"] = 5600
LEVELS[1]["platforms"].extend([
    (3900, 475, 370, 100), (4335, 475, 390, 100),
    (4790, 475, 390, 100), (5245, 475, 355, 100),
    (3980, 380, 165, 18), (4205, 310, 160, 18),
    (4445, 375, 160, 18), (4680, 300, 160, 18),
    (4920, 365, 165, 18), (5155, 305, 165, 18),
    (5400, 375, 155, 18),
])
LEVELS[1]["coins"].extend([
    (4020, 342), (4245, 272), (4485, 337), (4720, 262),
    (4960, 327), (5195, 267), (5440, 337),
    (4050, 425), (4570, 425), (5080, 425), (5480, 425),
])
LEVELS[1]["drones"].extend([
    (4100, 345, 4020, 4180), (4880, 335, 4790, 4980),
    (5400, 285, 5320, 5490),
])
LEVELS[1].setdefault("seekers", []).extend([
    (4620, 190, 4530, 4710), (5230, 195, 5140, 5320),
])
LEVELS[1]["spikes"].extend([(4190, 452, 70), (4880, 452, 72), (5460, 452, 70)])
LEVELS[1]["checkpoints"].extend([(4550, 475), (5310, 475)])
LEVELS[1]["exit"] = (5460, 393)

LEVELS[2]["width"] = 6200
LEVELS[2]["platforms"].extend([
    (4350, 475, 380, 100), (4790, 475, 390, 100),
    (5240, 475, 400, 100), (5700, 475, 500, 100),
    (4420, 385, 160, 18), (4650, 310, 155, 18),
    (4880, 370, 160, 18), (5110, 295, 160, 18),
    (5350, 365, 160, 18), (5580, 300, 160, 18),
    (5840, 375, 165, 18), (6015, 310, 145, 18),
])
LEVELS[2]["coins"].extend([
    (4460, 347), (4690, 272), (4920, 332), (5150, 257),
    (5390, 327), (5620, 262), (5880, 337), (6050, 272),
    (4530, 425), (5010, 425), (5460, 425), (5910, 425),
])
LEVELS[2]["drones"].extend([
    (4580, 340, 4500, 4660), (5280, 340, 5200, 5360),
    (5900, 335, 5810, 6000),
])
LEVELS[2].setdefault("seekers", []).extend([
    (4860, 185, 4770, 4950), (5570, 190, 5480, 5660),
])
LEVELS[2]["spikes"].extend([(4650, 452, 70), (5350, 452, 72), (5900, 452, 70)])
LEVELS[2]["checkpoints"].extend([(5050, 475), (5780, 475)])
LEVELS[2]["exit"] = (6070, 393)

LEVELS[3]["width"] = 10000
LEVELS[3]["platforms"].extend([
    (4050, 475, 380, 100), (4490, 475, 390, 100),
    (4940, 475, 400, 100), (5400, 475, 400, 100),
    (4120, 385, 155, 18), (4350, 315, 155, 18),
    (4580, 370, 160, 18), (4820, 300, 160, 18),
    (5060, 365, 160, 18), (5300, 305, 160, 18),
    (5520, 380, 160, 18), (5700, 315, 90, 18),
    # The second half descends through the engine's service decks.
    (5920, 475, 390, 100), (6430, 475, 390, 100),
    (6940, 475, 400, 100),
    # A wide open maintenance shaft replaces the ordinary floor here.
    # The far-side service deck begins after the disappearing-tile run.
    (8660, 475, 300, 100),
    (9000, 475, 400, 100), (9520, 475, 480, 100),
    (5840, 385, 150, 18), (6070, 315, 155, 18),
    (6350, 370, 155, 18), (6590, 300, 160, 18),
    (6860, 375, 155, 18), (7110, 305, 160, 18),
    # The chasm has no safe upper catwalk: the temporary tiles are the route.
    (8900, 375, 155, 18), (9140, 305, 160, 18),
    (9410, 365, 160, 18), (9650, 300, 160, 18),
])
LEVELS[3]["coins"].extend([
    (4160, 347), (4390, 277), (4620, 332), (4860, 262),
    (5100, 327), (5340, 267), (5560, 342), (5740, 277),
    (6000, 347), (6145, 277), (6400, 332), (6645, 262),
    (6910, 337), (7160, 267), (7420, 327), (7660, 257),
    (7930, 337), (8170, 267), (8450, 327), (8680, 257),
    (8950, 337), (9190, 267), (9470, 327), (9705, 262),
    (6100, 425), (6600, 425), (7100, 425), (7600, 425),
    (8110, 425), (8610, 425), (9120, 425), (9650, 425),
])
LEVELS[3]["drones"].extend([
    (4230, 340, 4150, 4310), (4750, 335, 4670, 4830),
    (5280, 340, 5200, 5360), (5650, 280, 5570, 5730),
    (6060, 340, 5980, 6150), (6760, 435, 6500, 7200),
    (7600, 335, 7520, 7690), (8320, 340, 8240, 8430),
    (9050, 335, 8960, 9140), (9700, 270, 9620, 9850),
])
LEVELS[3]["seekers"].extend([
    (4530, 185, 4440, 4620), (5400, 190, 5310, 5490),
    (6280, 180, 6180, 6380), (7800, 190, 7700, 7900),
    (9410, 185, 9300, 9500),
])
LEVELS[3]["spikes"].extend([
    (4330, 452, 70), (4960, 452, 72), (5500, 452, 70),
    (6100, 452, 70), (7060, 452, 72), (8110, 452, 70),
    (9150, 452, 72),
])
LEVELS[3]["checkpoints"].extend([(4700, 475), (5680, 475), (6700, 475),
                                  (8750, 475), (9650, 475)])
# A short, deliberate parkour run across the engine shaft. Every tile gives
# a brief warning on landing, then vanishes before rebuilding further back.
LEVELS[3]["breakaway_platforms"] = [
    (7380, 430, 116, 18, 0.88, 2.65),
    (7525, 390, 116, 18, 0.88, 2.65),
    (7670, 425, 116, 18, 0.88, 2.65),
    (7815, 385, 116, 18, 0.88, 2.65),
    (7960, 420, 116, 18, 0.88, 2.65),
    (8105, 380, 116, 18, 0.88, 2.65),
    (8250, 415, 116, 18, 0.88, 2.65),
    (8395, 385, 116, 18, 0.88, 2.65),
    (8540, 425, 116, 18, 0.88, 2.65),
]
# Suspended engine blades swing across the route; fixed grinders guard
# selected floor sections. Their motion and collisions are handled by SawHazard.
LEVELS[3]["saws"] = [
    (1100, 105, 27, "swing", 300, 0.52, 1.25, 0.2),
    (1980, 448, 25, "fixed", 0, 0.0, 0.0, 0.0),
    (7000, 110, 28, "swing", 300, 0.52, 1.28, 1.4),
    (8870, 448, 25, "fixed", 0, 0.0, 0.0, 0.0),
    (8700, 105, 28, "swing", 300, 0.52, 1.25, 2.2),
    (9270, 448, 25, "fixed", 0, 0.0, 0.0, 0.0),
]
LEVELS[3]["exit"] = (9850, 393)

LEVELS[4]["width"] = 10000
LEVELS[4]["platforms"].extend([
    (4550, 475, 390, 100), (5000, 475, 400, 100),
    (5460, 475, 420, 100), (5940, 475, 560, 100),
    (4620, 385, 160, 18), (4850, 315, 160, 18),
    (5100, 375, 160, 18), (5335, 300, 160, 18),
    (5580, 365, 160, 18), (5820, 295, 160, 18),
    (6060, 380, 160, 18), (6260, 315, 155, 18),
])
LEVELS[4]["coins"].extend([
    (4660, 347), (4890, 277), (5140, 337), (5375, 262),
    (5620, 327), (5860, 257), (6100, 342), (6300, 272),
    (4720, 425), (5210, 425), (5680, 425), (6150, 425),
])
LEVELS[4]["drones"].extend([
    (4770, 335, 4690, 4850), (5260, 335, 5180, 5340),
    (5620, 335, 5540, 5700),
])
LEVELS[4]["seekers"].extend([
    (4890, 190, 4800, 4980), (5420, 185, 5330, 5510),
])
LEVELS[4]["spikes"].extend([(4780, 452, 70), (5250, 452, 72), (5550, 452, 70)])
LEVELS[4]["checkpoints"].extend([(4860, 475), (5400, 475)])
LEVELS[4]["exit"] = (9850, 393)

# BLACK SUN continues to the same 10,000-unit campaign length as sector 04.
# The added route escalates the original traversal without changing its opening.
LEVELS[4]["platforms"].extend([
    (6500, 475, 390, 100), (6950, 475, 400, 100),
    (7410, 475, 410, 100), (7880, 475, 390, 100),
    (8330, 475, 410, 100), (8800, 475, 390, 100),
    (9250, 475, 390, 100), (9700, 475, 300, 100),
    (6580, 385, 160, 18), (6810, 310, 155, 18),
    (7040, 370, 160, 18), (7280, 300, 155, 18),
    (7520, 365, 160, 18), (7750, 295, 160, 18),
    (7990, 375, 155, 18), (8220, 305, 160, 18),
    (8460, 365, 160, 18), (8700, 295, 155, 18),
    (8930, 375, 160, 18), (9160, 305, 155, 18),
    (9400, 365, 160, 18), (9630, 300, 160, 18),
    (9850, 375, 120, 18),
])
LEVELS[4]["coins"].extend([
    (6620, 347), (6850, 272), (7080, 332), (7320, 262),
    (7560, 327), (7790, 257), (8030, 337), (8260, 267),
    (8500, 327), (8740, 257), (8970, 337), (9200, 267),
    (9440, 327), (9670, 262), (9900, 337),
    (6700, 425), (7160, 425), (7630, 425), (8100, 425),
    (8560, 425), (9030, 425), (9500, 425), (9850, 425),
])
LEVELS[4]["drones"].extend([
    (6750, 335, 6670, 6830), (7210, 335, 7130, 7290),
    (7670, 335, 7590, 7750), (8140, 335, 8060, 8220),
    (8600, 335, 8520, 8680), (9060, 335, 8980, 9140),
    (9530, 335, 9450, 9610), (9840, 270, 9780, 9950),
])
LEVELS[4]["seekers"].extend([
    (6980, 185, 6890, 7070), (7890, 190, 7800, 7980),
    (8810, 185, 8720, 8900), (9700, 190, 9610, 9790),
])
LEVELS[4]["spikes"].extend([
    (6800, 452, 70), (7270, 452, 72), (7730, 452, 70),
    (8200, 452, 72), (8660, 452, 70), (9130, 452, 72),
    (9590, 452, 70),
])
LEVELS[4]["checkpoints"].extend([(7300, 475), (9000, 475)])

# Pendulum saws hang low enough to threaten the upper route, with safe gaps
# between their arcs. Fixed grinders guard selected landings.
LEVELS[4]["saws"] = [
    (820, 112, 28, "swing", 205, 0.62, 1.15, 0.2),
    (1720, 108, 28, "swing", 210, 0.60, 1.20, 1.4),
    (2670, 112, 29, "swing", 215, 0.62, 1.18, 2.2),
    (3550, 105, 28, "swing", 210, 0.60, 1.22, 0.8),
    (4480, 110, 29, "swing", 220, 0.62, 1.16, 2.8),
    (5350, 108, 28, "swing", 215, 0.60, 1.20, 1.8),
    (6500, 112, 29, "swing", 220, 0.62, 1.18, 0.4),
    (7440, 108, 28, "swing", 215, 0.60, 1.22, 2.0),
    (8380, 112, 29, "swing", 220, 0.62, 1.16, 1.0),
    (9320, 108, 28, "swing", 215, 0.60, 1.20, 2.6),
    (2180, 448, 25, "fixed", 0, 0.0, 0.0, 0.0),
    (4920, 448, 25, "fixed", 0, 0.0, 0.0, 0.0),
    (7810, 448, 25, "fixed", 0, 0.0, 0.0, 0.0),
    (9660, 448, 25, "fixed", 0, 0.0, 0.0, 0.0),
]

# Full-height vertical laser columns. Their timed warning/safe windows let
# the player cross deliberately, but jumping over the beam is not possible.
LEVELS[4]["lasers"] = [
    (1900, 0, 18, 475, 3.1, 0.0),
    (4050, 0, 18, 475, 3.1, 0.85),
    (6250, 0, 18, 475, 3.1, 1.7),
    (8350, 0, 18, 475, 3.1, 2.45),
]



# Sectors 06–10: five longer, hand-authored routes. Each jump pad is a
# deliberate launch into a high route above a spiked pit; breakaway spans and
# timed laser gates are placed only where the player has room to read them.
LEVELS.extend([
    {
        "name": "VERTICAL ENTRY", "subtitle": "THE CITY HAS NO FLOOR ANYMORE",
        "width": 4650, "spawn": (80, 410),
        "platforms": [
            (0,475,620,100),(1040,475,440,100),(1660,475,430,100),
            (2290,475,420,100),(2910,475,430,100),(3540,475,1110,100),
            (245,390,160,18),(330,320,150,18),(780,205,185,18),
            (1160,390,150,18),(1370,325,155,18),(1780,385,155,18),
            (1800,320,155,18),(2320,205,190,18),(2350,385,155,18),(2570,315,155,18),
            (3010,390,155,18),(3220,325,155,18),(3690,390,155,18),
            (3915,320,155,18),(4210,385,170,18),(4420,320,155,18)
        ],
        "pit_floors": [(620,560,420,70),(1480,560,180,70),(2090,560,200,70),
                       (2710,560,200,70),(3340,560,200,70)],
        "moving_platforms": [(970,285,125,16,"vertical",72,0.82,0.4),
                             (1850,255,130,16,"horizontal",78,0.78,1.1),
                             (3300,270,135,16,"vertical",70,0.82,2.0)],
        "breakaway_platforms": [(1480,475,88,18,0.92,2.75),(1572,475,88,18,0.92,2.75)],
        "launch_pads": [(520,475,78),(2050,475,78)],
        "lasers": [(1285,285,12,190,2.8,0.2),(3060,282,12,193,2.65,1.0),
                   (3835,285,12,190,2.9,1.4)],
        "coins": [(290,350),(510,280),(820,165),(1188,350),(1400,285),
                  (1805,345),(2005,280),(2385,345),(2600,275),(3040,350),
                  (3250,285),(3725,350),(3950,280),(4250,345),(4460,280),
                  (570,425),(1180,425),(1840,425),(2450,425),(3070,425),(3700,425),(4450,425)],
        "drones": [(850,330,800,930),(1210,430,1120,1400),(1810,340,1740,1940),
                   (2480,340,2390,2600),(3110,340,3010,3260),(3900,270,3820,4030)],
        "seekers": [(1110,180,1020,1220),(2790,185,2690,2890),(4200,180,4100,4330)],
        "spiders": [(1930,270,145,395),(3390,265,140,395)],
        "turrets": [(1435,432),(2630,432),(3470,432)],
        "spikes": [(785,536,180),(1535,536,120),(2180,536,130),(2800,536,130),
                   (3420,536,130),(1120,452,54),(2965,452,54)],
        "checkpoints": [(1580, 475), (3160, 475)],
        "secrets": [(900,110,100,65,"SERVICE SHAFT"),(3270,150,105,65,"ROOFTOP CACHE"),
                    (4300,215,100,65,"UPPER RELAY")],
        "exit": (4560,393)
    },
    {
        "name": "HANGING GARDENS", "subtitle": "ROOTS GROW THROUGH THE SERVERS",
        "width": 5050, "spawn": (80,410),
        "platforms": [
            (0,475,640,100),(830,475,440,100),(1470,475,460,100),
            (2130,475,460,100),(2790,475,460,100),(3450,475,460,100),
            (4110,475,940,100),
            (205,390,155,18),(465,320,155,18),(850,390,155,18),
            (900,325,155,18),(1380,255,170,18),(1580,380,155,18),
            (1810,315,155,18),(2180,385,155,18),(2420,315,155,18),
            (2820,390,155,18),(3050,320,155,18),(3300,250,165,18),
            (3500,385,155,18),(3740,315,155,18),(4140,385,155,18),
            (4380,315,155,18),(4650,250,170,18),(4820,385,155,18)
        ],
        "pit_floors": [(640,560,190,70),(1270,560,200,70),(1930,560,200,70),
                       (2590,560,200,70),(3250,560,200,70),(3910,560,200,70)],
        "moving_platforms": [(1290,300,135,16,"horizontal",66,0.72,0.0),
                             (2650,285,135,16,"vertical",78,0.78,1.5),
                             (3970,295,140,16,"horizontal",76,0.74,2.0)],
        "breakaway_platforms": [(1930,475,92,18,0.95,2.85),(2026,475,92,18,0.95,2.85),
                                (3250,475,92,18,0.95,2.85),(3346,475,92,18,0.95,2.85)],
        "launch_pads": [(1190,475,78)],
        "lasers": [(1745,280,12,195,2.7,0.6),(2380,286,12,189,2.95,1.4),
                   (3590,280,12,195,2.75,0.1),(4490,275,12,200,2.8,1.0)],
        "coins": [(245,350),(505,280),(890,350),(1120,285),(1420,215),
                  (1615,340),(1845,275),(2215,345),(2450,275),(2855,350),
                  (3080,280),(3330,210),(3535,345),(3775,275),(4175,345),
                  (4410,275),(4680,210),(4850,345),(550,425),(1040,425),
                  (1640,425),(2250,425),(2900,425),(3560,425),(4230,425),(4900,425)],
        "drones": [(520,340,450,600),(960,335,890,1090),(1650,340,1580,1810),
                   (2290,335,2210,2440),(2960,340,2870,3110),(3610,335,3530,3760),
                   (4420,335,4340,4580)],
        "seekers": [(1160,185,1080,1260),(2470,180,2380,2570),(3760,180,3670,3870),
                    (4700,170,4610,4820)],
        "spiders": [(1840,275,140,390),(3000,265,140,390),(4300,270,140,390)],
        "turrets": [(1510,432),(2730,432),(3380,432),(4020,432)],
        "spikes": [(690,536,120),(1320,536,130),(1980,536,130),(2640,536,130),
                   (3300,536,130),(3960,536,130),(880,452,54),(2825,452,54)],
        "checkpoints": [(1720, 475), (3430, 475)],
        "secrets": [(1400,180,105,65,"ROOT SERVER"),(3310,170,105,65,"GARDEN CACHE"),
                    (4640,170,105,65,"CANOPY RELAY")],
        "exit": (4960,393)
    },
    {
        "name": "THE GLASS ASCENT", "subtitle": "EVERY REFLECTION IS A DIFFERENT EXIT",
        "width": 5350, "spawn": (80,410),
        "platforms": [
            (0,475,650,100),(1080,475,440,100),(1700,475,430,100),
            (2310,475,430,100),(2920,475,430,100),(3530,475,430,100),
            (4140,475,430,100),(4750,475,600,100),
            # Uneven tower-to-tower ascent: short ledges, high overlooks and drops.
            (220,390,155,18),(405,300,135,18),(825,200,190,18),
            (1160,385,155,18),(1390,275,125,18),(1780,390,155,18),
            (2000,320,155,18),(2160,235,135,18),(2360,385,155,18),
            (2580,295,130,18),(2950,205,185,18),(2970,390,155,18),
            (3190,320,155,18),(3400,245,145,18),(3580,385,155,18),
            (3800,285,135,18),(4190,385,155,18),(4410,315,155,18),
            (4590,225,135,18),(4800,390,155,18),(5020,320,155,18),
            (5190,245,120,18)
        ],
        "pit_floors": [(650,560,430,70),(1520,560,180,70),(2130,560,180,70),
                       (2740,560,180,70),(3350,560,180,70),(3960,560,180,70),
                       (4570,560,180,70)],
        "moving_platforms": [(990,260,135,16,"vertical",112,0.88,0.3),
                             (1610,270,135,16,"horizontal",105,0.82,1.0),
                             (2830,255,135,16,"vertical",118,0.86,2.0),
                             (4050,255,135,16,"horizontal",112,0.82,0.5),
                             (4630,285,130,16,"vertical",92,0.82,1.7)],
        "breakaway_platforms": [(1520,475,86,18,0.90,2.7),(1610,475,86,18,0.90,2.7),
                                (3350,475,86,18,0.90,2.7),(3440,475,86,18,0.90,2.7)],
        "launch_pads": [(575,475,78),(2680,475,78)],
        "lasers": [(1260,235,12,240,2.55,0.1),(1900,300,12,175,3.05,1.0),
                   (2520,245,12,230,2.7,1.45),(3120,280,12,195,2.7,0.35),
                   (3740,220,12,255,2.9,1.2),(4340,282,12,193,2.9,0.55),
                   (4935,250,12,225,2.55,1.7)],
        "coins": [(255,350),(535,275),(865,160),(1195,345),(1420,275),
                  (1815,350),(2030,280),(2395,345),(2610,275),(3005,350),
                  (3220,280),(3615,345),(3840,275),(4225,345),(4440,275),
                  (4835,350),(5055,280),(5220,205),(570,425),(1160,425),
                  (1780,425),(2390,425),(3000,425),(3610,425),(4220,425),(4830,425)],
        "drones": [(900,335,820,990),(1250,335,1170,1460),(1840,340,1760,2050),
                   (2470,335,2380,2600),(3080,340,2990,3210),(3690,335,3600,3820),
                   (4310,335,4220,4440),(4920,340,4840,5090)],
        "seekers": [(1040,175,960,1140),(2240,180,2150,2330),(3460,180,3370,3550),
                    (4660,175,4570,4750)],
        "spiders": [(1650,270,140,395),(2860,260,140,395),(4080,260,140,395),
                    (5000,255,140,395)],
        "turrets": [(1450,432),(2060,432),(2670,432),(3890,432),(4500,432)],
        "spikes": [(760,536,190),(1560,536,120),(2170,536,120),(2780,536,120),
                   (3390,536,120),(4000,536,120),(4610,536,120),(1115,452,54),(2950,452,54)],
        "checkpoints": [(1820, 475), (3640, 475)],
        "secrets": [(900,105,105,65,"MIRROR VAULT"),(3300,175,105,65,"GLASS CACHE"),
                    (4920,210,105,65,"REFRACTION NODE")],
        "exit": (5260,393)
    },
    {
        "name": "SIGNAL STORM", "subtitle": "THE SKY HAS LEARNED TO HUNT",
        "width": 5600, "spawn": (80,410),
        "platforms": [
            (0,475,650,100),(830,475,440,100),(1450,475,450,100),
            (2080,475,450,100),(2710,475,450,100),(3340,475,450,100),
            (3970,475,450,100),(4600,475,1000,100),
            # Open relay yard: antenna catwalks, raised switchbacks and exposed spans.
            (190,390,155,18),(385,285,125,18),(835,205,165,18),
            (1060,315,155,18),(1215,225,125,18),(1490,390,155,18),
            (1710,285,135,18),(1900,215,130,18),(2120,385,155,18),
            (2340,295,135,18),(2540,215,145,18),(2750,390,155,18),
            (2970,300,145,18),(3180,215,135,18),(3380,385,155,18),
            (3440,205,185,18),(3600,295,145,18),(3810,220,135,18),
            (4010,385,155,18),(4230,295,145,18),(4440,215,135,18),
            (4640,390,155,18),(4860,300,145,18),(5050,215,135,18),
            (5350,380,155,18)
        ],
        # No safety floors beneath this sector: missed collapsing bridges are
        # real drops, so the temporary blocks become the central traversal mechanic.
        "pit_floors": [],
        "moving_platforms": [(690,275,135,16,"vertical",118,0.88,0.1),
                             (1265,280,135,16,"horizontal",112,0.86,0.1),
                             (2010,250,135,16,"vertical",125,0.90,1.0),
                             (2630,265,135,16,"horizontal",118,0.86,2.1),
                             (3500,255,135,16,"horizontal",125,0.88,2.1),
                             (3900,265,135,16,"vertical",118,0.88,0.45),
                             (4490,280,135,16,"horizontal",112,0.86,1.8)],
        # Seven exposed bridge runs: each segment gives a short warning, then
        # drops away. The player must keep moving instead of camping on a slab.
        "breakaway_platforms": [
            (650,475,88,18,0.78,2.45),(742,475,88,18,0.78,2.45),
            (1270,475,88,18,0.78,2.45),(1362,475,88,18,0.78,2.45),
            (1900,475,88,18,0.78,2.45),(1992,475,88,18,0.78,2.45),
            (2530,475,88,18,0.78,2.45),(2622,475,88,18,0.78,2.45),
            (3160,475,88,18,0.78,2.45),(3252,475,88,18,0.78,2.45),
            (3790,475,88,18,0.78,2.45),(3882,475,88,18,0.78,2.45),
            (4420,475,88,18,0.78,2.45),(4512,475,88,18,0.78,2.45)
        ],
        "launch_pads": [(575,475,78),(3260,475,78)],
        "lasers": [(1115,245,12,230,2.6,0.9),(1740,300,12,175,2.85,0.2),
                   (2390,225,12,250,2.65,1.25),(3035,282,12,193,2.9,0.4),
                   (3660,235,12,240,2.7,1.7),(4300,300,12,175,2.8,0.8),
                   (4940,245,12,230,2.7,1.3)],
        "coins": [(225,350),(505,280),(855,345),(1080,275),(1515,350),
                  (1735,280),(2145,345),(2365,275),(2775,350),(2995,280),
                  (3405,345),(3625,275),(4035,345),(4255,275),(4665,350),
                  (4885,280),(5150,205),(5380,345),(560,425),(1160,425),
                  (1780,425),(2410,425),(3040,425),(3670,425),(4300,425),(4930,425),(5500,425)],
        "drones": [(900,340,830,1030),(1550,335,1480,1730),(2180,340,2110,2360),
                   (2810,335,2740,2990),(3440,340,3370,3620),(4070,335,4000,4250),
                   (4710,335,4640,4890),(5250,270,5160,5400)],
        "seekers": [(1200,175,1110,1290),(2460,175,2370,2550),(3700,170,3610,3790),
                    (4520,175,4430,4610),(5350,175,5260,5440)],
        "spiders": [(1660,265,140,395),(2920,260,140,395),(4180,255,140,395)],
        "turrets": [(1380,432),(2020,432),(2650,432),(3280,432),(3910,432),(4540,432)],
        "spikes": [(700,536,120),(1320,536,120),(1950,536,120),(2580,536,120),
                   (3210,536,120),(3840,536,120),(4470,536,120),(860,452,54),(2735,452,54)],
        "checkpoints": [(1900, 475), (3810, 475)],
        "secrets": [(1220,170,105,65,"STORM RELAY"),(3330,165,110,70,"STATIC CACHE"),
                    (5140,175,110,70,"EYE OF THE STORM")],
        "exit": (5510,393)
    },
    {
        "name": "THE LAST BREATH", "subtitle": "ONE SIGNAL LEFT",
        "width": 5900, "spawn": (80,410),
        "platforms": [
            (0,475,610,100),(820,475,390,100),(1450,475,390,100),
            (2070,475,390,100),(2690,475,390,100),(3310,475,390,100),
            (3930,475,390,100),(4550,475,1350,100),
            # Reactor maintenance route: alternating low catwalks and high
            # broken wall ledges create distinct sightlines through each laser bank.
            (180,390,145,18),(390,300,120,18),(650,390,115,18),
            (850,215,145,18),(1035,345,120,18),(1230,250,120,18),
            (1480,390,145,18),(1690,285,125,18),(1880,205,130,18),
            (2110,385,145,18),(2310,295,120,18),(2500,215,130,18),
            (2730,390,145,18),(2930,285,125,18),(3120,205,135,18),
            (3350,385,145,18),(3550,295,120,18),(3740,215,130,18),
            (3970,390,145,18),(4170,285,125,18),(4360,205,135,18),
            (4590,390,145,18),(4790,300,125,18),(4980,215,135,18),
            (5200,330,130,18),(5420,390,145,18)
        ],
        "pit_floors": [(660,560,200,70),(1280,560,200,70),(1900,560,200,70),
                       (2520,560,200,70),(3140,560,200,70),(3760,560,200,70),
                       (4380,560,200,70)],
        "moving_platforms": [(680,275,125,16,"vertical",92,0.82,0.4),
                             (1280,270,125,16,"horizontal",96,0.82,1.0),
                             (1990,255,125,16,"vertical",105,0.84,2.0),
                             (2610,260,125,16,"horizontal",98,0.82,0.5),
                             (3230,245,125,16,"vertical",108,0.86,1.5),
                             (3850,255,125,16,"horizontal",102,0.84,0.2),
                             (4470,260,125,16,"vertical",96,0.82,1.7)],
        "breakaway_platforms": [(1900,475,92,18,0.92,2.8),(1996,475,92,18,0.92,2.8),
                                (3760,475,92,18,0.92,2.8),(3856,475,92,18,0.92,2.8)],
        "launch_pads": [(585,475,78),(2440,475,78)],
        # Reactor security grid: short, tall and staggered laser curtains.
        # Each gate has its own cycle so the player must read and time the gaps.
        "lasers": [
            (560,250,12,225,2.35,0.15),(930,185,12,290,2.75,1.05),
            (1160,295,12,180,2.25,0.72),(1510,205,12,270,2.9,1.65),
            (1810,250,12,225,2.4,1.2),(2160,175,12,300,2.8,0.35),
            (2450,295,12,180,2.3,1.55),(2750,205,12,270,2.7,0.9),
            (3060,250,12,225,2.45,1.85),(3370,180,12,295,2.85,0.55),
            (3670,295,12,180,2.25,1.35),(3980,205,12,270,2.75,1.9),
            (4290,250,12,225,2.4,0.25),(4600,185,12,290,2.9,1.15),
            (4910,295,12,180,2.3,0.8),(5220,205,12,270,2.8,1.6)
        ],
        "coins": [(245,350),(520,275),(890,345),(1090,275),(1540,345),
                  (1750,275),(2160,345),(2370,275),(2780,345),(2990,275),
                  (3400,345),(3610,275),(4020,345),(4230,275),(4670,345),
                  (4890,275),(5150,205),(5450,345),(590,425),(1160,425),
                  (1780,425),(2400,425),(3020,425),(3640,425),(4260,425),(4900,425),(5660,425)],
        "drones": [(930,340,860,1060),(1570,335,1500,1740),(2190,340,2120,2360),
                   (2810,335,2740,2980),(3430,340,3360,3600),(4050,335,3980,4220),
                   (4700,335,4630,4890),(5480,340,5400,5660)],
        "seekers": [(1200,175,1110,1290),(2440,180,2350,2530),(3680,175,3590,3770),
                    (4310,175,4220,4400)],
        "spiders": [(1660,265,140,395),(2900,260,140,395),(4140,260,140,395)],
        "turrets": [(1400,432),(2020,432),(2640,432),(3260,432),(3880,432),(4500,432)],
        "spikes": [(710,536,140),(1330,536,140),(1950,536,140),(2570,536,140),
                   (3190,536,140),(3810,536,140),(4430,536,140),(890,452,54),(2790,452,54)],
        "checkpoints": [(2010, 475), (4010, 475)],
        "secrets": [(1250,175,105,65,"THE FIRST MEMORY"),(3300,170,110,70,"ROOT ACCESS"),
                    (5000,175,110,70,"FINAL CACHE")],
        "exit": (5790,393)
    }
])

# Sector 11 // user's forest-to-cavern prototype, imported from Level Editor.
LEVELS.append({
    "name": "ВЕРХНИЙ МИР",
    "subtitle": "SECTOR 11 // THE DESCENT BEGINS",
    "editor_map": True,
    "editor_objects": [{"type":"grass","x":0,"y":20},{"type":"grass","x":1,"y":20},{"type":"grass","x":2,"y":20},{"type":"grass","x":3,"y":20},{"type":"grass","x":4,"y":20},{"type":"grass","x":5,"y":20},{"type":"grass","x":6,"y":20},{"type":"grass","x":7,"y":20},{"type":"grass","x":8,"y":20},{"type":"grass","x":9,"y":20},{"type":"grass","x":10,"y":20},{"type":"grass","x":11,"y":20},{"type":"grass","x":12,"y":20},{"type":"grass","x":13,"y":20},{"type":"grass","x":14,"y":20},{"type":"grass","x":15,"y":20},{"type":"grass","x":16,"y":20},{"type":"grass","x":17,"y":20},{"type":"grass","x":18,"y":20},{"type":"grass","x":19,"y":20},{"type":"grass","x":20,"y":20},{"type":"grass","x":31,"y":20},{"type":"grass","x":32,"y":20},{"type":"grass","x":33,"y":20},{"type":"grass","x":34,"y":20},{"type":"grass","x":35,"y":20},{"type":"grass","x":36,"y":20},{"type":"grass","x":37,"y":20},{"type":"grass","x":38,"y":20},{"type":"grass","x":39,"y":20},{"type":"grass","x":40,"y":20},{"type":"grass","x":41,"y":20},{"type":"grass","x":42,"y":20},{"type":"grass","x":43,"y":20},{"type":"grass","x":44,"y":20},{"type":"grass","x":45,"y":20},{"type":"grass","x":46,"y":20},{"type":"grass","x":47,"y":20},{"type":"grass","x":48,"y":20},{"type":"grass","x":49,"y":20},{"type":"grass","x":50,"y":20},{"type":"grass","x":51,"y":20},{"type":"grass","x":52,"y":20},{"type":"grass","x":53,"y":20},{"type":"grass","x":54,"y":20},{"type":"grass","x":55,"y":20},{"type":"grass","x":56,"y":20},{"type":"grass","x":57,"y":20},{"type":"spawn","x":0,"y":19},{"type":"tree","x":3,"y":19},{"type":"tree","x":10,"y":19},{"type":"tree","x":17,"y":19},{"type":"tree","x":34,"y":19},{"type":"tree","x":41,"y":19},{"type":"tree","x":48,"y":19},{"type":"mushroom","x":6,"y":19},{"type":"mushroom","x":14,"y":19},{"type":"mushroom","x":37,"y":19},{"type":"mushroom","x":45,"y":19},{"type":"flower","x":20,"y":19},{"type":"checkpoint","x":56,"y":19},{"type":"exit","x":80,"y":19},{"type":"coin","x":75,"y":18},{"type":"moss","x":9,"y":20},{"type":"moss","x":10,"y":20},{"type":"moss","x":40,"y":20},{"type":"moss","x":41,"y":20},{"type":"dirt","x":0,"y":21},{"type":"dirt","x":1,"y":21},{"type":"dirt","x":2,"y":21},{"type":"dirt","x":3,"y":21},{"type":"dirt","x":4,"y":21},{"type":"dirt","x":5,"y":21},{"type":"dirt","x":6,"y":21},{"type":"dirt","x":7,"y":21},{"type":"dirt","x":8,"y":21},{"type":"dirt","x":9,"y":21},{"type":"dirt","x":10,"y":21},{"type":"dirt","x":11,"y":21},{"type":"dirt","x":12,"y":21},{"type":"dirt","x":13,"y":21},{"type":"dirt","x":14,"y":21},{"type":"dirt","x":15,"y":21},{"type":"dirt","x":16,"y":21},{"type":"dirt","x":17,"y":21},{"type":"dirt","x":18,"y":21},{"type":"dirt","x":19,"y":21},{"type":"dirt","x":20,"y":21},{"type":"dirt","x":19,"y":22},{"type":"dirt","x":20,"y":22},{"type":"dirt","x":19,"y":23},{"type":"dirt","x":20,"y":23},{"type":"dirt","x":19,"y":24},{"type":"dirt","x":20,"y":24},{"type":"dirt","x":19,"y":25},{"type":"dirt","x":20,"y":25},{"type":"dirt","x":19,"y":26},{"type":"dirt","x":20,"y":26},{"type":"dirt","x":19,"y":27},{"type":"dirt","x":20,"y":27},{"type":"dirt","x":19,"y":28},{"type":"dirt","x":20,"y":28},{"type":"dirt","x":19,"y":29},{"type":"dirt","x":20,"y":29},{"type":"dirt","x":19,"y":30},{"type":"dirt","x":20,"y":30},{"type":"dirt","x":19,"y":31},{"type":"dirt","x":20,"y":31},{"type":"dirt","x":31,"y":21},{"type":"dirt","x":32,"y":21},{"type":"dirt","x":33,"y":21},{"type":"dirt","x":31,"y":22},{"type":"dirt","x":32,"y":22},{"type":"dirt","x":33,"y":22},{"type":"dirt","x":31,"y":23},{"type":"dirt","x":32,"y":23},{"type":"dirt","x":33,"y":23},{"type":"dirt","x":34,"y":21},{"type":"dirt","x":35,"y":21},{"type":"dirt","x":36,"y":21},{"type":"dirt","x":37,"y":21},{"type":"dirt","x":38,"y":21},{"type":"dirt","x":39,"y":21},{"type":"dirt","x":40,"y":21},{"type":"dirt","x":41,"y":21},{"type":"dirt","x":42,"y":21},{"type":"dirt","x":43,"y":21},{"type":"dirt","x":44,"y":21},{"type":"dirt","x":45,"y":21},{"type":"dirt","x":46,"y":21},{"type":"dirt","x":47,"y":21},{"type":"dirt","x":48,"y":21},{"type":"dirt","x":49,"y":21},{"type":"dirt","x":50,"y":21},{"type":"dirt","x":51,"y":21},{"type":"dirt","x":31,"y":24},{"type":"dirt","x":32,"y":24},{"type":"dirt","x":33,"y":24},{"type":"dirt","x":31,"y":25},{"type":"dirt","x":32,"y":25},{"type":"dirt","x":33,"y":25},{"type":"dirt","x":31,"y":26},{"type":"dirt","x":32,"y":26},{"type":"dirt","x":33,"y":26},{"type":"dirt","x":31,"y":27},{"type":"dirt","x":32,"y":27},{"type":"dirt","x":33,"y":27},{"type":"dirt","x":31,"y":28},{"type":"dirt","x":32,"y":28},{"type":"dirt","x":33,"y":28},{"type":"dirt","x":31,"y":29},{"type":"dirt","x":32,"y":29},{"type":"dirt","x":33,"y":29},{"type":"dirt","x":31,"y":30},{"type":"dirt","x":32,"y":30},{"type":"dirt","x":33,"y":30},{"type":"dirt","x":31,"y":31},{"type":"dirt","x":32,"y":31},{"type":"dirt","x":33,"y":31},{"type":"dirt","x":19,"y":32},{"type":"dirt","x":20,"y":32},{"type":"dirt","x":19,"y":33},{"type":"dirt","x":20,"y":33},{"type":"dirt","x":19,"y":34},{"type":"dirt","x":20,"y":34},{"type":"dirt","x":19,"y":35},{"type":"dirt","x":20,"y":35},{"type":"dirt","x":19,"y":36},{"type":"dirt","x":20,"y":36},{"type":"dirt","x":19,"y":37},{"type":"dirt","x":20,"y":37},{"type":"dirt","x":19,"y":38},{"type":"dirt","x":20,"y":38},{"type":"dirt","x":19,"y":39},{"type":"dirt","x":20,"y":39},{"type":"dirt","x":31,"y":32},{"type":"dirt","x":32,"y":32},{"type":"dirt","x":33,"y":32},{"type":"dirt","x":31,"y":33},{"type":"dirt","x":32,"y":33},{"type":"dirt","x":33,"y":33},{"type":"dirt","x":31,"y":34},{"type":"dirt","x":32,"y":34},{"type":"dirt","x":33,"y":34},{"type":"dirt","x":31,"y":35},{"type":"dirt","x":32,"y":35},{"type":"dirt","x":33,"y":35},{"type":"dirt","x":31,"y":36},{"type":"dirt","x":32,"y":36},{"type":"dirt","x":33,"y":36},{"type":"dirt","x":31,"y":37},{"type":"dirt","x":32,"y":37},{"type":"dirt","x":33,"y":37},{"type":"dirt","x":31,"y":38},{"type":"dirt","x":32,"y":38},{"type":"dirt","x":33,"y":38},{"type":"stone","x":20,"y":24},{"type":"stone","x":20,"y":25},{"type":"stone","x":20,"y":26},{"type":"stone","x":20,"y":27},{"type":"stone","x":20,"y":28},{"type":"stone","x":20,"y":29},{"type":"stone","x":20,"y":30},{"type":"stone","x":20,"y":31},{"type":"rock","x":19,"y":24},{"type":"rock","x":19,"y":25},{"type":"rock","x":19,"y":26},{"type":"rock","x":19,"y":27},{"type":"rock","x":19,"y":28},{"type":"rock","x":31,"y":24},{"type":"rock","x":31,"y":25},{"type":"rock","x":31,"y":26},{"type":"rock","x":31,"y":27},{"type":"rock","x":31,"y":28},{"type":"rock","x":31,"y":29},{"type":"rock","x":31,"y":30},{"type":"rock","x":32,"y":23},{"type":"rock","x":33,"y":23},{"type":"rock","x":32,"y":24},{"type":"rock","x":33,"y":24},{"type":"rock","x":32,"y":25},{"type":"rock","x":33,"y":25},{"type":"stone","x":32,"y":26},{"type":"stone","x":33,"y":26},{"type":"stone","x":32,"y":27},{"type":"stone","x":33,"y":27},{"type":"stone","x":32,"y":28},{"type":"stone","x":33,"y":28},{"type":"stone","x":32,"y":29},{"type":"stone","x":33,"y":29},{"type":"stone","x":32,"y":30},{"type":"stone","x":33,"y":30},{"type":"stone","x":31,"y":31},{"type":"stone","x":32,"y":31},{"type":"stone","x":20,"y":32},{"type":"stone","x":20,"y":33},{"type":"stone","x":20,"y":34},{"type":"stone","x":20,"y":35},{"type":"stone","x":20,"y":36},{"type":"stone","x":20,"y":37},{"type":"stone","x":19,"y":35},{"type":"stone","x":19,"y":36},{"type":"rock","x":19,"y":32},{"type":"rock","x":19,"y":33},{"type":"rock","x":19,"y":34},{"type":"rock","x":19,"y":36},{"type":"rock","x":19,"y":37},{"type":"stone","x":19,"y":38},{"type":"stone","x":20,"y":38},{"type":"stone","x":19,"y":39},{"type":"stone","x":20,"y":39},{"type":"rock","x":31,"y":32},{"type":"rock","x":31,"y":33},{"type":"rock","x":31,"y":34},{"type":"rock","x":31,"y":35},{"type":"rock","x":31,"y":36},{"type":"rock","x":31,"y":37},{"type":"stone","x":32,"y":33},{"type":"stone","x":33,"y":33},{"type":"stone","x":32,"y":34},{"type":"stone","x":33,"y":34},{"type":"stone","x":32,"y":35},{"type":"stone","x":33,"y":35},{"type":"stone","x":32,"y":36},{"type":"stone","x":33,"y":36},{"type":"stone","x":32,"y":37},{"type":"stone","x":33,"y":37},{"type":"stone","x":31,"y":38},{"type":"stone","x":32,"y":38},{"type":"stone","x":31,"y":39},{"type":"stone","x":32,"y":39},{"type":"rock","x":33,"y":38},{"type":"rock","x":33,"y":39},{"type":"stone","x":21,"y":39},{"type":"stone","x":22,"y":39},{"type":"stone","x":23,"y":39},{"type":"stone","x":24,"y":39},{"type":"stone","x":25,"y":39},{"type":"stone","x":26,"y":39},{"type":"stone","x":27,"y":39},{"type":"stone","x":28,"y":39},{"type":"stone","x":29,"y":39},{"type":"stone","x":30,"y":39},{"type":"stone","x":21,"y":38},{"type":"stone","x":30,"y":38},{"type":"crystal","x":21,"y":37},{"type":"crystal","x":27,"y":38},{"type":"crystal","x":30,"y":37},{"type":"moss","x":51,"y":21},{"type":"moss","x":52,"y":21},{"type":"moss","x":53,"y":21},{"type":"moss","x":54,"y":21},{"type":"moss","x":55,"y":21},{"type":"moss","x":56,"y":21},{"type":"moss","x":57,"y":21},{"type":"moss","x":58,"y":21},{"type":"moss","x":58,"y":20},{"type":"moss","x":59,"y":20},{"type":"moss","x":60,"y":20},{"type":"moss","x":61,"y":20},{"type":"moss","x":59,"y":21},{"type":"moss","x":60,"y":21},{"type":"moss","x":61,"y":21},{"type":"moss","x":62,"y":21},{"type":"moss","x":68,"y":20},{"type":"moss","x":69,"y":20},{"type":"moss","x":70,"y":20},{"type":"moss","x":71,"y":20},{"type":"moss","x":72,"y":20},{"type":"moss","x":73,"y":20},{"type":"moss","x":74,"y":20},{"type":"moss","x":75,"y":20},{"type":"moss","x":76,"y":20},{"type":"moss","x":77,"y":20},{"type":"moss","x":78,"y":20},{"type":"moss","x":79,"y":20},{"type":"moss","x":80,"y":20},{"type":"moss","x":68,"y":21},{"type":"moss","x":69,"y":21},{"type":"moss","x":70,"y":21},{"type":"moss","x":71,"y":21},{"type":"moss","x":72,"y":21},{"type":"moss","x":73,"y":21},{"type":"moss","x":74,"y":21},{"type":"moss","x":75,"y":21},{"type":"moss","x":76,"y":21},{"type":"moss","x":77,"y":21},{"type":"moss","x":78,"y":21},{"type":"moss","x":79,"y":21},{"type":"moss","x":80,"y":21},{"type":"moss","x":72,"y":19},{"type":"moss","x":73,"y":19},{"type":"moss","x":74,"y":19},{"type":"moss","x":75,"y":19},{"type":"moss","x":76,"y":19},{"type":"moss","x":77,"y":19},{"type":"moss","x":78,"y":19},{"type":"moss","x":79,"y":19},{"type":"dirt","x":78,"y":21},{"type":"dirt","x":79,"y":21},{"type":"dirt","x":80,"y":21}],
    "width": 3200,
    "top_bound": 0,
    "camera_top": 0,
    "camera_bottom": 650,
    "fall_limit": 1500,
    "spawn": (0, 597),
    "platforms": [],
    "moving_platforms": [], "pit_floors": [], "breakaway_platforms": [],
    "launch_pads": [], "lasers": [],
    "coins": [], "drones": [], "seekers": [], "spiders": [], "turrets": [],
    "saws": [], "spikes": [], "checkpoints": [],
    "secrets": [],
    "exit": (2560, 558)
})

class Level:
    def __init__(self, index: int):
        self.load(index)

    def load(self, index: int) -> None:
        self.index = index
        data = LEVELS[index]
        self.editor_decor = []
        self.editor_materials = {}
        if data.get("editor_objects"):
            data["coins"] = []
            data["drones"] = []
            data["spikes"] = []
            data["saws"] = []
            data["checkpoints"] = []
            solid_types = {"ground", "platform", "grass", "dirt", "stone", "rock", "moss", "sand", "ice", "wood"}
            tile_platforms = []
            seen_tiles = set()
            for obj in data["editor_objects"]:
                kind, tx, ty = obj["type"], int(obj["x"]), int(obj["y"])
                if kind in solid_types:
                    if (tx, ty) not in seen_tiles:
                        tile_platforms.append((tx * 32, ty * 32, 32, 32))
                        self.editor_materials[(tx, ty)] = kind
                        seen_tiles.add((tx, ty))
                elif kind in {"tree", "bush", "flower", "mushroom", "roots", "crystal", "pebble"}:
                    self.editor_decor.append((kind, tx * 32, ty * 32))
                elif kind == "coin":
                    data["coins"].append((tx * 32 + 16, ty * 32 + 16))
                elif kind == "checkpoint":
                    data["checkpoints"].append((tx * 32 + 16, ty * 32))
                elif kind == "spawn":
                    data["spawn"] = (tx * 32, ty * 32 - 43)
                elif kind == "exit":
                    data["exit"] = (tx * 32, ty * 32 - 82)
                elif kind == "spike":
                    data["spikes"].append((tx * 32, ty * 32, 32))
                elif kind == "saw":
                    data["saws"].append((tx * 32 + 16, ty * 32 + 16, 16))
                elif kind == "enemy":
                    data["drones"].append((tx * 32, ty * 32 + 32, tx * 32 - 80, tx * 32 + 80))
            data["platforms"] = tile_platforms
        self.name = data["name"]
        self.subtitle = data["subtitle"]
        self.width = data["width"]
        self.rooms = list(data.get("rooms", []))
        self.spawn = data["spawn"]
        self.top_bound = float(data.get("top_bound", 0.0))
        self.camera_top = float(data.get("camera_top", self.top_bound - 180.0))
        self.camera_bottom = float(data.get("camera_bottom", 0.0))
        self.fall_limit = float(data.get("fall_limit", HEIGHT + 130))
        self.moving_platforms = [MovingPlatform(*item) for item in data.get("moving_platforms", [])]
        self.pit_floors = [Platform(*p) for p in data.get("pit_floors", [])]
        self.platforms = ([Platform(*p) for p in data["platforms"]]
                          + self.moving_platforms + self.pit_floors)
        self.breakaway_platforms = [
            BreakawayPlatform(*item) for item in data.get("breakaway_platforms", [])
        ]
        self.lasers = [LaserBarrier(*item) for item in data.get("lasers", [])]
        self.saws = [SawHazard(*item) for item in data.get("saws", [])]
        self.solids = ([p.rect for p in self.platforms]
                       + [bridge.rect for bridge in self.breakaway_platforms if bridge.solid])
        env_rng = random.Random(16700 + index * 997)
        self.environment_props = []
        env_x = 145
        while env_x < self.width - 90:
            self.environment_props.append((
                env_x, env_rng.choice((142, 188, 242, 286)),
                env_rng.choice(("fan", "vent", "console")),
                env_rng.random() * math.tau
            ))
            env_x += env_rng.randint(430, 620)
        self.wall_jump_enabled = bool(data.get("wall_jump", False))
        self.walk_only = bool(data.get("walk_only", False))
        self.launch_pads = [pygame.Rect(x, y - 12, w, 12)
                            for x, y, w in data.get("launch_pads", [])]
        self.coins = [Coin(x, y, random.random() * math.tau) for x, y in data["coins"]]
        # A mixed squad: roughly half are hunters, while the others remain
        # predictable patrol units. Offset the pattern per sector for variety.
        self.drones = [
            Drone(*d, direction=random.choice([-1, 1]),
                  tracks_player=((i + index) % 2 == 0))
            for i, d in enumerate(data["drones"])
        ]
        self.seekers = [Seeker(*enemy) for enemy in data.get("seekers", [])]
        self.spiders = [Spider(*item) for item in data.get("spiders", [])]
        self.turrets = [Turret(*item) for item in data.get("turrets", [])]
        # Keep turret pressure readable: at most two sentries per sector.
        # When a layout has more, retain the outermost positions to spread them out.
        if len(self.turrets) > 2:
            self.turrets = [self.turrets[0], self.turrets[-1]]
        if index >= 5:
            for enemy in self.spiders + self.turrets:
                enemy.hp = 6
        # THE CORE guards sector 05; the OXYGEN WARDEN guards sector 10.
        self.boss = Boss(x=self.width - 430.0, left=self.width - 570.0, right=self.width - 310.0) if index == 4 else OxygenWarden(self.width) if index == 9 else None
        self.enemy_shots: list[Projectile] = []
        # Snap spike strips to real floor platforms first. Several authored
        # coordinates were on gaps or floating ledges in the original sectors.
        floor_platforms = [
            p for p in self.platforms
            if (p.h >= 60 or data.get("editor_map")) and p.y >= 450
        ]
        safe_floor_platforms = [
            p for p in floor_platforms
            if p.y < (self.fall_limit if data.get("editor_map") else 520)
        ]
        if data.get("editor_map"):
            # Imported editor hazards and markers retain their authored tile
            # positions instead of being auto-snapped to campaign floor rules.
            self.spikes = [
                pygame.Rect(int(x), int(y), int(width), 24)
                for x, y, width in data.get("spikes", [])
            ]
            self.checkpoints = [
                Checkpoint(int(x), int(y))
                for x, y in data.get("checkpoints", [])
            ]
        else:
            normalized_spikes = []
            for raw_x, _raw_y, width in data["spikes"]:
                candidates = []
                for platform in floor_platforms:
                    left = int(platform.x) + 8
                    right = int(platform.x + platform.w) - int(width) - 8
                    if right < left:
                        continue
                    candidate_x = max(left, min(right, int(raw_x)))
                    distance = abs((candidate_x + width / 2) - (raw_x + width / 2))
                    candidates.append((distance, candidate_x, int(platform.y)))
                if candidates:
                    _distance, spike_x, floor_y = min(candidates, key=lambda item: item[0])
                    normalized_spikes.append(pygame.Rect(spike_x, floor_y - 24, int(width), 24))
            self.spikes = normalized_spikes

            # Place every checkpoint on a floor segment and keep a generous gap
            # from the *final* spike positions, including spikes that had to move.
            normalized_checkpoints = []
            for raw_x, _raw_y in data["checkpoints"]:
                candidates = []
                for platform in safe_floor_platforms:
                    left = int(platform.x) + 34
                    right = int(platform.x + platform.w) - 34
                    if right <= left:
                        continue
                    sample_x = max(left, min(right, int(raw_x)))
                    samples = set(range(left, right + 1, 24))
                    samples.update((left, right, sample_x,
                                    max(left, min(right, sample_x - 72)),
                                    max(left, min(right, sample_x + 72))))
                    safe_samples = [x for x in samples
                                    if all(x < spike.left - 48 or x > spike.right + 48
                                           for spike in self.spikes)]
                    if not safe_samples:
                        continue
                    chosen_x = min(safe_samples, key=lambda x: abs(x - raw_x))
                    candidates.append((abs(chosen_x - raw_x), chosen_x, int(platform.y)))
                if candidates:
                    _distance, cp_x, cp_y = min(candidates, key=lambda item: item[0])
                    normalized_checkpoints.append(Checkpoint(int(cp_x), int(cp_y)))
            self.checkpoints = normalized_checkpoints
        self.exit_rect = pygame.Rect(data["exit"][0], data["exit"][1], 54, 82)
        self.secret_rooms = [
            {"rect": pygame.Rect(x, y, w, h), "name": name, "found": False}
            for x, y, w, h, name in data.get("secrets", [])
        ]
        self.cassettes = []
        target_x = int(self.width * (0.27 + 0.045 * index))
        cassette_candidates = []
        for platform in safe_floor_platforms:
            if platform.w < 120:
                continue
            left = int(platform.x) + 30
            right = int(platform.x + platform.w) - 30
            if right < left:
                continue
            cassette_x = max(left, min(right, target_x))
            cassette_y = int(platform.y) - 34
            if any(spike.inflate(76, 24).collidepoint(cassette_x, cassette_y)
                   for spike in self.spikes):
                continue
            if any(abs(cassette_x - checkpoint.x) < 72 for checkpoint in self.checkpoints):
                continue
            cassette_candidates.append((abs(cassette_x - target_x), cassette_x, cassette_y))
        if cassette_candidates:
            _distance, cassette_x, cassette_y = min(cassette_candidates, key=lambda item: item[0])
        elif safe_floor_platforms:
            platform = max(safe_floor_platforms, key=lambda item: item.w)
            cassette_x = int(platform.x + platform.w / 2)
            cassette_y = int(platform.y) - 34
        else:
            cassette_x, cassette_y = self.spawn[0] + 30, self.spawn[1] - 34
        self.cassettes.append({
            "id": str(index), "x": float(cassette_x), "y": float(cassette_y),
            "rect": pygame.Rect(cassette_x - 20, cassette_y - 13, 40, 26),
            "collected": False,
        })
        if data.get("no_cassettes"):
            self.cassettes.clear()
        # Story fragments are no longer world collectibles; the campaign lore
        # is delivered through the safehouse crew dialogue instead.
        self.notes = []
        self.checkpoint_spawn = self.spawn
        self.elapsed = 0.0
        self.coin_doubler: CoinDoubler | None = None
        if index in (2, 5, 8):
            target_x = int(self.width * 0.58)
            item_candidates = []
            for platform in safe_floor_platforms:
                if platform.w < 120:
                    continue
                x = max(int(platform.x) + 38, min(int(platform.x + platform.w) - 38, target_x))
                if any(spike.left - 45 <= x <= spike.right + 45 for spike in self.spikes):
                    continue
                item_candidates.append((abs(x - target_x), x, int(platform.y) - 38))
            if item_candidates:
                _distance, item_x, item_y = min(item_candidates, key=lambda item: item[0])
                self.coin_doubler = CoinDoubler(float(item_x), float(item_y))

    def update(self, dt: float, target_x: float, target_y: float) -> None:
        self.elapsed += dt
        for platform in self.moving_platforms:
            platform.update(self.elapsed)
        for bridge in self.breakaway_platforms:
            bridge.update(dt)
        for laser in self.lasers:
            laser.update(self.elapsed)
        for saw in self.saws:
            saw.update(self.elapsed)
        self.solids = ([p.rect for p in self.platforms]
                       + [bridge.rect for bridge in self.breakaway_platforms if bridge.solid])
        for drone in self.drones:
            drone.update(dt, self.solids, target_x, target_y)
        for seeker in self.seekers:
            seeker.update(dt, target_x, target_y, self.solids)
        for spider in self.spiders:
            spider.update(dt, self.solids)
        for turret in self.turrets:
            shot = turret.update(dt, target_x, target_y, self.solids)
            if shot is not None:
                self.enemy_shots.append(shot)
        for shot in self.enemy_shots:
            shot.update(dt)
            if any(shot.rect.colliderect(solid) for solid in self.solids):
                shot.alive = False
        self.enemy_shots = [shot for shot in self.enemy_shots if shot.alive]
        if self.boss is not None:
            self.boss.update(dt, target_x, target_y)


class Player:
    def __init__(self, spawn: tuple[int, int], character_id: str = "runner"):
        self.character_id = character_id if character_id in CHARACTERS else "runner"
        self.w, self.h = 30, 43
        self.spawn = spawn
        self.x = float(spawn[0])
        self.y = float(spawn[1])
        self.vx = 0.0
        self.vy = 0.0
        self.facing = 1
        self.on_ground = False
        self.coyote = 0.0
        self.jump_buffer = 0.0
        self.dash_time = 0.0
        self.dash_cooldown = 0.0
        self.invuln = 0.0
        self.anim = 0.0
        self.hp = 3
        self.max_hp = 3
        self.dash_used = False
        self.jump_count = 0
        self.shoot_cooldown = 0.0
        self.flight_fuel = 1.65
        self.flight_fuel_max = 1.65
        self.stomp_grace = 0.0
        self.wall_jump_lock = 0.0
        self.touching_left = False
        self.touching_right = False
        self.wall_jump_count = 0
        self.wall_mastery = False
        self.air_overdrive = False
        self.dash_duration = 0.16
        self.dash_cooldown_base = 0.72
        self.extra_jumps = 0
        self.is_flying = False
        self.flight_requested = False
        # Browser touch input; desktop keyboard controls remain unchanged.
        self.mobile_axis = 0.0
        self.mobile_jump = False
        self.mobile_jump_held = False
        # Preserve a brief minimum hold after a touch tap, even if the finger
        # is lifted between browser frames (otherwise mobile jumps become tiny).
        self.mobile_jump_hold_timer = 0.0

    @property
    def rect(self) -> pygame.Rect:
        return pygame.Rect(round(self.x), round(self.y), self.w, self.h)

    def respawn(self, spawn: tuple[int, int], keep_hp: bool = True) -> None:
        old_hp = self.hp
        self.x, self.y = float(spawn[0]), float(spawn[1])
        self.vx = self.vy = 0.0
        self.on_ground = False
        self.coyote = self.jump_buffer = 0.0
        self.dash_time = 0.0
        self.dash_cooldown = 0.25
        self.invuln = 1.4
        self.hp = old_hp if keep_hp else self.max_hp
        self.dash_used = False
        self.jump_count = 0
        self.shoot_cooldown = 0.0
        self.flight_requested = False
        self.flight_fuel = self.flight_fuel_max
        self.stomp_grace = 0.0
        self.wall_jump_lock = 0.0
        self.touching_left = self.touching_right = False

    def update(self, dt: float, keys: pygame.key.ScancodeWrapper,
               level: Level, particles: list[Particle]) -> None:
        self.anim += dt
        self.invuln = max(0.0, self.invuln - dt)
        self.dash_cooldown = max(0.0, self.dash_cooldown - dt)
        self.dash_time = max(0.0, self.dash_time - dt)
        self.jump_buffer = max(0.0, self.jump_buffer - dt)
        self.mobile_jump_hold_timer = max(0.0, self.mobile_jump_hold_timer - dt)
        self.shoot_cooldown = max(0.0, self.shoot_cooldown - dt)
        self.stomp_grace = max(0.0, self.stomp_grace - dt)
        self.wall_jump_lock = max(0.0, self.wall_jump_lock - dt)

        left = keys[pygame.K_a] or keys[pygame.K_LEFT] or self.mobile_axis < -0.18
        right = keys[pygame.K_d] or keys[pygame.K_RIGHT] or self.mobile_axis > 0.18
        jump_held = (keys[pygame.K_SPACE] or keys[pygame.K_w] or keys[pygame.K_UP]
                     or self.mobile_jump_held or self.mobile_jump_hold_timer > 0.0)

        if left:
            self.facing = -1
        elif right:
            self.facing = 1

        if self.dash_time <= 0 and self.wall_jump_lock <= 0:
            speed_multiplier = 1.0
            if not self.on_ground and self.air_overdrive:
                speed_multiplier *= 1.18
            target = (int(right) - int(left)) * 310.0 * speed_multiplier
            accel = (1900.0 if self.on_ground else 1150.0) * speed_multiplier
            if target:
                self.vx += max(-accel * dt, min(accel * dt, target - self.vx))
            else:
                friction = 2200.0 if self.on_ground else 620.0
                if abs(self.vx) <= friction * dt:
                    self.vx = 0.0
                else:
                    self.vx -= math.copysign(friction * dt, self.vx)

        if self.on_ground:
            self.coyote = 0.105
            self.dash_used = False
            self.jump_count = 0
        else:
            self.coyote = max(0.0, self.coyote - dt)

        # Mobile jump is an auto-hop: while the jump button remains held,
        # queue another ground jump as soon as the player lands.
        if self.mobile_jump_held and self.on_ground and self.jump_buffer <= 0:
            self.jump_buffer = 0.12

        can_ground_jump = self.coyote > 0 and not level.walk_only
        max_jumps = 2 + self.extra_jumps if self.character_id == "jumper" else 1
        can_double_jump = not level.walk_only and self.character_id == "jumper" and self.jump_count < max_jumps
        can_wall_jump = level.wall_jump_enabled and not self.on_ground and (self.touching_left or self.touching_right)
        if self.jump_buffer > 0 and (can_ground_jump or can_wall_jump or can_double_jump):
            burst_color = CHARACTERS[self.character_id]["accent"]
            if can_ground_jump:
                # VANTA and CIPHER receive a campaign-specific lift in sectors 06–10
                # so the vertical routes remain fair without changing earlier worlds.
                vertical_boost = level.index >= 5 and self.character_id in ("runner", "shooter")
                self.vy = -800.0 if vertical_boost else -720.0
                self.jump_count += 1
            elif can_wall_jump:
                direction = 1 if self.touching_left else -1
                self.vx = direction * (535.0 if self.wall_mastery else 455.0)
                vertical_boost = level.index >= 5 and self.character_id in ("runner", "shooter")
                wall_launch = 790.0 if vertical_boost else 705.0 if self.wall_mastery else 650.0
                self.vy = -wall_launch
                self.facing = direction
                self.wall_jump_lock = 0.18
                self.wall_jump_count += 1
                self.jump_count = 0
                for _ in range(12):
                    particles.append(Particle(self.x + (self.w if direction > 0 else 0), self.y + self.h / 2,
                                              burst_color, random.uniform(-110, 110),
                                              random.uniform(-170, 30), 0.42, 3.5))
            else:
                self.vy = -700.0
                self.jump_count += 1
            self.on_ground = False
            self.coyote = 0.0
            self.jump_buffer = 0.0
            for _ in range(7):
                particles.append(Particle(self.x + self.w / 2, self.y + self.h,
                                          burst_color, random.uniform(-100, 100),
                                          random.uniform(-145, -25), 0.34, 3.2))

        if not jump_held and self.vy < -190:
            self.vy += 1750.0 * dt

        # Dash is triggered by a fresh key press in the main event loop.
        if self.dash_time <= 0:
            self.vy = min(900.0, self.vy + 1750.0 * dt)
        else:
            self.vy *= 0.94

        # AERIS applies lift after normal gravity, so holding Space really
        # produces upward acceleration instead of merely cancelling gravity.
        self.is_flying = False
        if self.character_id == "flyer":
            # AERIS only starts flying after a second, fresh jump-key press in
            # the air. Holding the first jump never spends flight fuel.
            if self.flight_requested and not self.on_ground and self.flight_fuel > 0:
                self.is_flying = True
                self.vy = max(-330.0, self.vy - 3100.0 * dt)
                self.flight_fuel = max(0.0, self.flight_fuel - dt)
                if self.flight_fuel <= 0.001:
                    self.flight_requested = False
            elif self.on_ground:
                self.flight_requested = False
                self.flight_fuel = min(self.flight_fuel_max,
                                       self.flight_fuel + 1.05 * dt)
            else:
                self.flight_fuel = min(self.flight_fuel_max,
                                       self.flight_fuel + 0.24 * dt)

        # Horizontal collision.
        self.x += self.vx * dt
        rect = self.rect
        for solid in level.solids:
            if rect.colliderect(solid):
                if self.vx > 0:
                    rect.right = solid.left
                elif self.vx < 0:
                    rect.left = solid.right
                self.x = float(rect.x)
                self.vx = 0.0
        probe = self.rect
        self.touching_left = level.wall_jump_enabled and any(
            probe.move(-3, 0).colliderect(solid) and probe.bottom > solid.top + 4
            and probe.top < solid.bottom - 4 for solid in level.solids)
        self.touching_right = level.wall_jump_enabled and any(
            probe.move(3, 0).colliderect(solid) and probe.bottom > solid.top + 4
            and probe.top < solid.bottom - 4 for solid in level.solids)
        if level.wall_jump_enabled and not self.on_ground and (self.touching_left or self.touching_right) and self.vy > 245:
            self.vy = min(self.vy, 205.0 if self.wall_mastery else 315.0)

        # Vertical collision.
        incoming_vertical_speed = self.vy
        self.y += self.vy * dt
        rect = self.rect
        self.on_ground = False
        for solid in level.solids:
            if rect.colliderect(solid):
                if self.vy > 0:
                    rect.bottom = solid.top
                    self.on_ground = True
                    self.dash_used = False
                    self.jump_count = 0
                elif self.vy < 0:
                    rect.top = solid.bottom
                self.y = float(rect.y)
                self.vy = 0.0

        if self.on_ground and incoming_vertical_speed > 120:
            feet = pygame.Rect(int(self.x), int(self.y + self.h - 3), self.w, 8)
            if any(feet.colliderect(pad) for pad in level.launch_pads):
                # A proper launch pad is reserved for a high route over a lethal pit.
                self.vy = -1080.0
                self.on_ground = False
                self.jump_count = 1
                for _ in range(12):
                    particles.append(Particle(self.x + self.w / 2, self.y + self.h,
                                              (91, 245, 226), random.uniform(-100, 100),
                                              random.uniform(80, 210), 0.38, 3.5))

        self.x = max(0.0, min(self.x, level.width - self.w))
        top_bound = float(getattr(level, "top_bound", 0.0))
        if self.y < top_bound:
            self.y = top_bound
            self.vy = max(0.0, self.vy)

    def begin_dash(self, particles: list[Particle]) -> None:
        if self.character_id == "runner" and self.dash_cooldown <= 0 and not self.dash_used:
            self.dash_time = self.dash_duration
            self.dash_cooldown = self.dash_cooldown_base
            self.dash_used = True
            self.vx = self.facing * 900.0
            self.vy = 0.0
            for _ in range(12):
                particles.append(Particle(self.x + self.w / 2, self.y + self.h / 2,
                                          CYAN, random.uniform(-220, 220),
                                          random.uniform(-100, 100), 0.28, 3.5))

    def draw(self, surface: pygame.Surface, camera_x: float, camera_y: float = 0.0) -> None:
        if self.invuln > 0 and int(self.invuln * 12) % 2 == 0:
            return
        x, y = int(self.x - camera_x), int(self.y - camera_y)
        # Trailing dash streak.
        if self.dash_time > 0:
            for i in range(4):
                alpha = 95 - i * 18
                trail = pygame.Surface((52 + i * 8, 28 + i * 5), pygame.SRCALPHA)
                pygame.draw.ellipse(trail, (55, 238, 227, alpha), trail.get_rect())
                surface.blit(trail, (x - 20 - i * 10 if self.facing > 0 else x - 15 + i * 10,
                                     y + 8 - i * 2))

        # Shadow / feet.
        pygame.draw.ellipse(surface, (4, 7, 17), (x - 5, y + 38, 40, 9))
        cfg = CHARACTERS[self.character_id]
        accent, accent2 = cfg["accent"], cfg["accent2"]
        body = pygame.Rect(x + 2, y + 8, 26, 31)
        pygame.draw.rect(surface, (15, 31, 48), body, border_radius=8)
        pygame.draw.rect(surface, accent, body, 2, border_radius=8)
        # Hood and visor are shared, while each class gets a distinct color.
        hood = pygame.Rect(x, y + 1, 30, 27)
        pygame.draw.rect(surface, (20, 35, 57), hood, border_radius=10)
        pygame.draw.rect(surface, accent, hood, 2, border_radius=10)
        visor = pygame.Rect(x + 5, y + 9, 20, 9)
        pygame.draw.rect(surface, (4, 11, 25), visor, border_radius=4)
        eye_x = x + (18 if self.facing > 0 else 8)
        pygame.draw.circle(surface, accent2, (eye_x, y + 13), 2)
        scarf_points = [(x + 6, y + 25), (x + 25, y + 24),
                        (x + 31 + (3 if self.facing > 0 else -3), y + 30),
                        (x + 16, y + 31)]
        pygame.draw.polygon(surface, accent2, scarf_points)
        if self.character_id == "jumper":
            # Split halo marks the extra mid-air jump.
            pygame.draw.arc(surface, accent2, (x - 5, y - 8, 40, 28), 0.15, 2.85, 2)
            pygame.draw.arc(surface, accent, (x - 5, y - 8, 40, 28), 3.35, 6.05, 2)
        elif self.character_id == "shooter":
            gun_x = x + (22 if self.facing > 0 else -8)
            pygame.draw.rect(surface, (49, 57, 77), (gun_x, y + 22, 16, 7), border_radius=2)
            pygame.draw.rect(surface, accent, (gun_x + (11 if self.facing > 0 else 0), y + 24, 5, 3))
        elif self.character_id == "flyer":
            wing_y = y + 17 + int(math.sin(self.anim * 13) * 3)
            wing_dir = 1 if self.facing > 0 else -1
            pygame.draw.polygon(surface, accent2,
                                [(x + 4, wing_y), (x - 12 * wing_dir, wing_y - 12),
                                 (x + 2, wing_y + 9)])
            pygame.draw.polygon(surface, accent2,
                                [(x + 26, wing_y), (x + 42 * wing_dir, wing_y - 12),
                                 (x + 28, wing_y + 9)])
            gun_x = x + (22 if self.facing > 0 else -8)
            pygame.draw.rect(surface, (49, 57, 77), (gun_x, y + 22, 16, 7), border_radius=2)
            pygame.draw.rect(surface, accent, (gun_x + (11 if self.facing > 0 else 0), y + 24, 5, 3))
        # Feet animate while moving.
        step = math.sin(self.anim * 15) * 2 if abs(self.vx) > 30 and self.on_ground else 0
        pygame.draw.rect(surface, (37, 71, 88), (x + 4, y + 36, 9, 6 + int(step)), border_radius=3)
        pygame.draw.rect(surface, (37, 71, 88), (x + 17, y + 36, 9, 6 - int(step)), border_radius=3)


def spike_hits_player(player_rect: pygame.Rect, spike: pygame.Rect) -> bool:
    """Check against the visible triangular teeth, not the whole spike strip.

    The old rectangular hitbox covered empty space between sloped spike sides,
    so it could hurt the player even when the sprite looked clear.
    """
    count = max(2, spike.w // 22)
    step = spike.w / count
    for i in range(count):
        x1 = spike.x + i * step
        x2 = spike.x + (i + 1) * step
        xm = (x1 + x2) * 0.5
        left = max(player_rect.left, int(x1))
        right = min(player_rect.right, int(x2))
        if left >= right:
            continue
        # The triangle is solid below its two sloping edges. Find the highest
        # edge point inside the player's horizontal span.
        samples = (left, right - 1, max(left, min(right - 1, int(xm))))
        highest_edge = spike.bottom
        half = max(1.0, (x2 - x1) * 0.5)
        for px in samples:
            edge_y = spike.bottom - (spike.bottom - spike.top) * (1.0 - abs(px - xm) / half)
            highest_edge = min(highest_edge, edge_y)
        if player_rect.bottom > highest_edge and player_rect.top < spike.bottom:
            return True
    return False


# -----------------------------------------------------------------------------
# Drawing helpers
# -----------------------------------------------------------------------------
def lerp_color(a: tuple[int, int, int], b: tuple[int, int, int], t: float):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def make_gradient() -> pygame.Surface:
    surf = pygame.Surface((WIDTH, HEIGHT))
    for y in range(HEIGHT):
        t = y / max(1, HEIGHT - 1)
        pygame.draw.line(surf, lerp_color(BG_TOP, BG_BOTTOM, t), (0, y), (WIDTH, y))
    return surf


@lru_cache(maxsize=1024)
def _render_text(font: pygame.font.Font, text: str,
                 color: tuple[int, int, int]) -> pygame.Surface:
    return font.render(text, True, color)


def draw_text(surface: pygame.Surface, font: pygame.font.Font, text: str,
              color: tuple[int, int, int], pos: tuple[int, int],
              center: bool = False, shadow: bool = False) -> pygame.Rect:
    text = localize(text)
    color = tuple(color)
    image = _render_text(font, text, color)
    rect = image.get_rect()
    if center:
        rect.center = pos
    else:
        rect.topleft = pos
    if shadow:
        shadow_image = _render_text(font, text, (0, 0, 0))
        shadow_rect = rect.copy()
        shadow_rect.x += 2
        shadow_rect.y += 3
        surface.blit(shadow_image, shadow_rect)
    surface.blit(image, rect)
    return rect


_GLOW_CACHE: dict[tuple[tuple[int, int, int], int], pygame.Surface] = {}
_PLATFORM_SURFACE_CACHE: dict[tuple[int, int, tuple[int, int, int], int, str], pygame.Surface] = {}

def draw_glow(surface: pygame.Surface, x: int, y: int,
              color: tuple[int, int, int], radius: int) -> None:
    # Glows are static textures. Building an alpha surface for every coin,
    # enemy and projectile on every frame was needlessly expensive.
    key = (tuple(color), int(radius))
    glow = _GLOW_CACHE.get(key)
    if glow is None:
        glow = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
        for r in range(radius, 2, -4):
            alpha = max(2, int(22 * (r / radius) ** 2))
            pygame.draw.circle(glow, (*color, alpha), (radius, radius), r)
        _GLOW_CACHE[key] = glow
    surface.blit(glow, (x - radius, y - radius), special_flags=pygame.BLEND_RGBA_ADD)


def draw_coin(surface: pygame.Surface, coin: Coin, camera_x: float, now: float,
              accent: tuple[int, int, int], camera_y: float = 0.0) -> None:
    if coin.collected:
        return
    x = int(coin.x - camera_x)
    if x < -30 or x > WIDTH + 30:
        return
    y = int(coin.y + math.sin(now * 4 + coin.phase) * 5 - camera_y)
    pulse = 1.0 + 0.12 * math.sin(now * 7 + coin.phase)
    r = int(9 * pulse)
    draw_glow(surface, x, y, accent, 22)
    pygame.draw.circle(surface, (255, 240, 178), (x, y), r + 2, 1)
    pygame.draw.polygon(surface, accent,
                        [(x, y - r), (x + r, y), (x, y + r), (x - r, y)])
    pygame.draw.circle(surface, (255, 255, 230), (x - 2, y - 2), 2)


def draw_drone(surface: pygame.Surface, drone: Drone, camera_x: float,
               accent2: tuple[int, int, int], camera_y: float = 0.0) -> None:
    if not drone.alive:
        return
    x = int(drone.x - camera_x)
    y = int(drone.y + math.sin(drone.phase) * 3 - camera_y)
    drone_accent = (255, 105, 112) if drone.alert > 0.12 else accent2
    draw_glow(surface, x, y, drone_accent, 34 if drone.alert > 0.12 else 28)
    shell = pygame.Rect(x - 18, y - 12, 36, 24)
    pygame.draw.rect(surface, (31, 28, 51), shell, border_radius=9)
    pygame.draw.rect(surface, drone_accent, shell, 2, border_radius=9)
    pygame.draw.line(surface, (165, 178, 205), (x - 12, y - 13), (x - 18, y - 20), 2)
    pygame.draw.line(surface, (165, 178, 205), (x + 12, y - 13), (x + 18, y - 20), 2)
    pygame.draw.circle(surface, (255, 237, 235), (x, y), 5)
    pygame.draw.circle(surface, drone_accent, (x, y), 3)
    pygame.draw.line(surface, (8, 12, 28), (x - 11, y + 16), (x + 11, y + 16), 2)
    if drone.alert > 0.12:
        pygame.draw.circle(surface, drone_accent, (x, y), 25, 1)


def draw_seeker(surface: pygame.Surface, seeker: Seeker, camera_x: float,
                accent: tuple[int, int, int], camera_y: float = 0.0) -> None:
    if not seeker.alive:
        return
    x = int(seeker.x - camera_x)
    y = int(seeker.y + math.sin(seeker.phase * 1.8) * 3 - camera_y)
    draw_glow(surface, x, y, accent, 36)
    pygame.draw.circle(surface, (30, 25, 48), (x, y), 16)
    pygame.draw.circle(surface, accent, (x, y), 15, 2)
    # Broken, rotating outer ring makes this enemy visually distinct from drones.
    angle = seeker.phase * 1.4
    for i in range(4):
        a = angle + i * math.pi / 2
        p1 = (int(x + math.cos(a) * 19), int(y + math.sin(a) * 19))
        p2 = (int(x + math.cos(a + 0.42) * 24), int(y + math.sin(a + 0.42) * 24))
        pygame.draw.line(surface, WHITE, p1, p2, 3)
    pygame.draw.circle(surface, (255, 247, 225), (x, y), 6)
    pygame.draw.circle(surface, accent, (x, y), 3)


def draw_spider(surface: pygame.Surface, spider: Spider, camera_x: float, accent, camera_y: float = 0.0) -> None:
    if not spider.alive:
        return
    x, y = int(spider.x - camera_x), int(spider.y - camera_y)
    draw_glow(surface, x, y, accent, 28)
    pygame.draw.circle(surface, (24, 28, 48), (x, y), 12)
    pygame.draw.circle(surface, accent, (x, y), 11, 2)
    for side in (-1, 1):
        for dy in (-7, 0, 7):
            pygame.draw.line(surface, accent, (x + side * 7, y + dy),
                             (x + side * 18, y + dy + side * 4), 2)
    pygame.draw.circle(surface, WHITE, (x - 3, y - 2), 2)
    pygame.draw.circle(surface, WHITE, (x + 3, y - 2), 2)


def draw_turret(surface: pygame.Surface, turret: Turret, camera_x: float, accent, camera_y: float = 0.0) -> None:
    if not turret.alive:
        return
    x, y = int(turret.x - camera_x), int(turret.y - camera_y)
    draw_glow(surface, x, y, accent, 32)
    body = pygame.Rect(x - 17, y - 16, 34, 32)
    pygame.draw.rect(surface, (31, 28, 49), body, border_radius=5)
    pygame.draw.rect(surface, accent, body, 2, border_radius=5)
    pygame.draw.circle(surface, (255, 228, 226), (x, y), 6)
    pygame.draw.circle(surface, accent, (x, y), 3)
    pygame.draw.line(surface, accent, (x, y + 16), (x, y + 22), 3)


def draw_secret_marker(surface: pygame.Surface, secret: dict, camera_x: float, now: float, accent, camera_y: float = 0.0) -> None:
    if secret["found"]:
        return
    rect = secret["rect"]
    x = rect.centerx - camera_x
    if -140 < x < WIDTH + 140:
        pulse = int(70 + 35 * math.sin(now * 2.4))
        r = pygame.Rect(int(x - rect.w / 2), int(rect.y - camera_y), rect.w, rect.h)
        pygame.draw.rect(surface, (*accent, pulse), r, 2, border_radius=5)
        pygame.draw.line(surface, accent, (r.centerx, r.top + 8), (r.centerx, r.bottom - 8), 2)


def draw_projectile(surface: pygame.Surface, shot: Projectile, camera_x: float, camera_y: float = 0.0) -> None:
    x, y = int(shot.x - camera_x), int(shot.y - camera_y)
    fade = max(0.18, min(1.0, shot.life / 0.22))
    radius = max(1, int(shot.radius * fade))
    if shot.radius >= 10 and abs(shot.vy) < 1.0:
        draw_glow(surface, x, y, shot.color, max(24, int(34 * fade)))
        pygame.draw.ellipse(surface, shot.color, (x - 19, y - 7, 38, 14))
        pygame.draw.line(surface, WHITE, (x - 13, y), (x + 13, y), 2)
        return
    draw_glow(surface, x, y, shot.color, max(2, int((20 if shot.radius <= 6 else 25) * fade)))
    pygame.draw.circle(surface, shot.color, (x, y), radius)
    pygame.draw.circle(surface, WHITE, (x - 2, y - 2), max(1, radius // 2))


def draw_boss(surface: pygame.Surface, boss: Boss, camera_x: float, camera_y: float = 0.0) -> None:
    if not boss.active or boss.defeated:
        return
    x, y = int(boss.x - camera_x), int(boss.y - camera_y)
    phase_two = boss.hp <= boss.max_hp // 2
    if boss.variant == "warden":
        core = (105, 244, 255) if not phase_two else (240, 255, 255)
        shell_color = (18, 42, 67) if not phase_two else (28, 63, 88)
    elif boss.variant == "arena":
        core = (255, 203, 91) if not phase_two else (255, 130, 75)
        shell_color = (54, 43, 29) if not phase_two else (71, 35, 25)
    else:
        core = (255, 65, 108) if phase_two else (255, 119, 91)
        shell_color = (45, 28, 53) if phase_two else (27, 37, 58)
    if boss.state.startswith("windup") or boss.state == "charge":
        draw_glow(surface, x, y, core, 100 if boss.state == "charge" else 70)
    else:
        draw_glow(surface, x, y, core, 58)
    # Floating armor, broad shoulders and a split mechanical crown.
    pygame.draw.polygon(surface, shell_color,
                        [(x - 35, y - 40), (x - 52, y - 60), (x - 19, y - 53),
                         (x, y - 65), (x + 19, y - 53), (x + 52, y - 60),
                         (x + 35, y - 40), (x + 43, y + 34), (x + 22, y + 52),
                         (x - 22, y + 52), (x - 43, y + 34)])
    pygame.draw.polygon(surface, (112, 75, 104) if phase_two else (69, 96, 119),
                        [(x - 35, y - 40), (x - 52, y - 60), (x - 19, y - 53),
                         (x, y - 65), (x + 19, y - 53), (x + 52, y - 60),
                         (x + 35, y - 40), (x + 43, y + 34), (x + 22, y + 52),
                         (x - 22, y + 52), (x - 43, y + 34)], 3)
    # Side armor and claws.
    pygame.draw.rect(surface, shell_color, (x - 61, y - 17, 23, 43), border_radius=7)
    pygame.draw.rect(surface, shell_color, (x + 38, y - 17, 23, 43), border_radius=7)
    pygame.draw.line(surface, core, (x - 51, y + 20), (x - 62, y + 39), 4)
    pygame.draw.line(surface, core, (x + 51, y + 20), (x + 62, y + 39), 4)
    # Faceplate and eyes.
    face = pygame.Rect(x - 30, y - 29, 60, 47)
    pygame.draw.rect(surface, (7, 12, 29), face, border_radius=12)
    pygame.draw.rect(surface, core, face, 2, border_radius=12)
    eye_y = y - 10
    pygame.draw.line(surface, core, (x - 21, eye_y), (x - 7, eye_y), 5)
    pygame.draw.line(surface, core, (x + 7, eye_y), (x + 21, eye_y), 5)
    pygame.draw.circle(surface, WHITE, (x, y + 7), 5)
    pygame.draw.circle(surface, core, (x, y + 7), 3)
    if boss.variant == "warden":
        # Three orbital relays make the final boss visually distinct from THE CORE.
        for i in range(3):
            angle = boss.phase * (1.0 if i % 2 == 0 else -1.2) + i * math.tau / 3
            ox = x + int(math.cos(angle) * 76)
            oy = y + int(math.sin(angle) * 54)
            pygame.draw.circle(surface, (22, 62, 82), (ox, oy), 13)
            pygame.draw.circle(surface, core, (ox, oy), 8, 2)
            pygame.draw.circle(surface, WHITE, (ox, oy), 2)
        pygame.draw.polygon(surface, core,
                            [(x, y - 82), (x + 12, y - 65), (x, y - 52), (x - 12, y - 65)], 2)
    elif boss.variant == "arena":
        pygame.draw.rect(surface, core, (x - 24, y - 5, 48, 10), border_radius=4)
        pygame.draw.circle(surface, WHITE, (x, y), 5)
    # Visible wind-up cue.
    if boss.state.startswith("windup"):
        pygame.draw.circle(surface, core, (x, y), 73, 2)
        pygame.draw.arc(surface, WHITE, (x - 78, y - 78, 156, 156),
                        boss.phase, boss.phase + 2.2, 3)
    if boss.state == "windup_slam":
        warning_y = 482 if boss.variant == "arena" else 457
        pygame.draw.line(surface, core, (x - 170, warning_y), (x + 170, warning_y), 2)
        for side in (-1, 1):
            marker_x = x + side * 150
            pygame.draw.circle(surface, WHITE, (marker_x, warning_y), 5, 2)
            pygame.draw.line(surface, core, (marker_x - 7, warning_y - 8),
                             (marker_x + 7, warning_y + 8), 2)
    if boss.flash > 0:
        pygame.draw.circle(surface, WHITE, (x, y), 58, 3)


def draw_platform(surface: pygame.Surface, p: Platform, camera_x: float,
                  accent: tuple[int, int, int], level_index: int = 5,
                  graphics_mode: str = "detail", camera_y: float = 0.0) -> None:
    x = int(p.x - camera_x)
    if x > WIDTH or x + p.w + 4 < 0:
        return
    # Each sector has its own baked platform material. Rendering remains one
    # cached blit per platform per frame, so richer art does not add a trail of
    # Python draw calls while the player is moving.
    y = int(p.y - camera_y)
    width, height = int(p.w), int(p.h)
    style = int(level_index) if 0 <= int(level_index) <= 4 else 5
    quality = "performance" if graphics_mode == "performance" else "detail"
    key = (width, height, tuple(accent), style, quality)
    tile = _PLATFORM_SURFACE_CACHE.get(key)
    if tile is None:
        tile = pygame.Surface((width + 4, height + 7)).convert()
        transparent = (1, 2, 3)
        tile.fill(transparent)
        tile.set_colorkey(transparent)
        rect = pygame.Rect(0, 0, width, height)
        shadow_rect = pygame.Rect(4, 7, width, height)
        pygame.draw.rect(tile, (4, 8, 18), shadow_rect, border_radius=4)

        if quality == "performance" and style != 0:
            pygame.draw.rect(tile, (13, 21, 35), rect, border_radius=3)
            pygame.draw.rect(tile, (42, 62, 82), rect, 1, border_radius=3)
            pygame.draw.line(tile, accent, (3, 1), (width - 3, 1), 2)
        elif style == 0:
            # RUINED SIGNAL STONE: square-cut blocks, worn seams and a living cyan edge.
            pygame.draw.rect(tile, (27, 39, 51), rect)
            pygame.draw.rect(tile, (75, 100, 105), rect, 1)
            pygame.draw.line(tile, (103, 209, 187), (3, 1), (width - 3, 1), 3)
            pygame.draw.line(tile, (46, 68, 78), (4, 5), (width - 4, 5), 1)
            if height > 24:
                for px in range(8, width - 4, 34):
                    pygame.draw.line(tile, (52, 72, 82), (px, 8), (px, height - 5), 1)
                    pygame.draw.line(tile, (104, 125, 124), (px + 4, 11),
                                     (min(width - 5, px + 18), 11), 1)
                    pygame.draw.rect(tile, (19, 31, 44),
                                     (px + 4, 18, min(20, max(3, width - px - 8)),
                                      max(3, height - 26)), 1)
                pygame.draw.line(tile, (13, 23, 34), (4, height - 3),
                                 (width - 4, height - 3), 2)
            else:
                for px in range(12, width - 5, 28):
                    pygame.draw.line(tile, (57, 82, 91), (px, 5),
                                     (min(width - 4, px + 8), height - 4), 1)
                    pygame.draw.rect(tile, (16, 29, 42), (px + 13, 6, 5, 4))

        elif style == 1:
            # COLD INDUSTRY: bolted grating, reinforced ribs and warning paint.
            pygame.draw.rect(tile, (17, 29, 43), rect, border_radius=3)
            pygame.draw.rect(tile, (62, 77, 91), rect, 2, border_radius=3)
            pygame.draw.line(tile, accent, (3, 1), (width - 3, 1), 3)
            for px in range(12, width - 5, 19):
                pygame.draw.line(tile, (41, 61, 76),
                                 (px, 8), (px, max(8, height - 5)), 1)
            for px in range(10, width - 12, 42):
                pygame.draw.rect(tile, (29, 48, 63),
                                 (px, 8, min(30, width - px - 5), max(4, height - 15)), 1)
                pygame.draw.circle(tile, (125, 139, 145), (px + 3, 6), 1)
                pygame.draw.circle(tile, (125, 139, 145), (min(width - 4, px + 25), 6), 1)
            for px in range(8, width - 8, 34):
                pygame.draw.line(tile, (211, 151, 79),
                                 (px, max(8, height - 5)),
                                 (min(width - 5, px + 10), max(8, height - 5)), 2)

        elif style == 2:
            # DROWNED MEMORY: framed observation glass with water-dark panels,
            # cyan seals and a few trapped bubbles inside thick support beams.
            pygame.draw.rect(tile, (5, 30, 47), rect, border_radius=4)
            pygame.draw.rect(tile, (37, 91, 111), rect, 2, border_radius=4)
            pygame.draw.line(tile, (83, 202, 211), (4, 1), (width - 4, 1), 3)
            if height > 30:
                for px in range(8, width - 8, 48):
                    pane_w = min(38, width - px - 5)
                    pygame.draw.rect(tile, (8, 45, 61),
                                     (px, 11, pane_w, height - 22), border_radius=3)
                    pygame.draw.rect(tile, (42, 112, 131),
                                     (px, 11, pane_w, height - 22), 1, border_radius=3)
                    pygame.draw.line(tile, (75, 157, 173),
                                     (px + 5, 15), (px + pane_w - 5, 15), 1)
                    pygame.draw.circle(tile, (71, 174, 190),
                                       (px + pane_w // 2, height - 12), 2, 1)
            else:
                for px in range(12, width - 8, 36):
                    pygame.draw.line(tile, (23, 78, 96),
                                     (px, 6), (px + 12, height - 5), 1)
                    pygame.draw.circle(tile, (88, 187, 199), (px + 4, 7), 1)

        elif style == 3:
            # EMPTY DISTRICT: fractured rooftop concrete, exposed seams,
            # chipped edges and occasional moss caught in the cracks.
            pygame.draw.rect(tile, (26, 34, 43), rect, border_radius=2)
            pygame.draw.rect(tile, (73, 83, 91), rect, 1, border_radius=2)
            pygame.draw.line(tile, (117, 151, 128), (4, 1), (width - 4, 1), 2)
            pygame.draw.line(tile, (46, 58, 68), (5, 6), (width - 5, 6), 1)
            for px in range(20, width - 10, 52):
                seam_y = 12 + (px // 52 % 2) * 5
                if seam_y < height - 4:
                    pygame.draw.line(tile, (13, 23, 32),
                                     (px, seam_y), (px + 8, min(height - 4, seam_y + 8)), 2)
                pygame.draw.line(tile, (52, 67, 73),
                                 (px + 12, 9), (px + 27, 9), 1)
                if height > 35:
                    pygame.draw.rect(tile, (17, 28, 36),
                                     (px + 4, 24, 18, 13), 1)
            for px in range(13, width - 8, 61):
                pygame.draw.circle(tile, (112, 128, 118), (px, 5), 1)

        elif style == 4:
            # BLACK SUN / CORE APPROACH: containment deck plating, recessed
            # service panels, cyan power rails and restrained red warning cuts.
            pygame.draw.rect(tile, (8, 17, 32), rect, border_radius=3)
            pygame.draw.rect(tile, (49, 65, 83), rect, 2, border_radius=3)
            pygame.draw.line(tile, (85, 192, 207), (3, 1), (width - 3, 1), 3)
            pygame.draw.line(tile, (113, 48, 68), (5, 5), (width - 5, 5), 1)
            for px in range(10, width - 8, 44):
                panel_w = min(31, width - px - 5)
                pygame.draw.rect(tile, (13, 29, 45),
                                 (px, 10, panel_w, max(4, height - 16)), 1, border_radius=2)
                pygame.draw.line(tile, (34, 69, 87),
                                 (px + 4, 12), (px + panel_w - 4, 12), 1)
                pygame.draw.circle(tile, (75, 176, 190), (px + 4, 7), 1)
                if height > 35:
                    pygame.draw.line(tile, (32, 93, 113),
                                     (px + panel_w // 2, 18),
                                     (px + panel_w // 2, height - 6), 2)
            for px in range(18, width - 8, 58):
                pygame.draw.line(tile, (142, 61, 78),
                                 (px, max(8, height - 5)),
                                 (min(width - 5, px + 7), max(8, height - 5)), 2)

        else:
            # Later sectors keep their established industrial base material.
            pygame.draw.rect(tile, (17, 26, 45), rect, border_radius=4)
            pygame.draw.rect(tile, (37, 55, 75), rect, 1, border_radius=4)
            pygame.draw.line(tile, accent, (3, 0), (width - 3, 0), 3)
            pygame.draw.line(tile, (76, 103, 126), (5, 4), (width - 5, 4), 1)
            pygame.draw.line(tile, (7, 12, 25), (4, height - 3),
                             (width - 4, height - 3), 2)
            for px in range(18, width - 8, 42):
                pygame.draw.rect(tile, (22, 37, 57),
                                 (px, 8, 25, max(8, height - 15)), 1, border_radius=2)
                pygame.draw.line(tile, (40, 58, 79), (px + 4, 12), (px + 15, 12), 1)
                pygame.draw.circle(tile, (91, 119, 139), (px + 3, 5), 1)
                pygame.draw.circle(tile, (8, 14, 27), (px + 20, 5), 1)

        _PLATFORM_SURFACE_CACHE[key] = tile
    surface.blit(tile, (x, y))

def draw_spikes(surface: pygame.Surface, spike: pygame.Rect, camera_x: float,
                accent2: tuple[int, int, int], camera_y: float = 0.0) -> None:
    spike = spike.move(0, -int(camera_y))
    x = int(spike.x - camera_x)
    if x > WIDTH or x + spike.w < 0:
        return
    count = max(2, spike.w // 22)
    step = spike.w / count
    for i in range(count):
        x1 = int(x + i * step)
        x2 = int(x + (i + 1) * step)
        xm = (x1 + x2) // 2
        points = [(x1, spike.bottom), (xm, spike.top), (x2, spike.bottom)]
        pygame.draw.polygon(surface, (43, 24, 45), points)
        pygame.draw.lines(surface, accent2, False,
                          [(x1, spike.bottom), (xm, spike.top), (x2, spike.bottom)], 2)


def draw_saw_hazard(surface: pygame.Surface, saw: SawHazard, camera_x: float,
                    now: float, accent: tuple[int, int, int],
                    detailed: bool = True, camera_y: float = 0.0) -> None:
    """Draw a readable industrial saw with a cable/mount and rotating teeth."""
    cx = int(saw.center_x - camera_x)
    cy = int(saw.center_y - camera_y)
    radius = saw.radius
    if cx < -radius - 330 or cx > WIDTH + radius + 330:
        return

    if saw.kind == "swing":
        ax, ay = int(saw.x - camera_x), int(saw.y - camera_y)
        pygame.draw.line(surface, (13, 22, 34), (ax, ay), (cx, cy), 8)
        pygame.draw.line(surface, (91, 113, 127), (ax, ay), (cx, cy), 3)
        pygame.draw.line(surface, (34, 59, 70), (ax - 1, ay), (cx - 1, cy), 1)
        mount = pygame.Rect(ax - 20, ay - 8, 40, 16)
        pygame.draw.rect(surface, (19, 31, 45), mount, border_radius=4)
        pygame.draw.rect(surface, (102, 128, 143), mount, 2, border_radius=4)
        for bolt_x in (ax - 12, ax + 12):
            pygame.draw.circle(surface, (177, 190, 190), (bolt_x, ay), 2)
        pygame.draw.circle(surface, accent, (ax, ay), 6, 2)
        pygame.draw.circle(surface, (8, 16, 27), (ax, ay), 3)
    else:
        # A recessed drive housing makes fixed blades feel bolted into the deck.
        housing = pygame.Rect(cx - radius - 13, cy + radius - 3, radius * 2 + 26, 17)
        pygame.draw.rect(surface, (13, 24, 36), housing, border_radius=4)
        pygame.draw.rect(surface, (71, 99, 113), housing, 2, border_radius=4)
        pygame.draw.line(surface, accent, (housing.x + 7, housing.y + 3),
                         (housing.right - 7, housing.y + 3), 2)
        for bolt_x in (housing.x + 7, housing.right - 7):
            pygame.draw.circle(surface, (172, 183, 185), (bolt_x, housing.centery), 2)

    # Layered steel rim, individual teeth and a spinning inner rotor.
    pygame.draw.circle(surface, (7, 15, 27), (cx, cy), radius + 7)
    pygame.draw.circle(surface, (75, 103, 119), (cx, cy), radius + 5, 2)
    pygame.draw.circle(surface, (21, 35, 49), (cx, cy), radius + 1)
    teeth = 12 if detailed else 8
    for tooth in range(teeth):
        angle = saw.rotation + math.tau * tooth / teeth
        half = 0.105 if detailed else 0.13
        inner = radius - 1
        outer = radius + (8 if detailed else 6)
        points = [
            (int(cx + math.cos(angle - half) * inner),
             int(cy + math.sin(angle - half) * inner)),
            (int(cx + math.cos(angle) * outer),
             int(cy + math.sin(angle) * outer)),
            (int(cx + math.cos(angle + half) * inner),
             int(cy + math.sin(angle + half) * inner)),
        ]
        pygame.draw.polygon(surface, (177, 190, 190), points)
        pygame.draw.lines(surface, (63, 84, 99), True, points, 1)
    pygame.draw.circle(surface, (125, 147, 155), (cx, cy), radius - 2, 2)
    if detailed:
        for spoke in range(6):
            angle = saw.rotation * 0.72 + math.tau * spoke / 6
            end = (int(cx + math.cos(angle) * (radius - 8)),
                   int(cy + math.sin(angle) * (radius - 8)))
            pygame.draw.line(surface, (87, 113, 128), (cx, cy), end, 2)
    pygame.draw.circle(surface, (15, 29, 43), (cx, cy), 9)
    pygame.draw.circle(surface, accent, (cx, cy), 6, 2)
    pygame.draw.circle(surface, (222, 232, 224), (cx, cy), 2)
    if int(now * 5 + saw.x * 0.01) % 2 == 0:
        pygame.draw.circle(surface, (255, 174, 87), (cx, cy), radius + 10, 1)


def draw_checkpoint(surface: pygame.Surface, cp: Checkpoint, camera_x: float,
                    accent: tuple[int, int, int], now: float, camera_y: float = 0.0) -> None:
    x = cp.x - camera_x
    if x < -40 or x > WIDTH + 40:
        return
    screen_y = int(cp.y - camera_y)
    color = accent if cp.active else (94, 109, 133)
    pygame.draw.line(surface, (95, 113, 137), (int(x), screen_y - 58),
                     (int(x), screen_y), 3)
    wave = math.sin(now * 4 + cp.x) * 5
    flag = [(int(x), screen_y - 56), (int(x + 29 + wave), screen_y - 48),
            (int(x), screen_y - 38)]
    pygame.draw.polygon(surface, color, flag)
    if cp.active:
        draw_glow(surface, int(x + 8), screen_y - 47, accent, 20)
        pygame.draw.circle(surface, WHITE, (int(x), screen_y - 57), 3)

def draw_exit(surface: pygame.Surface, rect: pygame.Rect, camera_x: float,
              accent: tuple[int, int, int], now: float, camera_y: float = 0.0) -> None:
    rect = rect.move(0, -int(camera_y))
    x = int(rect.x - camera_x)
    if x < -100 or x > WIDTH + 100:
        return
    center = (x + rect.w // 2, rect.y + rect.h // 2)
    draw_glow(surface, center[0], center[1], accent, 66)
    frame = pygame.Rect(x, rect.y, rect.w, rect.h)
    pygame.draw.rect(surface, (14, 21, 40), frame, border_radius=25)
    pygame.draw.rect(surface, accent, frame, 3, border_radius=25)
    inner = frame.inflate(-13, -13)
    pygame.draw.rect(surface, (8, 12, 28), inner, border_radius=20)
    pulse = 3 + int(2 * math.sin(now * 6))
    pygame.draw.ellipse(surface, accent, inner.inflate(-13 + pulse, -8 + pulse), 2)
    pygame.draw.line(surface, WHITE, (center[0], rect.y + 18),
                     (center[0], rect.bottom - 18), 1)


# -----------------------------------------------------------------------------
# Main game
# -----------------------------------------------------------------------------
_BACKGROUND_WASH_CACHE: dict[tuple[tuple[int, int, int], tuple[int, int, int]], pygame.Surface] = {}
_BACKGROUND_SMOKE_CACHE: dict[tuple[int, int, int], pygame.Surface] = {}

class Game:
    def __init__(self):
        # Keep the browser mixer lightweight: mono at 22.05 kHz uses
        # substantially less processing than 44.1 kHz stereo. A larger buffer
        # gives the WebAssembly audio callback more room during busy frames.
        if sys.platform == "emscripten":
            mixer_config = {"frequency": 22050, "size": -16, "channels": 1, "buffer": 2048}
        else:
            mixer_config = {"frequency": 22050, "size": -16, "channels": 1, "buffer": 512}
        try:
            pygame.mixer.pre_init(**mixer_config)
        except pygame.error:
            pass
        pygame.init()
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(**mixer_config)
        except pygame.error:
            pass
        pygame.display.set_caption(TITLE + "  |  v2.0")
        self.fullscreen = False
        self.show_fps = False
        self.windowed_size = (WIDTH, HEIGHT)
        self.display = self.create_display()
        # All game drawing stays at a fixed logical resolution. The final frame
        # is scaled into the window/monitor viewport, avoiding SCALED-mode
        # fullscreen bugs and stretched coordinates after F11.
        self.screen = pygame.Surface((WIDTH, HEIGHT))
        self.viewport = pygame.Rect(0, 0, WIDTH, HEIGHT)
        self.clock = pygame.time.Clock()
        self.running = True
        self.gradient = make_gradient()
        self.surface_grain = self.make_surface_grain()
        self.vignette = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        pygame.draw.rect(self.vignette, (0, 0, 0, 62), (0, 0, WIDTH, 35))
        pygame.draw.rect(self.vignette, (0, 0, 0, 48), (0, HEIGHT - 42, WIDTH, 42))
        self.pause_overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.pause_overlay.fill((3, 5, 16, 190))
        self.level_banner_surface = pygame.Surface((WIDTH, 105), pygame.SRCALPHA)
        # The skyline is pre-rendered once per sector. Windows are baked into
        # the buildings, so they can never flicker or drift independently.
        self.skyline_layers = [self.make_skyline(i) for i in range(len(LEVELS))]
        # Arial has more balanced proportions and remains readable after browser scaling.
        self.font_xs = pygame.font.SysFont("arial", 14, bold=True)
        self.font_s = pygame.font.SysFont("arial", 17, bold=True)
        self.font_m = pygame.font.SysFont("arial", 23, bold=True)
        self.font_l = pygame.font.SysFont("arial", 38, bold=True)
        self.font_xl = pygame.font.SysFont("arial", 70, bold=True)
        self.font_title = pygame.font.SysFont("arial", 84, bold=True)
        self.stars = []
        rng = random.Random(167)
        for _ in range(64 if sys.platform == "emscripten" else 100):
            self.stars.append((rng.randrange(0, 5000), rng.randrange(20, 440),
                               rng.choice([0.08, 0.14, 0.22, 0.32]),
                               rng.randrange(1, 3), rng.random() * math.tau))
        self.browser_save_key = "oxygen_savegame_v2"
        self.browser_owner_marker_key = "oxygen_owner_save_recovered_v1"
        self.browser_storage = None
        self.browser_storage_error = None
        self.browser_window = None
        self.mobile_controls_element = None
        self.mobile_action_element = None
        self.mobile_jump_element = None
        self.mobile_map_element = None
        self._mobile_ui_state = None
        self.mobile_fire = False
        self.migrate_legacy_seed = False
        self.keep_legacy_seed = False
        if sys.platform == "emscripten":
            # Pygbag's documented browser persistence API. localStorage is
            # isolated per browser profile and is synchronous, so coin pickups
            # are committed before the frame continues.
            try:
                import platform as browser_platform
                self.browser_window = browser_platform.window
                document = self.browser_window.document
                self.mobile_controls_element = document.getElementById("mobile-controls")
                self.mobile_action_element = document.getElementById("mobile-fire")
                self.mobile_jump_element = document.getElementById("mobile-jump")
                self.mobile_map_element = document.getElementById("mobile-map")
                self.browser_storage = self.browser_window.localStorage
                query = str(browser_platform.window.location.search or "")
                self.migrate_legacy_seed = "keep_legacy_save=1" in query
                self.keep_legacy_seed = (
                    self.migrate_legacy_seed
                    or str(self.browser_storage.getItem(self.browser_owner_marker_key)) == "1"
                )
                if self.migrate_legacy_seed:
                    # Remember that this profile intentionally owns the
                    # recovered legacy save, even after the URL is cleaned.
                    self.browser_storage.setItem(self.browser_owner_marker_key, "1")
            except Exception as exc:
                self.browser_storage_error = str(exc)
            # Keep the previous file path only as a one-time migration source.
            self.save_path = Path("/data/savegame.json")
            try:
                self.save_path.parent.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass
        else:
            self.save_path = Path(__file__).with_name("savegame.json")
        self.save_data = self.load_save_data()
        self.graphics_mode = self.save_data.get("graphics_mode", "detail")
        self.settings_return_mode = "menu"
        self.settings_selection = 1 if self.graphics_mode == "detail" else 0
        self.language = self.save_data.get("language", "en")
        set_language(self.language)
        self.character_selected = bool(self.save_data.get("character_selected", False))
        saved_character = self.save_data.get("selected_character", "runner")
        self.character_index = CHARACTER_IDS.index(saved_character) if saved_character in CHARACTER_IDS else 0
        self.pending_start_level: int | None = None
        self.collected_coin_keys = set(self.save_data.get("collected_coins", []))
        self.total_coins = int(self.save_data.get("coins", 0))
        self.apply_pending_achievement_rewards()
        self.mode = "menu"
        self.autumn_hills_scene: AutumnHillsScene | None = None
        self.awakening_scene: AwakeningScene | None = None
        self.awakening_door_solid: pygame.Rect | None = None
        self.awakening_door_platform: Platform | None = None
        self.mobile_jump_was_down = False
        self.mobile_menu_requested = False
        self.level_index = 0
        self.level = Level(0)
        self.player = Player(self.level.spawn)
        self.camera_x = 0.0
        self.camera_y = 0.0
        self.particles: list[Particle] = []
        self.score = 0
        self.time = 0.0
        self.ambient_event = None
        self.ambient_event_remaining = 0.0
        self.ambient_event_timer = random.uniform(7.0, 11.0)
        self.ambient_event_x = 0.0
        self.ambient_event_y = 300
        self.level_banner = 2.8
        self.notice = ""
        self.notice_timer = 0.0
        self.shake = 0.0
        self.pause_selection = 0
        self.map_open = False
        self.navigation_unlocked = bool(self.save_data.get("navigation_module", False))
        self.continuation_scene = ContinuationScene(WIDTH, HEIGHT, "detail")
        self.continuation_dash_used = False
        self.continuation_last_dash_x = None
        self.continuation_terminal_complete = self.navigation_unlocked
        self.continuation_terminal_elapsed = -1.0
        self.continuation_gate_elapsed = -1.0
        self.continuation_transition_timer = 0.0
        self.menu_selection = 0
        self.skill_selection = 0
        self.journal_selection = 0
        self.level_select_selection = 0
        self.character_select_selection = self.character_index
        self.projectiles: list[Projectile] = []
        self.achievement_scroll = 0
        self.last_wall_jump_count = 0
        self.menu_notice = ""
        self.menu_notice_timer = 0.0
        self._scaled_frame: pygame.Surface | None = None
        self._scaled_size: tuple[int, int] | None = None
        # Reuse full-screen overlays so boss/radio transitions never allocate
        # a fresh 1080x620 surface every rendered frame.
        self.boss_intro_overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.boss_intro_overlay.fill((1, 3, 12, 255))
        self.radio_overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        self.radio_overlay.fill((1, 5, 15, 255))
        self.radio_overlay.set_alpha(176)
        self._shake_offset = 0
        self.level_elapsed = 0.0
        self.level_deaths = 0
        self.footstep_timer = 0.0
        self.level_coins = 0
        self.level_secrets = 0
        self.pending_next_level: int | None = None
        self.last_rating: dict = {}
        self.safehouse_selection = 0
        self.safehouse_player_speed = 250.0
        self.safehouse_dialog_npc = None
        self.safehouse_dialog_selection = 0
        self.safehouse_interaction_hint = ""
        self.cassette_selection = 0
        self.cassette_playing = False
        self.radio_selection = int(self.save_data.get("radio_log_index", 0)) % len(RADIO_TRANSMISSIONS)
        self.radio_confirm_timer = 0.0
        self.secret_167_page = 0
        self.safehouse_event_active = False
        self.safehouse_event_elapsed = 0.0
        self.personnel_selection = 0
        self.personnel_open = False
        self.mods_return_mode = "safehouse"
        self.hub_armory_x = 1015
        self.hub_gate_x = 85
        self.safehouse_world = SafehouseWorld()
        self.safehouse_filter_x = 545
        self.filter_dialog_open = False
        self.run_filter_hp_bonus = False
        self.character_return_mode = "menu"
        self.coin_multiplier_timer = 0.0
        self.achievement_popup_title = ""
        self.achievement_popup_timer = 0.0
        self.boss_arena_active = False
        self.boss_arena_bounds: tuple[int, int, int] | None = None
        self.boss_intro_timer = 0.0
        self.boss_intro_name = ""
        self.is_arena_mode = False
        self.arena_wave = 1
        self.arena_spawn_remaining = 0
        self.arena_spawned = 0
        self.arena_spawn_target = 0
        self.arena_spawn_timer = 0.0
        self.arena_boss_spawned = False
        self.arena_bosses_defeated = 0
        self.mods_character_index = self.character_index
        self.mods_selection = 0
        self.music_scene = None
        self.music_transition_target: tuple[str, float] | None = None
        self.music_transition_timer = 0.0
        self.music_enabled = bool(pygame.mixer.get_init())
        self.music_volume = max(0.0, min(1.0, float(self.save_data.get("music_volume", 0.75))))
        self.sfx_volume = max(0.0, min(1.0, float(self.save_data.get("sfx_volume", 0.75))))
        self.music_track_volume = 0.17
        self.settings_drag: str | None = None
        self.audio_root = Path(__file__).with_name("assets") / "audio"
        self.music_root = self.audio_root / "music"
        self.sfx_root = self.audio_root / "sfx"
        self.sfx: dict[str, pygame.mixer.Sound] = {}
        self.sfx_gains = {"checkpoint": 0.58, "kill": 0.48, "death": 0.58,
                          "footstep": 0.13, "landing": 0.20, "jump": 0.16}
        self.boss_music: dict[str, pygame.mixer.Sound] = {}
        self.boss_music_channel = None
        self.active_boss_music: str | None = None
        self.load_audio_assets()
        self.healing_crystal: HealingCrystal | None = None
        self.boss_crystal_timer = 0.0  # campaign-play cooldown (30 minutes)
        self.boss_fight_elapsed = 0.0
        self.boss_crystal_delay = random.uniform(25.0, 50.0)
        self.set_music_scene("menu")
        if sys.platform == "emscripten":
            # Create a clean per-browser save immediately on first launch and
            # persist any successfully migrated legacy progress.
            self.save_progress()

    def load_save_data(self) -> dict:
        defaults = {"coins": 0, "unlocked_levels": 1, "boss_cleared": False,
                    "unlocked_flyer": False, "collected_coins": [],
                    "found_secrets": [], "achievements": [],
                    "completed_levels": [],
                    "skills": {"wall_mastery": False, "coin_echo": False,
                               "signal_shield": False, "air_overdrive": False},
                    "stats": {"coins_collected": 0, "kills": 0, "wall_jumps": 0,
                              "levels_completed": 0, "deaths": 0},
                    "quest_claimed": [], "quest_active": [], "quest_baselines": {},
                    "achievement_rewards": [], "arena_best_wave": 0,
                    "warden_cleared": False,
                    "character_mods": {cid: [] for cid in CHARACTER_IDS},
                    "level_ratings": {}, "last_level": -1, "language": "en",
                    "selected_character": "runner", "character_selected": False,
                    "filter_charge": 35, "filter_boost": False,
                    "collected_doublers": [], "collected_cassettes": [],
                    "postgame_event_pending": False, "postgame_event_seen": False,
                    "secret_167_unlocked": False, "safehouse_lighting_upgraded": False,
                    "radio_log_index": 0, "last_run_deaths": 0,
                    "music_volume": 0.75,
                    "sfx_volume": 0.75,
                    "graphics_mode": "detail"}
        def is_bundled_test_save(data: dict) -> bool:
            # This exact profile was accidentally shipped to every new player
            # in an older web archive. Do not migrate it into a fresh browser.
            stats = data.get("stats", {})
            return (
                data.get("coins") == 194
                and data.get("unlocked_levels") == 4
                and data.get("collected_coins") and len(data["collected_coins"]) == 58
                and data.get("completed_levels") == ["0", "1", "2"]
                and data.get("last_level") == 3
                and set(data.get("achievements", [])) == {
                    "first_signal", "coin_archive", "first_blood",
                    "coin_runner", "machine_breaker", "contract_runner"
                }
                and isinstance(stats, dict)
                and stats.get("coins_collected") == 219
                and stats.get("kills") == 44
                and stats.get("deaths") == 13
            )

        try:
            loaded = None
            if self.browser_storage is not None:
                stored_text = self.browser_storage.getItem(self.browser_save_key)
                if stored_text:
                    candidate = json.loads(str(stored_text))
                    if isinstance(candidate, dict):
                        if (
                            sys.platform == "emscripten"
                            and is_bundled_test_save(candidate)
                            and not self.keep_legacy_seed
                        ):
                            # A previous web release may already have copied
                            # the bundled test profile into localStorage.
                            # Normal visitors must not inherit that profile.
                            loaded = None
                        else:
                            loaded = candidate

            # One-time migration for a genuinely changed legacy browser save.
            # The known 194-coin bundled test profile is deliberately ignored.
            # Allow the owner's one-time recovery link to replace only a
            # pristine localStorage save created by an earlier rollout.
            if (
                self.migrate_legacy_seed
                and isinstance(loaded, dict)
                and int(loaded.get("coins", 0) or 0) == 0
                and not loaded.get("collected_coins")
                and int(loaded.get("unlocked_levels", 1) or 1) <= 1
                and not loaded.get("completed_levels")
                and not loaded.get("achievements")
            ):
                loaded = None

            if loaded is None and self.save_path.exists():
                candidate = json.loads(self.save_path.read_text(encoding="utf-8"))
                if isinstance(candidate, dict) and (
                    sys.platform != "emscripten"
                    or not is_bundled_test_save(candidate)
                    or self.keep_legacy_seed
                ):
                    loaded = candidate

            if isinstance(loaded, dict):
                defaults.update(loaded)
        except Exception:
            # A damaged/blocked browser save should never prevent the game
            # from starting; the next successful save will create a clean file.
            pass
        def safe_int(value, fallback=0):
            try:
                return int(value)
            except (TypeError, ValueError, OverflowError):
                return fallback
        defaults["coins"] = max(0, safe_int(defaults.get("coins", 0)))
        defaults["unlocked_levels"] = max(1, min(len(LEVELS), safe_int(defaults.get("unlocked_levels", 1), 1)))
        if defaults.get("boss_cleared"):
            defaults["unlocked_levels"] = max(defaults["unlocked_levels"], 6)
        # Retire legacy permanent stat upgrades; all runners use baseline stats.
        defaults["boss_cleared"] = bool(defaults.get("boss_cleared", False))
        defaults["unlocked_flyer"] = bool(defaults.get("unlocked_flyer", False) or defaults["boss_cleared"])
        raw_coins = defaults.get("collected_coins", [])
        defaults["collected_coins"] = [str(v) for v in raw_coins] if isinstance(raw_coins, list) else []
        for key in ("found_secrets", "achievements", "completed_levels",
                    "quest_claimed", "quest_active", "achievement_rewards",
                    "collected_doublers", "collected_cassettes"):
            raw = defaults.get(key, [])
            defaults[key] = [str(v) for v in raw] if isinstance(raw, list) else []
        raw_skills = defaults.get("skills", {})
        if not isinstance(raw_skills, dict):
            raw_skills = {}
        skill_names = ("wall_mastery", "coin_echo", "signal_shield", "air_overdrive")
        defaults["skills"] = {name: bool(raw_skills.get(name, False)) for name in skill_names}
        if not isinstance(defaults.get("quest_baselines"), dict):
            defaults["quest_baselines"] = {}
        defaults["arena_best_wave"] = max(0, safe_int(defaults.get("arena_best_wave", 0)))
        defaults["warden_cleared"] = bool(defaults.get("warden_cleared", False))
        defaults["postgame_event_pending"] = bool(defaults.get("postgame_event_pending", False))
        defaults["postgame_event_seen"] = bool(defaults.get("postgame_event_seen", False))
        defaults["secret_167_unlocked"] = bool(
            defaults.get("secret_167_unlocked", False) or defaults["postgame_event_seen"])
        defaults["safehouse_lighting_upgraded"] = bool(
            defaults.get("safehouse_lighting_upgraded", False)
            or "restore_lights" in defaults.get("quest_claimed", []))
        defaults["collected_cassettes"] = sorted(
            {str(value) for value in defaults["collected_cassettes"]
             if str(value).isdigit() and 0 <= int(value) < len(LEVELS)},
            key=lambda value: int(value))
        raw_stats = defaults.get("stats", {})
        if not isinstance(raw_stats, dict):
            raw_stats = {}
        stat_names = ("coins_collected", "kills", "wall_jumps", "levels_completed",
                      "deaths", "contracts_completed", "arena_bosses")
        defaults["stats"] = {name: max(0, safe_int(raw_stats.get(name, 0))) for name in stat_names}
        raw_mods = defaults.get("character_mods", {})
        if not isinstance(raw_mods, dict):
            raw_mods = {}
        defaults["character_mods"] = {}
        for cid, allowed in ABILITY_MODS.items():
            allowed_ids = {item[0] for item in allowed}
            owned = raw_mods.get(cid, [])
            defaults["character_mods"][cid] = [str(v) for v in owned if str(v) in allowed_ids] if isinstance(owned, list) else []
        if not isinstance(defaults.get("level_ratings"), dict):
            defaults["level_ratings"] = {}
        # Retire v1.8's optional ending/archive state during migration.
        defaults.pop("found_notes", None)
        defaults.pop("endings_unlocked", None)
        defaults.pop("endings_seen", None)
        defaults.pop("ending_choice", None)
        # Migrate progress from earlier releases while preserving existing wallet and unlocks.
        if not defaults["completed_levels"] and defaults["unlocked_levels"] > 1:
            # Older saves only stored the highest unlocked sector. Reconstruct
            # the sequential campaign progress without discarding chapters 2.
            old_cleared = min(len(LEVELS), defaults["unlocked_levels"] - 1)
            if defaults["boss_cleared"]:
                old_cleared = max(5, old_cleared)
            defaults["completed_levels"] = [str(i) for i in range(old_cleared)]
        defaults["stats"]["levels_completed"] = max(
            defaults["stats"]["levels_completed"], len(defaults["completed_levels"]))
        defaults["stats"]["coins_collected"] = max(
            defaults["stats"]["coins_collected"], len(defaults["collected_coins"]))
        defaults["filter_charge"] = max(0, min(100, safe_int(defaults.get("filter_charge", 35), 35)))
        defaults["filter_boost"] = bool(defaults.get("filter_boost", False))
        defaults["language"] = "ru" if defaults.get("language") == "ru" else "en"
        selected = defaults.get("selected_character", "runner")
        defaults["selected_character"] = selected if selected in CHARACTER_IDS else "runner"
        defaults["character_selected"] = bool(defaults.get("character_selected", False))
        saved_last = safe_int(defaults.get("last_level", -1), -1)
        if saved_last < 0:
            completed = set(defaults["completed_levels"])
            saved_last = next((i for i in range(defaults["unlocked_levels"])
                               if str(i) not in completed),
                              max(0, defaults["unlocked_levels"] - 1))
        defaults["last_level"] = max(0, min(len(LEVELS) - 1, saved_last))
        defaults["graphics_mode"] = (defaults.get("graphics_mode")
                                      if defaults.get("graphics_mode") in ("performance", "detail")
                                      else "detail")
        return defaults

    def save_progress(self) -> None:
        self.save_data["coins"] = int(self.total_coins)
        self.save_data["collected_coins"] = sorted(self.collected_coin_keys)
        try:
            payload = json.dumps(self.save_data, ensure_ascii=False, separators=(",", ":"))
            if sys.platform == "emscripten":
                if self.browser_storage is None:
                    raise RuntimeError("Browser localStorage is unavailable")
                self.browser_storage.setItem(self.browser_save_key, payload)
                # Verify the write immediately rather than silently claiming
                # that progress was saved when browser storage rejected it.
                if str(self.browser_storage.getItem(self.browser_save_key)) != payload:
                    raise RuntimeError("Browser save verification failed")
            else:
                self.save_path.write_text(payload, encoding="utf-8")
        except Exception:
            self.menu_notice = "SAVE FAILED // BROWSER STORAGE UNAVAILABLE"
            self.menu_notice_timer = 4.0
            self.notice = self.menu_notice
            self.notice_timer = 4.0

    def level_is_unlocked(self, index: int) -> bool:
        # The imported test map is always available and never gates campaign progress.
        return index == 10 or index < int(self.save_data.get("unlocked_levels", 1))

    def character_is_unlocked(self, character_id: str) -> bool:
        return character_id != "flyer" or bool(self.save_data.get("unlocked_flyer", False))

    def load_audio_assets(self) -> None:
        """Load replaceable music/SFX assets. Missing files are intentionally optional."""
        if not self.music_enabled:
            return
        try:
            pygame.mixer.set_num_channels(max(10, pygame.mixer.get_num_channels()))
            # Keep channels 4 and 5 exclusively for landing and footsteps.
            pygame.mixer.set_reserved(6)
            self.flight_sfx_channel = pygame.mixer.Channel(7)
            self.boss_music_channel = pygame.mixer.Channel(8)
        except pygame.error:
            self.flight_sfx_channel = None
            self.boss_music_channel = None
        # Decode boss themes during the initial audio setup, not at the exact
        # moment a boss appears. Sound channels can then switch instantly while
        # the campaign music stream remains loaded and ready to resume.
        for key, filename in (("boss_05", "boss_sector_05.ogg"),
                              ("boss_10", "boss_sector_10.ogg")):
            path = self.music_root / filename
            if path.exists():
                try:
                    self.boss_music[key] = pygame.mixer.Sound(str(path))
                except Exception as exc:
                    print(f"OXYGEN boss music preload failed ({filename}): {exc}", file=sys.stderr)
        for name in ("shoot", "dash", "double_jump", "flight", "coin", "achievement"):
            extension = "ogg" if sys.platform == "emscripten" else "wav"
            path = self.sfx_root / f"{name}.{extension}"
            if path.exists():
                try:
                    self.sfx[name] = pygame.mixer.Sound(str(path))
                    self.sfx[name].set_volume(self.sfx_volume)
                except pygame.error:
                    pass

        # These small synthesized cues keep the repository lightweight and
        # avoid adding more streamed audio files to the browser build.
        try:
            generated = {
                "checkpoint": make_synth_sfx(0.34, 620, 1040, 0.30, "sine", 0.015, 11),
                "kill": make_synth_sfx(0.17, 520, 145, 0.28, "triangle", 0.10, 23),
                "death": make_synth_sfx(0.43, 360, 58, 0.32, "saw", 0.16, 37),
                "footstep": make_synth_sfx(0.055, 105, 62, 0.20, "sine", 0.28, 41),
                "landing": make_synth_sfx(0.12, 115, 48, 0.26, "sine", 0.34, 53),
                "jump": make_synth_sfx(0.11, 210, 390, 0.20, "sine", 0.015, 67),
            }
            for name, sound in generated.items():
                self.sfx[name] = sound
                sound.set_volume(self.sfx_volume * self.sfx_gains[name])
        except Exception as exc:
            print(f"OXYGEN generated SFX unavailable: {exc}", file=sys.stderr)

    def apply_music_volume(self) -> None:
        if self.music_enabled:
            try:
                # The campaign stream stays loaded underneath a boss theme.
                stream_volume = 0.0 if self.active_boss_music else self.music_track_volume
                pygame.mixer.music.set_volume(stream_volume * self.music_volume)
                if self.active_boss_music and self.boss_music_channel:
                    self.boss_music_channel.set_volume(self.music_volume * 0.72)
            except Exception:
                pass

    def set_audio_slider(self, name: str, value: float, save: bool = False) -> None:
        value = max(0.0, min(1.0, float(value)))
        if name == "music":
            self.music_volume = value
            self.save_data["music_volume"] = value
            self.apply_music_volume()
        elif name == "sfx":
            self.sfx_volume = value
            self.save_data["sfx_volume"] = value
            for name, sound in self.sfx.items():
                sound.set_volume(value * self.sfx_gains.get(name, 1.0))
        if save:
            self.save_progress()

    def audio_slider_value_from_x(self, x: int) -> float:
        left, right = 430, 720
        return max(0.0, min(1.0, (x - left) / (right - left)))

    def play_sfx(self, name: str) -> None:
        if not self.music_enabled:
            return
        sound = self.sfx.get(name)
        if sound is None:
            return
        try:
            # Movement cues get dedicated channels: browser timing jitter must
            # never allocate a new channel and stack repeated landing/step sounds.
            if name in ("footstep", "landing"):
                attr = "footstep_sfx_channel" if name == "footstep" else "landing_sfx_channel"
                channel_index = 5 if name == "footstep" else 4
                channel = getattr(self, attr, None)
                if channel is None:
                    channel = pygame.mixer.Channel(channel_index)
                    setattr(self, attr, channel)
                if not channel.get_busy():
                    channel.play(sound)
                return
            if name == "flight" and self.flight_sfx_channel is not None:
                if not self.flight_sfx_channel.get_busy():
                    self.flight_sfx_channel.play(sound, loops=-1)
                return
            sound.play()
        except pygame.error:
            pass

    def stop_flight_sfx(self) -> None:
        try:
            if self.flight_sfx_channel is not None and self.flight_sfx_channel.get_busy():
                self.flight_sfx_channel.fadeout(100)
        except pygame.error:
            pass

    def set_music_scene(self, scene: str) -> None:
        """Switch music without asynchronous fades that can stall browser audio."""
        if not self.music_enabled or scene == self.music_scene:
            return
        tracks = {
            "menu": "main_menu.ogg",
            "hub": "safehouse.ogg",
            "arena": "salvage_arena.ogg",
            "campaign_01_05": "sectors_01_05.ogg",
            "boss_05": "boss_sector_05.ogg",
            "campaign_06_09": "sectors_06_09.ogg",
            "boss_10": "boss_sector_10.ogg",
            "ending": "main_menu.ogg",
            "signal_167": "167_signal.ogg",
        }
        filename = tracks.get(scene)
        if not filename:
            return
        path = self.music_root / filename
        if scene == "signal_167" and not path.exists():
            # Until the user's custom track is uploaded, keep the normal refuge ambience.
            scene = "hub"
            filename = tracks[scene]
            path = self.music_root / filename
        volume = 0.20 if scene == "signal_167" else (0.22 if scene.startswith("boss") else 0.17)
        self.music_track_volume = volume
        self.music_scene = scene
        self.music_transition_target = None
        self.music_transition_timer = 0.0
        try:
            # Stop first, then replace the stream. Browser/Pygbag audio backends
            # can become unresponsive when fadeout and a delayed load overlap.
            pygame.mixer.music.stop()
            if not path.exists():
                return
            pygame.mixer.music.load(str(path))
            pygame.mixer.music.set_volume(volume * self.music_volume)
            pygame.mixer.music.play(-1)
        except Exception as exc:
            # Audio is optional: a decoder/backend error must never stop gameplay
            # or prevent keyboard events from being processed.
            print(f"OXYGEN music switch failed ({scene}): {exc}", file=sys.stderr)
            self.music_enabled = False
            self.music_transition_target = None

    def update_music_scene(self, dt: float = 0.0) -> None:
        # Keep scene selection in the game loop, but never decode a large OGG
        # at the boss trigger. Boss themes are preloaded as Sound objects.
        if self.mode in ("playing", "paused"):
            if self.is_arena_mode:
                scene = "arena"
            else:
                scene = "campaign_01_05" if self.level_index <= 4 else "campaign_06_09"
        elif self.mode in ("safehouse", "safehouse_dialog", "ability_mods",
                           "cassette_deck", "radio_console", "secret_room_167"):
            scene = ("signal_167" if self.save_data.get("postgame_event_seen", False)
                     else "hub")
        elif self.mode == "victory":
            scene = "ending"
        else:
            scene = "menu"
        self.set_music_scene(scene)

        boss = getattr(self.level, "boss", None) if self.mode in ("playing", "paused") and not self.is_arena_mode else None
        boss_key = None
        if boss is not None and boss.active and not boss.defeated:
            boss_key = "boss_05" if self.level_index <= 4 else "boss_10"

        if boss_key != self.active_boss_music:
            if self.boss_music_channel:
                try:
                    self.boss_music_channel.stop()
                except Exception:
                    pass
            self.active_boss_music = boss_key
            if boss_key and boss_key in self.boss_music and self.boss_music_channel:
                try:
                    self.boss_music_channel.play(self.boss_music[boss_key], loops=-1)
                    self.boss_music_channel.set_volume(self.music_volume * 0.72)
                except Exception as exc:
                    print(f"OXYGEN boss music playback failed ({boss_key}): {exc}", file=sys.stderr)
                    self.active_boss_music = None
            self.apply_music_volume()

        # ESC pauses both the game and its currently active boss theme.
        if self.boss_music_channel and self.active_boss_music:
            try:
                if self.mode == "paused":
                    self.boss_music_channel.pause()
                else:
                    self.boss_music_channel.unpause()
            except Exception:
                pass

    def raw_quest_metric(self, metric: str) -> int:
        if metric == "secrets":
            return len(self.save_data.get("found_secrets", []))
        return int(self.save_data.get("stats", {}).get(metric, 0))

    def quest_progress(self, quest: dict) -> int:
        quest_id = quest["id"]
        if quest_id not in self.save_data.get("quest_active", []):
            return quest["target"] if quest_id in self.save_data.get("quest_claimed", []) else 0
        baseline = int(self.save_data.get("quest_baselines", {}).get(quest_id, 0))
        return min(quest["target"], max(0, self.raw_quest_metric(quest["metric"]) - baseline))

    def enter_safehouse(self) -> None:
        self.coin_multiplier_timer = 0.0
        self.mode = "safehouse"
        self.safehouse_dialog_npc = None
        self.filter_dialog_open = False
        # The refuge uses the currently selected operative too. Rebuild the
        # player if the menu's saved selection differs from the temporary menu actor.
        if self.player.character_id != self.character_id:
            self.player = Player((170, 457), self.character_id)
        self.apply_player_skills()
        self.player.x = 170.0
        self.player.y = 457.0
        self.player.vx = 0.0
        self.player.vy = 0.0
        self.player.on_ground = True
        self.player.flight_requested = False
        self.player.hp = self.player.max_hp
        self.player.facing = 1
        self.safehouse_interaction_hint = ""
        self.projectiles.clear()
        self.stop_flight_sfx()
        if (len(set(self.save_data.get("completed_levels", []))) >= len(LEVELS)
                and not self.save_data.get("postgame_event_seen", False)):
            self.save_data["postgame_event_pending"] = True
            self.save_progress()
        if (self.save_data.get("postgame_event_pending", False)
                and not self.save_data.get("postgame_event_seen", False)):
            self.begin_167_signal_event()

    def begin_167_signal_event(self) -> None:
        self.safehouse_event_active = True
        self.safehouse_event_elapsed = 0.0
        self.cassette_playing = False
        self.mode = "safehouse"

    def collected_cassette_ids(self) -> list[str]:
        found = self.save_data.get("collected_cassettes", [])
        return sorted(
            {str(value) for value in found
             if str(value).isdigit() and 0 <= int(value) < len(LEVELS)},
            key=lambda value: int(value))

    def toggle_cassette_playback(self) -> None:
        tapes = self.collected_cassette_ids()
        if not tapes:
            self.cassette_playing = False
            return
        self.cassette_selection = max(0, min(self.cassette_selection, len(tapes) - 1))
        # The deck transport can be tested now; no audio has been linked yet.
        self.cassette_playing = not self.cassette_playing

    def nearby_safehouse_object(self) -> tuple[str, int] | None:
        px = self.player.x + self.player.w / 2
        # The purifier is reached from the elevated maintenance catwalk.
        if abs(px - self.safehouse_filter_x) < 100 and self.player.y < 205:
            return ("filter", 0)
        if abs(px - self.hub_gate_x) < 68:
            return ("gate", 0)
        if abs(px - 650) < 76 and self.player.y > 390:
            return ("cassette_deck", 0)
        if abs(px - 861) < 78 and self.player.y > 390:
            return ("radio", 0)
        if abs(px - 410) < 62 and self.player.y > 390:
            return ("secret_167" if self.save_data.get("secret_167_unlocked", False)
                    else "locked_167", 0)
        if abs(px - self.hub_armory_x) < 76 and self.player.y > 390:
            return ("armory", 0)
        return None

    def service_oxygen_filter(self) -> None:
        if self.save_data.get("filter_boost", False):
            self.menu_notice = "OXYGEN BUFFER READY // NEXT DEPLOYMENT +1 HP"
        elif int(self.save_data.get("filter_charge", 0)) >= 60:
            self.save_data["filter_charge"] -= 60
            self.save_data["filter_boost"] = True
            self.menu_notice = "OXYGEN BUFFER CHARGED // NEXT DEPLOYMENT +1 HP"
            self.save_progress()
        elif self.total_coins >= 8:
            self.total_coins -= 8
            self.save_data["filter_charge"] = min(100, int(self.save_data.get("filter_charge", 0)) + 25)
            charge = self.save_data["filter_charge"]
            self.menu_notice = f"FILTER SERVICED // {charge}% CHARGE // 8 COINS"
            self.save_progress()
        else:
            self.menu_notice = "FILTER NEEDS 8 COINS FOR MAINTENANCE"
        self.menu_notice_timer = 3.0

    def interact_safehouse(self) -> None:
        target = self.nearby_safehouse_object()
        if target is None:
            self.menu_notice = "MOVE CLOSER TO A STATION OR THE AIRLOCK"
            self.menu_notice_timer = 1.8
            return
        kind, index = target
        if kind == "gate":
            self.deploy_from_safehouse()
        elif kind == "filter":
            self.service_oxygen_filter()
        elif kind == "radio":
            self.radio_selection = int(self.save_data.get("radio_log_index", 0)) % len(RADIO_TRANSMISSIONS)
            self.radio_confirm_timer = 0.0
            self.mode = "radio_console"
        elif kind == "armory":
            self.mods_character_index = self.character_index
            self.mods_selection = 0
            self.mods_return_mode = "safehouse"
            self.mode = "ability_mods"
        elif kind == "cassette_deck":
            self.cassette_selection = 0
            self.cassette_playing = False
            self.mode = "cassette_deck"
        elif kind == "secret_167":
            self.secret_167_page = 0
            self.mode = "secret_room_167"
        elif kind == "locked_167":
            self.menu_notice = "167 ARCHIVE // SIGNAL REQUIRED"
            self.menu_notice_timer = 2.4

    def safehouse_dialog_action(self) -> None:
        if self.safehouse_dialog_npc is None:
            self.mode = "safehouse"
            return
        quest = QUESTS[self.safehouse_dialog_npc]
        quest_id = quest["id"]
        active = self.save_data.setdefault("quest_active", [])
        claimed = self.save_data.setdefault("quest_claimed", [])
        if self.safehouse_dialog_selection == 1:
            self.mode = "safehouse"
            self.safehouse_dialog_npc = None
            return
        if quest_id in claimed:
            self.menu_notice = "CONTRACT ALREADY COMPLETED"
        elif quest_id not in active:
            active.append(quest_id)
            self.save_data.setdefault("quest_baselines", {})[quest_id] = self.raw_quest_metric(quest["metric"])
            self.menu_notice = f"CONTRACT ACCEPTED // {quest['title']}"
            self.save_progress()
        elif self.quest_progress(quest) >= quest["target"]:
            self.grant_coins(quest["reward"], reason="CONTRACT REWARD")
            claimed.append(quest_id)
            active.remove(quest_id)
            if quest_id == "restore_lights":
                self.save_data["safehouse_lighting_upgraded"] = True
            self.save_data.setdefault("stats", {})["contracts_completed"] = len(claimed)
            self.save_progress()
            self.unlock_achievement("contract_runner")
            self.menu_notice = f"CONTRACT COMPLETE // +{quest['reward']} COINS"
        else:
            self.menu_notice = "CONTRACT ACTIVE // KEEP GOING"
        self.menu_notice_timer = 2.4
        self.mode = "safehouse"
        self.safehouse_dialog_npc = None

    def update_safehouse(self, dt: float) -> None:
        if self.safehouse_event_active:
            self.safehouse_event_elapsed += dt
            if self.safehouse_event_elapsed >= 8.0:
                self.safehouse_event_active = False
                self.save_data["postgame_event_pending"] = False
                self.save_data["postgame_event_seen"] = True
                self.save_data["secret_167_unlocked"] = True
                self.save_progress()
                self.menu_notice = "167 SIGNAL // ARCHIVE ACCESS GRANTED"
                self.menu_notice_timer = 4.0
            return
        keys = pygame.key.get_pressed()
        mouse_buttons = pygame.mouse.get_pressed()
        if self.player.character_id in ("shooter", "flyer") and (
                keys[pygame.K_j] or keys[pygame.K_c] or self.mobile_fire
                or (mouse_buttons and mouse_buttons[0])):
            self.fire_player_shot()
        previous_jump_count = self.player.jump_count
        previous_on_ground = self.player.on_ground
        self.footstep_timer = max(0.0, self.footstep_timer - dt)
        self.player.update(dt, keys, self.safehouse_world, self.particles)
        if self.player.jump_count > previous_jump_count:
            self.play_sfx("jump")
        self.landing_sfx_cooldown = max(0.0, self.landing_sfx_cooldown - dt)
        if (not previous_on_ground and self.player.on_ground
                and self.landing_sfx_cooldown <= 0.0):
            self.play_sfx("landing")
            self.landing_sfx_cooldown = 0.24
        if (self.player.on_ground and abs(self.player.vx) > 115
                and self.player.dash_time <= 0 and self.footstep_timer <= 0):
            self.play_sfx("footstep")
            self.footstep_timer = 0.34
        if (self.player.character_id == "jumper" and previous_jump_count >= 1
                and self.player.jump_count > previous_jump_count):
            self.play_sfx("double_jump")
        self.player.x = max(45.0, min(WIDTH - 45.0 - self.player.w, self.player.x))
        for shot in self.projectiles:
            shot.update(dt)
        self.projectiles = [shot for shot in self.projectiles
                            if shot.alive and -40 < shot.x < WIDTH + 40]
        self.particles = [particle for particle in self.particles if particle.update(dt)]
        if self.player.is_flying:
            self.play_sfx("flight")
        else:
            self.stop_flight_sfx()
        target = self.nearby_safehouse_object()
        if target and target[0] == "filter":
            self.safehouse_interaction_hint = "E  //  SERVICE OXYGEN FILTER"
        elif target and target[0] == "gate":
            self.safehouse_interaction_hint = "E  //  CHOOSE RUNNER AND DEPLOY"
        elif target and target[0] == "radio":
            self.safehouse_interaction_hint = "E  //  OPEN RADIO TUNER"
        elif target and target[0] == "armory":
            self.safehouse_interaction_hint = "E  //  OPEN ABILITY MODULES"
        elif target and target[0] == "cassette_deck":
            self.safehouse_interaction_hint = "E  //  OPEN EXP TAPE DECK"
        elif target and target[0] == "secret_167":
            self.safehouse_interaction_hint = "E  //  ENTER ROOM 167"
        elif target and target[0] == "locked_167":
            self.safehouse_interaction_hint = "167 // SIGNAL LOCKED"
        else:
            self.safehouse_interaction_hint = ""

    def apply_player_mods(self) -> None:
        owned = set(self.save_data.get("character_mods", {}).get(self.player.character_id, []))
        if self.player.character_id == "runner":
            if "long_dash" in owned:
                self.player.dash_duration = 0.22
                self.player.dash_cooldown_base = 0.58
        elif self.player.character_id == "jumper":
            self.player.extra_jumps = 1 if "third_step" in owned else 0
        elif self.player.character_id == "flyer":
            if "ion_wings" in owned:
                self.player.flight_fuel_max = 2.25
                self.player.flight_fuel = self.player.flight_fuel_max

    def purchase_ability_mod(self, mod_index: int) -> None:
        cid = CHARACTER_IDS[self.mods_character_index]
        mods = ABILITY_MODS[cid]
        if not 0 <= mod_index < len(mods):
            return
        mod_id, title, cost, _desc = mods[mod_index]
        owned = self.save_data.setdefault("character_mods", {}).setdefault(cid, [])
        if mod_id in owned:
            self.menu_notice = f"{title} // ALREADY INSTALLED"
        elif cid == "flyer" and not self.character_is_unlocked("flyer"):
            self.menu_notice = "AERIS LOCKED // DEFEAT THE CORE FIRST"
        elif self.total_coins < cost:
            self.menu_notice = "NOT ENOUGH COINS"
        else:
            self.total_coins -= cost
            owned.append(mod_id)
            self.menu_notice = f"{title} // INSTALLED"
            self.save_progress()
            if self.player.character_id == cid:
                self.apply_player_mods()
        self.menu_notice_timer = 2.8

    def calculate_level_rating(self) -> dict:
        elapsed = max(0.01, self.level_elapsed)
        target = 240.0 if self.level_index == 0 else 72.0 + self.level_index * 5.0
        has_secret_route = bool(self.level.secret_rooms)
        secret_condition = self.level_secrets > 0 or not has_secret_route
        if self.level_deaths == 0 and elapsed <= target and secret_condition:
            grade = "S"
        elif self.level_deaths <= 1 and elapsed <= target * 1.55:
            grade = "A"
        elif self.level_deaths <= 3:
            grade = "B"
        else:
            grade = "C"
        return {"grade": grade, "time": round(elapsed, 2), "deaths": self.level_deaths,
                "coins": self.level_coins, "secrets": self.level_secrets,
                "score": int(self.score)}

    def continue_from_level_result(self) -> None:
        if self.level_index == 10:
            self.mode = "level_select"
            self.level_select_selection = 10
            return
        if self.pending_next_level is not None:
            # This is the one intentional path that bypasses character selection:
            # the player is continuing the same uninterrupted campaign run.
            next_level = self.pending_next_level
            self.pending_next_level = None
            self.load_level(next_level)
        elif self.save_data.get("postgame_event_pending", False):
            self.enter_safehouse()
        else:
            self.mode = "menu"

    def deploy_from_safehouse(self) -> None:
        target = self.pending_next_level
        if target is None:
            target = int(self.save_data.get("last_level", 0))
        self.pending_next_level = None
        self.pending_start_level = max(0, min(len(LEVELS) - 1, int(target)))
        self.character_return_mode = "safehouse"
        self.personnel_open = False
        self.character_select_selection = self.character_index
        self.mode = "character_select"

    @property
    def character_id(self) -> str:
        return CHARACTER_IDS[self.character_index]

    def create_display(self) -> pygame.Surface:
        """Create a desktop window or the fixed browser canvas."""
        if sys.platform == "emscripten":
            return pygame.display.set_mode((WIDTH, HEIGHT))
        return pygame.display.set_mode(self.windowed_size, pygame.RESIZABLE)

    def toggle_fullscreen(self) -> None:
        if sys.platform == "emscripten":
            return  # Browser fullscreen is controlled by the hosting page/user gesture.
        if not self.fullscreen:
            self.windowed_size = self.display.get_size()
            try:
                sizes = pygame.display.get_desktop_sizes()
                desktop_size = sizes[0] if sizes else (WIDTH, HEIGHT)
            except (AttributeError, pygame.error):
                info = pygame.display.Info()
                desktop_size = (info.current_w or WIDTH, info.current_h or HEIGHT)
            self.display = pygame.display.set_mode(desktop_size, pygame.FULLSCREEN)
            self.fullscreen = True
        else:
            self.display = pygame.display.set_mode(self.windowed_size, pygame.RESIZABLE)
            self.fullscreen = False
        # A display-mode change can leave a stale mouse position; the viewport
        # is recalculated on every presentation and mouse click.
        self.viewport = pygame.Rect(0, 0, WIDTH, HEIGHT)
        self._scaled_frame = None
        self._scaled_size = None

    def logical_mouse_pos(self, position: tuple[int, int]) -> tuple[int, int]:
        dw, dh = self.display.get_size()
        dw, dh = max(1, dw), max(1, dh)
        scale = min(dw / WIDTH, dh / HEIGHT)
        view_w, view_h = int(WIDTH * scale), int(HEIGHT * scale)
        ox, oy = (dw - view_w) // 2, (dh - view_h) // 2
        px, py = position
        if px < ox or py < oy or px >= ox + view_w or py >= oy + view_h:
            return -10000, -10000
        return int((px - ox) / scale), int((py - oy) / scale)

    def present_display(self) -> None:
        present_started = perf_counter()
        dw, dh = self.display.get_size()
        dw, dh = max(1, dw), max(1, dh)
        scale = min(dw / WIDTH, dh / HEIGHT)
        view_w, view_h = max(1, int(WIDTH * scale)), max(1, int(HEIGHT * scale))
        ox, oy = (dw - view_w) // 2, (dh - view_h) // 2
        self.viewport = pygame.Rect(ox, oy, view_w, view_h)
        self.display.fill((0, 0, 0))
        if (view_w, view_h) == (WIDTH, HEIGHT):
            self.display.blit(self.screen, (ox, oy))
        else:
            # Reuse the destination buffer and use pygame's fast C scaler.
            # The previous version accidentally cached the *image* itself,
            # which both cost a lot and would freeze the displayed frame.
            target_size = (view_w, view_h)
            if self._scaled_frame is None or self._scaled_size != target_size:
                self._scaled_frame = pygame.Surface(target_size).convert()
                self._scaled_size = target_size
            pygame.transform.scale(self.screen, target_size, self._scaled_frame)
            self.display.blit(self._scaled_frame, (ox, oy))
        pygame.display.flip()

    def start_game(self) -> None:
        self.pending_next_level = None
        self.coin_multiplier_timer = 0.0
        self.score = 0
        self.notice = ""
        self.notice_timer = 0.0
        self.shake = 0.0
        self.pending_start_level = int(self.save_data.get("last_level", 0))
        self.character_return_mode = "menu"
        self.personnel_open = False
        self.character_select_selection = self.character_index
        self.mode = "character_select"

    def start_selected_level(self, index: int) -> None:
        if not self.level_is_unlocked(index):
            self.menu_notice = "SECTOR LOCKED // COMPLETE THE PREVIOUS SECTOR"
            self.menu_notice_timer = 2.0
            return
        self.coin_multiplier_timer = 0.0
        self.pending_start_level = int(index)
        self.character_return_mode = "level_select"
        self.personnel_open = False
        self.character_select_selection = self.character_index
        self.mode = "character_select"

    def start_arena_mode(self) -> None:
        self.map_open = False
        self.coin_multiplier_timer = 0.0
        self.boss_arena_active = False
        self.boss_arena_bounds = None
        self.boss_intro_timer = 0.0
        self.boss_intro_name = ""
        self.is_arena_mode = True
        self.pending_next_level = None
        self.level_index = 0
        self.level = Level(0)
        self.level.walk_only = False
        self.level.width = WIDTH
        self.level.spawn = (70, 420)
        self.level.platforms = [Platform(0, 500, WIDTH, 120), Platform(180, 390, 170, 16),
                                Platform(430, 325, 150, 16), Platform(720, 385, 160, 16)]
        self.level.moving_platforms = []
        self.level.solids = [p.rect for p in self.level.platforms]
        self.level.coins = []
        self.level.drones = []
        self.level.seekers = []
        self.level.spiders = []
        self.level.turrets = []
        self.level.enemy_shots = []
        self.level.spikes = []
        self.level.checkpoints = []
        self.level.secret_rooms = []
        self.level.notes = []
        self.level.boss = None
        self.level.exit_rect = pygame.Rect(-500, -500, 1, 1)
        self.player = Player(self.level.spawn, self.character_id)
        self.apply_player_skills()
        self.camera_x = 0.0
        self.camera_y = 0.0
        self.score = 0
        self.level_elapsed = 0.0
        self.level_deaths = 0
        self.level_coins = 0
        self.arena_wave = 1
        self.arena_spawned = 0
        self.arena_spawn_target = 0
        self.arena_spawn_remaining = 0
        self.arena_spawn_timer = 0.0
        self.arena_boss_spawned = False
        self.arena_bosses_defeated = 0
        self.projectiles.clear()
        self.particles.clear()
        self.begin_arena_wave()
        self.mode = "playing"
        self.notice = "SALVAGE ARENA // SURVIVE THE WAVES"
        self.notice_timer = 2.8

    def begin_arena_wave(self) -> None:
        self.arena_spawn_target = min(4 + self.arena_wave, 24)
        self.arena_spawn_remaining = self.arena_spawn_target
        self.arena_spawned = 0
        self.arena_spawn_timer = 0.35
        self.arena_boss_spawned = False
        self.level.boss = None

    def spawn_arena_enemy(self) -> None:
        wave = self.arena_wave
        x = random.randint(100, WIDTH - 100)
        kind_pool = ["drone"] * 4
        if wave >= 2:
            kind_pool += ["seeker"]
        if wave >= 3:
            kind_pool += ["spider"]
        if wave >= 4:
            kind_pool += ["turret"]
        kind = random.choice(kind_pool)
        if kind == "drone":
            enemy = Drone(x, 435, max(40, x - random.randint(75, 130)),
                          min(WIDTH - 40, x + random.randint(75, 130)),
                          speed=95 + wave * 7, hp=3)
            self.level.drones.append(enemy)
        elif kind == "seeker":
            self.level.seekers.append(Seeker(x, random.randint(210, 350),
                                             max(40, x - 130), min(WIDTH - 40, x + 130),
                                             speed=105 + wave * 7, hp=3 + wave // 4))
        elif kind == "spider":
            self.level.spiders.append(Spider(x, 310, 160, 435,
                                             speed=80 + wave * 5, hp=6))
        else:
            self.level.turrets.append(Turret(x, 460, cooldown=1.2, hp=6))
        self.arena_spawn_remaining -= 1
        self.arena_spawned += 1

    def update_arena_progression(self, dt: float) -> None:
        if not self.is_arena_mode or self.mode != "playing":
            return
        if self.level.boss is not None:
            return
        if self.arena_spawn_remaining > 0:
            self.arena_spawn_timer -= dt
            if self.arena_spawn_timer <= 0:
                self.spawn_arena_enemy()
                self.arena_spawn_timer = max(0.25, 0.95 - self.arena_wave * 0.045)
            return
        alive = any(enemy.alive for group in (self.level.drones, self.level.seekers,
                                               self.level.spiders, self.level.turrets)
                    for enemy in group)
        if alive:
            return
        if self.arena_wave % 5 == 0 and not self.arena_boss_spawned:
            self.arena_boss_spawned = True
            boss = Boss(variant="arena", x=820, base_y=245, left=660, right=950,
                        hp=12 + self.arena_bosses_defeated * 3, name="SCRAP TITAN")
            boss.active = True
            boss.attack_timer = 1.0
            self.level.boss = boss
            self.notice = "SCRAP TITAN // BOSS INCOMING"
            self.notice_timer = 2.6
            self.shake = 0.3
        else:
            self.arena_wave += 1
            self.save_data["arena_best_wave"] = max(int(self.save_data.get("arena_best_wave", 0)), self.arena_wave - 1)
            self.check_achievements()
            self.begin_arena_wave()

    def handle_boss_defeated(self, boss: Boss) -> None:
        if self.is_arena_mode and boss.variant == "arena":
            self.arena_bosses_defeated += 1
            self.save_data.setdefault("stats", {})["arena_bosses"] = self.arena_bosses_defeated
            self.grant_coins(10, reason="SCRAP TITAN DESTROYED")
            self.level.boss = None
            self.arena_wave += 1
            self.save_data["arena_best_wave"] = max(int(self.save_data.get("arena_best_wave", 0)), self.arena_wave - 1)
            self.begin_arena_wave()
            self.notice = "SCRAP TITAN DESTROYED // +10 COINS // NEXT WAVE"
            self.notice_timer = 3.0
            return
        if boss.variant == "warden":
            self.save_data["warden_cleared"] = True
            self.save_progress()
            self.unlock_achievement("warden_down")
            self.notice = "OXYGEN WARDEN DESTROYED // EXIT OPEN"
        else:
            self.notice = "THE CORE DESTROYED // EXIT OPEN"
        self.score += 2500
        self.notice_timer = 3.0
        self.shake = 0.65

    def start_boss_arena(self) -> None:
        """Move story bosses to a contained combat deck with safe side walls."""
        boss = self.level.boss
        if boss is None or self.is_arena_mode or self.boss_arena_active:
            return
        center_x = int(boss.x)
        arena_width = 860
        arena_left = max(40, min(self.level.width - arena_width - 40, center_x - arena_width // 2))
        arena_right = arena_left + arena_width
        floor_y = 475
        # Remove ordinary hostiles and their bullets: this is a dedicated boss encounter.
        self.level.drones.clear()
        self.level.seekers.clear()
        self.level.spiders.clear()
        self.level.turrets.clear()
        self.level.enemy_shots.clear()
        self.projectiles.clear()
        self.level.spikes = [spike for spike in self.level.spikes
                             if spike.right < arena_left or spike.left > arena_right]
        # The final boss deck is a clean combat space, not another traversal
        # section with collapsing bridges or timed laser gates.
        self.level.breakaway_platforms.clear()
        self.level.lasers.clear()
        self.level.saws.clear()
        self.level.moving_platforms.clear()
        # A dedicated boss arena must be a clean deck, not overlapping scraps
        # of the traversal route underneath the new floor.
        self.level.platforms = [
            platform for platform in self.level.platforms
            if platform.x + platform.w <= arena_left or platform.x >= arena_right
        ]
        arena_parts = [
            Platform(arena_left, floor_y, arena_width, 130),
            Platform(arena_left, 245, 22, floor_y - 245),
            Platform(arena_right - 22, 245, 22, floor_y - 245),
        ]
        self.level.platforms.extend(arena_parts)
        self.level.solids = [platform.rect for platform in self.level.platforms]
        boss.left = arena_left + 115
        boss.right = arena_left + arena_width - 115
        boss.x = max(boss.left, min(boss.right, center_x))
        boss.base_y = 315 if boss.variant == "core" else 290
        boss.y = boss.base_y
        boss.state = "idle"
        boss.state_timer = 0.0
        boss.attack_timer = 3.0
        boss.shots.clear()
        self.boss_arena_bounds = (arena_left, arena_right, floor_y)
        self.boss_arena_active = True
        self.boss_intro_name = boss.name
        self.boss_intro_timer = 2.35
        self.player.x = float(arena_left + 78)
        self.player.y = float(floor_y - self.player.h)
        self.player.vx = self.player.vy = 0.0
        self.player.on_ground = True
        self.player.invuln = max(self.player.invuln, 1.0)
        self.level.exit_rect.x = arena_right - 92
        self.camera_x = max(0.0, min(arena_left - 90, self.level.width - WIDTH))
        self.player.x = max(arena_left + 34, min(self.player.x, arena_right - self.player.w - 34))
        self.player.jump_buffer = 0.0
        self.make_burst(self.player.x + 15, self.player.y + 18, THEMES[self.level_index]["accent"], 24)

    def is_awakening_sector(self) -> bool:
        return (self.level_index == 0 and self.awakening_scene is not None
                and not getattr(self, "is_arena_mode", False))

    def handle_awakening_action(self) -> None:
        if not self.is_awakening_sector():
            return
        result = self.awakening_scene.handle_action(self.player.x)
        if result == "intro_finished":
            self.player.x, self.player.y = map(float, self.level.spawn)
            self.player.vx = self.player.vy = 0.0
            self.player.on_ground = True
            self.player.jump_buffer = 0.0
            self.save_data["awakening_seen"] = True
            self.save_progress()
        elif result == "generator_started":
            self.notice = "POWER RESTORING"
            self.notice_timer = 2.5

    def update_awakening_scene(self, dt: float) -> None:
        if not self.is_awakening_sector():
            return
        result = self.awakening_scene.update(dt, self.player)
        if self.awakening_scene.in_cinematic:
            self.camera_x = self.awakening_scene.camera_x
        if result == "intro_finished":
            self.save_data["awakening_seen"] = True
            self.save_progress()
        elif result == "generator_online":
            if self.awakening_door_platform is not None:
                try:
                    self.level.platforms.remove(self.awakening_door_platform)
                except ValueError:
                    pass
                self.awakening_door_platform = None
            if self.awakening_door_solid is not None:
                try:
                    self.level.solids.remove(self.awakening_door_solid)
                except ValueError:
                    pass
                self.awakening_door_solid = None
            self.notice = "AWAKENING COMPLETE"
            self.notice_timer = 5.0

    def load_level(self, index: int) -> None:
        self.map_open = False
        self.continuation_dash_used = False
        self.continuation_last_dash_x = None
        self.continuation_terminal_complete = bool(self.save_data.get("navigation_module", False))
        self.continuation_terminal_elapsed = -1.0
        self.continuation_gate_elapsed = -1.0
        self.continuation_transition_timer = 0.0
        self.is_arena_mode = False
        self.boss_arena_active = False
        self.boss_arena_bounds = None
        self.boss_intro_timer = 0.0
        self.boss_intro_name = ""
        # Keep an active x2 pickup while flowing directly into the next sector.
        self.healing_crystal = None
        self.boss_fight_elapsed = 0.0
        self.boss_crystal_delay = random.uniform(25.0, 50.0)
        # Keep the 30-minute cooldown across sectors so it measures the whole campaign.
        self.level_index = index
        self.footstep_timer = 0.0
        self.landing_sfx_cooldown = 0.0
        try:
            for channel_name in ("footstep_sfx_channel", "landing_sfx_channel"):
                channel = getattr(self, channel_name, None)
                if channel is not None:
                    channel.stop()
        except pygame.error:
            pass
        if index < 10:
            self.save_data["last_level"] = int(index)
            self.save_progress()
        self.level = Level(index)
        if index in (1, 2):
            # Keep Level Editor geometry and markers intact. These two sectors
            # are exploration scenes, so omit the old arcade pickups/hostiles.
            self.level.coins = []
            self.level.cassettes = []
            self.level.drones = []
            self.level.seekers = []
            self.level.spiders = []
            self.level.turrets = []
            self.level.saws = []
            self.level.spikes = []
            self.level.lasers = []
            self.level.secret_rooms = []
            self.level.coin_doubler = None
        if self.level.coin_doubler is not None and str(index) in self.save_data.get("collected_doublers", []):
            self.level.coin_doubler.collected = True
        for coin_index, coin in enumerate(self.level.coins):
            coin.collected = f"{index}:{coin_index}" in self.collected_coin_keys
        found_cassettes = self.collected_cassette_ids()
        for cassette in self.level.cassettes:
            cassette["collected"] = cassette["id"] in found_cassettes
        self.awakening_scene = (AwakeningScene(WIDTH, HEIGHT,
                                seen=bool(self.save_data.get("awakening_seen", False)),
                                browser=sys.platform == "emscripten")
                               if index == 0 else None)
        character_id = "runner" if index in (0, 1, 2) else self.character_id
        self.player = Player(self.level.spawn, character_id)
        self.awakening_door_solid = None
        self.awakening_door_platform = None
        if self.awakening_scene is not None:
            self.awakening_scene.begin_player(self.player, self.level.spawn)
            self.awakening_door_platform = Platform(AwakeningScene.EXIT_X - 4, 225, 16,
                                                    AwakeningScene.FLOOR_Y - 225)
            self.awakening_door_solid = self.awakening_door_platform.rect
            self.level.platforms.append(self.awakening_door_platform)
            self.level.solids.append(self.awakening_door_solid)
        self.apply_player_skills()
        self.run_filter_hp_bonus = bool(self.save_data.get("filter_boost", False))
        if self.run_filter_hp_bonus:
            self.player.max_hp = min(5, self.player.max_hp + 1)
            self.player.hp = self.player.max_hp
            self.save_data["filter_boost"] = False
            self.save_progress()
        self.last_wall_jump_count = 0
        for i, secret in enumerate(self.level.secret_rooms):
            secret["found"] = f"{index}:{i}" in self.save_data["found_secrets"]
        self.camera_x = 0.0
        self.camera_y = 0.0
        self.particles.clear()
        self.projectiles.clear()
        self.level_banner = 2.8
        self.level_elapsed = 0.0
        self.reset_ambient_events()
        self.level_deaths = 0
        self.level_coins = 0
        self.level_secrets = sum(1 for secret in self.level.secret_rooms if secret["found"])
        self.mode = "playing"

    def handle_continuation_interaction(self) -> None:
        if (self.level_index != 1 or self.continuation_terminal_complete
                or self.continuation_terminal_elapsed >= 0):
            return
        if not self.level.checkpoints:
            self.notice = "ARCHIVE TERMINAL // ADD A CHECKPOINT MARKER IN THE EDITOR"
            self.notice_timer = 3.0
            return
        terminal = self.level.checkpoints[0]
        if abs(self.player.x + self.player.w / 2 - terminal.x) > 112 or abs(self.player.y - terminal.y) > 130:
            self.notice = "ARCHIVE TERMINAL // SIGNAL OUT OF RANGE"
            self.notice_timer = 1.8
            return
        if (not self.continuation_dash_used or self.continuation_last_dash_x is None
                or abs(self.continuation_last_dash_x - terminal.x) > 720):
            self.notice = "ACCESS LOCKED // DASH THROUGH THE COLLAPSED ACCESS"
            self.notice_timer = 2.8
            return
        self.continuation_terminal_elapsed = 0.0
        self.notice = "ARCHIVE TRANSFER // RECOVERING NAVIGATION DATA"
        self.notice_timer = ContinuationScene.TERMINAL_LENGTH + 1.0

    def draw_continuation_hud(self) -> None:
        if self.level_index not in (1, 2):
            return
        color = (102, 211, 205) if self.level_index == 1 else (187, 205, 176)
        label = "LAST SIGNAL // ARCHIVE TERMINAL" if self.level_index == 1 else "THE SURFACE // UNKNOWN TERRITORY"
        draw_text(self.screen, self.font_xs, label, color, (WIDTH // 2, 36), center=True, shadow=False)
        if self.level_index == 1 and not self.continuation_terminal_complete and self.level.checkpoints:
            terminal = self.level.checkpoints[0]
            sx, sy = int(terminal.x - self.camera_x), int(terminal.y - self.camera_y - 82)
            if -100 < sx < WIDTH + 100:
                draw_text(self.screen, self.font_xs, "ARCHIVE // DASH ACCESS // E / Y", WHITE,
                          (sx, sy), center=True, shadow=True)
                for i in range(3):
                    pygame.draw.line(self.screen, color, (sx - 38 - i * 10, sy + 24),
                                     (sx - 20 - i * 10, sy + 24), 2)
            objective = "DASH THROUGH THE COLLAPSED ACCESS, THEN RECOVER THE NAV MODULE"
            draw_text(self.screen, self.font_xs, objective, (181, 200, 202),
                      (WIDTH // 2, HEIGHT - 45), center=True, shadow=True)
        elif self.level_index == 1 and self.navigation_unlocked:
            draw_text(self.screen, self.font_xs, f"{self.map_control_hint()} // MAP     REACH THE AIRLOCK",
                      color, (WIDTH // 2, HEIGHT - 45), center=True, shadow=True)
        elif self.level_index == 2:
            draw_text(self.screen, self.font_xs,
                      f"{self.map_control_hint()} // MAP" if self.navigation_unlocked else "FIND THE SIGNAL THAT LEADS BELOW",
                      color, (WIDTH // 2, HEIGHT - 45), center=True, shadow=True)
        if self.continuation_terminal_elapsed >= 0 and not self.continuation_terminal_complete:
            progress = min(1.0, self.continuation_terminal_elapsed / ContinuationScene.TERMINAL_LENGTH)
            bar = pygame.Rect(WIDTH // 2 - 150, HEIGHT - 27, 300, 6)
            pygame.draw.rect(self.screen, (28, 54, 60), bar)
            pygame.draw.rect(self.screen, (102, 211, 205), (bar.x, bar.y, int(bar.w * progress), bar.h))

    def map_control_hint(self) -> str:
        if self.browser_window is not None:
            try:
                if bool(self.browser_window.oxygen_pad_connected):
                    return "LB"
                if int(self.browser_window.navigator.maxTouchPoints) > 0:
                    return "MAP BUTTON"
            except Exception:
                pass
        try:
            if pygame.joystick.get_count() > 0:
                return "LB"
        except pygame.error:
            pass
        return "TAB"
        if self.continuation_gate_elapsed >= 0:
            fade = max(0, min(235, int(235 * self.continuation_gate_elapsed / ContinuationScene.GATE_LENGTH)))
            self.continuation_scene.draw_fade(self.screen, (2, 5, 9), fade)
            alarm = pygame.Surface((WIDTH, 6), pygame.SRCALPHA)
            alarm.fill((220, 57, 48, 65 + int(90 * abs(math.sin(self.time * 8)))))
            self.screen.blit(alarm, (0, 0))
        elif self.continuation_transition_timer > 0:
            alpha = int(175 * self.continuation_transition_timer / 0.85)
            self.continuation_scene.draw_fade(self.screen, (192, 220, 205), max(0, min(175, alpha)))

    def restart_level(self) -> None:
        self.map_open = False
        self.continuation_dash_used = False
        self.continuation_last_dash_x = None
        self.continuation_terminal_complete = bool(self.save_data.get("navigation_module", False))
        self.continuation_gate_elapsed = -1.0
        self.continuation_transition_timer = 0.0
        self.continuation_terminal_elapsed = -1.0
        if self.is_arena_mode:
            self.start_arena_mode()
            return
        if self.level_index == 0:
            self.load_level(0)
            return
        self.healing_crystal = None
        self.boss_arena_active = False
        self.boss_arena_bounds = None
        self.boss_intro_timer = 0.0
        self.boss_intro_name = ""
        self.coin_multiplier_timer = 0.0
        self.boss_fight_elapsed = 0.0
        self.boss_crystal_delay = random.uniform(25.0, 50.0)
        self.level = Level(self.level_index)
        if self.level_index in (1, 2):
            self.level.coins = []
            self.level.cassettes = []
            self.level.drones = []
            self.level.seekers = []
            self.level.spiders = []
            self.level.turrets = []
            self.level.saws = []
            self.level.spikes = []
            self.level.lasers = []
            self.level.secret_rooms = []
            self.level.coin_doubler = None
        if self.level.coin_doubler is not None and str(self.level_index) in self.save_data.get("collected_doublers", []):
            self.level.coin_doubler.collected = True
        for coin_index, coin in enumerate(self.level.coins):
            coin.collected = f"{self.level_index}:{coin_index}" in self.collected_coin_keys
        character_id = "runner" if self.level_index in (1, 2) else self.character_id
        self.player = Player(self.level.spawn, character_id)
        self.apply_player_skills()
        if getattr(self, "run_filter_hp_bonus", False):
            self.player.max_hp = min(5, self.player.max_hp + 1)
        # A restart is a fresh sector attempt: restore all lives, including
        # SIGNAL SHIELD and the current deployment's oxygen-buffer bonus.
        self.player.hp = self.player.max_hp
        for i, secret in enumerate(self.level.secret_rooms):
            secret["found"] = f"{self.level_index}:{i}" in self.save_data["found_secrets"]
        self.last_wall_jump_count = 0
        self.camera_x = 0.0
        self.camera_y = 0.0
        self.particles.clear()
        self.projectiles.clear()
        self.level_banner = 1.4
        self.level_elapsed = 0.0
        self.reset_ambient_events()
        self.level_deaths = 0
        self.level_coins = 0
        self.level_secrets = sum(1 for secret in self.level.secret_rooms if secret["found"])
        self.mode = "playing"

    def apply_player_skills(self) -> None:
        skills = self.save_data.get("skills", {})
        if skills.get("wall_mastery"):
            self.player.wall_mastery = True
        if skills.get("air_overdrive"):
            self.player.air_overdrive = True
        if skills.get("signal_shield"):
            self.player.max_hp = 4
            self.player.hp = 4
        self.apply_player_mods()

    def purchase_skill(self, skill_index: int) -> None:
        if not 0 <= skill_index < len(SKILL_NODES):
            return
        skill_id, title, cost, _desc = SKILL_NODES[skill_index]
        if self.save_data["skills"].get(skill_id):
            self.menu_notice = f"{title} // ALREADY UNLOCKED"
        elif self.total_coins < cost:
            self.menu_notice = "NOT ENOUGH COINS"
        else:
            self.total_coins -= cost
            self.save_data["skills"][skill_id] = True
            self.menu_notice = f"{title} // UNLOCKED"
            self.save_progress()
            if self.mode == "playing":
                self.apply_player_skills()
        self.menu_notice_timer = 2.2

    def grant_coins(self, amount: int, count_as_collected: bool = True, reason: str = "") -> None:
        amount = max(0, int(amount))
        if amount <= 0:
            return
        applied_amount = amount * (2 if self.coin_multiplier_timer > 0 else 1)
        self.total_coins += applied_amount
        if count_as_collected:
            self.save_data.setdefault("stats", {})["coins_collected"] = (
                int(self.save_data["stats"].get("coins_collected", 0)) + applied_amount)
        self.save_progress()
        if reason:
            self.notice = f"{reason} // +{applied_amount} COINS"
            self.notice_timer = 2.0
        self.check_achievements()

    def register_enemy_kill(self, enemy_kind: str = "enemy") -> None:
        stats = self.save_data.setdefault("stats", {})
        stats["kills"] = int(stats.get("kills", 0)) + 1
        if self.is_arena_mode:
            reward = 1
        else:
            reward = {"shooter": 2, "flyer": 0}.get(self.player.character_id, 1)
        if reward:
            reward *= 2 if self.coin_multiplier_timer > 0 else 1
            self.total_coins += reward
            stats["coins_collected"] = int(stats.get("coins_collected", 0)) + reward
            self.notice = f"{enemy_kind.upper()} DESTROYED // +{reward} COINS"
            self.notice_timer = 1.35
        self.save_progress()
        self.check_achievements()

    def apply_pending_achievement_rewards(self) -> None:
        """Pay 5 coins once for each earned achievement, including old saves."""
        earned = set(self.save_data.get("achievements", []))
        paid = set(self.save_data.get("achievement_rewards", []))
        known = {item[0] for item in ACHIEVEMENTS}
        pending = earned.intersection(known) - paid
        if pending:
            self.total_coins += 5 * len(pending)
            self.save_data["achievement_rewards"] = sorted(paid.union(pending))
            self.save_progress()

    def unlock_achievement(self, achievement_id: str) -> None:
        unlocked = self.save_data["achievements"]
        if achievement_id not in unlocked:
            unlocked.append(achievement_id)
            paid = self.save_data.setdefault("achievement_rewards", [])
            if achievement_id not in paid:
                self.total_coins += 5
                paid.append(achievement_id)
            label = next((item[1] for item in ACHIEVEMENTS if item[0] == achievement_id), achievement_id)
            self.menu_notice = f"ACHIEVEMENT UNLOCKED // {label}"
            self.menu_notice_timer = 3.0
            self.notice = f"ACHIEVEMENT UNLOCKED // {label}"
            self.notice_timer = 3.0
            self.achievement_popup_title = label
            self.achievement_popup_timer = 4.2
            self.play_sfx("achievement")
            self.save_progress()

    def check_achievements(self) -> None:
        stats = self.save_data["stats"]
        conditions = {
            "first_blood": stats["kills"] >= 1,
            "coin_runner": stats["coins_collected"] >= 50,
            "hidden_paths": len(self.save_data.get("found_secrets", [])) >= 1,
            "wall_dancer": stats["wall_jumps"] >= 10,
            "machine_breaker": stats["kills"] >= 25,
            "core_down": bool(self.save_data.get("boss_cleared")),
            "signal_complete": stats["levels_completed"] >= 10,
            "contract_runner": len(self.save_data.get("quest_claimed", [])) >= 1,
            "warden_down": bool(self.save_data.get("warden_cleared")),
            "perfect_signal": sum(1 for item in self.save_data.get("level_ratings", {}).values()
                                  if isinstance(item, dict) and item.get("grade") == "S") >= 5,
        }
        for achievement_id, condition in conditions.items():
            if condition:
                self.unlock_achievement(achievement_id)


    def complete_current_level(self) -> None:
        # The imported editor map is a sandbox test: clear it without changing
        # campaign completion, unlocks, boss flags, or the resume sector.
        if self.mode != "playing":
            return
        if self.level_index == 10:
            self.score += 500
            self.last_rating = self.calculate_level_rating()
            self.pending_next_level = None
            self.notice = "TEST LEVEL CLEARED // CAMPAIGN UNCHANGED"
            self.notice_timer = 3.2
            self.save_progress()
            self.mode = "level_result"
            return
        completed_key = str(self.level_index)
        if completed_key not in self.save_data["completed_levels"]:
            self.save_data["completed_levels"].append(completed_key)
        self.save_data["stats"]["levels_completed"] = len(self.save_data["completed_levels"])
        self.score += 500
        rating = self.calculate_level_rating()
        ratings = self.save_data.setdefault("level_ratings", {})
        previous = ratings.get(completed_key)
        grade_order = {"C": 1, "B": 2, "A": 3, "S": 4}
        if (not isinstance(previous, dict) or
                grade_order.get(rating["grade"], 0) > grade_order.get(previous.get("grade", "C"), 0) or
                (rating["grade"] == previous.get("grade") and rating["time"] < float(previous.get("time", 999999)))):
            ratings[completed_key] = rating
        self.last_rating = rating
        self.save_data["filter_charge"] = min(100, int(self.save_data.get("filter_charge", 0)) + 8)

        if self.level_index == 4:
            self.save_data["boss_cleared"] = True
            self.save_data["unlocked_flyer"] = True
            self.save_data["unlocked_levels"] = max(self.save_data["unlocked_levels"], 6)
            self.pending_next_level = 5
            self.notice = "AERIS UNLOCKED // THE VERTICAL SIGNAL BEGINS"
        elif self.level_index < len(LEVELS) - 1:
            self.save_data["unlocked_levels"] = max(
                self.save_data["unlocked_levels"], self.level_index + 2)
            self.pending_next_level = self.level_index + 1
            self.notice = f"SECTOR {self.level_index + 2:02d} UNLOCKED"
        else:
            self.pending_next_level = None
            self.save_data["warden_cleared"] = True
            self.notice = "OXYGEN // THE WARDEN IS SILENT"
            if (len(set(self.save_data.get("completed_levels", []))) >= len(LEVELS)
                    and not self.save_data.get("postgame_event_seen", False)):
                self.save_data["postgame_event_pending"] = True
        self.save_data["last_level"] = (self.pending_next_level if self.pending_next_level is not None
                                         else self.level_index)
        self.notice_timer = 3.2
        self.save_progress()
        self.check_achievements()

        self.mode = "level_result"
    def choose_character(self, index: int) -> None:
        index = max(0, min(len(CHARACTER_IDS) - 1, index))
        if not self.character_is_unlocked(CHARACTER_IDS[index]):
            self.menu_notice = "AERIS LOCKED // CLEAR ALL 5 SECTORS + THE CORE"
            self.menu_notice_timer = 2.6
            return
        self.character_index = index
        self.character_select_selection = self.character_index
        self.character_selected = True
        self.save_data["selected_character"] = self.character_id
        self.save_data["character_selected"] = True
        self.save_progress()
        if self.pending_start_level is not None:
            pending = self.pending_start_level
            self.pending_start_level = None
            self.pending_next_level = None
            self.score = 0
            self.notice = ""
            self.notice_timer = 0.0
            self.shake = 0.0
            self.load_level(pending)
            return
        self.mode = "personnel" if self.personnel_open else "menu"
        self.menu_selection = 0

    def fire_player_shot(self) -> None:
        if self.is_awakening_sector():
            return
        character_id = self.player.character_id
        if self.mode not in ("playing", "safehouse") or character_id not in ("shooter", "flyer"):
            return
        if self.player.shoot_cooldown > 0:
            return
        direction = self.player.facing
        x = self.player.x + self.player.w / 2 + direction * 21
        y = self.player.y + 19
        is_flyer = character_id == "flyer"
        color = CHARACTERS[character_id]["accent"]
        # Cipher needs two shots for a 3-HP mob and 36 shots for the Core.
        # Aeris kills a normal mob in one shot and needs 18 shots for the Core.
        damage = 3 if is_flyer else 2
        cooldown = 0.5 if is_flyer else 1.3
        owned = set(self.save_data.get("character_mods", {}).get(character_id, []))
        if character_id == "shooter" and "quick_charge" in owned:
            cooldown = 0.95
        if character_id == "flyer" and "starfall" in owned:
            damage = 4
        self.projectiles.append(Projectile(
            x, y, direction * (880.0 if is_flyer else 760.0), 0.0,
            color, damage=damage, life=0.72 if is_flyer else 0.78, radius=7 if is_flyer else 6,
            pierce=1 if character_id == "shooter" and "piercing_rounds" in owned else 0))
        self.play_sfx("shoot")
        self.player.shoot_cooldown = cooldown
        self.make_burst(x, y, color, 4 if is_flyer else 3)

    def make_burst(self, x: float, y: float, color, amount: int = 12) -> None:
        for _ in range(amount):
            angle = random.random() * math.tau
            speed = random.uniform(55, 230)
            self.particles.append(Particle(x, y, color,
                                           math.cos(angle) * speed,
                                           math.sin(angle) * speed,
                                           random.uniform(0.25, 0.65),
                                           random.uniform(2, 4)))
        if len(self.particles) > 420:
            del self.particles[:len(self.particles) - 420]

    def damage_player(self) -> None:
        if self.player.invuln > 0:
            return
        self.player.hp -= 1
        self.play_sfx("death")
        self.level_deaths += 1
        self.save_data.setdefault("stats", {}).setdefault("deaths", 0)
        self.save_data["stats"]["deaths"] += 1
        self.save_data["last_run_deaths"] = int(self.save_data.get("last_run_deaths", 0)) + 1
        self.shake = 0.25
        self.make_burst(self.player.x + 15, self.player.y + 20, RED, 22)
        if self.player.hp <= 0:
            self.save_data["last_level"] = self.level_index
            self.save_data["filter_charge"] = max(0, int(self.save_data.get("filter_charge", 0)) - 10)
            self.pending_next_level = None
            self.save_progress()
            deaths = int(self.save_data.get("last_run_deaths", 0))
            self.notice = "SIGNAL LOST // CREW RECOVERED YOU"
            self.notice_timer = 3.0
            self.enter_safehouse()
            self.menu_notice = f"RECOVERY LOG // {deaths} FATAL SIGNALS RECORDED"
            self.menu_notice_timer = 3.2
        else:
            self.player.respawn(self.level.checkpoint_spawn, keep_hp=True)
            self.notice = "SIGNAL RESTORED"
            self.notice_timer = 1.3

    def process_dash_event(self) -> None:
        if (self.mode == "playing" and self.boss_intro_timer <= 0
                and not self.is_awakening_sector()):
            old_dash = self.player.dash_time
            self.player.begin_dash(self.particles)
            if self.player.dash_time > old_dash:
                self.play_sfx("dash")

    def toggle_language(self) -> None:
        self.language = "ru" if self.language == "en" else "en"
        self.save_data["language"] = self.language
        set_language(self.language)
        self.save_progress()

    def open_graphics_settings(self, return_mode: str = "menu") -> None:
        self.settings_return_mode = return_mode
        self.settings_selection = 1 if self.graphics_mode == "detail" else 0
        self.mode = "settings"

    def close_graphics_settings(self) -> None:
        self.mode = self.settings_return_mode

    def set_graphics_mode(self, mode: str) -> None:
        selected = "performance" if mode == "performance" else "detail"
        self.settings_selection = 0 if selected == "performance" else 1
        if selected == self.graphics_mode:
            return
        self.graphics_mode = selected
        self.save_data["graphics_mode"] = selected
        self.save_progress()
        self.notice = "GRAPHICS MODE // PERFORMANCE" if selected == "performance" else "GRAPHICS MODE // DETAIL"
        self.notice_timer = 1.8

    def spawn_healing_crystal(self) -> None:
        """Place a rare boss-heal crystal on a safe, solid platform, never over a pit."""
        candidates = []
        for platform in self.level.platforms:
            if platform.h < 45 or platform.w < 90 or platform.y < 420:
                continue
            if self.boss_arena_bounds is not None:
                arena_left, arena_right, _floor_y = self.boss_arena_bounds
                if platform.x < arena_left or platform.x + platform.w > arena_right:
                    continue
            left = int(platform.x) + 34
            right = int(platform.x + platform.w) - 34
            if right <= left:
                continue
            for _ in range(5):
                x = random.randint(left, right)
                if any(spike.left - 40 <= x <= spike.right + 40 for spike in self.level.spikes):
                    continue
                candidates.append((x, platform.y - 24))
        if candidates:
            x, y = random.choice(candidates)
            self.healing_crystal = HealingCrystal(float(x), float(y), random.random() * math.tau)
            self.notice = "RARE HEALING CRYSTAL // +1 HP"
            self.notice_timer = 3.0

    def open_menu_item(self, index: int) -> None:
        self.menu_selection = max(0, min(5, int(index)))
        if index == 0:
            self.start_game()
        elif index == 1:
            self.enter_safehouse()
        elif index == 2:
            self.mode = "level_select"
            self.level_select_selection = 0
        elif index == 3:
            self.mode = "personnel"
            self.personnel_selection = 0
            self.personnel_open = True
        elif index == 4:
            self.check_achievements()
            self.mode = "achievements"
            self.achievement_scroll = 0
        elif index == 5:
            self.open_graphics_settings("menu")

    def open_level_editor(self) -> None:
        editor_url = "https://maksimon2008-hub.github.io/oxygen-game/editor/"
        if self.browser_window is not None:
            try:
                self.browser_window.open(editor_url, "_blank")
                return
            except Exception:
                pass
        try:
            import webbrowser
            webbrowser.open_new_tab(editor_url)
        except Exception:
            pass
    def start_autumn_hills(self) -> None:
        self.autumn_hills_scene = AutumnHillsScene((WIDTH, HEIGHT))
        self.mode = "autumn_hills"
    def draw_personnel(self) -> None:
        self.draw_background(THEMES[1], 1)
        draw_text(self.screen, self.font_l, "PERSONNEL", WHITE, (WIDTH // 2, 83), center=True)
        draw_text(self.screen, self.font_xs, "SELECT YOUR OPERATIVE",
                  CYAN, (WIDTH // 2, 125), center=True, shadow=False)
        choices = [
            ("CHARACTER ROSTER", "Choose one of the four playable runners."),
            ("BACK TO MENU", "Return to the main console."),
        ]
        for i, (title, desc) in enumerate(choices):
            rect = pygame.Rect(235, 220 + i * 112, 630, 82)
            selected = i == self.personnel_selection
            pygame.draw.rect(self.screen, (15, 38, 57) if selected else (8, 19, 35), rect, border_radius=10)
            pygame.draw.rect(self.screen, CYAN if selected else (52, 76, 98), rect, 2 if selected else 1, border_radius=10)
            draw_text(self.screen, self.font_m, title, WHITE, (rect.x + 22, rect.y + 11), shadow=False)
            draw_text(self.screen, self.font_xs, desc, MUTED, (rect.x + 22, rect.y + 46), shadow=False)
        draw_text(self.screen, self.font_xs, "UP / DOWN TO SELECT  //  ENTER TO OPEN  //  ESC BACK",
                  MUTED, (WIDTH // 2, 590), center=True, shadow=False)

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.QUIT:
            self.running = False
            return
        if event.type == pygame.VIDEORESIZE and not self.fullscreen:
            self.windowed_size = (max(640, event.w), max(360, event.h))
            self.display = pygame.display.set_mode(self.windowed_size, pygame.RESIZABLE)
            self._scaled_frame = None
            self._scaled_size = None
            return

        if self.mode == "autumn_hills":
            if event.type == pygame.KEYDOWN and event.key == pygame.K_F11:
                self.toggle_fullscreen()
                return
            if event.type == pygame.KEYDOWN and event.key == pygame.K_F3:
                self.show_fps = not self.show_fps
                return
            if self.autumn_hills_scene is not None and self.autumn_hills_scene.handle_event(event):
                self.autumn_hills_scene = None
                self.mode = "menu"
                self.menu_selection = 0
            return

        if event.type == pygame.JOYBUTTONDOWN and self.mode == "playing" and self.level_index in (1, 2):
            if event.button == 4 and self.navigation_unlocked:  # LB / L1
                self.map_open = not self.map_open
                return
            if event.button == 3 and self.level_index == 1:  # Y / Triangle: interact
                self.handle_continuation_interaction()
                return

        if event.type == pygame.KEYDOWN:
            if event.key == pygame.K_F11 or (
                    event.key == pygame.K_RETURN and event.mod & pygame.KMOD_ALT):
                self.toggle_fullscreen()
                return
            if event.key == pygame.K_F3:
                self.show_fps = not self.show_fps
                return

            if self.mode == "menu" and event.key == pygame.K_l:
                self.toggle_language()
                return

            if self.mode == "settings":
                if event.key == pygame.K_ESCAPE:
                    self.close_graphics_settings()
                elif event.key in (pygame.K_UP, pygame.K_w):
                    self.settings_selection = (self.settings_selection - 1) % 3
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    self.settings_selection = (self.settings_selection + 1) % 3
                elif event.key in (pygame.K_LEFT, pygame.K_a):
                    self.set_graphics_mode("performance")
                elif event.key in (pygame.K_RIGHT, pygame.K_d):
                    self.set_graphics_mode("detail")
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    if self.settings_selection == 0:
                        self.set_graphics_mode("performance")
                    elif self.settings_selection == 1:
                        self.set_graphics_mode("detail")
                    else:
                        self.close_graphics_settings()
                return

            if self.mode == "menu":
                if event.key in (pygame.K_UP, pygame.K_w):
                    if self.menu_selection == 5:
                        self.menu_selection = 4
                    elif self.menu_selection == 4:
                        self.menu_selection = 2
                    elif self.menu_selection >= 2:
                        self.menu_selection -= 2
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    if self.menu_selection < 2:
                        self.menu_selection += 2
                    elif self.menu_selection in (2, 3):
                        self.menu_selection = 4
                    elif self.menu_selection == 4:
                        self.menu_selection = 5
                elif event.key in (pygame.K_LEFT, pygame.K_a):
                    if self.menu_selection in (1, 3):
                        self.menu_selection -= 1
                    elif self.menu_selection == 4:
                        self.menu_selection = 2
                elif event.key in (pygame.K_RIGHT, pygame.K_d):
                    if self.menu_selection in (0, 2):
                        self.menu_selection += 1
                    elif self.menu_selection == 4:
                        self.menu_selection = 3
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    self.open_menu_item(self.menu_selection)

            elif self.mode == "safehouse":
                if self.safehouse_event_active:
                    return
                if event.key in (pygame.K_SPACE, pygame.K_w, pygame.K_UP):
                    if self.player.character_id == "flyer" and not self.player.on_ground:
                        self.player.flight_requested = True
                    else:
                        self.player.jump_buffer = 0.13
                elif event.key in (pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_x):
                    old_dash = self.player.dash_time
                    self.player.begin_dash(self.particles)
                    if self.player.dash_time > old_dash:
                        self.play_sfx("dash")
                elif event.key in (pygame.K_j, pygame.K_c):
                    self.fire_player_shot()
                elif event.key in (pygame.K_e, pygame.K_RETURN):
                    self.interact_safehouse()
                elif event.key == pygame.K_ESCAPE:
                    self.mode = "menu"
                    self.menu_selection = 0

            elif self.mode == "radio_console":
                if event.key in (pygame.K_LEFT, pygame.K_a):
                    self.radio_selection = (self.radio_selection - 1) % len(RADIO_TRANSMISSIONS)
                    self.radio_confirm_timer = 0.0
                elif event.key in (pygame.K_RIGHT, pygame.K_d):
                    self.radio_selection = (self.radio_selection + 1) % len(RADIO_TRANSMISSIONS)
                    self.radio_confirm_timer = 0.0
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    self.save_data["radio_log_index"] = self.radio_selection
                    self.save_progress()
                    self.radio_confirm_timer = 1.2
                elif event.key in (pygame.K_ESCAPE, pygame.K_e):
                    self.mode = "safehouse"

            elif self.mode == "cassette_deck":
                tapes = self.collected_cassette_ids()
                if event.key in (pygame.K_LEFT, pygame.K_a) and tapes:
                    self.cassette_selection = (self.cassette_selection - 1) % len(tapes)
                    self.cassette_playing = False
                elif event.key in (pygame.K_RIGHT, pygame.K_d) and tapes:
                    self.cassette_selection = (self.cassette_selection + 1) % len(tapes)
                    self.cassette_playing = False
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    self.toggle_cassette_playback()
                elif event.key == pygame.K_ESCAPE:
                    self.cassette_playing = False
                    self.mode = "safehouse"

            elif self.mode == "secret_room_167":
                if event.key in (pygame.K_LEFT, pygame.K_a):
                    self.secret_167_page = (self.secret_167_page - 1) % 3
                elif event.key in (pygame.K_RIGHT, pygame.K_d, pygame.K_RETURN, pygame.K_SPACE):
                    self.secret_167_page = (self.secret_167_page + 1) % 3
                elif event.key in (pygame.K_ESCAPE, pygame.K_e):
                    self.mode = "safehouse"

            elif self.mode == "safehouse_dialog":
                if event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d):
                    self.safehouse_dialog_selection = 1 - self.safehouse_dialog_selection
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    self.safehouse_dialog_action()
                elif event.key == pygame.K_ESCAPE:
                    self.mode = "safehouse"
                    self.safehouse_dialog_npc = None

            elif self.mode == "personnel":
                if event.key in (pygame.K_UP, pygame.K_w):
                    self.personnel_selection = (self.personnel_selection - 1) % 2
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    self.personnel_selection = (self.personnel_selection + 1) % 2
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    if self.personnel_selection == 0:
                        self.character_select_selection = self.character_index
                        self.personnel_open = True
                        self.mode = "character_select"
                    else:
                        self.personnel_open = False
                        self.mode = "menu"
                elif event.key == pygame.K_ESCAPE:
                    self.personnel_open = False
                    self.mode = "menu"

            elif self.mode == "character_select":
                if event.key in (pygame.K_LEFT, pygame.K_a):
                    self.character_select_selection = (self.character_select_selection - 1) % len(CHARACTER_IDS)
                elif event.key in (pygame.K_RIGHT, pygame.K_d):
                    self.character_select_selection = (self.character_select_selection + 1) % len(CHARACTER_IDS)
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    self.choose_character(self.character_select_selection)
                elif event.key == pygame.K_ESCAPE:
                    if self.personnel_open:
                        self.mode = "personnel"
                    elif self.pending_start_level is not None:
                        self.mode = self.character_return_mode
                        self.pending_start_level = None
                    else:
                        self.mode = "menu"

            elif self.mode == "level_select":
                if event.key in (pygame.K_UP, pygame.K_w):
                    self.level_select_selection = (self.level_select_selection - 1) % len(LEVELS)
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    self.level_select_selection = (self.level_select_selection + 1) % len(LEVELS)
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    self.start_selected_level(self.level_select_selection)
                elif event.key == pygame.K_ESCAPE:
                    self.mode = "menu"

            elif self.mode == "skills":
                if event.key in (pygame.K_UP, pygame.K_w):
                    self.skill_selection = (self.skill_selection - 1) % (len(SKILL_NODES) + 1)
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    self.skill_selection = (self.skill_selection + 1) % (len(SKILL_NODES) + 1)
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    if self.skill_selection < len(SKILL_NODES):
                        self.purchase_skill(self.skill_selection)
                    else:
                        self.mode = "personnel"
                elif event.key == pygame.K_ESCAPE:
                    self.mode = "personnel"

            elif self.mode == "ability_mods":
                if event.key in (pygame.K_LEFT, pygame.K_a):
                    self.mods_character_index = (self.mods_character_index - 1) % len(CHARACTER_IDS)
                elif event.key in (pygame.K_RIGHT, pygame.K_d):
                    self.mods_character_index = (self.mods_character_index + 1) % len(CHARACTER_IDS)
                elif event.key in (pygame.K_UP, pygame.K_w):
                    self.mods_selection = (self.mods_selection - 1) % 3
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    self.mods_selection = (self.mods_selection + 1) % 3
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    if self.mods_selection < 2:
                        self.purchase_ability_mod(self.mods_selection)
                    else:
                        self.mode = "safehouse"
                elif event.key == pygame.K_ESCAPE:
                    self.mode = "safehouse"

            elif self.mode == "achievements":
                if event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_SPACE):
                    self.mode = "menu"
                elif event.key in (pygame.K_UP, pygame.K_w):
                    self.achievement_scroll = max(0, self.achievement_scroll - 1)
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    self.achievement_scroll = min(max(0, len(ACHIEVEMENTS) - 7), self.achievement_scroll + 1)

            elif self.mode == "level_result":
                if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    self.continue_from_level_result()
                elif event.key == pygame.K_ESCAPE:
                    # The next sector is the primary continuation; ESC exits to
                    # the menu instead of unexpectedly detouring through SAFEHOUSE.
                    self.mode = "menu"
                    self.menu_selection = 0

            elif self.mode == "playing":
                if self.is_awakening_sector():
                    if self.awakening_scene.in_cinematic:
                        self.handle_awakening_action()
                    elif event.key in (pygame.K_e, pygame.K_RETURN):
                        self.handle_awakening_action()
                    elif event.key == pygame.K_ESCAPE:
                        self.mode = "paused"
                    elif event.key == pygame.K_r:
                        self.restart_level()
                    return
                if event.key == pygame.K_TAB:
                    if self.level_index in (1, 2) and self.navigation_unlocked:
                        self.map_open = not self.map_open
                    return
                if event.key in (pygame.K_e, pygame.K_RETURN) and self.level_index == 1:
                    self.handle_continuation_interaction()
                    return
                if self.map_open and event.key == pygame.K_ESCAPE:
                    self.map_open = False
                    return
                if self.map_open:
                    return
                if self.boss_intro_timer > 0:
                    if event.key == pygame.K_ESCAPE:
                        self.mode = "paused"
                    return
                if event.key in (pygame.K_SPACE, pygame.K_w, pygame.K_UP):
                    if self.player.character_id == "flyer" and not self.player.on_ground:
                        self.player.flight_requested = True
                    else:
                        self.player.jump_buffer = 0.13
                elif event.key in (pygame.K_LSHIFT, pygame.K_RSHIFT, pygame.K_x):
                    self.process_dash_event()
                elif event.key in (pygame.K_j, pygame.K_c):
                    self.fire_player_shot()
                elif event.key == pygame.K_ESCAPE:
                    self.mode = "paused"
                elif event.key == pygame.K_r:
                    self.restart_level()

            elif self.mode == "paused":
                if event.key == pygame.K_ESCAPE:
                    # ESC closes the pause screen and resumes the same run.
                    # Returning to the menu is an explicit pause-menu action.
                    self.mode = "playing"
                elif event.key in (pygame.K_UP, pygame.K_w):
                    self.pause_selection = (self.pause_selection - 1) % 6
                elif event.key in (pygame.K_DOWN, pygame.K_s):
                    self.pause_selection = (self.pause_selection + 1) % 6
                elif event.key in (pygame.K_LEFT, pygame.K_a, pygame.K_RIGHT, pygame.K_d) and self.pause_selection in (4, 5):
                    delta = -0.05 if event.key in (pygame.K_LEFT, pygame.K_a) else 0.05
                    key = "music" if self.pause_selection == 4 else "sfx"
                    current = self.music_volume if key == "music" else self.sfx_volume
                    self.set_audio_slider(key, current + delta, save=True)
                elif event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    if self.pause_selection == 0:
                        self.mode = "playing"
                    elif self.pause_selection == 1:
                        self.restart_level()
                    elif self.pause_selection == 2:
                        self.mode = "menu"
                        self.menu_selection = 0
                    elif self.pause_selection == 3:
                        self.open_graphics_settings("paused")

            elif self.mode in ("gameover", "victory"):
                if event.key in (pygame.K_RETURN, pygame.K_SPACE):
                    self.start_game()
                elif event.key == pygame.K_ESCAPE:
                    self.mode = "menu"
            return

        if event.type == pygame.KEYUP and event.key in (pygame.K_SPACE, pygame.K_w, pygame.K_UP):
            # AERIS flight is activated by a second airborne press and runs until
            # fuel is spent or the player lands; releasing the key won't cancel it.
            pass

        if event.type == pygame.MOUSEWHEEL and self.mode == "achievements":
            max_scroll = max(0, len(ACHIEVEMENTS) - 7)
            self.achievement_scroll = max(0, min(max_scroll, self.achievement_scroll - event.y))
            return

        if event.type == pygame.MOUSEBUTTONDOWN and event.button in (4, 5) and self.mode == "achievements":
            max_scroll = max(0, len(ACHIEVEMENTS) - 7)
            delta = -1 if event.button == 4 else 1
            self.achievement_scroll = max(0, min(max_scroll, self.achievement_scroll + delta))
            return

        if event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            if self.settings_drag is not None:
                self.settings_drag = None
                self.save_progress()
            return

        if event.type == pygame.MOUSEMOTION and self.settings_drag is not None:
            mouse_pos = self.logical_mouse_pos(event.pos)
            self.set_audio_slider(self.settings_drag, self.audio_slider_value_from_x(mouse_pos[0]))
            return

        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            mouse_pos = self.logical_mouse_pos(event.pos)
            if self.mode == "safehouse" and self.safehouse_event_active:
                return
            if self.mode == "paused":
                pause_buttons = (
                    (0, pygame.Rect(WIDTH // 2 - 145, 244, 290, 42)),
                    (1, pygame.Rect(WIDTH // 2 - 145, 292, 290, 42)),
                    (2, pygame.Rect(WIDTH // 2 - 145, 340, 290, 42)),
                    (3, pygame.Rect(WIDTH // 2 - 145, 388, 290, 42)),
                )
                for button_index, button_rect in pause_buttons:
                    if button_rect.collidepoint(mouse_pos):
                        self.pause_selection = button_index
                        if button_index == 0:
                            self.mode = "playing"
                        elif button_index == 1:
                            self.restart_level()
                        elif button_index == 2:
                            self.mode = "menu"
                            self.menu_selection = 0
                        else:
                            self.open_graphics_settings("paused")
                        return
            if self.mode == "paused" and pygame.Rect(410, 447, 340, 34).collidepoint(mouse_pos):
                self.settings_drag = "music"
                self.set_audio_slider("music", self.audio_slider_value_from_x(mouse_pos[0]))
                return
            elif self.mode == "paused" and pygame.Rect(410, 501, 340, 34).collidepoint(mouse_pos):
                self.settings_drag = "sfx"
                self.set_audio_slider("sfx", self.audio_slider_value_from_x(mouse_pos[0]))
                return
            if self.mode == "playing" and self.boss_intro_timer <= 0:
                if self.is_awakening_sector():
                    if self.awakening_scene.in_cinematic or self.awakening_scene.is_near_generator(self.player.x):
                        self.handle_awakening_action()
                    return
                self.fire_player_shot()

            elif self.mode == "settings":
                if pygame.Rect(125, 220, 410, 220).collidepoint(mouse_pos):
                    self.set_graphics_mode("performance")
                elif pygame.Rect(565, 220, 410, 220).collidepoint(mouse_pos):
                    self.set_graphics_mode("detail")
                elif pygame.Rect(WIDTH // 2 - 145, 510, 290, 48).collidepoint(mouse_pos):
                    self.close_graphics_settings()

            elif self.mode == "menu":
                if pygame.Rect(870, 23, 205, 38).collidepoint(mouse_pos):
                    self.toggle_language()
                    return
                if pygame.Rect(325, 475, 450, 42).collidepoint(mouse_pos):
                    self.open_level_editor()
                    return
                menu_rects = [
                    pygame.Rect(95, 260, 450, 42),
                    pygame.Rect(555, 260, 450, 42),
                    pygame.Rect(95, 310, 450, 42),
                    pygame.Rect(555, 310, 450, 42),
                    pygame.Rect(325, 360, 450, 42),
                    pygame.Rect(325, 420, 450, 42),
                ]
                for menu_i, rect in enumerate(menu_rects):
                    if rect.collidepoint(mouse_pos):
                        self.open_menu_item(menu_i)
                        break

            elif self.mode == "safehouse":
                # Click-to-walk targets only the remaining interactive stations.
                if pygame.Rect(self.safehouse_filter_x - 95, 245, 190, 160).collidepoint(mouse_pos):
                    self.player.x = float(self.safehouse_filter_x - self.player.w / 2)
                    self.player.y = 182.0
                    self.player.vy = 0.0
                    self.player.on_ground = True
                    self.interact_safehouse()
                    return
                if pygame.Rect(790, 275, 140, 105).collidepoint(mouse_pos):
                    self.player.x = float(861 - self.player.w / 2)
                    self.player.y = 457.0
                    self.player.vy = 0.0
                    self.player.on_ground = True
                    self.interact_safehouse()
                    return
                if pygame.Rect(600, 410, 112, 100).collidepoint(mouse_pos):
                    self.player.x = float(650 - self.player.w / 2)
                    self.player.y = 457.0
                    self.player.vy = 0.0
                    self.player.on_ground = True
                    self.interact_safehouse()
                elif pygame.Rect(365, 355, 90, 150).collidepoint(mouse_pos):
                    self.player.x = float(410 - self.player.w / 2)
                    self.player.y = 457.0
                    self.player.vy = 0.0
                    self.player.on_ground = True
                    self.interact_safehouse()
                elif pygame.Rect(self.hub_armory_x - 55, 385, 110, 125).collidepoint(mouse_pos):
                    self.player.x = float(self.hub_armory_x - self.player.w / 2)
                    self.player.y = 457.0
                    self.player.vy = 0.0
                    self.player.on_ground = True
                    self.interact_safehouse()
                elif pygame.Rect(self.hub_gate_x - 42, 355, 84, 150).collidepoint(mouse_pos):
                    self.player.x = float(self.hub_gate_x - self.player.w / 2)
                    self.player.y = 457.0
                    self.player.vy = 0.0
                    self.player.on_ground = True
                    self.interact_safehouse()

            elif self.mode == "radio_console":
                if pygame.Rect(150, 475, 800, 55).collidepoint(mouse_pos):
                    self.mode = "safehouse"
                elif mouse_pos[0] < WIDTH // 2 - 110:
                    self.radio_selection = (self.radio_selection - 1) % len(RADIO_TRANSMISSIONS)
                    self.radio_confirm_timer = 0.0
                elif mouse_pos[0] > WIDTH // 2 + 110:
                    self.radio_selection = (self.radio_selection + 1) % len(RADIO_TRANSMISSIONS)
                    self.radio_confirm_timer = 0.0
                else:
                    self.save_data["radio_log_index"] = self.radio_selection
                    self.save_progress()
                    self.radio_confirm_timer = 1.2

            elif self.mode == "cassette_deck":
                tapes = self.collected_cassette_ids()
                for index in range(10):
                    col, row = index % 5, index // 5
                    slot = pygame.Rect(65 + col * 198, 145 + row * 112, 184, 94)
                    if slot.collidepoint(mouse_pos) and str(index) in tapes:
                        self.cassette_selection = tapes.index(str(index))
                        self.cassette_playing = False
                        return
                if pygame.Rect(250, 386, 600, 150).collidepoint(mouse_pos):
                    self.toggle_cassette_playback()
                elif mouse_pos[1] > 550:
                    self.cassette_playing = False
                    self.mode = "safehouse"

            elif self.mode == "secret_room_167":
                if mouse_pos[1] > 540:
                    self.mode = "safehouse"
                elif mouse_pos[0] < WIDTH // 2:
                    self.secret_167_page = (self.secret_167_page - 1) % 3
                else:
                    self.secret_167_page = (self.secret_167_page + 1) % 3

            elif self.mode == "safehouse_dialog":
                if pygame.Rect(180, 497, 440, 42).collidepoint(mouse_pos):
                    self.safehouse_dialog_selection = 0
                    self.safehouse_dialog_action()
                elif pygame.Rect(760, 497, 160, 42).collidepoint(mouse_pos):
                    self.safehouse_dialog_selection = 1
                    self.safehouse_dialog_action()

            elif self.mode == "personnel":
                for i in range(2):
                    rect = pygame.Rect(235, 220 + i * 112, 630, 82)
                    if rect.collidepoint(mouse_pos):
                        self.personnel_selection = i
                        if i == 0:
                            self.character_select_selection = self.character_index
                            self.personnel_open = True
                            self.mode = "character_select"
                        else:
                            self.personnel_open = False
                            self.mode = "menu"
                        break

            elif self.mode == "character_select":
                for i in range(len(CHARACTER_IDS)):
                    rect = pygame.Rect(48 + i * 250, 160, 230, 350)
                    if rect.collidepoint(mouse_pos):
                        self.choose_character(i)
                        break
                if pygame.Rect(WIDTH // 2 - 145, 526, 290, 52).collidepoint(mouse_pos):
                    if self.personnel_open:
                        self.mode = "personnel"
                    elif self.pending_start_level is not None:
                        self.mode = self.character_return_mode
                        self.pending_start_level = None
                    else:
                        self.mode = "menu"

            elif self.mode == "level_select":
                for i in range(len(LEVELS)):
                    col, row = i % 3, i // 3
                    rect = pygame.Rect(45 + col * 350, 180 + row * 62, 320, 48)
                    if rect.collidepoint(mouse_pos):
                        self.start_selected_level(i)
                        break
                if pygame.Rect(WIDTH // 2 - 145, 510, 290, 48).collidepoint(mouse_pos):
                    self.mode = "menu"

            elif self.mode == "skills":
                for i in range(len(SKILL_NODES)):
                    col, row = i % 2, i // 2
                    rect = pygame.Rect(145 + col * 405, 210 + row * 125, 365, 105)
                    if rect.collidepoint(mouse_pos):
                        self.purchase_skill(i)
                if pygame.Rect(WIDTH // 2 - 145, 490, 290, 48).collidepoint(mouse_pos):
                    self.mode = "personnel"

            elif self.mode == "ability_mods":
                for i in range(len(CHARACTER_IDS)):
                    tab = pygame.Rect(42 + i * 255, 132, 244, 82)
                    if tab.collidepoint(mouse_pos):
                        self.mods_character_index = i
                        self.mods_selection = 0
                        break
                else:
                    if pygame.Rect(150, 300, 800, 88).collidepoint(mouse_pos):
                        self.mods_selection = 0
                        self.purchase_ability_mod(0)
                    elif pygame.Rect(150, 405, 800, 88).collidepoint(mouse_pos):
                        self.mods_selection = 1
                        self.purchase_ability_mod(1)
                    elif pygame.Rect(WIDTH // 2 - 170, 525, 340, 44).collidepoint(mouse_pos):
                        self.mode = "safehouse"

            elif self.mode == "achievements":
                if pygame.Rect(WIDTH // 2 - 145, 545, 290, 48).collidepoint(mouse_pos):
                    self.mode = "menu"

            elif self.mode == "level_result":
                button_y = 548 if self.level_index == 2 and self.pending_next_level == 3 else 530
                button_width = 340 if self.level_index == 10 else 290
                if pygame.Rect(WIDTH // 2 - button_width // 2, button_y, button_width, 52).collidepoint(mouse_pos):
                    self.continue_from_level_result()

            elif self.mode == "paused":
                if pygame.Rect(WIDTH // 2 - 145, 300, 290, 44).collidepoint(mouse_pos):
                    self.mode = "playing"
                elif pygame.Rect(WIDTH // 2 - 145, 352, 290, 44).collidepoint(mouse_pos):
                    self.restart_level()
                elif pygame.Rect(WIDTH // 2 - 145, 404, 290, 44).collidepoint(mouse_pos):
                    self.mode = "menu"
                    self.menu_selection = 0

            elif self.mode in ("gameover", "victory"):
                if pygame.Rect(WIDTH // 2 - 145, 410, 290, 58).collidepoint(mouse_pos):
                    self.start_arena_mode() if self.is_arena_mode else self.start_game()

    def update(self, dt: float) -> None:
        if self.mode == "autumn_hills":
            if self.autumn_hills_scene is not None:
                self.autumn_hills_scene.update(dt)
            return
        self.time += dt
        self.shake = max(0.0, self.shake - dt)
        self.notice_timer = max(0.0, self.notice_timer - dt)
        self.menu_notice_timer = max(0.0, self.menu_notice_timer - dt)
        self.radio_confirm_timer = max(0.0, self.radio_confirm_timer - dt)
        self.achievement_popup_timer = max(0.0, self.achievement_popup_timer - dt)
        if self.mode == "playing":
            self.coin_multiplier_timer = max(0.0, self.coin_multiplier_timer - dt)

        mobile_fire = False
        mobile_dash = False
        mobile_jump = False
        mobile_jump_held = False
        mobile_menu = False
        mobile_interact = False
        mobile_map = False
        pad_interact = False
        pad_map = False
        mobile_axis = 0.0
        pad_action = False
        pad_jump_held = False
        pad_jump_tap = False
        # Desktop builds never touch the browser bridge. On web, poll only the
        # live touch values each frame; DOM lookups/style writes happen once
        # when the mode or selected operative actually changes.
        if self.browser_window is not None:
            try:
                browser_window = self.browser_window
                # Digital left/right buttons are converted to the same -1..1
                # movement axis used by the player on keyboard and analogue input.
                pad_axis = float(browser_window.oxygen_pad_axis)
                pad_jump_held = bool(browser_window.oxygen_pad_jump)
                mobile_left = bool(browser_window.oxygen_touch_left)
                mobile_right = bool(browser_window.oxygen_touch_right)
                mobile_axis = float(int(mobile_right) - int(mobile_left))
                if abs(pad_axis) > abs(mobile_axis):
                    mobile_axis = pad_axis
                # Jump/menu are queued in JavaScript until this frame consumes them,
                # so a quick tap cannot disappear between two game frames.
                pad_jump_tap = bool(browser_window.oxygen_pad_jump_tap)
                mobile_jump = bool(browser_window.oxygen_touch_jump) or pad_jump_tap
                browser_window.oxygen_pad_jump_tap = False
                if pad_jump_tap and self.mode not in ("playing", "safehouse"):
                    pygame.event.post(pygame.event.Event(
                        pygame.KEYDOWN, key=pygame.K_SPACE, mod=0, unicode=" "
                    ))
                mobile_jump_held = pad_jump_held or bool(browser_window.oxygen_touch_jump_held)
                mobile_menu = bool(browser_window.oxygen_touch_menu) or bool(browser_window.oxygen_pad_menu)
                browser_window.oxygen_pad_menu = False
                pad_action = bool(browser_window.oxygen_pad_action)
                browser_window.oxygen_pad_action = False
                pad_interact = bool(browser_window.oxygen_pad_interact)
                browser_window.oxygen_pad_interact = False
                pad_map = bool(browser_window.oxygen_pad_map)
                browser_window.oxygen_pad_map = False
                mobile_map = bool(browser_window.oxygen_touch_map)
                browser_window.oxygen_touch_map = False
                # D-pad and stick also navigate menus; only send key presses on the rising edge.
                nav = {
                    "up": bool(browser_window.oxygen_pad_up),
                    "down": bool(browser_window.oxygen_pad_down),
                    "left": bool(browser_window.oxygen_pad_left),
                    "right": bool(browser_window.oxygen_pad_right),
                }
                previous = getattr(self, "_pad_nav_previous", {})
                for direction, pressed in nav.items():
                    if pressed and not previous.get(direction, False):
                        key = {"up": pygame.K_UP, "down": pygame.K_DOWN,
                               "left": pygame.K_LEFT, "right": pygame.K_RIGHT}[direction]
                        pygame.event.post(pygame.event.Event(
                            pygame.KEYDOWN, key=key, mod=0, unicode=""
                        ))
                self._pad_nav_previous = nav
                if mobile_jump:
                    browser_window.oxygen_touch_jump = False
                if mobile_menu:
                    browser_window.oxygen_touch_menu = False
                mobile_fire = bool(browser_window.oxygen_touch_fire)
                mobile_dash = bool(browser_window.oxygen_touch_dash)
                if mobile_dash:
                    browser_window.oxygen_touch_dash = False
                mobile_interact = bool(browser_window.oxygen_touch_interact)
                browser_window.oxygen_touch_interact = False
                awakening_controls = self.is_awakening_sector()
                awakening_near = (awakening_controls
                                  and self.awakening_scene.is_near_generator(self.player.x)
                                  and self.awakening_scene.stage == "explore")
                continuation_near_terminal = (
                    self.mode == "playing" and self.level_index == 1 and self.level.checkpoints
                    and not self.continuation_terminal_complete
                    and abs(self.player.x + self.player.w / 2 - self.level.checkpoints[0].x) < 112
                )
                ui_state = (self.mode, self.player.character_id, awakening_controls,
                            self.awakening_scene.stage if awakening_controls else "",
                            awakening_near, self.navigation_unlocked, self.level_index,
                            bool(continuation_near_terminal))
                if ui_state != self._mobile_ui_state:
                    controls = self.mobile_controls_element
                    action = self.mobile_action_element
                    jump = self.mobile_jump_element
                    map_button = self.mobile_map_element
                    if controls is not None:
                        controls.style.display = (
                            "flex" if self.mode in ("playing", "safehouse", "paused") else "none"
                        )
                    if awakening_controls:
                        if jump is not None:
                            jump.style.display = "none"
                        if action is not None and self.awakening_scene.in_cinematic:
                            action.innerText = localize("SKIP")
                            action.style.display = "block"
                            action.setAttribute("data-action", "interact")
                        elif action is not None and awakening_near:
                            action.innerText = localize("USE")
                            action.style.display = "block"
                            action.setAttribute("data-action", "interact")
                        elif action is not None:
                            action.style.display = "none"
                    elif self.level_index == 1 and action is not None:
                        if jump is not None:
                            jump.style.display = "block"
                        if continuation_near_terminal:
                            action.innerText = "USE"
                            action.style.display = "block"
                            action.setAttribute("data-action", "interact")
                        elif self.player.character_id == "runner":
                            action.innerText = "DASH"
                            action.style.display = "block"
                            action.setAttribute("data-action", "dash")
                        else:
                            action.style.display = "none"
                    elif action is not None:
                        if jump is not None:
                            jump.style.display = "block"
                        # Show only the selected operative's actual special-action button.
                        if self.player.character_id == "runner":
                            action.innerText = "DASH"
                            action.style.display = "block"
                            action.setAttribute("data-action", "dash")
                        elif self.player.character_id == "jumper":
                            action.style.display = "none"
                        else:
                            action.innerText = "FIRE"
                            action.style.display = "block"
                            action.setAttribute("data-action", "fire")
                    if map_button is not None:
                        map_button.style.display = (
                            "block" if self.mode == "playing" and self.level_index in (1, 2)
                            and self.navigation_unlocked else "none"
                        )
                    self._mobile_ui_state = ui_state
            except Exception:
                mobile_axis = 0.0
                mobile_jump = False
                mobile_jump_held = False
                mobile_menu = False
                mobile_interact = False
                mobile_dash = False
                mobile_fire = False
        # X triggers the selected operative's special action.
        if (mobile_map or pad_map) and self.mode == "playing" and self.level_index in (1, 2):
            if self.navigation_unlocked:
                self.map_open = not self.map_open
            else:
                self.notice = "NAVIGATION MODULE REQUIRED"
                self.notice_timer = 1.8
        if pad_interact and self.mode == "playing" and self.level_index == 1:
            self.handle_continuation_interaction()
        if pad_action:
            if self.mode == "playing" and self.is_awakening_sector():
                self.handle_awakening_action()
            elif self.mode == "playing":
                if self.player.character_id == "runner":
                    self.process_dash_event()
                elif self.player.character_id != "jumper":
                    self.fire_player_shot()
            elif self.mode == "safehouse":
                if self.player.character_id == "runner":
                    old_dash = self.player.dash_time
                    self.player.begin_dash(self.particles)
                    if self.player.dash_time > old_dash:
                        self.play_sfx("dash")
                elif self.player.character_id != "jumper":
                    self.fire_player_shot()
        self.player.mobile_axis = max(-1.0, min(1.0, mobile_axis))
        self.player.mobile_jump = mobile_jump
        self.player.mobile_jump_held = mobile_jump_held
        self.mobile_fire = mobile_fire
        if self.mode == "playing" and self.is_awakening_sector():
            if mobile_interact or mobile_dash:
                self.handle_awakening_action()
        elif mobile_interact and self.mode == "playing" and self.level_index == 1:
            self.handle_continuation_interaction()
        elif mobile_dash and self.mode == "playing" and self.player.character_id == "runner":
            self.process_dash_event()
        # A tap is a one-shot jump request; no key-up event is required.
        if mobile_jump and self.mode in ("playing", "safehouse"):
            # A touch tap can begin and end between two WASM frames. Keep the
            # jump held briefly so the variable-height impulse is not cut off.
            self.player.mobile_jump_hold_timer = max(self.player.mobile_jump_hold_timer, 0.20)
            if self.player.character_id == "flyer" and not self.player.on_ground:
                self.player.flight_requested = True
            else:
                self.player.jump_buffer = 0.16
        self.mobile_jump_was_down = False
        if (mobile_menu and not self.safehouse_event_active):
            # The mobile MENU control behaves exactly like Escape on a keyboard:
            # pause while playing, resume from pause, and back out of submenus.
            # Queue the event so every screen uses its existing Escape handler.
            try:
                pygame.event.post(pygame.event.Event(
                    pygame.KEYDOWN, key=pygame.K_ESCAPE, mod=0, unicode=""
                ))
            except Exception:
                pass
        self.update_music_scene(dt)
        if self.mode == "safehouse":
            self.update_safehouse(dt)
            return
        if self.mode != "playing" or self.map_open:
            return
        self.continuation_transition_timer = max(0.0, self.continuation_transition_timer - dt)
        if self.level_index in (1, 2) and self.player.dash_time > 0:
            self.continuation_dash_used = True
            self.continuation_last_dash_x = self.player.x + self.player.w / 2
        if self.level_index == 1 and self.continuation_terminal_elapsed >= 0:
            self.continuation_terminal_elapsed += dt
            if self.continuation_terminal_elapsed >= ContinuationScene.TERMINAL_LENGTH:
                self.continuation_terminal_complete = True
                self.navigation_unlocked = True
                self.save_data["navigation_module"] = True
                if self.level.checkpoints:
                    self.level.checkpoints[0].active = True
                self.save_progress()
                self.notice = "NAVIGATION MODULE RECOVERED // AWAKENING COMPLETE"
                self.notice_timer = 5.0
                self.play_sfx("checkpoint")
        if self.level_index == 1 and self.continuation_gate_elapsed >= 0:
            self.continuation_gate_elapsed += dt
            if self.continuation_gate_elapsed >= ContinuationScene.GATE_LENGTH:
                self.complete_current_level()
                self.load_level(2)
                self.continuation_transition_timer = 0.85
            return
        if self.is_awakening_sector():
            self.update_awakening_scene(dt)
            if self.awakening_scene.in_cinematic:
                return
        self.level_elapsed += dt
        self.update_ambient_events(dt)
        if self.boss_intro_timer > 0:
            self.boss_intro_timer = max(0.0, self.boss_intro_timer - dt)
            self.player.vx = 0.0
            self.player.vy = 0.0
            self.player.jump_buffer = 0.0
            self.player.mobile_jump_hold_timer = 0.0
            self.particles = [particle for particle in self.particles if particle.update(dt)]
            return

        keys = pygame.key.get_pressed()
        mouse_buttons = pygame.mouse.get_pressed()
        shoot_held = (keys[pygame.K_j] or keys[pygame.K_c] or mobile_fire
                      or (len(mouse_buttons) > 0 and mouse_buttons[0]))
        if self.player.character_id in ("shooter", "flyer") and shoot_held:
            self.fire_player_shot()
        riding = None
        player_rect_before = self.player.rect
        # Detect support from the feet rather than trusting only on_ground:
        # tiny rounding gaps used to make the player stop being carried for a frame.
        if self.player.vy >= -45.0:
            riding_candidates = []
            for moving in self.level.moving_platforms:
                moving_rect = moving.rect
                foot_gap = player_rect_before.bottom - moving_rect.top
                horizontal_overlap = (player_rect_before.right > moving_rect.left + 2
                                      and player_rect_before.left < moving_rect.right - 2)
                if -8 <= foot_gap <= 9 and horizontal_overlap:
                    riding_candidates.append((abs(foot_gap), moving))
            if riding_candidates:
                riding = min(riding_candidates, key=lambda item: item[0])[1]
        self.level.update(dt, self.player.x + self.player.w / 2, self.player.y + self.player.h / 2)
        if riding is not None:
            # Carry riders in two collision-resolved steps. This prevents a
            # moving platform from pushing the player through a nearby wall or
            # ceiling when its direction changes.
            dx, dy = riding.delta_x, riding.delta_y
            self.player.x += dx
            carried = self.player.rect
            for solid in self.level.solids:
                if solid == riding.rect or not carried.colliderect(solid):
                    continue
                if dx > 0:
                    carried.right = solid.left
                elif dx < 0:
                    carried.left = solid.right
                self.player.x = float(carried.x)
                self.player.vx = 0.0
            self.player.y += dy
            carried = self.player.rect
            for solid in self.level.solids:
                if solid == riding.rect or not carried.colliderect(solid):
                    continue
                if dy < 0:
                    carried.top = solid.bottom
                    self.player.y = float(carried.y)
                    self.player.vy = max(0.0, self.player.vy)
                elif dy > 0:
                    carried.bottom = solid.top
                    self.player.y = float(carried.y)
                    self.player.vy = 0.0
                    self.player.on_ground = True
        self.player.wall_mastery = bool(self.save_data["skills"].get("wall_mastery", False))
        previous_wall_jumps = self.player.wall_jump_count
        previous_jump_count = self.player.jump_count
        previous_on_ground = self.player.on_ground
        self.footstep_timer = max(0.0, self.footstep_timer - dt)
        self.player.update(dt, keys, self.level, self.particles)

        # A moving platform is a persistent support surface, not just a
        # one-frame positional nudge. Re-anchor a rider after normal player
        # physics so gravity/rounding cannot gradually make them slide through
        # the platform or lose ground contact while it moves vertically.
        if riding is not None and self.player.vy >= -45.0:
            platform_rect = riding.rect
            player_rect = self.player.rect
            horizontal_overlap = (player_rect.right > platform_rect.left + 1
                                  and player_rect.left < platform_rect.right - 1)
            foot_gap = player_rect.bottom - platform_rect.top
            if horizontal_overlap and -16 <= foot_gap <= 20:
                snapped = self.player.rect
                snapped.bottom = platform_rect.top
                # Never snap through a ceiling, wall, or another platform.
                blocked = any(
                    solid != platform_rect and snapped.colliderect(solid)
                    for solid in self.level.solids
                )
                if not blocked:
                    self.player.y = float(snapped.y)
                    self.player.vy = 0.0
                    self.player.on_ground = True
                    self.player.coyote = 0.105
                    self.player.dash_used = False
                    self.player.jump_count = 0

        if self.player.jump_count > previous_jump_count:
            self.play_sfx("jump")
        self.landing_sfx_cooldown = max(0.0, self.landing_sfx_cooldown - dt)
        if (not previous_on_ground and self.player.on_ground
                and self.landing_sfx_cooldown <= 0.0):
            self.play_sfx("landing")
            self.landing_sfx_cooldown = 0.24
        if (self.player.on_ground and abs(self.player.vx) > 115
                and self.player.dash_time <= 0 and self.footstep_timer <= 0):
            self.play_sfx("footstep")
            self.footstep_timer = 0.34
        if (self.player.character_id == "jumper" and previous_jump_count >= 1
                and self.player.jump_count > previous_jump_count):
            self.play_sfx("double_jump")
        if getattr(self.player, "is_flying", False):
            self.play_sfx("flight")
        else:
            self.stop_flight_sfx()
        if self.player.wall_jump_count > previous_wall_jumps:
            gained = self.player.wall_jump_count - previous_wall_jumps
            self.save_data["stats"]["wall_jumps"] += gained
            self.check_achievements()

        # Trigger one bridge segment at a time, immediately after the player
        # lands on it. The warning gives enough time to keep moving forward.
        if self.player.on_ground:
            for bridge in self.level.breakaway_platforms:
                if (bridge.state == "ready"
                        and bridge.rect.collidepoint(self.player.rect.centerx,
                                                     self.player.rect.bottom + 2)):
                    bridge.trigger()
                    break
        if self.level.boss is not None and not self.level.boss.active and not self.level.boss.defeated:
            activation_x = self.level.width - 760 if self.level_index in (4, 9) else 3920
            if self.player.x > activation_x:
                self.level.boss.active = True
                self.start_boss_arena()
                self.notice = f"{self.level.boss.name} AWAKENS // BOSS PLATFORM LOCKED"
                self.notice_timer = 2.4
                self.shake = 0.18
                return
        boss = self.level.boss
        # The cooldown advances during active campaign play, not while paused or
        # in menus. A crystal can only materialize during an active boss fight,
        # so reaching 30 minutes mid-campaign never drops one into a normal level.
        if not self.is_arena_mode:
            self.boss_crystal_timer += dt
        if boss is not None and boss.active and not boss.defeated and not self.is_arena_mode:
            self.boss_fight_elapsed += dt
            if (self.healing_crystal is None and self.boss_crystal_timer >= 1800.0
                    and self.boss_fight_elapsed >= self.boss_crystal_delay):
                self.spawn_healing_crystal()
                if self.healing_crystal is not None:
                    self.boss_crystal_timer = 0.0
                    self.boss_fight_elapsed = 0.0
                    self.boss_crystal_delay = random.uniform(25.0, 50.0)
            elif self.healing_crystal is not None:
                self.healing_crystal.update(dt)
        elif self.healing_crystal is not None:
            # A spawned crystal persists only for the boss arena in which it
            # appeared; it cannot be carried into another sector.
            self.healing_crystal = None
        self.level_banner = max(0.0, self.level_banner - dt)

        # Player energy bolts can destroy drones, hunters and the Core.
        for shot in self.projectiles:
            shot.update(dt)
            if not shot.alive:
                continue
            # A player pulse can intercept a live turret bolt. Both shots
            # disappear and the clash gives immediate visual feedback.
            intercepted = False
            for enemy_shot in self.level.enemy_shots:
                if enemy_shot.alive and shot.rect.colliderect(enemy_shot.rect):
                    enemy_shot.alive = False
                    shot.alive = False
                    self.make_burst(enemy_shot.x, enemy_shot.y, (255, 190, 125), 9)
                    intercepted = True
                    break
            if intercepted:
                continue
            if any(shot.rect.colliderect(solid) for solid in self.level.solids):
                shot.alive = False
                continue
            hit_enemy = False
            enemy_groups = [
                ("drone", self.level.drones), ("seeker", self.level.seekers),
                ("spider", self.level.spiders), ("turret", self.level.turrets)
            ]
            for enemy_kind, group in enemy_groups:
                for enemy in group:
                    if enemy.alive and shot.rect.colliderect(enemy.rect):
                        if id(enemy) == shot.last_hit_target:
                            continue
                        enemy.hp = max(0, enemy.hp - shot.damage)
                        if shot.pierce > 0:
                            shot.pierce -= 1
                            shot.last_hit_target = id(enemy)
                        else:
                            shot.alive = False
                        enemy_color = (THEMES[self.level_index]["accent"] if enemy_kind in ("seeker", "spider")
                                       else THEMES[self.level_index]["accent2"])
                        if enemy.hp <= 0:
                            enemy.alive = False
                            self.score += 350 if enemy_kind in ("seeker", "spider") else 250
                            self.register_enemy_kill(enemy_kind)
                            self.play_sfx("kill")
                            self.make_burst(enemy.x, enemy.y, enemy_color, 20 if enemy_kind in ("seeker", "spider") else 18)
                        else:
                            self.make_burst(enemy.x, enemy.y, enemy_color, 6)
                        hit_enemy = True
                        break
                if hit_enemy:
                    break
            if hit_enemy:
                continue
            boss = self.level.boss
            if boss is not None and boss.active and not boss.defeated and shot.rect.colliderect(boss.rect):
                shot.alive = False
                boss_damage = 2 if self.player.character_id == "flyer" else 1
                if (self.player.character_id == "flyer" and
                        "starfall" in self.save_data.get("character_mods", {}).get("flyer", [])):
                    boss_damage = 4
                defeated_now = boss.take_hit(boss_damage)
                self.make_burst(boss.x, boss.y, (255, 86, 130), 12 if not defeated_now else 45)
                if defeated_now:
                    self.handle_boss_defeated(boss)
        self.projectiles = [shot for shot in self.projectiles
                            if shot.alive and -40 < shot.x < self.level.width + 40]

        # The x2 cache appears once in sectors 03, 06 and 09. It doubles all
        # coin rewards for twenty seconds and is recorded in the save file.
        if self.level.coin_doubler is not None and not self.level.coin_doubler.collected:
            self.level.coin_doubler.update(dt)
            if self.player.rect.colliderect(self.level.coin_doubler.rect):
                self.level.coin_doubler.collected = True
                self.coin_multiplier_timer = 20.0
                collected = self.save_data.setdefault("collected_doublers", [])
                if str(self.level_index) not in collected:
                    collected.append(str(self.level_index))
                self.notice = "COIN CACHE // DOUBLE COINS FOR 20 SECONDS"
                self.notice_timer = 3.0
                self.play_sfx("coin")
                self.save_progress()

        # Recover the sector's unique EXP cassette. This is a separate,
        # permanent collection from coins and survives level revisits.
        player_rect = self.player.rect
        for cassette in self.level.cassettes:
            if not cassette["collected"] and player_rect.colliderect(cassette["rect"]):
                cassette["collected"] = True
                cassette_id = str(cassette["id"])
                collected = self.save_data.setdefault("collected_cassettes", [])
                if cassette_id not in collected:
                    collected.append(cassette_id)
                    collected.sort(key=lambda value: int(value))
                    self.save_progress()
                    self.notice = f"EXP CASSETTE {int(cassette_id) + 1:02d}/10 // RECOVERED"
                    self.notice_timer = 3.0
                    self.make_burst(cassette["x"], cassette["y"],
                                    THEMES[self.level_index]["accent"], 22)
                    self.play_sfx("checkpoint")

        # Coins.
        coin_pickup_rect = player_rect.inflate(84, 84) if self.save_data["skills"].get("coin_echo") else player_rect
        for coin_index, coin in enumerate(self.level.coins):
            if not coin.collected and coin_pickup_rect.colliderect(
                    pygame.Rect(int(coin.x - 10), int(coin.y - 10), 20, 20)):
                coin.collected = True
                self.score += 100
                coin_key = f"{self.level_index}:{coin_index}"
                if coin_key not in self.collected_coin_keys:
                    self.collected_coin_keys.add(coin_key)
                    coin_value = 2 if self.coin_multiplier_timer > 0 else 1
                    self.total_coins += coin_value
                    self.level_coins += coin_value
                    self.save_data["stats"]["coins_collected"] += coin_value
                    self.save_progress()
                    self.check_achievements()
                self.make_burst(coin.x, coin.y, YELLOW, 11)
                self.play_sfx("coin")

        if self.healing_crystal is not None and self.player.rect.colliderect(self.healing_crystal.rect):
            if self.player.hp < self.player.max_hp:
                self.player.hp = min(self.player.max_hp, self.player.hp + 1)
                self.notice = "HEALING CRYSTAL // +1 HP"
            else:
                self.notice = "HEALING CRYSTAL // HEALTH FULL"
            self.notice_timer = 2.2
            self.make_burst(self.healing_crystal.x, self.healing_crystal.y, CYAN, 22)
            self.healing_crystal = None

        # Checkpoints.
        for cp in self.level.checkpoints:
            if self.level_index == 1:
                continue  # First authored checkpoint is the archive terminal.
            if not cp.active and player_rect.colliderect(cp.rect):
                cp.active = True
                self.level.checkpoint_spawn = (cp.x - 15, cp.y - self.player.h)
                if self.player.hp < self.player.max_hp:
                    self.player.hp = min(self.player.max_hp, self.player.hp + 1)
                    self.notice = "CHECKPOINT // +1 LIFE"
                else:
                    self.notice = "CHECKPOINT // LIVES FULL"
                self.notice_timer = 2.2
                self.make_burst(cp.x, cp.y - 45, THEMES[self.level_index]["accent"], 16)
                self.play_sfx("checkpoint")

        # Hidden alcoves reward exploration and progress secret-room quests.
        for secret_i, secret in enumerate(self.level.secret_rooms):
            if not secret["found"] and player_rect.colliderect(secret["rect"]):
                secret["found"] = True
                secret_key = f"{self.level_index}:{secret_i}"
                if secret_key not in self.save_data["found_secrets"]:
                    self.save_data["found_secrets"].append(secret_key)
                    self.level_secrets += 1
                    secret_reward = 5 * (2 if self.coin_multiplier_timer > 0 else 1)
                    self.total_coins += secret_reward
                    self.save_data["stats"]["coins_collected"] += secret_reward
                    self.save_progress()
                    self.check_achievements()
                    self.notice = f"SECRET ROOM // {secret['name']} // +{secret_reward} COINS"
                    self.notice_timer = 2.6
                    self.make_burst(secret["rect"].centerx, secret["rect"].centery,
                                    THEMES[self.level_index]["accent"], 24)

        # Drones, seekers, spiders and turrets can be defeated with a dash or stomp.
        enemies = [(enemy, "drone") for enemy in self.level.drones]
        enemies.extend((enemy, "seeker") for enemy in self.level.seekers)
        enemies.extend((enemy, "spider") for enemy in self.level.spiders)
        enemies.extend((enemy, "turret") for enemy in self.level.turrets)
        for enemy, enemy_kind in enemies:
            is_seeker = enemy_kind in ("seeker", "spider")
            if (not enemy.alive or not self.player.rect.colliderect(enemy.rect)
                    or self.player.stomp_grace > 0):
                continue
            enemy_color = THEMES[self.level_index]["accent"] if is_seeker else THEMES[self.level_index]["accent2"]
            if self.player.dash_time > 0:
                enemy.hp = max(0, enemy.hp - 3)
                if enemy.hp <= 0:
                    enemy.alive = False
                    self.score += 350 if is_seeker else 250
                    self.register_enemy_kill(enemy_kind)
                    self.play_sfx("kill")
                    self.make_burst(enemy.x, enemy.y, enemy_color, 20 if is_seeker else 18)
                else:
                    self.player.vx = -self.player.facing * 300
                    self.player.vy = -180
                    self.make_burst(enemy.x, enemy.y, enemy_color, 8)
            elif self.player.vy > 80 and self.player.y + self.player.h - 10 < enemy.y + 7:
                stomp_damage = 1
                if "shock_stomp" in self.save_data.get("character_mods", {}).get(self.player.character_id, []):
                    stomp_damage += 1
                enemy.hp = max(0, enemy.hp - stomp_damage)
                self.player.vy = -410 if is_seeker else -390
                self.player.jump_count = 0
                self.player.stomp_grace = 0.22
                if enemy.hp <= 0:
                    enemy.alive = False
                    self.score += 300 if is_seeker else 200
                    self.register_enemy_kill(enemy_kind)
                    self.play_sfx("kill")
                    self.make_burst(enemy.x, enemy.y, enemy_color, 18 if is_seeker else 16)
                else:
                    self.make_burst(enemy.x, enemy.y, enemy_color, 7)
            else:
                self.damage_player()
                break

        if self.mode != "playing":
            return

        # The Core can be damaged by a dash or a clean stomp. Its attacks are
        # telegraphed, so the player can jump over charges and dodge projectiles.
        boss = self.level.boss
        if boss is not None and boss.active and not boss.defeated:
            if self.player.rect.colliderect(boss.rect):
                if self.player.dash_time > 0:
                    # A dash is a deliberate close-range boss attack: bounce the
                    # runner clear of the hitbox and grant a short damage window
                    # so the same contact cannot immediately cost a life.
                    player_center = self.player.rect.centerx
                    away_dir = -1 if player_center <= boss.rect.centerx else 1
                    defeated_now = False
                    if boss.invuln <= 0:
                        dash_damage = 4 if "phase_burn" in self.save_data.get("character_mods", {}).get("runner", []) else 2
                        defeated_now = boss.take_hit(dash_damage)
                        self.make_burst(boss.x, boss.y, (255, 86, 130), 17)
                    else:
                        self.make_burst(self.player.rect.centerx, self.player.rect.centery,
                                        (80, 245, 230), 8)
                    self.player.dash_time = 0.0
                    self.player.vx = away_dir * 650.0
                    self.player.vy = -245.0
                    self.player.x += away_dir * 9.0
                    self.player.on_ground = False
                    self.player.coyote = 0.0
                    self.player.invuln = max(self.player.invuln, 0.95)
                    self.player.stomp_grace = max(self.player.stomp_grace, 0.20)
                    if defeated_now:
                        self.handle_boss_defeated(boss)
                elif boss.invuln <= 0 and self.player.vy > 75 and self.player.rect.bottom < boss.rect.top + 42:
                    defeated_now = boss.take_hit(1)
                    self.player.vy = -475
                    self.player.jump_count = 0
                    self.player.invuln = max(self.player.invuln, 0.55)
                    self.make_burst(boss.x, boss.y, (255, 86, 130), 14)
                    if defeated_now:
                        self.handle_boss_defeated(boss)
                elif boss.invuln <= 0:
                    self.damage_player()
            for enemy_shot in boss.shots:
                if enemy_shot.alive and any(enemy_shot.rect.colliderect(solid)
                                            for solid in self.level.solids):
                    enemy_shot.alive = False
                elif enemy_shot.alive and enemy_shot.rect.colliderect(self.player.rect):
                    enemy_shot.alive = False
                    self.damage_player()
                    self.make_burst(enemy_shot.x, enemy_shot.y, enemy_shot.color, 8)

        if self.mode != "playing":
            return

        # Sentry bolts are separate from the Core's boss projectiles.
        for enemy_shot in self.level.enemy_shots:
            if not enemy_shot.alive:
                continue
            if any(enemy_shot.rect.colliderect(solid) for solid in self.level.solids):
                enemy_shot.alive = False
            elif enemy_shot.rect.colliderect(self.player.rect):
                enemy_shot.alive = False
                self.damage_player()

        if self.mode != "playing":
            return

        # Exit has priority over lethal hazards: touching an open portal
        # completes the sector immediately, instead of allowing a same-frame
        # spike/laser/projectile hit to send the player to the safehouse.
        if self.mode == "playing" and self.player.rect.colliderect(self.level.exit_rect):
            if self.level_index == 1:
                if self.navigation_unlocked and self.continuation_gate_elapsed < 0:
                    self.continuation_gate_elapsed = 0.0
                    self.map_open = False
                    self.notice = "AIRLOCK // EMERGENCY POWER // OPENING"
                    self.notice_timer = 4.0
            elif self.is_awakening_sector() and not self.awakening_scene.powered:
                pass
            elif self.level.boss is not None and not self.level.boss.defeated:
                self.notice = f"DEFEAT {self.level.boss.name} // EXIT SEALED"
                self.notice_timer = max(self.notice_timer, 0.9)
            else:
                self.complete_current_level()
                return

        # Active laser gates are lethal. Their amber warning and dark safe
        # state make each crossing readable instead of relying on guesswork.
        if self.player.invuln <= 0:
            for laser in self.level.lasers:
                if laser.active and laser.rect.colliderect(self.player.rect):
                    self.damage_player()
                    self.make_burst(laser.x, laser.rect.centery,
                                    THEMES[self.level_index]["accent2"], 10)
                    break

        # Rotating blades are lethal only while the player is vulnerable.
        if self.player.invuln <= 0:
            for saw in self.level.saws:
                if saw.collides(self.player.rect):
                    self.damage_player()
                    self.make_burst(saw.center_x, saw.center_y,
                                    THEMES[self.level_index]["accent2"], 12)
                    break

        # Spikes and falling out of the world.
        if self.player.invuln <= 0:
            if any(spike_hits_player(self.player.rect, s) for s in self.level.spikes):
                self.damage_player()
            elif self.player.y > self.level.fall_limit:
                self.damage_player()

        # Smooth camera.
        target = self.player.x - WIDTH * 0.39
        target = max(0.0, min(target, self.level.width - WIDTH))
        self.camera_x += (target - self.camera_x) * min(1.0, dt * 6.5)

        # Sector 01 uses a vertical dead-zone camera; all other sectors keep their original framing.
        if self.level_index in (0, 10):
            screen_y = self.player.y - self.camera_y
            target_y = self.camera_y
            if screen_y < 190:
                target_y = self.player.y - 190
            elif screen_y > 450:
                target_y = self.player.y - 450
            target_y = max(self.level.camera_top, min(target_y, self.level.camera_bottom))
            self.camera_y += (target_y - self.camera_y) * min(1.0, dt * 5.5)
        else:
            self.camera_y = 0.0

        self.particles = [p for p in self.particles if p.update(dt)]
        self.update_arena_progression(dt)

    def make_surface_grain(self) -> pygame.Surface:
        """Create a subtle fixed texture overlay for the dark neon materials."""
        texture = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        rng = random.Random(1672026)
        for _ in range(520):
            x = rng.randrange(WIDTH)
            y = rng.randrange(HEIGHT)
            alpha = rng.randrange(5, 15)
            color = rng.choice(((115, 152, 184), (60, 105, 133), (185, 204, 218)))
            texture.fill((*color, alpha), (x, y, rng.choice((1, 2)), 1))
        for y in range(0, HEIGHT, 5):
            pygame.draw.line(texture, (100, 150, 180, 5), (0, y), (WIDTH, y), 1)
        return texture

    def make_skyline(self, level_index: int) -> pygame.Surface:
        """Bake a layered industrial horizon for each sector; deterministic and cheap to draw."""
        tile_width = 210
        parallax_speed = 0.10
        max_camera = max(0, LEVELS[level_index]["width"] - WIDTH)
        layer_width = WIDTH + int(max_camera * parallax_speed) + tile_width * 2
        layer = pygame.Surface((layer_width, HEIGHT), pygame.SRCALPHA)
        rng = random.Random(167 + level_index * 7919)
        accent = THEMES[level_index]["accent"]
        accent2 = THEMES[level_index]["accent2"]
        base = 470

        # A distant orbital body gives every sector a strong focal point.
        for planet_x in range(420, layer_width + 900, 1550):
            planet_y = 126 + (level_index % 3) * 18
            planet_r = 54 + (level_index % 2) * 12
            halo = pygame.Surface((planet_r * 5, planet_r * 5), pygame.SRCALPHA)
            pygame.draw.circle(halo, (*accent2, 13),
                               (planet_r * 2, planet_r * 2), int(planet_r * 1.85))
            pygame.draw.circle(halo, (*accent2, 20),
                               (planet_r * 2, planet_r * 2), int(planet_r * 1.42), 3)
            layer.blit(halo, (planet_x - planet_r * 2, planet_y - planet_r * 2))
            pygame.draw.circle(layer, (15, 24, 43, 225), (planet_x, planet_y), planet_r)
            pygame.draw.arc(layer, (*accent2, 95),
                            (planet_x - planet_r, planet_y - planet_r,
                             planet_r * 2, planet_r * 2), 0.35, 2.75, 2)
            for crater in range(7):
                cx = planet_x + int(math.sin(crater * 8.1 + level_index) * planet_r * 0.62)
                cy = planet_y + int(math.cos(crater * 5.7 + level_index) * planet_r * 0.55)
                pygame.draw.circle(layer, (38, 49, 69, 125), (cx, cy), 3 + crater % 4, 1)

        # Thin distant towers and broken megastructures establish extra depth.
        for x in range(-80, layer_width + 180, 92):
            tower_rng = random.Random(1670 + level_index * 701 + x * 13)
            top = tower_rng.randint(155, 330)
            tower_w = tower_rng.randint(18, 52)
            pygame.draw.rect(layer, (7, 13, 27, 155), (x, top, tower_w, 390))
            mast_x = x + tower_w // 2
            pygame.draw.line(layer, (24, 39, 59, 150),
                             (mast_x, top), (mast_x, top - tower_rng.randint(12, 48)), 2)
            if tower_rng.random() < 0.42:
                pygame.draw.line(layer, (*accent, 80), (mast_x, top + 22),
                                 (mast_x, top + 75), 2)
            if tower_rng.random() < 0.30:
                pygame.draw.rect(layer, (25, 38, 57, 170),
                                 (x - 8, top + 34, tower_w + 16, 5))

        # Distant, low-contrast mountain of industrial silhouettes.
        for x in range(-30, layer_width + 100, 145):
            h = rng.randint(55, 145)
            w = rng.randint(85, 155)
            rect = pygame.Rect(x, base - h, w, h + 90)
            pygame.draw.rect(layer, (9, 15, 30, 185), rect)
            pygame.draw.line(layer, (25, 39, 58, 170), rect.topleft,
                             (rect.right, rect.top), 2)
            # Rooftop vents and antenna masts.
            if rng.random() < 0.72:
                ax = x + rng.randint(12, max(14, w - 12))
                ah = rng.randint(18, 52)
                pygame.draw.line(layer, (31, 53, 72, 190),
                                 (ax, rect.top), (ax, rect.top - ah), 2)
                pygame.draw.circle(layer, (*accent2, 95),
                                   (ax, rect.top - ah), 2)
            if rng.random() < 0.55:
                vx = x + rng.randint(8, max(10, w - 18))
                pygame.draw.rect(layer, (18, 29, 45, 210),
                                 (vx, rect.top - 9, 19, 9))
                pygame.draw.line(layer, (43, 61, 78, 170),
                                 (vx + 3, rect.top - 9), (vx + 16, rect.top - 9), 1)

        # Mid-distance gantries, elevated rails and broken transit bridges.
        for span_index, bridge_x in enumerate(range(-120, layer_width + 420, 510)):
            bridge_y = 292 + ((span_index * 37 + level_index * 19) % 78)
            bridge_w = 250 + ((span_index * 53) % 145)
            bridge_col = (22, 37, 56, 175)
            pygame.draw.line(layer, bridge_col, (bridge_x, bridge_y),
                             (bridge_x + bridge_w, bridge_y - 9), 5)
            pygame.draw.line(layer, (42, 61, 81, 135),
                             (bridge_x, bridge_y - 5),
                             (bridge_x + bridge_w, bridge_y - 14), 1)
            for support_x in (bridge_x + 24, bridge_x + bridge_w - 22):
                pygame.draw.line(layer, (19, 32, 50, 180),
                                 (support_x, bridge_y), (support_x - 10, 470), 3)
            if span_index % 2 == 0:
                sign_x = bridge_x + bridge_w // 2
                pygame.draw.rect(layer, (8, 18, 32, 190),
                                 (sign_x - 30, bridge_y - 42, 60, 25), 2)
                pygame.draw.line(layer, (*accent2, 85),
                                 (sign_x - 20, bridge_y - 30),
                                 (sign_x + 20, bridge_y - 30), 2)

        # Sector landmarks: oversized silhouettes with readable neon details.
        # These are baked into the parallax layer, so they add depth without
        # creating per-frame geometry or surfaces.
        landmark_step = 820
        for landmark_index, landmark_x in enumerate(range(250, layer_width + landmark_step, landmark_step)):
            style = (level_index + landmark_index) % 4
            landmark_w = 190 + (style * 17)
            landmark_top = 82 + ((landmark_index * 29 + level_index * 17) % 68)
            landmark_bottom = 476
            landmark = pygame.Rect(landmark_x, landmark_top, landmark_w, landmark_bottom - landmark_top)
            dark = (5, 10, 23, 248)
            edge = (30, 48, 70, 235)
            pygame.draw.rect(layer, dark, landmark)
            pygame.draw.line(layer, edge, landmark.topleft, (landmark.right, landmark.top), 4)
            pygame.draw.line(layer, edge, landmark.bottomleft, landmark.bottomright, 3)

            # Each sector gets a different industrial landmark silhouette.
            if style == 0:
                # Needle-like communications tower with stepped shoulders.
                pygame.draw.polygon(layer, dark, [
                    (landmark_x + 48, landmark_top + 90),
                    (landmark_x + 82, landmark_top + 22),
                    (landmark_x + 108, landmark_top - 38),
                    (landmark_x + 137, landmark_top + 22),
                    (landmark_x + 174, landmark_top + 90),
                ])
                pygame.draw.line(layer, (*accent, 205),
                                 (landmark_x + 108, landmark_top - 34),
                                 (landmark_x + 108, landmark_bottom - 10), 3)
                pygame.draw.line(layer, (*accent2, 145),
                                 (landmark_x + 65, landmark_top + 87),
                                 (landmark_x + 151, landmark_top + 87), 3)
            elif style == 1:
                # Heavy cooling plant with a wide crown and narrow waist.
                pygame.draw.polygon(layer, (7, 14, 28, 250), [
                    (landmark_x + 24, landmark_top + 10),
                    (landmark_x + landmark_w - 24, landmark_top + 10),
                    (landmark_x + landmark_w - 58, landmark_bottom - 8),
                    (landmark_x + 58, landmark_bottom - 8),
                ])
                for band_y in range(landmark_top + 45, landmark_bottom - 15, 54):
                    pygame.draw.line(layer, (*accent2, 105),
                                     (landmark_x + 38, band_y),
                                     (landmark_x + landmark_w - 38, band_y), 2)
            elif style == 2:
                # Giant industrial ring / portal frame.
                ring = pygame.Rect(landmark_x + 24, landmark_top + 30,
                                   landmark_w - 48, 185)
                pygame.draw.arc(layer, (*accent2, 175), ring, 0.0, math.tau, 5)
                pygame.draw.arc(layer, (*accent, 110),
                                ring.inflate(-18, -18), 0.0, math.tau, 2)
                pygame.draw.line(layer, edge, (landmark_x + 24, ring.centery),
                                 (landmark_x + 24, landmark_bottom), 8)
                pygame.draw.line(layer, edge, (landmark.right - 24, ring.centery),
                                 (landmark.right - 24, landmark_bottom), 8)
            else:
                # Twin towers connected by a suspended transit bridge.
                for tower_x in (landmark_x + 24, landmark_x + landmark_w - 67):
                    pygame.draw.rect(layer, (7, 14, 28, 250),
                                     (tower_x, landmark_top + 18, 43, landmark_bottom - landmark_top - 18))
                    pygame.draw.line(layer, (*accent, 170),
                                     (tower_x + 21, landmark_top + 20),
                                     (tower_x + 21, landmark_bottom - 12), 2)
                bridge_y = landmark_top + 145
                pygame.draw.rect(layer, (17, 31, 49, 245),
                                 (landmark_x + 61, bridge_y, landmark_w - 122, 18))
                pygame.draw.line(layer, (*accent2, 185),
                                 (landmark_x + 61, bridge_y),
                                 (landmark.right - 61, bridge_y), 3)

            # Stronger window grids and vertical light bars make the scale legible.
            for wx in range(landmark_x + 17, landmark.right - 10, 22):
                for wy in range(landmark_top + 28, landmark_bottom - 20, 31):
                    if ((wx // 22) * 3 + (wy // 31) + level_index + landmark_index) % 5 == 0:
                        pygame.draw.rect(layer, (*accent, 125),
                                         (wx, wy, 5, 11), border_radius=1)
            for strip_x in (landmark_x + 12, landmark.right - 14):
                pygame.draw.line(layer, (*accent2, 155),
                                 (strip_x, landmark_top + 18),
                                 (strip_x, landmark_bottom - 12), 2)

            # A large, unmistakable sector signal panel.
            panel_y = landmark_top + 235
            panel = pygame.Rect(landmark_x + 30, panel_y, landmark_w - 60, 34)
            pygame.draw.rect(layer, (4, 12, 25, 245), panel)
            pygame.draw.rect(layer, (*accent, 190), panel, 2)
            pygame.draw.line(layer, (*accent2, 220),
                             (panel.left + 9, panel.centery),
                             (panel.right - 9, panel.centery), 3)
            for dot_x in range(panel.left + 12, panel.right - 8, 18):
                pygame.draw.circle(layer, (*accent2, 190),
                                   (dot_x, panel.centery), 2)

        # Larger foreground factories with structural ribs, windows and pipework.
        tile_count = math.ceil(layer_width / tile_width) + 2
        for tile_index in range(-1, tile_count):
            bx = tile_index * tile_width
            h = 100 + ((tile_index * 47 + level_index * 23) % 145)
            bw = 105 + ((tile_index * 31) % 78)
            building = pygame.Rect(bx, base - h, bw, h + 80)
            pygame.draw.rect(layer, (12, 19, 35, 238), building)
            pygame.draw.line(layer, (34, 54, 75, 220), building.topleft,
                             (building.right, building.top), 2)
            pygame.draw.line(layer, (20, 34, 52, 220),
                             (building.left + 8, building.top + 12),
                             (building.left + 8, base), 2)
            for rib_x in range(building.left + 24, building.right - 8, 31):
                pygame.draw.line(layer, (22, 37, 55, 210),
                                 (rib_x, building.top + 8), (rib_x, base), 1)

            window_rng = random.Random(167 + level_index * 100003 + tile_index * 9176)
            for wy in range(building.top + 18, base - 8, 25):
                for wx in range(bx + 15, bx + bw - 10, 23):
                    if window_rng.random() < 0.24:
                        ww = window_rng.choice((3, 4, 6))
                        wh = window_rng.choice((5, 7, 9))
                        color = (*accent, window_rng.randint(35, 85))
                        pygame.draw.rect(layer, color, (wx, wy, ww, wh), border_radius=1)

            # External pipes and a few broken catwalks make each skyline less generic.
            pipe_x = bx + bw - 13
            pygame.draw.line(layer, (43, 57, 73, 210),
                             (pipe_x, building.top + 5), (pipe_x, base + 24), 3)
            pygame.draw.line(layer, (24, 39, 55, 220),
                             (pipe_x + 5, building.top + 34), (pipe_x + 5, base + 24), 2)
            if tile_index % 2 == 0:
                cat_y = building.top + 48
                pygame.draw.line(layer, (42, 56, 72, 190),
                                 (bx - 20, cat_y), (bx + bw + 18, cat_y), 2)
                for support_x in (bx + 4, bx + bw - 4):
                    pygame.draw.line(layer, (34, 48, 65, 180),
                                     (support_x, cat_y), (support_x, cat_y + 17), 2)

            # Occasional smokestack with a dark plume.
            if tile_index % 3 == 1:
                sx = bx + bw // 2
                sh = 35 + (level_index * 7 % 24)
                pygame.draw.rect(layer, (20, 29, 43, 245),
                                 (sx, building.top - sh, 13, sh))
                pygame.draw.rect(layer, (48, 61, 76, 220),
                                 (sx - 2, building.top - sh, 17, 5))
                # Fuller, softer exhaust plume rising above the stack.
                for puff in range(6):
                    py = building.top - sh - 9 - puff * 11
                    px = sx + 7 + puff * 5
                    radius = 9 + puff * 3
                    pygame.draw.circle(layer, (42, 54, 72, max(7, 28 - puff * 3)),
                                       (px, py), radius)
                    pygame.draw.circle(layer, (58, 70, 88, max(4, 13 - puff)),
                                       (px - 4, py - 2), max(3, radius - 4))

        # Barely soften the far skyline so the foreground keeps its sharpness.
        # This is baked once per sector, never performed during gameplay frames.
        soft_size = (max(1, int(layer_width * 0.985)), max(1, int(HEIGHT * 0.985)))
        softened = pygame.transform.smoothscale(layer, soft_size)
        layer = pygame.transform.smoothscale(softened, (layer_width, HEIGHT))

        # A few long cables crossing the upper skyline.
        cable_color = (37, 57, 78, 135)
        for cable_y, sag in ((150, 24), (218, 17), (285, 29)):
            points = []
            for px in range(0, layer_width + 24, 24):
                py = cable_y + int(math.sin(px / 180.0 + level_index) * sag)
                points.append((px, py))
            if len(points) > 1:
                pygame.draw.lines(layer, cable_color, False, points, 1)
        return layer

    def reset_ambient_events(self) -> None:
        self.ambient_event = None
        self.ambient_event_remaining = 0.0
        self.ambient_event_timer = random.uniform(7.0, 11.0)
        self.ambient_event_x = 0.0
        self.ambient_event_y = 300

    def update_ambient_events(self, dt: float) -> None:
        # These are visual anomalies, not hazards. They only appear in the
        # later sectors and never trigger while the game is paused.
        if self.level_index < 5:
            return
        if self.ambient_event is not None:
            self.ambient_event_remaining -= dt
            if self.ambient_event_remaining <= 0:
                self.ambient_event = None
                self.ambient_event_timer = random.uniform(10.0, 18.0)
            return
        self.ambient_event_timer -= dt
        if self.ambient_event_timer > 0 or self.level_elapsed < 3.0:
            return
        self.ambient_event = random.choices(
            ("watcher", "glitch", "surge"), weights=(4, 4, 2), k=1
        )[0]
        self.ambient_event_remaining = {
            "watcher": random.uniform(0.95, 1.35),
            "glitch": random.uniform(0.22, 0.38),
            "surge": random.uniform(0.30, 0.55),
        }[self.ambient_event]
        self.ambient_event_x = self.player.x + random.randint(350, 520)
        self.ambient_event_y = random.choice((235, 275, 315, 345))

    def draw_performance_background(self, theme) -> None:
        """Lightweight backdrop: one fill, one ground band and a few silhouettes."""
        self.screen.fill(theme["sky"])
        ground = (max(2, theme["sky"][0] - 2),
                  max(4, theme["sky"][1] - 3),
                  max(10, theme["sky"][2] - 5))
        edge = (max(2, theme["sky"][0] + 2),
                max(5, theme["sky"][1] + 5),
                max(13, theme["sky"][2] + 10))
        pygame.draw.rect(self.screen, ground, (0, 370, WIDTH, HEIGHT - 370))
        pygame.draw.line(self.screen, edge, (0, 369), (WIDTH, 369), 2)
        for index in range(5):
            world_x = index * 295 + 95
            sx = int(world_x - self.camera_x * 0.16) % (WIDTH + 260) - 130
            height = 105 + ((index * 47 + self.level_index * 23) % 125)
            width = 92 + ((index * 29 + self.level_index * 11) % 75)
            pygame.draw.rect(self.screen, ground, (sx, 370 - height, width, height))
            pygame.draw.line(self.screen, edge,
                             (sx + 4, 370 - height), (sx + width - 4, 370 - height), 1)

    def draw_detailed_early_level_environment(self, theme) -> None:
        """New premium backdrops for sectors 01-05, using cheap Pygame primitives."""
        idx = self.level_index
        cam = self.camera_x
        pulse = 0.5 + 0.5 * math.sin(self.time * 1.1)

        if idx == 0:
            # THE LAST SIGNAL: exposed relay district, broken sky-bridges and antenna towers.
            self.screen.fill((3, 8, 19))
            for band, color in enumerate(((5, 12, 27), (7, 17, 34), (9, 22, 40), (10, 25, 42))):
                pygame.draw.rect(self.screen, color, (0, band * 112, WIDTH, 113))
            for i in range(7):
                sx = int(i * 205 - cam * 0.13) % (WIDTH + 230) - 115
                h, w = 105 + (i * 43) % 115, 82 + (i * 19) % 54
                pygame.draw.rect(self.screen, (7, 18, 32), (sx, 390 - h, w, h))
                pygame.draw.line(self.screen, (23, 48, 65),
                                 (sx + 5, 390 - h), (sx + w - 5, 390 - h), 2)
                for wx in (sx + 15, sx + w - 22):
                    pygame.draw.line(self.screen, (30, 67, 81),
                                     (wx, 390 - h + 20), (wx, 365), 2)
            first = int((cam * 0.34) // 760) - 1
            last = int((cam * 0.34 + WIDTH) // 760) + 2
            for segment in range(first, last):
                sx = int(segment * 760 + 350 - cam * 0.34)
                top = 78 + (segment % 2) * 24
                pygame.draw.line(self.screen, (28, 57, 78), (sx - 82, 430), (sx - 22, top), 5)
                pygame.draw.line(self.screen, (28, 57, 78), (sx + 82, 430), (sx + 22, top), 5)
                pygame.draw.line(self.screen, (46, 88, 108), (sx - 22, top), (sx + 22, top), 4)
                for brace_y in (185, 285, 380):
                    pygame.draw.line(self.screen, (35, 69, 89),
                                     (sx - 57, brace_y), (sx + 57, brace_y - 25), 2)
                pygame.draw.circle(self.screen, (24, 58, 79), (sx, 153), 42, 3)
                pygame.draw.circle(self.screen, (48, 116, 138), (sx, 153), 24, 2)
                pygame.draw.line(self.screen, (74, 173, 184), (sx - 13, 153), (sx + 13, 153), 2)
                pygame.draw.line(self.screen, (20, 43, 62),
                                 (sx - 300, 104), (sx + 300, 104), 3)

        elif idx == 1:
            # PURPLE STATIC: high-voltage substation with transformers and ceramic coil banks.
            self.screen.fill((8, 6, 25))
            for band, color in enumerate(((12, 8, 34), (17, 10, 43), (22, 12, 48), (25, 14, 48))):
                pygame.draw.rect(self.screen, color, (0, band * 112, WIDTH, 113))
            first = int((cam * 0.29) // 690) - 1
            last = int((cam * 0.29 + WIDTH) // 690) + 2
            for segment in range(first, last):
                sx = int(segment * 690 + 330 - cam * 0.29)
                for offset in (-205, 0, 205):
                    tx = sx + offset
                    pygame.draw.rect(self.screen, (12, 17, 39),
                                     (tx - 52, 286, 104, 148), border_radius=5)
                    pygame.draw.rect(self.screen, (52, 39, 83),
                                     (tx - 52, 286, 104, 148), 2, border_radius=5)
                    for rib in range(4):
                        ry = 305 + rib * 27
                        pygame.draw.line(self.screen, (53, 43, 88),
                                         (tx - 42, ry), (tx + 42, ry), 3)
                    pygame.draw.rect(self.screen, (27, 18, 57),
                                     (tx - 16, 255, 32, 31), border_radius=4)
                    pygame.draw.line(self.screen, (125, 73, 175), (tx, 230), (tx, 255), 3)
                    pygame.draw.circle(self.screen, (111, 74, 164), (tx, 226), 5, 2)
                for offset in (-250, 250):
                    gx = sx + offset
                    pygame.draw.line(self.screen, (34, 30, 66),
                                     (gx - 58, 425), (gx, 116), 4)
                    pygame.draw.line(self.screen, (34, 30, 66),
                                     (gx + 58, 425), (gx, 116), 4)
                    pygame.draw.line(self.screen, (57, 49, 94),
                                     (gx - 58, 205), (gx + 58, 205), 3)
                    for insulator in (-34, 0, 34):
                        pygame.draw.circle(self.screen, (88, 63, 130),
                                           (gx + insulator, 205), 6, 2)
                for cable_y in (82, 119, 156):
                    pygame.draw.line(self.screen, (32, 26, 63),
                                     (sx - 315, cable_y), (sx + 315, cable_y), 4)
                for node_x in (-260, -90, 90, 260):
                    pygame.draw.circle(self.screen, (116, 70, 170), (sx + node_x, 119), 3)
                pygame.draw.circle(self.screen, (57, 30, 89), (sx, 270), 72, 2)
                pygame.draw.circle(self.screen, (105, 57, 151),
                                   (sx, 270), int(30 + pulse * 3), 2)

        elif idx == 2:
            # RED AFTERGLOW: a rust-red sun above a damaged city skyline.
            self.screen.fill((20, 7, 20))
            for band, color in enumerate(((29, 9, 23), (48, 13, 28), (75, 22, 33), (105, 35, 39))):
                pygame.draw.rect(self.screen, color, (0, band * 112, WIDTH, 113))
            sun_x = int(WIDTH * 0.67 - cam * 0.10) % (WIDTH + 380) - 190
            pygame.draw.circle(self.screen, (118, 39, 45), (sun_x, 270), 112)
            pygame.draw.circle(self.screen, (164, 58, 55), (sun_x, 270), 96, 3)
            pygame.draw.arc(self.screen, (207, 91, 68),
                            (sun_x - 121, 149, 242, 242), 0.15, 2.95, 2)
            pygame.draw.line(self.screen, (128, 43, 46),
                             (sun_x - 92, 277), (sun_x + 92, 277), 2)
            for i in range(8):
                sx = int(i * 158 - cam * 0.22) % (WIDTH + 190) - 95
                bw, top = 76 + (i * 31) % 68, 205 + (i * 47) % 112
                pygame.draw.rect(self.screen, (17, 15, 28), (sx, top, bw, 420 - top))
                pygame.draw.line(self.screen, (88, 37, 43),
                                 (sx + 4, top), (sx + bw - 4, top), 2)
                mast_x = sx + bw // 2
                mast_h = 24 + (i * 13) % 43
                pygame.draw.line(self.screen, (37, 28, 39),
                                 (mast_x, top), (mast_x + (i % 3 - 1) * 8, top - mast_h), 2)
                if i % 2 == 0:
                    pygame.draw.circle(self.screen, (179, 68, 57), (mast_x, top - mast_h), 3)
                for win in range(2):
                    wx = sx + 13 + win * 31
                    if wx + 8 < sx + bw - 4:
                        pygame.draw.rect(self.screen, (112, 54, 47),
                                         (wx, top + 35 + (win % 2) * 22, 8, 13))
            for segment in range(4):
                bx = int(segment * 340 - cam * 0.31) % (WIDTH + 400) - 200
                by = 325 + (segment % 2) * 25
                pygame.draw.line(self.screen, (35, 23, 35), (bx, by), (bx + 125, by), 9)
                pygame.draw.line(self.screen, (69, 34, 39),
                                 (bx + 12, by + 11), (bx + 105, by + 11), 2)

        elif idx == 3:
            # THE HOLLOW ENGINE: colossal flywheels, piston galleries and coolant trunks.
            self.screen.fill((4, 14, 20))
            for band, color in enumerate(((5, 18, 25), (7, 23, 30), (9, 28, 34), (11, 32, 37))):
                pygame.draw.rect(self.screen, color, (0, band * 112, WIDTH, 113))
            first = int((cam * 0.27) // 780) - 1
            last = int((cam * 0.27 + WIDTH) // 780) + 2
            for segment in range(first, last):
                sx = int(segment * 780 + 370 - cam * 0.27)
                for wheel_x, wheel_y, radius in ((sx - 160, 270, 106), (sx + 175, 230, 78)):
                    pygame.draw.circle(self.screen, (10, 25, 31), (wheel_x, wheel_y), radius + 13)
                    pygame.draw.circle(self.screen, (39, 81, 77), (wheel_x, wheel_y), radius, 5)
                    pygame.draw.circle(self.screen, (23, 53, 53), (wheel_x, wheel_y), radius - 18, 2)
                    pygame.draw.circle(self.screen, (63, 117, 95), (wheel_x, wheel_y), 13, 3)
                    for spoke in range(6):
                        angle = spoke * math.tau / 6 + segment * 0.13
                        ex = wheel_x + int(math.cos(angle) * (radius - 14))
                        ey = wheel_y + int(math.sin(angle) * (radius - 14))
                        pygame.draw.line(self.screen, (37, 76, 73),
                                         (wheel_x, wheel_y), (ex, ey), 5)
                for piston_y in (105, 390):
                    pygame.draw.rect(self.screen, (8, 23, 29),
                                     (sx - 300, piston_y, 600, 24), border_radius=4)
                    pygame.draw.line(self.screen, (48, 91, 82),
                                     (sx - 300, piston_y), (sx + 300, piston_y), 3)
                    for joint_x in (-235, -75, 85, 245):
                        pygame.draw.circle(self.screen, (52, 112, 91),
                                           (sx + joint_x, piston_y + 12), 5, 2)
                for pipe_x in (-285, -20, 245):
                    pygame.draw.line(self.screen, (18, 47, 49),
                                     (sx + pipe_x, 70), (sx + pipe_x, 440), 10)
                    pygame.draw.line(self.screen, (54, 103, 85),
                                     (sx + pipe_x + 3, 70), (sx + pipe_x + 3, 440), 2)
                pygame.draw.line(self.screen, (39, 84, 72),
                                 (sx - 315, 450), (sx + 315, 450), 4)

        elif idx == 4:
            # BLACK SUN: an artificial eclipse inside a sealed reactor nave.
            self.screen.fill((7, 5, 18))
            for band, color in enumerate(((12, 6, 22), (20, 8, 27), (29, 10, 31), (37, 12, 34))):
                pygame.draw.rect(self.screen, color, (0, band * 112, WIDTH, 113))
            star_x = int(WIDTH * 0.52 - cam * 0.08) % (WIDTH + 460) - 230
            star_y = 222
            pygame.draw.circle(self.screen, (76, 22, 40), (star_x, star_y), 132, 7)
            pygame.draw.circle(self.screen, (117, 34, 52), (star_x, star_y), 112, 3)
            pygame.draw.circle(self.screen, (2, 3, 12), (star_x, star_y), 96)
            pygame.draw.arc(self.screen, (215, 65, 74),
                            (star_x - 143, star_y - 143, 286, 286), 0.28, 2.75, 3)
            pygame.draw.arc(self.screen, (150, 43, 63),
                            (star_x - 165, star_y - 165, 330, 330), 3.45, 5.8, 2)
            for i in range(5):
                px = int(i * 270 - cam * 0.24) % (WIDTH + 300) - 150
                top = 110 + (i % 3) * 34
                pygame.draw.polygon(self.screen, (12, 16, 31),
                                    [(px - 31, 440), (px - 22, top),
                                     (px + 22, top), (px + 31, 440)])
                pygame.draw.line(self.screen, (76, 32, 57),
                                 (px - 18, top + 8), (px - 25, 430), 3)
                pygame.draw.line(self.screen, (76, 32, 57),
                                 (px + 18, top + 8), (px + 25, 430), 3)
                pygame.draw.circle(self.screen, (171, 54, 75), (px, top + 12), 5, 2)
                pygame.draw.line(self.screen, (53, 25, 46),
                                 (px - 70, 440), (px + 70, 440), 3)
            for cable_y in (62, 82):
                pygame.draw.line(self.screen, (32, 20, 40),
                                 (0, cable_y), (WIDTH, cable_y), 5)
            for node in range(4):
                nx = int(node * 310 + 90 - cam * 0.18) % WIDTH
                pygame.draw.circle(self.screen, (127, 41, 66), (nx, 84), 4)

    def draw_level_environment(self, theme) -> None:
        accent = theme["accent"]
        muted = (33, 51, 72)

        # Sectors 01-05 render a complete, self-contained backdrop.
        # Their scene must never be drawn over the generic background.
        if self.level_index == 0:
            self.screen.fill((4, 10, 21))
            for band, color in enumerate(((5, 13, 27), (7, 18, 32), (8, 21, 36), (9, 24, 39))):
                pygame.draw.rect(self.screen, color, (0, band * 155, WIDTH, 156))
            # DEAD STATION — a deserted metro terminal with a long train,
            # vaulted ceiling, platform signs and cold fluorescent lighting.
            first = int((self.camera_x * 0.30) // 610) - 1
            last = int((self.camera_x * 0.30 + WIDTH) // 610) + 2
            for segment in range(first, last):
                sx = int(segment * 610 + 270 - self.camera_x * 0.30)
                pygame.draw.arc(self.screen, (18, 37, 58),
                                (sx - 285, 35, 570, 320), math.pi, math.tau, 13)
                pygame.draw.arc(self.screen, (42, 70, 91),
                                (sx - 260, 48, 520, 285), math.pi, math.tau, 2)
                for col in (-205, -70, 70, 205):
                    cx = sx + col
                    pygame.draw.rect(self.screen, (12, 27, 43),
                                     (cx - 16, 170, 32, 275))
                    pygame.draw.line(self.screen, (47, 77, 98),
                                     (cx - 10, 180), (cx - 10, 435), 2)
                    pygame.draw.rect(self.screen, (64, 119, 143),
                                     (cx - 20, 170, 40, 5))
                # Station name boards hang high above the platform.
                board = pygame.Rect(sx - 94, 112 + (segment % 2) * 18, 188, 34)
                pygame.draw.rect(self.screen, (8, 20, 34), board, border_radius=4)
                pygame.draw.rect(self.screen, (48, 104, 128), board, 2, border_radius=4)
                pygame.draw.line(self.screen, (65, 179, 194),
                                 (board.x + 14, board.centery),
                                 (board.right - 14, board.centery), 2)
                # A stationary train silhouette in the far background.
                train_y = 350 + (segment % 2) * 13
                pygame.draw.rect(self.screen, (9, 22, 37),
                                 (sx - 245, train_y, 490, 94), border_radius=12)
                pygame.draw.rect(self.screen, (36, 67, 86),
                                 (sx - 245, train_y, 490, 94), 2, border_radius=12)
                for window in range(5):
                    wx = sx - 207 + window * 91
                    pygame.draw.rect(self.screen, (24, 62, 79),
                                     (wx, train_y + 15, 64, 35), border_radius=4)
                    pygame.draw.line(self.screen, (75, 139, 153),
                                     (wx + 8, train_y + 19), (wx + 54, train_y + 19), 1)
                pygame.draw.line(self.screen, (57, 94, 111),
                                 (sx - 225, train_y + 76), (sx + 225, train_y + 76), 3)
                for lamp in (-150, 0, 150):
                    lx = sx + lamp
                    pygame.draw.line(self.screen, (30, 58, 76),
                                     (lx - 34, 65), (lx + 34, 65), 5)
                    pygame.draw.line(self.screen, (91, 160, 174),
                                     (lx - 22, 68), (lx + 22, 68), 2)
            # Thin rails and a distant signal haze.
            for i in range(8):
                x = int(i * 190 - self.camera_x * 0.55) % (WIDTH + 190) - 95
                pygame.draw.line(self.screen, (24, 51, 70),
                                 (x, 438), (x + 115, 438), 3)
            for i in range(9):
                x = int(i * 155 - self.camera_x * 0.18) % (WIDTH + 155) - 70
                pygame.draw.circle(self.screen, (47, 108, 126), (x, 286 + (i % 3) * 17), 2)
            return

        if self.level_index == 1:
            self.screen.fill((5, 11, 20))
            for band, color in enumerate(((6, 13, 23), (8, 18, 29), (10, 23, 35), (12, 27, 39))):
                pygame.draw.rect(self.screen, color, (0, band * 155, WIDTH, 156))
            # COLD INDUSTRY — deep factory hall with giant pipework,
            # distant furnace mouths, overhead gantries and slow fan housings.
            first = int((self.camera_x * 0.32) // 650) - 1
            last = int((self.camera_x * 0.32 + WIDTH) // 650) + 2
            for segment in range(first, last):
                sx = int(segment * 650 + 310 - self.camera_x * 0.32)
                # Tall factory bays and steel roof trusses.
                pygame.draw.rect(self.screen, (9, 23, 39), (sx - 275, 85, 550, 355))
                pygame.draw.line(self.screen, (37, 66, 86),
                                 (sx - 275, 105), (sx + 275, 105), 7)
                for brace in range(4):
                    bx = sx - 255 + brace * 85
                    pygame.draw.line(self.screen, (25, 52, 73),
                                     (bx, 108), (bx + 70, 205), 3)
                    pygame.draw.line(self.screen, (25, 52, 73),
                                     (bx + 70, 108), (bx, 205), 3)
                # Huge vertical pressure tanks and their collars.
                for tank in (-190, 0, 190):
                    tx = sx + tank
                    pygame.draw.rect(self.screen, (13, 34, 49),
                                     (tx - 35, 185, 70, 250), border_radius=24)
                    pygame.draw.rect(self.screen, (46, 83, 101),
                                     (tx - 35, 185, 70, 250), 3, border_radius=24)
                    for band_y in (225, 300, 375):
                        pygame.draw.line(self.screen, (58, 93, 108),
                                         (tx - 32, band_y), (tx + 32, band_y), 4)
                    pygame.draw.circle(self.screen, (62, 140, 151),
                                       (tx, 205), 5)
                # Pipe bundles run across the entire factory bay.
                for pipe in range(3):
                    py = 125 + pipe * 37
                    pygame.draw.line(self.screen, (20, 47, 65),
                                     (sx - 320, py), (sx + 320, py), 12)
                    pygame.draw.line(self.screen, (61, 96, 111),
                                     (sx - 320, py - 3), (sx + 320, py - 3), 2)
                    for joint in (-230, -75, 95, 250):
                        pygame.draw.rect(self.screen, (43, 75, 91),
                                         (sx + joint, py - 10, 9, 20))
                # Furnace glow sits far behind the playable route.
                furnace_x = sx + 115
                pygame.draw.rect(self.screen, (7, 17, 30),
                                 (furnace_x - 66, 310, 132, 132), border_radius=9)
                pygame.draw.rect(self.screen, (48, 68, 77),
                                 (furnace_x - 66, 310, 132, 132), 4, border_radius=9)
                pygame.draw.ellipse(self.screen, (72, 48, 43),
                                    (furnace_x - 43, 337, 86, 74))
                pygame.draw.ellipse(self.screen, (119, 73, 53),
                                    (furnace_x - 25, 354, 50, 40), 2)
                # A few tiny status lights, never bright enough to compete.
                for light in range(4):
                    lx = sx - 235 + light * 155
                    pygame.draw.circle(self.screen, (83, 147, 151)
                                       if (light + segment) % 2 else (117, 75, 57),
                                       (lx, 245 + (light % 2) * 22), 3)
            return

        if self.level_index == 2:
            # DROWNED MEMORY — fully submerged research station. The entire
            # view is deep water, with a wavering surface far above the player,
            # shafts of light, distant reef silhouettes and suspended particles.
            self.screen.fill((2, 11, 29))
            for band, color in enumerate(((3, 17, 39), (4, 22, 48), (5, 27, 57), (6, 31, 64))):
                pygame.draw.rect(self.screen, color, (0, band * 155, WIDTH, 156))
            waterline = 66 + int(math.sin(self.time * 0.7) * 3)
            pygame.draw.line(self.screen, (43, 132, 165),
                             (0, waterline), (WIDTH, waterline + 2), 3)
            pygame.draw.line(self.screen, (18, 72, 108),
                             (0, waterline + 7), (WIDTH, waterline + 9), 2)
            # Three restrained light columns: flat polygons avoid per-frame
            # alpha-surface allocation while keeping the underwater depth.
            for ray in range(3):
                ray_x = int((ray * 315 - self.camera_x * 0.10) % (WIDTH + 240)) - 120
                pygame.draw.polygon(self.screen, (7, 35, 57),
                                    [(ray_x + 34, 70), (ray_x + 58, 70),
                                     (ray_x + 112, 430), (ray_x - 18, 430)])
            # Distant submerged rock shelves and strange growths outside glass.
            for reef in range(5):
                rx = int((reef * 155 - self.camera_x * 0.17) % (WIDTH + 180)) - 90
                base_y = 430 + (reef % 3) * 15
                pygame.draw.polygon(self.screen, (4, 24, 42),
                                    [(rx - 75, base_y), (rx - 42, base_y - 58),
                                     (rx - 18, base_y - 27), (rx + 8, base_y - 86),
                                     (rx + 43, base_y - 34), (rx + 78, base_y)],)
                for frond in (-24, 12, 38):
                    pygame.draw.line(self.screen, (13, 61, 75),
                                     (rx + frond, base_y),
                                     (rx + frond + 8, base_y - 54 - (reef % 3) * 9), 3)
            # Tiny distant fish silhouettes move slowly behind the glass.
            for school in range(3):
                fx = int((school * 143 + self.time * (12 + school) - self.camera_x * 0.13)
                         % (WIDTH + 100)) - 50
                fy = 150 + (school * 47) % 190 + int(math.sin(self.time + school) * 8)
                pygame.draw.ellipse(self.screen, (13, 53, 77), (fx, fy, 19, 7))
                pygame.draw.polygon(self.screen, (13, 53, 77),
                                    [(fx + 2, fy + 3), (fx - 5, fy - 2), (fx - 5, fy + 8)])
            first = int((self.camera_x * 0.29) // 720) - 1
            last = int((self.camera_x * 0.29 + WIDTH) // 720) + 2
            for segment in range(first, last):
                sx = int(segment * 720 + 350 - self.camera_x * 0.29)
                # Reinforced observation windows, with distant water beyond.
                pygame.draw.rect(self.screen, (8, 29, 49), (sx - 285, 92, 570, 315))
                pygame.draw.rect(self.screen, (43, 94, 119), (sx - 285, 92, 570, 315), 5)
                for mullion in (-190, -95, 0, 95, 190):
                    pygame.draw.line(self.screen, (33, 78, 103),
                                     (sx + mullion, 96), (sx + mullion, 403), 4)
                pygame.draw.line(self.screen, (67, 132, 153),
                                 (sx - 270, waterline + 24),
                                 (sx + 270, waterline + 24), 2)
                # Suspended specimen tanks with dim cyan interiors.
                for tank_i, offset in enumerate((-190, 0, 190)):
                    tx = sx + offset
                    ty = 240 + (tank_i % 2) * 28
                    pygame.draw.rect(self.screen, (9, 35, 55),
                                     (tx - 35, ty - 76, 70, 145), border_radius=12)
                    pygame.draw.rect(self.screen, (48, 119, 143),
                                     (tx - 35, ty - 76, 70, 145), 2, border_radius=12)
                    pygame.draw.line(self.screen, (39, 104, 128),
                                     (tx - 22, ty - 55), (tx - 22, ty + 47), 2)
                    pygame.draw.ellipse(self.screen, (34, 101, 121),
                                        (tx - 12, ty - 17, 24, 43), 2)
                    pygame.draw.circle(self.screen, (67, 166, 180),
                                       (tx, ty + 3), 3)
                # Ceiling pipes and a thick cable tray.
                for pipe in range(3):
                    py = 112 + pipe * 19
                    pygame.draw.line(self.screen, (21, 54, 75),
                                     (sx - 310, py), (sx + 310, py), 7)
                    pygame.draw.line(self.screen, (61, 112, 135),
                                     (sx - 310, py - 2), (sx + 310, py - 2), 1)
                pygame.draw.rect(self.screen, (11, 29, 47),
                                 (sx - 260, 410, 520, 26))
                pygame.draw.line(self.screen, (43, 94, 119),
                                 (sx - 260, 410), (sx + 260, 410), 2)
            # Bubbles and tiny suspended debris drift slowly through the water.
            for bubble in range(9):
                bx = int((bubble * 117 + self.time * (7 + bubble % 4)
                          - self.camera_x * 0.12) % (WIDTH + 40)) - 20
                by = 225 + (bubble * 53) % 215 + int(math.sin(self.time + bubble) * 8)
                pygame.draw.circle(self.screen, (38, 105, 133), (bx, by), 2 + bubble % 3, 1)
            return

        if self.level_index == 3:
            self.screen.fill((5, 12, 24))
            for band, color in enumerate(((5, 13, 25), (7, 17, 30), (9, 21, 35), (11, 25, 40))):
                pygame.draw.rect(self.screen, color, (0, band * 155, WIDTH, 156))
            # EMPTY DISTRICT — abandoned residential megablocks, dark windows,
            # balconies, skybridges and a few surviving apartment lights.
            first = int((self.camera_x * 0.25) // 780) - 1
            last = int((self.camera_x * 0.25 + WIDTH) // 780) + 2
            for segment in range(first, last):
                sx = int(segment * 780 + 350 - self.camera_x * 0.25)
                for building, offset in enumerate((-205, 55, 300)):
                    bx = sx + offset
                    height = 205 + ((segment + building) % 4) * 43
                    top = 440 - height
                    bw = 150 + ((segment + building) % 2) * 35
                    pygame.draw.rect(self.screen, (10, 23, 39),
                                     (bx - bw // 2, top, bw, 440 - top))
                    pygame.draw.rect(self.screen, (34, 59, 77),
                                     (bx - bw // 2, top, bw, 440 - top), 2)
                    # Floor slabs and balcony rails create a lived-in silhouette.
                    for floor in range(max(2, height // 52)):
                        fy = top + 30 + floor * 49
                        if fy < 432:
                            pygame.draw.line(self.screen, (37, 65, 82),
                                             (bx - bw // 2 + 5, fy),
                                             (bx + bw // 2 - 5, fy), 2)
                            for window in range(3):
                                wx = bx - bw // 2 + 17 + window * (bw - 34) // 3
                                color = ((39, 84, 99) if (window + floor + segment) % 5
                                         else (101, 105, 79))
                                pygame.draw.rect(self.screen, color,
                                                 (wx, fy - 23, 23, 17))
                    for balcony in (-1, 1):
                        by = top + 78 + ((segment + building) % 2) * 48
                        pygame.draw.line(self.screen, (48, 76, 91),
                                         (bx + balcony * (bw // 2 - 4), by),
                                         (bx + balcony * (bw // 2 + 22), by), 3)
                        pygame.draw.line(self.screen, (36, 61, 78),
                                         (bx + balcony * (bw // 2 - 4), by - 15),
                                         (bx + balcony * (bw // 2 + 22), by - 15), 2)
                # Suspended skybridge between apartment towers.
                bridge_y = 225 + (segment % 3) * 35
                pygame.draw.rect(self.screen, (12, 30, 47),
                                 (sx - 95, bridge_y, 270, 28))
                pygame.draw.line(self.screen, (54, 89, 105),
                                 (sx - 95, bridge_y), (sx + 175, bridge_y), 3)
                for support in (-65, 10, 85, 160):
                    pygame.draw.line(self.screen, (32, 57, 74),
                                     (sx + support, bridge_y + 28),
                                     (sx + support + 8, bridge_y + 78), 2)
                # Sparse street lamps and a distant rooftop water tank.
                pygame.draw.line(self.screen, (28, 52, 69),
                                 (sx - 320, 435), (sx - 320, 315), 4)
                pygame.draw.line(self.screen, (54, 91, 108),
                                 (sx - 320, 315), (sx - 282, 315), 3)
                pygame.draw.circle(self.screen, (104, 147, 143),
                                   (sx - 282, 317), 4)
                pygame.draw.rect(self.screen, (12, 27, 43),
                                 (sx + 205, 300, 65, 72), border_radius=5)
                pygame.draw.ellipse(self.screen, (42, 73, 89),
                                    (sx + 205, 291, 65, 20), 2)
            # A faint urban haze separates the far skyline from the foreground.
            pygame.draw.line(self.screen, (19, 37, 53),
                             (0, 337), (WIDTH, 337), 2)
            return

        if self.level_index == 4:
            self.screen.fill((3, 10, 22))
            for band, color in enumerate(((4, 11, 23), (6, 15, 29), (8, 19, 35), (10, 23, 41))):
                pygame.draw.rect(self.screen, color, (0, band * 155, WIDTH, 156))
            # THE CORE — the first glimpse of the machine beneath the complex.
            # Server aisles, coolant lines and a contained energy column hint
            # at the threat without borrowing the ruined reactor look of world 10.
            first = int((self.camera_x * 0.31) // 700) - 1
            last = int((self.camera_x * 0.31 + WIDTH) // 700) + 2
            for segment in range(first, last):
                sx = int(segment * 700 + 330 - self.camera_x * 0.31)
                # Repeating server aisles with narrow status lights.
                for rack in (-190, 0, 190):
                    rx = sx + rack
                    pygame.draw.rect(self.screen, (7, 19, 35),
                                     (rx - 34, 175, 68, 265), border_radius=4)
                    pygame.draw.rect(self.screen, (39, 67, 89),
                                     (rx - 34, 175, 68, 265), 2, border_radius=4)
                    for shelf in range(4):
                        sy = 194 + shelf * 38
                        pygame.draw.line(self.screen, (27, 49, 70),
                                         (rx - 25, sy), (rx + 25, sy), 2)
                        for led in range(2):
                            led_color = ((56, 155, 166) if (rack + shelf + led) % 4
                                         else (131, 70, 81))
                            pygame.draw.circle(self.screen, led_color,
                                               (rx - 17 + led * 17, sy + 12), 2)
                # Central containment column, clean and still operational.
                core_x = sx + 60
                pygame.draw.rect(self.screen, (8, 25, 43),
                                 (core_x - 58, 105, 116, 335), border_radius=26)
                pygame.draw.rect(self.screen, (46, 91, 117),
                                 (core_x - 58, 105, 116, 335), 3, border_radius=26)
                pygame.draw.rect(self.screen, (16, 57, 78),
                                 (core_x - 30, 135, 60, 275), border_radius=22)
                pygame.draw.line(self.screen, (69, 179, 193),
                                 (core_x, 150), (core_x, 392), 3)
                pygame.draw.circle(self.screen, (85, 211, 205),
                                   (core_x, 270), 13, 2)
                pygame.draw.circle(self.screen, (44, 118, 143),
                                   (core_x, 270), 31, 2)
                # Overhead cable looms converge toward the central machine.
                for cable in range(3):
                    y = 70 + cable * 17
                    pygame.draw.line(self.screen, (20, 43, 65),
                                     (sx - 320, y), (core_x - 25, 115), 3)
                    pygame.draw.line(self.screen, (20, 43, 65),
                                     (core_x + 25, 115), (sx + 320, y), 3)
                # Warning panels and access gantries in the deep background.
                pygame.draw.rect(self.screen, (12, 28, 45),
                                 (sx - 300, 115, 86, 39), border_radius=3)
                pygame.draw.rect(self.screen, (59, 91, 108),
                                 (sx - 300, 115, 86, 39), 2, border_radius=3)
                pygame.draw.line(self.screen, (141, 75, 83),
                                 (sx - 285, 134), (sx - 229, 134), 3)
                pygame.draw.line(self.screen, (31, 57, 76),
                                 (sx - 300, 158), (sx + 300, 158), 4)
            return

        # Sector 07 abandons the industrial ceiling entirely. It is an
        # overgrown bio-dome: hanging roots, enormous trunks and suspended
        # greenhouse ribs create a silhouette unlike the other sectors.
        if self.level_index == 6:
            first = int((self.camera_x * 0.43) // 620) - 1
            last = int((self.camera_x * 0.43 + WIDTH) // 620) + 2
            for segment in range(first, last):
                world_x = segment * 620 + 300
                sx = int(world_x - self.camera_x * 0.43)
                crown_y = 112 + (segment % 3) * 17
                # Curved greenhouse ribs and their hanging support cables.
                pygame.draw.arc(self.screen, (25, 67, 65),
                                (sx - 250, crown_y - 112, 500, 270),
                                math.pi, math.tau, 5)
                pygame.draw.arc(self.screen, (48, 102, 86),
                                (sx - 224, crown_y - 94, 448, 236),
                                math.pi, math.tau, 2)
                for offset in (-178, -92, 92, 178):
                    pygame.draw.line(self.screen, (28, 66, 61),
                                     (sx + offset, crown_y - 18),
                                     (sx + offset + (offset // 18), 360), 2)
                # Massive root columns descend from the canopy into the haze.
                trunk_w = 42 + (segment % 3) * 12
                trunk_x = sx + ((segment * 37) % 110) - 55
                pygame.draw.polygon(self.screen, (17, 48, 46),
                                    [(trunk_x - trunk_w, 0), (trunk_x + trunk_w, 0),
                                     (trunk_x + trunk_w // 2, 330),
                                     (trunk_x + 12, 420), (trunk_x - 18, 420),
                                     (trunk_x - trunk_w // 2, 300)])
                pygame.draw.line(self.screen, (42, 100, 77),
                                 (trunk_x - 5, 18), (trunk_x + 7, 315), 3)
                # Bioluminescent leaf clusters break up the dark canopy.
                for leaf_i in range(7):
                    lx = sx + ((leaf_i * 73 + segment * 29) % 390) - 195
                    ly = 95 + ((leaf_i * 31 + segment * 17) % 145)
                    leaf_color = ((35, 104, 78) if leaf_i % 2
                                  else (49, 129, 91))
                    pygame.draw.ellipse(self.screen, leaf_color,
                                        (lx - 13, ly - 5, 26, 10))
                    pygame.draw.line(self.screen, (76, 163, 111),
                                     (lx - 8, ly), (lx + 9, ly - 1), 1)
                # Hanging seed pods, lit from within.
                pod_x = sx + 205
                pod_y = 235 + (segment % 2) * 42
                pygame.draw.line(self.screen, (48, 96, 77),
                                 (pod_x, 90), (pod_x, pod_y - 13), 2)
                pygame.draw.ellipse(self.screen, (20, 65, 58),
                                    (pod_x - 13, pod_y - 15, 26, 34))
                pygame.draw.ellipse(self.screen, (84, 194, 130),
                                    (pod_x - 4, pod_y - 7, 8, 15))
            # Low drifting spores, deliberately sparse for browser performance.
            for i in range(13):
                wx = i * 430 + 95
                sx = int(wx - self.camera_x * 0.68)
                if -12 < sx < WIDTH + 12:
                    sy = 180 + (i * 47) % 235 + int(math.sin(self.time * 1.1 + i) * 7)
                    pygame.draw.circle(self.screen, (91, 183, 126), (sx, sy), 2)
                    pygame.draw.circle(self.screen, (52, 116, 91), (sx, sy), 5, 1)
            return

        # Sector 08: a vertical glass megastructure suspended above the abyss.
        # Faceted towers and reflected signal strips keep the OXYGEN neon language.
        if self.level_index == 7:
            first = int((self.camera_x * 0.34) // 760) - 1
            last = int((self.camera_x * 0.34 + WIDTH) // 760) + 2
            for segment in range(first, last):
                world_x = segment * 760 + 330
                sx = int(world_x - self.camera_x * 0.34)
                tower_h = 250 + (segment % 3) * 54
                tower_w = 118 + (segment % 2) * 34
                base_y = 445
                points = [(sx - tower_w // 2, base_y),
                          (sx - tower_w // 2 + 17, base_y - tower_h + 38),
                          (sx - 9, base_y - tower_h),
                          (sx + tower_w // 2 - 12, base_y - tower_h + 52),
                          (sx + tower_w // 2, base_y)]
                pygame.draw.polygon(self.screen, (12, 25, 48), points)
                pygame.draw.lines(self.screen, (48, 89, 125), True, points, 2)
                pygame.draw.line(self.screen, (79, 142, 178),
                                 (sx - 8, base_y - tower_h + 8), (sx - 8, base_y - 8), 2)
                pygame.draw.line(self.screen, (30, 69, 105),
                                 (sx + 25, base_y - tower_h + 45), (sx + 43, base_y - 10), 2)
                for floor in range(4):
                    fy = base_y - 48 - floor * 47 - (segment % 2) * 12
                    if fy > base_y - tower_h + 28:
                        pygame.draw.line(self.screen, (34, 83, 119),
                                         (sx - tower_w // 2 + 20, fy),
                                         (sx + tower_w // 2 - 18, fy), 1)
                bridge_y = 205 + (segment % 2) * 56
                pygame.draw.line(self.screen, (28, 66, 94),
                                 (sx + 78, bridge_y), (sx + 410, bridge_y + 24), 3)
                pygame.draw.line(self.screen, (72, 145, 177),
                                 (sx + 78, bridge_y - 3), (sx + 410, bridge_y + 21), 1)
                for rib in range(5):
                    rx = sx + 112 + rib * 68
                    ry = bridge_y + rib * 5
                    pygame.draw.line(self.screen, (38, 91, 123),
                                     (rx, ry - 13), (rx + 12, ry + 22), 2)
                for shaft in (-tower_w // 2 - 22, tower_w // 2 + 22):
                    pygame.draw.line(self.screen, (21, 55, 83),
                                     (sx + shaft, 85), (sx + shaft, 445), 1)
                    pygame.draw.circle(self.screen, (69, 166, 204),
                                       (sx + shaft, 300 + (segment % 2) * 38), 3)
            for i in range(15):
                wx = i * 390 + 80
                sx = int(wx - self.camera_x * 0.52)
                if -8 < sx < WIDTH + 8:
                    sy = 125 + (i * 43) % 260 + int(math.sin(self.time * 1.3 + i) * 5)
                    pygame.draw.line(self.screen, (57, 115, 151),
                                     (sx - 4, sy), (sx + 4, sy - 2), 1)
            return

        # Sector 09: a huge open relay field. Every span has a different
        # silhouette: lattice masts, parabolic dishes, phased-array rings and
        # low transformer yards beneath a violent electrical storm.
        if self.level_index == 8:
            first = int((self.camera_x * 0.38) // 690) - 1
            last = int((self.camera_x * 0.38 + WIDTH) // 690) + 2
            for segment in range(first, last):
                world_x = segment * 690 + 300
                sx = int(world_x - self.camera_x * 0.38)
                height = 205 + (segment % 4) * 43
                mast_top = 438 - height
                variant = segment % 4

                # Main transmission tower: asymmetrical lattice legs and
                # crossarms make the skyline feel engineered, not tiled.
                left_leg, right_leg = sx - 34, sx + 34
                pygame.draw.line(self.screen, (18, 37, 57),
                                 (left_leg, 440), (sx - 7, mast_top), 6)
                pygame.draw.line(self.screen, (24, 47, 68),
                                 (right_leg, 440), (sx + 7, mast_top), 6)
                pygame.draw.line(self.screen, (62, 101, 127),
                                 (sx - 2, mast_top + 5), (sx - 2, 430), 2)
                for arm_index, arm_y in enumerate((mast_top + 45, mast_top + 112, mast_top + 178)):
                    if arm_y < 430:
                        arm_w = 74 + arm_index * 12
                        pygame.draw.line(self.screen, (28, 57, 79),
                                         (sx - arm_w, arm_y), (sx + arm_w, arm_y), 5)
                        pygame.draw.line(self.screen, (55, 94, 119),
                                         (sx - arm_w + 5, arm_y - 3), (sx + arm_w - 5, arm_y - 3), 1)
                        for side in (-1, 1):
                            pygame.draw.circle(self.screen, (76, 154, 184),
                                               (sx + side * (arm_w - 4), arm_y - 5), 3)
                for side in (-1, 1):
                    pygame.draw.line(self.screen, (24, 48, 68),
                                     (sx, mast_top + 16), (sx + side * 150, 438), 2)
                    pygame.draw.line(self.screen, (35, 64, 83),
                                     (sx + side * 34, 300), (sx - side * 58, 438), 2)

                # Rotate the large silhouette by section: radar dish, phased
                # array, hanging antenna cage, or a second needle mast.
                if variant == 0:
                    dish_x, dish_y = sx + 150, 250 + (segment % 3) * 34
                    pygame.draw.ellipse(self.screen, (13, 30, 48),
                                        (dish_x - 66, dish_y - 38, 132, 76))
                    pygame.draw.ellipse(self.screen, (63, 117, 145),
                                        (dish_x - 60, dish_y - 34, 120, 68), 3)
                    pygame.draw.arc(self.screen, (95, 159, 184),
                                    (dish_x - 52, dish_y - 29, 104, 58), 0.25, 2.95, 2)
                    pygame.draw.line(self.screen, (42, 82, 108),
                                     (dish_x, dish_y + 30), (dish_x - 26, 438), 5)
                    pygame.draw.circle(self.screen, (86, 177, 203), (dish_x, dish_y), 4)
                elif variant == 1:
                    ring_x, ring_y = sx + 145, 245
                    pygame.draw.ellipse(self.screen, (11, 25, 42),
                                        (ring_x - 58, ring_y - 74, 116, 148))
                    pygame.draw.ellipse(self.screen, (49, 94, 122),
                                        (ring_x - 52, ring_y - 68, 104, 136), 4)
                    pygame.draw.ellipse(self.screen, (79, 144, 171),
                                        (ring_x - 31, ring_y - 49, 62, 98), 2)
                    for spoke in range(7):
                        sy = ring_y - 55 + spoke * 18
                        pygame.draw.line(self.screen, (36, 73, 99),
                                         (ring_x - 48, sy), (ring_x + 48, sy + 7), 2)
                    pygame.draw.circle(self.screen, (88, 174, 199),
                                       (ring_x, ring_y), 5)
                elif variant == 2:
                    cage_x = sx + 142
                    pygame.draw.line(self.screen, (24, 52, 72),
                                     (cage_x - 45, 130), (cage_x + 45, 130), 4)
                    pygame.draw.line(self.screen, (24, 52, 72),
                                     (cage_x - 45, 130), (cage_x - 24, 375), 3)
                    pygame.draw.line(self.screen, (24, 52, 72),
                                     (cage_x + 45, 130), (cage_x + 24, 375), 3)
                    for band_y in (180, 245, 310, 375):
                        pygame.draw.line(self.screen, (49, 91, 117),
                                         (cage_x - 39, band_y), (cage_x + 39, band_y), 2)
                    pygame.draw.circle(self.screen, (77, 154, 186),
                                       (cage_x, 245), 10, 2)
                else:
                    needle_x = sx + 145
                    pygame.draw.line(self.screen, (20, 42, 62),
                                     (needle_x, 438), (needle_x + 12, 105), 5)
                    pygame.draw.line(self.screen, (61, 111, 139),
                                     (needle_x + 12, 105), (needle_x + 12, 438), 1)
                    for n in range(5):
                        ny = 165 + n * 48
                        pygame.draw.line(self.screen, (36, 73, 96),
                                         (needle_x - 32, ny), (needle_x + 44, ny + 5), 3)
                    pygame.draw.circle(self.screen, (93, 187, 211),
                                       (needle_x + 12, 105), 5)

                # Transformer banks and cable gantries anchor the towers to
                # the ground and add readable foreground depth.
                yard_x = sx - 205
                for cabinet in range(3):
                    cx = yard_x + cabinet * 52
                    cy = 405 + (cabinet % 2) * 8
                    pygame.draw.rect(self.screen, (9, 22, 37), (cx, cy, 39, 54), border_radius=3)
                    pygame.draw.rect(self.screen, (37, 72, 94), (cx, cy, 39, 54), 2, border_radius=3)
                    for vent in range(4):
                        pygame.draw.line(self.screen, (45, 83, 103),
                                         (cx + 7, cy + 12 + vent * 8),
                                         (cx + 31, cy + 12 + vent * 8), 1)
                    lamp = (79, 174, 197) if (cabinet + segment) % 3 else (177, 89, 79)
                    pygame.draw.circle(self.screen, lamp, (cx + 31, cy + 8), 2)

                # Long sagging high-voltage cables link this tower to the next.
                for cable in range(3):
                    y1 = 170 + cable * 48 + (segment % 2) * 12
                    y2 = 190 + cable * 43 - (segment % 3) * 8
                    pygame.draw.lines(self.screen, (20, 42, 61), False,
                                      [(sx + 75, y1), (sx + 210, y1 + 24),
                                       (sx + 365, y2 + 18), (sx + 565, y2)], 2)
                    pygame.draw.circle(self.screen, (48, 87, 111),
                                       (sx + 365, y2 + 18), 3)

                # Red aviation lamps blink faintly through the rain.
                lamp_y = max(75, mast_top - 12)
                lamp_color = (112, 44, 56) if int(self.time * 1.5 + segment) % 3 else (49, 31, 43)
                pygame.draw.circle(self.screen, lamp_color, (sx, lamp_y), 5)
                pygame.draw.circle(self.screen, (75, 42, 56), (sx, lamp_y), 13, 1)

            # Layered storm banks drift at different speeds for depth.
            for cloud in range(7):
                cx = int((cloud * 255 - self.camera_x * (0.14 + cloud * 0.008)
                          + self.time * (5 + cloud * 1.8)) % (WIDTH + 500)) - 250
                cy = 54 + (cloud * 37) % 125
                pygame.draw.ellipse(self.screen, (9, 19, 34),
                                    (cx - 130, cy - 20, 270, 54))
                pygame.draw.ellipse(self.screen, (20, 38, 57),
                                    (cx - 92, cy - 30, 190, 46), 2)

            # Distant lightning flashes illuminate only fragments of the yard.
            storm_phase = (self.time * 0.73) % 8.0
            if storm_phase > 7.72:
                flash_alpha = int(55 * (1.0 - (storm_phase - 7.72) / 0.28))
                flash_surface = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
                flash_surface.fill((83, 139, 174, max(0, flash_alpha)))
                self.screen.blit(flash_surface, (0, 0))
                for bolt in range(3):
                    bx = int((bolt * 355 + 120 - self.camera_x * 0.22) % (WIDTH + 180)) - 90
                    by = 72 + bolt * 23
                    points = [(bx, by), (bx - 17, by + 34), (bx + 7, by + 55),
                              (bx - 20, by + 91), (bx + 4, by + 116)]
                    pygame.draw.lines(self.screen, (125, 198, 225), False, points, 3)
                    pygame.draw.lines(self.screen, (48, 95, 128), False, points, 7)
            return

        # Sector 10: the dead reactor complex. Massive containment rings,
        # fractured concrete ribs and a few failing red status lights replace
        # the skyline; the geometry stays in the same dark OXYGEN visual language.
        if self.level_index == 9:
            first = int((self.camera_x * 0.30) // 820) - 1
            last = int((self.camera_x * 0.30 + WIDTH) // 820) + 2
            for segment in range(first, last):
                world_x = segment * 820 + 330
                sx = int(world_x - self.camera_x * 0.30)
                reactor_y = 275 + (segment % 2) * 28
                radius = 112 + (segment % 3) * 15
                # Huge broken containment ring with a dark reactor core.
                pygame.draw.circle(self.screen, (13, 20, 34), (sx, reactor_y), radius + 18, 13)
                pygame.draw.circle(self.screen, (39, 48, 65), (sx, reactor_y), radius + 8, 3)
                pygame.draw.circle(self.screen, (7, 11, 23), (sx, reactor_y), radius - 12)
                pygame.draw.arc(self.screen, (89, 39, 58),
                                (sx - radius, reactor_y - radius, radius * 2, radius * 2),
                                0.35 + segment * 0.2, 2.45 + segment * 0.2, 4)
                pygame.draw.arc(self.screen, (66, 31, 48),
                                (sx - radius - 17, reactor_y - radius - 17,
                                 (radius + 17) * 2, (radius + 17) * 2),
                                3.0, 5.35, 5)
                # Reactor spokes and damaged support struts.
                for spoke in range(8):
                    angle = spoke * math.tau / 8 + self.time * 0.025
                    ex = sx + int(math.cos(angle) * (radius + 12))
                    ey = reactor_y + int(math.sin(angle) * (radius + 12))
                    ix = sx + int(math.cos(angle) * (radius - 35))
                    iy = reactor_y + int(math.sin(angle) * (radius - 35))
                    pygame.draw.line(self.screen, (28, 39, 55), (ix, iy), (ex, ey), 5)
                # Broken wall pylons and hanging cables.
                for side in (-1, 1):
                    wx = sx + side * (radius + 78)
                    pygame.draw.polygon(self.screen, (12, 20, 34),
                                        [(wx - 25, 0), (wx + 23, 0),
                                         (wx + 17, 205), (wx + 31, 445),
                                         (wx - 18, 445), (wx - 29, 170)])
                    pygame.draw.line(self.screen, (42, 48, 65),
                                     (wx - 4, 12), (wx + 2, 410), 2)
                    pygame.draw.line(self.screen, (25, 34, 49),
                                     (wx + side * 25, 95), (wx - side * 38, 245), 3)
                # Sparse emergency lamps: not a bright neon skyline.
                lamp_y = 110 + (segment % 3) * 38
                lamp_color = (116, 38, 55) if int(self.time * 1.4 + segment) % 3 else (58, 30, 43)
                pygame.draw.circle(self.screen, lamp_color, (sx, lamp_y), 5)
                pygame.draw.circle(self.screen, (91, 35, 52), (sx, lamp_y), 13, 1)
            # Low smoke and drifting ash, with very little ambient light.
            for i in range(11):
                wx = i * 510 + 130
                sx = int(wx - self.camera_x * 0.48)
                if -24 < sx < WIDTH + 24:
                    sy = 325 + (i * 29) % 95 + int(math.sin(self.time * 0.55 + i) * 5)
                    pygame.draw.circle(self.screen, (35, 39, 51), (sx, sy), 10 + (i % 3) * 3)
                    pygame.draw.circle(self.screen, (61, 42, 54), (sx + 5, sy - 3), 3)
            return

        # Industrial overhead conduits and braces for the other sectors.
        first = int((self.camera_x * 0.72) // 420) - 1
        last = int((self.camera_x * 0.72 + WIDTH) // 420) + 2
        for segment in range(first, last):
            sx = int(segment * 420 - self.camera_x * 0.72)
            y = 92 + (segment % 3) * 13
            pygame.draw.line(self.screen, (22, 38, 58), (sx, y), (sx + 420, y), 5)
            pygame.draw.line(self.screen, (52, 77, 99), (sx, y + 4), (sx + 420, y + 4), 1)
            pygame.draw.rect(self.screen, (21, 36, 56), (sx + 28, y + 4, 7, 36))
            pygame.draw.rect(self.screen, (21, 36, 56), (sx + 385, y + 4, 7, 36))

        for world_x, world_y, kind, phase in self.level.environment_props:
            sx = int(world_x - self.camera_x * 0.74)
            if sx < -75 or sx > WIDTH + 75:
                continue
            if kind == "fan":
                center = (sx, world_y)
                pygame.draw.rect(self.screen, (10, 18, 34), (sx - 34, world_y - 28, 68, 56), border_radius=7)
                pygame.draw.rect(self.screen, muted, (sx - 34, world_y - 28, 68, 56), 2, border_radius=7)
                pygame.draw.circle(self.screen, (46, 72, 94), center, 22, 2)
                for blade in range(4):
                    angle = self.time * 1.55 + phase + blade * math.pi / 2
                    end = (sx + int(math.cos(angle) * 18), world_y + int(math.sin(angle) * 18))
                    pygame.draw.line(self.screen, (73, 102, 125), center, end, 5)
                pygame.draw.circle(self.screen, accent, center, 4)
            elif kind == "vent":
                pygame.draw.rect(self.screen, (13, 23, 40), (sx - 25, world_y + 10, 50, 13), border_radius=3)
                pygame.draw.rect(self.screen, muted, (sx - 25, world_y + 10, 50, 13), 1, border_radius=3)
                steam = (self.time * 1.25 + phase) % 2.4
                if steam < 1.05:
                    for puff in range(3):
                        rise = int(steam * 28 + puff * 8)
                        drift = int(math.sin(steam * 5 + puff + phase) * 5)
                        tone = 58 - puff * 10
                        pygame.draw.circle(self.screen, (tone, tone + 10, tone + 22),
                                           (sx + drift, world_y + 5 - rise), max(2, 6 - puff))
            else:
                panel = pygame.Rect(sx - 25, world_y - 18, 50, 38)
                pygame.draw.rect(self.screen, (8, 16, 32), panel, border_radius=4)
                pygame.draw.rect(self.screen, (48, 70, 90), panel, 1, border_radius=4)
                pygame.draw.line(self.screen, (47, 75, 92), (sx - 17, world_y - 7), (sx + 17, world_y - 7), 2)
                pygame.draw.line(self.screen, (35, 56, 76), (sx - 17, world_y), (sx + 10, world_y), 1)
                blink = math.sin(self.time * 3.3 + phase) > 0.15
                pygame.draw.circle(self.screen, accent if blink else (56, 73, 91),
                                   (sx + 15, world_y + 10), 4)

    def draw_ambient_watcher(self, theme) -> None:
        if self.ambient_event != "watcher" or self.ambient_event_remaining <= 0:
            return
        # A tiny, fixed-distance silhouette: no hitbox and no interaction.
        sx = int(self.ambient_event_x - self.camera_x)
        sy = self.ambient_event_y
        if -45 <= sx <= WIDTH + 45:
            pygame.draw.ellipse(self.screen, (5, 8, 19), (sx - 15, sy - 34, 30, 19))
            pygame.draw.polygon(self.screen, (6, 10, 23),
                                [(sx - 10, sy - 22), (sx + 10, sy - 22),
                                 (sx + 17, sy + 31), (sx - 17, sy + 31)])
            pygame.draw.line(self.screen, (24, 42, 62), (sx - 7, sy + 4), (sx - 19, sy + 27), 3)
            pygame.draw.line(self.screen, (24, 42, 62), (sx + 7, sy + 4), (sx + 19, sy + 27), 3)
            pygame.draw.circle(self.screen, theme["accent2"], (sx - 4, sy - 16), 2)
            pygame.draw.circle(self.screen, theme["accent2"], (sx + 4, sy - 16), 2)

    def draw_ambient_overlay(self) -> None:
        if self.ambient_event == "glitch" and self.ambient_event_remaining > 0:
            rng = random.Random(int(self.time * 90))
            for _ in range(13):
                y = rng.randrange(28, HEIGHT - 34)
                x = rng.randrange(-20, WIDTH - 50)
                width = rng.randrange(35, 260)
                color = rng.choice(((22, 72, 86), (72, 31, 77), (104, 130, 145), (8, 17, 34)))
                pygame.draw.rect(self.screen, color, (x, y, width, rng.choice((1, 2, 3))))
            if self.ambient_event_remaining < 0.13:
                pygame.draw.line(self.screen, (110, 180, 190), (0, 112), (WIDTH, 112), 2)
        elif self.ambient_event == "surge" and self.ambient_event_remaining > 0:
            # Short power surge in the set dressing; it has no gameplay effect.
            pygame.draw.line(self.screen, (80, 122, 145), (0, 72), (WIDTH, 72), 2)
            pygame.draw.line(self.screen, (48, 88, 110), (0, 77), (WIDTH, 77), 1)

    def draw_background(self, theme, background_level_index: int | None = None) -> None:
        if self.level_index == 10:
            for sy in range(0, HEIGHT, 4):
                t = sy / HEIGHT
                col = (int(91 + 112*t), int(158 + 76*t), int(211 - 27*t))
                pygame.draw.rect(self.screen, col, (0, sy, WIDTH, 4))
            sun_x, sun_y = 835, 118
            pygame.draw.circle(self.screen, (255, 231, 160), (sun_x, sun_y), 54)
            pygame.draw.circle(self.screen, (255, 244, 202), (sun_x - 13, sun_y - 13), 37)
            # Soft clouds drift independently of the level camera.
            for i in range(4):
                cx = int((i * 330 - self.camera_x * 0.08 + self.time * (7 + i)) % (WIDTH + 180)) - 90
                cy = 95 + (i % 2) * 70
                pygame.draw.ellipse(self.screen, (226, 239, 239), (cx, cy, 92, 24))
                pygame.draw.ellipse(self.screen, (236, 245, 240), (cx + 18, cy - 12, 42, 34))
            # Distant hills and layered forest silhouettes.
            pygame.draw.polygon(self.screen, (111, 166, 139), [(0, 360),(145,235),(300,350),(470,220),(690,360),(850,250),(1080,370),(1080,620),(0,620)])
            for layer, base, color, parallax, step in [
                (0, 405, (61, 125, 91), 0.16, 145),
                (1, 455, (39, 101, 73), 0.28, 118),
                (2, 520, (25, 78, 57), 0.42, 96)
            ]:
                for wx in range(-step, 4200, step):
                    sx = int(wx - self.camera_x * parallax) % (WIDTH + step) - step // 2
                    h = 70 + ((wx // step * 37 + layer * 19) % 65)
                    trunk_w = 12 + layer * 3
                    pygame.draw.rect(self.screen, (73, 78, 53) if layer == 0 else color,
                                     (sx, base - h//3, trunk_w, h//2))
                    pygame.draw.circle(self.screen, color, (sx + trunk_w//2, base - h//2), h//2)
                    pygame.draw.circle(self.screen, color, (sx - 15, base - h//3), h//3)
                    pygame.draw.circle(self.screen, color, (sx + 22, base - h//3), h//3)
            # Small bird silhouettes cross the open sky at different intervals.
            for i in range(5):
                bx = int((i * 247 + self.time * (34 + i * 5)) % (WIDTH + 120)) - 60
                by = 115 + (i * 43) % 125 + int(math.sin(self.time * 1.7 + i) * 7)
                wing = int(5 + math.sin(self.time * 5 + i) * 3)
                pygame.draw.arc(self.screen, (43, 69, 72), (bx - 10, by - wing, 12, 12), 0.1, 2.8, 2)
                pygame.draw.arc(self.screen, (43, 69, 72), (bx, by - wing, 12, 12), 0.3, 3.0, 2)
            pygame.draw.rect(self.screen, (17, 61, 46), (0, 575, WIDTH, 45))
            return
        self.screen.blit(self.gradient, (0, 0))
        # Reuse static atmosphere surfaces: allocating two full-screen alpha
        # surfaces for every frame was a significant source of frame drops.
        wash_key = (tuple(theme["accent"]), tuple(theme["accent2"]))
        wash = _BACKGROUND_WASH_CACHE.get(wash_key)
        if wash is None:
            wash = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
            pygame.draw.ellipse(wash, (*theme["accent"], 15), (-120, 310, WIDTH + 250, 280))
            pygame.draw.ellipse(wash, (*theme["accent2"], 12), (WIDTH - 360, 170, 570, 440))
            _BACKGROUND_WASH_CACHE[wash_key] = wash
        self.screen.blit(wash, (0, 0))

        for sx, sy, speed, size, phase in self.stars:
            x = int((sx - self.camera_x * speed) % (WIDTH + 40))
            twinkle = 0.55 + 0.45 * math.sin(self.time * 2.2 + phase)
            col = (int(85 + 95 * twinkle), int(115 + 100 * twinkle),
                   int(155 + 95 * twinkle))
            pygame.draw.circle(self.screen, col, (x, sy), size)

        skyline_index = self.level_index if background_level_index is None else background_level_index

        # Sector 05's black sun drifts slowly up and down behind the skyline.
        # It is a dark silhouette, not a bright light source, and remains screen-parallax.
        if skyline_index == 4:
            sun_x = int(138 - self.camera_x * 0.035)
            sun_y = int(176 + math.sin(self.time * math.tau / 300.0) * 54)
            pygame.draw.circle(self.screen, (39, 25, 36), (sun_x, sun_y), 72, 2)
            pygame.draw.circle(self.screen, (23, 20, 34), (sun_x, sun_y), 64)
            pygame.draw.circle(self.screen, (65, 39, 49), (sun_x, sun_y), 64, 2)
            pygame.draw.arc(self.screen, (101, 56, 55),
                            (sun_x - 80, sun_y - 80, 160, 160),
                            math.radians(205), math.radians(335), 2)

        # One cached skyline layer, moved very slowly for subtle depth.
        # Since the lights are baked into this surface, they cannot slide
        # around inside a building when the camera follows the player.
        skyline_offset = int(self.camera_x * 0.10)
        # Sector 07 is enclosed by a living canopy, not the usual city skyline.
        if skyline_index not in (6, 7, 8, 9):
            self.screen.blit(self.skyline_layers[skyline_index], (-skyline_offset, 0))

        # Soft drifting smoke banks: cached once per sector, then only blitted.
        # The tiny downscale/upscale pass gives the clouds a restrained blur.
        smoke_key = tuple(theme["accent"])
        smoke = _BACKGROUND_SMOKE_CACHE.get(smoke_key)
        if smoke is None:
            smoke = pygame.Surface((260, 112), pygame.SRCALPHA)
            smoke_rng = random.Random(167 + sum(smoke_key))
            smoke_base = (104, 119, 139)
            for puff in range(26):
                px = smoke_rng.randint(12, 248)
                py = smoke_rng.randint(25, 88)
                radius_x = smoke_rng.randint(19, 47)
                radius_y = smoke_rng.randint(10, 24)
                alpha = smoke_rng.randint(7, 17)
                pygame.draw.ellipse(smoke, (*smoke_base, alpha),
                                    (px - radius_x, py - radius_y,
                                     radius_x * 2, radius_y * 2))
            # Slightly soften the silhouette edges without blurring the whole scene.
            small = pygame.transform.smoothscale(smoke, (130, 56))
            smoke = pygame.transform.smoothscale(small, (260, 112))
            _BACKGROUND_SMOKE_CACHE[smoke_key] = smoke

        smoke_phase = self.time * 9.0
        smoke_bank_count = 3 if sys.platform == "emscripten" else 5
        secondary_banks = (1,) if sys.platform == "emscripten" else (1, 3)
        for bank in range(smoke_bank_count):
            drift = int(self.time * (7 + bank * 2) + bank * 213) % (WIDTH + 420) - 210
            smoke_y = 300 + bank * 35 + int(math.sin(smoke_phase * 0.12 + bank * 1.7) * 8)
            self.screen.blit(smoke, (drift, smoke_y))
            # Keep the softer depth layer, with fewer translucent blits on web.
            if bank in secondary_banks:
                self.screen.blit(smoke, (drift - 115, smoke_y + 12))

        # Keep a faint horizontal haze line beneath the drifting smoke.
        haze_phase = self.time * 8.0
        haze_color = theme["accent"]
        mist = (haze_color[0] // 5, haze_color[1] // 5, haze_color[2] // 5)
        for band in range(2):
            haze_y = 420 + band * 25 + int(math.sin(haze_phase * 0.22 + band) * 4)
            haze_x = int((self.time * (10 + band * 5) + band * 270) % (WIDTH + 360)) - 180
            pygame.draw.line(self.screen, mist, (haze_x, haze_y),
                             (haze_x + 220, haze_y - 3), 1)

        # Horizon scan lines.
        for y in range(465, HEIGHT, 18):
            pygame.draw.line(self.screen, (20, 33, 55), (0, y), (WIDTH, y), 1)

    def draw_boss_arena_environment(self, theme) -> None:
        if not self.boss_arena_active or self.boss_arena_bounds is None:
            return
        arena_left, arena_right, floor_y = self.boss_arena_bounds
        left = int(arena_left - self.camera_x)
        right = int(arena_right - self.camera_x)
        if right < -80 or left > WIDTH + 80:
            return
        center = (left + right) // 2
        ring_y = 218 if self.level_index == 4 else 205
        accent = theme["accent"]
        hot = (255, 92, 72) if self.level_index == 4 else (93, 210, 255)
        detailed = self.graphics_mode == "detail"
        radius = 228 if detailed else 190

        # The arena's reactor ring is background art only; the collision deck
        # remains the same simple, fair rectangle in both graphics modes.
        pygame.draw.circle(self.screen, (18, 29, 49), (center, ring_y), radius, 15 if detailed else 8)
        pygame.draw.circle(self.screen, (62, 89, 117), (center, ring_y), radius, 2)
        pygame.draw.circle(self.screen, accent, (center, ring_y), radius - 22, 2)
        if detailed:
            pygame.draw.circle(self.screen, (33, 59, 82), (center, ring_y), radius - 43, 1)
            for brace in range(12):
                angle = math.tau * brace / 12 + self.time * 0.035
                inner, outer = radius - 48, radius + 3
                a = (center + int(math.cos(angle) * inner),
                     ring_y + int(math.sin(angle) * inner))
                b = (center + int(math.cos(angle) * outer),
                     ring_y + int(math.sin(angle) * outer))
                pygame.draw.line(self.screen, (69, 104, 129), a, b, 3)
            pygame.draw.arc(self.screen, hot,
                            (center - radius + 14, ring_y - radius + 14,
                             (radius - 14) * 2, (radius - 14) * 2),
                            self.time * 0.18, self.time * 0.18 + 2.1, 3)

        for px in (left + 42, right - 58):
            pygame.draw.rect(self.screen, (8, 17, 32), (px, 205, 24, floor_y - 205), border_radius=4)
            pygame.draw.rect(self.screen, (56, 85, 111), (px, 205, 24, floor_y - 205), 2, border_radius=4)
            pygame.draw.line(self.screen, accent, (px + 5, 224), (px + 5, floor_y - 16), 2)
            for lamp_y in (260, 330, 400):
                pygame.draw.rect(self.screen, hot, (px + 9, lamp_y, 10, 4), border_radius=2)
            pygame.draw.polygon(self.screen, (21, 38, 58),
                                [(px - 10, 205), (px + 12, 178), (px + 34, 205)])
            pygame.draw.line(self.screen, (83, 119, 144), (px - 10, 205), (px + 12, 178), 2)
            pygame.draw.line(self.screen, (83, 119, 144), (px + 12, 178), (px + 34, 205), 2)

        beam_y = 180
        pygame.draw.line(self.screen, (23, 42, 64), (left + 68, beam_y), (right - 68, beam_y), 8)
        pygame.draw.line(self.screen, (77, 107, 133), (left + 68, beam_y + 5),
                         (right - 68, beam_y + 5), 1)
        for lamp_x in range(left + 125, right - 100, 150):
            lamp_color = hot if int(self.time * 2.0 + lamp_x * 0.01) % 3 == 0 else accent
            pygame.draw.circle(self.screen, lamp_color, (lamp_x, beam_y + 12), 3)

    def draw_boss_arena_floor(self) -> None:
        if not self.boss_arena_active or self.boss_arena_bounds is None:
            return
        arena_left, arena_right, floor_y = self.boss_arena_bounds
        left = int(arena_left - self.camera_x)
        right = int(arena_right - self.camera_x)
        if right < 0 or left > WIDTH:
            return
        hot = (255, 83, 63) if self.level_index == 4 else (82, 203, 255)
        channel = pygame.Rect(left + 10, floor_y + 10, max(0, right - left - 20), 31)
        pygame.draw.rect(self.screen, (15, 19, 31), channel, border_radius=5)
        pygame.draw.rect(self.screen, (65, 55, 66), channel, 1, border_radius=5)
        pulse = 0.62 + 0.28 * math.sin(self.time * 2.1)
        glow_color = tuple(min(255, int(value * pulse)) for value in hot)
        pygame.draw.line(self.screen, glow_color, (channel.left + 8, channel.centery),
                         (channel.right - 8, channel.centery), 3)
        if self.graphics_mode == "detail":
            for crack in range(8):
                cx = channel.left + 22 + crack * max(1, (channel.w - 44) // 8)
                offset = int(math.sin(self.time * 2.6 + crack * 1.7) * 5)
                pygame.draw.line(self.screen, hot, (cx, channel.top + 4),
                                 (cx + 7 + offset, channel.bottom - 4), 1)
            for bolt_x in (channel.left + 6, channel.right - 6):
                pygame.draw.circle(self.screen, (116, 130, 151), (bolt_x, channel.top + 5), 2)

    def draw_boss_intro(self) -> None:
        total = 2.35
        # Cover the arena swap immediately, then uncover it during the final beat.
        fade = min(1.0, self.boss_intro_timer / 0.32)
        alpha = max(0, min(190, int(174 * fade)))
        if alpha:
            self.boss_intro_overlay.set_alpha(alpha)
            self.screen.blit(self.boss_intro_overlay, (0, 0))
        accent = THEMES[self.level_index]["accent"]
        scan_y = 270 + int(math.sin(self.time * 28.0) * 4)
        pygame.draw.line(self.screen, (24, 46, 66), (110, scan_y - 34), (WIDTH - 110, scan_y - 34), 1)
        pygame.draw.line(self.screen, accent, (110, scan_y), (WIDTH - 110, scan_y), 2)
        pygame.draw.line(self.screen, (24, 46, 66), (110, scan_y + 34), (WIDTH - 110, scan_y + 34), 1)
        if alpha > 24:
            draw_text(self.screen, self.font_xs, "CONTAINMENT LOCKDOWN",
                      accent, (WIDTH // 2, 220), center=True, shadow=False)
            draw_text(self.screen, self.font_l, localize(self.boss_intro_name),
                      WHITE, (WIDTH // 2, 278), center=True)
            draw_text(self.screen, self.font_xs, "BOSS SIGNATURE DETECTED // PREPARE FOR ENGAGEMENT",
                      MUTED, (WIDTH // 2, 334), center=True, shadow=False)

    def draw_sector_03_04_environment_blend(self) -> None:
        """Let the red city physically give way to the green industrial engine."""
        # A cached, world-anchored teal wash makes the right side change first.
        wash = getattr(self, "sector_03_04_wash", None)
        if wash is None:
            wash = pygame.Surface((2500, HEIGHT), pygame.SRCALPHA)
            for x in range(0, 2500, 10):
                p = x / 2499.0
                smooth = p * p * (3.0 - 2.0 * p)
                alpha = int(158 * smooth)
                pygame.draw.rect(wash, (3, 19, 25, alpha), (x, 0, 10, HEIGHT))
            self.sector_03_04_wash = wash
        self.screen.blit(wash, (3700 - int(self.camera_x), 0))

        def mix(a, b, amount):
            return tuple(int(a[i] + (b[i] - a[i]) * amount) for i in range(3))

        # New steelwork is anchored in world space and gradually changes from
        # the city's rust-red palette into the engine's muted green metal.
        for index, world_x in enumerate((4020, 4420, 4820, 5220, 5620, 6020)):
            sx = int(world_x - self.camera_x)
            if sx < -260 or sx > WIDTH + 260:
                continue
            p = max(0.0, min(1.0, (world_x - 3900) / 2050.0))
            p = p * p * (3.0 - 2.0 * p)
            beam = mix((65, 35, 43), (38, 91, 78), p)
            edge = mix((119, 56, 54), (79, 151, 116), p)
            top = 104 + (index % 3) * 25
            pygame.draw.rect(self.screen, (7, 15, 23), (sx - 22, top, 44, 355))
            pygame.draw.rect(self.screen, beam, (sx - 22, top, 44, 355), 3)
            pygame.draw.line(self.screen, edge, (sx - 17, top + 8), (sx - 17, 445), 2)
            pygame.draw.line(self.screen, beam, (sx - 180, top + 8), (sx + 180, top + 8), 9)
            pygame.draw.line(self.screen, edge, (sx - 180, top + 3), (sx + 180, top + 3), 2)
            pygame.draw.line(self.screen, beam, (sx - 170, 438), (sx + 170, top + 8), 5)
            pygame.draw.line(self.screen, beam, (sx + 170, 438), (sx - 170, top + 8), 5)
            for bolt_x in (-14, 14):
                pygame.draw.circle(self.screen, edge, (sx + bolt_x, top + 22), 3)

        # The first engine flywheels emerge behind the ruined skyline.
        for world_x, center_y, radius in ((5100, 250, 128), (5800, 220, 82)):
            sx = int(world_x - self.camera_x)
            if -radius - 20 < sx < WIDTH + radius + 20:
                p = max(0.0, min(1.0, (world_x - 3900) / 2050.0))
                ring = mix((95, 48, 49), (67, 133, 104), p)
                pygame.draw.circle(self.screen, (8, 20, 26), (sx, center_y), radius + 15)
                pygame.draw.circle(self.screen, ring, (sx, center_y), radius, 5)
                pygame.draw.circle(self.screen, (24, 52, 52), (sx, center_y), radius - 20, 3)
                pygame.draw.circle(self.screen, ring, (sx, center_y), 15, 4)
                if self.graphics_mode == "detail":
                    for spoke in range(8):
                        angle = spoke * math.tau / 8 + self.time * 0.08
                        ex = sx + int(math.cos(angle) * (radius - 17))
                        ey = center_y + int(math.sin(angle) * (radius - 17))
                        pygame.draw.line(self.screen, ring, (sx, center_y), (ex, ey), 4)

        for world_x in (4300, 4750, 5200, 5650, 6100):
            sx = int(world_x - self.camera_x)
            if -100 < sx < WIDTH + 100:
                p = max(0.0, min(1.0, (world_x - 3900) / 2050.0))
                pipe = mix((77, 43, 48), (45, 112, 91), p)
                pygame.draw.line(self.screen, (8, 19, 26), (sx, 42), (sx, 158), 13)
                pygame.draw.line(self.screen, pipe, (sx - 2, 42), (sx - 2, 158), 4)
                pygame.draw.circle(self.screen, pipe, (sx, 154), 9, 2)

    def draw_world(self) -> None:
        if self.is_awakening_sector():
            self.awakening_scene.draw(self.screen, self.player, self.camera_x, self.time,
                                      self.font_xs, self.font_s, localize)
            return
        theme = THEMES[self.level_index]
        accent, accent2 = theme["accent"], theme["accent2"]
        # The previous first-five backgrounds are the Performance scenes.
        # Detail mode gets five completely new visual compositions instead.
        detailed = self.graphics_mode == "detail"
        if self.level_index == 10:
            self.draw_background(theme)
        elif detailed and self.level_index >= 5:
            self.draw_background(theme)
        elif not detailed and self.level_index >= 5:
            self.draw_performance_background(theme)
        elif detailed and self.level_index < 5:
            self.draw_detailed_early_level_environment(theme)
        else:
            self.draw_level_environment(theme)
        if self.level_index in (1, 2):
            self.continuation_scene.graphics_mode = self.graphics_mode
            self.continuation_scene.draw(
                self.screen, self.level_index, self.camera_x, self.time,
                powered=(self.level_index == 2 or self.continuation_terminal_complete),
                player_screen=(int(self.player.x + self.player.w / 2 - self.camera_x),
                               int(self.player.y + self.player.h / 2 - self.camera_y)),
            )
        if self.level_index == 3:
            self.draw_sector_03_04_environment_blend()
        if self.level_index == 3:
            # THE HOLLOW ENGINE // an open maintenance shaft beneath the
            # temporary stepping tiles. Draw before platforms so the gap
            # remains visually deep while the tiles stay crisp in both modes.
            pit_left = int(7340 - self.camera_x)
            pit_right = int(8660 - self.camera_x)
            left = max(0, pit_left)
            right = min(WIDTH, pit_right)
            if right > left:
                pygame.draw.rect(self.screen, (2, 7, 14), (left, 475, right - left, HEIGHT - 475))
                pygame.draw.rect(self.screen, (4, 17, 25), (left, 500, right - left, 120))
                pygame.draw.line(self.screen, (24, 69, 68), (left, 476), (right, 476), 3)
                pygame.draw.line(self.screen, (43, 105, 87), (left, 612), (right, 612), 2)
                for world_x in range(7420, 8660, 190):
                    screen_x = int(world_x - self.camera_x)
                    if left - 20 <= screen_x <= right + 20:
                        pygame.draw.line(self.screen, (12, 37, 48),
                                         (screen_x, 486), (screen_x - 22, 612), 5)
                        pygame.draw.line(self.screen, (32, 77, 74),
                                         (screen_x + 5, 492), (screen_x - 17, 612), 1)
                for world_x in range(7460, 8660, 290):
                    screen_x = int(world_x - self.camera_x)
                    if left <= screen_x <= right:
                        pygame.draw.circle(self.screen, (91, 170, 106), (screen_x, 605), 3)
                        pygame.draw.circle(self.screen, (30, 76, 63), (screen_x, 605), 8, 1)

        if self.boss_arena_active:
            self.draw_boss_arena_environment(theme)

        # Signal glyphs are decorative and disabled in Performance mode.
        if detailed and self.level_index >= 5 and self.level_index not in (6, 7, 8, 9, 10):
            for i in range(7):
                wx = i * 560 + 180
                x = int(wx - self.camera_x * 0.55)
                if -80 < x < WIDTH + 80:
                    y = 100 + (i % 3) * 63
                    pygame.draw.circle(self.screen, (25, 43, 67), (x, y), 23, 1)
                    pygame.draw.line(self.screen, (26, 44, 70), (x - 31, y), (x + 31, y), 1)
                    pygame.draw.line(self.screen, (26, 44, 70), (x, y - 31), (x, y + 31), 1)

        if detailed and self.level_index != 10:
            self.draw_ambient_watcher(theme)

        if self.level_index == 10 and self.level.editor_materials:
            material_colors = {
                "grass": ((91, 139, 66), (133, 181, 83)),
                "dirt": ((105, 70, 43), (139, 96, 58)),
                "stone": ((91, 101, 103), (133, 143, 140)),
                "rock": ((61, 72, 76), (94, 106, 105)),
                "moss": ((54, 105, 67), (92, 145, 78)),
                "sand": ((183, 157, 97), (218, 192, 128)),
                "ice": ((106, 167, 190), (177, 220, 226)),
                "wood": ((105, 73, 45), (151, 105, 63)),
                "ground": ((93, 88, 72), (133, 125, 99)),
                "platform": ((87, 107, 91), (131, 151, 116)),
            }
            for platform in self.level.platforms:
                tx, ty = int(platform.x // 32), int(platform.y // 32)
                kind = self.level.editor_materials.get((tx, ty), "dirt")
                base, edge = material_colors.get(kind, material_colors["dirt"])
                px, py = int(platform.x - self.camera_x), int(platform.y - self.camera_y)
                if -32 < px < WIDTH and -32 < py < HEIGHT:
                    pygame.draw.rect(self.screen, base, (px, py, 32, 32))
                    pygame.draw.rect(self.screen, (39, 48, 39), (px, py, 32, 32), 1)
                    if kind == "grass":
                        pygame.draw.rect(self.screen, edge, (px, py, 32, 7))
                        pygame.draw.line(self.screen, (174, 202, 111), (px + 3, py + 2), (px + 12, py + 2), 1)
                    elif kind == "moss":
                        pygame.draw.rect(self.screen, edge, (px, py, 32, 5))
                        pygame.draw.circle(self.screen, (115, 163, 91), (px + 9, py + 9), 3)
                    else:
                        pygame.draw.line(self.screen, edge, (px + 4, py + 8), (px + 13, py + 5), 1)
                        pygame.draw.line(self.screen, (49, 54, 48), (px + 7, py + 20), (px + 18, py + 17), 1)
        else:
            for platform in self.level.platforms:
                if self.level_index in (1, 2):
                    self.continuation_scene.draw_platform(self.screen, platform, self.camera_x,
                                                          self.camera_y, self.level_index)
                else:
                    draw_platform(self.screen, platform, self.camera_x, accent,
                                  self.level_index, self.graphics_mode, self.camera_y)
        if self.level_index == 10:
            for kind, wx, wy in self.level.editor_decor:
                sx, sy = int(wx - self.camera_x), int(wy - self.camera_y)
                if sx < -80 or sx > WIDTH + 80 or sy < -100 or sy > HEIGHT + 40:
                    continue
                if kind == "tree":
                    pygame.draw.rect(self.screen, (91, 61, 39), (sx + 13, sy + 7, 7, 28))
                    pygame.draw.circle(self.screen, (35, 101, 58), (sx + 16, sy - 5), 22)
                    pygame.draw.circle(self.screen, (55, 132, 70), (sx + 5, sy + 2), 15)
                    pygame.draw.circle(self.screen, (71, 151, 77), (sx + 28, sy + 1), 14)
                elif kind == "mushroom":
                    pygame.draw.rect(self.screen, (225, 211, 177), (sx + 13, sy + 17, 6, 12))
                    pygame.draw.ellipse(self.screen, (190, 74, 65), (sx + 5, sy + 8, 22, 14))
                    pygame.draw.circle(self.screen, (250, 231, 196), (sx + 12, sy + 13), 2)
                elif kind == "flower":
                    pygame.draw.line(self.screen, (58, 119, 62), (sx + 16, sy + 12), (sx + 16, sy + 31), 2)
                    pygame.draw.circle(self.screen, (241, 195, 91), (sx + 16, sy + 9), 4)
                    for dx, dy in ((-5,0),(5,0),(0,-5),(0,5)):
                        pygame.draw.circle(self.screen, (239, 229, 199), (sx + 16 + dx, sy + 9 + dy), 3)
                elif kind == "crystal":
                    pygame.draw.polygon(self.screen, (98, 210, 216), [(sx+16,sy+3),(sx+25,sy+22),(sx+16,sy+29),(sx+8,sy+22)])
                    pygame.draw.line(self.screen, (190, 247, 235), (sx+16,sy+5), (sx+16,sy+24), 2)
                elif kind == "bush":
                    pygame.draw.circle(self.screen, (48, 119, 63), (sx+12,sy+18), 13)
                    pygame.draw.circle(self.screen, (65, 143, 72), (sx+25,sy+17), 12)
                elif kind == "roots":
                    pygame.draw.lines(self.screen, (94, 66, 43), False, [(sx+3,sy+4),(sx+12,sy+15),(sx+7,sy+30)], 4)
                elif kind == "pebble":
                    pygame.draw.ellipse(self.screen, (119, 126, 117), (sx+7,sy+18,18,10))
            if detailed and self.level_index == 8 and platform.h <= 24:
                # Exposed relay catwalks: industrial grating with warning lights.
                px = int(platform.x - self.camera_x)
                py = int(platform.y)
                if -platform.w < px < WIDTH:
                    pygame.draw.line(self.screen, (67, 126, 151),
                                     (px + 3, py + 1), (px + platform.w - 3, py + 1), 2)
                    for mark in range(max(1, platform.w // 34)):
                        mx = px + 12 + mark * 34
                        if mx < px + platform.w - 5:
                            pygame.draw.line(self.screen, (37, 76, 96),
                                             (mx, py + 5), (mx + 8, py + 5), 1)
                    beacon = int((self.time * 3 + platform.x * 0.01) % 2)
                    pygame.draw.circle(self.screen, (75, 185, 204) if beacon else (115, 91, 52),
                                       (px + 9, py + 5), 2)
            if detailed and self.level_index == 7 and platform.h <= 24:
                # Glass walkways: layered cyan edge and a restrained specular streak.
                px = int(platform.x - self.camera_x)
                py = int(platform.y)
                if -platform.w < px < WIDTH:
                    pygame.draw.line(self.screen, (113, 204, 235),
                                     (px + 3, py + 1), (px + platform.w - 3, py + 1), 2)
                    pygame.draw.line(self.screen, (35, 87, 119),
                                     (px + 8, py + platform.h - 1),
                                     (px + platform.w - 8, py + platform.h - 1), 2)
                    glint = int((self.time * 95 + platform.x * 0.37) % max(1, platform.w - 28))
                    pygame.draw.line(self.screen, (151, 225, 244),
                                     (px + 12 + glint, py + 4),
                                     (min(px + platform.w - 5, px + 38 + glint), py + 4), 1)
            if detailed and self.level_index == 6 and platform.h <= 24:
                # Living roots wrap the undersides of the garden's floating
                # walkways; small leaf fans make the platforms read as grown,
                # not as another set of metal slabs.
                px = int(platform.x - self.camera_x)
                py = int(platform.y)
                if -platform.w < px < WIDTH:
                    pygame.draw.line(self.screen, (42, 112, 79),
                                     (px + 12, py + platform.h),
                                     (px + 25, py + platform.h + 13), 3)
                    pygame.draw.line(self.screen, (42, 112, 79),
                                     (px + platform.w - 14, py + platform.h),
                                     (px + platform.w - 27, py + platform.h + 12), 3)
                    for leaf_x in (px + 18, px + platform.w - 18):
                        pygame.draw.ellipse(self.screen, (62, 163, 104),
                                            (leaf_x - 7, py - 8, 14, 7))
                        pygame.draw.ellipse(self.screen, (38, 113, 82),
                                            (leaf_x - 5, py + 4, 11, 6))
        self.draw_boss_arena_floor()
        for pad in self.level.launch_pads:
            px = int(pad.x - self.camera_x)
            pad_y = int(pad.y - self.camera_y)
            if -pad.w < px < WIDTH:
                pygame.draw.rect(self.screen, (9, 42, 54), (px, pad_y, pad.w, pad.h), border_radius=4)
                pygame.draw.rect(self.screen, (73, 237, 218), (px + 3, pad_y + 2, pad.w - 6, 3), border_radius=2)
                for stripe in range(px + 10, px + pad.w - 6, 16):
                    pygame.draw.line(self.screen, (38, 151, 158), (stripe, pad_y + 6),
                                     (stripe + 6, pad_y + 10), 2)
        for moving in self.level.moving_platforms:
            mx = int(moving.x - self.camera_x)
            my = int(moving.y - self.camera_y)
            if -moving.w < mx < WIDTH:
                pygame.draw.line(self.screen, accent2, (mx + 8, my + 7),
                                 (mx + moving.w - 8, my + 7), 2)
                pygame.draw.polygon(self.screen, accent2,
                                    [(mx + moving.w // 2 - 5, my - 4),
                                     (mx + moving.w // 2 + 5, my - 4),
                                     (mx + moving.w // 2, my + 2)])
        # Collapse bridges one segment at a time, then show a brief rebuilding
        # outline before the surface becomes solid again.
        for bridge in self.level.breakaway_platforms:
            bx = int(bridge.x - self.camera_x)
            if -bridge.w < bx < WIDTH:
                if bridge.state in ("ready", "warning"):
                    bridge_accent = (255, 170, 80) if bridge.state == "warning" else accent
                    draw_platform(self.screen, bridge, self.camera_x, bridge_accent,
                                  self.level_index, self.graphics_mode, self.camera_y)
                    if bridge.state == "warning":
                        pulse = 1 + int(2 * abs(math.sin(self.time * 18)))
                        pygame.draw.line(self.screen, (255, 186, 86),
                                         (bx + 5, bridge.y + 8 - self.camera_y), (bx + bridge.w - 5, bridge.y + 8 - self.camera_y), pulse)
                elif bridge.state == "broken":
                    pygame.draw.line(self.screen, (55, 67, 87), (bx + 8, bridge.y + 9 - self.camera_y),
                                     (bx + bridge.w - 8, bridge.y + 9 - self.camera_y), 1)
                    if int(self.time * 12) % 2 == 0:
                        pygame.draw.line(self.screen, (96, 124, 145),
                                         (bx + 12, bridge.y + 5 - self.camera_y), (bx + bridge.w - 12, bridge.y + 5 - self.camera_y), 1)
                else:
                    pygame.draw.rect(self.screen, (60, 122, 132),
                                     (bx, int(bridge.y - self.camera_y), bridge.w, bridge.h), 1, border_radius=3)

        for laser in self.level.lasers:
            lx = int(laser.x - self.camera_x)
            if -35 < lx < WIDTH + 35:
                top_y, bottom_y = int(laser.y - self.camera_y), int(laser.y + laser.h - self.camera_y)
                pygame.draw.rect(self.screen, (14, 22, 39), (lx - 7, top_y - 8, laser.w + 14, 16), border_radius=4)
                pygame.draw.rect(self.screen, (14, 22, 39), (lx - 7, bottom_y - 8, laser.w + 14, 16), border_radius=4)
                pygame.draw.circle(self.screen, (67, 88, 111), (lx + laser.w // 2, top_y), 5)
                pygame.draw.circle(self.screen, (67, 88, 111), (lx + laser.w // 2, bottom_y), 5)
                if laser.active:
                    if self.level_index == 9:
                        pygame.draw.line(self.screen, (66, 19, 27), (lx + laser.w // 2, top_y),
                                         (lx + laser.w // 2, bottom_y), 11)
                        pygame.draw.line(self.screen, (238, 53, 75), (lx + laser.w // 2, top_y),
                                         (lx + laser.w // 2, bottom_y), 4)
                        pygame.draw.line(self.screen, (255, 176, 151), (lx + laser.w // 2, top_y + 5),
                                         (lx + laser.w // 2, bottom_y - 5), 1)
                    else:
                        pygame.draw.line(self.screen, (74, 22, 54), (lx + laser.w // 2, top_y),
                                         (lx + laser.w // 2, bottom_y), 9)
                        pygame.draw.line(self.screen, (255, 63, 135), (lx + laser.w // 2, top_y),
                                         (lx + laser.w // 2, bottom_y), 3)
                        pygame.draw.line(self.screen, (255, 194, 220), (lx + laser.w // 2, top_y + 5),
                                         (lx + laser.w // 2, bottom_y - 5), 1)
                elif laser.state == "warning":
                    warning_color = ((255, 105, 83) if int(self.time * 14) % 2 else (112, 47, 55)) if self.level_index == 9 else ((255, 187, 85) if int(self.time * 12) % 2 else (150, 91, 67))
                    pygame.draw.line(self.screen, warning_color, (lx + laser.w // 2, top_y),
                                     (lx + laser.w // 2, bottom_y), 2)
                else:
                    pygame.draw.line(self.screen, (42, 83, 91), (lx + laser.w // 2, top_y),
                                     (lx + laser.w // 2, bottom_y), 1)

        for saw in self.level.saws:
            draw_saw_hazard(self.screen, saw, self.camera_x, self.time, accent,
                            detailed=detailed, camera_y=self.camera_y)
        for spike in self.level.spikes:
            draw_spikes(self.screen, spike, self.camera_x, accent2, self.camera_y)
        for cp in self.level.checkpoints:
            draw_checkpoint(self.screen, cp, self.camera_x, accent, self.time, self.camera_y)
        exit_color = accent
        if self.level.boss is not None and not self.level.boss.defeated:
            exit_color = (112, 65, 95)
        draw_exit(self.screen, self.level.exit_rect, self.camera_x, exit_color, self.time, self.camera_y)
        for coin in self.level.coins:
            draw_coin(self.screen, coin, self.camera_x, self.time, accent, self.camera_y)
        for cassette in self.level.cassettes:
            if not cassette["collected"]:
                self.draw_cassette_prop(
                    self.screen, int(cassette["x"] - self.camera_x), int(cassette["y"] - self.camera_y),
                    accent, 0.72, self.time)
        if self.healing_crystal is not None:
            self.healing_crystal.draw(self.screen, self.camera_x, self.camera_y)
        if self.level.coin_doubler is not None and not self.level.coin_doubler.collected:
            self.level.coin_doubler.draw(self.screen, self.camera_x, self.camera_y)
        for drone in self.level.drones:
            draw_drone(self.screen, drone, self.camera_x, accent2, self.camera_y)
        for seeker in self.level.seekers:
            draw_seeker(self.screen, seeker, self.camera_x, accent, self.camera_y)
        for spider in self.level.spiders:
            draw_spider(self.screen, spider, self.camera_x, accent2, self.camera_y)
        for turret in self.level.turrets:
            draw_turret(self.screen, turret, self.camera_x, accent, self.camera_y)
        for enemy_shot in self.level.enemy_shots:
            draw_projectile(self.screen, enemy_shot, self.camera_x, self.camera_y)
        for secret in self.level.secret_rooms:
            if abs(secret["rect"].centerx - self.player.x) < 180:
                draw_secret_marker(self.screen, secret, self.camera_x, self.time, accent2, self.camera_y)
        if self.level.boss is not None:
            draw_boss(self.screen, self.level.boss, self.camera_x, self.camera_y)
            for shot in self.level.boss.shots:
                draw_projectile(self.screen, shot, self.camera_x, self.camera_y)
        for shot in self.projectiles:
            draw_projectile(self.screen, shot, self.camera_x, self.camera_y)
        for particle in self.particles:
            particle.draw(self.screen, self.camera_x, self.camera_y)
        self.player.draw(self.screen, self.camera_x, self.camera_y)

        # Full-screen texture overlays are a Detail-only flourish. Performance
        # mode skips both full-canvas blits on desktop and in the browser.
        if sys.platform != "emscripten" and self.graphics_mode == "detail":
            self.screen.blit(self.surface_grain, (0, 0))
            self.screen.blit(self.vignette, (0, 0))
        if detailed:
            self.draw_ambient_overlay()

    def draw_hud(self) -> None:
        if self.is_awakening_sector():
            self.awakening_scene.draw_hud(self.screen, self.player.x,
                                          self.font_xs, self.font_s, localize)
            return
        theme = THEMES[self.level_index]
        # Top left label.
        pygame.draw.rect(self.screen, (7, 12, 27), (22, 18, 255, 76), border_radius=8)
        pygame.draw.rect(self.screen, (43, 71, 92), (22, 18, 255, 76), 1, border_radius=8)
        sector_label = f"SALVAGE ARENA // WAVE {self.arena_wave}" if self.is_arena_mode else f"SECTOR 0{self.level_index + 1}"
        level_label = "SCRAP YARD" if self.is_arena_mode else self.level.name
        draw_text(self.screen, self.font_xs, sector_label,
                  theme["accent"], (37, 29), shadow=False)
        draw_text(self.screen, self.font_s, level_label,
                  WHITE, (37, 51), shadow=False)
        if self.level_index == 0:
            draw_text(self.screen, self.font_xs, "TAB  MAP", theme["accent"], (WIDTH - 112, 84), shadow=False)
        draw_text(self.screen, self.font_xs, CHARACTERS[self.player.character_id]["name"],
                  CHARACTERS[self.player.character_id]["accent"], (WIDTH // 2, 76),
                  center=True, shadow=False)
        if self.level.wall_jump_enabled:
            draw_text(self.screen, self.font_xs, "WALL JUMP // PRESS SPACE BESIDE A WALL",
                      theme["accent2"], (WIDTH // 2, 96), center=True, shadow=False)

        # Energy count.
        pygame.draw.rect(self.screen, (7, 12, 27), (WIDTH - 235, 18, 213, 48), border_radius=8)
        pygame.draw.rect(self.screen, (43, 71, 92), (WIDTH - 235, 18, 213, 48), 1, border_radius=8)
        draw_glow(self.screen, WIDTH - 209, 42, YELLOW, 16)
        pygame.draw.polygon(self.screen, YELLOW,
                            [(WIDTH - 209, 32), (WIDTH - 199, 42),
                             (WIDTH - 209, 52), (WIDTH - 219, 42)])
        draw_text(self.screen, self.font_m, f"{self.total_coins:02d}",
                  WHITE, (WIDTH - 187, 28), shadow=False)
        draw_text(self.screen, self.font_xs, f"SCORE {self.score:06d}",
                  MUTED, (WIDTH - 110, 35), shadow=False)

        # Keep health above the bottom touch controls on phones.
        health_panel = pygame.Rect(22, 104, 190, 48)
        pygame.draw.rect(self.screen, (7, 12, 27), health_panel, border_radius=8)
        pygame.draw.rect(self.screen, (43, 71, 92), health_panel, 1, border_radius=8)
        draw_text(self.screen, self.font_xs, "LIVES", MUTED, (34, 119), shadow=False)
        for i in range(self.player.max_hp):
            x = 91 + i * 31
            color = PINK if i < self.player.hp else (53, 61, 83)
            pygame.draw.polygon(self.screen, color,
                                [(x, 130), (x + 9, 122), (x + 18, 130),
                                 (x + 9, 140)])

        if self.coin_multiplier_timer > 0:
            boost_label = self.font_xs.render(
                localize(f"COINS x2 // {self.coin_multiplier_timer:04.1f}S"), True, YELLOW)
            badge = pygame.Rect(WIDTH - 235, 76, 213, 25)
            pygame.draw.rect(self.screen, (36, 31, 22), badge, border_radius=6)
            pygame.draw.rect(self.screen, YELLOW, badge, 1, border_radius=6)
            self.screen.blit(boost_label, boost_label.get_rect(center=badge.center))

        # Character-specific ability status.
        cfg = CHARACTERS[self.player.character_id]
        if self.player.character_id == "runner":
            ability_ready = 1.0 - min(1.0, self.player.dash_cooldown / 0.72)
            ability_label = "DASH"
        elif self.player.character_id == "jumper":
            ability_ready = 1.0 if self.player.on_ground or self.player.jump_count < 2 else 0.0
            ability_label = "AIR JUMP"
        elif self.player.character_id == "shooter":
            ability_ready = 1.0 - min(1.0, self.player.shoot_cooldown / 1.3)
            ability_label = "PULSE"
        else:
            ability_ready = self.player.flight_fuel / self.player.flight_fuel_max
            ability_label = "FLIGHT"
        # Keep ability charge above the bottom-right mobile action buttons.
        ability_panel = pygame.Rect(WIDTH - 230, 104, 208, 48)
        pygame.draw.rect(self.screen, (7, 12, 27), ability_panel, border_radius=8)
        pygame.draw.rect(self.screen, (43, 71, 92), ability_panel, 1, border_radius=8)
        draw_text(self.screen, self.font_xs, ability_label, WHITE,
                  (WIDTH - 216, 111), shadow=False)
        charge_pct = int(max(0.0, min(1.0, ability_ready)) * 100)
        draw_text(self.screen, self.font_xs, f"{charge_pct}%", cfg["accent"],
                  (WIDTH - 36, 111), shadow=False)
        bar = pygame.Rect(WIDTH - 216, 132, 180, 9)
        pygame.draw.rect(self.screen, (29, 41, 62), bar, border_radius=5)
        if charge_pct > 0:
            pygame.draw.rect(self.screen, cfg["accent"],
                             (bar.x, bar.y, max(3, int(bar.w * ability_ready)), bar.h),
                             border_radius=5)

        boss = self.level.boss
        if boss is not None and boss.active and not boss.defeated:
            if boss.variant == "arena":
                boss_label = f"{boss.name} // WAVE {self.arena_wave}"
            elif self.player.character_id == "flyer" and boss.name == "THE CORE":
                boss_label = "THE CORE // 18 SHOTS"
            elif self.player.character_id == "shooter" and boss.name == "THE CORE":
                boss_label = "THE CORE // 36 SHOTS"
            else:
                boss_label = f"{boss.name} // {boss.hp:02d} HP"
            draw_text(self.screen, self.font_xs, boss_label, (255, 111, 139),
                      (WIDTH // 2, 12), center=True, shadow=False)
            boss_bar = pygame.Rect(WIDTH // 2 - 190, 29, 380, 13)
            pygame.draw.rect(self.screen, (29, 17, 35), boss_bar, border_radius=6)
            pygame.draw.rect(self.screen, (111, 48, 81), boss_bar, 1, border_radius=6)
            fill_w = int((boss_bar.w - 4) * (boss.hp / boss.max_hp))
            if fill_w > 0:
                pygame.draw.rect(self.screen, (255, 67, 119),
                                 (boss_bar.x + 2, boss_bar.y + 2, fill_w, boss_bar.h - 4),
                                 border_radius=5)
            draw_text(self.screen, self.font_xs, f"{boss.hp:02d} / {boss.max_hp:02d}",
                      WHITE, (WIDTH // 2, 48), center=True, shadow=False)

        if self.notice_timer > 0:
            alpha = min(255, int(255 * min(1.0, self.notice_timer * 2)))
            note = self.font_s.render(localize(self.notice), True, theme["accent"])
            note.set_alpha(alpha)
            self.screen.blit(note, note.get_rect(center=(WIDTH // 2, 110)))

        if self.level_banner > 0:
            k = min(1.0, self.level_banner / 0.6)
            self.level_banner_surface.fill((4, 8, 22, int(150 * k)))
            self.screen.blit(self.level_banner_surface, (0, 190))
            main = self.font_l.render(localize(self.level.name), True, WHITE)
            sub = self.font_xs.render(localize(self.level.subtitle), True, theme["accent"])
            main.set_alpha(int(255 * k))
            sub.set_alpha(int(255 * k))
            self.screen.blit(main, main.get_rect(center=(WIDTH // 2, 225)))
            self.screen.blit(sub, sub.get_rect(center=(WIDTH // 2, 267)))

    def draw_sector_map(self) -> None:
        """Full-screen schematic of the current OXYGEN sector, opened with TAB."""
        veil = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        veil.fill((3, 7, 19, 238))
        self.screen.blit(veil, (0, 0))
        theme = THEMES[self.level_index]
        accent, accent2 = theme["accent"], theme["accent2"]
        draw_text(self.screen, self.font_l, "SECTOR MAP", WHITE,
                  (WIDTH // 2, 48), center=True, shadow=False)
        draw_text(self.screen, self.font_xs, f"{self.map_control_hint()}  CLOSE MAP",
                  MUTED, (WIDTH // 2, 91), center=True, shadow=False)
        map_rect = pygame.Rect(54, 145, WIDTH - 108, 330)
        pygame.draw.rect(self.screen, (7, 17, 34), map_rect, border_radius=12)
        pygame.draw.rect(self.screen, (49, 79, 103), map_rect, 1, border_radius=12)
        scale_x = map_rect.w / max(1, self.level.width)
        floor_min, floor_max = -360.0, 760.0
        scale_y = (map_rect.h - 56) / (floor_max - floor_min)
        def point(wx: float, wy: float) -> tuple[int, int]:
            return (map_rect.x + int(wx * scale_x),
                    map_rect.y + 28 + int((wy - floor_min) * scale_y))
        player_room = None
        for i, room in enumerate(self.level.rooms):
            rx, rw, _top, _floor, label = room
            if rx <= self.player.x <= rx + rw:
                player_room = i
            x0 = map_rect.x + int(rx * scale_x)
            x1 = map_rect.x + int((rx + rw) * scale_x)
            band = pygame.Rect(x0, map_rect.y + 16, max(2, x1 - x0), map_rect.h - 32)
            fill = (20, 49, 65) if i == player_room else ((12, 30, 48) if i % 2 == 0 else (10, 24, 41))
            pygame.draw.rect(self.screen, fill, band)
            pygame.draw.line(self.screen, (39, 64, 83), (x0, band.top), (x0, band.bottom), 1)
            label_color = accent if i == player_room else (126, 151, 174)
            label_surface = self.font_xs.render(label, True, label_color)
            if label_surface.get_width() > max(25, band.w - 8):
                label_surface = pygame.transform.smoothscale(label_surface, (max(25, band.w - 8), label_surface.get_height()))
            self.screen.blit(label_surface, (x0 + 4, map_rect.y + 2))
        for platform in self.level.platforms:
            x0, y0 = point(platform.x, platform.y)
            x1, _ = point(platform.x + platform.w, platform.y)
            pygame.draw.line(self.screen, (112, 147, 163), (x0, y0), (x1, y0), max(2, min(5, platform.h // 24)))
        for moving in self.level.moving_platforms:
            x0, y0 = point(moving.x, moving.y)
            x1, _ = point(moving.x + moving.w, moving.y)
            pygame.draw.line(self.screen, accent2, (x0, y0), (x1, y0), 4)
        for cp in self.level.checkpoints:
            cx, cy = point(cp.x, cp.y)
            pygame.draw.circle(self.screen, (120, 224, 153), (cx, cy), 5)
        for secret in self.level.secret_rooms:
            if not secret["found"]:
                sx, sy = point(secret["rect"].centerx, secret["rect"].centery)
                pygame.draw.circle(self.screen, (205, 130, 255), (sx, sy), 4, 1)
        for enemy in self.level.drones + self.level.seekers + self.level.spiders + self.level.turrets:
            if getattr(enemy, "alive", True):
                ex, ey = point(enemy.x, enemy.y)
                pygame.draw.circle(self.screen, (255, 112, 130), (ex, ey), 3)
        px, py = point(self.player.x + self.player.w / 2, self.player.y + self.player.h / 2)
        pygame.draw.circle(self.screen, (255, 229, 126), (px, py), 7)
        pygame.draw.circle(self.screen, WHITE, (px, py), 3)
        legend_y = 515
        legend = [((255, 229, 126), "YOU"), ((120, 224, 153), "CHECKPOINT"),
                  ((205, 130, 255), "SECRET"), ((255, 112, 130), "HOSTILE"),
                  (accent2, "MOVING PLATFORM")]
        x = 105
        for color, label in legend:
            pygame.draw.circle(self.screen, color, (x, legend_y + 7), 5)
            draw_text(self.screen, self.font_xs, label, WHITE, (x + 12, legend_y), shadow=False)
            x += 185
        draw_text(self.screen, self.font_s,
                  f"COINS  {sum(not coin.collected for coin in self.level.coins)}   //   SECRETS  {self.level_secrets}/{len(self.level.secret_rooms)}",
                  accent, (WIDTH // 2, 566), center=True, shadow=False)
        draw_text(self.screen, self.font_xs,
                  "THE MAP SHOWS THE WHOLE SECTOR; EXPLORE SIDE ROUTES TO FIND HIDDEN ROOMS.",
                  MUTED, (WIDTH // 2, 594), center=True, shadow=False)

    def draw_button(self, text: str, y: int, selected: bool = False,
                    width: int = 290) -> None:
        rect = pygame.Rect(WIDTH // 2 - width // 2, y, width, 52)
        fill = (20, 48, 63) if selected else (11, 21, 40)
        border = CYAN if selected else (52, 75, 99)
        pygame.draw.rect(self.screen, fill, rect, border_radius=8)
        pygame.draw.rect(self.screen, border, rect, 2 if selected else 1, border_radius=8)
        if selected:
            pygame.draw.line(self.screen, CYAN, (rect.x + 18, y + 26),
                             (rect.x + 29, y + 26), 3)
        draw_text(self.screen, self.font_m, text,
                  WHITE if selected else MUTED, (WIDTH // 2, y + 26), center=True, shadow=False)

    def draw_button_at(self, text: str, rect: pygame.Rect, selected: bool = False) -> None:
        fill = (20, 48, 63) if selected else (11, 21, 40)
        border = CYAN if selected else (52, 75, 99)
        pygame.draw.rect(self.screen, fill, rect, border_radius=8)
        pygame.draw.rect(self.screen, border, rect, 2 if selected else 1, border_radius=8)
        draw_text(self.screen, self.font_s, text, WHITE if selected else MUTED,
                  rect.center, center=True, shadow=False)

    def draw_menu(self) -> None:
        self.draw_background(THEMES[0], 0)
        for r in (195, 150, 110):
            pygame.draw.circle(self.screen, (23, 65, 84), (WIDTH // 2, 145), r, 2)
        draw_text(self.screen, self.font_xs, "A SMALL GAME ABOUT A WORLD RUNNING OUT OF AIR",
                  CYAN, (WIDTH // 2, 42), center=True, shadow=False)
        language_rect = pygame.Rect(870, 23, 205, 38)
        pygame.draw.rect(self.screen, (9, 25, 42), language_rect, border_radius=7)
        pygame.draw.rect(self.screen, CYAN if self.language == "ru" else (52, 76, 98), language_rect, 1, border_radius=7)
        language_label = "ЯЗЫК: РУССКИЙ" if self.language == "ru" else "LANGUAGE: ENGLISH"
        draw_text(self.screen, self.font_xs, language_label, CYAN, language_rect.center, center=True, shadow=False)
        # Keep the editor entry in the central menu column so it remains
        # visible on narrow mobile browser viewports as well as desktop.
        editor_rect = pygame.Rect(325, 475, 450, 42)
        self.draw_button_at("РЕДАКТОР УРОВНЕЙ" if self.language == "ru" else "LEVEL EDITOR", editor_rect, False)
        title = self.font_title.render("OXYGEN", True, WHITE)
        rect = title.get_rect(center=(WIDTH // 2, 125))
        echo = self.font_title.render("OXYGEN", True, PINK)
        self.screen.blit(echo, (rect.x + 1, rect.y + 1))
        self.screen.blit(title, rect)
        draw_text(self.screen, self.font_s, "BREATHE. CLIMB. SURVIVE.",
                  MUTED, (WIDTH // 2, 188), center=True, shadow=False)
        draw_text(self.screen, self.font_m, f"COINS  {self.total_coins:04d}",
                  YELLOW, (WIDTH // 2, 230), center=True, shadow=False)
        buttons = ["START GAME", "SAFEHOUSE", "LEVEL SELECT", "PERSONNEL", "ACHIEVEMENTS"]
        for i, label in enumerate(buttons):
            if i == 4:
                rect = pygame.Rect(325, 360, 450, 42)
            else:
                col, row = i % 2, i // 2
                rect = pygame.Rect(95 + col * 460, 260 + row * 50, 450, 42)
            self.draw_button_at(localize(label), rect, self.menu_selection == i)
        self.draw_button_at(localize("GRAPHICS SETTINGS"), pygame.Rect(325, 420, 450, 42),
                            self.menu_selection == 5)
        selected_cfg = CHARACTERS[self.character_id]
        draw_text(self.screen, self.font_xs,
                  f"CURRENT RUNNER: {selected_cfg['name']}  //  {selected_cfg['ability']}",
                  selected_cfg["accent"], (WIDTH // 2, 556), center=True, shadow=False)
        draw_text(self.screen, self.font_xs, localize("F11 FULLSCREEN   F3 FPS"),
                  (80, 102, 130), (WIDTH // 2, 584), center=True, shadow=False)
        draw_text(self.screen, self.font_xs, localize("CHOOSE YOUR OPERATIVE // 10 SECTORS"),
                  (80, 102, 130), (WIDTH // 2, 607), center=True, shadow=False)
    def draw_graphics_settings(self) -> None:
        self.draw_background(THEMES[0], 0)
        draw_text(self.screen, self.font_l, localize("GRAPHICS SETTINGS"), WHITE,
                  (WIDTH // 2, 105), center=True)
        draw_text(self.screen, self.font_xs, localize("CHOOSE HOW OXYGEN SHOULD LOOK AND RUN"),
                  CYAN, (WIDTH // 2, 145), center=True, shadow=False)
        options = (
            ("performance", "PERFORMANCE", "LIGHT BACKGROUND",
             "SIMPLE PLATFORM MATERIALS", "FEWER DECORATIVE EFFECTS"),
            ("detail", "DETAIL", "FULL SECTOR BACKDROPS",
             "UNIQUE THEMATIC PLATFORMS", "AMBIENT SCENE DETAILS"),
        )
        for index, (mode, title, line1, line2, line3) in enumerate(options):
            rect = pygame.Rect(125 + index * 440, 220, 410, 220)
            selected = self.graphics_mode == mode
            focused = self.settings_selection == index
            fill = (13, 43, 57) if selected else ((13, 30, 49) if focused else (7, 17, 32))
            border = CYAN if selected or focused else (45, 70, 91)
            pygame.draw.rect(self.screen, fill, rect, border_radius=12)
            pygame.draw.rect(self.screen, border, rect, 3 if selected else 1, border_radius=12)
            if selected:
                pygame.draw.circle(self.screen, CYAN, (rect.right - 27, rect.y + 27), 8)
                pygame.draw.circle(self.screen, (4, 13, 25), (rect.right - 27, rect.y + 27), 3)
            draw_text(self.screen, self.font_m, localize(title),
                      WHITE if selected or focused else MUTED,
                      (rect.centerx, rect.y + 48), center=True, shadow=False)
            draw_text(self.screen, self.font_xs, localize(line1), CYAN if selected else MUTED,
                      (rect.centerx, rect.y + 105), center=True, shadow=False)
            draw_text(self.screen, self.font_xs, localize(line2), MUTED,
                      (rect.centerx, rect.y + 137), center=True, shadow=False)
            draw_text(self.screen, self.font_xs, localize(line3), MUTED,
                      (rect.centerx, rect.y + 169), center=True, shadow=False)
            if selected:
                draw_text(self.screen, self.font_xs, localize("ACTIVE"),
                          YELLOW, (rect.centerx, rect.y + 198), center=True, shadow=False)
        back_rect = pygame.Rect(WIDTH // 2 - 145, 510, 290, 48)
        self.draw_button_at(localize("BACK"), back_rect, self.settings_selection == 2)
        hint = "LEFT / RIGHT: SWITCH MODE  //  UP / DOWN: SELECT  //  ESC: BACK"
        draw_text(self.screen, self.font_xs, localize(hint), MUTED,
                  (WIDTH // 2, 590), center=True, shadow=False)

    def draw_character_select(self) -> None:
        self.draw_background(THEMES[1], 1)
        draw_text(self.screen, self.font_xs, "FOUR SIGNALS. FOUR WAYS TO SURVIVE.",
                  CYAN, (WIDTH // 2, 78), center=True, shadow=False)
        draw_text(self.screen, self.font_l, "CHOOSE YOUR RUNNER", WHITE,
                  (WIDTH // 2, 119), center=True)
        for i, character_id in enumerate(CHARACTER_IDS):
            cfg = CHARACTERS[character_id]
            rect = pygame.Rect(48 + i * 250, 160, 230, 350)
            selected = i == self.character_select_selection
            unlocked = self.character_is_unlocked(character_id)
            fill = (17, 35, 55) if selected else (9, 17, 34)
            pygame.draw.rect(self.screen, fill, rect, border_radius=14)
            pygame.draw.rect(self.screen, cfg["accent"] if unlocked else (65, 75, 91),
                             rect, 3 if selected else 1, border_radius=14)
            cx, cy = rect.centerx, 238
            if unlocked:
                draw_glow(self.screen, cx, cy, cfg["accent"], 42 if selected else 30)
            pygame.draw.ellipse(self.screen, (4, 9, 22), (cx - 25, cy - 30, 50, 63))
            pygame.draw.rect(self.screen, (20, 37, 57), (cx - 22, cy - 31, 44, 48), border_radius=13)
            pygame.draw.rect(self.screen, cfg["accent"] if unlocked else MUTED,
                             (cx - 22, cy - 31, 44, 48), 2, border_radius=13)
            pygame.draw.rect(self.screen, (4, 11, 25), (cx - 15, cy - 13, 30, 10), border_radius=4)
            pygame.draw.line(self.screen, cfg["accent2"], (cx - 9, cy - 8), (cx + 9, cy - 8), 3)
            if character_id == "jumper":
                pygame.draw.arc(self.screen, cfg["accent2"], (cx - 37, cy - 50, 74, 37), 0.2, 2.9, 3)
                pygame.draw.arc(self.screen, cfg["accent"], (cx - 37, cy - 50, 74, 37), 3.4, 6.0, 3)
            elif character_id in ("shooter", "flyer"):
                pygame.draw.rect(self.screen, (55, 65, 81), (cx + 13, cy + 5, 26, 9), border_radius=3)
                pygame.draw.rect(self.screen, cfg["accent"], (cx + 33, cy + 7, 7, 4))
                if character_id == "flyer":
                    pygame.draw.polygon(self.screen, cfg["accent2"],
                                        [(cx - 20, cy + 7), (cx - 54, cy - 18), (cx - 13, cy + 25)])
                    pygame.draw.polygon(self.screen, cfg["accent2"],
                                        [(cx + 20, cy + 7), (cx + 54, cy - 18), (cx + 13, cy + 25)])
            else:
                pygame.draw.polygon(self.screen, cfg["accent2"],
                                    [(cx - 17, cy + 16), (cx + 17, cy + 15),
                                     (cx + 31, cy + 29), (cx - 4, cy + 25)])
            draw_text(self.screen, self.font_m, cfg["name"], WHITE,
                      (cx, 313), center=True)
            draw_text(self.screen, self.font_xs, cfg["role"], cfg["accent"] if unlocked else MUTED,
                      (cx, 339), center=True, shadow=False)
            draw_text(self.screen, self.font_s, cfg["ability"], cfg["accent2"],
                      (cx, 374), center=True, shadow=False)
            descriptions = {
                "runner": ("Air dash through", "danger and enemies."),
                "jumper": ("Jump again while", "you are in the air."),
                "shooter": ("Two shots per mob.", "1.3 sec cooldown."),
                "flyer": ("Fly with Space.", "One-shot mobs, 0.5s."),
            }
            for line_i, line in enumerate(descriptions[character_id]):
                draw_text(self.screen, self.font_xs, line, MUTED,
                          (cx, 407 + line_i * 19), center=True, shadow=False)
            badge_text = ("EQUIPPED" if i == self.character_index else "AVAILABLE") if unlocked else "LOCKED // CLEAR 5 + BOSS"
            badge_color = cfg["accent"] if unlocked and (selected or i == self.character_index) else MUTED
            draw_text(self.screen, self.font_xs, badge_text, badge_color,
                      (cx, 475), center=True, shadow=False)
        self.draw_button("BACK TO PERSONNEL", 526, False, width=340)
        draw_text(self.screen, self.font_xs,
                  "LEFT / RIGHT TO PREVIEW   ENTER TO EQUIP   CLICK A CHARACTER",
                  MUTED, (WIDTH // 2, 590), center=True, shadow=False)

    def draw_level_select(self) -> None:
        safe_index = min(self.level_select_selection, len(THEMES) - 1)
        theme = THEMES[safe_index]
        self.draw_background(theme, safe_index)
        draw_text(self.screen, self.font_xs, "CLEAR A SECTOR TO OPEN THE NEXT  //  TEST MAP 11 ALWAYS AVAILABLE",
                  theme["accent"], (WIDTH // 2, 78), center=True, shadow=False)
        draw_text(self.screen, self.font_l, "LEVEL SELECT", WHITE,
                  (WIDTH // 2, 118), center=True)
        for i, data in enumerate(LEVELS):
            unlocked = self.level_is_unlocked(i)
            col, row = i % 3, i // 3
            rect = pygame.Rect(45 + col * 350, 180 + row * 62, 320, 48)
            if i == 10:
                label = "11  //  TEST MAP" if unlocked else "LOCKED  //  11"
            else:
                label = f"{i + 1:02d}  //  {data['name']}" if unlocked else f"LOCKED  //  {i + 1:02d}"
            self.draw_button_at(label, rect, self.level_select_selection == i)
        self.draw_button("BACK TO MENU", 510, False, width=290)
        if self.menu_notice_timer > 0:
            draw_text(self.screen, self.font_xs, self.menu_notice, YELLOW,
                      (WIDTH // 2, 568), center=True, shadow=False)
        draw_text(self.screen, self.font_xs, "UP / DOWN TO SELECT     ENTER TO DEPLOY     ESC TO RETURN",
                  MUTED, (WIDTH // 2, 594), center=True, shadow=False)

    def draw_skills(self) -> None:
        self.draw_background(THEMES[5], 5)
        draw_text(self.screen, self.font_xs, f"AVAILABLE CURRENCY  //  {self.total_coins:04d} COINS",
                  YELLOW, (WIDTH // 2, 85), center=True, shadow=False)
        draw_text(self.screen, self.font_l, "SKILL TREE", WHITE, (WIDTH // 2, 135), center=True)
        for i, (skill_id, title, cost, desc) in enumerate(SKILL_NODES):
            col, row = i % 2, i // 2
            rect = pygame.Rect(145 + col * 405, 210 + row * 125, 365, 105)
            owned = bool(self.save_data["skills"].get(skill_id))
            selected = self.skill_selection == i
            pygame.draw.rect(self.screen, (16, 32, 52) if selected else (8, 18, 34), rect, border_radius=10)
            pygame.draw.rect(self.screen, CYAN if selected else (52, 75, 99), rect, 2 if selected else 1, border_radius=10)
            draw_text(self.screen, self.font_m, title, WHITE, (rect.x + 18, rect.y + 13), shadow=False)
            draw_text(self.screen, self.font_xs, "UNLOCKED" if owned else f"COST  {cost} COINS",
                      CYAN if owned else YELLOW, (rect.x + 18, rect.y + 47), shadow=False)
            draw_text(self.screen, self.font_xs, desc, MUTED, (rect.x + 18, rect.y + 77), shadow=False)
        back = pygame.Rect(WIDTH // 2 - 145, 490, 290, 48)
        self.draw_button_at("BACK TO PERSONNEL", back, self.skill_selection == len(SKILL_NODES))
        if self.menu_notice_timer > 0:
            draw_text(self.screen, self.font_xs, self.menu_notice, YELLOW,
                      (WIDTH // 2, 558), center=True, shadow=False)
        draw_text(self.screen, self.font_xs, "UP / DOWN + ENTER TO UNLOCK  //  ESC TO PERSONNEL",
                  MUTED, (WIDTH // 2, 594), center=True, shadow=False)

    def draw_achievements(self) -> None:
        self.draw_background(THEMES[9], 9)
        unlocked = set(self.save_data["achievements"])

        # Keep the complete panel inside the safe vertical area on short/mobile viewports.
        draw_text(self.screen, self.font_l, "ACHIEVEMENTS", WHITE,
                  (WIDTH // 2, 48), center=True)
        draw_text(self.screen, self.font_xs, f"UNLOCKED  //  {len(unlocked)} / {len(ACHIEVEMENTS)}",
                  THEMES[9]["accent"], (WIDTH // 2, 82), center=True, shadow=False)

        visible = ACHIEVEMENTS[self.achievement_scroll:self.achievement_scroll + 7]
        for i, (achievement_id, title, desc) in enumerate(visible):
            y = 108 + i * 42
            is_unlocked = achievement_id in unlocked
            rect = pygame.Rect(170, y, 760, 37)
            pygame.draw.rect(self.screen, (16, 38, 50) if is_unlocked else (8, 17, 32), rect, border_radius=7)
            pygame.draw.rect(self.screen, CYAN if is_unlocked else (43, 57, 78), rect, 1, border_radius=7)
            draw_text(self.screen, self.font_s, ("◆  " if is_unlocked else "◇  ") + title,
                      CYAN if is_unlocked else MUTED, (rect.x + 16, rect.y + 3), shadow=False)
            draw_text(self.screen, self.font_xs, desc, MUTED, (rect.x + 360, rect.y + 10), shadow=False)
            reward_state = "PAID" if achievement_id in self.save_data.get("achievement_rewards", []) else "+5 COINS"
            draw_text(self.screen, self.font_xs, reward_state, YELLOW if is_unlocked else MUTED,
                      (rect.right - 72, rect.y + 10), shadow=False)

        self.draw_button("BACK TO MENU", 420, False, width=290)
        draw_text(self.screen, self.font_xs, "MOUSE WHEEL / UP / DOWN TO SCROLL  //  ESC TO RETURN",
                  MUTED, (WIDTH // 2, 500), center=True, shadow=False)

    def draw_safehouse(self) -> None:
        theme = THEMES[5]
        self.draw_background(theme, 5)
        pygame.draw.rect(self.screen, (6, 15, 29), (25, 72, 1050, 465), border_radius=20)
        pygame.draw.rect(self.screen, (47, 89, 116), (25, 72, 1050, 465), 2, border_radius=20)
        pygame.draw.rect(self.screen, (13, 29, 47), (40, 500, 1020, 38), border_radius=6)
        pygame.draw.line(self.screen, (54, 119, 144), (40, 500), (1060, 500), 3)
        # Compact maintenance lift route: all steps stay left of the MOD BAY.
        for platform in self.safehouse_world.solids[3:7]:
            r = platform.copy()
            pygame.draw.rect(self.screen, (13, 34, 54), r, border_radius=4)
            pygame.draw.line(self.screen, CYAN_DARK, (r.left + 4, r.top), (r.right - 4, r.top), 3)
            for bolt_x in range(r.left + 12, r.right - 8, 34):
                pygame.draw.circle(self.screen, (71, 125, 148), (bolt_x, r.top + 7), 2)
        for x in (120, 400, 690, 970):
            pygame.draw.line(self.screen, (30, 69, 94), (x, 125), (x, 458), 2)
            pygame.draw.circle(self.screen, (58, 160, 173), (x, 130), 5)
        # Purifier is mounted high on its own service deck, with a clear walkable landing.
        pygame.draw.rect(self.screen, (12, 31, 49), (462, 82, 166, 105), border_radius=14)
        pygame.draw.rect(self.screen, CYAN_DARK, (462, 82, 166, 105), 2, border_radius=14)
        draw_glow(self.screen, 545, 128, CYAN, 42)
        pygame.draw.circle(self.screen, (10, 36, 56), (545, 128), 37)
        pygame.draw.circle(self.screen, CYAN, (545, 128), 30, 3)
        pygame.draw.arc(self.screen, WHITE, (519, 102, 52, 52), self.time * 0.7, self.time * 0.7 + 4.2, 3)
        pygame.draw.rect(self.screen, (6, 19, 34), (492, 166, 106, 12), border_radius=5)
        charge = int(self.save_data.get("filter_charge", 0))
        pygame.draw.rect(self.screen, (34, 58, 76), (499, 169, 92, 6), border_radius=3)
        if charge:
            pygame.draw.rect(self.screen, CYAN, (499, 169, int(92 * charge / 100), 6), border_radius=3)
        filter_status = "BUFFER READY // +1 HP NEXT RUN" if self.save_data.get("filter_boost") else f"CHARGE {charge}% // 8 COINS = +25%"
        draw_text(self.screen, self.font_xs, "OXYGEN FILTER", CYAN,
                  (545, 202), center=True, shadow=False)
        draw_text(self.screen, self.font_xs, filter_status, MUTED,
                  (545, 218), center=True, shadow=False)
        # Airlock stands alone for now; the shelter crew has been temporarily removed.
        gate_x = self.hub_gate_x
        draw_glow(self.screen, gate_x, 450, CYAN, 38)
        pygame.draw.rect(self.screen, (8, 23, 39), (gate_x - 33, 365, 66, 135), border_radius=10)
        pygame.draw.rect(self.screen, CYAN_DARK, (gate_x - 33, 365, 66, 135), 2, border_radius=10)
        pygame.draw.rect(self.screen, (14, 50, 67), (gate_x - 22, 382, 44, 118), border_radius=7)
        pygame.draw.line(self.screen, CYAN, (gate_x - 14, 402), (gate_x + 14, 402), 2)
        draw_text(self.screen, self.font_xs, "AIRLOCK", CYAN, (gate_x, 480), center=True, shadow=False)
        # Overhead power conduit and three soft-flickering utility lamps.
        pygame.draw.line(self.screen, (28, 66, 89), (72, 144), (1028, 144), 5)
        pygame.draw.line(self.screen, (65, 111, 129), (72, 149), (1028, 149), 1)
        lights_restored = self.save_data.get("safehouse_lighting_upgraded", False)
        lamp_positions = (185, 735, 930, 350, 845) if lights_restored else (185, 735, 930)
        for lamp_index, lamp_x in enumerate(lamp_positions):
            pulse = 0.72 + 0.28 * math.sin(self.time * 1.7 + lamp_index * 1.9)
            brightness = 1.28 if lights_restored else 1.0
            lamp_color = (min(255, int((66 + 38 * pulse) * brightness)),
                          min(255, int((148 + 70 * pulse) * brightness)),
                          min(255, int((166 + 60 * pulse) * brightness)))
            draw_glow(self.screen, lamp_x, 168, lamp_color, int((18 + 9 * pulse) * brightness))
            pygame.draw.line(self.screen, (62, 93, 112), (lamp_x, 145), (lamp_x, 158), 3)
            pygame.draw.rect(self.screen, (28, 59, 75), (lamp_x - 10, 157, 20, 8), border_radius=3)
            pygame.draw.circle(self.screen, lamp_color, (lamp_x, 166), 4)
        # Ventilation fan slowly turns above the crew's living area.
        pygame.draw.circle(self.screen, (30, 61, 79), (330, 205), 24, 4)
        for blade in range(4):
            angle = self.time * 1.15 + blade * math.pi / 2
            end = (330 + int(math.cos(angle) * 19), 205 + int(math.sin(angle) * 19))
            pygame.draw.line(self.screen, (83, 133, 151), (330, 205), end, 5)
        pygame.draw.circle(self.screen, CYAN_DARK, (330, 205), 5)
        # Bunk and lockers: the shelter should look inhabited, not like a lobby.
        pygame.draw.rect(self.screen, (16, 34, 51), (145, 425, 100, 63), border_radius=7)
        pygame.draw.rect(self.screen, (71, 104, 122), (145, 425, 100, 63), 2, border_radius=7)
        pygame.draw.rect(self.screen, (81, 114, 129), (153, 432, 83, 14), border_radius=5)
        pygame.draw.rect(self.screen, (31, 55, 72), (152, 450, 85, 31), border_radius=4)
        pygame.draw.line(self.screen, (91, 132, 146), (153, 484), (239, 484), 4)
        for locker_x in (300, 345):
            pygame.draw.rect(self.screen, (15, 31, 49), (locker_x, 410, 34, 88), border_radius=4)
            pygame.draw.rect(self.screen, (53, 92, 113), (locker_x, 410, 34, 88), 1, border_radius=4)
            pygame.draw.line(self.screen, (84, 130, 145), (locker_x + 7, 436), (locker_x + 27, 436), 2)
            pygame.draw.circle(self.screen, YELLOW, (locker_x + 27, 450), 2)
        # Radio receiver scans for a carrier in the background.
        radio_pulse = 0.5 + 0.5 * math.sin(self.time * 3.1)
        pygame.draw.rect(self.screen, (7, 19, 32), (805, 286, 112, 70), border_radius=7)
        pygame.draw.rect(self.screen, (57, 100, 122), (805, 286, 112, 70), 2, border_radius=7)
        pygame.draw.rect(self.screen, (2, 10, 20), (816, 298, 70, 34), border_radius=3)
        for bar in range(7):
            h = 4 + int((3 + 5 * radio_pulse) * abs(math.sin(self.time * 2.0 + bar)))
            pygame.draw.line(self.screen, CYAN, (823 + bar * 8, 325), (823 + bar * 8, 325 - h), 2)
        pygame.draw.circle(self.screen, (int(70 + radio_pulse * 120), 220, 180), (899, 307), 4)
        draw_text(self.screen, self.font_xs, "RADIO // SCAN", MUTED, (861, 365), center=True, shadow=False)
        # 167 access panel, sealed until the end-of-campaign transmission.
        pygame.draw.rect(self.screen, (5, 17, 31), (378, 365, 64, 135), border_radius=8)
        door_color = (92, 220, 199) if self.save_data.get("secret_167_unlocked", False) else (73, 92, 111)
        pygame.draw.rect(self.screen, door_color, (378, 365, 64, 135), 2, border_radius=8)
        pygame.draw.rect(self.screen, (14, 39, 54), (387, 377, 46, 123), border_radius=5)
        pygame.draw.circle(self.screen, door_color, (427, 438), 3)
        draw_text(self.screen, self.font_xs,
                  "167 // OPEN" if self.save_data.get("secret_167_unlocked", False) else "167 // SEALED",
                  door_color, (410, 480), center=True, shadow=False)
        # Physical EXP cassette deck. Its transport controls are real; sound is added later.
        pygame.draw.rect(self.screen, (10, 24, 39), (610, 422, 92, 78), border_radius=8)
        pygame.draw.rect(self.screen, (59, 105, 125), (610, 422, 92, 78), 2, border_radius=8)
        pygame.draw.rect(self.screen, (2, 10, 20), (620, 431, 72, 34), border_radius=4)
        pygame.draw.circle(self.screen, CYAN, (629, 448), 3)
        pygame.draw.circle(self.screen, YELLOW if self.cassette_playing else MUTED, (684, 448), 3)
        pygame.draw.line(self.screen, (72, 120, 140), (625, 472), (687, 472), 2)
        draw_text(self.screen, self.font_xs, "EXP TAPE DECK", CYAN, (656, 487), center=True, shadow=False)
        # Small dust motes in the utility lights; no per-frame random allocation.
        for mote in range(18):
            mx = 55 + int((mote * 67 + self.time * (9 + mote % 4)) % 980)
            my = 235 + int((mote * 43 + math.sin(self.time * 0.55 + mote) * 12) % 220)
            pygame.draw.circle(self.screen, (66, 101, 121), (mx, my), 1)
        # Ability module station remains on the far right.
        draw_glow(self.screen, self.hub_armory_x, 447, (255, 190, 90), 34)
        pygame.draw.rect(self.screen, (14, 28, 45), (self.hub_armory_x - 38, 395, 76, 103), border_radius=9)
        pygame.draw.rect(self.screen, (255, 190, 90), (self.hub_armory_x - 38, 395, 76, 103), 2, border_radius=9)
        pygame.draw.rect(self.screen, (4, 14, 27), (self.hub_armory_x - 27, 410, 54, 48), border_radius=4)
        pygame.draw.line(self.screen, (255, 190, 90), (self.hub_armory_x - 17, 425), (self.hub_armory_x + 17, 425), 3)
        pygame.draw.line(self.screen, (255, 190, 90), (self.hub_armory_x - 17, 438), (self.hub_armory_x + 17, 438), 3)
        draw_text(self.screen, self.font_xs, "MOD BAY", YELLOW, (self.hub_armory_x, 480), center=True, shadow=False)
        self.player.draw(self.screen, 0)
        for shot in self.projectiles:
            draw_projectile(self.screen, shot, 0)
        for particle in self.particles:
            particle.draw(self.screen, 0)
        draw_text(self.screen, self.font_l, "OXYGEN // SAFEHOUSE", WHITE, (WIDTH // 2, 48), center=True)
        draw_text(self.screen, self.font_xs, "MOVE  //  JUMP  //  CHARACTER ABILITIES WORK HERE  //  E TO INTERACT",
                  CYAN, (WIDTH // 2, 92), center=True, shadow=False)
        if self.safehouse_interaction_hint:
            draw_text(self.screen, self.font_s, self.safehouse_interaction_hint, YELLOW,
                      (self.player.x + self.player.w // 2, max(145, self.player.y - 24)), center=True, shadow=False)
        draw_text(self.screen, self.font_xs, f"WALLET  {self.total_coins:04d} COINS",
                  YELLOW, (WIDTH - 130, 585), center=True, shadow=False)
        draw_text(self.screen, self.font_xs, "AIRLOCK // DEPLOY", MUTED,
                  (95, 585), center=True, shadow=False)
        draw_text(self.screen, self.font_xs,
                  f"EXP ARCHIVE  //  {len(self.collected_cassette_ids())}/10",
                  THEMES[5]["accent"], (WIDTH // 2, 585), center=True, shadow=False)
        if self.menu_notice_timer > 0:
            draw_text(self.screen, self.font_xs, self.menu_notice, YELLOW,
                      (WIDTH // 2, 552), center=True, shadow=False)

    def draw_cassette_prop(self, surface: pygame.Surface, x: int, y: int,
                           accent: tuple[int, int, int], scale: float = 1.0,
                           animation_time: float = 0.0) -> None:
        width, height = max(18, int(48 * scale)), max(14, int(32 * scale))
        left, top = x - width // 2, y - height // 2
        radius = max(2, int(5 * scale))
        pygame.draw.rect(surface, (1, 7, 15),
                         (left - 2, top - 2, width + 4, height + 4), border_radius=radius)
        pygame.draw.rect(surface, (29, 43, 57), (left, top, width, height), border_radius=radius)
        pygame.draw.rect(surface, (93, 118, 133), (left, top, width, height), 1, border_radius=radius)
        pygame.draw.rect(surface, accent,
                         (left + int(5 * scale), top + int(4 * scale),
                          max(4, width - int(10 * scale)), max(3, int(6 * scale))),
                         border_radius=2)
        reel_y = top + int(height * 0.66)
        reel_radius = max(3, int(6 * scale))
        for reel_x in (left + int(width * 0.31), left + int(width * 0.69)):
            pygame.draw.circle(surface, (4, 12, 21), (reel_x, reel_y), reel_radius)
            pygame.draw.circle(surface, (122, 145, 156), (reel_x, reel_y), max(2, reel_radius - 2), 1)
            angle = animation_time * (5.0 if self.cassette_playing else 0.45)
            spoke_x = reel_x + int(math.cos(angle) * max(1, reel_radius - 2))
            spoke_y = reel_y + int(math.sin(angle) * max(1, reel_radius - 2))
            pygame.draw.line(surface, accent, (reel_x, reel_y), (spoke_x, spoke_y), 1)
        pygame.draw.line(surface, (151, 169, 177),
                         (left + int(width * 0.37), top + int(height * 0.69)),
                         (left + int(width * 0.63), top + int(height * 0.69)), 1)

    def draw_radio_console(self) -> None:
        self.screen.blit(self.radio_overlay, (0, 0))

        panel = pygame.Rect(145, 170, 810, 365)
        pygame.draw.rect(self.screen, (5, 17, 31), panel, border_radius=14)
        pygame.draw.rect(self.screen, (72, 135, 156), panel, 2, border_radius=14)
        pygame.draw.rect(self.screen, (11, 32, 49), (panel.x + 20, panel.y + 18, panel.w - 40, 60),
                         border_radius=8)
        draw_text(self.screen, self.font_m, "RADIO // MANUAL TUNER", WHITE,
                  (WIDTH // 2, panel.y + 31), center=True, shadow=False)
        draw_text(self.screen, self.font_xs,
                  f"CHANNEL  {self.radio_selection + 1:02d}  /  {len(RADIO_TRANSMISSIONS):02d}",
                  CYAN, (WIDTH // 2, panel.y + 58), center=True, shadow=False)

        spectrum = pygame.Rect(panel.x + 55, panel.y + 96, panel.w - 110, 64)
        pygame.draw.rect(self.screen, (2, 9, 20), spectrum, border_radius=6)
        pygame.draw.rect(self.screen, (37, 79, 101), spectrum, 1, border_radius=6)
        mid_y = spectrum.centery + 10
        pygame.draw.line(self.screen, (34, 76, 96), (spectrum.x + 12, mid_y),
                         (spectrum.right - 12, mid_y), 1)
        for bar in range(54):
            phase = self.time * (1.8 + (self.radio_selection % 3) * 0.24) + bar * 0.61
            carrier = math.sin(bar * 0.17 + self.radio_selection * 1.7)
            height = 5 + int((9 + 13 * abs(carrier)) * abs(math.sin(phase + carrier)))
            bx = spectrum.x + 16 + bar * (spectrum.w - 32) // 54
            pygame.draw.line(self.screen, CYAN if bar % 5 else (129, 208, 221),
                             (bx, mid_y), (bx, mid_y - height), 2)

        source, message = RADIO_TRANSMISSIONS[self.radio_selection].split(" // ", 1)
        draw_text(self.screen, self.font_xs, source, THEMES[5]["accent"],
                  (WIDTH // 2, 345), center=True, shadow=False)
        draw_text(self.screen, self.font_s, message, WHITE,
                  (WIDTH // 2, 374), center=True, shadow=False)
        draw_text(self.screen, self.font_xs, "A / LEFT", MUTED,
                  (panel.x + 155, 405), center=True, shadow=False)
        draw_text(self.screen, self.font_m, "◀", CYAN,
                  (panel.x + 155, 438), center=True, shadow=False)
        draw_text(self.screen, self.font_xs, "D / RIGHT", MUTED,
                  (panel.right - 155, 405), center=True, shadow=False)
        draw_text(self.screen, self.font_m, "▶", CYAN,
                  (panel.right - 155, 438), center=True, shadow=False)
        status = "CHANNEL STORED" if self.radio_confirm_timer > 0 else "ENTER // STORE FREQUENCY"
        draw_text(self.screen, self.font_xs, status,
                  YELLOW if self.radio_confirm_timer > 0 else MUTED,
                  (WIDTH // 2, 435), center=True, shadow=False)
        close_rect = pygame.Rect(150, 475, 800, 55)
        pygame.draw.rect(self.screen, (13, 35, 52), close_rect, border_radius=8)
        pygame.draw.rect(self.screen, (53, 92, 117), close_rect, 1, border_radius=8)
        draw_text(self.screen, self.font_xs, "ESC // RETURN TO SAFEHOUSE",
                  MUTED, (WIDTH // 2, 493), center=True, shadow=False)

    def draw_cassette_deck(self) -> None:
        self.draw_background(THEMES[5], 5)
        self.screen.fill((4, 9, 20), special_flags=pygame.BLEND_RGBA_MULT)
        tapes = self.collected_cassette_ids()
        selected_id = tapes[self.cassette_selection] if tapes else None
        draw_text(self.screen, self.font_l, "EXP // CASSETTE ARCHIVE", WHITE,
                  (WIDTH // 2, 58), center=True)
        draw_text(self.screen, self.font_xs, "RECOVERED MEDIA // PERSONAL ARCHIVE NODE",
                  CYAN, (WIDTH // 2, 101), center=True, shadow=False)
        for index in range(10):
            col, row = index % 5, index // 5
            rect = pygame.Rect(65 + col * 198, 145 + row * 112, 184, 94)
            collected = str(index) in tapes
            selected = str(index) == selected_id
            pygame.draw.rect(self.screen, (20, 43, 59) if selected else (9, 22, 39),
                             rect, border_radius=8)
            pygame.draw.rect(self.screen, CYAN if selected else (52, 82, 104),
                             rect, 2 if selected else 1, border_radius=8)
            if collected:
                self.draw_cassette_prop(self.screen, rect.x + 42, rect.centery,
                                        THEMES[index]["accent"], 0.76, self.time)
                title, state, color = f"EXP // {index + 1:02d}", "RECOVERED", WHITE
            else:
                pygame.draw.rect(self.screen, (22, 31, 43),
                                 (rect.x + 17, rect.y + 24, 50, 42), border_radius=5)
                pygame.draw.line(self.screen, (57, 67, 83), (rect.x + 23, rect.y + 36),
                                 (rect.x + 61, rect.y + 36), 2)
                title, state, color = f"EXP // {index + 1:02d}", "NO SIGNAL", MUTED
            draw_text(self.screen, self.font_s, title, color, (rect.x + 78, rect.y + 23), shadow=False)
            draw_text(self.screen, self.font_xs, state, CYAN if collected else MUTED,
                      (rect.x + 78, rect.y + 54), shadow=False)
        deck = pygame.Rect(250, 386, 600, 150)
        pygame.draw.rect(self.screen, (7, 18, 31), deck, border_radius=12)
        pygame.draw.rect(self.screen, (67, 111, 132), deck, 2, border_radius=12)
        pygame.draw.rect(self.screen, (2, 8, 16), (deck.x + 22, deck.y + 20, 238, 110), border_radius=8)
        if selected_id is not None:
            self.draw_cassette_prop(self.screen, deck.x + 141, deck.y + 75,
                                    THEMES[int(selected_id)]["accent"], 2.45, self.time)
            draw_text(self.screen, self.font_m, f"EXP // {int(selected_id) + 1:02d}",
                      WHITE, (deck.x + 320, deck.y + 44), shadow=False)
            status = ("DECK MOTOR RUNNING // AUDIO NOT INSTALLED"
                      if self.cassette_playing else "CASSETTE READY // SELECT PLAY")
            draw_text(self.screen, self.font_xs, status,
                      CYAN if self.cassette_playing else MUTED,
                      (deck.x + 320, deck.y + 83), shadow=False)
            draw_text(self.screen, self.font_s,
                      "STOP DECK" if self.cassette_playing else "START DECK",
                      YELLOW, (deck.x + 320, deck.y + 108), shadow=False)
        else:
            draw_text(self.screen, self.font_m, "NO EXP TAPES FOUND", WHITE,
                      (deck.x + 300, deck.y + 55), center=True)
            draw_text(self.screen, self.font_xs, "SEARCH THE TEN CAMPAIGN SECTORS",
                      MUTED, (deck.x + 300, deck.y + 88), center=True, shadow=False)
        draw_text(self.screen, self.font_xs,
                  f"ARCHIVE // {len(tapes):02d} OF 10 RECOVERED",
                  CYAN, (WIDTH // 2, 563), center=True, shadow=False)
        draw_text(self.screen, self.font_xs,
                  "LEFT / RIGHT: SELECT TAPE  //  ENTER: START / STOP  //  ESC: SAFEHOUSE",
                  MUTED, (WIDTH // 2, 595), center=True, shadow=False)

    def draw_secret_room_167(self) -> None:
        self.screen.fill((2, 5, 15))
        for x in range(45, WIDTH, 85):
            pygame.draw.line(self.screen, (13, 29, 43), (x, 40), (x, HEIGHT - 42), 1)
        for y in range(50, HEIGHT, 54):
            pygame.draw.line(self.screen, (10, 24, 38), (35, y), (WIDTH - 35, y), 1)
        for rack_x in (72, 150, 872, 950):
            pygame.draw.rect(self.screen, (8, 19, 32), (rack_x, 124, 52, 374), border_radius=5)
            pygame.draw.rect(self.screen, (44, 83, 103), (rack_x, 124, 52, 374), 1, border_radius=5)
            for shelf_y in range(145, 475, 42):
                pygame.draw.line(self.screen, (41, 77, 96), (rack_x + 8, shelf_y),
                                 (rack_x + 44, shelf_y), 2)
                led = (80, 218, 190) if (shelf_y // 42 + rack_x) % 3 else (255, 176, 84)
                pygame.draw.circle(self.screen, led, (rack_x + 14, shelf_y - 8), 2)
        draw_glow(self.screen, WIDTH // 2, 244, (58, 202, 190), 85)
        pygame.draw.rect(self.screen, (5, 15, 28), (260, 120, 580, 290), border_radius=12)
        pygame.draw.rect(self.screen, (65, 137, 151), (260, 120, 580, 290), 2, border_radius=12)
        pygame.draw.rect(self.screen, (1, 8, 16), (286, 148, 528, 218), border_radius=7)
        pulse = 0.72 + 0.28 * math.sin(self.time * 2.4)
        signal_color = (int(45 + 40 * pulse), int(220 + 28 * pulse), int(182 + 35 * pulse))
        pygame.draw.rect(self.screen, (12, 42, 50), (310, 170, 480, 174), 1, border_radius=4)
        draw_text(self.screen, self.font_l, "ROOM 167", signal_color, (WIDTH // 2, 203), center=True)
        logs = (
            "LOG 01 // THE SIGNAL ARRIVED 167 SECONDS BEFORE THE FIRST FAILURE.",
            "LOG 02 // THE SHELTER WAS BUILT AROUND THIS ROOM.",
            "LOG 03 // IF YOU FOUND THIS, THE ARCHIVE FOUND YOU FIRST.",
        )
        draw_text(self.screen, self.font_s, logs[self.secret_167_page], WHITE,
                  (WIDTH // 2, 277), center=True, shadow=False)
        found = self.collected_cassette_ids()
        for index in range(10):
            col, row = index % 5, index // 5
            self.draw_cassette_prop(
                self.screen, 330 + col * 88, 390 + row * 42,
                THEMES[index]["accent"] if str(index) in found else (42, 54, 69),
                0.52, self.time)
        draw_text(self.screen, self.font_xs, f"ARCHIVE FRAGMENTS // {len(found)}/10",
                  CYAN, (WIDTH // 2, 490), center=True, shadow=False)
        draw_text(self.screen, self.font_xs,
                  "LEFT / RIGHT OR ENTER: CYCLE LOG  //  E / ESC: RETURN TO SAFEHOUSE",
                  MUTED, (WIDTH // 2, 585), center=True, shadow=False)

    def draw_167_signal_event(self) -> None:
        elapsed = self.safehouse_event_elapsed
        self.screen.fill((1, 3, 10))
        if elapsed < 1.35:
            draw_text(self.screen, self.font_l, "POWER FAILURE", (174, 194, 207),
                      (WIDTH // 2, HEIGHT // 2), center=True)
            draw_text(self.screen, self.font_xs, "SAFEHOUSE GRID // OFFLINE",
                      MUTED, (WIDTH // 2, HEIGHT // 2 + 44), center=True, shadow=False)
        elif elapsed < 3.7:
            draw_text(self.screen, self.font_m, "RADIO // UNKNOWN CARRIER",
                      (156, 220, 205), (WIDTH // 2, 238), center=True)
            wave_y = 315
            for index in range(49):
                wave_x = 250 + index * 12
                wave_h = int(7 + 22 * abs(math.sin(index * 0.57 + elapsed * 7.0))
                             * (0.45 + 0.55 * abs(math.sin(index * 0.13 + elapsed))))
                pygame.draw.line(self.screen, CYAN, (wave_x, wave_y - wave_h),
                                 (wave_x, wave_y + wave_h), 2)
            draw_text(self.screen, self.font_xs, "UNKNOWN RECORDING // 00:00:17",
                      WHITE, (WIDTH // 2, 368), center=True, shadow=False)
        else:
            flicker = int(32 * abs(math.sin(elapsed * 23.0)))
            signal = (max(25, 54 + flicker), min(255, 220 + flicker), min(255, 195 + flicker))
            pygame.draw.rect(self.screen, (1, 12, 21), (220, 165, 660, 270), border_radius=12)
            pygame.draw.rect(self.screen, signal, (220, 165, 660, 270), 2, border_radius=12)
            pygame.draw.rect(self.screen, (4, 25, 34), (246, 190, 608, 220), border_radius=7)
            for scan_y in range(198, 405, 8):
                pygame.draw.line(self.screen, (13, 47, 55), (253, scan_y), (847, scan_y), 1)
            draw_text(self.screen, self.font_s, "INCOMING TRANSMISSION // NODE 167",
                      signal, (WIDTH // 2, 244), center=True, shadow=False)
            draw_text(self.screen, self.font_l, "167 SIGNAL DETECTED",
                      WHITE, (WIDTH // 2, 302), center=True)
            draw_text(self.screen, self.font_xs, "ARCHIVE LOCK // RELEASED",
                      CYAN, (WIDTH // 2, 365), center=True, shadow=False)

    def draw_safehouse_dialog(self) -> None:
        if self.safehouse_dialog_npc is None:
            return
        quest = QUESTS[self.safehouse_dialog_npc]
        idx = self.safehouse_dialog_npc
        lines = [
            "The perimeter sentries are still active. If we leave them running, they will find this place.",
            "Power cells are scattered through the ruins. Every charge buys us another hour of clean air.",
            "There are rooms hidden behind the walls. Most people walk past them. I don't.",
        ]
        claimed = quest["id"] in self.save_data.get("quest_claimed", [])
        active = quest["id"] in self.save_data.get("quest_active", [])
        progress = self.quest_progress(quest)
        if claimed:
            action_label = "CONTRACT COMPLETE"
        elif not active:
            action_label = "ACCEPT CONTRACT"
        elif progress >= quest["target"]:
            action_label = f"CLAIM REWARD  //  +{quest['reward']} COINS"
        else:
            action_label = "CONTRACT ACTIVE  //  KEEP WORKING"
        overlay = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        overlay.fill((1, 4, 13, 175))
        self.screen.blit(overlay, (0, 0))
        panel = pygame.Rect(150, 310, 800, 245)
        pygame.draw.rect(self.screen, (8, 20, 37), panel, border_radius=14)
        pygame.draw.rect(self.screen, THEMES[5]["accent"], panel, 2, border_radius=14)
        draw_text(self.screen, self.font_l, quest["npc"], WHITE, (panel.x + 28, panel.y + 35), shadow=False)
        draw_text(self.screen, self.font_xs, quest["role"], CYAN, (panel.x + 30, panel.y + 73), shadow=False)
        draw_text(self.screen, self.font_s, lines[idx], (205, 218, 232),
                  (panel.x + 30, panel.y + 112), shadow=False)
        status = (f"{quest['title']}  //  {progress}/{quest['target']}  //  REWARD {quest['reward']} COINS"
                  if not claimed else "THIS CONTRACT HAS ALREADY BEEN COMPLETED")
        draw_text(self.screen, self.font_xs, status, YELLOW, (panel.x + 30, panel.y + 150), shadow=False)
        action_rect = pygame.Rect(panel.x + 30, panel.bottom - 58, 440, 42)
        close_rect = pygame.Rect(panel.right - 190, panel.bottom - 58, 160, 42)
        self.draw_button_at(action_label, action_rect, self.safehouse_dialog_selection == 0)
        self.draw_button_at("LEAVE", close_rect, self.safehouse_dialog_selection == 1)
        draw_text(self.screen, self.font_xs, "LEFT / RIGHT TO SELECT  //  ENTER TO CONFIRM  //  ESC CLOSE",
                  MUTED, (WIDTH // 2, 588), center=True, shadow=False)

    def draw_ability_mods(self) -> None:
        self.draw_background(THEMES[2], 2)
        draw_text(self.screen, self.font_l, "ABILITY MODS", WHITE, (WIDTH // 2, 68), center=True)
        draw_text(self.screen, self.font_xs, "CHOOSE AN OPERATIVE // REVIEW THEIR INSTALLED MODULES",
                  THEMES[2]["accent"], (WIDTH // 2, 108), center=True, shadow=False)
        draw_text(self.screen, self.font_xs, f"WALLET  //  {self.total_coins:04d} COINS",
                  YELLOW, (WIDTH // 2, 584), center=True, shadow=False)
        for i, cid in enumerate(CHARACTER_IDS):
            cfg = CHARACTERS[cid]
            owned = set(self.save_data.get("character_mods", {}).get(cid, []))
            unlocked = self.character_is_unlocked(cid)
            rect = pygame.Rect(42 + i * 255, 132, 244, 82)
            selected = i == self.mods_character_index
            pygame.draw.rect(self.screen, (16, 38, 55) if selected else (7, 17, 33), rect, border_radius=9)
            pygame.draw.rect(self.screen, cfg["accent"] if selected else (45, 68, 91), rect,
                             2 if selected else 1, border_radius=9)
            pygame.draw.circle(self.screen, cfg["accent"] if unlocked else MUTED,
                               (rect.x + 29, rect.centery), 12, 3)
            draw_text(self.screen, self.font_s, cfg["name"], WHITE if unlocked else MUTED,
                      (rect.x + 52, rect.y + 12), shadow=False)
            draw_text(self.screen, self.font_xs,
                      f"{len(owned)} / {len(ABILITY_MODS[cid])} MODULES" if unlocked else "LOCKED",
                      cfg["accent"] if unlocked else MUTED, (rect.x + 52, rect.y + 43), shadow=False)
        cid = CHARACTER_IDS[self.mods_character_index]
        cfg = CHARACTERS[cid]
        mods = ABILITY_MODS[cid]
        owned = set(self.save_data.get("character_mods", {}).get(cid, []))
        draw_text(self.screen, self.font_m, f"{cfg['name']}  //  {cfg['ability']}", cfg["accent"],
                  (WIDTH // 2, 250), center=True, shadow=False)
        draw_text(self.screen, self.font_xs, cfg["description"], MUTED,
                  (WIDTH // 2, 277), center=True, shadow=False)
        for i, (mod_id, title, cost, desc) in enumerate(mods):
            y = 300 + i * 105
            rect = pygame.Rect(150, y, 800, 88)
            selected = self.mods_selection == i
            unlocked = mod_id in owned
            pygame.draw.rect(self.screen, (17, 39, 56) if selected else (8, 18, 34), rect, border_radius=10)
            pygame.draw.rect(self.screen, cfg["accent"] if selected else (53, 76, 99), rect,
                             2 if selected else 1, border_radius=10)
            pygame.draw.circle(self.screen, cfg["accent"] if unlocked else (67, 82, 101),
                               (rect.x + 34, rect.centery), 13, 3)
            if unlocked:
                pygame.draw.circle(self.screen, cfg["accent"], (rect.x + 34, rect.centery), 6)
            draw_text(self.screen, self.font_m, title, WHITE, (rect.x + 63, rect.y + 12), shadow=False)
            draw_text(self.screen, self.font_xs, desc, MUTED, (rect.x + 63, rect.y + 49), shadow=False)
            status = "INSTALLED" if unlocked else (f"COST  {cost} COINS" if self.character_is_unlocked(cid) else "LOCKED // CLEAR SECTOR 05")
            draw_text(self.screen, self.font_xs, status, CYAN if unlocked else YELLOW,
                      (rect.right - 170, rect.y + 35), shadow=False)
        back_rect = pygame.Rect(WIDTH // 2 - 170, 525, 340, 44)
        self.draw_button_at("BACK TO SAFEHOUSE", back_rect, self.mods_selection == 2)
        if self.menu_notice_timer > 0:
            draw_text(self.screen, self.font_xs, self.menu_notice, YELLOW,
                      (WIDTH // 2, 490), center=True, shadow=False)
        draw_text(self.screen, self.font_xs, "LEFT / RIGHT: OPERATIVE  //  UP / DOWN: MODULE  //  ENTER: INSTALL",
                  MUTED, (WIDTH // 2, 610), center=True, shadow=False)

    def draw_next_sector_preview_04(self) -> None:
        """Illustrated preview card for the next environment."""
        panel = pygame.Rect(165, 410, 790, 116)
        pygame.draw.rect(self.screen, (5, 15, 25), panel, border_radius=8)
        pygame.draw.rect(self.screen, (44, 103, 91), panel, 2, border_radius=8)
        art = pygame.Rect(panel.x + 8, panel.y + 8, 250, 100)
        pygame.draw.rect(self.screen, (5, 22, 28), art, border_radius=5)
        for band, color in enumerate(((7, 25, 31), (9, 31, 36), (12, 39, 40))):
            pygame.draw.rect(self.screen, color, (art.x, art.y + band * 34, art.w, 34))
        cx, cy = art.x + 150, art.y + 51
        pygame.draw.circle(self.screen, (18, 43, 43), (cx, cy), 42)
        pygame.draw.circle(self.screen, (63, 133, 102), (cx, cy), 34, 4)
        pygame.draw.circle(self.screen, (32, 78, 68), (cx, cy), 18, 3)
        for angle in range(0, 360, 45):
            rad = math.radians(angle)
            ex = cx + int(math.cos(rad) * 29)
            ey = cy + int(math.sin(rad) * 29)
            pygame.draw.line(self.screen, (68, 133, 101), (cx, cy), (ex, ey), 3)
        for px in (art.x + 18, art.right - 20):
            pygame.draw.rect(self.screen, (18, 48, 48), (px - 6, art.y + 12, 12, 78))
            pygame.draw.line(self.screen, (75, 143, 109), (px, art.y + 12), (px, art.y + 90), 2)
        draw_text(self.screen, self.font_xs, "NEXT ENVIRONMENT", (89, 183, 143),
                  (art.right + 22, panel.y + 27), shadow=False)
        draw_text(self.screen, self.font_m, "THE HOLLOW ENGINE", WHITE,
                  (art.right + 22, panel.y + 53), shadow=False)
        draw_text(self.screen, self.font_xs, "SOMETHING IS STILL BREATHING",
                  (151, 177, 171), (art.right + 22, panel.y + 82), shadow=False)

    def draw_level_result(self) -> None:
        self.draw_background(THEMES[self.level_index], self.level_index)
        grade = self.last_rating.get("grade", "B")
        if self.level_index == 10:
            grade_color = {"S": YELLOW, "A": CYAN, "B": (180, 190, 210), "C": PINK}.get(grade, WHITE)
            draw_text(self.screen, self.font_l, "TEST MAP CLEARED", WHITE,
                      (WIDTH // 2, 105), center=True)
            draw_glow(self.screen, WIDTH // 2, 250, grade_color, 90)
            draw_text(self.screen, self.font_xl, grade, grade_color,
                      (WIDTH // 2, 240), center=True)
            draw_text(self.screen, self.font_m, self.level.name, WHITE,
                      (WIDTH // 2, 335), center=True)
            draw_text(self.screen, self.font_xs, "CAMPAIGN PROGRESS WAS NOT CHANGED",
                      CYAN, (WIDTH // 2, 405), center=True, shadow=False)
            self.draw_button("BACK TO LEVEL SELECT", 530, True, width=340)
            draw_text(self.screen, self.font_xs, "ENTER TO RETURN",
                      MUTED, (WIDTH // 2, 594), center=True, shadow=False)
            return
        grade_color = {"S": YELLOW, "A": CYAN, "B": (180, 190, 210), "C": PINK}.get(grade, WHITE)
        if self.level_index == 2 and self.pending_next_level == 3:
            draw_text(self.screen, self.font_l, "SECTOR CLEARED", WHITE,
                      (WIDTH // 2, 62), center=True)
            draw_glow(self.screen, WIDTH // 2, 158, grade_color, 70)
            draw_text(self.screen, self.font_xl, grade, grade_color,
                      (WIDTH // 2, 150), center=True)
            draw_text(self.screen, self.font_m, self.level.name, WHITE,
                      (WIDTH // 2, 235), center=True)
            info = [
                f"TIME  {self.last_rating.get('time', 0):.1f}s",
                f"DEATHS  {self.last_rating.get('deaths', 0)}",
                f"COINS  {self.last_rating.get('coins', 0)}",
                f"SECRETS  {self.last_rating.get('secrets', 0)}",
            ]
            for i, item in enumerate(info):
                draw_text(self.screen, self.font_xs, item, MUTED,
                          (WIDTH // 2, 282 + i * 24), center=True, shadow=False)
            self.draw_next_sector_preview_04()
            self.draw_button("CONTINUE", 548, True, width=290)
            draw_text(self.screen, self.font_xs, "ENTER TO ENTER THE NEXT SECTOR",
                      MUTED, (WIDTH // 2, 610), center=True, shadow=False)
            return

        draw_text(self.screen, self.font_l, "SECTOR CLEARED", WHITE, (WIDTH // 2, 105), center=True)
        draw_glow(self.screen, WIDTH // 2, 260, grade_color, 95)
        draw_text(self.screen, self.font_xl, grade, grade_color, (WIDTH // 2, 250), center=True)
        draw_text(self.screen, self.font_m, self.level.name, WHITE, (WIDTH // 2, 335), center=True)
        info = [
            f"TIME  {self.last_rating.get('time', 0):.1f}s",
            f"DEATHS  {self.last_rating.get('deaths', 0)}",
            f"COINS  {self.last_rating.get('coins', 0)}",
            f"SECRETS  {self.last_rating.get('secrets', 0)}",
        ]
        for i, item in enumerate(info):
            draw_text(self.screen, self.font_s, item, MUTED,
                      (WIDTH // 2, 385 + i * 25), center=True, shadow=False)
        next_text = (f"NEXT  //  {LEVELS[self.pending_next_level]['name']}"
                     if self.pending_next_level is not None else "CAMPAIGN COMPLETE  //  RETURN TO MAIN MENU")
        draw_text(self.screen, self.font_xs, next_text, CYAN,
                  (WIDTH // 2, 500), center=True, shadow=False)
        self.draw_button("CONTINUE", 530, True, width=290)
        draw_text(self.screen, self.font_xs, "ENTER TO CONTINUE DIRECTLY TO NEXT SECTOR",
                  MUTED, (WIDTH // 2, 594), center=True, shadow=False)

    def draw_pause(self) -> None:
        self.screen.blit(self.pause_overlay, (0, 0))
        draw_text(self.screen, self.font_l, localize("PAUSED"), WHITE,
                  (WIDTH // 2, 145), center=True)
        pause_buttons = (
            ("CONTINUE", 244, 0),
            ("RESTART SECTOR", 292, 1),
            ("MAIN MENU", 340, 2),
            ("GRAPHICS SETTINGS", 388, 3),
        )
        for label, y, index in pause_buttons:
            self.draw_button_at(localize(label), pygame.Rect(WIDTH // 2 - 145, y, 290, 42),
                                self.pause_selection == index)
        for label, value, y, selected in (
            ("MUSIC", self.music_volume, 462, self.pause_selection == 4),
            ("SFX", self.sfx_volume, 516, self.pause_selection == 5),
        ):
            draw_text(self.screen, self.font_xs, localize(label), CYAN if selected else MUTED,
                      (WIDTH // 2 - 310, y + 7), shadow=False)
            track = pygame.Rect(430, y, 290, 12)
            pygame.draw.rect(self.screen, (24, 43, 61), track, border_radius=6)
            fill = pygame.Rect(track.x, track.y, int(track.w * value), track.h)
            if fill.w:
                pygame.draw.rect(self.screen, CYAN if selected else CYAN_DARK,
                                 fill, border_radius=6)
            knob_x = track.x + int(track.w * value)
            pygame.draw.circle(self.screen, WHITE if selected else CYAN,
                               (knob_x, track.centery), 9 if selected else 7)
            draw_text(self.screen, self.font_xs, f"{round(value * 100)}%",
                      WHITE, (track.right + 42, y + 7), center=True, shadow=False)
        draw_text(self.screen, self.font_xs, localize("ESC // RESUME     ARROWS // SELECT / ADJUST"),
                  MUTED, (WIDTH // 2, 590), center=True, shadow=False)

    def draw_end_screen(self, victory: bool) -> None:
        self.draw_background(THEMES[2] if victory else THEMES[0], 2 if victory else 0)
        title = "SIGNAL RESTORED" if victory else "SIGNAL LOST"
        color = CYAN if victory else PINK
        draw_glow(self.screen, WIDTH // 2, 205, color, 150)
        draw_text(self.screen, self.font_xl, title, WHITE,
                  (WIDTH // 2, 205), center=True)
        if victory:
            message = "YOU MADE IT THROUGH THE RUINS. THE LIGHT IS YOURS."
        else:
            message = "THE CITY WENT QUIET. BUT YOU CAN TRY AGAIN."
        draw_text(self.screen, self.font_xs, message, MUTED,
                  (WIDTH // 2, 280), center=True, shadow=False)
        draw_text(self.screen, self.font_m, f"FINAL SCORE  {self.score:06d}",
                  color, (WIDTH // 2, 335), center=True)
        self.draw_button("PLAY AGAIN", 410, True)
        draw_text(self.screen, self.font_xs, "PRESS ENTER", MUTED,
                  (WIDTH // 2, 490), center=True, shadow=False)

    def draw(self) -> None:
        if self.mode == "autumn_hills":
            if self.autumn_hills_scene is not None:
                self.autumn_hills_scene.draw(self.screen)
            self.present_display()
            return
        draw_started = perf_counter()
        if self.mode == "menu":
            self.draw_menu()
        elif self.mode == "settings":
            self.draw_graphics_settings()
        elif self.mode == "personnel":
            self.draw_personnel()
        elif self.mode == "level_select":
            self.draw_level_select()
        elif self.mode == "character_select":
            self.draw_character_select()
        elif self.mode == "safehouse":
            self.draw_safehouse()
            if self.safehouse_event_active:
                self.draw_167_signal_event()
        elif self.mode == "cassette_deck":
            self.draw_cassette_deck()
        elif self.mode == "radio_console":
            self.draw_safehouse()
            self.draw_radio_console()
        elif self.mode == "secret_room_167":
            self.draw_secret_room_167()
        elif self.mode == "safehouse_dialog":
            self.draw_safehouse()
            self.draw_safehouse_dialog()
        elif self.mode == "ability_mods":
            self.draw_ability_mods()
        elif self.mode == "level_result":
            self.draw_level_result()
        elif self.mode == "skills":
            self.draw_skills()
        elif self.mode == "achievements":
            self.draw_achievements()
        elif self.mode in ("playing", "paused"):
            self.draw_world()
            self.draw_hud()
            if self.mode == "playing" and self.level_index in (1, 2):
                self.draw_continuation_hud()
            if self.map_open and self.mode == "playing":
                self.draw_sector_map()
            if self.boss_intro_timer > 0:
                self.draw_boss_intro()
            if self.mode == "paused":
                self.draw_pause()
        elif self.mode == "gameover":
            self.draw_end_screen(False)
        elif self.mode == "victory":
            self.draw_end_screen(True)

        if self.shake > 0 and self.mode == "playing":
            offset = random.randint(-3, 3)
            copy = self.screen.copy()
            self.screen.fill((0, 0, 0))
            self.screen.blit(copy, (offset, 0))

        if self.achievement_popup_timer > 0:
            alpha = min(255, int(255 * min(1.0, self.achievement_popup_timer * 1.8)))
            toast = pygame.Surface((390, 72), pygame.SRCALPHA)
            toast.fill((5, 20, 34, int(alpha * 0.92)))
            pygame.draw.rect(toast, (255, 211, 111, alpha), toast.get_rect(), 2, border_radius=10)
            pygame.draw.circle(toast, (255, 211, 111, alpha), (34, 36), 13, 3)
            pygame.draw.line(toast, (255, 211, 111, alpha), (28, 36), (33, 42), 3)
            pygame.draw.line(toast, (255, 211, 111, alpha), (33, 42), (42, 28), 3)
            head = self.font_xs.render(localize("ACHIEVEMENT UNLOCKED"), True, (255, 218, 128))
            body = self.font_s.render(localize(self.achievement_popup_title), True, WHITE)
            if body.get_width() > 315:
                body = pygame.transform.smoothscale(body, (315, max(1, int(body.get_height() * 315 / body.get_width()))))
            toast.blit(head, (60, 12))
            toast.blit(body, (60, 34))
            toast.set_alpha(alpha)
            self.screen.blit(toast, (WIDTH - 410, 18))

        if self.show_fps:
            fps_value = self.clock.get_fps()
            fps_color = CYAN if fps_value >= 150 else YELLOW if fps_value >= 90 else RED
            fps_label = self.font_xs.render(
                f"{fps_value:5.1f} FPS  |  CAP {TARGET_FPS}", True, fps_color)
            fps_bg = pygame.Surface((fps_label.get_width() + 14, 25), pygame.SRCALPHA)
            fps_bg.fill((4, 9, 22, 190))
            self.screen.blit(fps_bg, (WIDTH // 2 - fps_bg.get_width() // 2, 12))
            self.screen.blit(fps_label, fps_label.get_rect(midtop=(WIDTH // 2, 17)))
            timing = (f"UPD {getattr(self, '_last_update_ms', 0.0):.1f} ms  //  "
                      f"DRAW {getattr(self, '_last_draw_ms', 0.0):.1f} ms  //  "
                      f"PRESENT {getattr(self, '_last_present_ms', 0.0):.1f} ms")
            timing_surface = self.font_xs.render(timing, True, MUTED)
            self.screen.blit(timing_surface, timing_surface.get_rect(midtop=(WIDTH // 2, 39)))
        self._last_draw_ms = (perf_counter() - draw_started) * 1000.0
        self.present_display()

    def run(self) -> None:
        while self.running:
            dt = min(self.clock.tick(TARGET_FPS) / 1000.0, 0.033)
            for event in pygame.event.get():
                self.handle_event(event)
            self.update(dt)
            self.draw()
        self.save_progress()
        try:
            pygame.mixer.music.fadeout(300)
            self.stop_flight_sfx()
        except pygame.error:
            pass
        pygame.quit()


async def main() -> None:
    """Cooperative Pygame loop required by Pygbag/WebAssembly."""
    game = None
    try:
        game = Game()
        while game.running:
            dt = min(game.clock.tick(TARGET_FPS) / 1000.0, 0.033)
            for event in pygame.event.get():
                game.handle_event(event)
            update_started = perf_counter()
            game.update(dt)
            game._last_update_ms = (perf_counter() - update_started) * 1000.0
            game.draw()
            # Yield to the browser event loop so rendering/input stay responsive.
            await asyncio.sleep(0)
        game.save_progress()
        try:
            pygame.mixer.music.fadeout(250)
            game.stop_flight_sfx()
        except pygame.error:
            pass
    except Exception as exc:
        print("OXYGEN WEB crashed:", exc, file=sys.stderr)
        raise
    finally:
        pygame.quit()


def desktop_main() -> None:
    try:
        Game().run()
    except Exception as exc:
        pygame.quit()
        print("OXYGEN crashed:", exc, file=sys.stderr)
        raise


if __name__ == "__main__":
    if sys.platform == "emscripten":
        asyncio.run(main())
    else:
        desktop_main()
