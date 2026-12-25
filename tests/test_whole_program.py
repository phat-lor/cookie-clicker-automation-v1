"""The program as the player starts it, playing the Steam build of the game, watched from where the panel sits."""

import json
import os
import subprocess
import sys
import time

import pytest
from real_game import BROWSER
from steam_game import SteamGame
from test_inside import free_port, until

from cookie_clicker_automation_v1 import art
from cookie_clicker_automation_v1.folders import NAME
from cookie_clicker_automation_v1.link import dial, send

START = """
import sys
from cookie_clicker_automation_v1 import inside
inside.InsideGame.__init__.__defaults__ = ({port}, *inside.InsideGame.__init__.__defaults__[1:])
sys.argv = ["suite", *{arguments}]
from cookie_clicker_automation_v1.cli import main
main()
"""


def older_save():
    """A bakery started some time ago, like the player's. In a brand-new one blatant mode waits for a minute."""
    game = SteamGame(mods=[])
    try:
        return game.js("""Game.fullDate = Date.now() - 2e9; Game.startDate = Date.now() - 1e9; Game.Earn(5000);
            Game.Objects.Cursor.getFree(12); Game.Objects.Grandma.getFree(5); Game.WriteSave(1)""")
    finally:
        game.close()


class Whole:
    def __init__(self, home):
        self.home, self.port = home, free_port()
        (home / "run").mkdir(mode=0o700)
        self.env = os.environ | {"XDG_CONFIG_HOME": str(home / "config"), "XDG_RUNTIME_DIR": str(home / "run")}
        self.env.pop("DISPLAY", None)  # until its game connects, the program would play the one on the player's screen
        self.socket = home / "run" / f"{NAME}.sock"
        self.program = self.start("--no-hud", "--rate", "30")
        until(self.socket.exists)
        self.lines = dial(self.socket).makefile()
        key = (home / "config" / NAME / "game-key").read_text()
        self.game = SteamGame(self.port, key, disk={"save.cki": older_save()})

    def start(self, *arguments):
        return subprocess.Popen([sys.executable, "-c", START.format(port=self.port, arguments=list(arguments))],
                                env=self.env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)

    def command(self, word):
        done = self.start(word)
        done.wait(10)
        return done.returncode, done.stdout.read()

    def news(self, wanted, seconds=10):
        """Read what the panel is told until it fits."""
        end = time.time() + seconds
        while time.time() < end:
            line = self.lines.readline()
            if not line:  # whoever stops reading for a while is hung up on, and the panel calls again
                self.lines = dial(self.socket).makefile()
                continue
            message = json.loads(line)
            if "catalogue" in message:
                self.catalogue = message["catalogue"]
            elif wanted(message):
                return message
        raise AssertionError("the panel never heard it")

    def say(self, **message):
        assert send(message, self.socket)


@pytest.fixture(scope="module")
def whole(tmp_path_factory):
    if not BROWSER or sys.platform == "win32":
        pytest.skip("needs Chromium or Chrome, on Linux or Mac")
    art.find_app()  # skips the tests on computers without the game, where the program would only say so and stop
    whole = Whole(tmp_path_factory.mktemp("w"))
    yield whole
    whole.program.kill()
    whole.game.close()


def test_never_sees_the_game_on_the_players_screen(whole):
    assert "DISPLAY" not in whole.env
    if sys.platform == "linux":
        with open(f"/proc/{whole.program.pid}/environ", "rb") as file:
            assert not any(line.startswith(b"DISPLAY=") for line in file.read().split(b"\0"))


def test_connects_plays_and_shows_everything(whole):
    status = whole.news(lambda s: s["inside"] and s["counts"].get("bought", 0) >= 2 and s["rate"] > 25, 25)
    assert status["state"] == "running" and status["rate"] <= 45  # 30 on average; it can be catching up
    tiers = {item["tier"] for item in whole.catalogue["items"]}
    assert tiers == {"autopilot", "blatant"} and len(whole.catalogue["items"]) > 100
    assert not status["suite"]["blatant"]
    whole.news(lambda s: s["insight"], 10)  # the first advice takes a few seconds


def test_pause_really_pauses(whole):
    assert whole.command("pause")[0] == 0
    whole.news(lambda s: s["state"] == "paused")
    time.sleep(0.5)
    before = whole.game.js("[Game.cookieClicks, Game.BuildingsOwned, Game.UpgradesOwned]")
    time.sleep(1.5)
    assert whole.game.js("[Game.cookieClicks, Game.BuildingsOwned, Game.UpgradesOwned]") == before
    whole.command("start")
    whole.news(lambda s: s["state"] == "running")


def test_blatant_on_a_copy_and_back_by_panic(whole):
    owned = whole.game.js("Game.BuildingsOwned")
    before = whole.game.disk["save.cki"]
    whole.say(set={"blatant": True, "extras": {"blatant_speed": 30}})
    whole.news(lambda s: s["suite"]["sandbox"])
    until(lambda: whole.game.disk["save.cki"] != before)  # going in stores the real game first
    saved = whole.game.disk["save.cki"]
    counted = whole.news(lambda s: True)["counts"]["big cookie"]
    time.sleep(2.5)
    whole.game.js("Game.WriteSave(); 1")
    time.sleep(0.4)
    assert whole.game.disk["save.cki"] == saved, "the real save was touched"
    assert whole.command("panic")[0] == 0
    status = whole.news(lambda s: not s["suite"]["blatant"] and not s["settings"]["blatant"])
    assert status["counts"]["big cookie"] < counted + 90, "clicks on the copy were counted"
    assert owned <= whole.game.js("Game.BuildingsOwned") < owned + 12
    whole.say(set={"extras": {"blatant_speed": 1}})


def test_survives_the_game_reloading(whole):
    whole.game.reload()
    whole.news(lambda s: not s["inside"], 15)
    status = whole.news(lambda s: s["inside"] and s["rate"] > 20, 20)
    assert not status["suite"]["blatant"]


def test_a_second_start_is_turned_away_and_quit_quits(whole):
    code, said = whole.command("run")
    assert code == 1 and "already running" in said
    assert whole.command("quit")[0] == 0
    assert whole.program.wait(8) == 0
    said = whole.program.stdout.read()
    assert "Traceback" not in said and "wrong" not in said, said[-1500:]
    code, said = whole.command("pause")
    assert code == 1 and "isn't running" in said
