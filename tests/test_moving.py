"""Let reindeer run across a pretend game window, as they do in the game, and see how many are caught."""

import math
import random
import threading
import time

import cv2
import numpy as np
import pytest
from test_vision import background, paste

from cookie_clicker_automation_v1 import bot as bot_module
from cookie_clicker_automation_v1 import screen as screen_module
from cookie_clicker_automation_v1.art import find_art
from cookie_clicker_automation_v1.settings import Settings
from cookie_clicker_automation_v1.vision import load_art

FPS, RUN = 30, 4.0  # steps of the game a second, and seconds a reindeer stays


class Run:
    """One reindeer, moving by the game's own formula."""

    def __init__(self, art, width, height, number):
        self.art, self.width, self.number = art, width, number
        self.top = random.randint(0, height - 256)
        self.start = time.monotonic()
        self.caught_at = math.inf

    def place(self, now):
        """Centre, size and tilt at this moment, or None when it isn't there."""
        life = math.ceil(FPS * RUN) - int((now - self.start) * FPS)
        if now >= self.caught_at or life <= 0:
            return None
        x = -128 + self.width * (1 - life / (FPS * RUN)) + 83.5
        y = self.top - abs(math.sin(life * 0.1)) * 128 + 106
        return x, y, 1 + math.sin(self.number * 0.53) * 0.1, -math.sin(life * 0.2 + 0.3) * 10

    def hit(self, x, y, now):
        place = self.place(now)
        if place and abs(x - place[0]) < 83 * place[2] and abs(y - place[1]) < 106 * place[2]:
            self.caught_at = min(self.caught_at, now)


class PretendWindow:
    """Draws only once every `beat` seconds and handles clicks at its next beat, like a busy game does."""

    run = None
    frames = ()
    beat = 1 / 30
    window = "pretend"

    def steps(self, now):
        """When the game last drew, and when it will handle a click. A busy game isn't regular."""
        number = int(now / self.beat)
        moments = [(n + 0.35 * math.sin(n * 12.9898)) * self.beat for n in range(number - 1, number + 4)]
        return max(m for m in moments if m <= now), min(m for m in moments if m > now)

    def find(self):
        return True

    def capture(self):
        time.sleep(0.01)
        image = random.choice(self.frames).copy()
        drawn = self.steps(time.monotonic())[0]
        place = self.run and drawn > self.run.start and self.run.place(drawn)
        if place:
            x, y, size, tilt = place
            paste(image, self.run.art, x, y, size, tilt)
        return image

    def click(self, x, y):
        run = PretendWindow.run
        if run:
            run.hit(x, y, self.steps(time.monotonic())[1])
        return True

    def title(self):
        return "1,000 cookies - Cookie Clicker"

    def area(self):
        return 0, 0, self.frames[0].shape[1], self.frames[0].shape[0]

    def player_is_busy(self, quiet):
        return False


def chase_all(tmp_path, monkeypatch, runs, frames, seed=0, beat=1 / 30):
    PretendWindow.beat = beat
    height, width = frames[0].shape[:2]
    random.seed(seed)
    monkeypatch.setattr(bot_module, "can_see", lambda: True)
    monkeypatch.setattr(bot_module, "game_on_screen", lambda: True)
    monkeypatch.setattr(bot_module, "config_folder", lambda: tmp_path)
    monkeypatch.setattr(screen_module.ScreenPlayer, "open", staticmethod(PretendWindow))
    settings = Settings(tmp_path / "settings.json")
    settings.change({"big_cookie": False, "buying": "off", "presents": False})
    bot = bot_module.Bot(settings)
    PretendWindow.frames, PretendWindow.run = frames, None
    art = load_art(find_art() / "frostedReindeer.png")
    thread = threading.Thread(target=bot.watch, daemon=True)
    thread.start()
    caught = 0
    for number in range(runs):
        time.sleep(random.uniform(0.2, 0.9))
        run = PretendWindow.run = Run(art, width, height, number)
        while run.place(time.monotonic()):
            time.sleep(0.02)
        caught += run.caught_at < math.inf
    time.sleep(0.4)  # let it notice the last one is gone
    PretendWindow.run = None
    bot.stop.set()
    thread.join(5)
    return caught, bot


# In a wide window they run three times as fast, and the game manages only a few pictures a second.
@pytest.mark.parametrize("width,beat", [(1132, 1 / 30), (3412, 0.12)])
def test_catches_running_reindeer(tmp_path, monkeypatch, width, beat):
    caught, bot = chase_all(tmp_path, monkeypatch, 4, [cv2.resize(background(np.random.default_rng(3)), (width, 1382))], beat=beat)
    assert caught >= 3
    assert abs(bot.counts["reindeer"] - caught) <= 1
