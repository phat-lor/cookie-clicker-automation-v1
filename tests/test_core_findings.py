"""What a review of the core found. Each test names what should hold, and failed when it was written.

No browser, no window, no fixed port, and nothing of the player's is read or written.
"""

import json
import os
import socket
import threading
import time
from types import SimpleNamespace

import pytest
from fake_game import FakeGame, make_bot, save_text, until

from cookie_clicker_automation_v1 import bot as bot_module
from cookie_clicker_automation_v1 import buyer as buyer_module
from cookie_clicker_automation_v1 import log as log_module
from cookie_clicker_automation_v1.numbers import parse_cookies, short
from cookie_clicker_automation_v1.settings import Settings
from cookie_clicker_automation_v1.state import parse


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Orders:
    """Stands in for InsideGame and writes down every order."""

    def __init__(self, save=None, **latest):
        self.connected, self.number, self.sent, self.refused = True, 1, [], False
        self.heard_at = time.monotonic()
        self.latest = {"type": "state", "bank": 1e6, "cps": 100.0, "blatant": False} | latest
        self.state, self.state_number = parse(save or save_text()), 1

    def order(self, **order):
        self.sent.append(order)
        return True

    def look(self, full=False):
        return self.order(do="state", save=full)

    def pop(self, kinds, late=0):
        return self.order(do="pop", kinds=kinds, late=late)

    def click(self):
        return self.order(do="click")

    def buy(self, kind, name, most):
        return self.order(do="buy", kind=kind, name=name, most=most)

    def kinds(self):
        return [order["do"] for order in self.sent]


@pytest.fixture
def bot(tmp_path, monkeypatch):
    """A bot that is connected to nothing, one round of which can be played by hand."""
    monkeypatch.setattr(bot_module, "game_on_screen", lambda: None)
    bot = make_bot(tmp_path, 1)
    bot.inside = bot.suite.inside = Orders()
    bot.bank = 1e6
    return bot


@pytest.fixture
def playing(tmp_path):
    """A running bot and a function that connects a pretend game to it."""
    port, games = free_port(), []
    bot = make_bot(tmp_path, port, rate=5)
    thread = threading.Thread(target=bot.run, daemon=True)
    thread.start()
    time.sleep(0.2)

    def join(**options):
        games.append(FakeGame(port, **options))
        until(lambda: bot.inside.connected and bot.inside.number == len(games))
        return games[-1]

    yield bot, join, thread
    bot.stop.set()
    thread.join(5)
    for game in games:
        game.close()


# Harm to the player


def test_pausing_also_pauses_the_autopilot(bot):
    """Either the mod is told about the pause, or that every feature is off. (Fixed in the working copy at 11:34.)"""
    bot.settings.change({"extras": {"auto_round_up": True, "auto_ascend": "double"}})
    bot.running = False
    bot.play_inside(1)
    values = next(order["values"] for order in bot.inside.sent if order["do"] == "suite")
    assert values.get("paused") is True or not any(values["extras"].values())


def test_nothing_planned_in_the_sandbox_is_bought_for_real(bot):
    """The order to leave the sandbox and a purchase planned in it go out in the same round."""
    bot.settings.change({"blatant": True, "reserve_minutes": 120})
    bot.suite.hear({"type": "suite", "blatant": True, "sandbox": True})
    bot.inside.latest["blatant"] = True
    bot.suite.sync()
    bot.inside.state = parse(save_text(cookies=1e15, total=1e16, cps=1e6, owned=[50, 40, 30, 20]))
    bot.inside.state_number, bot.bank = 2, 1e15
    bot.inside.sent.clear()
    bot.settings.change({"blatant": False})
    bot.play_inside(1)
    after = bot.inside.kinds()[bot.inside.kinds().index("suite") :]
    assert "buy" not in after, "this lands on the real save, whatever the player keeps back there"


def test_a_refused_blatant_switch_goes_back_to_off(playing):
    """The mod can refuse, for instance while ascending. Otherwise the next change of any setting switches it on."""
    bot, join, _ = playing
    join(extra_state={"asked": True})  # like the mod after a refusal: every state goes on saying blatant is off
    bot.handle({"set": {"blatant": True}})
    until(lambda: bot.settings.blatant is False, 4)


def test_two_quick_presses_on_buy_buy_one(bot):
    bot.settings.change({"buying": "ask"})
    bot.play_inside(1)
    name = bot.buyer.summary(bot.bank)["name"]
    bot.handle({"do": "buy", "name": name})
    bot.play_inside(1)
    assert bot.inside.kinds().count("buy") == 1
    bot.buyer.answered(bot, {"name": name, "ok": True, "price": 100})
    bot.handle({"do": "buy", "name": name})  # the button is still there until the next status arrives
    owned = [10, 5]
    owned[["Cursor", "Grandma"].index(name)] += 1
    bot.inside.state = parse(save_text(owned=owned))
    for number in range(2, 8):
        bot.inside.state_number = number
        bot.play_inside(1)
    assert bot.inside.kinds().count("buy") == 1


def test_santa_leaves_what_the_player_keeps_back(bot):
    """`evolve` spends up to 11 quadrillion, or all there is, also with buying off and two hours of income to keep."""
    bot.settings.change({"buying": "off", "reserve_minutes": 120})
    bot.play_inside(0)
    bot.play_inside(20)
    for order in bot.inside.sent:
        assert order["do"] != "evolve" or order.get("keep")


def test_the_sandbox_is_never_counted_as_baked(bot):
    """The first full state from the sandbox can arrive up to a second before the news that this is one."""
    bot.track(parse(save_text(total=1e9, saved_at=time.time() - 2)))
    bot.settings.change({"blatant": True})
    bot.suite.sync()
    bot.inside.latest = {"type": "state", "blatant": True}
    bot.track(parse(save_text(total=1e15)))
    assert bot.session.earned < 1e9


# Getting stuck or dying quietly


def test_one_bad_round_does_not_end_the_bot(playing, monkeypatch):
    bot, join, thread = playing
    game, calls = join(bank=1e9), []
    real = buyer_module.choose

    def once_bad(*arguments):
        calls.append(1)
        if len(calls) == 1:
            raise OverflowError("math range error")  # what 5,080 of one building give
        return real(*arguments)

    monkeypatch.setattr(buyer_module, "choose", once_bad)
    time.sleep(2)
    assert thread.is_alive() and game.bought


def test_a_dead_terminal_does_not_end_the_bot(monkeypatch):
    """After `... & disown` and closing the window, or with the log on a full disk, print raises OSError."""
    monkeypatch.setattr("sys.stdout", open("/dev/full", "w"))  # noqa: SIM115
    log_module.log("hello")


def test_the_hud_goes_on_when_a_number_is_missing(bot):
    """JSON has no Infinity or NaN, so JavaScript sends null. Each failing status cuts the HUD off."""
    bot.inside.latest["cps"] = None
    assert json.dumps(bot.status())


def test_a_taken_port_is_tried_again(tmp_path):
    port = free_port()
    squatter = socket.create_server(("127.0.0.1", port))
    bot = make_bot(tmp_path, port)
    thread = threading.Thread(target=bot.run, daemon=True)
    thread.start()
    time.sleep(1)
    squatter.close()
    try:
        end = time.time() + 12
        while time.time() < end:
            try:
                FakeGame(port).close()
                return
            except OSError:
                time.sleep(0.5)
        raise AssertionError("the bot never listened again, and the player was told nothing")
    finally:
        bot.stop.set()
        thread.join(5)


def test_an_unreachable_display_does_not_stop_playing_through_the_mod(tmp_path, monkeypatch):
    monkeypatch.setenv("DISPLAY", ":77")
    monkeypatch.setattr(bot_module, "can_see", lambda: True)
    port = free_port()
    bot = make_bot(tmp_path, port, screen=True)
    thread = threading.Thread(target=_quiet, args=(bot.run,), daemon=True)
    thread.start()
    time.sleep(1)
    alive = thread.is_alive()
    bot.stop.set()
    thread.join(5)
    assert alive


def _quiet(job):
    try:
        job()
    except Exception:
        pass


def test_a_second_game_takes_over_and_the_first_is_let_go(playing):
    bot, join, _ = playing
    first = join(bank=1e9)
    bot.handle({"set": {"blatant": True}})
    first.say(type="suite", blatant=True, sandbox=True)
    until(lambda: bot.suite.sandboxed)
    join(bank=777, extra_state={"asked": True})  # it refuses, because it wasn't in blatant mode when the bot connected
    until(lambda: not bot.settings.blatant and not bot.suite.sandboxed)  # or it would carry over to a game that never had it
    try:
        first.say(type="state", bank=123456789, cps=5)
    except Exception:
        return  # the first one was hung up on, which is fine
    time.sleep(0.1)
    assert bot.bank == 777


# Settings and words


def test_a_damaged_settings_file_is_kept_aside(tmp_path):
    """One comma too many, and the next change from the HUD overwrites everything the player had set."""
    path = tmp_path / "settings.json"
    path.write_text('{"buying": "off", "rate": 40,}')
    settings = Settings(path)
    settings.change({"hud_tint": 0.5})
    assert any('"rate": 40' in file.read_text() for file in tmp_path.iterdir())


def test_settings_that_cannot_be_saved_do_not_cut_off_the_hud(tmp_path):
    if os.geteuid() == 0:
        pytest.skip("root can write anywhere")
    settings = Settings(tmp_path / "settings.json")
    os.chmod(tmp_path, 0o500)
    try:
        settings.change({"golden": False})
    finally:
        os.chmod(tmp_path, 0o700)
    assert settings.golden is False


def test_a_sleeping_game_is_not_called_running(bot):
    bot.inside.latest["asleep"] = True  # nothing is clicked or bought until the player wakes it up
    assert bot.describe() != "running" or "asleep" in json.dumps(bot.status()).replace('"asleep": true', "")


def test_your_turn_ends_when_there_is_nothing_to_wait_for(bot):
    bot.inside.connected = False
    bot.screen = SimpleNamespace(area=(0, 0, 1, 1), held_back=True, cookie=(1, 1))
    bot.settings.change({"big_cookie": False})  # nothing clicks the cookie, so nothing sets held_back again
    assert bot.describe() == "running"


def test_the_waiting_time_counts_clicks(bot):
    """At 45 clicks a second the early game goes ten times faster than the HUD says."""
    bot.settings.change({"rate": 45})
    bot.inside.state = parse(save_text(cookies=1, total=1000, cps=3, owned=[5, 3]))
    bot.inside.state_number, bot.bank = 2, 1
    bot.play_inside(1)
    summary = bot.buyer.summary(bot.bank)
    price = float(summary["price_text"].replace(",", ""))
    seconds = float(summary["detail"].split("about ")[1].split()[0])
    assert seconds < 2 * price / 45, f"{summary['detail']} for {price:.0f} cookies at 45 clicks a second"


def test_numbers_beyond_a_decillion():
    assert len(short(1.234e42)) < 20
    assert parse_cookies("1.234 undecillion cookies - Cookie Clicker") == pytest.approx(1.234e36)


def test_a_choice_reaches_the_game_before_the_action_that_uses_it(bot):
    bot.suite.hear({"type": "catalogue", "items": [{"id": "blatant_prestige_add", "type": "action"}]})
    bot.suite.sync()
    bot.inside.sent.clear()
    bot.handle({"set": {"extras": {"blatant_chips_amount": "thousand"}}})
    bot.handle({"do": "act", "id": "blatant_prestige_add"})
    assert bot.inside.kinds()[0] == "suite", "the action still used the amount from before"


def test_going_back_and_forth_between_restore_points_is_not_baking(bot):
    now = time.time()
    bot.track(parse(save_text(total=5e12, saved_at=now - 9)))
    bot.handle({"do": "vault", "what": "restore", "id": "old"})
    bot.track(parse(save_text(total=1e9, saved_at=now - 6)))
    bot.handle({"do": "vault", "what": "restore", "id": "new"})
    bot.track(parse(save_text(total=5e12, saved_at=now - 3)))
    assert bot.session.earned < 1e9


# Later additions


def test_a_refusal_is_taken_at_once(bot):
    bot.settings.change({"blatant": True})
    bot.suite.sync()
    bot.inside.latest |= {"asked": True, "blatant": False}
    bot.suite.sync()
    assert bot.settings.blatant is False


def test_cheating_for_real_is_not_counted_as_baking(bot):
    bot.track(parse(save_text(total=1e6, saved_at=time.time() - 9)))
    bot.settings.change({"blatant": True, "blatant_real": True})
    bot.inside.latest["blatant"] = True
    bot.track(parse(save_text(total=1e15, saved_at=time.time() - 6)))
    bot.caught("golden cookie")
    assert bot.session.earned == 0 and bot.counts["golden cookie"] == 0


def test_a_born_again_run_is_not_spoiled(bot):
    bot.inside.state = parse(save_text(total=500, clicks=0, raw_misc={29: "1"}))
    bot.inside.connection, bot.inside.latest, bot.inside.heard_at = object(), {"bank": 1}, time.monotonic()
    assert bot.spoils_run() and bot.describe() == "neverclick"
    bot.inside.state = parse(save_text(total=500, clicks=16, raw_misc={29: "1"}))
    assert not bot.spoils_run()
    bot.inside.state = parse(save_text(total=500, clicks=0))
    assert not bot.spoils_run()


def test_says_when_the_game_has_the_mod_switched_off(bot, monkeypatch):
    monkeypatch.setattr(bot_module, "mod_is_off", lambda save, name: True)
    bot.installed = True
    assert "Manage mods" in bot.help()


def test_waits_for_the_player_through_the_mod_too(bot):
    bot.settings.change({"yield_to_mouse": True})
    bot.inside.latest |= {"idle": 0.1}
    assert bot.player_is_playing()
    bot.inside.latest |= {"idle": 20, "held": False}
    assert not bot.player_is_playing()


def test_presents_wait_while_buying_is_off_and_cost_little_while_asking(bot):
    bot.play_inside(1)
    bot.settings.change({"buying": "ask"})
    assert bot.buyer.present_reserve(1000) == 900
    bot.settings.change({"buying": "off"})
    assert bot.buyer.present_reserve(1000) is None


def test_the_panel_never_claims_a_copy_before_the_game_confirms_it(bot):
    bot.settings.change({"blatant": True})
    bot.suite.sync()
    assert bot.suite.sandboxed  # counting is careful at once
    assert bot.status()["suite"]["sandbox"] is False  # but the player isn't told so yet
    bot.suite.hear({"type": "suite", "blatant": True, "sandbox": True})
    assert bot.status()["suite"]["sandbox"] is True
