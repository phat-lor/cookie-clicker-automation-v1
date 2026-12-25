"""On some desktops a game on another workspace isn't hidden but hardly gets to draw. Then it had better not try."""

import time
from contextlib import contextmanager

import pytest
from real_game import BROWSER, answers, heartbeat, linked_game, until


@pytest.fixture(scope="module")
def pair():
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    with linked_game() as (link, game, news):
        yield link, game, news


@contextmanager
def frames(game, how):
    """Take over the page's animation frames: "none", or one every so many milliseconds."""
    game.js(f"""window.realFrames = window.requestAnimationFrame; window.queued = [];
        window.requestAnimationFrame = act => {{ queued.push(act); return 1; }};
        window.give = () => queued.splice(0).forEach(act => act(performance.now()));
        window.giver = {how!r} === 'none' ? 0 : setInterval(give, {how!r}); 1""")
    try:
        yield
    finally:
        game.js("clearInterval(giver); window.requestAnimationFrame = realFrames; give(); 1")


def test_stops_drawing_without_animation_frames(pair):
    link, game, news = pair
    assert game.js("Game.visible") is True
    with frames(game, "none"):
        until(lambda: game.js("Game.visible") is False, 2)
        drawn = game.js("Game.drawT")
        time.sleep(0.5)
        assert game.js("Game.drawT") == drawn
        assert answers(link, news, "state", lambda: None)[-1]["hidden"]
        clicks = game.js("Game.cookieClicks")
        with heartbeat(link, 40):
            time.sleep(1.5)
        assert game.js("Game.cookieClicks") - clicks >= 50
    until(lambda: game.js("Game.visible") is True, 2)
    assert not answers(link, news, "state", lambda: None)[-1]["hidden"]


@pytest.mark.parametrize("apart", [950, 1050])
def test_one_frame_a_second_is_not_enough_to_draw(pair, apart):
    """What a game on another Hyprland workspace gets. The drawing must not keep switching on and off."""
    _, game, _ = pair
    with frames(game, apart):
        until(lambda: game.js("Game.visible") is False, 3)
        for _ in range(22):
            assert game.js("Game.visible") is False
            time.sleep(0.1)
    until(lambda: game.js("Game.visible") is True, 2)


def test_slow_but_steady_frames_are_fine(pair):
    _, game, _ = pair
    with frames(game, 66):
        time.sleep(0.5)
        for _ in range(12):
            assert game.js("Game.visible") is True
            time.sleep(0.1)


def test_leaves_a_hidden_page_to_the_game(pair):
    link, game, _ = pair
    game.minimize()
    try:
        for _ in range(8):
            link.look()
            time.sleep(0.2)
            assert game.js("Game.visible") is False
    finally:
        game.minimize(False)
    until(lambda: game.js("Game.visible") is True, 2)
    for _ in range(5):
        time.sleep(0.1)
        assert game.js("Game.visible") is True
