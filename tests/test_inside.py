"""Drive the real game code through the mod, the way the bot does."""

import json
import time

import pytest
from real_game import (
    BROWSER,
    answers,
    free_port,
    heard,
    linked_game,
    stopped_loop,
    until,
)
from websockets.exceptions import InvalidStatus
from websockets.sync.client import connect

__all__ = ["free_port", "until"]  # used by the other tests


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


def ask(link, what):
    return lambda: link.order(do=what)


def show_news(game, luck):
    """Have the game write a news line itself, with its dice set to the lucky or the unlucky side."""
    game.js(f"""Game.Upgrades['Fortune cookies'].earn(); Game.T = Math.max(Game.T, 1000);
        window.dice = Math.random; Math.random = () => {luck};
        try {{ Game.getNewTicker(); }} finally {{ Math.random = window.dice; }} 1""")


def test_reports_the_state(pair):
    link, game, _ = pair
    until(lambda: link.state is not None)
    assert len(link.state.buildings) == game.js("Game.ObjectsN")
    assert link.latest["cookie"][2] > 50
    assert link.latest["idle"] > 1e6 and link.latest["held"] is False, "nobody has touched the game yet"
    assert link.latest["baked"] == pytest.approx(game.js("Game.cookiesEarned"), rel=0.5, abs=100)
    assert not (link.latest["ascending"] or link.latest["asleep"] or link.latest["veil"])


def test_tells_how_strong_the_running_effects_are(pair):
    link, game, news = pair

    def boost(*effects):
        gains = "".join(f"Game.gainBuff('{name}', 60, {power});" for name, power in effects)
        game.js(f"Game.killBuffs(); {gains} 1")
        return answers(link, news, "state", lambda: None)[-1]["boost"]

    assert boost() == 1
    assert boost(("frenzy", 7), ("click frenzy", 777)) == 7 * 777
    assert boost(("frenzy", 7), ("clot", 0.5)) == 3.5
    assert boost(("cursed finger", 1000)) == 1  # production stops, but clicks more than make up for it
    assert boost(("cookie storm", 7)) == 1  # no multiplier of its own
    game.js("Game.killBuffs(); 1")


def test_counts_the_cookies_on_screen(pair):
    link, game, news = pair
    game.js("Game.killShimmers(); for (let i = 0; i < 2; i++) new Game.shimmer('golden', {noWrath: true});"
            "new Game.shimmer('golden', {wrath: true}); new Game.shimmer('reindeer'); 1")
    seen = answers(link, news, "state", lambda: None)[-1]["waiting"]
    assert seen == {"golden cookie": 2, "wrath cookie": 1, "reindeer": 1}
    game.js("Game.killShimmers(); 1")
    assert set(answers(link, news, "state", lambda: None)[-1]["waiting"].values()) == {0}


def test_makes_single_clicks(pair):
    link, game, news = pair
    before = game.js("Game.cookieClicks")
    made = answers(link, news, "state", lambda: None)[-1]["made"]
    for _ in range(5):
        link.click()
        time.sleep(0.05)
    assert answers(link, news, "state", lambda: None)[-1]["made"] == made + 5
    assert game.js("Game.cookieClicks") == before + 5


def test_catches_only_the_chosen_cookies(pair):
    link, game, news = pair
    game.js("Game.killShimmers(); new Game.shimmer('golden',{noWrath:true}); new Game.shimmer('reindeer');"
            "new Game.shimmer('golden',{wrath:true}); 1")
    news.clear()
    link.pop(["golden cookie", "reindeer"])
    until(lambda: len(heard(news, "popped")) == 2)
    assert game.js("Game.shimmers.length") == 1 and game.js("Game.shimmers[0].wrath") == 1
    game.js("Game.killShimmers(); 1")


@pytest.mark.parametrize("mode", [1, -1])
def test_buys_one_building_even_in_sell_mode(pair, mode):
    link, game, news = pair
    game.js(f"Game.cookies = 1000; Game.Objects.Cursor.getFree(5); Game.buyMode = {mode}; 1")
    owned = game.js("Game.Objects.Cursor.amount")
    news.clear()
    link.buy("building", "Cursor", 1000)
    until(lambda: heard(news, "bought"))
    assert heard(news, "bought")[0]["ok"] and game.js("Game.Objects.Cursor.amount") == owned + 1
    assert game.js("Game.buyMode") == mode
    until(lambda: game.js("Game.Objects.Cursor.bulkPrice == (Game.buyMode == 1 ? "
                          "Game.Objects.Cursor.getSumPrice(1) : Game.Objects.Cursor.getReverseSumPrice(1))"))
    game.js("Game.buyMode = 1; 1")


def test_refuses_what_it_should_not_buy(pair):
    link, game, news = pair
    game.js("Game.cookies = 1e30; Game.Unlock('One mind'); Game.Unlock('Festive biscuit'); 1")
    for kind, name, most in (("upgrade", "One mind", 1e30), ("upgrade", "Festive biscuit", 1e30),
                             ("upgrade", "Kitten helpers", 1e30), ("building", "Farm", 1), ("building", "Nonsense", 1),
                             ("building", "constructor", 1)):
        news.clear()
        link.buy(kind, name, most)
        until(lambda: heard(news, "bought"))
        assert not heard(news, "bought")[0]["ok"], name
    assert not game.js("Game.Has('One mind')")


def test_leaves_upgrades_in_the_vault(pair):
    link, game, news = pair
    game.js("Game.cookies = 1e30; Game.Upgrades['Inspired checklist'].earn(); Game.Unlock('Lucky day');"
            "Game.Upgrades['Lucky day'].vault(); 1")
    assert not answers(link, news, "bought", lambda: link.buy("upgrade", "Lucky day", 1e30))[0]["ok"]
    game.js("Game.Upgrades['Lucky day'].unvault(); 1")
    assert answers(link, news, "bought", lambda: link.buy("upgrade", "Lucky day", 1e30))[0]["ok"]


@pytest.mark.parametrize("panel", ["", "santa", "dragon"])
def test_opens_presents_and_leaves_the_panels_alone(pair, panel):
    link, game, news = pair
    game.js(f"""Game.cookies = 1e6; Game.santaLevel = 0;
        Game.Upgrades['A festive hat'].earn(); Game.Upgrades['A crumbly egg'].earn();
        Game.ToggleSpecialMenu(0); Game.specialTab = '{panel}'; if ('{panel}') Game.ToggleSpecialMenu(1); 1""")
    assert answers(link, news, "present", ask(link, "evolve"))
    assert game.js("Game.santaLevel") == 1
    assert game.js("Game.specialTab") == panel
    assert game.js("l('specialPopup').classList.contains('onScreen')") is bool(panel)
    game.js("Game.ToggleSpecialMenu(0); 1")


@pytest.mark.parametrize("keep, opened", [(None, True), (100_000, True), (200_000, False), (-1e9, True), ("much", True)])
def test_presents_leave_enough_in_the_bank(pair, keep, opened):
    link, game, news = pair
    game.js("Game.season = ''; Game.killShimmers(); Game.Upgrades['A festive hat'].earn(); Game.santaLevel = 6; Game.cookies = 1e6; 1")
    told = answers(link, news, "present", lambda: link.order(do="evolve", keep=keep))
    assert bool(told) is opened and game.js("Game.santaLevel") == 6 + opened
    if opened:
        assert told[0]["price"] == 7**7


def mouse(game, kind, x=300, y=300, **more):
    """A real mouse event, as from the player's hand."""
    game.call("Input.dispatchMouseEvent", type=kind, x=x, y=y, **more)


def test_notices_the_player_at_the_mouse_and_the_keyboard(pair):
    link, game, news = pair

    def look():
        now = answers(link, news, "state", lambda: None)[-1]
        return now["idle"], now["held"]

    mouse(game, "mouseMoved")
    time.sleep(0.4)
    assert 0.4 <= look()[0] < 1.4 and look()[1] is False
    mouse(game, "mouseMoved", x=310)
    assert look()[0] < 0.3
    time.sleep(0.4)
    mouse(game, "mouseMoved", x=310)
    assert look()[0] >= 0.4, "the same place again is no movement"
    game.call("Input.dispatchKeyEvent", type="rawKeyDown", key="a", code="KeyA", windowsVirtualKeyCode=65)
    game.call("Input.dispatchKeyEvent", type="keyUp", key="a", code="KeyA", windowsVirtualKeyCode=65)
    assert look()[0] < 0.3

    mouse(game, "mousePressed", x=310, button="left", buttons=1, clickCount=1)
    time.sleep(0.4)
    assert look()[0] >= 0.4 and look()[1] is True, "holding still with the button down"
    mouse(game, "mouseReleased", x=310, button="left", buttons=0, clickCount=1)
    assert look()[0] < 0.3 and look()[1] is False
    mouse(game, "mousePressed", x=310, button="left", buttons=1, clickCount=1)
    game.js("window.dispatchEvent(new Event('blur')); 1")
    assert look()[1] is False, "the button may have been let go in another window"
    mouse(game, "mouseReleased", x=310, button="left", buttons=0, clickCount=1)


def test_takes_neither_scripts_nor_itself_for_the_player(pair):
    link, game, news = pair
    game.js("Game.killShimmers(); new Game.shimmer('reindeer'); 1")
    first = answers(link, news, "state", lambda: None)[-1]["idle"]
    game.js("for (const kind of ['mousemove', 'mousedown', 'wheel']) document.body.dispatchEvent(new MouseEvent(kind, "
            "{ bubbles: true, screenX: 5, buttons: 1 })); document.body.dispatchEvent(new KeyboardEvent('keydown', { bubbles: true })); 1")
    link.order(do="pace", rate=40)
    link.pop(["reindeer"])
    time.sleep(0.5)
    link.order(do="pace", rate=0)
    now = answers(link, news, "state", lambda: None)[-1]
    assert now["idle"] >= first + 0.5 and now["held"] is False


def test_clicks_a_fortune_once(pair):
    link, game, news = pair
    game.js("Game.Upgrades['Fortune #001'].unlocked = 0; 1")
    show_news(game, 0)
    told = answers(link, news, "fortune", ask(link, "fortune"))
    assert len(told) == 1 and told[0]["ok"] and told[0]["text"].startswith("#001")
    assert game.js("Game.Upgrades['Fortune #001'].unlocked") == 1
    assert not answers(link, news, "fortune", ask(link, "fortune"))


def test_a_fortune_can_be_a_golden_cookie(pair):
    link, game, news = pair
    game.js("Game.killShimmers(); Game.fortuneGC = 0; Game.fortuneCPS = 1;"
            "for (const u of Object.values(Game.Tiers.fortune.upgrades)) u.unlocked = 1; 1")
    show_news(game, 0)
    assert "lucky day" in answers(link, news, "fortune", ask(link, "fortune"))[0]["text"]
    assert game.js("Game.fortuneGC") == 1 and game.js("Game.shimmers.length") >= 1
    game.js("Game.killShimmers(); 1")


def test_leaves_other_news_alone(pair):
    link, game, news = pair
    clicks = game.js("Game.TickerClicks")
    show_news(game, 0.5)
    assert not answers(link, news, "fortune", ask(link, "fortune"))
    game.js("window.width = Game.windowW; Game.windowW = 500; Game.fortuneGC = 0; 1")
    show_news(game, 0)  # too narrow, so the line reads "help me!" instead
    assert game.js("Game.TickerEffect.type") == "fortune"
    assert not answers(link, news, "fortune", ask(link, "fortune"))
    assert game.js("Game.TickerClicks") == clicks
    game.js("Game.windowW = window.width; Game.getNewTicker(); 1")


def plant_lump(game, age, mode=0):
    game.js(f"Game.ascensionMode = {mode}; Game.lumpsTotal = 5; Game.lumps = 5; Game.lumpCurrentType = 0;"
            f"Game.computeLumpTimes(); Game.lumpT = Date.now() - ({age}); 1")


def test_harvests_a_ripe_lump_once(pair):
    link, game, news = pair
    plant_lump(game, "Game.lumpRipeAge + 5000")
    assert answers(link, news, "lump", ask(link, "lump")) == [{"type": "lump", "amount": 1}]
    assert game.js("Game.lumps") == 6
    assert not answers(link, news, "lump", ask(link, "lump"))


@pytest.mark.parametrize("age, mode", [("0", 0), ("Game.lumpMatureAge + 5000", 0), ("Game.lumpRipeAge - 5000", 0),
                                       ("Game.lumpOverripeAge + 5000", 0), ("Game.lumpRipeAge + 5000", 1)])
def test_leaves_other_lumps_alone(frozen, age, mode):
    """Mature ones can fail, overripe ones fall by themselves, and "Born again" runs hide them."""
    link, game, news = frozen
    plant_lump(game, age, mode)
    assert not answers(link, news, "lump", ask(link, "lump"))
    assert game.js("Game.lumps") == 5
    game.js("Game.ascensionMode = 0; Game.lumpT = Date.now(); 1")


def test_no_lumps_before_the_first_billion(pair):
    link, game, news = pair
    game.js("Game.lumpsTotal = -1; Game.lumps = -1; Game.cookiesEarned = 1; Game.cookiesReset = 0; Game.lumpT = 0; 1")
    assert not answers(link, news, "lump", ask(link, "lump"))


def test_keeps_the_players_own_click(frozen):
    """The game notes a click on a wrinkler or a tab until its next frame. The bot must not wipe it."""
    link, game, _ = frozen
    game.js("Game.killShimmers(); new Game.shimmer('golden', {noWrath: true}); Game.Click = 1; 1")
    clicks = game.js("Game.cookieClicks")
    link.click()
    link.pop(["golden cookie"])
    until(lambda: game.js("Game.cookieClicks") == clicks + 1 and game.js("Game.shimmers.length") == 0)
    assert game.js("Game.Click") == 1


VEIL = "for (const n of ['Shimmering veil', 'Shimmering veil [off]']) Game.Upgrades[n].earn(); Game.Upgrades['Shimmering veil [on]'].bought = 0;"


def test_does_not_break_the_shimmering_veil(pair):
    """A new one costs a day of cookies, so a player who has it on wants to play without clicks."""
    link, game, news = pair
    everything = ["golden cookie", "wrath cookie", "reindeer"]
    game.js(f"{VEIL} Game.killShimmers(); new Game.shimmer('golden', {{noWrath: true}}); new Game.shimmer('reindeer'); 1")
    clicks = game.js("Game.cookieClicks")
    news.clear()
    link.order(do="pace", rate=40)
    for _ in range(5):
        link.click()
        link.pop(everything)
        link.look()
        time.sleep(0.1)
    assert heard(news, "state")[-1]["veil"] and not heard(news, "popped")
    assert game.js("Game.cookieClicks") == clicks and game.js("!!Game.Has('Shimmering veil [off]')")
    assert [m["text"] for m in heard(news, "note")] == ["Not clicking while your Shimmering veil is on."]

    game.js("Game.loseShimmeringVeil('click'); 1")  # the player's own click breaks it
    assert len(answers(link, news, "popped", lambda: link.pop(everything))) == 2
    until(lambda: game.js("Game.cookieClicks") > clicks + 3)
    assert not answers(link, news, "state", lambda: None)[-1]["veil"]
    game.js(f"{VEIL} 1")
    until(lambda: heard(news, "note"), 2)  # said again, because it is a new choice
    link.order(do="pace", rate=0)
    game.js("Game.Upgrades['Shimmering veil'].bought = 0; 1")


def test_says_nothing_about_the_veil_while_it_would_not_click_anyway(pair):
    link, game, news = pair
    game.js(f"{VEIL} 1")
    for _ in range(3):
        assert not answers(link, news, "note", lambda: link.pop([]))
    assert heard(news, "state")[-1]["veil"]
    game.js("Game.Upgrades['Shimmering veil'].bought = 0; 1")


def test_does_not_drive_holobore_away(pair):
    link, game, news = pair
    game.js("Game.Objects.Temple.getFree(1); Game.Objects.Temple.level = 1; Game.LoadMinigames(); 1")
    until(lambda: game.js("!!(Game.hasGod && Game.Objects.Temple.minigameLoaded)"))
    game.js("var M = Game.Objects.Temple.minigame; M.slotGod(M.gods.asceticism, 0); Game.killShimmers();"
            "for (const wrath of [0, 1]) new Game.shimmer('golden', wrath ? {wrath: 1} : {noWrath: true}); new Game.shimmer('reindeer'); 1")
    everything = ["golden cookie", "wrath cookie", "reindeer"]
    told = answers(link, news, "popped", lambda: [link.pop(everything) for _ in range(3)])
    assert [m["kind"] for m in told] == ["reindeer"]
    assert [m["text"] for m in heard(news, "note")] == ["Leaving golden cookies alone while Holobore is in your pantheon."]
    assert game.js("[Game.hasGod('asceticism'), M.swaps]") == [1, 3]
    game.js("M.slotGod(M.gods.asceticism, -1); 1")
    assert len(answers(link, news, "popped", lambda: link.pop(everything))) == 2


def test_plays_on_under_an_open_question(pair):
    link, game, news = pair
    game.js("Game.cookies = 1e6; Game.Ascend(); 1")
    before = game.js("l('promptContent').innerHTML")
    clicks = game.js("Game.cookieClicks")
    link.click()
    link.order(do="evolve")
    assert answers(link, news, "bought", lambda: link.buy("building", "Cursor", 1e6))[0]["ok"]
    assert game.js("Game.cookieClicks") == clicks + 1
    assert game.js("Game.promptOn") == 1 and game.js("l('promptContent').innerHTML") == before
    game.js("Game.ClosePrompt(); 1")


def test_waits_while_the_game_sleeps(pair):
    """What is earned in sleep mode is thrown away when the game wakes up and loads its save."""
    link, game, news = pair
    game.js("Game.Timeout(); 1")
    time.sleep(0.2)
    frames, clicks = game.js("Game.T"), game.js("Game.cookieClicks")
    link.click()
    time.sleep(1.6)
    assert not answers(link, news, "bought", lambda: link.buy("building", "Cursor", 1e9))
    assert link.latest["asleep"]
    assert game.js("Game.T") == frames and game.js("Game.cookieClicks") == clicks
    game.js("Game.Resume(); 1")


def test_does_nothing_while_ascending(pair):
    link, game, news = pair
    game.js("Game.cookies = 1e6; Game.Ascend(1); 1")
    orders = (link.click, ask(link, "evolve"), ask(link, "fortune"), ask(link, "lump"), lambda: link.pop(["golden cookie"]),
              lambda: link.buy("building", "Cursor", 1e6))
    for finished in (False, True):  # first the animation, then the heavenly screen
        if finished:
            game.js("Game.AscendTimer = Game.AscendDuration; 1")
            until(lambda: game.js("Game.OnAscend") == 1)
        clicks = game.js("Game.cookieClicks")
        for order in orders:
            assert not answers(link, news, "bought", order)
            assert {m["type"] for m in news} == {"state"}
        assert link.latest["ascending"] and game.js("Game.cookieClicks") == clicks
    game.js("Game.Reincarnate(1); 1")
    answers(link, news, "state", lambda: None)
    assert not link.latest["ascending"]


def test_comes_back_after_the_game_reloads(pair):
    link, game, _ = pair
    first = link.connection
    game.reload()
    until(lambda: link.connection is not first)
    game.load_mod()
    until(lambda: link.connected)
    clicks = game.js("Game.cookieClicks")
    link.click()
    until(lambda: game.js("Game.cookieClicks") == clicks + 1)


def test_turns_away_strangers(pair):
    link, *_ = pair
    address = f"ws://127.0.0.1:{link.port}"
    with pytest.raises(InvalidStatus):
        connect(address, origin="https://example.com")
    with connect(address, origin="file://") as fake:
        fake.send(json.dumps({"type": "hello", "nonce": "any"}))
        assert json.loads(fake.recv(timeout=3))["do"] == "prove"
        fake.send(json.dumps({"type": "proof", "proof": "a guess"}))
        with pytest.raises(Exception, match="wrong key|1008"):
            fake.recv(timeout=3)
    assert link.connected
