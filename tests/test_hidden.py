"""Time in a hidden window: the game keeps going at its normal speed, and never faster."""

import time

import pytest
from real_game import BROWSER, answers, linked_game, stopped_loop


@pytest.fixture(scope="module")
def pair():
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    with linked_game() as (link, game, news):
        yield link, game, news


def earned_per_second(game, seconds, look=None):
    """Production over a stretch of real time that ends with the game fully caught up."""
    start = game.js("[Game.cookiesEarned, Date.now()]")
    end = time.time() + seconds
    while time.time() < end:
        time.sleep(0.25)
        if look:
            look()
    if look:
        time.sleep(1.7)
        look()
        time.sleep(0.2)
    end = game.js("[Game.cookiesEarned, Game.time]")
    return (end[0] - start[0]) / (end[1] - start[1]) * 1000


@pytest.fixture(scope="module")
def pace(pair):
    """What a plain bakery makes in the open: farms, no buffs, and nothing else going on."""
    _, game, _ = pair
    game.js("Game.season = ''; Game.killShimmers(); Game.killBuffs(); Game.Objects.Farm.getFree(50);"
            "Game.recalculateGains = 1; 1")
    time.sleep(0.3)
    normal = earned_per_second(game, 4)
    assert normal == pytest.approx(game.js("Game.cookiesPs"), rel=0.1)
    return normal


def test_earns_the_same_with_frozen_timers(pair, pace):
    link, game, _ = pair
    with stopped_loop(game):
        frames, start = game.js("Game.T"), time.time()
        assert earned_per_second(game, 3, link.look) == pytest.approx(pace, rel=0.1)
        assert game.js("Game.T") - frames <= (time.time() - start) * 30 + 1


def test_never_outruns_the_clock_together_with_the_games_loop(pair):
    """The worst case, on a clock that the test moves on: the game's slow timer fires right after every catch-up."""
    link, game, news = pair
    with stopped_loop(game):
        game.js("window.realNow = Date.now; window.ahead = 0; Date.now = () => realNow() + ahead; Game.time = Date.now(); 1")
        try:
            frames, start = game.js("[Game.T, Date.now()]")
            for _ in range(60):
                game.js("ahead += 1500; 1")
                answers(link, news, "state", lambda: None)
                game.js("window.realLoop(); 1")
            ran, end = game.js("[Game.T, Date.now()]")
        finally:
            game.js("Date.now = realNow; 1")
        due = (end - start) * 0.03
        assert due > 2700
        assert due - 3 <= ran - frames <= due + 1


def test_plays_at_full_speed_while_minimized(pair, pace):
    """The browser slows a hidden page's timers to one a second."""
    link, game, news = pair
    game.minimize()
    try:
        (frames, loops), start = game.js("[Game.T, Game.loopT]"), game.js("Date.now()")
        assert earned_per_second(game, 3, link.look) == pytest.approx(pace, rel=0.1)
        seconds = (game.js("Date.now()") - start) / 1000
        assert link.latest["hidden"]
        assert game.js("Game.T") - frames <= seconds * 30 + 1
        assert game.js("Game.loopT") - loops <= seconds + 2, "the timers weren't slowed at all"
        clicks = game.js("Game.cookieClicks")
        for _ in range(20):
            link.click()
            time.sleep(1 / 40)
        assert answers(link, news, "bought", lambda: link.buy("building", "Cursor", 1e30))[0]["ok"]
        assert game.js("Game.cookieClicks") - clicks >= 18
    finally:
        game.minimize(False)


def test_wakes_a_window_whose_timers_are_held_to_once_a_minute():
    """After a while the browser runs a hidden page's timers only once a minute.

    For a page that is hidden as soon as it opens, the tests ask for that to happen within seconds.
    """
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    with linked_game() as (link, game, _):
        game.minimize()
        seen, end = [], time.time() + 25
        while len(seen) < 3 or seen[-1] != seen[-3]:  # no loop at all for four seconds
            if time.time() > end:
                pytest.skip("the browser never held the timers back")
            seen.append(game.js("Game.loopT"))
            time.sleep(2)
        game.js("Game.season = ''; Game.Objects.Farm.getFree(50); Game.CalculateGains();"
                "Game.time = Date.now(); Game.accumulatedDelay = 0; 1")
        assert earned_per_second(game, 5, link.look) == pytest.approx(game.js("Game.cookiesPs"), rel=0.1)
