"""The whole mod as it gets installed: every part of the suite joined together, in the real game."""

import re
import shutil
import subprocess
import time

import pytest
from real_game import (
    BROWSER,
    answers,
    heard,
    heartbeat,
    linked_game,
    until,
)

from cookie_clicker_automation_v1 import install

# Every function that belongs to the game or the page, by name, to see whether a part has left one changed.
LOOK_AROUND = """window.lookAround = () => {
    const seen = {}, all = (owner, where) => { for (const name of Object.getOwnPropertyNames(owner)) {
        let value; try { value = owner[name]; } catch (e) { continue; }
        if (typeof value === 'function') seen[where + ' ' + name] = value.toString();
    } };
    all(Game, 'Game'); all(Game.Upgrade.prototype, 'Upgrade'); all(Game.shimmer.prototype, 'shimmer');
    for (const me of Object.values(Game.Objects)) { all(me, me.name); if (me.minigame) all(me.minigame, me.name + ' minigame'); }
    for (const name in Game.shimmerTypes) all(Game.shimmerTypes[name], name);
    for (const me of Object.values(Game.Upgrades)) all(me, me.name);
    all(Storage.prototype, 'Storage'); all(Math, 'Math'); all(Date, 'Date');
    for (const name of ['setTimeout', 'setInterval', 'requestAnimationFrame', 'localStorageSet', 'localStorageGet', 'PlaySound', 'choose'])
        seen[name] = String(window[name]);
    return seen;
}; 1"""


NODE = shutil.which("node")
# Node brings a parser along that can be told how old the browser is.
OLD_PARSER = """
const acorn = require('internal/deps/acorn/acorn/dist/acorn');
const script = require('fs').readFileSync(0, 'utf8');
try { acorn.parse(script, { ecmaVersion: 2021, sourceType: 'script' }); } catch (problem) {
    const before = script.split('\\n').slice(0, problem.loc.line), at = before.map(line => /^\\/\\/ ---- .*\\.js/.test(line)).lastIndexOf(true);
    console.log(problem.message, 'in', before[at], 'line', problem.loc.line - at - 1, before[before.length - 1].trim());
}
"""


@pytest.mark.skipif(not NODE, reason="needs Node for its parser")
def test_the_steam_game_can_read_it():
    """It runs on Chromium 87. A single line with newer syntax would stop the whole mod there, though not in other tests."""
    command = [NODE, "--expose-internals", "-e", OLD_PARSER]

    def problems(script):
        return subprocess.run(command, input=script, capture_output=True, text=True, check=True).stdout.strip()

    assert "test.js line 1" in problems("// ---- test.js\nclass A { static { this.b = 1; } }"), "the check itself works"
    assert problems(install.joined_source(1, "x")) == ""


@pytest.fixture(scope="module")
def suite():
    """A bakery with some of everything, so that the parts have something to do."""
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    with linked_game() as (link, game, news):
        game.js("""Game.season = ''; Game.ClosePrompt(); Game.Earn(1e15); Game.lumps = Game.lumpsTotal = 20;
            for (const me of Object.values(Game.Objects)) me.getFree(30);
            for (const name of ['Farm', 'Bank', 'Temple', 'Wizard tower']) Game.Objects[name].level = 2;
            Game.LoadMinigames(); 1""")
        until(lambda: game.js("['Farm', 'Bank', 'Temple', 'Wizard tower'].every(name => Game.Objects[name].minigameLoaded)"))
        game.js(LOOK_AROUND)
        offer = heard(news, "catalogue")[0]
        link.offer, link.presets = offer["items"], offer["presets"]
        yield link, game, news


def wish(suite, **values):
    link, _, news = suite
    answers(link, news, "state", lambda: link.order(do="suite", values={"extras": {}, **values}))


def test_every_item_can_be_shown_and_used(suite):
    offer = suite[0].offer
    names = [item["id"] for item in offer]
    assert len(set(names)) == len(names)
    for item in offer:
        prefix = {"autopilot": "auto", "blatant": "blatant"}[item["tier"]]
        assert re.fullmatch(prefix + "_[a-z0-9_]{1,40}", item["id"]), item
        assert item["group"] and item["help"] and 0 < len(item["label"]) <= 30, item
        if item["type"] == "toggle":
            assert item["default"] is False, item
        elif item["type"] == "range":
            assert item["min"] <= item["default"] <= item["max"] and item["step"] > 0, item
        elif item["type"] == "choice":
            assert item["default"] in [option["value"] for option in item["options"]], item
            assert all(option["label"] for option in item["options"]), item
        else:
            assert item["type"] == "action", item


def test_presets_only_use_what_is_on_offer(suite):
    offer = {item["id"]: item for item in suite[0].offer}
    for preset in suite[0].presets:
        assert preset["label"] and preset["help"], preset
        for name, value in preset["values"].items():
            item = offer[name]
            assert item["tier"] == preset["tier"], (preset["id"], name)
            if item["type"] == "range":
                assert item["min"] <= value <= item["max"], (preset["id"], name)
            elif item["type"] == "choice":
                assert value in [option["value"] for option in item["options"]], (preset["id"], name)
            else:
                assert isinstance(value, bool), (preset["id"], name)


def test_everything_at_once_breaks_nothing_and_leaves_no_trace(suite):
    link, game, news = suite
    wish(suite)
    wish(suite, blatant=True)
    wish(suite)
    time.sleep(3.5)  # loading a save changes some functions by itself, and the vault guards one for three seconds
    before = game.js("lookAround()")
    owned = game.js("[Game.BuildingsOwned, Game.prestige, Game.lumps, Game.resets, Game.UpgradesOwned]")

    everything = {item["id"]: True for item in link.offer if item["type"] == "toggle"}
    with heartbeat(link, 20):
        wish(suite, blatant=True, extras=everything)
        notes = heard(news, "note")
        news.clear()
        for _ in range(12):
            link.look()
            link.order(do="insight")
            link.pop(["golden cookie", "reindeer"])
            time.sleep(0.25)
        assert heard(news, "suite")[-1]["blatant"] and heard(news, "suite")[-1]["sandbox"]
        assert heard(news, "insight")[-1]["cards"]
        notes += heard(news, "note")
        wish(suite)
        notes += heard(news, "note")
    assert not [note["text"] for note in notes if "ran into a problem" in note["text"]]

    assert game.js("[Game.BuildingsOwned, Game.prestige, Game.lumps, Game.resets, Game.UpgradesOwned]") == owned
    time.sleep(3.5)
    after = game.js("lookAround()")
    assert [name for name in before.keys() | after.keys() if before.get(name) != after.get(name)] == []
    frames = game.js("Game.T")
    time.sleep(1)
    assert 25 <= game.js("Game.T") - frames <= 35
