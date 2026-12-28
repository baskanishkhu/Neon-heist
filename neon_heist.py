"""NEON HEIST - a two-player retro-futuristic arcade game.

Grab the key, step on both plates, escape together. Avoid the drones.
Needs only pygame (pygame-ce also works).
"""
import json
import math
import random
import sys
from array import array
from pathlib import Path

import pygame

# ---------------------------------------------------------------- setup
WIDTH, HEIGHT = 800, 660
HUD = 60  # the 800 x 600 playfield is drawn below the HUD
RATE = 22050

pygame.mixer.pre_init(RATE, -16, 1, 512)
pygame.init()
window = pygame.display.set_mode((WIDTH, HEIGHT), pygame.RESIZABLE)
pygame.display.set_caption("Neon Heist")
screen = pygame.Surface((WIDTH, HEIGHT))  # everything is drawn here, then scaled
clock = pygame.time.Clock()

NAVY, BLACK = (12, 14, 38), (4, 4, 14)
BLUE, PURPLE, YELLOW = (40, 160, 255), (170, 80, 255), (255, 230, 50)
CYAN, PINK, GREEN, RED = (60, 245, 230), (255, 80, 180), (80, 255, 140), (255, 65, 95)
WHITE, GREY = (240, 244, 255), (130, 140, 180)
DRONE_COLOURS = [RED, PINK, PURPLE, (255, 140, 40)]

SAVE_FILE = Path(__file__).with_name("neon_heist_save.json")
DIFFICULTIES = ["Easy", "Normal", "Hard"]
LIFE_CHOICES = [1, 3, 5]
DEFAULTS = {"sound": True, "music": True, "sound_vol": 0.7, "music_vol": 0.4,
            "difficulty": "Normal", "lives": 3, "best": 0}


def load_save():
    data = dict(DEFAULTS)
    try:
        stored = json.loads(SAVE_FILE.read_text())
        for name, default in DEFAULTS.items():
            value = stored.get(name, default)
            if isinstance(default, float) and isinstance(value, (int, float)):
                data[name] = min(1.0, max(0.0, float(value)))
            elif type(value) is type(default):
                data[name] = value
    except (OSError, ValueError, AttributeError):
        pass
    if data["difficulty"] not in DIFFICULTIES:
        data["difficulty"] = "Normal"
    if data["lives"] not in LIFE_CHOICES:
        data["lives"] = 3
    return data


settings = load_save()


def save():
    try:
        SAVE_FILE.write_text(json.dumps(settings))
    except OSError:
        pass  # the game still works if the folder is read-only


# ---------------------------------------------------------------- audio
def make_sound(notes, length, wave="square", level=0.25):
    """Build a sound from a list of frequencies (0 = rest), each `length` seconds."""
    channels = pygame.mixer.get_init()[2]
    rate = pygame.mixer.get_init()[0]
    samples = array("h")
    count = int(rate * length)
    for freq in notes:
        for i in range(count):
            phase = (i * freq / rate) % 1
            if wave == "square":
                value = 1 if phase < 0.5 else -1
            else:  # triangle
                value = 4 * abs(phase - 0.5) - 1
            envelope = min(1, i / 120) * (1 - i / count)
            sample = int(value * envelope * level * 32767) if freq else 0
            samples.extend([sample] * channels)
    return pygame.mixer.Sound(buffer=samples.tobytes())


sounds, music = {}, None
if pygame.mixer.get_init():
    sounds = {
        "click": make_sound([660, 990], 0.04),
        "dot": make_sound([880], 0.035, level=0.12),
        "key": make_sound([523, 659, 784, 1047], 0.07),
        "plate": make_sound([330, 495], 0.09),
        "power": make_sound([220, 330, 440, 660, 880], 0.06),
        "eat": make_sound([1047, 784, 1319], 0.06),
        "hit": make_sound([330, 247, 185, 123], 0.12),
        "level": make_sound([523, 659, 784, 1047, 1319], 0.09),
        "win": make_sound([523, 659, 784, 1047, 784, 1047, 1319, 1568], 0.12),
    }
    bass = [110, 0, 110, 165, 87, 0, 87, 131, 131, 0, 131, 196, 98, 0, 98, 147]
    music = make_sound(bass * 2, 0.17, "triangle", 0.45)


def play(name):
    if settings["sound"] and name in sounds:
        sounds[name].set_volume(settings["sound_vol"])
        sounds[name].play()


def update_music():
    if not music:
        return
    music.set_volume(settings["music_vol"] if settings["music"] else 0)


# ---------------------------------------------------------------- drawing helpers
fonts, glows = {}, {}


def font(size):
    if size not in fonts:
        fonts[size] = pygame.font.SysFont("bahnschrift,trebuchetms,verdana,dejavusans", size, bold=True)
    return fonts[size]


def text(words, size, colour, pos, anchor="center", glow=None):
    image = font(size).render(words, True, colour)
    rect = image.get_rect(**{anchor: pos})
    if glow:
        halo = font(size).render(words, True, glow)
        halo.set_alpha(60)
        for dx, dy in ((-3, 0), (3, 0), (0, -3), (0, 3), (-2, -2), (2, 2), (-2, 2), (2, -2)):
            screen.blit(halo, rect.move(dx, dy))
    screen.blit(image, rect)


def glow(pos, radius, colour, strength=1.0):
    """Additive soft light. Cached so it stays fast."""
    radius = max(4, int(radius))
    level_ = max(1, int(strength * 8))
    cache = (radius, colour, level_)
    if cache not in glows:
        image = pygame.Surface((radius * 2, radius * 2))
        for r in range(radius, 0, -2):
            amount = (1 - r / radius) ** 1.5 * level_ / 8
            pygame.draw.circle(image, [int(c * amount) for c in colour], (radius, radius), r)
        glows[cache] = image
    screen.blit(glows[cache], (pos[0] - radius, pos[1] - radius), special_flags=pygame.BLEND_ADD)


def make_background():
    image = pygame.Surface((WIDTH, HEIGHT))
    for y in range(HEIGHT):
        mix = y / HEIGHT
        pygame.draw.line(image, [int(a + (b - a) * mix) for a, b in zip(NAVY, BLACK)], (0, y), (WIDTH, y))
    return image


background = make_background()
stars = [[random.uniform(0, WIDTH), random.uniform(0, HEIGHT), random.uniform(0.1, 0.6)] for _ in range(70)]


def draw_background(ticks, grid=True):
    screen.blit(background, (0, 0))
    for star in stars:
        star[1] = (star[1] + star[2]) % HEIGHT
        shade = int(70 + star[2] * 200)
        screen.fill((shade // 2, shade // 2, shade), (int(star[0]), int(star[1]), 2, 2))
    if grid:  # moving perspective floor for the menus
        horizon = 430
        for i in range(12):
            depth = ((i + ticks * 0.0006) % 12) / 12
            y = horizon + depth * depth * (HEIGHT - horizon)
            pygame.draw.line(screen, (int(30 + 80 * depth), 20, int(70 + 130 * depth)), (0, y), (WIDTH, y))
        for x in range(-8, 9):
            pygame.draw.line(screen, (60, 25, 120), (400 + x * 20, horizon), (400 + x * 130, HEIGHT))


particles = []  # [x, y, dx, dy, life, colour]


def burst(pos, colour, count=14, speed=3.0):
    for _ in range(count):
        angle, force = random.uniform(0, math.tau), random.uniform(0.5, speed)
        particles.append([pos[0], pos[1], math.cos(angle) * force, math.sin(angle) * force,
                          random.randint(18, 40), colour])
    del particles[:-400]


def draw_particles():
    for p in particles:
        p[0] += p[2]
        p[1] += p[3]
        p[2] *= 0.95
        p[3] *= 0.95
        p[4] -= 1
        pygame.draw.circle(screen, p[5], (p[0], p[1]), max(1, p[4] // 10))
    particles[:] = [p for p in particles if p[4] > 0]


def draw_runner(centre, colour, ticks, facing=(1, 0), moving=False, size=30):
    """The players: little hover-bots with a visor and antenna."""
    s = size / 30
    x, y = centre
    y += math.sin(ticks * 0.012) * (1.5 if moving else 0.6) * s
    glow((x, y), 30 * s, colour, 0.55)
    body = pygame.Rect(0, 0, 26 * s, 24 * s)
    body.center = (x, y + 1 * s)
    pygame.draw.line(screen, colour, (x, body.top), (x, body.top - 5 * s), max(1, int(2 * s)))
    pygame.draw.circle(screen, WHITE, (x, body.top - 6 * s), 2.5 * s)
    pygame.draw.rect(screen, colour, body, border_radius=int(9 * s))
    visor = pygame.Rect(0, 0, 20 * s, 10 * s)
    visor.center = (x + facing[0] * 2 * s, y - 1 * s + facing[1] * 2 * s)
    pygame.draw.rect(screen, BLACK, visor, border_radius=int(5 * s))
    blink = (ticks // 90) % 35 == 0
    for side in (-4, 4):
        eye = (visor.centerx + side * s + facing[0] * 2 * s, visor.centery + facing[1] * s)
        pygame.draw.circle(screen, WHITE, eye, (1 if blink else 2.4) * s)
    if moving:
        for side in (-7, 7):
            glow((x + side * s - facing[0] * 8 * s, body.bottom - facing[1] * 8 * s), 7 * s, WHITE, 0.8)


def draw_drone(centre, colour, ticks, look=(0, 0)):
    """The enemies: spinning spiked security drones with one eye."""
    x, y = centre
    glow((x, y), 32, colour, 0.7)
    spin = ticks * 0.004
    points = []
    for i in range(16):
        radius = 18 if i % 2 == 0 else 11
        angle = spin + i * math.tau / 16
        points.append((x + math.cos(angle) * radius, y + math.sin(angle) * radius))
    pygame.draw.polygon(screen, colour, points)
    pygame.draw.circle(screen, BLACK, (x, y), 9)
    pygame.draw.circle(screen, WHITE, (x, y), 6)
    pygame.draw.circle(screen, colour, (x + look[0] * 3, y + look[1] * 3), 3)


def draw_key(pos, ticks):
    x, y = pos[0], pos[1] + math.sin(ticks * 0.005) * 3
    glow((x, y), 30, YELLOW, 0.8)
    pygame.draw.circle(screen, YELLOW, (x - 7, y), 8, 4)
    pygame.draw.line(screen, YELLOW, (x, y), (x + 14, y), 4)
    for dx in (8, 13):
        pygame.draw.line(screen, YELLOW, (x + dx, y), (x + dx, y + 7), 3)


# ---------------------------------------------------------------- buttons
class Button:
    def __init__(self, x, y, w, h, label, action, colour=BLUE):
        self.rect = pygame.Rect(0, 0, w, h)
        self.rect.center = (x, y)
        self.label, self.action, self.colour = label, action, colour
        self.hover = 0.0
        self.pressed = 0

    def draw(self, mouse):
        over = self.rect.collidepoint(mouse)
        self.hover += ((1 if over else 0) - self.hover) * 0.2
        self.pressed = max(0, self.pressed - 1)
        grow = int(self.hover * 8) - (6 if self.pressed else 0)
        rect = self.rect.inflate(grow, grow // 2)
        if self.hover > 0.05:
            glow(rect.center, rect.width * 0.65, self.colour, self.hover * 0.45)
        fill = [int(16 + c * 0.3 * self.hover) for c in self.colour]
        pygame.draw.rect(screen, fill, rect, border_radius=12)
        pygame.draw.rect(screen, self.colour, rect, 2 + int(self.hover + 0.5), border_radius=12)
        text(self.label, 24 if rect.height > 40 else 18, WHITE, rect.center)


# ---------------------------------------------------------------- level logic
# The floor is a grid of tiles: 19 across and 14 down, each 40 pixels wide.
def tile_box(column, row):
    return pygame.Rect(20 + column * 40, 20 + row * 40, 40, 40)


# Find every tile you can walk to from the starting corner.
def find_open_tiles(wall_tiles):
    found = [(1, 13)]
    for column, row in found:  # the list grows while we go through it
        for x, y in ((column + 1, row), (column - 1, row), (column, row + 1), (column, row - 1)):
            inside = 0 <= x < 19 and 0 <= y < 14
            if inside and (x, y) not in wall_tiles and (x, y) not in found:
                found.append((x, y))
    return found


class Drone:
    def __init__(self, home, colour):
        self.home = home
        self.colour = colour
        self.rect = pygame.Rect(0, 0, 30, 30)
        self.look = (0, 0)
        self.reset()

    def reset(self, wait=0):
        self.rect.center = self.home
        self.wait = wait


class Game:
    def __init__(self):
        self.level = 1
        self.score = 0
        self.shown_score = 0.0
        self.lives = settings["lives"]
        self.start_best = settings["best"]
        self.new_level()

    # Make a new random level.
    def new_level(self):
        while True:  # keep trying until we get a good layout
            wall_tiles = []
            for _ in range(30 + self.level * 10):
                column, row = random.randint(0, 18), random.randint(0, 13)
                if not (column < 4 and row > 10):
                    wall_tiles.append((column, row))
            open_tiles = find_open_tiles(wall_tiles)
            spots = [(c, r) for c, r in open_tiles if c > 5 or r < 8]
            doors = [(c, r) for c, r in spots
                     if (c + 1, r) in spots and (c, r + 1) in spots and (c + 1, r + 1) in spots]
            if doors and len(spots) >= 8:
                break

        column, row = random.choice(doors)
        self.door = pygame.Rect(20 + column * 40, 20 + row * 40, 80, 80)
        door_tiles = [(column, row), (column + 1, row), (column, row + 1), (column + 1, row + 1)]
        for tile in door_tiles:
            spots.remove(tile)

        key, plate1, plate2, enemy = random.sample(spots, 4)
        self.key = tile_box(*key)
        self.plate1 = tile_box(*plate1)
        self.plate2 = tile_box(*plate2)

        # Drones: one as before; Hard adds a second one
        homes = [enemy]
        if settings["difficulty"] == "Hard":
            others = [t for t in spots if t not in (key, plate1, plate2, enemy)]
            homes.append(random.choice(others))
        self.drones = [Drone(tile_box(*tile).center, DRONE_COLOURS[(self.level - 1 + i) % 4])
                       for i, tile in enumerate(homes)]

        # Collectible sparks and up to three power cores
        used = door_tiles + [key, plate1, plate2, (0, 13), (1, 13)] + homes
        free = [t for t in open_tiles if t not in used]
        cores = random.sample([t for t in free if t in spots], min(3, sum(t in spots for t in free)))
        self.cores = [tile_box(*t).center for t in cores]
        self.dots = [tile_box(*t).center for t in free if t not in cores]

        self.walls = [pygame.Rect(0, 0, 800, 20), pygame.Rect(0, 580, 800, 20),
                      pygame.Rect(0, 0, 20, 600), pygame.Rect(780, 0, 20, 600)]
        self.walls += [tile_box(*tile) for tile in set(wall_tiles)]
        self.maze_image = self.render_maze(set(wall_tiles))
        self.has_key = self.plate1_on = self.plate2_on = False
        self.reset_positions()

    def render_maze(self, tiles):
        """Draw the glowing walls once per level."""
        image = pygame.Surface((800, 600), pygame.SRCALPHA)
        hue = [BLUE, PURPLE, CYAN, PINK][(self.level - 1) % 4]

        def outline(width, alpha, colour):
            layer = pygame.Surface((800, 600), pygame.SRCALPHA)
            edges = [(20, 20, 780, 20), (20, 580, 780, 580), (20, 20, 20, 580), (780, 20, 780, 580)]
            for c, r in tiles:
                x, y = 20 + c * 40, 20 + r * 40
                if (c, r - 1) not in tiles and r > 0:
                    edges.append((x, y, x + 40, y))
                if (c, r + 1) not in tiles and r < 13:
                    edges.append((x, y + 40, x + 40, y + 40))
                if (c - 1, r) not in tiles and c > 0:
                    edges.append((x, y, x, y + 40))
                if (c + 1, r) not in tiles and c < 18:
                    edges.append((x + 40, y, x + 40, y + 40))
            for x1, y1, x2, y2 in edges:
                pygame.draw.line(layer, (*colour, alpha), (x1, y1), (x2, y2), width)
                pygame.draw.circle(layer, (*colour, alpha), (x1, y1), width // 2)
                pygame.draw.circle(layer, (*colour, alpha), (x2, y2), width // 2)
            image.blit(layer, (0, 0))

        for c, r in tiles:
            pygame.draw.rect(image, (hue[0] // 6, hue[1] // 6, hue[2] // 4, 235), tile_box(c, r))
        outline(12, 40, hue)
        outline(7, 90, hue)
        outline(3, 255, hue)
        return image

    def reset_positions(self):
        self.player1 = pygame.Rect(25, 545, 30, 30)
        self.player2 = pygame.Rect(65, 545, 30, 30)
        self.facing = [(1, 0), (1, 0)]
        self.moving = [False, False]
        for drone in self.drones:
            drone.reset()
        self.power = 0
        self.safe = 90  # 1.5 seconds before the drones start

    # Move something, and stop it if it hits a wall.
    def move(self, thing, step_x, step_y):
        thing.x += step_x
        for wall in self.walls:
            if step_x and thing.colliderect(wall):
                if step_x > 0:
                    thing.right = wall.left
                else:
                    thing.left = wall.right
        thing.y += step_y
        for wall in self.walls:
            if step_y and thing.colliderect(wall):
                if step_y > 0:
                    thing.bottom = wall.top
                else:
                    thing.top = wall.bottom

    def add_score(self, points):
        self.score += points
        if self.score > settings["best"]:
            settings["best"] = self.score

    def drone_speed(self):
        if settings["difficulty"] == "Easy":
            return 1
        if settings["difficulty"] == "Hard":
            return 2
        return 2 if self.level > 2 else 1

    def update(self, keys):
        """Run one frame. Returns None, "hit", "lost", "level" or "won"."""
        controls = [(self.player1, pygame.K_a, pygame.K_d, pygame.K_w, pygame.K_s),
                    (self.player2, pygame.K_LEFT, pygame.K_RIGHT, pygame.K_UP, pygame.K_DOWN)]
        for i, (player, left, right, up, down) in enumerate(controls):
            before = player.topleft
            for code, step_x, step_y in ((left, -4, 0), (right, 4, 0), (up, 0, -4), (down, 0, 4)):
                if keys[code]:
                    self.move(player, step_x, step_y)
                    self.facing[i] = (step_x // 4, step_y // 4)
            self.moving[i] = player.topleft != before

        self.collect()
        self.safe = max(0, self.safe - 1)
        self.power = max(0, self.power - 1)

        for drone in self.drones:
            drone.wait = max(0, drone.wait - 1)
            if drone.wait or self.safe:
                continue
            # The drone chases whoever is closer (and flees while a core is active)
            target = min((self.player1, self.player2),
                         key=lambda p: abs(p.x - drone.rect.x) + abs(p.y - drone.rect.y))
            speed = 1 if self.power else self.drone_speed()
            sign = -1 if self.power else 1
            dx = sign * ((target.x > drone.rect.x) - (target.x < drone.rect.x))
            dy = sign * ((target.y > drone.rect.y) - (target.y < drone.rect.y))
            drone.look = (dx, dy)
            if dx:
                self.move(drone.rect, dx * speed, 0)
            if dy:
                self.move(drone.rect, 0, dy * speed)

        for drone in self.drones:
            if drone.wait or not (drone.rect.colliderect(self.player1) or drone.rect.colliderect(self.player2)):
                continue
            if self.power:
                burst(drone.rect.center, drone.colour, 30, 5)
                play("eat")
                self.add_score(200)
                drone.reset(wait=180)
            elif not self.safe:
                play("hit")
                for player in (self.player1, self.player2):
                    burst(player.center, RED, 30, 5)
                self.lives -= 1
                if self.lives <= 0:
                    return "lost"
                self.reset_positions()
                return "hit"

        unlocked = self.has_key and self.plate1_on and self.plate2_on
        if unlocked and self.player1.colliderect(self.door) and self.player2.colliderect(self.door):
            self.add_score(1000 * self.level)
            if self.level >= 4:
                self.add_score(500 * self.lives)
                play("win")
                return "won"
            self.level += 1
            play("level")
            self.new_level()
            return "level"
        return None

    def collect(self):
        players = (self.player1, self.player2)
        for dot in self.dots[:]:
            if any(p.collidepoint(dot) for p in players):
                self.dots.remove(dot)
                self.add_score(10)
                burst(dot, YELLOW, 5, 2)
                play("dot")
        for core in self.cores[:]:
            if any(p.collidepoint(core) for p in players):
                self.cores.remove(core)
                self.add_score(50)
                self.power = 360  # 6 seconds
                burst(core, CYAN, 30, 5)
                play("power")
        if not self.has_key and any(p.colliderect(self.key) for p in players):
            self.has_key = True
            self.add_score(250)
            burst(self.key.center, YELLOW, 30, 4)
            play("key")
        if not self.plate1_on and self.player1.colliderect(self.plate1):
            self.plate1_on = True
            self.add_score(150)
            burst(self.plate1.center, YELLOW, 24, 4)
            play("plate")
        if not self.plate2_on and self.player2.colliderect(self.plate2):
            self.plate2_on = True
            self.add_score(150)
            burst(self.plate2.center, CYAN, 24, 4)
            play("plate")

    def draw(self, ticks):
        """Draw the playfield below the HUD."""
        draw_background(ticks, grid=False)
        screen.set_clip((0, HUD, 800, 600))
        screen.blit(self.maze_image, (0, HUD))

        def at(point):
            return (point[0], point[1] + HUD)

        pulse = (math.sin(ticks * 0.008) + 1) / 2
        for dot in self.dots:
            glow(at(dot), 9, YELLOW, 0.5)
            pygame.draw.circle(screen, (255, 245, 170), at(dot), 3)
        for core in self.cores:
            glow(at(core), 18 + pulse * 10, CYAN, 0.9)
            pygame.draw.circle(screen, CYAN, at(core), 8 + pulse * 3, 2)
            pygame.draw.circle(screen, WHITE, at(core), 4 + pulse * 2)

        door = self.door.move(0, HUD).inflate(-6, -6)
        unlocked = self.has_key and self.plate1_on and self.plate2_on
        colour = GREEN if unlocked else RED
        glow(door.center, 55 + pulse * 12, colour, 0.6)
        pygame.draw.rect(screen, BLACK, door, border_radius=12)
        pygame.draw.rect(screen, colour, door, 4, border_radius=12)
        text("EXIT", 20, colour, (door.centerx, door.centery - 9))
        text("OPEN" if unlocked else "LOCKED", 13, WHITE, (door.centerx, door.centery + 15))

        for plate, on, colour, label in ((self.plate1, self.plate1_on, YELLOW, "P1"),
                                         (self.plate2, self.plate2_on, CYAN, "P2")):
            if not on:
                rect = plate.move(0, HUD).inflate(-8, -8)
                glow(rect.center, 28, colour, 0.3 + pulse * 0.4)
                pygame.draw.rect(screen, colour, rect, 2, border_radius=8)
                text(label, 15, colour, rect.center)
        if not self.has_key:
            draw_key(at(self.key.center), ticks)

        for drone in self.drones:
            if drone.wait and drone.wait % 20 < 10:
                continue
            colour = drone.colour
            if self.power:
                colour = WHITE if self.power < 100 and self.power % 16 < 8 else (70, 90, 255)
            draw_drone(at(drone.rect.center), colour, ticks, drone.look)

        if self.safe % 16 < 10:
            for i, (player, colour) in enumerate(((self.player1, YELLOW), (self.player2, CYAN))):
                draw_runner(at(player.center), colour, ticks, self.facing[i], self.moving[i])
        draw_particles()
        screen.set_clip(None)
        self.draw_hud()

    def draw_hud(self):
        pygame.draw.rect(screen, BLACK, (0, 0, WIDTH, HUD))
        pygame.draw.line(screen, PURPLE, (0, HUD - 2), (WIDTH, HUD - 2), 2)
        self.shown_score += (self.score - self.shown_score) * 0.15
        if self.score - self.shown_score < 1:
            self.shown_score = self.score
        for x, label, value, colour in ((70, "SCORE", f"{int(self.shown_score):06}", YELLOW),
                                        (200, "BEST", f"{settings['best']:06}", PINK),
                                        (320, "LEVEL", f"{self.level} / 4", BLUE)):
            text(label, 13, GREY, (x, 15))
            text(value, 24, colour, (x, 39))
        text("LIVES", 13, GREY, (440, 15))
        for i in range(self.lives):
            x = 440 + (i - (self.lives - 1) / 2) * 20
            pygame.draw.rect(screen, GREEN, (x - 7, 32, 14, 13), border_radius=5)
        for x, label, done in ((540, "KEY", self.has_key), (595, "P1", self.plate1_on),
                               (645, "P2", self.plate2_on)):
            chip = pygame.Rect(0, 0, 44, 26)
            chip.center = (x, 30)
            pygame.draw.rect(screen, GREEN if done else (60, 65, 100), chip, 0 if done else 2, border_radius=8)
            text(label, 14, BLACK if done else GREY, chip.center)
        if self.power:
            pygame.draw.rect(screen, CYAN, (0, HUD - 5, WIDTH * self.power / 360, 5))


# ---------------------------------------------------------------- app / screens
class App:
    def __init__(self):
        self.running = True
        self.game = None
        self.mouse = (0, 0)
        self.fade = 255
        self.banner = 0
        self.shake = 0
        self.dragging = None
        self.state = "menu"
        self.back_to = "menu"
        self.go("menu")

    def go(self, state):
        if state != self.state:
            self.fade = 200
        self.state = state
        self.dragging = None
        self.since = pygame.time.get_ticks()
        self.buttons = []
        add = self.buttons.append
        if state == "menu":
            add(Button(400, 370, 260, 58, "PLAY", self.start, YELLOW))
            add(Button(400, 440, 260, 48, "HOW TO PLAY", lambda: self.go("help"), BLUE))
            add(Button(400, 500, 260, 48, "SETTINGS", lambda: self.open_settings("menu"), PURPLE))
            add(Button(400, 560, 260, 44, "QUIT", self.quit, GREY))
        elif state == "help":
            add(Button(400, 600, 220, 50, "BACK", lambda: self.go("menu")))
        elif state == "settings":
            def toggle(name):
                settings[name] = not settings[name]

            def cycle(name, choices):
                settings[name] = choices[(choices.index(settings[name]) + 1) % len(choices)]

            def change(action):
                action()
                update_music()
                save()
                self.go("settings")

            on = lambda name: "ON" if settings[name] else "OFF"
            add(Button(520, 170, 180, 44, on("sound"), lambda: change(lambda: toggle("sound"))))
            add(Button(520, 300, 180, 44, on("music"), lambda: change(lambda: toggle("music"))))
            if self.back_to == "menu":  # difficulty and lives apply to a new game
                add(Button(520, 430, 180, 44, settings["difficulty"].upper(),
                           lambda: change(lambda: cycle("difficulty", DIFFICULTIES)), PURPLE))
                add(Button(520, 495, 180, 44, str(settings["lives"]),
                           lambda: change(lambda: cycle("lives", LIFE_CHOICES)), PURPLE))
            add(Button(400, 600, 220, 50, "BACK", lambda: self.go(self.back_to), YELLOW))
        elif state == "paused":
            add(Button(400, 290, 260, 54, "RESUME", lambda: self.go("playing"), YELLOW))
            add(Button(400, 360, 260, 48, "RESTART", self.start))
            add(Button(400, 424, 260, 48, "SETTINGS", lambda: self.open_settings("paused"), PURPLE))
            add(Button(400, 488, 260, 48, "MAIN MENU", lambda: self.go("menu"), PINK))
        elif state in ("lost", "won"):
            add(Button(285, 520, 210, 54, "RESTART", self.start, YELLOW))
            add(Button(515, 520, 210, 54, "MAIN MENU", lambda: self.go("menu"), PURPLE))
        elif state == "playing":
            add(Button(737, 29, 96, 36, "PAUSE", lambda: self.go("paused"), PURPLE))

    def open_settings(self, back_to):
        self.back_to = back_to
        self.go("settings")

    def start(self):
        particles.clear()
        self.game = Game()
        self.banner = 90
        self.go("playing")

    def quit(self):
        self.running = False

    # -- input
    def view(self):
        """Where the 800 x 660 picture sits inside the (resizable) window."""
        w, h = window.get_size()
        scale = min(w / WIDTH, h / HEIGHT)
        rect = pygame.Rect(0, 0, max(1, int(WIDTH * scale)), max(1, int(HEIGHT * scale)))
        rect.center = (w // 2, h // 2)
        return rect

    def to_canvas(self, pos):
        rect = self.view()
        return ((pos[0] - rect.x) * WIDTH / rect.width, (pos[1] - rect.y) * HEIGHT / rect.height)

    def slide(self, pos):
        value = min(1.0, max(0.0, (pos[0] - 250) / 300))
        settings[self.dragging] = round(value, 2)
        update_music()

    def handle(self, event):
        if event.type == pygame.QUIT:
            self.quit()
        elif event.type == pygame.MOUSEMOTION:
            self.mouse = self.to_canvas(event.pos)
            if self.dragging:
                self.slide(self.mouse)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            self.mouse = self.to_canvas(event.pos)
            if self.state == "settings":
                for name, y in (("sound_vol", 232), ("music_vol", 362)):
                    if pygame.Rect(235, y - 16, 330, 32).collidepoint(self.mouse):
                        self.dragging = name
                        self.slide(self.mouse)
                        return
            for button in self.buttons:
                if button.rect.collidepoint(self.mouse):
                    button.pressed = 8
                    play("click")
                    button.action()
                    break
        elif event.type == pygame.MOUSEBUTTONUP and self.dragging:
            self.dragging = None
            save()
            play("click")
        elif event.type == pygame.WINDOWFOCUSLOST and self.state == "playing":
            self.go("paused")
        elif event.type == pygame.KEYDOWN:
            self.key_press(event.key)

    def key_press(self, key):
        confirm = key in (pygame.K_RETURN, pygame.K_SPACE)
        if self.state == "menu" and confirm:
            self.start()
        elif self.state == "playing" and key in (pygame.K_ESCAPE, pygame.K_p):
            self.go("paused")
        elif self.state == "paused" and key in (pygame.K_ESCAPE, pygame.K_p):
            self.go("playing")
        elif self.state in ("help", "settings") and key == pygame.K_ESCAPE:
            self.go(self.back_to if self.state == "settings" else "menu")
        if key == pygame.K_r and self.state in ("playing", "paused", "lost", "won"):
            self.start()

    # -- frame
    def update(self, keys):
        if self.state == "playing":
            if self.banner:
                self.banner -= 1  # short "level" card before play starts
                return
            result = self.game.update(keys)
            if result == "level":
                self.banner = 90
                self.fade = 255
                save()
            elif result == "hit":
                self.shake = 20
            elif result in ("lost", "won"):
                self.shake = 20 if result == "lost" else 0
                save()
                self.go(result)
        elif self.state == "won" and random.random() < 0.08:
            burst((random.randint(80, 720), random.randint(80, 400)),
                  random.choice([YELLOW, CYAN, PINK, GREEN, PURPLE]), 40, 6)

    def panel(self, alpha):
        shade = pygame.Surface((WIDTH, HEIGHT), pygame.SRCALPHA)
        shade.fill((4, 4, 16, alpha))
        screen.blit(shade, (0, 0))

    def logo(self, y, ticks, size=76):
        pulse = (math.sin(ticks * 0.003) + 1) / 2
        bob = math.sin(ticks * 0.002) * 4
        glow((400, y + 40), 250, PURPLE, 0.25 + pulse * 0.2)
        text("NEON", size, CYAN, (400, y + bob), glow=BLUE)
        text("HEIST", size + 12, YELLOW, (400, y + 78 + bob), glow=PINK)

    def draw(self):
        ticks = pygame.time.get_ticks()
        state = self.state
        if state == "menu":
            draw_background(ticks)
            self.logo(80, ticks)
            # an animated chase across the screen
            x = (ticks * 0.14) % 1100 - 150
            draw_runner((x + 90, 270), YELLOW, ticks, moving=True, size=38)
            draw_runner((x + 145, 270), CYAN, ticks + 400, moving=True, size=38)
            draw_drone((x, 270), RED, ticks, (1, 0))
            text(f"HIGH SCORE  {settings['best']:06}", 22, PINK, (400, 315))
            text("2 PLAYERS  -  1 KEYBOARD  -  PRESS ENTER", 14, GREY, (400, 625))
        elif state == "help":
            draw_background(ticks)
            text("HOW TO PLAY", 46, CYAN, (400, 70), glow=BLUE)
            draw_runner((140, 155), YELLOW, ticks, size=44)
            text("PLAYER 1:  W A S D", 24, YELLOW, (200, 155), "midleft")
            draw_runner((470, 155), CYAN, ticks, size=44)
            text("PLAYER 2:  ARROWS", 24, CYAN, (530, 155), "midleft")
            draw_key((140, 230), ticks)
            text("Either player grabs the key", 21, WHITE, (200, 230), "midleft")
            text("P1  P2", 20, PURPLE, (140, 290))
            text("Each player steps on their own plate", 21, WHITE, (200, 290), "midleft")
            text("EXIT", 22, GREEN, (140, 350))
            text("BOTH players must reach the open exit", 21, WHITE, (200, 350), "midleft")
            draw_drone((140, 410), RED, ticks)
            text("Avoid drones. A hit costs one life", 21, WHITE, (200, 410), "midleft")
            glow((140, 470), 24, CYAN)
            pygame.draw.circle(screen, WHITE, (140, 470), 7)
            text("Power core: hunt drones for 6 seconds", 21, WHITE, (200, 470), "midleft")
            pygame.draw.circle(screen, YELLOW, (140, 525), 5)
            text("Sparks are bonus points", 21, WHITE, (200, 525), "midleft")
        elif state == "settings":
            draw_background(ticks)
            text("SETTINGS", 46, PURPLE, (400, 70), glow=PINK)
            text("Sound effects", 24, WHITE, (250, 170), "midleft")
            text("Music", 24, WHITE, (250, 300), "midleft")
            for name, y in (("sound_vol", 232), ("music_vol", 362)):
                value = settings[name]
                pygame.draw.rect(screen, (50, 55, 95), (250, y - 4, 300, 8), border_radius=4)
                pygame.draw.rect(screen, CYAN, (250, y - 4, 300 * value, 8), border_radius=4)
                glow((250 + 300 * value, y), 22, CYAN, 0.7)
                pygame.draw.circle(screen, WHITE, (250 + 300 * value, y), 10)
                text(f"{round(value * 100)}%", 18, GREY, (575, y), "midleft")
            if self.back_to == "menu":
                text("Difficulty", 24, WHITE, (250, 430), "midleft")
                text("Lives", 24, WHITE, (250, 495), "midleft")
            if not music:
                text("No audio device found", 16, RED, (400, 550))
        else:
            self.game.draw(ticks)
            age = min(1, (pygame.time.get_ticks() - self.since) / 600)
            if state == "playing" and self.banner:
                self.panel(int(190 * min(1, self.banner / 30)))
                text(f"LEVEL {self.game.level}", 64, YELLOW, (400, 320), glow=PINK)
                text("GET READY", 22, CYAN, (400, 385))
            elif state == "paused":
                self.panel(200)
                text("PAUSED", 56, CYAN, (400, 190), glow=BLUE)
            elif state in ("lost", "won"):
                self.panel(int(225 * age))
                drop = (1 - age) ** 3 * -120
                won = state == "won"
                text("VICTORY!" if won else "GAME OVER", 68, YELLOW if won else RED,
                     (400, 180 + drop), glow=PINK if won else PURPLE)
                if won:
                    for x, colour in ((355, YELLOW), (445, CYAN)):
                        jump = -abs(math.sin(ticks * 0.006 + x)) * 25
                        draw_runner((x, 285 + jump), colour, ticks, size=50)
                else:
                    draw_drone((400, 270), RED, ticks)
                text("FINAL SCORE", 18, GREY, (400, 345))
                text(f"{int(self.game.score * age):06}", 52, WHITE, (400, 390), glow=BLUE)
                record = self.game.score > self.game.start_best
                text("NEW HIGH SCORE!" if record else f"BEST  {settings['best']:06}", 22,
                     GREEN if record else PINK, (400, 445))
                draw_particles()

        for button in self.buttons:
            button.draw(self.mouse)

        if self.fade > 0:
            self.panel(self.fade)
            self.fade -= 15

    def present(self):
        offset = (0, 0)
        if self.shake:
            self.shake -= 1
            offset = (random.randint(-5, 5), random.randint(-5, 5))
        rect = self.view()
        window.fill(BLACK)
        window.blit(pygame.transform.smoothscale(screen, rect.size), rect.move(offset))
        pygame.display.flip()


def main():
    app = App()
    if music:
        update_music()
        music.play(loops=-1)
    while app.running:
        clock.tick(60)
        for event in pygame.event.get():
            app.handle(event)
        app.update(pygame.key.get_pressed())
        app.draw()
        app.present()
    save()
    pygame.quit()


if __name__ == "__main__":
    main()
    sys.exit()
