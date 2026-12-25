"""What a security review found. Each test names what must hold; most were attacks that once worked."""

import hashlib
import hmac
import json
import math
import random
import re
import socket
import threading
import time
from pathlib import Path

import pytest
from real_game import BROWSER, KEY, RealGame, free_port, heard, until
from steam_game import SteamGame
from websockets.sync.server import serve

from cookie_clicker_automation_v1 import bot as bot_module
from cookie_clicker_automation_v1 import install
from cookie_clicker_automation_v1 import link as link_module
from cookie_clicker_automation_v1.inside import InsideGame
from cookie_clicker_automation_v1.settings import Settings

HUD = Path(install.__file__).parent / "hud"
OLDER = """Game.bakeryNameSet('Mine'); Game.fullDate = Game.startDate = Date.now() - 864e6; Game.Earn(5e6);
    Game.Objects.Cursor.getFree(20); Game.Upgrades['Reinforced index finger'].earn(); Game.WriteSave(1)"""
needs_browser = pytest.mark.skipif(not BROWSER, reason="needs Chromium or Chrome")


@pytest.fixture(scope="module")
def bakery():
    game = SteamGame(mods=[])
    try:
        return game.js(OLDER)
    finally:
        game.close()


@pytest.fixture
def linked(bakery):
    """The Steam build with our mod, connected, and a way to say what the player wants."""
    news, port = [], free_port()
    link = InsideGame(news.append, port, KEY)
    assert link.start()
    game = SteamGame(port, KEY, disk={"save.cki": bakery})
    until(lambda: link.connected)
    link.wish = lambda **v: link.order(do="suite", values={"blatant": False, "blatant_real": False, "hold_steam": True, "extras": {}} | v)
    link.wish()
    yield link, game, news
    game.close()
    link.stop()


# Who is on the other side


@needs_browser
def test_a_stranger_on_the_bots_port_learns_and_does_nothing(bakery):
    """While the bot is off, any program on the computer can listen where the game calls."""
    port, said = free_port(), []

    def stranger(connection):
        connection.send(json.dumps({"do": "suite", "values": {"blatant": False}}))
        connection.send(json.dumps({"do": "state", "save": True}))
        said.extend(json.loads(text) for text in connection)

    server = serve(stranger, "127.0.0.1", port, max_size=None)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    game = SteamGame(port, KEY, disk={"save.cki": bakery})
    try:
        until(lambda: said)
        time.sleep(3.5)  # it calls again, and still says no more
        assert {message["type"] for message in said} == {"hello"}
        assert all(set(message) == {"type", "nonce", "version"} for message in said)
        assert KEY not in json.dumps(said) and len({message["nonce"] for message in said}) == len(said)
        server.shutdown()
        news = []
        bot = InsideGame(news.append, port, KEY)
        until(bot.start)
        until(lambda: bot.connected)  # the real one is let in
        bot.stop()
    finally:
        game.close()


@needs_browser
def test_the_proof_is_the_one_everybody_uses():
    source = (install.FILES / "main.js").read_text(encoding="utf-8")
    part = source[source.index("	// ---- Knowing the bot"):source.index("	// ---- Starting up")]
    game, dice = RealGame(0, "x"), random.Random(5)
    try:
        for size in [0, 1, 40, 51, 52, 55, 56, 59, 60, 61, 64, 119, 120, 500]:
            nonce, key = "".join(dice.choices("abcdef0123456789é", k=size)), "".join(dice.choices("0123456789abcdef", k=48))
            ours = game.js(f"(() => {{ const KEY = '{key}'; {part}; return proof('bot', {json.dumps(nonce)}); }})()")
            assert ours == hmac.new(key.encode(), f"bot {nonce}".encode(), hashlib.sha256).hexdigest(), size
    finally:
        game.close()


@needs_browser
def test_another_key_gets_nowhere_and_the_player_hears_about_it(bakery):
    port, news = free_port(), []
    bot = InsideGame(news.append, port, "x" * 48)
    assert bot.start()
    game = SteamGame(port, KEY, disk={"save.cki": bakery})
    try:
        until(lambda: heard(news, "stranger"))
        assert not bot.connected and not heard(news, "state")
    finally:
        game.close()
        bot.stop()


def test_listens_again_after_its_door_was_broken():
    bot = InsideGame(lambda news: None, free_port(), KEY)
    assert bot.start()
    bot.server.shutdown()  # what running out of files ends in
    until(lambda: not bot.listening)
    until(bot.start)
    bot.stop()


# The player's save, restore points and achievements


@needs_browser
def test_a_copy_never_reaches_steam_whatever_is_switched_off(linked):
    link, game, news = linked
    link.wish(hold_steam=False)
    link.wish(hold_steam=False, blatant=True)
    until(lambda: any(m["sandbox"] for m in heard(news, "suite")))
    before = len(game.achievements)
    link.order(do="act", id="blatant_achievements_normal")
    time.sleep(2)
    game.settle()
    link.wish(hold_steam=False)
    until(lambda: not heard(news, "suite")[-1]["blatant"])
    game.settle()
    assert len(game.achievements) <= before + 3  # perhaps one or two that were really won meanwhile


@needs_browser
def test_a_crash_leaves_a_way_back(bakery):
    """The browser writes its storage down late. After a crash the save file is new, but restore points can be missing."""
    port, news = free_port(), []
    link = InsideGame(news.append, port, KEY)
    assert link.start()
    richer = SteamGame(mods=[], disk={"save.cki": bakery})
    try:
        time.sleep(0.5)
        cheated = richer.js("Game.Earn(1e15); Game.WriteSave(1)")
    finally:
        richer.close()
    game = SteamGame(port, KEY, disk={"save.cki": cheated}, storage={"CookieClickerLang": "EN", "CookieClickerGame": bakery})
    try:
        until(lambda: link.connected)
        link.order(do="suite", values={"blatant": False, "blatant_real": False, "hold_steam": True, "extras": {}})
        until(lambda: any(m["vault"] for m in heard(news, "suite")), 15)
        assert "Found after the game stopped" in heard(news, "suite")[-1]["vault"][0]["label"]
    finally:
        game.close()
        link.stop()


@needs_browser
def test_restore_points_the_player_made_stay_longest():
    game = RealGame(0, "x")
    try:
        game.js(f"localStorage.clear(); {OLDER}; {install.read('vault.js')}; window.vault = makeVault(() => 0); vault.keep('Stored by you'); 1")
        for _ in range(9):
            game.js("Game.Earn(1); vault.keep('Before ascending'); 1")
        labels = game.js("vault.list().map(point => point.label)")
        assert len(labels) == 8 and labels[-1] == "Stored by you"
    finally:
        game.close()


@pytest.fixture
def bot(tmp_path, monkeypatch):
    monkeypatch.setattr(bot_module, "config_folder", lambda: tmp_path)
    monkeypatch.setattr(bot_module, "can_see", lambda: False)
    return bot_module.Bot(Settings(tmp_path / "settings.json"))


def test_playing_for_real_is_a_new_decision_every_time(bot):
    bot.inside.connection, bot.inside.latest = object(), {"blatant": False}
    bot.handle({"set": {"blatant_real": True}})
    bot.handle({"set": {"blatant": True}})
    assert bot.settings.blatant_real and bot.settings.blatant
    bot.handle({"set": {"blatant": False}})
    assert not bot.settings.blatant_real
    bot.handle({"set": {"blatant_real": True}})
    assert not Settings(bot.settings.path).blatant_real


# The panel's connection where there are no socket files, as on Windows


@pytest.fixture
def door(tmp_path, monkeypatch):
    monkeypatch.setattr(link_module, "HAS_FILES", False)
    monkeypatch.setattr(link_module, "PATIENCE", 0.6)
    said = []
    link = link_module.Link(lambda: {"state": "running"}, said.append, tmp_path / "bot.address", 0.05)
    link.start()
    yield link, said
    link.stop()


def test_whoever_took_the_port_of_a_crashed_bot_is_not_believed(door):
    link, _ = door
    port, key = link.path.read_text().split()
    link.stop()
    told = []

    def pretend():
        client, _ = fake.accept()
        told.append(client.recv(200))
        client.sendall(b'{"state": "running"}\n')

    with socket.create_server(("127.0.0.1", 0)) as fake:
        threading.Thread(target=pretend, daemon=True).start()
        link.path.write_text(f"{fake.getsockname()[1]} {key}")  # what a crash leaves behind
        assert not link_module.send({}, link.path)
        time.sleep(0.2)
        assert not told  # it wasn't even given the old key


def test_strangers_at_the_panels_port_get_nothing_and_do_not_stay(door):
    link, said = door
    port = int(link.path.read_text().split()[0])
    before = threading.active_count()
    silent = [socket.create_connection(("127.0.0.1", port), timeout=2) for _ in range(20)]
    for first in (b'{"do": "quit"}\n', b"GET / HTTP/1.1\r\n\r\n", b"x" * 200_000):
        with socket.create_connection(("127.0.0.1", port), timeout=2) as client:
            try:
                client.sendall(first)
                assert client.recv(100) == b""
            except ConnectionError:
                pass
    assert not said
    until(lambda: threading.active_count() <= before)
    for one in silent:
        one.close()
    assert link_module.send({"n": 1}, link.path)
    until(lambda: said == [{"n": 1}])


# Odd values and odd words


def test_numbers_without_end_do_not_cost_the_player_the_panel(bot, monkeypatch):
    bot.inside.connection, bot.inside.latest = object(), {"bank": math.inf, "cps": math.nan}
    bot.bank = math.inf
    bot.session.minutes.extend([1.0, math.inf])
    monkeypatch.setattr(bot.buyer, "summary", lambda bank: 1 / 0)
    assert bot.status()["next"] is None and not bot.events  # once is no reason to bother anyone
    lines = []
    monkeypatch.setattr(bot_module, "log", lines.append)
    for _ in range(5):
        status = bot.status()
    json.dumps(status, allow_nan=False)
    assert sum("ZeroDivisionError" in line for line in lines) == 2  # in the log and for the player, once each
    assert status["bank_text"] == "endless" and status["next"] is None and status["settings"]


def test_words_from_the_game_are_never_markup():
    """Markup could make the panel fetch pictures from anywhere."""
    for file in HUD.rglob("*.qml"):
        text = file.read_text(encoding="utf-8")
        for kind in re.findall(r"^\s*(Text|TextEdit|TextInput|Label) \{\n(?:.*\n){0,2}", text, re.MULTILINE):
            assert kind != "Label"
        plain = len(re.findall(r"\bText \{", text))
        assert plain == text.count("textFormat: Text.PlainText"), file.name


def test_uninstall_copes_with_files_the_system_leaves(tmp_path):
    (tmp_path / "src").mkdir()
    folder = install.install(tmp_path)
    for name in (".DS_Store", "desktop.ini", "Thumbs.db"):
        (folder / name).write_text("x")
    assert install.uninstall(tmp_path) and not folder.exists()
