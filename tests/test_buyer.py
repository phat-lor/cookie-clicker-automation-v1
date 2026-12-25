import threading
import time
from collections import Counter
from types import SimpleNamespace

import pytest

from cookie_clicker_automation_v1 import buyer as module
from cookie_clicker_automation_v1.buyer import Buyer
from cookie_clicker_automation_v1.settings import Settings
from cookie_clicker_automation_v1.state import Building, load_state
from cookie_clicker_automation_v1.store import Item, Store
from cookie_clicker_automation_v1.strategy import Purchase


class FakeGame:
    """Stands in for the window: a click on the right spot takes the price from the bank."""

    def __init__(self, bank, price):
        self.bank, self.price, self.clicks = bank, price, []

    def title(self):
        return f"{self.bank:,} cookies - Cookie Clicker"

    def capture(self):
        return "picture"

    def hover(self, x, y):
        pass

    def click(self, x, y):
        self.clicks.append((x, y))
        self.bank -= self.price


@pytest.fixture
def setup(monkeypatch, tmp_path):
    settings = Settings(tmp_path / "settings.json")
    settings.change({"lucky_bank": False})  # tested in test_coach.py
    shop = Buyer(settings, tmp_path)
    shop.refresh = lambda: None
    shop.save_time = time.time() + 1
    shop.state = SimpleNamespace(cps=100.0, buildings=(Building(5, 0), Building(5, 0)))
    store = {"now": Store([Item(0, 10, 10, True), Item(1, 10, 70, True)], [Item(0, 5, 5, True)], True, 1, (0, 0), (0, 0))}
    plan = {"now": Purchase("building", "Grandma", 1, 1000, "adds a lot", False, "buildings")}
    monkeypatch.setattr("cookie_clicker_automation_v1.store.read_store", lambda image: store["now"])
    monkeypatch.setattr(module, "choose", lambda *a: plan["now"] if shop.allowed(plan["now"]) else None)
    monkeypatch.setattr(module, "replace", lambda obj, **kw: SimpleNamespace(**(vars(obj) | kw)) if isinstance(obj, SimpleNamespace) else Building(kw["owned"], obj.level))
    game = FakeGame(5000, 1000)
    bot = SimpleNamespace(bank=5000, bank_time=1.0, income=0.0, running=True, click_lock=threading.Lock(), stop=threading.Event(),
                          counts=Counter(), note=lambda *a: None, holding=False,
                          screen=SimpleNamespace(busy=lambda w: False))
    bot.tally = lambda kind, text="", amount=1: bot.counts.update({kind: amount})
    return shop, settings, bot, game, store, plan


def test_buys_the_right_building_and_remembers(setup):
    shop, _, bot, game, *_ = setup
    shop.step(bot, game)
    assert game.clicks == [(10, 70)]
    shop.step(bot, game)
    assert bot.counts["bought"] == 0  # the title hasn't refreshed yet
    bot.bank, bot.bank_time = game.bank, time.monotonic() + 1
    shop.step(bot, game)
    assert shop.state.buildings[1].owned == 6 and bot.counts["bought"] == 1


@pytest.mark.parametrize("change", [{"buying": False}, {"buying": None}, {"amount": 10}])
def test_never_clicks_unless_the_store_is_set_to_buy_one(setup, change):
    shop, _, bot, game, store, _ = setup
    store["now"] = Store(**(vars(store["now"]) | change))
    shop.step(bot, game)
    assert game.clicks == [] and shop.hint


def test_an_ignored_click_is_not_counted(setup):
    shop, _, bot, game, *_ = setup
    shop.step(bot, game)
    bot.bank_time = time.monotonic() + 1  # refreshed, but the bank didn't drop
    shop.step(bot, game)
    shop.pending = (*shop.pending[:3], time.monotonic() - 6)
    shop.step(bot, game)
    assert bot.counts["bought"] == 0 and shop.pending is None and shop.not_before > time.monotonic() + 5


def test_ask_mode_waits_for_a_yes(setup):
    shop, settings, bot, game, *_ = setup
    settings.change({"buying": "ask"})
    shop.step(bot, game)
    assert game.clicks == []
    shop.approve("Grandma")
    shop.step(bot, game)
    assert len(game.clicks) == 1


def test_keeps_the_reserve_and_respects_pause(setup):
    shop, settings, bot, game, *_ = setup
    settings.change({"reserve_minutes": 1})  # 6,000 cookies at 100 a second
    shop.step(bot, game)
    settings.change({"reserve_minutes": 0})
    bot.running = False
    shop.step(bot, game)
    assert game.clicks == []


def test_never_buys_research(setup):
    shop, _, bot, game, _, plan = setup
    plan["now"] = Purchase("upgrade", "Bingo center", 0, 10, "", False, "research")
    shop.step(bot, game)
    assert game.clicks == [] and shop.target is None


def test_upgrades_wait_for_a_fresh_save(setup):
    shop, _, bot, game, _, plan = setup
    plan["now"] = Purchase("upgrade", "Sugar gas", 0, 1000, "adds a lot", False, "upgrades")
    shop.changed = True
    shop.step(bot, game)
    assert game.clicks == []
    shop.changed = False
    shop.step(bot, game)
    assert game.clicks == [(5, 5)]
    bot.bank, bot.bank_time = game.bank, time.monotonic() + 1
    shop.step(bot, game)
    assert shop.skipped["Sugar gas"] > time.monotonic()


def test_real_save_can_be_read():
    from cookie_clicker_automation_v1.art import find_art, find_save

    assert load_state(find_save(find_art())).buildings


def test_waits_for_a_save_newer_than_the_start(setup):
    shop, _, bot, game, *_ = setup
    shop.save_time = shop.started - 30
    shop.step(bot, game)
    assert game.clicks == [] and "next save" in shop.hint


@pytest.fixture
def through_the_mod(setup):
    """The same shop, buying by order instead of by clicking."""
    shop, settings, bot, _, _, plan = setup
    bot.inside = SimpleNamespace(state=shop.state, state_number=1, orders=[], looks=[])
    bot.inside.buy = lambda kind, name, most: bot.inside.orders.append(name) or True
    bot.inside.look = lambda full=False: bot.inside.looks.append(full)
    return shop, settings, bot, plan


def test_orders_once_and_waits_for_the_answer(through_the_mod):
    shop, _, bot, _ = through_the_mod
    shop.step(bot)
    shop.step(bot)
    assert bot.inside.orders == ["Grandma"]
    shop.answered(bot, {"name": "Grandma", "ok": True, "price": 1000})
    assert bot.counts["bought"] == 1 and bot.inside.looks == [True]
    shop.step(bot)
    assert bot.inside.orders == ["Grandma"]  # not again before it has seen the result
    bot.inside.state_number = 2
    shop.step(bot)
    assert bot.inside.orders == ["Grandma", "Grandma"]


def test_big_buys_wait_for_a_yes_without_stalling(through_the_mod, monkeypatch):
    shop, settings, bot, plan = through_the_mod
    settings.change({"ask_big": True})
    big, small = plan["now"], Purchase("building", "Cursor", 0, 10, "adds a little", False, "buildings")
    monkeypatch.setattr(module.coach, "is_big", lambda purchase, state: purchase is big)
    monkeypatch.setattr(module, "choose", lambda state, rate, source, allow: next((p for p in (big, small) if allow(p)), None))
    shop.step(bot)
    assert bot.inside.orders == [] and shop.summary(5000)["ask"]
    shop.asked = (big.name, time.monotonic() - 61)
    shop.step(bot)
    assert bot.inside.orders == ["Cursor"]
    shop.pending = None
    shop.approve("Grandma")
    shop.step(bot)
    assert bot.inside.orders[-1] == "Grandma"


def test_a_wrong_price_never_stops_the_buying(through_the_mod, monkeypatch):
    """The game can ask more than the bot expects. Once can be bad luck, so only the second refusal counts."""
    shop, _, bot, _ = through_the_mod
    best, next_best = (Purchase("building", name, i, 10, "adds a lot", False, "buildings") for i, name in enumerate(("Cursor", "Grandma")))
    monkeypatch.setattr(module, "choose", lambda state, rate, source, allow: next((p for p in (best, next_best) if allow(p)), None))
    for _ in range(3):
        shop.not_before = 0
        shop.step(bot)
        shop.answered(bot, {"name": bot.inside.orders[-1], "ok": False})
        bot.inside.state_number += 1
    assert bot.inside.orders == ["Cursor", "Cursor", "Grandma"]


def test_buys_again_soon_after_a_success(through_the_mod):
    shop, _, bot, _ = through_the_mod
    assert not shop.eager
    shop.step(bot)
    shop.answered(bot, {"name": "Grandma", "ok": True, "price": 1000})
    assert shop.eager


def test_the_gardeners_fund_waits_until_nothing_quick_is_left(setup):
    """Kept from the start of a run, it would take three times as long to get going."""
    shop, settings, *_ = setup
    quick, slow = (Purchase("building", "Grandma", 1, 1000, "adds a lot", False, "buildings", payback=pays) for pays in (600, 7200))
    garden, none = ((Building(5, 0), Building(5, 0), Building(5, level)) for level in (1, 0))
    settings.change({"extras": {"auto_garden": True}})
    for target, buildings, kept in ((slow, garden, 360_000), (quick, garden, 0), (slow, none, 0), (None, garden, 0)):
        shop.target, shop.state = target, SimpleNamespace(cps=100.0, buildings=buildings)
        assert shop.reserve() == kept
    settings.change({"extras": {"auto_garden": False}})
    shop.target, shop.state = slow, SimpleNamespace(cps=100.0, buildings=garden)
    assert shop.reserve() == 0
