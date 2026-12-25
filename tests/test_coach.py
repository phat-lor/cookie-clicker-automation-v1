"""The judgement calls, checked against the game's own numbers where they repeat them."""

import random
import time
from dataclasses import replace

import pytest

from cookie_clicker_automation_v1 import coach
from cookie_clicker_automation_v1.coach import (
    Session,
    is_big,
    lucky_reserve,
    prestige_gain,
    reminder,
)
from cookie_clicker_automation_v1.state import Buff, Building, GameState
from cookie_clicker_automation_v1.strategy import Purchase, load_game

SUMMER = time.mktime((2026, 7, 1, 12, 0, 0, 0, 0, -1))


def december(day):
    return time.mktime((2026, 12, day, 12, 0, 0, 0, 0, -1))


def state(**changes):
    return replace(GameState(cookies=0, cps=100, buildings=(Building(20), Building(5), Building())), **changes)


def purchase(kind="building", name="Cursor", index=0, price=500):
    return Purchase(kind, name, index, price, "", False)


@pytest.fixture(scope="module")
def game():
    try:
        return load_game()
    except (OSError, RuntimeError) as problem:
        pytest.skip(f"needs the installed game: {problem}")


def test_numbers_match_the_game(game):
    names = {"FESTIVE_HAT": "A festive hat", "ONE_MIND": "One mind", "SUGAR_BAKING": "Sugar baking",
             "GOLDEN_SWITCH": "Golden switch [off]", "CRUMBLY_EGG": "A crumbly egg", "SEASON_SWITCHER": "Season switcher"}
    assert {name: game.upgrades[getattr(coach, name)].name for name in names} == names
    assert [game.buildings[i] for i in coach.WITH_MINIGAMES] == ["Farm", "Bank", "Temple", "Wizard tower"]
    assert [game.upgrades[i].name for i in coach.PERMANENT_SLOTS] == [f"Permanent upgrade slot {n}" for n in ("I", "II", "III", "IV", "V")]
    assert coach.BUILDING_PRICES == pytest.approx(game.base_prices)
    for number, (name, price, _) in coach.GOLDEN_UPGRADES.items():
        assert (game.upgrades[number].name, game.upgrades[number].base_price) == (name, price)
    assert {u.name for u in game.upgrades} >= coach.GOLDEN_NAMES
    kittens = [u for u in game.upgrades if u.kitten and u.pool != "prestige" and "Fortune" not in u.name]
    assert len(kittens) > 10 and all(u.name.startswith("Kitten ") for u in kittens)


# Milestones


@pytest.mark.parametrize("bought, big", [
    (purchase(), False),
    (purchase(index=2, name="Farm"), True),
    (purchase(index=9, name="Alchemy lab"), True),
    (purchase(price=60_001), True),
    (purchase("upgrade", "Forwards from grandma"), False),
    (purchase("upgrade", "Forwards from grandma", price=60_001), True),
    (purchase("upgrade", "Kitten helpers"), True),
    (purchase("upgrade", "Lucky day"), True),
])
def test_milestones(bought, big):
    assert is_big(bought, state()) is big


def test_a_slow_start_is_not_all_milestones():
    assert not is_big(purchase(price=900), state(cps=0))
    assert not is_big(purchase(price=60_001), state(), income=1000)


# Lucky


def test_the_reserve_waits_until_it_pays():
    assert lucky_reserve(state(), 7000) == 0
    assert lucky_reserve(state(), 7200) == 6000 * 100
    lucky_day = state(upgrades_bought=frozenset({52}))
    assert lucky_reserve(lucky_day, 3600) == 0 and lucky_reserve(lucky_day, 3800) == 6000 * 100
    both = state(upgrades_bought=frozenset({52, 53}))
    assert lucky_reserve(both, 1800) == 0 and lucky_reserve(both, 2700) == 6000 * 100
    every = state(upgrades_bought=frozenset({52, 53, 86}))
    assert lucky_reserve(every, 2500) == 6000 * 100 and lucky_reserve(every, 2700) == 42_000 * 100


def test_no_reserve_without_golden_cookies():
    assert lucky_reserve(state(upgrades_bought=frozenset({331})), 1e9) == 0
    assert lucky_reserve(state(cps=0), 1e9) == 0


# Hints


def test_quiet_when_there_is_nothing_to_say():
    assert reminder(state(), SUMMER) is None


def test_the_festive_hat():
    offered = state(season="christmas", upgrades_unlocked=frozenset({152}))
    early, late = reminder(offered, december(20)), reminder(offered, december(30))
    assert early["id"] == reminder(offered, december(25))["id"] != late["id"]
    assert "31 December" in early["text"] and "tomorrow" in late["text"]
    assert "tonight" in reminder(offered, december(31))["text"]
    assert reminder(offered, SUMMER) is None  # a season the player switched on
    assert reminder(replace(offered, upgrades_bought=frozenset({152})), december(20)) is None
    assert reminder(replace(offered, upgrades_unlocked=frozenset()), december(20)) is None


def test_a_golden_upgrade_within_reach():
    near = state(cookies=7.7775e8, upgrades_unlocked=frozenset({52}))
    assert reminder(near, SUMMER)["id"] == "golden-52"
    assert reminder(replace(near, cookies=1e8), SUMMER) is None
    assert reminder(replace(near, upgrades_bought=frozenset({52})), SUMMER) is None
    assert reminder(replace(near, vaulted=frozenset({52})), SUMMER) is None


def test_prestige_follows_the_games_formula():
    assert prestige_gain(state(total_baked=364.9**3 * 1e12)) == 364
    assert prestige_gain(state(total_baked=365**3 * 1e12)) == 365
    assert prestige_gain(state(total_baked=1e12, prestige=100)) == 0
    assert prestige_gain(state(total_baked=(730**3 - 365**3) * 1e12, prestige=365)) == 365


def run(prestige, gain, pace, hours=40, **more):
    """What is said in a run that would add so much prestige, baking at `pace` times its own average lately."""
    total = ((prestige + gain) ** 3 - prestige**3) * 1e12
    now = state(total_baked=total, prestige=prestige, run_started=SUMMER - hours * 3600, **more)
    return reminder(now, SUMMER, rate=None if pace is None else pace * total / (hours * 3600))


def test_the_first_ascension():
    """At 365 levels, whether the run has slowed down or not, and again each time that has doubled."""
    assert run(0, 300, 1) is None
    assert run(0, 365, None)["id"] == run(0, 700, 9)["id"] != run(0, 740, 1)["id"]
    assert "365 prestige levels" in run(0, 365, 1)["text"]


def test_ascending_again_once_the_run_has_slowed_down():
    slow = run(1000, 1000, 1)
    assert "This run has slowed down" in slow["text"] and "1,000 prestige levels" in slow["text"]
    assert run(1000, 1000, 2.2)["id"] == slow["id"], "2.3 times the average is where it tips"
    assert run(1000, 1000, 2.5) is None, "still growing"
    assert run(1000, 900, 0.1) is None, "slow, but not worth it yet"
    assert run(1000, 1000, None) is None, "nobody knows yet"
    assert run(1000, 3100, 0.1)["id"] not in (None, slow["id"]), "much more to gain by now"


def test_cookies_in_wrinklers_come_before_ascending():
    """Nobody should ascend first and read about it afterwards."""
    for prestige, gain in ((0, 400), (1000, 1000)):
        baked = ((prestige + gain) ** 3 - prestige**3) * 1e12
        full = run(prestige, gain, 1, in_wrinklers=baked * 0.2)
        assert "still holding cookies" in full["text"] and full["id"].startswith("leftovers")
        assert run(prestige, gain, 1, in_wrinklers=baked * 0.001)["id"].startswith("ascend"), "too little to matter"
        assert run(prestige, gain / 2, 1, in_wrinklers=baked) is None, "only when it is time to ascend"
        after = state(total_baked=baked, prestige=prestige, run_started=SUMMER - 9e5, in_wrinklers=baked * 0.2)
        assert reminder(after, SUMMER, {full["id"]}, rate=1)["id"].startswith("ascend"), "then the next one"


def test_an_empty_slot_on_the_heavenly_screen():
    def up_here(slots, bought=(264, 265), **more):
        return reminder(state(permanent_slots=slots, upgrades_bought=frozenset(bought), **more), SUMMER, ascending=True)

    assert "empty slot" in up_here((-1, -1, -1, -1, -1))["text"] and up_here((31, -1, -1, -1, -1))
    assert up_here((31, 52, -1, -1, -1)) is None, "the others aren't bought"
    assert up_here((-1, -1, -1, -1, -1), bought=()) is None
    assert up_here((-1,), prestige=400)["id"] != up_here((-1,), prestige=900)["id"], "new with each ascension"
    assert reminder(state(permanent_slots=(-1,), upgrades_bought=frozenset({264})), SUMMER) is None, "can't be filled down here"


def test_nothing_else_is_said_on_the_heavenly_screen():
    busy = state(cookies=1e9, upgrades_unlocked=frozenset({52}), wrinklers=3)
    assert reminder(busy, SUMMER) and reminder(busy, SUMMER, ascending=True) is None


def test_the_first_wrinkler():
    assert reminder(state(wrinklers=1), SUMMER)["id"] == "first-wrinkler"
    assert reminder(state(wrinklers=1, wrinklers_popped=1), SUMMER) is None and reminder(state(), SUMMER) is None


def test_the_dragon_while_it_only_wants_cookies():
    def hint(level, cookies, bought=(324,)):
        return reminder(state(dragon_level=level, cookies=cookies, upgrades_bought=frozenset(bought)), SUMMER)

    assert hint(0, 2e7)["text"].startswith("Your egg is cheap") and hint(0, 1.9e7) is None
    assert hint(4, 3.2e8)["text"].startswith("Your dragon is cheap") and hint(4, 3e8) is None
    assert hint(0, 1e9, bought=()) is None


def test_the_dragons_lessons_when_they_are_cheap():
    """The next one takes a hundred Grandmas. Rebuilding those that bring them to 120 costs about 1.3e10."""
    def hint(owned, cps, level=6):
        buildings = (Building(500), Building(owned), Building())
        return reminder(state(dragon_level=level, cps=cps, buildings=buildings, upgrades_bought=frozenset({324})), SUMMER)

    price = sum(100 * 1.15**n for n in range(20, 120))
    assert hint(120, price / 600 * 1.01)["id"] == "dragon-lesson" and hint(120, price / 600 * 0.99) is None
    assert hint(99, 1e30) is None and hint(120, 0) is None
    assert hint(120, 1e30, level=5)["id"] == "dragon-lesson", "Cursors"
    assert hint(120, 1e30, level=7) is None and hint(120, 1e30, level=27) is None


def test_a_cheap_change_of_season():
    def hint(cookies, uses=0, season="", bought=(181,)):
        return reminder(state(cookies=cookies, cps=1e9, season_uses=uses, season=season, upgrades_bought=frozenset(bought)), SUMMER)

    price = 1e9 + 60 * 1e9
    assert hint(50 * price)["id"] == "season" and hint(49 * price) is None
    assert hint(50 * price, uses=1) is None, "dearer the second time"
    assert hint(1e30, season="easter") is None and hint(1e30, bought=()) is None


def test_a_challenge_run_only_hears_what_matters_in_it():
    """In a Born again run heavenly upgrades and sugar lumps do nothing."""
    rich = {"cookies": 1e30, "lumps": 60, "upgrades_bought": frozenset({181, 324}), "buildings": (Building(200, 1),) * 3,
            "total_baked": 1e25, "ascension_mode": 1}
    assert reminder(state(**rich), SUMMER, rate=1) is None
    assert reminder(state(**rich | {"ascension_mode": 0}), SUMMER, rate=1)
    assert reminder(state(**rich, wrinklers=2), SUMMER)["id"] == "first-wrinkler"


def test_any_state_gives_one_short_hint_at_most():
    """The HUD's status holds the hint, so an error here would leave the player without a HUD."""
    chance = random.Random(5)
    pick = chance.choice
    seen = set()
    for _ in range(4000):
        now = GameState(
            cookies=10 ** chance.uniform(0, 120), total_baked=pick((0, 10 ** chance.uniform(0, 120))), cps=pick((0, 10 ** chance.uniform(-1, 90))),
            buildings=tuple(Building(pick((0, 1, 100, 150, 9000)), pick((0, 0, 1))) for _ in range(pick((1, 4, 20)))),
            upgrades_unlocked=frozenset(chance.sample((52, 53, 69, 86, 152), 2)), prestige=pick((0, 1, 1000, 1e15)),
            upgrades_bought=frozenset(chance.sample((52, 53, 69, 86, 152, 181, 264, 265, 324, 449), 5)), season=pick(("", "", "christmas")),
            lumps=pick((0, 3, 200)), ascension_mode=pick((0, 0, 0, 1)), run_started=pick((0, SUMMER - 5, SUMMER - 1e6, SUMMER + 50)),
            dragon_level=pick((0, 4, 5, 24, 27)), wrinklers=pick((0, 12)), wrinklers_popped=pick((0, 5)), in_wrinklers=pick((0, 1e60)),
            season_uses=pick((0, 40)), permanent_slots=pick(((), (-1, 4, -1, -1, -1))))
        dismissed = set()
        more = {"rate": pick((None, 0, 1e9, 1e100)), "ascending": pick((False, False, False, True))}
        while hint := reminder(now, pick((SUMMER, december(20))), dismissed, **more):
            assert set(hint) == {"id", "text"} and 20 < len(hint["text"]) <= 170 and hint["id"] not in dismissed
            dismissed.add(hint["id"])
            seen.add(hint["id"].split("-")[0])
        assert len(dismissed) <= 12
    assert seen == {"christmas", "golden", "one", "leftovers", "ascend", "slot", "first", "lumps", "dragon", "season"}


def test_warns_before_the_research_that_changes_everything():
    offered = state(upgrades_unlocked=frozenset({69}))
    assert reminder(offered, SUMMER)["id"] == "one-mind"
    assert reminder(replace(offered, upgrades_bought=frozenset({69})), SUMMER) is None


def test_unspent_lumps():
    def hint(lumps, farms=1, level=0, bought=()):
        buildings = (Building(20, 3), Building(5), Building(farms, level))
        found = reminder(state(lumps=lumps, buildings=buildings, upgrades_bought=frozenset(bought)), SUMMER)
        return found and found["id"]

    assert hint(-1) is None and hint(0) is None
    assert hint(1) == hint(4) == "lumps-first"
    assert hint(4, farms=0) is None, "nothing to spend it on yet"
    assert hint(4, level=1) is None
    assert (hint(12, level=1), hint(60, level=1)) == ("lumps-10", "lumps-50")
    assert hint(60, level=1, bought=[449]) is None, "unspent lumps are worth something by then"


def test_quiet_during_a_click_frenzy():
    near = state(cookies=1e9, upgrades_unlocked=frozenset({52}))
    assert reminder(replace(near, buffs=(Buff("Click frenzy", SUMMER + 5, 777),)), SUMMER) is None
    assert reminder(replace(near, buffs=(Buff("Click frenzy", SUMMER - 5, 777), Buff("Frenzy", SUMMER + 5, 7))), SUMMER)


def test_a_dismissed_hint_makes_room_for_the_next():
    busy = state(season="christmas", cookies=1e9, upgrades_unlocked=frozenset({52, 152}))
    first = reminder(busy, december(20))
    second = reminder(busy, december(20), {first["id"]})
    assert (first["id"], second["id"]) == ("christmas-2026", "golden-52")
    assert reminder(busy, december(20), {first["id"], second["id"]}) is None


# The session


def play(session, start, seconds, rate, total=0.0, step=2):
    for t in range(0, seconds + 1, step):
        session.add(start + t, total + rate * t)
    return start + seconds, total + rate * seconds


def test_counts_steady_play():
    session = Session()
    play(session, 1000, 150, 50, total=1e6)
    assert (session.seconds, session.earned) == (pytest.approx(150), pytest.approx(7500))
    assert session.per_hour == pytest.approx(180_000)
    assert session.history == pytest.approx([50, 50, 50])


def test_starts_empty():
    session = Session()
    assert (session.seconds, session.earned, session.per_hour, session.history) == (0, 0, 0, [])
    session.add(5, 1e9)
    assert session.earned == 0 and session.history == []


def test_keeps_the_last_hour():
    session = Session()
    now, total = play(session, 0, 3600, 1)
    play(session, now, 600, 9, total)
    assert len(session.history) == 60
    assert session.history == pytest.approx([1] * 50 + [9] * 10)


def test_spreads_out_news_that_comes_once_a_minute():
    session = Session()
    for minute in range(6):
        for second in range(0, 60, 5):  # the same save is read again and again
            session.add(minute * 61 + second, minute * 61 * 20.0)
    assert session.seconds == 5 * 61 and session.history == pytest.approx([20] * 6)


def test_ascending_starts_over_without_losing_the_session():
    session = Session()
    now, _ = play(session, 0, 60, 100, total=1e15)
    play(session, now + 2, 60, 5)
    assert session.earned == pytest.approx(6000 + 300) and session.seconds == pytest.approx(120)


def test_breaks_do_not_count():
    session = Session()
    now, total = play(session, 0, 60, 10)
    now, total = play(session, now + 7200, 60, 10, total + 1e6)  # closed, with cookies baked meanwhile
    session.add(now, None)
    play(session, now + 30, 60, 10, total + 1e6)
    assert session.seconds == pytest.approx(180) and session.earned == pytest.approx(1800)


def test_a_clock_set_back_does_no_harm():
    session = Session()
    now, total = play(session, 1000, 60, 10)
    session.add(now - 500, total + 10)
    play(session, now - 498, 60, 10, total + 30)
    assert session.earned == pytest.approx(600 + 20 + 600)


def test_the_pace_lately():
    session = Session()
    now, total = play(session, 0, 9 * 60, 5)
    assert session.lately is None, "too early to say"
    now, total = play(session, now, 60, 5, total)
    assert session.lately == pytest.approx(5)
    now, total = play(session, now, 50, 1000, total)
    assert session.lately == pytest.approx(5), "a minute counts once it is over"
    now, total = play(session, now, 10 + 14 * 60, 1000, total)
    assert session.lately == pytest.approx((10 * 5 + 15 * 1000) / 25)
    play(session, now, 60 * 60, 7, total)
    assert session.lately == pytest.approx(7), "only the last half hour"
