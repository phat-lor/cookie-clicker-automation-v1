"""The mod as the host of the suite's parts, tried with small made-up parts in the real game."""

import time

import pytest
from real_game import BROWSER, KEY, answers, heard, linked_game, until

from cookie_clicker_automation_v1.inside import InsideGame
from cookie_clicker_automation_v1.state import decode

# Each part writes down what it is asked to do. `broken` makes one fail, `says` changes what the vault answers.
PARTS = """
window.log = []; window.ticks = {}; window.broken = window.broken || {};
window.says = { enter: true, leave: true, keep: 'p1', restore: true, mark: '' }; window.released = []; window.marks = [];
const write = (who, what, detail) => {
    log.push(who + ' ' + what + (detail === undefined ? '' : ' ' + JSON.stringify(detail)));
    if (broken[who + ' ' + what]) throw new Error('oops');
};
function makeVault(tell) {
    let copy = false, held = false;
    window.tellPlayer = tell;
    window.loseCopy = () => { copy = false; };
    return {
        list: () => [{ id: 'p1', time: 1, label: 'First', cookies: 5 }],
        keep: label => { write('vault', 'keep', label); return says.keep; },
        restore: id => { write('vault', 'restore', id); return says.restore; },
        sandboxed: () => copy,
        enter: () => { write('vault', 'enter'); return copy = says.enter; },
        leave: () => { write('vault', 'leave'); copy = !says.leave; return says.leave; },
        holdSteam: on => { held = on; write('vault', 'hold', on); },
        steamHeld: () => held, releaseSteam: yes => { released.push(yes); },
        saveMark: () => { if (broken['vault mark']) throw new Error('oops'); return says.mark; }, loadMark: text => { marks.push(text); }
    };
}
function fake(name, tier, catalogue, presets) {
    return (tell, vault) => {
        write(name, 'make', !!vault);
        return {
            tier, catalogue, presets,
            apply: values => write(name, 'apply', values),
            act: (id, value) => { write(name, 'act', [id, value]); return value !== 'no'; },
            tick: now => { ticks[name] = (ticks[name] || 0) + 1; if (broken[name + ' tick']) throw new Error('oops'); },
            unavailable: () => { if (broken[name + ' unavailable']) throw new Error('oops'); return { [catalogue[0].id]: 'Not yet' }; },
            stop: () => write(name, 'stop')
        };
    };
}
const makeBlatant = fake('cheats', 'blatant', [
    { id: 'blatant_speed', type: 'range', default: 1, min: 1, max: 10 },
    { id: 'blatant_rain', type: 'action' }
], [{ id: 'wild', label: 'Wild', values: { blatant_speed: 10 } }]);
const makeAutopilot = fake('pilot', 'autopilot', [
    { id: 'auto_garden', type: 'toggle', default: false },
    { id: 'auto_style', type: 'choice', default: 'calm', options: [{ value: 'calm' }, { value: 'keen' }] },
    { id: 'auto_go', label: 'Go', type: 'action' }
], []);
function makeInsight() { return { read: () => { if (broken['insight read']) throw new Error('oops'); return [{ id: 'luck', value: '1' }]; } }; }
"""
CALM = 'pilot apply {"auto_garden":false,"auto_style":"calm"}'
AS_NEW = "broken = {}; says = { enter: true, leave: true, keep: 'p1', restore: true, mark: '' }; released = []; marks = []; 1"
ID = "cookie clicker automation v1"


@pytest.fixture(scope="module")
def host():
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    with linked_game(PARTS) as (link, game, news):
        yield link, game, news


def told(news):
    return [m["text"] for m in heard(news, "note")]


def wish(host, **values):
    """Send the player's choices. Returns what the parts and the vault were asked to do, in order."""
    link, game, news = host
    game.js("log.length = 0; 1")
    answers(link, news, "state", lambda: link.order(do="suite", values={"extras": {}, **values}))
    return game.js("log")


@pytest.fixture
def quiet(host):
    """Nothing is on and nothing is broken, as after a normal start."""
    host[1].js(AS_NEW)
    wish(host)
    yield host
    host[1].js(AS_NEW)
    wish(host)


def suite_news(host, expected):
    """Wait for news about the suite that fits. It comes once a second at most."""
    link, _, news = host
    until(lambda: link.look() and any(expected(m) for m in heard(news, "suite")[-1:]), 3)
    return heard(news, "suite")[-1]


# What is on offer


def test_offers_what_the_parts_can_do(host):
    _, game, news = host
    assert game.js("log.slice(0, 2)") == ["cheats make true", "pilot make true"], "made with the vault, and once"
    offer = heard(news, "catalogue")[0]
    assert [(item["id"], item["tier"]) for item in offer["items"]] == [
        ("blatant_speed", "blatant"), ("blatant_rain", "blatant"),
        ("auto_garden", "autopilot"), ("auto_style", "autopilot"), ("auto_go", "autopilot")]
    assert offer["presets"] == [{"id": "wild", "label": "Wild", "values": {"blatant_speed": 10}, "tier": "blatant"}]


def test_does_nothing_before_the_player_has_chosen(host):
    """This has to come before the first choice. Nothing may be applied, and no part gets a turn."""
    link, game, news = host
    answers(link, news, "state", lambda: None)
    answers(link, news, "state", lambda: link.order(do="act", id="auto_go"))
    time.sleep(0.2)
    assert game.js("log.length") == 2 and game.js("ticks") == {}


def test_the_first_choice_cannot_be_blatant(host):
    """The switch never survives a restart, even if the bot on the other side still has it on."""
    assert wish(host, blatant=True) == [CALM]
    assert told(host[2]) == ["Blatant mode always starts off. Switch it on again if you want it."]
    assert "vault enter" in wish(host, blatant=True)
    wish(host)


# Values


def test_fills_in_defaults_and_mends_nonsense(quiet):
    assert wish(quiet) == [], "already running with the same values"
    keen = {"auto_garden": True, "auto_style": "keen", "unknown": 1}
    assert wish(quiet, extras=keen) == ['pilot apply {"auto_garden":true,"auto_style":"keen"}']
    assert wish(quiet, extras=keen) == []
    assert wish(quiet, extras={"auto_garden": "yes", "auto_style": "wild"}) == [CALM]


@pytest.mark.parametrize("value, used", [(5, 5), (99, 10), (-3, 1), ("5", 1), (None, 1), (True, 1)])
def test_keeps_numbers_in_their_range(quiet, value, used):
    lines = wish(quiet, blatant=True, extras={"blatant_speed": value})
    assert f'cheats apply {{"blatant_speed":{used}}}' in lines


# Blatant mode


def test_a_game_worth_keeping_is_stored_before_anything_is_done_to_it():
    """Once, and never when there is a restore point already."""
    for baked, stored in ((2e6, True), (5e5, False)):
        with linked_game(PARTS.replace("list: () => [{ id: 'p1', time: 1, label: 'First', cookies: 5 }]", "list: () => log.some(line => line.startsWith('vault keep')) ? [{ id: 'p1' }] : []")) as (link, game, news):
            game.js(f"Game.cookiesEarned = {baked}; 1")
            link.order(do="suite", values={"extras": {}})
            until(lambda: heard(news, "suite"))
            link.order(do="suite", values={"extras": {"auto_garden": True}})
            time.sleep(1.2)
            kept = [line for line in game.js("log") if line.startswith("vault keep")]
            assert kept == (['vault keep "Before the first start"'] if stored else [])


def test_blatant_parts_only_run_on_a_copy(quiet):
    link, game, news = quiet
    assert wish(quiet, blatant=True) == ["pilot stop", "vault hold true", "vault enter", 'cheats apply {"blatant_speed":1}', CALM]
    now = suite_news(quiet, lambda m: m["blatant"])
    assert now["sandbox"] and now["steam_held"]
    assert wish(quiet, blatant=True, extras={"blatant_speed": 3}) == ['cheats apply {"blatant_speed":3}']
    assert answers(link, news, "state", lambda: None)[-1]["blatant"]
    game.js("ticks = {}; 1")
    until(lambda: game.js("(ticks.cheats || 0) > 3 && (ticks.pilot || 0) > 3"))

    assert wish(quiet) == ["cheats stop", "pilot stop", "vault leave", "vault hold false", CALM]
    assert told(news) == ["Blatant mode is off. Your own game is back."]
    game.js("ticks = {}; 1")
    until(lambda: game.js("(ticks.pilot || 0) > 3"))
    assert "cheats" not in game.js("ticks")
    now = suite_news(quiet, lambda m: not m["blatant"])
    assert not (now["sandbox"] or now["steam_held"])


def test_the_bot_can_rely_on_what_it_hears_about_blatant_mode(quiet):
    """It switches its own setting off after a refusal, so no message may look like one half-way through."""
    link, game, news = quiet

    def heard_after(**values):
        news.clear()
        for _ in range(3):  # these were on their way before the order
            link.look()
        link.order(do="suite", values={"extras": {}, **values})
        link.look()
        until(lambda: len(heard(news, "state")) == 5)
        return [(m["asked"], m["blatant"]) for m in heard(news, "state")]

    assert heard_after(blatant=True) == [(False, False)] * 3 + [(True, True)] * 2
    assert heard_after(blatant=True, blatant_real=True) == [(True, True)] * 5
    assert heard_after(blatant=False) == [(True, True)] * 3 + [(False, False)] * 2
    game.js("says.enter = false; 1")
    assert heard_after(blatant=True) == [(False, False)] * 3 + [(True, False)] * 2, "refused"
    game.js(AS_NEW)
    wish(quiet)
    wish(quiet, blatant=True)
    news.clear()
    game.js("loseCopy(); 1")
    until(lambda: heard(news, "state"))
    assert (heard(news, "state")[0]["asked"], heard(news, "state")[0]["blatant"]) == (True, False), "at once"


def test_refuses_without_a_copy(quiet):
    quiet[1].js("says.enter = false; 1")
    assert wish(quiet, blatant=True) == ["pilot stop", "vault hold true", "vault enter", "vault hold false", CALM]
    assert told(quiet[2]) == ["Blatant mode stays off: your save couldn't be copied."]
    time.sleep(1.2)
    assert not any(m["blatant"] or m["sandbox"] for m in heard(quiet[2], "suite"))


def test_plays_for_real_only_after_a_restore_point(quiet):
    _, game, news = quiet
    lines = wish(quiet, blatant=True, blatant_real=True)
    assert lines == ['vault keep "Before playing for real"', "vault hold true", 'cheats apply {"blatant_speed":1}']
    assert not suite_news(quiet, lambda m: m["blatant"])["sandbox"]
    assert wish(quiet) == ["cheats stop", "vault hold false"]

    game.js("says.keep = null; 1")
    assert wish(quiet, blatant=True, blatant_real=True) == ['vault keep "Before playing for real"']
    assert told(news) == ["Blatant mode stays off: a restore point couldn't be stored."]


def test_goes_back_and_forth_between_the_copy_and_the_real_save(quiet):
    def cheating(**values):
        return [line for line in wish(quiet, blatant=True, **values) if not line.startswith("pilot")]

    cheating()
    assert cheating(blatant_real=True) == [
        "cheats stop", "vault leave", 'vault keep "Before playing for real"', 'cheats apply {"blatant_speed":1}']
    assert cheating() == ["cheats stop", "vault enter", 'cheats apply {"blatant_speed":1}']


def test_holds_steam_only_if_wanted(quiet):
    assert wish(quiet, blatant=True, hold_steam=False)[-3:] == ["vault hold false", 'cheats apply {"blatant_speed":1}', CALM]
    assert wish(quiet, blatant=True, hold_steam=True) == ["vault hold true"]


def test_tells_the_vault_whether_steam_may_have_the_achievements(quiet):
    """Also while blatant mode is off, because a save that was cheated in earlier can still be held back."""
    game = quiet[1]
    game.js("released = []; 1")
    wish(quiet, hold_steam=False)
    wish(quiet, hold_steam=True)
    wish(quiet)
    assert game.js("released") == [True, False, False]


@pytest.mark.parametrize("mark", ["'cheated'", "new String('cheated')"])
def test_a_mark_goes_with_the_save(quiet, mark):
    """The vault may hand over an object, to tell its own mark from one that was loaded. It has to stay that object."""
    _, game, _ = quiet
    game.js(f"says.mark = window.given = {mark}; 1")
    marked = game.js("Game.WriteSave(1)")
    assert f"{ID}:cheated;" in "|".join(decode(marked))
    assert game.js(f"Game.modSaveData['{ID}'] === given")
    game.js(f"Game.LoadSave({marked!r}); 1")
    assert game.js("marks") == ["cheated"]


@pytest.mark.parametrize("nothing", ["''", "new String('')", "undefined", "null", "7", "({})"])
def test_other_saves_hold_no_trace_of_the_mod(quiet, nothing):
    """Not even after a marked save was loaded, whose data the game would otherwise keep and write again."""
    _, game, _ = quiet
    game.js("says.mark = 'cheated'; Game.LoadSave(Game.WriteSave(1)); 1")
    assert game.js(f"Game.modSaveData['{ID}']") == "cheated"
    game.js(f"says.mark = {nothing}; 1")
    save = game.js("Game.WriteSave(1)")
    assert ID not in "|".join(decode(save))
    game.js(f"marks = []; Game.LoadSave({save!r}); 1")
    assert game.js("marks") == []


def test_a_vault_that_fails_neither_stops_the_game_nor_loses_the_mark(quiet):
    _, game, _ = quiet
    game.js("broken['vault mark'] = 1; 1")
    assert ID not in "|".join(decode(game.js("Game.WriteSave(1)")))
    frames = game.js("Game.toSave = true; Game.T")
    time.sleep(0.5)
    assert game.js("Game.T") > frames + 8 and game.js("Game.toSave") is False
    game.js("broken = {}; says.mark = 'cheated'; Game.WriteSave(1); broken['vault mark'] = 1; 1")
    assert f"{ID}:cheated;" in "|".join(decode(game.js("Game.WriteSave(1)")))
    game.js(f"delete Game.modSaveData['{ID}']; 1")


def test_stops_when_the_copy_is_lost(quiet):
    _, game, news = quiet
    wish(quiet, blatant=True)
    game.js("log.length = 0; loseCopy(); 1")
    until(lambda: "cheats stop" in game.js("log"))
    until(lambda: told(news)[-1:] == ["Blatant mode is off, because the copy of your game is gone."])
    time.sleep(0.3)
    assert not {"vault leave", "vault enter"} & set(game.js("log"))


def test_a_game_that_cannot_come_back_stays_a_copy(quiet):
    _, game, news = quiet
    wish(quiet, blatant=True)
    game.js("says.leave = false; 1")
    lines = wish(quiet)
    assert "cheats stop" in lines and "cheats apply" not in " ".join(lines)
    assert told(news) == ["Your own game couldn't be brought back yet. It is safe, and restarting the game brings it back."]
    assert suite_news(quiet, lambda m: not m["blatant"])["sandbox"]
    game.js("says.leave = true; 1")
    assert "vault leave" in wish(quiet), "tries again"


# Actions, the vault and insight


def test_actions_only_reach_a_part_that_is_on(quiet):
    link, game, news = quiet

    def act(name, value=None):
        game.js("log.length = 0; 1")
        answers(link, news, "state", lambda: link.order(do="act", id=name, value=value))
        return game.js("log")

    assert act("auto_go", 5) == ['pilot act ["auto_go",5]'] and told(news) == ["Go: done"]  # every press gets an answer
    assert act("auto_go", "x" * 300) == ['pilot act ["auto_go","' + "x" * 200 + '"]']
    assert act("auto_go", {"a": 1}) == ['pilot act ["auto_go",null]']
    assert act("auto_go", "no") and told(news) == ["That can't be done right now."]
    assert act("auto_garden") == act("nothing") == []
    assert act("blatant_rain") == [] and told(news) == ["Switch on blatant mode first."]
    wish(quiet, blatant=True)
    assert act("blatant_rain") == ['cheats act ["blatant_rain",null]']


def test_keeps_and_restores(quiet):
    link, game, news = quiet

    def vault(**order):
        game.js("log.length = 0; 1")
        answers(link, news, "state", lambda: link.order(do="vault", **order))
        return game.js("log")

    assert vault(what="keep") == ['vault keep "Stored by you"'] and told(news) == ["Stored a restore point."]
    assert vault(what="restore", id="p1") == ["pilot stop", "vault hold true", 'vault restore "p1"', "vault hold false", CALM]
    assert "Went back to a restore point" in told(news)[0]
    number = link.state_number
    vault(what="restore", id="p1")
    assert link.state_number == number + 1, "the bot is shown the other game at once"
    game.js("says.restore = false; 1")
    vault(what="restore", id="p1")
    assert told(news) == ["That restore point couldn't be loaded."]
    assert vault(what="wipe") == []
    news.clear()
    wish(quiet, blatant=True)
    assert suite_news(quiet, lambda m: m["blatant"])["vault"] == [{"id": "p1", "time": 1, "label": "First", "cookies": 5}]


def test_the_vaults_own_explanation_is_enough(quiet):
    _, game, news = quiet
    game.js("Object.defineProperty(says, 'enter', { get() {"
            "tellPlayer({ type: 'note', kind: 'vault', text: 'Finish ascending first.' }); return false; } }); 1")
    wish(quiet, blatant=True)
    assert set(told(news)) == {"Finish ascending first."}  # the reason is the last word, or the player would miss it


def test_passes_on_insight(quiet):
    link, game, news = quiet
    assert answers(link, news, "insight", lambda: link.order(do="insight")) == [
        {"type": "insight", "cards": [{"id": "luck", "value": "1"}]}]
    game.js("broken['insight read'] = 1; 1")
    assert answers(link, news, "insight", lambda: link.order(do="insight"))[0]["cards"] == []


def test_passes_on_notes(quiet):
    _, game, news = quiet
    game.js("tellPlayer({ type: 'note', kind: 'garden', text: 'Planted a row of wheat', more: 1 });"
            "tellPlayer({ type: 'bought', name: 'x' }); tellPlayer(null); tellPlayer({ type: 'note', text: 'y'.repeat(999) }); 1")
    until(lambda: len(heard(news, "note")) == 2)
    assert heard(news, "note") == [{"type": "note", "kind": "garden", "text": "Planted a row of wheat"},
                                   {"type": "note", "kind": "info", "text": "y" * 200}]
    assert not heard(news, "bought")


def test_news_about_the_suite_comes_once_a_second_at_most(quiet):
    link, _, news = quiet
    suite_news(quiet, lambda m: not m["blatant"])
    news.clear()
    start = time.time()
    for turn in range(14):
        link.order(do="suite", values={"blatant": turn % 2 == 0, "extras": {}})
        time.sleep(0.15)
    count, seconds = len(heard(news, "suite")), time.time() - start
    assert 1 <= count <= seconds + 1
    wish(quiet)
    time.sleep(1.3)
    news.clear()
    for _ in range(15):
        link.look()
        time.sleep(0.1)
    assert not heard(news, "suite"), "nothing new to say"


# Turns


@pytest.mark.parametrize("messages", [0, 100])
def test_parts_get_5_to_60_turns_a_second(quiet, messages):
    link, game, _ = quiet
    game.js("ticks = {}; 1")
    start = time.time()
    while time.time() < start + 1.5:
        if messages:
            link.look()
        time.sleep(1 / (messages or 10))
    turns = game.js("ticks.pilot") / (time.time() - start)
    assert 5 <= turns <= 63


def test_goes_on_when_the_computers_clock_is_set_back(quiet):
    """After a journey, or when another system on the same computer keeps other time."""
    link, game, news = quiet
    game.js("window.realNow = Date.now; Date.now = () => realNow() - 3600000; ticks = {}; 1")
    try:
        news.clear()
        time.sleep(1.5)
        assert game.js("ticks.pilot") > 10
        assert wish(quiet, extras={"auto_garden": True})
        until(lambda: any(m["blatant"] for m in heard(news, "suite")) or wish(quiet, blatant=True), 5)
        suite_news(quiet, lambda m: m["blatant"])
    finally:
        game.js("Date.now = realNow; 1")
    wish(quiet)
    news.clear()
    game.js("ticks = {}; 1")
    time.sleep(1)
    assert game.js("ticks.pilot") > 5


def test_parts_get_turns_from_messages_while_hidden(quiet):
    link, game, _ = quiet
    game.minimize()
    try:
        time.sleep(1)
        game.js("ticks = {}; 1")
        for _ in range(10):
            link.order(do="tick")
            time.sleep(1 / 15)
        assert game.js("ticks.pilot") >= 9
    finally:
        game.minimize(False)


def test_a_slow_part_does_not_starve_the_others(quiet):
    _, game, _ = quiet
    wish(quiet, blatant=True)
    game.js("ticks = { slow: 0, get cheats() { return 0; }, set cheats(n) {"
            "const end = performance.now() + 20; while (performance.now() < end); this.slow++; } }; 1")
    time.sleep(1.5)
    slow, pilot = game.js("[ticks.slow, ticks.pilot]")
    assert slow >= 5 and pilot >= slow * 0.6


def test_parts_wait_while_the_game_sleeps(quiet):
    link, game, news = quiet
    game.js("Game.Timeout(); 1")
    time.sleep(0.2)
    game.js("ticks = {}; 1")
    for _ in range(5):
        link.look()
        time.sleep(0.1)
    assert game.js("ticks") == {} and heard(news, "state")[-1]["asleep"] is True
    assert "vault enter" not in wish(quiet, blatant=True)
    assert told(news) == ['Blatant mode stays off: the game is asleep. Press "Click here" in it to wake it up.']
    game.js("Game.Resume(); 1")
    assert answers(link, news, "state", lambda: None)[-1]["asleep"] is False


# Losing the bot


def test_everything_stops_when_the_bot_is_gone_for_long(host):
    link, game, news = host
    game.js(AS_NEW)
    wish(host)
    wish(host, blatant=True)
    game.js("log.length = 0; ticks = {}; 1")
    number = link.number
    link.connection.close()
    until(lambda: link.number > number and link.connected, 6)
    assert game.js("log") == [] and game.js("ticks.cheats > 20"), "a short break changes nothing"
    assert wish(host, blatant=True) == []

    connection = link.connection
    link.stop()
    connection.close()
    time.sleep(4)
    assert game.js("log") == []
    until(lambda: "vault leave" in game.js("log"), 4)
    time.sleep(0.2)
    assert game.js("log") == ["cheats stop", "pilot stop", "vault leave", "vault hold false"]
    game.js("ticks = {}; 1")
    time.sleep(0.4)
    assert game.js("ticks") == {}

    news.clear()
    back = InsideGame(news.append, link.port, KEY)
    assert back.start()
    try:
        until(lambda: back.connected, 6)
        until(lambda: told(news) == ["Blatant mode is off. Your own game is back."])
        assert wish((back, game, news), blatant=True) == [CALM], "never comes back by itself"
    finally:
        back.stop()
