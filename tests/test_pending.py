"""The buyer has one `pending` slot for two kinds of purchase: (target, time) through the mod, and
(target, bank, title time, time) on screen. What happens when the way of playing changes in between?"""

import threading
import time
from collections import Counter
from types import SimpleNamespace

import pytest

from cookie_clicker_automation_v1 import buyer as module
from cookie_clicker_automation_v1.buyer import Buyer
from cookie_clicker_automation_v1.settings import Settings
from cookie_clicker_automation_v1.state import Building, GameState
from cookie_clicker_automation_v1.store import Item, Store
from cookie_clicker_automation_v1.strategy import Purchase

PLAN = Purchase("building", "Grandma", 1, 1000, "adds a lot", False, "buildings")


@pytest.fixture
def shop(monkeypatch, tmp_path):
    clock = SimpleNamespace(now=200_000.0)  # an uptime of two days
    monkeypatch.setattr(module.time, "monotonic", lambda: clock.now)
    monkeypatch.setattr(module, "choose", lambda *a: PLAN)
    monkeypatch.setattr("cookie_clicker_automation_v1.store.read_store", lambda image: Store(
        [Item(0, 10, 10, True), Item(1, 10, 70, True)], [], True, 1, (0, 0), (0, 0)))
    buyer = Buyer(Settings(tmp_path / "s.json"), tmp_path)
    buyer.refresh = lambda: None
    buyer.save_time = time.time() + 1
    buyer.state = GameState(cps=100.0, buildings=(Building(5), Building(5)))
    orders = []
    inside = SimpleNamespace(state=buyer.state, state_number=1, look=lambda full=False: True,
                             buy=lambda kind, name, most: orders.append(name) or True)
    bot = SimpleNamespace(bank=5e6, bank_time=1.0, income=0.0, running=True, click_lock=threading.Lock(), inside=inside,
                          counts=Counter(), note=lambda *a: None, holding=False,
                          tally=lambda kind, text="", amount=1: None, screen=SimpleNamespace(busy=lambda w: False))
    window = SimpleNamespace(capture=lambda: "picture", click=lambda x, y: True, hover=lambda x, y: None)
    bot.tally = lambda kind, text="", amount=1: bot.counts.update({kind: amount})
    return buyer, bot, window, orders, clock


def test_the_mod_connects_just_after_a_purchase_on_screen(shop):
    """Bank 5 million, uptime two days. The bot should be buying again within seconds."""
    buyer, bot, window, orders, clock = shop
    buyer.step(bot, window)  # clicks in the store and waits for the title to change
    assert len(buyer.pending) == 4
    for _ in range(4 * 3600):  # an hour of rounds through the mod
        clock.now += 0.25
        bot.inside.state_number += 1
        buyer.step(bot)
    assert orders, "nothing was bought for an hour, although 5 million cookies were in the bank"


def test_the_game_goes_just_after_an_order(shop):
    """`buy` was sent, the game leaves (forget_order runs), and only then does order() note the purchase as pending."""
    buyer, bot, window, orders, clock = shop
    send = bot.inside.buy
    bot.inside.buy = lambda *a: send(*a) and (buyer.forget_order() or True)  # game_left, on the connection's thread
    buyer.step(bot)
    clock.now += 0.25
    buyer.step(bot, window)  # the window is still there while the page reloads


def test_an_answer_that_is_faster_than_the_note(shop):
    """The answer arrives before order() has noted the purchase. It should still be counted, without a pause."""
    buyer, bot, window, orders, clock = shop
    send = bot.inside.buy

    def buy(kind, name, most):
        send(kind, name, most)
        buyer.answered(bot, {"name": name, "ok": True, "price": 1000})  # on the connection's thread
        return True

    bot.inside.buy = buy
    buyer.step(bot)
    assert bot.counts["bought"] == 1, "the purchase was made but not counted"
    clock.now += 4
    bot.inside.state_number += 1
    buyer.step(bot)
    assert len(orders) == 2, "still waiting for an answer that has already come"
