"""On Steam the mods start before the save has arrived. The bot must never get to see the empty game from before."""

import time

import pytest
from real_game import BROWSER, KEY, free_port, heard, until
from steam_game import SteamGame, write_mod

from cookie_clicker_automation_v1 import install
from cookie_clicker_automation_v1.inside import InsideGame
from cookie_clicker_automation_v1.state import decode

pytestmark = pytest.mark.skipif(not BROWSER, reason="needs Chromium or Chrome")


@pytest.fixture
def bot():
    news = []
    link = InsideGame(news.append, free_port(), KEY)
    assert link.start()
    yield link, news
    link.stop()


def test_the_first_thing_the_bot_hears_is_the_loaded_game(bot):
    link, news = bot
    game = SteamGame(link.port, KEY)
    try:
        until(lambda: link.connected)
        game.js("Game.season = ''; Game.killShimmers(); Game.Earn(5e12); Game.Objects.Farm.getFree(30); Game.WriteSave(); 1")
        game.settle()
        for wait in (0, 1.5):  # Steam's cloud can take its time
            game.desktop.slow["cloud read"] = wait
            until(lambda: link.connected)
            news.clear()
            patched = game.js("Game.LoadSave.toString()")
            game.close_window()
            until(lambda: not link.connected)
            started = time.time()
            game.restart()
            until(lambda: link.connected)
            assert time.time() - started > wait
            first = heard(news, "state")[0]
            assert first["bank"] >= 5e12 and first["cps"] > 100
            assert link.state.buildings[2].owned == 30
            assert min(m["bank"] for m in heard(news, "state")) >= 5e12
            assert game.js("Game.LoadSave.toString()") == patched, "the game's own function is back in place"
            assert not game.errors
    finally:
        game.close()


def test_a_new_player_without_a_save_gets_going_too(bot):
    link, news = bot
    started = time.time()
    game = SteamGame(link.port, KEY)
    try:
        until(lambda: link.connected, 5)
        assert time.time() - started < 8
        assert heard(news, "state")[0]["bank"] < 1000
        clicks = game.js("Game.cookieClicks")
        link.click()
        until(lambda: game.js("Game.cookieClicks") == clicks + 1)
        assert not game.errors
    finally:
        game.close()


# Writes down what happens while the game starts.
WITNESS = """
function makeVault() {
    window.story = ['vault'];
    const tellSteam = Steam.justLoadedSave;
    Steam.justLoadedSave = () => { story.push('achievements'); tellSteam(); };
    return { list: () => [], sandboxed: () => false, holdSteam() {}, steamHeld: () => false,
        saveMark: () => 'cheated', loadMark: text => { story.push('mark ' + text); } };
}
function makeInsight() { story.push('parts'); return { read: () => [] }; }
"""


def test_the_vault_knows_about_a_marked_save_before_steam_hears_of_it(bot, tmp_path):
    link, _ = bot
    host = install.read("main.js").replace("__PORT__", str(link.port)).replace("__KEY__", KEY)
    folder = write_mod(tmp_path / "ours", f"(function () {{ {WITNESS} {host} }})();", AllowSteamAchievs=1)
    game = SteamGame(link.port, KEY, mods=[folder])
    try:
        until(lambda: link.connected)
        game.js("Game.WriteSave(); 1")
        game.settle()
        assert "cookie clicker automation v1:cheated;" in "|".join(decode(game.disk["save.cki"]))
        game.restart()
        until(lambda: link.connected)
        assert game.js("story") == ["vault", "mark cheated", "achievements", "parts"]
        assert not game.errors
    finally:
        game.close()
