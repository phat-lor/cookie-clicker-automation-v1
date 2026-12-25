"""Check the shopping advice against the game's own source, known numbers and simulated games."""

import json
import math
import random
import time
from dataclasses import replace
from pathlib import Path

import pytest
from real_game import BROWSER, RealGame

from cookie_clicker_automation_v1.art import find_art
from cookie_clicker_automation_v1.state import Buff, Building, GameState, parse
from cookie_clicker_automation_v1.strategy import (
    CREATE,
    EXCLUDED,
    GOLDEN_TIMES,
    Bakery,
    choose,
    evaluate,
    gifts_waiting,
    golden_times,
    is_excluded,
    literal,
    load_game,
    split_arguments,
    without_comments,
)


@pytest.fixture(scope="module")
def game():
    return load_game()


def ids(game, *names):
    found = {u.id for u in game.upgrades if u.name in names}
    assert len(found) == len(names)
    return frozenset(found)


def owning(*amounts, **rest):
    amounts += (0,) * (20 - len(amounts))
    return GameState(buildings=tuple(Building(n) for n in amounts), **rest)


def bakery(game, state):
    return Bakery(game, state, time.time())


def no_upgrades(purchase):
    return purchase.kind == "building"


@pytest.mark.parametrize("index,owned,price", [
    (0, 0, 15), (0, 23, 374), (1, 20, 1637), (2, 11, 5118), (3, 1, 13800),
])
def test_building_prices(game, index, owned, price):
    amounts = [0] * 20
    amounts[index] = owned
    assert bakery(game, owning(*amounts)).building_price(index) == price


def test_discounts_lower_prices(game):
    state = owning(23, upgrades_bought=ids(game, "Season savings", "Toy workshop"))
    shop = bakery(game, state)
    assert shop.building_price(0) == math.ceil(15 * 1.15**23 * 0.99)
    mouse = game.upgrades[min(ids(game, "Plastic mouse"))]
    assert shop.upgrade_price(mouse, 0) == 47500
    sale = replace(state, buffs=(Buff("Everything must go", time.time() + 60),))
    assert bakery(game, sale).building_price(0) == math.ceil(15 * 1.15**23 * 0.99 * 0.95)


def test_free_buildings_dont_raise_the_price(game):
    kits = ids(game, "Starter kit", "Starter kitchen")
    fresh = bakery(game, owning(10, 5, upgrades_bought=kits))
    assert (fresh.building_price(0), fresh.building_price(1)) == (15, 100)
    assert fresh.building_price(0, 3) == math.ceil(15 * (1 + 1.15 + 1.15**2))
    assert bakery(game, owning(12, 5, upgrades_bought=kits)).building_price(0) == math.ceil(15 * 1.15**2)
    assert bakery(game, owning(3, 0, upgrades_bought=kits)).building_price(0) == 15  # some were sold
    assert bakery(game, owning(10, 5)).building_price(0) == math.ceil(15 * 1.15**10)


def test_tells_the_income_with_clicks_included(game):
    state = owning(20, 10, golden_clicks=5)
    shop = bakery(game, state)
    assert choose(state, 0).income == shop.cps()
    assert choose(state, 10).income == pytest.approx(shop.cps() + 10 * shop.per_click(shop.cps()))


def test_production_matches_a_real_save(game):
    # Numbers the game itself saved.
    state = owning(34, 28, 14, 5, 1, upgrades_bought=ids(
        game, "Reinforced index finger", "Carpal tunnel prevention cream", "Ambidextrous",
        "Forwards from grandma", "Steel-plated rolling pins"))
    assert bakery(game, state).cps() == pytest.approx(746.2)


def test_reads_upgrades_from_the_source(game):
    by_name = {u.name: u for u in game.upgrades}
    assert len(game.buildings) == 20
    assert game.upgrades[0].name == "Reinforced index finger"
    assert by_name["Ambidextrous"].unlock == (("Cursor", 10),)
    assert by_name["Farmer grandmas"].base_price == 55000
    assert by_name["Plain cookies"].power == "1"
    assert by_name["Plain cookies"].unlock == (("total baked", 999999 / 20),)
    assert by_name["Rose macarons"].unlock[1] == ("Box of macarons", 1)
    assert by_name["Kitten helpers"].kitten
    for upgrade in game.upgrades:
        assert is_excluded(upgrade) or math.isfinite(upgrade.base_price), upgrade.name


def test_evaluate():
    assert evaluate("Math.pow(10,2)*(1+x.y)", {"x.y": 2}) == 300
    with pytest.raises(KeyError):
        evaluate("__import__('os')", {})


def test_first_purchase_is_a_cursor():
    pick = choose(owning(cookies=20), 1)
    assert (pick.kind, pick.name, pick.index, pick.price, pick.wait) == ("building", "Cursor", 0, 15, False)


def test_starts_with_the_cheapest_without_any_income():
    assert choose(owning(), 0).name == "Cursor"


def test_waits_for_the_best_target():
    state = owning(10, 10)
    pick = choose(state, 5)
    assert pick.wait
    assert not choose(replace(state, cookies=pick.price), 5).wait


def test_index_follows_the_store_order(game):
    offers = ids(game, "Thousand fingers", "Farmer grandmas", "Sugar gas", "Specialized chocolate chips")
    state = owning(50, 39, 19, 10, upgrades_unlocked=offers | ids(game, "Reinforced index finger"),
                   upgrades_bought=ids(game, "Reinforced index finger"))
    pick = choose(state, 0)
    order = ["Farmer grandmas", "Thousand fingers", "Sugar gas"]
    assert pick.section == "upgrades"
    assert pick.index == order.index(pick.name)


def test_mouse_upgrades_are_worth_it_only_when_clicking(game):
    mouse = ids(game, "Plastic mouse")
    state = owning(60, 60, 40, 30, 20, 10, upgrades_unlocked=mouse)
    assert choose(state, 0).name != "Plastic mouse"
    assert choose(state, 40).name == "Plastic mouse"


def test_never_picks_anything_excluded(game):
    banned = frozenset(u.id for u in game.upgrades if is_excluded(u))
    names = {game.upgrades[i].name for i in banned}
    for group in EXCLUDED.keys() - {"pools"}:
        assert EXCLUDED[group] <= names, group
    assert {"Bingo center/Research facility", "A crumbly egg", "Chocolate egg"} <= names
    assert "Golden switch [off]" in names
    for owned in (0, 10, 600):
        state = owning(*[owned] * 20, cookies=1e60, season="christmas", upgrades_unlocked=banned)
        assert choose(state, 40).kind == "building"


def test_leaves_one_time_payouts_to_the_player(game):
    source = without_comments((find_art().parent / "main.js").read_text(encoding="utf-8"))
    created = [split_arguments(source, match.end())[0] for match in CREATE.finditer(source) if match[1]]
    payouts = {literal(parts[0]) for parts in created if any("Game.Earn(" in part for part in parts[1:])}
    assert "Chocolate egg" in payouts
    assert all(is_excluded(upgrade) for upgrade in game.upgrades if upgrade.name in payouts)
    state = owning(*[50] * 10, cookies=1e40, season="easter", upgrades_unlocked=ids(game, "Chocolate egg"))
    assert choose(state, 10).kind == "building"


def test_says_when_it_guesses(game):
    state = owning(*[100] * 12, golden_clicks=7, upgrades_unlocked=ids(game, "Lucky day"))
    pick = choose(state, 0)
    assert pick.name == "Lucky day"
    assert pick.reason.startswith("a guess: ")


# Buildings that open something


def test_counts_what_a_building_opens(game):
    owned = ids(game, "Reinforced index finger", "Carpal tunnel prevention cream", "Ambidextrous", "Cheap hoes",
                "Fertilizer", "Forwards from grandma", "Steel-plated rolling pins", "Sugar gas")
    state = owning(23, 40, 30, 20, 10, upgrades_unlocked=owned, upgrades_bought=owned)
    pick = choose(state, 40)
    assert (pick.kind, pick.name) == ("building", "Cursor")
    assert pick.price == bakery(game, state).building_price(0)  # only the first of the package is paid for now
    assert pick.reason.startswith('2 more open "Thousand fingers". Together they pay off in ')
    one_left = replace(state, buildings=owning(24, 40, 30, 20, 10).buildings)
    assert choose(one_left, 40).reason.startswith('opens "Thousand fingers"')


def test_unwanted_upgrades_dont_count_for_buildings(game):
    state = owning(24, 40, 30, 20, 10)
    assert "open" not in choose(state, 40, allow=no_upgrades).reason
    assert "Thousand" not in choose(state, 40, allow=lambda p: p.name != "Thousand fingers").reason


def test_a_package_costs_as_much_as_its_parts(game):
    state = owning(23, 20)
    shop, later = bakery(game, state), bakery(game, owning(24, 20))
    assert shop.building_price(0, 2) == pytest.approx(shop.building_price(0) + later.building_price(0), abs=2)
    assert shop.next_opening(0) == (25, [game.upgrades[min(ids(game, "Thousand fingers"))]])


def test_openings_need_everything_else_too(game):
    farmers = game.upgrades[min(ids(game, "Farmer grandmas"))]
    seen = ids(game, "Cheap hoes", "Fertilizer")
    assert bakery(game, owning(0, 1, 5, upgrades_unlocked=seen)).next_opening(2) == (15, [farmers])
    assert bakery(game, owning(0, 0, 5, upgrades_unlocked=seen)).next_opening(2)[0] == 25
    crops = game.upgrades[min(ids(game, "Future almanacs"))]  # a synergy of farms and time machines
    heaven = ids(game, "Synergies Vol. I")
    state = owning(0, 0, 14, *[0] * 8, 15, upgrades_unlocked=heaven, upgrades_bought=heaven)
    assert crops in bakery(game, state).next_opening(2)[1]
    assert crops not in bakery(game, replace(state, upgrades_bought=frozenset())).next_opening(2)[1]


def test_achievements_count_through_kittens_in_the_first_run(game):
    kittens = ids(game, "Kitten helpers", "Kitten workers")
    state = owning(10, 49, achievements=30, upgrades_unlocked=kittens, upgrades_bought=kittens)
    shop = bakery(game, state)
    assert (shop.achievements_for(1, 50), shop.achievements_for(1, 49), shop.achievements_for(0, 100)) == (1, 0, 2)
    assert shop.cps(new_achievements=1) > shop.cps()
    assert bakery(game, replace(state, prestige=10)).achievements_for(1, 50) == 0


# Golden cookies


def test_golden_cookies_shorten_the_payback(game):
    state = owning(*[50] * 8)
    plain, golden = choose(state, 10), choose(replace(state, golden_clicks=3), 10)
    assert plain.name == golden.name
    assert plain.payback / golden.payback == pytest.approx(GOLDEN_TIMES["without Get lucky"][0])


def test_golden_upgrades_are_worth_what_they_add():
    state, seen = owning(golden_clicks=80), set()
    for name, times in (("", 2), ("Lucky day", 3.5), ("Serendipity", 6.5), ("Get lucky", 25)):
        seen.add(name)
        assert golden_times(state, seen) == times
    assert golden_times(state, seen | {"Golden switch [off]"}) == 1
    assert golden_times(owning(), seen) == 1  # nobody is catching them


def test_get_lucky_is_worth_a_long_wait(game):
    lucky = ids(game, "Lucky day", "Serendipity")
    state = owning(150, 150, 130, 110, 100, 90, 70, 60, 50, 40, 20, 10, golden_clicks=80, upgrades_bought=lucky,
                   upgrades_unlocked=lucky | ids(game, "Get lucky"))
    assert choose(state, 10).name == "Get lucky"


def test_knows_when_santas_gifts_should_come_first(game):
    merry, deer, helpers = (ids(game, name) for name in ("Increased merriness", "Reindeer baking grounds", "Santa's helpers"))
    state = owning(10, 10, season="christmas")
    assert not gifts_waiting(state, 10)
    assert gifts_waiting(replace(state, upgrades_unlocked=merry), 10)
    assert not gifts_waiting(replace(state, upgrades_unlocked=merry, upgrades_bought=merry), 10)
    assert not gifts_waiting(replace(state, upgrades_unlocked=merry), 10, allow=no_upgrades)
    # A gift that is no use would keep Santa waiting for ever.
    assert gifts_waiting(replace(state, upgrades_unlocked=deer), 10)
    assert not gifts_waiting(replace(state, upgrades_unlocked=deer, season=""), 10)
    assert not gifts_waiting(replace(state, upgrades_unlocked=helpers), 0)


# Against the game's own code


@pytest.mark.skipif(BROWSER is None, reason="needs Chromium")
def test_formulas_match_the_real_game(game):
    """Random bakeries, counted by the game itself in a throwaway browser."""
    by_platform = ("Web cookies", "Steamed cookies")  # differ on Steam, and a browser is the web version
    ordinary = [u for u in game.upgrades if u.pool in ("", "cookie") and u.effects and u.name not in by_platform]
    luck, real = random.Random(1), RealGame(0, "x")
    try:
        for _ in range(12):
            amounts = [luck.randint(0, 160) for _ in range(20)]
            bought = frozenset(u.id for u in luck.sample(ordinary, luck.randint(20, 150)))
            state = owning(*amounts, upgrades_bought=bought, achievements=luck.randint(0, 200), santa_level=7)
            numbers = real.js("""((amounts, bought, achievements) => {
                Game.ObjectsById.forEach((b, i) => { b.amount = amounts[i]; });
                Object.values(Game.UpgradesById).forEach(u => { u.bought = +bought.includes(u.id); });
                Game.killBuffs(); Game.santaLevel = 7;
                Game.AchievementsOwned = achievements; Game.CalculateGains();
                if (Game.AchievementsOwned !== achievements) { Game.AchievementsOwned = achievements; Game.CalculateGains(); }
                return [Game.unbuffedCps, Game.computedMouseCps, Game.ObjectsById.map(b => b.getPrice()),
                        Object.values(Game.UpgradesById).map(u => u.getPrice())];
            })""" + f"({json.dumps(amounts)}, {json.dumps(sorted(bought))}, {state.achievements})")
            shop = bakery(game, state)
            cps = shop.cps()
            assert cps == pytest.approx(numbers[0])
            assert shop.per_click(cps) == pytest.approx(numbers[1])
            assert [shop.building_price(i) for i in range(20)] == pytest.approx(numbers[2])
            for upgrade in ordinary:
                assert shop.upgrade_price(upgrade, cps) == pytest.approx(numbers[3][upgrade.id]), upgrade.name
    finally:
        real.close()


@pytest.mark.skipif(BROWSER is None, reason="needs Chromium")
@pytest.mark.parametrize("challenge", [False, True])
def test_prices_after_an_ascension_match_the_real_game(game, challenge):
    """The game writes and loads the save itself, so it also hands out the free buildings itself.

    In a "Born again" challenge it hands out none, and heavenly upgrades and fortunes do nothing.
    """
    real = RealGame(0, "x")
    try:
        save, prices, offers = real.js("""(challenge => {
            for (const name of ['Starter kit', 'Starter kitchen', 'Divine discount', 'Divine sales', 'Fortune #100']) {
                Game.Upgrades[name].unlocked = Game.Upgrades[name].bought = 1;
            }
            Game.ObjectsById.forEach((b, i) => { b.amount = b.bought = b.highest = [12, 5, 7, 1][i] || 0; });
            Game.prestige = 500; Game.ascensionMode = +challenge;
            Game.LoadSave(Game.WriteSave(1));
            Game.gainBuff('frenzy', 60, 7); Game.gainBuff('building debuff', 60, 3, 1); Game.CalculateGains();
            const prices = names => names.map(name => Game.Upgrades[name].getPrice());
            return [Game.WriteSave(1), Game.ObjectsById.map(b => b.getPrice()), prices(['Sugar gas', 'Fern tea'])];
        })""" + f"({json.dumps(challenge)})")
    finally:
        real.close()
    state = parse(save)
    shop = bakery(game, state)
    assert (state.ascension_mode, shop.amounts[:4]) == (int(challenge), [12, 5, 7, 1])
    assert [shop.building_price(i) for i in range(20)] == pytest.approx(prices)
    planned = [shop.upgrade_price(game.upgrades[min(ids(game, name))], shop.cps()) for name in ("Sugar gas", "Fern tea")]
    assert planned == pytest.approx(offers, rel=1e-3)  # tea is priced by the income of the moment


# Whole games


def test_plays_simulated_games_faster_than_the_earlier_rule(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).parents[1] / "tools/benchmark"))
    from earlier_rule import choose as earlier
    from simulation import Facts, Simulation

    facts, goal = Facts(), 1e12
    hours = {
        rule: [Simulation(facts, rule, 10, seed, goals=(goal,)).play()[goal] / 3600 for seed in range(6)]
        for rule in (earlier, choose)
    }
    assert sum(hours[choose]) < sum(hours[earlier])
    assert 1 < sum(hours[choose]) / 6 < 5
