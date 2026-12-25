import time
from types import SimpleNamespace

import pytest

from cookie_clicker_automation_v1 import suite as suite_module
from cookie_clicker_automation_v1.settings import Settings
from cookie_clicker_automation_v1.suite import Suite, say_when


@pytest.fixture
def pair(tmp_path):
    sent = []
    inside = SimpleNamespace(number=1, latest={}, order=lambda **o: sent.append(o) or True)
    settings = Settings(tmp_path / "settings.json")
    return Suite(settings, inside), settings, inside, sent


def test_sends_choices_once_and_again_after_a_reconnect(pair):
    suite, settings, inside, sent = pair
    suite.sync()
    suite.sync()
    assert len(sent) == 1 and sent[0]["values"]["blatant"] is False
    settings.change({"extras": {"auto_garden": True}})
    suite.sync()
    assert sent[-1]["values"]["extras"] == {"auto_garden": True} and len(sent) == 2
    inside.number = 2
    suite.sync()
    assert len(sent) == 3


def test_pausing_holds_every_feature_but_keeps_the_sandbox(pair):
    suite, settings, _, sent = pair
    settings.change({"blatant": True, "extras": {"auto_garden": True, "blatant_speed": 10}})
    suite.sync(running=True)
    suite.sync(running=False)
    assert sent[-1]["values"]["extras"] == {} and sent[-1]["values"]["blatant"] is True and sent[-1]["values"]["paused"] is True
    suite.sync(running=True)
    assert sent[-1]["values"]["extras"] == {"auto_garden": True, "blatant_speed": 10}
    assert settings.extras == {"auto_garden": True, "blatant_speed": 10}  # nothing the player chose is lost


def test_blatant_switches_off_when_the_game_leaves(pair, monkeypatch):
    suite, settings, _, _ = pair
    clock = [100.0]
    monkeypatch.setattr(suite_module.time, "monotonic", lambda: clock[0])
    settings.change({"blatant": True, "blatant_real": True})
    suite.hear({"type": "suite", "blatant": True, "sandbox": False})
    suite.forget()
    clock[0] += 4
    suite.wait_for_return()
    assert settings.blatant and settings.blatant_real  # the mod keeps everything through such a short break, too
    clock[0] += 2
    suite.wait_for_return()
    assert not settings.blatant and not settings.blatant_real and not suite.sandboxed


def test_a_short_break_or_a_hanging_game_does_not_switch_blatant_off(pair, monkeypatch):
    suite, settings, inside, sent = pair
    clock = [100.0]
    monkeypatch.setattr(suite_module.time, "monotonic", lambda: clock[0])
    settings.change({"blatant": True})
    inside.latest = {"blatant": True, "asked": True}
    suite.sync()
    inside.latest = {}
    suite.forget()
    clock[0] += 3
    inside.number += 1
    suite.sync()  # back again, and the game hangs for a while before it says anything
    for _ in range(20):
        clock[0] += 0.5
        suite.sync()
    assert settings.blatant and sent[-1]["values"]["blatant"]
    inside.latest = {"blatant": False, "asked": True}  # it was reloaded meanwhile, so it refuses
    suite.sync()
    assert not settings.blatant


def test_only_offered_actions_are_passed_on(pair):
    suite, _, _, sent = pair
    suite.hear({"type": "catalogue", "items": [{"id": "blatant_lumps", "type": "action"}, {"id": "auto_x", "type": "toggle"}]})
    assert suite.act("blatant_lumps", 5) and [order["do"] for order in sent] == ["suite", "act"]  # choices first
    assert sent[-1] == {"do": "act", "id": "blatant_lumps", "value": 5}
    assert not suite.act("auto_x") and not suite.act("anything_else")
    assert not suite.vault("wipe") and suite.vault("keep")


def test_restore_points_are_put_into_words(pair):
    suite, *_ = pair
    suite.hear({"type": "suite", "vault": [{"id": "a", "time": time.time() * 1000, "label": "Before blatant", "cookies": 1.5e9}]})
    point = suite.status()["vault"][0]
    assert point["time_text"].startswith("Today") and point["cookies_text"] == "1.50 billion"
    noon = time.mktime((2026, 12, 25, 12, 0, 0, 0, 0, -1))
    assert say_when(noon - 86400, noon) == "Yesterday 12:00"
    assert say_when(noon - 4 * 86400, noon) == "21 Dec 12:00"


def test_calls_the_player_once_per_event(tmp_path, monkeypatch):
    from cookie_clicker_automation_v1 import bot as bot_module

    monkeypatch.setattr(bot_module, "config_folder", lambda: tmp_path)
    monkeypatch.setattr(bot_module, "can_see", lambda: False)
    settings = Settings(tmp_path / "settings.json")
    bot = bot_module.Bot(settings)
    combo = {"type": "state", "bank": 1, "boost": 700, "waiting": {"golden cookie": 1}}
    bot.hear(combo)
    assert not bot.events  # both alerts are off by default
    settings.change({"alert_combo": True, "alert_golden": True, "golden_first": True})
    for _ in range(3):
        bot.hear(combo)
    assert [e["kind"] for e in bot.events] == ["alert", "alert"]
    bot.hear({"type": "state", "bank": 1})
    bot.hear(combo)
    assert len(bot.events) == 4
    settings.change({"golden_first": False})  # then the bot takes it at once, and none is waiting for the player
    bot.hear({"type": "state", "bank": 1})
    bot.hear(combo)
    assert len(bot.events) == 5 and "combo" in bot.events[-1]["text"]


def test_player_gets_the_first_go_at_golden_cookies(tmp_path, monkeypatch):
    from cookie_clicker_automation_v1 import screen

    clock = [100.0]
    monkeypatch.setattr(screen.time, "monotonic", lambda: clock[0])
    settings = Settings(tmp_path / "settings.json")
    settings.change({"golden_first": True})
    player = screen.ScreenPlayer(SimpleNamespace(settings=settings))
    popped = []
    player.pop = popped.append
    cookie = SimpleNamespace(kind="golden cookie", x=300, y=300)
    for second in range(12):
        clock[0] = 100.0 + second
        player.catch(cookie)
    assert len(popped) == 4  # only from the eighth second on
