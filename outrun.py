import asyncio
import random
import time
import gc

from gui.core.colors import GREEN, BLACK, WHITE, RED, BLUE, YELLOW, CYAN, MAGENTA
from gui.core.colors import create_color, DARKGREEN, DARKBLUE, LIGHTRED
from gui.fonts import font10, arial35
from gui.core.ugui import Screen, ssd, display, Widget
from gui.core.writer import CWriter
from gui.widgets import Label
from gui.widgets.buttons import Button
from bdg.widgets.hidden_active_widget import HiddenActiveWidget
from bdg.asyncbutton import ButtonEvents, ButAct

# Screen dimensions
SCR_W = const(320)
SCR_H = const(170)

# Road geometry
HORIZON_Y = const(45)
ROAD_BOTTOM_W = const(260)
ROAD_TOP_W = const(40)
ROAD_CENTER_X = const(160)

# Player
PLAYER_Y = const(140)
PLAYER_W = const(20)
PLAYER_H = const(12)
PLAYER_MIN_X = const(60)
PLAYER_MAX_X = const(260)
PLAYER_SPEED = const(4)

# Game
FRAME_MS = const(67)  # ~15 FPS
MAX_OBSTACLES = const(4)
SPAWN_INTERVAL = const(25)  # frames between spawns

# Colors
SKY_BLUE = create_color(20, 40, 40, 120)
ROAD_GRAY = create_color(21, 80, 80, 80)
ROAD_GRAY2 = create_color(22, 70, 70, 70)
STRIPE_WHITE = create_color(23, 200, 200, 200)
GRASS_GREEN = create_color(24, 30, 100, 30)
GRASS_GREEN2 = create_color(25, 20, 80, 20)
CAR_RED = create_color(26, 220, 30, 30)
CAR_BLUE = create_color(27, 30, 30, 220)
CAR_YELLOW = create_color(28, 220, 220, 30)
SUN_YELLOW = create_color(29, 255, 200, 50)
HORIZON_PINK = create_color(30, 180, 60, 120)
MOUNTAIN_COL = create_color(31, 60, 30, 80)
DARKRED = create_color(32, 140, 0, 0)

OBS_COLORS = [CAR_RED, CAR_BLUE, CAR_YELLOW, MAGENTA]


class Obstacle:
    __slots__ = ('x', 'z', 'color', 'lane')

    def __init__(self, lane, color):
        self.lane = lane  # -1 left, 0 center, 1 right
        self.z = 0.0  # 0=horizon, 1=bottom
        self.color = color
        # Convert lane to x offset from center
        self.x = lane * 0.3


class OutrunWidget(Widget):
    """Custom widget that renders the entire Outrun game scene."""

    def __init__(self, writer, row, col, width, height, game):
        super().__init__(writer, row, col, width, height, BLACK, BLACK, False, False)
        self.game = game

    def show(self):
        if super().show():
            self.game.render()


class OutrunGame:
    """Game logic and rendering for pseudo-3D Outrun racing."""

    def __init__(self):
        self.player_x = ROAD_CENTER_X
        self.speed = 2.0
        self.max_speed = 5.0
        self.score = 0
        self.distance = 0.0
        self.frame = 0
        self.obstacles = []
        self.running = False
        self.game_over = False
        self.scroll_offset = 0.0
        # Steer input: -1 left, 0 none, 1 right
        self.steer = 0
        self.accel = 0  # 1 accel, -1 brake, 0 coast
        # Curve system
        self.curve = 0.0        # current curve amount (-1 left, +1 right)
        self.curve_target = 0.0 # target curve to lerp toward
        self.curve_timer = 0    # frames until next curve change
        self._new_curve_target()

    def _new_curve_target(self):
        """Pick a new random curve direction and duration."""
        self.curve_target = random.uniform(-1.0, 1.0)
        self.curve_timer = random.randint(80, 200)

    def reset(self):
        self.player_x = ROAD_CENTER_X
        self.speed = 2.0
        self.score = 0
        self.distance = 0.0
        self.frame = 0
        self.obstacles.clear()
        self.running = True
        self.game_over = False
        self.scroll_offset = 0.0
        self.steer = 0
        self.accel = 0
        self.curve = 0.0
        self.curve_target = 0.0
        self.curve_timer = 0
        self._new_curve_target()

    def update(self):
        if not self.running:
            return

        # Acceleration / braking
        if self.accel > 0:
            self.speed = min(self.max_speed, self.speed + 0.08)
        elif self.accel < 0:
            self.speed = max(0.5, self.speed - 0.12)
        else:
            # Coast - slight deceleration
            if self.speed > 2.0:
                self.speed -= 0.02

        # Update curve - smoothly lerp toward target
        self.curve_timer -= 1
        if self.curve_timer <= 0:
            self._new_curve_target()
        lerp_speed = 0.02
        if self.curve < self.curve_target:
            self.curve = min(self.curve_target, self.curve + lerp_speed)
        elif self.curve > self.curve_target:
            self.curve = max(self.curve_target, self.curve - lerp_speed)

        # Centrifugal force - curve pushes player to the outside
        if self.speed > 0.5:
            self.player_x += self.curve * self.speed * 0.3

        # Steering
        if self.steer != 0:
            self.player_x += self.steer * PLAYER_SPEED
        self.player_x = int(max(PLAYER_MIN_X, min(PLAYER_MAX_X, self.player_x)))

        # Scroll road markings
        self.scroll_offset += self.speed * 0.03
        if self.scroll_offset >= 1.0:
            self.scroll_offset -= 1.0

        # Distance and score
        self.distance += self.speed * 0.1
        self.score = int(self.distance)

        # Spawn obstacles
        self.frame += 1
        spawn_rate = max(12, SPAWN_INTERVAL - self.score // 50)
        if self.frame % spawn_rate == 0 and len(self.obstacles) < MAX_OBSTACLES:
            lane = random.choice([-1, 0, 1])
            color = random.choice(OBS_COLORS)
            self.obstacles.append(Obstacle(lane, color))

        # Move obstacles toward player
        speed_factor = self.speed * 0.018
        to_remove = []
        for i, obs in enumerate(self.obstacles):
            obs.z += speed_factor
            if obs.z > 1.1:
                to_remove.append(i)

        for i in reversed(to_remove):
            self.obstacles.pop(i)

        # Collision detection
        for obs in self.obstacles:
            if obs.z > 0.75 and obs.z < 0.95:
                curve_off = int(self.curve * obs.z * obs.z * 120)
                obs_screen_x = ROAD_CENTER_X + curve_off + int(obs.x * self._road_half_w(obs.z))
                obs_w = int(self._scale_at_z(obs.z) * 18)
                if abs(self.player_x - obs_screen_x) < (PLAYER_W // 2 + obs_w // 2):
                    self.running = False
                    self.game_over = True

    def _road_half_w(self, z):
        """Half-width of road at depth z (0=horizon, 1=bottom)."""
        return (ROAD_TOP_W // 2) + z * ((ROAD_BOTTOM_W - ROAD_TOP_W) // 2)

    def _scale_at_z(self, z):
        """Scale factor at given depth."""
        return 0.2 + z * 0.8

    def render(self):
        """Draw the complete game scene."""
        # Sky gradient
        display.fill_rect(0, 0, SCR_W, HORIZON_Y, SKY_BLUE)

        # Sun
        display.fillcircle(240, 20, 12, SUN_YELLOW)

        # Mountains silhouette
        self._draw_mountains()

        # Horizon glow line
        display.line(0, HORIZON_Y - 1, SCR_W, HORIZON_Y - 1, HORIZON_PINK)

        # Draw road and grass strips
        num_strips = SCR_H - HORIZON_Y
        curve = self.curve
        for i in range(num_strips):
            y = HORIZON_Y + i
            z = i / num_strips  # 0 at horizon, 1 at bottom

            # Curve offset: increases with z^2 for realistic perspective
            cx = ROAD_CENTER_X + int(curve * z * z * 120)

            # Road width at this depth
            half_w = int(self._road_half_w(z))
            road_left = max(0, cx - half_w)
            road_right = min(SCR_W, cx + half_w)

            # Alternating grass colors (scrolling)
            stripe_idx = int((z * 12) + self.scroll_offset * 12)
            grass_c = GRASS_GREEN if stripe_idx % 2 == 0 else GRASS_GREEN2

            # Draw grass on both sides
            if road_left > 0:
                display.fill_rect(0, y, road_left, 1, grass_c)
            if road_right < SCR_W:
                display.fill_rect(road_right, y, SCR_W - road_right, 1, grass_c)

            # Alternating road colors
            road_c = ROAD_GRAY if stripe_idx % 2 == 0 else ROAD_GRAY2
            display.fill_rect(road_left, y, road_right - road_left, 1, road_c)

            # Center line dashes (scrolling)
            dash_idx = int((z * 8) + self.scroll_offset * 8)
            if dash_idx % 2 == 0 and z > 0.05:
                lw = max(1, int(z * 3))
                display.fill_rect(cx - lw // 2, y, lw, 1, STRIPE_WHITE)

            # Road edge lines
            if z > 0.03:
                ew = max(1, int(z * 2))
                display.fill_rect(road_left, y, ew, 1, WHITE)
                display.fill_rect(road_right - ew, y, ew, 1, WHITE)

        # Draw obstacles
        for obs in self.obstacles:
            if obs.z > 0.02 and obs.z < 1.05:
                self._draw_car(obs)

        # Draw player car
        self._draw_player()

        # Game over overlay - use CWriter for proper text
        if self.game_over:
            bx, by, bw, bh = 40, 30, 240, 110
            display.fill_rect(bx, by, bw, bh, BLACK)
            display.rect(bx, by, bw, bh, RED)
            display.rect(bx + 1, by + 1, bw - 2, bh - 2, RED)

            wri_big = CWriter(ssd, arial35, RED, BLACK, verbose=False)
            wri_score = CWriter(ssd, arial35, WHITE, BLACK, verbose=False)
            wri_hint = CWriter(ssd, font10, CYAN, BLACK, verbose=False)

            # "CRASH!" centered
            txt = "CRASH!"
            tw = wri_big.stringlen(txt)
            CWriter.set_textpos(ssd, by + 8, bx + (bw - tw) // 2)
            wri_big.printstring(txt)

            # Score centered
            stxt = str(self.score)
            sw = wri_score.stringlen(stxt)
            CWriter.set_textpos(ssd, by + 48, bx + (bw - sw) // 2)
            wri_score.printstring(stxt)

            # "Press A or B" hint
            htxt = "Press A or B"
            hw = wri_hint.stringlen(htxt)
            CWriter.set_textpos(ssd, by + bh - 20, bx + (bw - hw) // 2)
            wri_hint.printstring(htxt)

    def _draw_mountains(self):
        """Simple mountain silhouette at horizon."""
        peaks = [(0, 40), (40, 20), (80, 30), (120, 15), (160, 25),
                 (200, 10), (240, 28), (280, 18), (320, 35)]
        for i in range(len(peaks) - 1):
            x1, h1 = peaks[i]
            x2, h2 = peaks[i + 1]
            # Fill triangle-ish mountain shape
            for x in range(x1, x2):
                t = (x - x1) / max(1, x2 - x1)
                h = int(h1 + t * (h2 - h1))
                top = HORIZON_Y - h
                display.fill_rect(x, top, 1, h, MOUNTAIN_COL)

    def _draw_car(self, obs):
        """Draw an obstacle car at its current depth."""
        z = obs.z
        scale = self._scale_at_z(z)
        screen_y = int(HORIZON_Y + z * (SCR_H - HORIZON_Y))
        curve_off = int(self.curve * z * z * 120)
        screen_x = ROAD_CENTER_X + curve_off + int(obs.x * self._road_half_w(z))

        w = max(4, int(scale * 18))
        h = max(3, int(scale * 10))

        x = screen_x - w // 2
        y = screen_y - h

        # Car body
        display.fill_rect(x, y, w, h, obs.color)
        # Windshield
        if h > 4:
            display.fill_rect(x + 1, y + 1, w - 2, h // 3, DARKBLUE)
        # Wheels
        if w > 6:
            ww = max(1, w // 6)
            display.fill_rect(x, y + h - 2, ww, 2, BLACK)
            display.fill_rect(x + w - ww, y + h - 2, ww, 2, BLACK)

    def _draw_player(self):
        """Draw the player's Ferrari."""
        x = int(self.player_x) - PLAYER_W // 2
        y = PLAYER_Y

        # Shadow
        display.fill_rect(x + 2, y + PLAYER_H + 1, PLAYER_W, 2, ROAD_GRAY2)

        # Ferrari body - red with curves
        display.fill_rect(x, y + 2, PLAYER_W, PLAYER_H - 2, RED)
        # Nose (narrower top)
        display.fill_rect(x + 2, y, PLAYER_W - 4, 3, RED)
        # Windshield
        display.fill_rect(x + 4, y + 2, PLAYER_W - 8, 3, CYAN)
        # Yellow Ferrari stripe down center
        display.fill_rect(x + PLAYER_W // 2 - 1, y, 2, PLAYER_H, YELLOW)
        # Side air intakes
        display.fill_rect(x, y + 4, 2, 3, BLACK)
        display.fill_rect(x + PLAYER_W - 2, y + 4, 2, 3, BLACK)
        # Rear diffuser
        display.fill_rect(x + 1, y + PLAYER_H - 1, PLAYER_W - 2, 1, DARKRED)
        # Wheels
        display.fill_rect(x - 2, y + 1, 3, 3, BLACK)
        display.fill_rect(x - 2, y + PLAYER_H - 4, 3, 3, BLACK)
        display.fill_rect(x + PLAYER_W - 1, y + 1, 3, 3, BLACK)
        display.fill_rect(x + PLAYER_W - 1, y + PLAYER_H - 4, 3, 3, BLACK)
        # Tail lights
        display.fill_rect(x + 1, y + PLAYER_H, 3, 1, RED)
        display.fill_rect(x + PLAYER_W - 4, y + PLAYER_H, 3, 1, RED)
        # Exhaust glow
        display.fill_rect(x + PLAYER_W // 2 - 2, y + PLAYER_H, 1, 1, YELLOW)
        display.fill_rect(x + PLAYER_W // 2 + 1, y + PLAYER_H, 1, 1, YELLOW)


class OutrunGameOverScr(Screen):

    def __init__(self, score):
        super().__init__()

        wri_big = CWriter(ssd, arial35, RED, BLACK, verbose=False)
        Label(wri_big, 10, 1, SCR_W - 2, justify=Label.CENTRE).value("GAME OVER")

        wri_score = CWriter(ssd, arial35, WHITE, BLACK, verbose=False)
        Label(wri_score, 55, 1, SCR_W - 2, justify=Label.CENTRE).value(f"{score}")

        wri = CWriter(ssd, font10, CYAN, BLACK, verbose=False)
        Label(wri, 95, 1, SCR_W - 2, justify=Label.CENTRE).value("Distance")

        Button(wri, 125, 55, width=90, height=24, text="Restart",
               callback=self._restart)
        Button(wri, 125, 175, width=90, height=24, text="Quit",
               callback=self._quit)

    def _quit(self, *args):
        Screen.back()

    def _restart(self, *args):
        Screen.change(OutrunGameScr, mode=Screen.REPLACE)


class OutrunGameScr(Screen):

    def __init__(self):
        super().__init__()
        self.wri = CWriter(ssd, font10, GREEN, BLACK, verbose=False)
        HiddenActiveWidget(self.wri)

        self.game = OutrunGame()
        self.game.reset()

        self.widget = OutrunWidget(self.wri, 0, 0, SCR_W - 2, SCR_H - 2, self.game)

        # HUD labels on top of game
        self.wri_hud = CWriter(ssd, font10, WHITE, BLACK, verbose=False)
        self.lbl_score = Label(self.wri_hud, 2, 2, 78)
        self.lbl_speed = Label(self.wri_hud, 2, SCR_W - 82, 78, justify=Label.RIGHT)

        ev_subset = ButtonEvents.get_event_subset([
            ("btn_l", ButAct.ACT_PRESS),
            ("btn_l", ButAct.ACT_RELEASE),
            ("btn_r", ButAct.ACT_PRESS),
            ("btn_r", ButAct.ACT_RELEASE),
            ("btn_u", ButAct.ACT_PRESS),
            ("btn_u", ButAct.ACT_RELEASE),
            ("btn_d", ButAct.ACT_PRESS),
            ("btn_d", ButAct.ACT_RELEASE),
            ("btn_a", ButAct.ACT_PRESS),
            ("btn_a", ButAct.ACT_RELEASE),
            ("btn_b", ButAct.ACT_PRESS),
            ("btn_b", ButAct.ACT_LONG),
        ])
        self.be = ButtonEvents(ev_subset)
        self._gt = None
        self._bt = None

    def after_open(self):
        if not self._gt or self._gt.done():
            self._gt = self.reg_task(self._game_loop(), True)
        if not self._bt or self._bt.done():
            self._bt = self.reg_task(self._btn_handler(), True)

    def on_hide(self):
        self.game.running = False

    async def _btn_handler(self):
        async for btn, ev in self.be.get_btn_events():
            if ev == ButAct.ACT_LONG and btn == "btn_b":
                self.game.running = False
                await asyncio.sleep_ms(100)
                Screen.back()
                return

            if self.game.game_over:
                if ev == ButAct.ACT_PRESS and btn in ("btn_a", "btn_b"):
                    await asyncio.sleep_ms(150)
                    Screen.change(
                        OutrunGameOverScr,
                        mode=Screen.REPLACE,
                        kwargs={"score": self.game.score},
                    )
                    return
                continue

            # Steering
            if btn == "btn_l":
                self.game.steer = -1 if ev == ButAct.ACT_PRESS else 0
            elif btn == "btn_r":
                self.game.steer = 1 if ev == ButAct.ACT_PRESS else 0

            # Acceleration
            if btn in ("btn_u", "btn_a"):
                self.game.accel = 1 if ev == ButAct.ACT_PRESS else 0
            elif btn == "btn_d":
                self.game.accel = -1 if ev == ButAct.ACT_PRESS else 0

    async def _game_loop(self):
        await asyncio.sleep(0.5)

        while self.game.running:
            start = time.ticks_ms()

            self.game.update()

            # Force widget redraw
            self.widget.draw = True

            # Update HUD
            self.lbl_score.value(f"DST:{self.game.score}")
            spd = int(self.game.speed * 40)
            self.lbl_speed.value(f"{spd}km/h")

            elapsed = time.ticks_diff(time.ticks_ms(), start)
            sleep_time = max(10, FRAME_MS - elapsed)
            await asyncio.sleep_ms(sleep_time)

        # Game over - keep redrawing overlay until button press
        if self.game.game_over:
            self.lbl_score.value(f"SCORE:{self.game.score}")
            self.lbl_speed.value("Press A/B")
            while self.game.game_over:
                self.widget.draw = True
                await asyncio.sleep_ms(200)


def badge_game_config():
    return {
        "con_id": 7,
        "title": "Outrun",
        "screen_class": OutrunGameScr,
        "screen_args": (),
        "multiplayer": False,
        "description": "Pseudo-3D arcade racing game",
    }
