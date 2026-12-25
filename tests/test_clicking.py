"""Clicking at a pace: every click that is due gets made, never more than that, and only while the bot is there."""

import time

import pytest
from real_game import BROWSER, answers, heartbeat, linked_game, stopped_loop, until


@pytest.fixture(scope="module")
def pair():
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    with linked_game() as (link, game, news):
        game.js("Game.season = ''; Game.ClosePrompt(); 1")  # a new player is asked for a language first
        yield link, game, news


def stall(game, seconds):
    """Keep the page busy, so that nothing else gets a turn and the messages pile up."""
    game.js(f"(() => {{ const end = performance.now() + {seconds * 1000}; while (performance.now() < end); }})()")


def count(game):
    """(clicks, moment in seconds), straight after everything due has been done."""
    clicks, now = game.js("[Game.cookieClicks, Date.now()]")
    return clicks, now / 1000


def made_between(game, wait):
    first, start = count(game)
    wait()
    last, end = count(game)
    return last - first, end - start


# How many


@pytest.mark.parametrize("rate, real", [(1, 1), (45, 45), (500, 45)])
def test_keeps_the_pace(pair, rate, real):
    link, game, _ = pair
    with heartbeat(link, rate):
        time.sleep(0.2)
        clicks, seconds = made_between(game, lambda: time.sleep(2.2))
    assert seconds * real - 2 - real / 15 <= clicks <= seconds * real + 1


@pytest.mark.parametrize("nonsense", [0, -5, None, "9", True])
def test_no_pace_means_no_clicks(pair, nonsense):
    link, game, _ = pair
    with heartbeat(link, nonsense):
        clicks, _ = made_between(game, lambda: time.sleep(0.5))
    assert clicks == 0


def test_a_stall_loses_no_clicks(pair):
    link, game, _ = pair

    def bumpy():
        for _ in range(2):
            stall(game, 1)
            time.sleep(0.4)

    with heartbeat(link, 40):
        time.sleep(0.2)
        clicks, seconds = made_between(game, bumpy)
    assert seconds > 2.7
    assert seconds * 40 - 4 <= clicks <= seconds * 40 + 1


def test_never_goes_above_the_pace_on_average(pair):
    """Watched all the way, through stalls of every length. After a long one, two seconds' worth is all there is."""
    link, game, _ = pair
    with heartbeat(link, 45):
        first, start = count(game)
        most = 0
        for pause in (0.05, 0.3, 0, 0.9, 0.02, 1.6, 0.1, 2.6, 0.05):
            stall(game, pause)
            time.sleep(0.1)
            clicks, now = count(game)
            most = max(most, (clicks - first) - (now - start) * 45)
    assert most <= 1
    assert clicks - first >= (now - start - 0.6) * 45 - 4, "only the part of 2.6 seconds above 2 may be missing"


def test_forgets_what_was_due_during_a_long_sleep(pair):
    link, game, _ = pair
    with heartbeat(link, 40):
        time.sleep(0.2)
        first, _ = count(game)
        stall(game, 4)
        time.sleep(0.5)
        clicks = count(game)[0] - first
    assert 10 <= clicks <= 40 * 0.9, "carries on, but the four seconds are gone"


def test_keeps_the_pace_while_minimized(pair):
    link, game, _ = pair
    game.minimize()
    try:
        with heartbeat(link, 40):
            time.sleep(0.2)
            clicks, seconds = made_between(game, lambda: time.sleep(3))
        assert seconds * 40 - 6 <= clicks <= seconds * 40 + 1
    finally:
        game.minimize(False)


def test_the_players_own_clicks_all_count_too(pair):
    link, game, news = pair
    x, y, _ = answers(link, news, "state", lambda: None)[-1]["cookie"]
    made, first = news[-1]["made"], count(game)[0]
    with heartbeat(link, 45):
        for _ in range(12):
            for kind in ("mousePressed", "mouseReleased"):
                game.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left", clickCount=1)
            time.sleep(0.12)
    ours = answers(link, news, "state", lambda: None)[-1]["made"] - made
    assert ours > 45 and count(game)[0] - first == ours + 12


# When not


def test_stops_and_goes_on_with_the_bot(pair):
    link, game, _ = pair
    with heartbeat(link, 40):
        time.sleep(0.3)
    time.sleep(0.2)
    assert made_between(game, lambda: time.sleep(0.5))[0] == 0, "paused"

    link.order(do="pace", rate=40)  # but then the bot says nothing any more
    clicks, _ = made_between(game, lambda: time.sleep(4))
    assert 40 * 2.8 <= clicks <= 40 * 3.1
    assert made_between(game, lambda: time.sleep(0.4))[0] == 0
    link.order(do="tick")
    clicks, _ = made_between(game, lambda: time.sleep(1))
    assert 35 <= clicks <= 42, "goes on by itself, without making up for the silence"
    link.order(do="pace", rate=0)


def test_stops_at_once_when_the_connection_drops(pair):
    link, game, news = pair
    link.order(do="pace", rate=40)
    time.sleep(0.3)
    number = link.number
    link.connection.close()
    time.sleep(0.1)
    assert made_between(game, lambda: time.sleep(1))[0] == 0
    until(lambda: link.number > number and link.connected, 6)
    link.order(do="tick")
    assert made_between(game, lambda: time.sleep(0.5))[0] == 0, "waits for a new pace"
    assert answers(link, news, "state", lambda: None)[-1]["made"] == 0


@pytest.mark.parametrize("start, end", [
    ("Game.AscendTimer = 1", "Game.AscendTimer = 0; Game.OnAscend = 0"),
    ("Game.T = -45", "0"),  # as while a save is loading
    ("for (const n of ['Shimmering veil', 'Shimmering veil [off]']) Game.Upgrades[n].earn()",
     "for (const n of ['Shimmering veil', 'Shimmering veil [off]']) Game.Upgrades[n].bought = 0"),
])
def test_owes_nothing_for_time_without_a_cookie_to_click(pair, start, end):
    link, game, _ = pair
    with stopped_loop(game), heartbeat(link, 40):
        time.sleep(0.2)
        game.js("Game.T = Math.max(Game.T, 100); 1")
        game.js(f"{start}; 1")
        first, _ = count(game)
        for _ in range(6):
            game.js("Game.time = Date.now(); 1")  # no catching up, which would move the time on
            time.sleep(0.2)
        assert count(game)[0] == first
        game.js(f"{end}; Game.T = 100; 1")
        clicks, seconds = made_between(game, lambda: time.sleep(0.5))
        assert clicks <= seconds * 40 + 1
