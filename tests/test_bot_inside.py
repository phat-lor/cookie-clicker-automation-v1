"""The whole bot playing the real game code through the mod, with no screen to look at."""

import threading
import time

import pytest
from real_game import BROWSER, RealGame
from test_inside import free_port, until

from cookie_clicker_automation_v1 import bot as bot_module
from cookie_clicker_automation_v1.bot import Bot
from cookie_clicker_automation_v1.inside import InsideGame
from cookie_clicker_automation_v1.settings import Settings

KEY = "b" * 40


@pytest.fixture
def playing(tmp_path, monkeypatch):
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    monkeypatch.setattr(bot_module, "config_folder", lambda: tmp_path)
    monkeypatch.setattr(bot_module, "can_see", lambda: False)
    settings = Settings(tmp_path / "settings.json")
    settings.change({"rate": 40})
    bot = Bot(settings)
    bot.inside = bot.suite.inside = InsideGame(bot.hear, free_port(), KEY, bot.game_left)
    thread = threading.Thread(target=bot.run, daemon=True)
    thread.start()
    game = RealGame(bot.inside.port, KEY)
    game.load_mod()
    until(lambda: bot.inside.connected)
    yield bot, game, settings
    bot.stop.set()
    thread.join(5)
    game.close()


def test_plays_by_itself(playing):
    bot, game, settings = playing
    until(lambda: bot.counts["bought"] >= 2, 25)  # earned by clicking, starting from nothing
    assert game.js("Game.BuildingsOwned") >= 1
    assert bot.status()["state"] == "running" and bot.status()["inside"]

    game.js("new Game.shimmer('golden', {noWrath: true}); 1")
    until(lambda: bot.counts["golden cookie"] == 1, 3)

    bot.handle({"do": "pause"})
    time.sleep(0.5)
    clicks = game.js("Game.cookieClicks")
    owned = game.js("Game.BuildingsOwned")
    game.js("Game.cookies = 1e6; 1")
    time.sleep(1.5)
    assert (game.js("Game.cookieClicks"), game.js("Game.BuildingsOwned")) == (clicks, owned)

    settings.change({"buying": "ask"})
    bot.handle({"do": "start"})
    until(lambda: (bot.status()["next"] or {}).get("ask"))
    time.sleep(1)
    assert game.js("Game.BuildingsOwned") == owned
    before = bot.counts["bought"]
    bot.handle({"do": "buy", "name": bot.status()["next"]["name"]})
    until(lambda: bot.counts["bought"] == before + 1)


def test_waits_when_the_game_closes_and_carries_on_after(playing):
    bot, game, _ = playing
    game.call("Page.navigate", url="about:blank")
    until(lambda: not bot.inside.connected)
    until(lambda: bot.status()["state"] == "no window")
