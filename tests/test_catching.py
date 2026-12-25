"""Catching cookies: none gets away, however slow the window's timers are, unless the player wants the first go."""

import time

import pytest
from real_game import BROWSER, heard, linked_game, stopped_loop, until

EVERY = ["golden cookie", "reindeer"]


@pytest.fixture(scope="module")
def pair():
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    with linked_game() as (link, game, news):
        yield link, game, news


@pytest.fixture
def frozen(pair):
    """The game with its own loop stopped, as if its timers never fired."""
    with stopped_loop(pair[1]):
        yield pair


def one_round(link):
    """What the bot does four times a second."""
    link.look()
    link.pop(EVERY)
    time.sleep(0.25)


def call_reindeer(game, count):
    """Have the game's own spawner send reindeer, each one as soon as the last has gone."""
    game.js(f"""Game.season = 'christmas'; Game.killShimmers(); window.herd = {{ left: {count}, sent: 0, longest: 0 }};
        window.callOne = () => {{
            const kind = Game.shimmerTypes.reindeer, one = Game.shimmers.find(s => s.type === 'reindeer');
            if (one) herd.longest = Math.max(herd.longest, Game.fps * one.dur - one.life);
            else if (herd.left > 0) {{ kind.time = kind.maxTime; herd.left--; herd.sent++; }}
        }};
        Game.registerHook('logic', callOne); 1""")
    return game.js("Game.reindeerClicked")


def dismiss_herd(game):
    game.js("Game.removeHook('logic', callOne); Game.killShimmers(); Game.season = ''; 1")


@pytest.mark.parametrize("hidden", [False, True])
def test_catches_every_reindeer(pair, hidden):
    link, game, news = pair
    game.minimize(hidden)
    news.clear()
    clicked = call_reindeer(game, 8)
    end = time.time() + 20
    while (game.js("herd.left") or game.js("Game.shimmers.length")) and time.time() < end:
        one_round(link)
    sent, longest = game.js("[herd.sent, herd.longest]")
    dismiss_herd(game)
    game.minimize(False)
    assert sent == 8
    assert len(heard(news, "popped")) == 8 and game.js("Game.reindeerClicked") == clicked + 8
    assert longest < 4 * 30 / 2, "too close to missing one"


@pytest.mark.parametrize("behind, frame", [(1.6, 1), (1.6, 40), (6, 1), (6, 20)])
def test_catches_a_reindeer_from_the_middle_of_a_catch_up(frozen, behind, frame):
    """One that shows up while the window catches up, even if it would also leave before the end of that."""
    link, game, news = frozen
    clicked = game.js("Game.reindeerClicked")
    one_round(link)
    game.js(f"""window.until = Game.T + {frame};
        window.callOne = () => {{
            if (Game.T !== until) return;
            const s = new Game.shimmer('reindeer'); s.spawnLead = 1;
        }};
        Game.registerHook('logic', callOne); 1""")
    news.clear()
    time.sleep(behind)
    frames = game.js("Game.T")
    link.look()
    link.pop(EVERY)
    until(lambda: heard(news, "state"))
    time.sleep(0.2)
    ran = game.js("Game.T") - frames
    dismiss_herd(game)
    assert ran == pytest.approx(min(5, behind) * 30, abs=12)  # one single catch-up
    assert [m["kind"] for m in heard(news, "popped")] == ["reindeer"]
    assert game.js("Game.reindeerClicked") == clicked + 1


def test_catches_nothing_in_a_catch_up_after_the_player_said_stop(frozen):
    """A paused bot keeps looking at the game, but no longer asks for cookies."""
    link, game, news = frozen
    game.js("Game.killShimmers(); 1")
    link.pop(EVERY)
    for _ in range(3):
        time.sleep(0.6)
        link.look()
    game.js("window.until = Game.T + 5; window.callOne = () => { if (Game.T === until) new Game.shimmer('reindeer'); };"
            "Game.registerHook('logic', callOne); 1")
    news.clear()
    time.sleep(2)
    link.look()
    until(lambda: heard(news, "state"))
    left = game.js("Game.shimmers.length")
    dismiss_herd(game)
    assert left == 1 and not heard(news, "popped")


# Giving the player the first go


def cookie(game, seconds, wrath=False):
    """A golden cookie with this much time left. Notes how much it had when it went."""
    game.js(f"""Game.killShimmers(); window.gone = null; (() => {{
        const it = new Game.shimmer('golden', {{ {"wrath" if wrath else "noWrath"}: true }}), die = it.die;
        it.life = Math.round({seconds} * Game.fps);
        it.die = function () {{ gone = this.life / Game.fps; die.call(this); }};
    }})(); 1""")


@pytest.mark.parametrize("wrath", [False, True])
def test_waits_for_the_last_seconds_if_the_player_wants_the_first_go(pair, wrath):
    link, game, news = pair
    game.js("Game.season = ''; 1")
    cookie(game, 3.5, wrath)
    game.js("new Game.shimmer('reindeer'); 1")
    news.clear()
    kinds = ["golden cookie", "wrath cookie", "reindeer"]
    link.order(do="pop", kinds=kinds, late=2)
    until(lambda: heard(news, "popped"))
    assert [m["kind"] for m in heard(news, "popped")] == ["reindeer"], "never waits with those"
    while game.js("gone") is None:
        link.order(do="pop", kinds=kinds, late=2)
        time.sleep(0.25)
    assert [m["kind"] for m in heard(news, "popped")][1:] == ["wrath cookie" if wrath else "golden cookie"]
    assert 1.6 <= game.js("gone") <= 2


@pytest.mark.parametrize("late", [0, None, -1, "3"])
def test_takes_it_at_once_otherwise(pair, late):
    link, game, news = pair
    cookie(game, 10)
    news.clear()
    link.order(do="pop", kinds=EVERY, late=late)
    until(lambda: heard(news, "popped"), 1)
    assert game.js("gone") > 9


def test_is_never_too_late_while_minimized(pair):
    """The game then moves on in leaps of a second, which is longer than the time that is left at the end."""
    link, game, news = pair
    game.minimize()
    try:
        for start in range(8):
            cookie(game, 1.2 + start * 0.13)
            news.clear()
            while game.js("gone") is None:
                link.look()
                link.order(do="pop", kinds=EVERY, late=0.2)
                time.sleep(0.25)
            assert heard(news, "popped"), f"missed the one with {1.2 + start * 0.13:.2f} seconds"
            assert game.js("gone") > 0
    finally:
        game.minimize(False)


@pytest.mark.parametrize("left", [0.1, 2.5, 4.8])
def test_is_never_too_late_in_a_long_catch_up(frozen, left):
    """Five seconds of the game go by in one step, and the cookie runs out somewhere in the middle."""
    link, game, news = frozen
    link.order(do="pop", kinds=EVERY, late=0.5)
    link.look()
    time.sleep(0.2)
    cookie(game, left)
    news.clear()
    time.sleep(5.2)
    link.look()
    until(lambda: heard(news, "popped"), 2)
    assert 0 < game.js("gone") <= 0.5
