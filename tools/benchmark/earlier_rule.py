"""The buying rule before golden cookies, milk and packages counted. compare.py measures against it."""

import math
import time

from cookie_clicker_automation_v1.strategy import (
    Bakery,
    Purchase,
    is_excluded,
    load_game,
    store_shelves,
)

GUESSES = (
    ("Golden cookies appear", 0.5), ("Golden cookie effects last", 0.3), ("Golden cookies give", 0.03),
    ("Reindeer appear", 0.2), ("Reindeer give", 0.2), ("Reindeer are", 0.01), ("All buildings are", 0.01),
    ("All upgrades are", 0.02), ("Unlocks", 0.1), ("", 0.01),
)


def guess(upgrade, state):
    if "Reindeer" in upgrade.text and state.season != "christmas":
        return 0
    return next(share for words, share in GUESSES if words in upgrade.text)


def choose(state, clicks_per_second):
    """Lowest price / income + price / extra income, one purchase at a time."""
    bakery = Bakery(load_game(), state, time.time())
    income = bakery.income(clicks_per_second)
    offers = []
    for index, name in enumerate(bakery.game.buildings):
        amounts = bakery.amounts.copy()
        amounts[index] += 1
        gain = bakery.income(clicks_per_second, amounts=amounts) - income
        offers.append((bakery.building_price(index), gain, "building", name, index, "buildings"))
    for section, shelf in store_shelves(bakery.game, state, bakery).items():
        for index, (price, upgrade) in enumerate(shelf):
            if is_excluded(upgrade) or section == "research":
                continue
            if upgrade.effects:
                gain = bakery.income(clicks_per_second, bakery.recipe_with(upgrade)) - income
            else:
                gain = guess(upgrade, state) * income
            offers.append((price, gain, "upgrade", upgrade.name, index, section))
    offers = [offer for offer in offers if offer[1] > 0]
    if not offers:
        return None
    price, gain, kind, name, index, section = min(
        offers, key=lambda o: ((o[0] / income if income > 0 else math.inf) + o[0] / o[1], o[0]))
    return Purchase(kind, name, index, price, "", price > state.cookies, section, price / gain)
