"""The mod's connection drops for a few seconds. The screen way takes over with a save from before the last purchases."""
import threading
import time
from collections import Counter
from types import SimpleNamespace

from fake_game import save_text

from cookie_clicker_automation_v1.art import find_art
from cookie_clicker_automation_v1.buyer import Buyer
from cookie_clicker_automation_v1.settings import Settings
from cookie_clicker_automation_v1.state import parse
from cookie_clicker_automation_v1.store import Item, Store
from cookie_clicker_automation_v1.strategy import load_game


def test_an_upgrade_bought_through_the_mod_is_not_bought_again_on_screen(tmp_path, monkeypatch):
    art = find_art()
    game = load_game(art.parent / "main.js")
    ids = {u.name: u.id for u in game.upgrades}
    first, second = ids["Reinforced index finger"], ids["Farm" if "Farm" in ids else "Cheap hoes"]
    app = tmp_path / "app"
    (app / "save").mkdir(parents=True)
    save = app / "save/save.cki"
    old = {"cookies": 1e6, "total": 1e7, "cps": 200, "owned": [20, 5, 5], "unlocked": {first, second}}
    save.write_text(save_text(**old))  # the game's last autosave, a few seconds after the bot started

    buyer = Buyer(Settings(tmp_path / "s.json"), app / "src/img")
    buyer.source, buyer.started = art.parent / "main.js", time.time() - 3600
    notes = []
    orders = []
    inside = SimpleNamespace(state=parse(save.read_text()), state_number=1, look=lambda full=False: True,
                             buy=lambda kind, name, most: orders.append(name) or True)
    bot = SimpleNamespace(bank=1e6, bank_time=1.0, income=0.0, running=True, click_lock=threading.Lock(), inside=inside, counts=Counter(),
                          note=lambda kind, text: notes.append(text), holding=False,
                          tally=lambda kind, text="", amount=1: notes.append(text), screen=SimpleNamespace(busy=lambda w: False))
    # through the mod: the best upgrade is bought, and the game confirms it
    buyer.settings.change({"buy_buildings": False})
    buyer.step(bot)
    bought = orders[0]
    buyer.answered(bot, {"name": bought, "ok": True, "price": 100})
    inside.state = parse(save_text(**old | {"bought": {ids[bought]}}))
    inside.state_number = 2
    buyer.forget_order()  # the connection drops

    # on screen: the store shows only what is really left
    left = [n for n in (first, second) if n != ids[bought]]
    monkeypatch.setattr("cookie_clicker_automation_v1.store.read_store", lambda image: Store(
        [Item(0, 1, 1, True)], [Item(i, 500 + 60 * i, 30, True) for i in range(len(left))], True, 1, (0, 0), (0, 0)))
    clicks = []
    window = SimpleNamespace(capture=lambda: "picture", click=lambda x, y: clicks.append((x, y)) or True, hover=lambda x, y: None)
    buyer.step(bot, window)
    if clicks:
        planned = buyer.pending[0].name
        really = game.upgrades[left[(clicks[0][0] - 500) // 60]].name
        raise AssertionError(f"wanted {planned!r}, which it had just bought, and clicked {really!r} instead")
