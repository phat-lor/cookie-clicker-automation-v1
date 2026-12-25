"""The autopilot part, playing the installed game's own code on a clock that the tests move forward."""

import json
import os
import re
import time

import pytest
from real_game import BROWSER, RealGame, heard, linked_game, until

from cookie_clicker_automation_v1 import install

SOURCE = (install.FILES / "autopilot.js").read_text(encoding="utf-8")

# Time only passes in run(), so an hour takes seconds. Pictures and sounds are left out to go faster.
HARNESS = """
const RealDate = Date;
window.Clock = { at: RealDate.now() };
window.Date = class extends RealDate {
    constructor(...parts) { if (parts.length) super(...parts); else super(Math.floor(Clock.at)); }
    static now() { return Math.floor(Clock.at); }
};
Game.Loop = () => {};
window.PlaySound = () => {};
window.bakes = Object.values(Game.Objects).map(b => b.baseCps);
window.run = (seconds, each) => {
    for (let i = 1; i <= Math.round(seconds * 30); i++) {
        Clock.at += 1000 / 30;
        Game.time = Date.now();
        Game.Logic();
        if (i % 6 === 0) part.tick(Date.now());
        if (each && i % 30 === 0) each();
    }
};
window.fresh = () => {
    part.stop();
    Game.ClosePrompt();
    Game.OnAscend = Game.AscendTimer = 0;
    Game.HardReset(2);
    Game.ObjectsById.forEach((b, i) => { b.baseCps = bakes[i]; });
    Clock.at += 3600000;  // whatever the part had planned is over
    for (const name of ['particles', 'numbers', 'fancy', 'milk', 'cursors', 'animate', 'wobbly', 'filters', 'askLumps']) Game.prefs[name] = 0;
    Game.prefs.autosave = 1;
    Game.popups = 0;
    Game.baseSeason = Game.season = '';
    Game.T = 1;
    Game.ReincarnateTimer = 0;
    notes.length = kept.length = 0;
    place.works = true;
    window.said = () => notes.map(n => n.text).join(' | ');
};
window.set = values => part.apply(Object.assign({}, part.presets.find(p => p.id === 'auto_none').values, values));
window.own = names => names.forEach(name => { if (!Game.Upgrades[name].bought) Game.Upgrades[name].earn(); });
window.has = name => !!Game.Has(name);
window.season = (name, seconds) => { Game.season = name; Game.seasonT = Game.fps * (seconds || 86400); };
window.quicker = () => { Game.researchT = Math.min(Game.researchT, 30); Game.pledgeT = Math.min(Game.pledgeT, 90); };
"""


def make(game):
    """Put the part and the clock into the game."""
    game.js(f"""{SOURCE}
        window.notes = []; window.kept = [];
        window.place = {{ works: true, keep: label => {{
            if (!place.works) return null;
            kept.push({{ label: label, save: Game.WriteSave(1), cookies: Game.cookies, buildings: Game.BuildingsOwned }});
            return 'point' + kept.length;
        }} }};
        window.part = makeAutopilot(note => notes.push(note), place);
        {HARNESS} 1""")
    # The game's own loop runs once more. And without a save the game tries to load one again half a second after
    # its start (main.js, line 16109), which would throw a quick test back to its last autosave.
    time.sleep(0.6)


@pytest.fixture(scope="module")
def browser():
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    game = RealGame(0, "x")
    make(game)
    yield game
    game.close()


@pytest.fixture
def game(browser):
    browser.js("fresh(); set({}); 1")
    yield browser
    assert not [n for n in browser.js("notes") if "went wrong" in n["text"]]


def bake(game, cookies, earned=None):
    """Put cookies in the bank as if they had been baked."""
    game.js(f"Game.cookies = {cookies}; Game.cookiesEarned = {earned or cookies}; 1")


def build(game, amount, *names):
    chosen = json.dumps(names) if names else "Object.keys(Game.Objects)"
    game.js(f"for (const n of {chosen}) {{ const b = Game.Objects[n]; b.amount = b.bought = b.highest = {amount}; b.refresh(); }}"
            "Game.BuildingsOwned = Object.values(Game.Objects).reduce((n, b) => n + b.amount, 0); Game.recalculateGains = 1; 1")


def said(game):
    return game.js("said()")


# What it offers


def test_the_catalogue_follows_the_contract(game):
    items = game.js("part.catalogue")
    ids = [i["id"] for i in items]
    assert len(ids) == len(set(ids)) and all(re.fullmatch(r"auto_[a-z0-9_]{1,40}", i) for i in ids)
    for item in items:
        assert len(item["label"]) <= 28, item["label"]
        assert item["help"].endswith(".") and item["help"].count(". ") == 0, item["help"]
        assert item["type"] in ("toggle", "range", "choice", "action")
        if item["type"] == "choice":
            assert item["default"] in [o["value"] for o in item["options"]]
        if item["type"] == "range":
            assert item["min"] <= item["default"] <= item["max"] and item["unit"]
        if item["type"] == "toggle":
            assert item["default"] is False
    assert {i["id"] for i in items if i.get("confirm")} == {"auto_win_grandma", "auto_win_covenant", "auto_win_lump", "auto_many_go"}


def test_presets_set_every_choice_to_something_on_offer(game):
    items = {i["id"]: i for i in game.js("part.catalogue") if i["type"] != "action"}
    presets = game.js("part.presets")
    assert [p["label"] for p in presets] == ["Helping hand", "Hands off until ascension", "Full autopilot", "I decide everything"]
    for preset in presets:
        assert preset["values"].keys() == items.keys()
        for key, value in preset["values"].items():
            item = items[key]
            if item["type"] == "choice":
                assert value in [o["value"] for o in item["options"]], key
            elif item["type"] == "toggle":
                assert isinstance(value, bool), key
    assert presets[1]["values"]["auto_ascend"] == "off"
    assert presets[2]["values"]["auto_ascend"] == "double"


def rich(game):
    """Everything there is to decide about, all at once."""
    build(game, 150)
    game.js("""own(['Legacy', 'How to bake your dragon', 'Season switcher', 'Pet the dragon', 'Sugar craving', 'A crumbly egg',
            'A festive hat', 'Permanent upgrade slot I', 'Heralds']);
        Game.Unlock(['Bingo center/Research facility', 'Specialized chocolate chips', 'One mind', 'Elder Pledge', 'Chocolate egg', 'Bat cookies']);
        Game.dragonLevel = 9; Game.lumpsTotal = Game.lumps = 50; Game.elderWrath = 1;
        for (let i = 0; i < 6; i++) Object.assign(Game.wrinklers[i], { phase: 2, close: 1, hp: 2, sucked: 1e9 }); 1""")
    bake(game, 1e30)


SNAPSHOT = """JSON.stringify([Object.values(Game.Objects).map(b => [b.amount, b.level]), Object.values(Game.Upgrades).filter(u => u.bought).map(u => u.name),
    Game.dragonLevel, Game.dragonAura, Game.santaLevel, Game.lumps, Game.season, Game.wrinklersPopped, Game.resets, Game.OnAscend, Game.AscendTimer])"""


def test_does_nothing_until_asked(game):
    rich(game)
    before = game.js(SNAPSHOT)
    game.js("run(120); 1")
    assert game.js(SNAPSHOT) == before and not said(game)


def test_stop_ends_it_and_apply_starts_it_again(game):
    rich(game)
    game.js("set({ auto_lumps: true, auto_dragon: true }); part.stop(); part.stop(); 1")
    assert game.js("(() => { const own = Object.getOwnPropertyNames(Game).filter(k => typeof Game[k] === 'function').map(k => Game[k]);"
                   " set({ auto_ascend: 'double', auto_auras: true }); part.tick(Date.now()); part.stop();"
                   " return own.every(f => Object.values(Game).includes(f)); })()")


# Spending


def test_a_fault_in_one_decision_is_told_once_and_stops_nothing_else(browser):
    """Not with the usual fixture, because that one expects no faults at all."""
    browser.js("fresh(); set({ auto_lumps: true, auto_research: 'calm' }); 1")
    build(browser, 20)
    bake(browser, 1e20)
    browser.js("Game.Unlock('Specialized chocolate chips'); Game.lumpsTotal = Game.lumps = 5; window.real = Game.canLumps;"
               "Game.canLumps = () => { throw new Error('gone'); }; for (let i = 0; i < 90; i++) { Clock.at += 1000; part.tick(Date.now()); } 1")
    notes = browser.js("notes.map(n => n.text)")
    assert sum("Spend sugar lumps" in n and "gone" in n for n in notes) == 1
    assert browser.js("has('Specialized chocolate chips')")
    browser.js("Game.canLumps = window.real; notes.length = 0; Clock.at += 11 * 60000; run(6); 1")
    assert browser.js("Game.Objects['Wizard tower'].level") == 1


def test_no_more_than_the_share_goes_out_in_ten_minutes(game):
    build(game, 60, "Farm", "Mine")
    game.js("season('easter'); Game.Unlock(Game.easterEggs); Game.recalculateGains = 1; set({ auto_seasons: true, auto_share: 10 }); 1")
    bake(game, 1e7)
    game.js("Game.Objects.Farm.amount = Game.Objects.Mine.amount = 0; Game.CalculateGains(); run(60); 1")
    spent = 1e7 - game.js("Game.cookies")
    bought = game.js("Game.GetHowManyEggs()")
    assert 0.5e6 < spent <= 1.01e6 and 5 < bought < 18
    game.js("run(570); 1")  # the first purchases are ten minutes ago by now
    assert game.js("Game.GetHowManyEggs()") > bought and not game.js("has('Chocolate egg')")


def test_leaves_what_the_player_set_aside(game):
    bake(game, 1e30)
    game.js("own(['Inspired checklist']); Game.Unlock(['Bat cookies', 'Skull cookies']); Game.Upgrades['Bat cookies'].vault();"
            "set({ auto_seasons: true }); run(10); 1")
    assert game.js("has('Skull cookies') && !has('Bat cookies')")


# Research and the elders


@pytest.mark.parametrize("choice, last, wrath", [("off", None, 0), ("calm", "Underworld ovens", 0), ("first", "Exotic nuts", 1),
                                                 ("second", "Arcane sugar", 2), ("third", "Elder Pact", 3)])
def test_research_stops_where_the_player_wants(game, choice, last, wrath):
    build(game, 20)
    bake(game, 1e25)
    game.js(f"Game.Win('Elder'); set({{ auto_research: '{choice}' }}); run(120, quicker); 1")
    tech = game.js("Object.values(Game.Upgrades).filter(u => u.pool === 'tech' && u.bought).map(u => u.name)")
    assert (tech[-1] if tech else None) == last and game.js("Game.elderWrath") == wrath
    assert game.js("has('Bingo center/Research facility')") is (choice != "off")


def test_research_waits_until_it_is_small_change(game):
    build(game, 20, "Grandma")
    game.js("Game.Unlock('Specialized chocolate chips'); set({ auto_research: 'calm' }); 1")
    bake(game, 3.9e15)
    game.js("run(20); 1")
    assert not game.js("has('Specialized chocolate chips')")
    bake(game, 4.1e15)
    game.js("run(20); 1")
    assert game.js("has('Specialized chocolate chips')") and "Specialized chocolate chips" in said(game)


ANGRY = "own(['One mind', 'Communal brainsweep', 'Elder Pact']); Game.elderWrath = 3;"


def test_lets_angry_elders_be(game):
    build(game, 20)
    bake(game, 1e30)
    game.js(ANGRY + "run(60); 1")
    assert game.js("Game.pledges") == 0 and game.js("Game.elderWrath") == 3


def test_keeps_the_pledge_up(game):
    build(game, 20)
    bake(game, 1e30)
    game.js(ANGRY + "set({ auto_elders: 'pledge' }); run(3); 1")
    assert game.js("Game.pledges") == 1 and game.js("Game.pledgeT") > 1790 * 30  # half an hour
    game.js("run(30, quicker); 1")
    assert 5 <= game.js("Game.pledges") <= 9 and not game.js("has('Elder Covenant')")
    assert said(game).count("calm for 30 minutes") == game.js("Game.pledges")


def test_signs_the_covenant_once_it_is_affordable(game):
    build(game, 20)
    bake(game, 1e13)
    game.js(ANGRY + "for (const b of Object.values(Game.Objects)) b.amount = b.name === 'Grandma' ? 1 : 0;"
            "Game.CalculateGains(); set({ auto_elders: 'covenant' }); run(60); 1")
    assert game.js("Game.pledges") == 1 and not game.js("has('Elder Covenant')")  # a pledge in the meantime
    bake(game, 3e14)
    game.js("run(10); 1")
    assert game.js("has('Elder Covenant')") and game.js("Game.elderWrath") == 0
    game.js("run(60, quicker); 1")
    assert game.js("Game.pledges") == 1 and "for good" in said(game)


# Wrinklers

FED = """Game.elderWrath = 1; own(['One mind']); for (let i = 0; i < 10; i++)
    Object.assign(Game.wrinklers[i], { phase: 2, close: 1, hp: 2, sucked: 1e9, type: i === 3 ? 1 : 0 }); Game.recalculateGains = 1;
    window.refill = () => { for (let i = 0; i < 10; i++) if (Game.wrinklers[i].phase === 0) Object.assign(Game.wrinklers[i], { phase: 2, close: 1, hp: 2 }); };"""


def feeding(game):
    return game.js("Game.wrinklers.filter(w => w.phase === 2).length")


@pytest.mark.parametrize("rule, after, popped", [("off", 9, 0), ("last", 9, 0), ("fattest", 3.5, 3), ("2", 1.9, 0), ("2", 2.1, 9), ("8", 7.9, 0)])
def test_wrinklers_feed_until_the_players_rule_says_so(game, rule, after, popped):
    build(game, 5)
    game.js(FED + f"set({{ auto_wrinklers: '{rule}' }}); 1")
    # One second of every minute is played. Only the clock matters here.
    game.js(f"for (let i = 0; i < {after} * 60; i++) {{ run(1); refill(); Clock.at += 59000; }} 1")
    assert game.js("Game.wrinklersPopped") == popped
    assert game.js("Game.wrinklers[3].phase === 2 && Game.wrinklers[3].type") == 1  # the shiny one goes on feeding


def test_the_fattest_is_the_one_that_came_first(game):
    build(game, 5)
    game.js(FED + "set({ auto_wrinklers: 'fattest' }); run(5); Clock.at += 30 * 60000;"
            "for (const w of Game.wrinklers) if (w.id < 10 && w.id !== 6) Object.assign(w, { phase: 1, close: 0.5 }); run(8); 1")
    game.js("window.was = Game.wrinklersPopped; Clock.at += 31 * 60000; run(4); 1")
    assert game.js("Game.wrinklersPopped - was") == 1 and game.js("Game.wrinklers[6].phase") == 0
    game.js("Clock.at += 7200000; run(4); 1")
    assert game.js("Game.wrinklersPopped - was") == 1  # the ring isn't full, so the rest feeds on


def test_shiny_ones_are_popped_only_if_the_player_wants(game):
    build(game, 5)
    game.js(FED + "set({ auto_wrinklers: '2', auto_pop_shiny: true }); run(3); Clock.at += 2 * 3600000; run(3); 1")
    assert game.js("Game.wrinklersPopped") == 10 and game.js("!!Game.HasAchiev('Last Chance to See')")


def test_collects_the_halloween_cookies(game):
    build(game, 5)
    game.js(FED + "season('halloween'); Game.Win('Spooky cookies'); set({ auto_wrinklers: '24' }); run(900, () => { if (Game.T % 300 < 30) refill(); }); 1")
    assert game.js("Game.halloweenDrops.every(n => Game.HasUnlocked(n))")
    game.js("refill(); window.was = Game.wrinklersPopped; run(60); 1")
    assert game.js("Game.wrinklersPopped") == game.js("was")  # nothing left to find, so they feed again
    assert said(game).count("Halloween") == 1


def test_leaves_wrinklers_alone_in_halloween_unless_asked(game):
    build(game, 5)
    game.js(FED + "season('halloween'); set({ auto_research: 'calm' }); run(60); 1")
    assert game.js("Game.wrinklersPopped") == 0 and game.js("Game.season") == "halloween"


def test_pops_what_it_can_before_easter_ends(game):
    build(game, 5)
    game.js(FED + "season('easter', 90); set({ auto_seasons: true }); run(20); 1")
    assert game.js("Game.wrinklersPopped") == 0
    game.js("run(30); 1")
    assert game.js("Game.wrinklersPopped") == 9 and "before Easter ends" in said(game)


# Seasons


def switcher(game):
    """A bakery that can switch seasons, with nothing left to find in any of them."""
    build(game, 5, "Farm")
    bake(game, 1e26)
    game.js("own(['Legacy', 'Heralds', 'Season switcher', 'A festive hat']); own(Game.seasonDrops); Game.santaLevel = 14; Game.CalculateGains(); 1")


def lose(game, *names):
    game.js(f"for (const n of {json.dumps(names)}) Game.Upgrades[n].lose(); 1")


def visited(game):
    return re.findall(r"Switched to ([^|]+?) to (?:look|stay)", said(game))


def test_settles_in_the_season_the_player_likes(game):
    switcher(game)
    game.js("set({ auto_seasons: true, auto_season_home: 'fools' }); run(10); 1")
    assert game.js("Game.season") == "fools" and game.js("Game.seasonUses") == 1 and visited(game) == ["Business day"]
    game.js("Game.seasonT = 30; run(10); 1")  # a day later
    assert game.js("Game.season") == "fools" and game.js("Game.seasonUses") == 2


def test_no_season_means_no_season(game):
    switcher(game)
    game.js("set({ auto_seasons: true, auto_season_home: 'none' }); run(10); 1")
    assert game.js("Game.season") == "" and game.js("Game.seasonUses") == 0


def test_never_buys_a_biscuit_by_accident(game):
    """Clicking the current season's biscuit cancels it, unless the game doesn't know it as bought."""
    switcher(game)
    game.js("Game.baseSeason = 'christmas'; season('easter'); set({ auto_seasons: true }); run(10); 1")
    assert game.js("Game.season") == "easter" and game.js("Game.seasonUses") == 0


def test_the_calendars_own_season_comes_back_for_free(game):
    switcher(game)
    game.js("Game.baseSeason = 'christmas'; season('easter'); Game.Upgrades['Bunny biscuit'].bought = 1; set({ auto_seasons: true });"
            "window.uses = Game.seasonUses; window.bank = Game.cookies; run(3); 1")
    assert game.js("Game.season") == "christmas" and game.js("Game.seasonUses - uses") == 0 and game.js("Game.cookies >= bank")


def test_works_through_the_seasons_in_order(game):
    switcher(game)
    game.js(FED + "Game.elderWrath = 1;")
    lose(game, "Bell biscuits", "Pure heart biscuits", "Ardent heart biscuits", "Bat cookies", "Duck egg")
    game.js("""for (const a of ['Spooky cookies', 'Let it snow', 'Hide & seek champion']) Game.Win(a); set({ auto_seasons: true });
        run(1200, () => { refill();
            if (Game.season === 'christmas') new Game.shimmer('reindeer').pop();
            if (Game.season === 'easter') new Game.shimmer('golden', { noWrath: true }).pop(); Game.killBuffs(); }); 1""")
    assert visited(game) == ["Christmas", "Valentine's day", "Halloween", "Easter", "Christmas"]
    assert game.js("Game.seasonDrops.every(has)") and game.js("Game.season") == "christmas"


def test_moves_on_after_a_day_without_luck_and_comes_back(game):
    switcher(game)
    lose(game, "Bell biscuits", "Duck egg")
    game.js("Game.shimmerTypes.reindeer.spawnConditions = () => false; Game.shimmerTypes.golden.spawnConditions = () => false; set({ auto_seasons: true });"
            "for (let day = 0; day < 4; day++) { run(20); Game.seasonT = 30; Clock.at += 86400000; run(20); } 1")
    order = visited(game)
    assert order[:4] == ["Christmas", "Easter", "Christmas", "Easter"]


def test_waits_for_the_price_and_the_heavenly_upgrade(game):
    switcher(game)
    bake(game, 3e9, 1e26)  # the first biscuit costs a billion and a minute of baking
    game.js("set({ auto_seasons: true }); run(20); 1")
    assert game.js("Game.season") == ""
    lose(game, "Season switcher")
    bake(game, 1e26)
    game.js("run(20); 1")
    assert game.js("Game.season") == "" and "Season switcher" in game.js("part.unavailable().auto_seasons")


def test_skips_halloween_without_wrinklers_and_hearts_out_of_reach(game):
    switcher(game)
    bake(game, 1e12)
    lose(game, "Bat cookies", "Golden heart biscuits", "Eternal heart biscuits", "Prism heart biscuits")
    game.js("Game.elderWrath = 0; set({ auto_seasons: true, auto_season_home: 'none' }); run(20); 1")
    assert visited(game) == []


def test_raises_santa_while_it_is_small_change(game):
    build(game, 1, "Farm")
    bake(game, 1e7)
    game.js("season('christmas'); set({ auto_seasons: true }); run(120); 1")
    assert game.js("has('A festive hat')")
    level = game.js("Game.santaLevel")  # level 7 to 8 costs 16.8 million
    assert level == 7 and game.js("Game.GetHowManySantaDrops()") >= 1
    assert game.js("Game.specialTab") == "" and not game.js("l('specialPopup').classList.contains('onScreen')")
    bake(game, 1e20)
    game.js("run(700); 1")
    assert game.js("Game.santaLevel") == 14 and game.js("Game.santaDrops.every(has) && has(\"Santa's dominion\")")


# The dragon


def dragon(game, level, amount=150, cookies=1e40):
    build(game, amount)
    bake(game, cookies)
    game.js(f"own(['Legacy', 'How to bake your dragon', 'A crumbly egg']); Game.dragonLevel = {level}; Game.CalculateGains(); 1")


def test_hatches_the_dragon_and_trains_it(game):
    build(game, 210)
    bake(game, 1e45)
    game.js("own(['Legacy', 'How to bake your dragon']); set({ auto_dragon: true }); window.had = Game.BuildingsOwned; run(400); 1")
    assert game.js("Game.dragonLevel === Game.dragonLevels.length - 1") and game.js("!!Game.HasAchiev('Here be dragon')")
    assert game.js("Game.BuildingsOwned") == game.js("had")  # everything it ate was bought back
    assert "Raised the dragon 5 steps: it knows Breath of Milk now" in said(game) or "steps, and bought back what it ate" in said(game)
    assert len(game.js("notes")) < 6 and game.js("Game.specialTab") == ""


def test_the_dragon_does_not_eat_what_would_hurt(game):
    dragon(game, 12)  # a hundred shipments of 150 are worth 4.5e19 cookies
    worth = game.js("(b => b.getReverseSumPrice(100) / b.getSellMultiplier())(Game.ObjectsById[7])")
    game.js("Game.ObjectsById.forEach(b => { b.baseCps = b.baseCps; }); set({ auto_dragon: true }); 1")
    game.js("for (const b of Game.ObjectsById) if (b.id > 7) b.amount = 0; Game.CalculateGains(); 1")
    bake(game, worth * 3.5)
    game.js("part.tick(Date.now()); 1")
    assert game.js("Game.dragonLevel") == 12
    bake(game, worth * 4.1)
    game.js("Clock.at += 6000; part.tick(Date.now()); 1")
    assert game.js("Game.dragonLevel") == 13 and game.js("Game.ObjectsById[7].amount") == 150


def test_the_dragon_needs_the_buildings_first(game):
    dragon(game, 6, amount=99)
    game.js("set({ auto_dragon: true }); run(30); 1")
    assert game.js("Game.dragonLevel") == 6 and game.js("Game.Objects.Grandma.amount") == 99


@pytest.mark.parametrize("panel", ["", "santa", "dragon"])
def test_leaves_the_panels_as_they_were(game, panel):
    dragon(game, 6)
    game.js(f"own(['A festive hat']); Game.specialTab = '{panel}'; Game.ToggleSpecialMenu({1 if panel else 0}); set({{ auto_dragon: true }}); run(1); 1")
    assert game.js("Game.dragonLevel") == 7 and game.js("Game.specialTab") == panel
    assert game.js("l('specialPopup').classList.contains('onScreen')") is bool(panel)


def test_pets_the_dragon_in_every_quarter_until_it_has_all_gifts(game):
    dragon(game, 9)
    game.js("own(['Residual luck', 'Pet the dragon']); window.pets = 0; window.real = Game.ClickSpecialPic;"
            "Game.ClickSpecialPic = () => { pets++; real(); }; set({ auto_pet: true }); run(60); 1")
    first = game.js("pets")
    assert first <= 60
    game.js("run(60); 1")
    assert game.js("pets") == first or game.js("pets") <= 60  # no more in this quarter of an hour
    game.js("for (let i = 0; i < 40; i++) { Clock.at += 15 * 60000; run(20); } Game.ClickSpecialPic = real; 1")
    assert game.js("['Dragon scale', 'Dragon claw', 'Dragon fang', 'Dragon teddy bear'].every(n => Game.HasUnlocked(n))")
    assert said(game).count("got its") == 4


def test_does_not_pet_a_young_dragon(game):
    dragon(game, 7)
    game.js("own(['Residual luck', 'Pet the dragon']); window.pets = 0; window.real = Game.ClickSpecialPic;"
            "Game.ClickSpecialPic = () => { pets++; }; set({ auto_pet: true }); run(30); Game.ClickSpecialPic = real; 1")
    assert game.js("pets") == 0


def aura(game, slot=""):
    return game.js(f"Game.dragonAuras[Game.dragonAura{slot}].name")


def test_picks_the_aura_that_bakes_most(game):
    dragon(game, 19)
    game.js("set({ auto_auras: true }); run(70); 1")
    assert aura(game) == "Radiant Appetite" and "100% more cookies" in said(game)
    game.js("window.had = Game.Objects.You.amount; for (let i = 0; i < 90; i++) { Clock.at += 60000; run(1); } 1")
    assert said(game).count("Switched the dragon") == 1 and game.js("Game.Objects.You.amount") == game.js("had")
    assert not game.js("Game.promptOn")


def test_a_grandma_bakery_gets_elder_battalion(game):
    dragon(game, 8)
    build(game, 0)
    build(game, 200, "Cursor", "Grandma")
    game.js("set({ auto_auras: true }); run(70); 1")
    assert aura(game) == "Elder Battalion"


def test_a_fast_clicker_gets_dragonflight_as_the_second_aura(game):
    dragon(game, 27)
    game.js("""own(['Plastic mouse', 'Iron mouse', 'Titanium mouse', 'Adamantium mouse', 'Unobtainium mouse']); Game.dragonAura = 15; set({ auto_auras: false });
        run(1500, () => { Game.cookieClicks += 10; if (Game.T % 3600 < 30) Game.goldenClicksLocal++; }); set({ auto_auras: true }); run(70); 1""")
    assert aura(game) == "Radiant Appetite" and aura(game, "2") == "Dragonflight"


def test_trying_auras_out_wins_nothing_and_changes_nothing(game):
    """The game awards baking speeds while it works them out, so sums with another aura must not count."""
    dragon(game, 19)
    game.js("""Game.cookies = 0; Game.gainBuff('frenzy', 60, 7); Game.CalculateGains();
        window.next = Game.CpsAchievements.find(a => !a.won); window.limit = next.threshold; next.threshold = Game.cookiesPsRaw * 1.5;  // Radiant Appetite gets there
        window.look = () => JSON.stringify([Game.dragonAura, Game.dragonAura2, Game.AchievementsOwned, Game.cookiesPs, Game.cookiesPsRawHighest, Object.keys(Game.buffs)]);
        window.was = look(); window.sums = 0; window.real = Game.CalculateGains; Game.CalculateGains = () => { sums++; real(); };
        set({ auto_auras: true }); part.tick(Date.now()); Game.CalculateGains = real; next.threshold = limit; 1""")
    assert game.js("sums") > 15 and game.js("look()") == game.js("was") and not game.js("next.won")


# Sugar lumps


def sweet(game, lumps, *extra):
    build(game, 10)
    bake(game, 1e12)
    game.js(f"own({json.dumps(extra)}); Game.lumpsTotal = Game.lumps = {lumps}; Game.lumpT = Date.now(); 1")


def test_spends_lumps_in_the_usual_order(game):
    sweet(game, 4 + 44 + 78 + 10)
    game.js("set({ auto_lumps: true }); window.order = []; run(400, () => { const n = Object.values(Game.Objects).filter(b => b.level).map(b => b.name[0] + b.level).join(); if (order[order.length - 1] !== n) order.push(n); }); 1")
    levels = game.js("Object.fromEntries(Object.values(Game.Objects).map(b => [b.name, b.level]))")
    assert levels["Wizard tower"] == levels["Temple"] == levels["Bank"] == 1 and levels["Farm"] == 9 and levels["Cursor"] == 12
    assert levels["Grandma"] == 4 and game.js("Game.lumps") == 0  # what is left goes into the next building to 10
    assert game.js("order.slice(0, 5)") == ["W1", "T1,W1", "F1,T1,W1", "F1,B1,T1,W1", "F2,B1,T1,W1"]


@pytest.mark.parametrize("extra, keep, left", [([], 0, 0), ([], 30, 30), (["Sugar baking"], 0, 100), (["Sugar baking"], 150, 150)])
def test_never_goes_below_the_reserve(game, extra, keep, left):
    sweet(game, 160, *extra)
    game.js(f"set({{ auto_lumps: true, auto_lump_keep: {keep} }}); run(600); 1")
    lumps, step = game.js("[Game.lumps, Object.values(Game.Objects).reduce((n, b) => Math.max(n, b.level), 0)]")
    assert left <= lumps <= left + 13 and step > 0


def test_answers_the_games_question_about_lumps_but_no_other(game):
    sweet(game, 1)
    game.js("Game.prefs.askLumps = 1; set({ auto_lumps: true }); run(6); 1")
    assert game.js("Game.Objects['Wizard tower'].level") == 1 and not game.js("Game.promptOn")
    game.js("Game.lumps = 1; Game.Ascend(); run(12); 1")  # the player is asked whether to ascend
    assert game.js("Game.promptOn") and game.js("Game.lumps") == 1 and game.js("Game.AscendTimer") == 0


def test_never_picks_a_lump_early_or_spends_in_a_born_again_run(game):
    sweet(game, 0)
    game.js("Game.lumpT = Date.now() - Game.lumpMatureAge - 60000; window.planted = Game.lumpT; set({ auto_lumps: true, auto_ascend: 'double' }); run(60); 1")
    assert game.js("Game.lumpT === planted")
    game.js("Game.lumps = 20; Game.ascensionMode = 1; run(20); 1")
    assert game.js("Game.lumps") == 20


# Ascending


def ripe(game, prestige=0, times=8.5):
    """A bakery whose prestige would grow to twice as much. It owns only what so many cookies could have bought."""
    build(game, 0)
    build(game, 120, *game.js("Game.ObjectsById.slice(0, 10).map(b => b.name)"))
    base = prestige**3 * 1e12
    bake(game, base * (times - 1) if prestige else 5e19)
    game.js(f"Game.prestige = {prestige}; Game.cookiesReset = {base} * (1 + 1e-12); Game.resets = {1 if prestige else 0}; Game.Win('Elder');"
            "Game.Unlock('Kitten helpers'); own(['Kitten helpers', 'Kitten workers', 'Kitten engineers', 'Lucky day', 'Reinforced index finger']);"
            "for (const a of Object.values(Game.Achievements)) if (a.pool === 'normal' && Game.AchievementsOwned < 90) { a.won = 1; Game.AchievementsOwned++; }"
            "for (const b of Object.values(Game.Objects)) b.baseCps = 1; Game.CalculateGains(); 1")


ALL = "auto_ascend: 'double', auto_heavenly: true, auto_slots: true, auto_egg: true"


VEILED = "!!(has('Shimmering veil') && (has('Shimmering veil [off]') || !has('Shimmering veil [on]')))"  # the way main.js asks


@pytest.mark.parametrize("down", [True, False])
@pytest.mark.parametrize("way", ["once", "over and over"])
def test_the_veil_stays_the_way_the_player_had_it(game, down, way):
    """The game puts it up in every new run. Then the bot would wait for ever, because a click breaks it."""
    if way == "once":
        ripe(game, 5000, 8.05)
    else:
        eternal(game)
    game.js("own(['Shimmering veil']); Game.Upgrades['Shimmering veil'].bought = 1; run(1); 1")
    assert game.js(VEILED)
    if down:
        game.js("Game.Upgrades['Shimmering veil [on]'].buy(); run(1); 1")
        assert not game.js(VEILED)
    before = game.js("Game.resets")
    game.js("Game.heavenlyChips = 0; set({ auto_ascend: 'double', auto_heavenly: true }); run(260); 1" if way == "once"
            else "set({ auto_many: 1000 }); part.act('auto_many_go'); run(40, () => Game.Earn(1e33)); 1")  # no clicks: they would break it
    assert game.js("Game.resets") > before
    game.js("set({}); run(3); 1")
    assert game.js("!Game.OnAscend && Game.AscendTimer == 0")
    assert game.js(VEILED) is not down


def test_a_whole_ascension(game):
    ripe(game)
    game.js(f"Game.Unlock('Chocolate egg'); window.bank = Game.cookies; set({{ {ALL} }}); 1")
    game.js("run(2); 1")
    assert "Ascending in 2 minutes: a good first time. Press Stop to stay" in said(game) and game.js("Game.resets") == 0
    game.js("run(100); 1")
    assert game.js("Game.AscendTimer") == 0 and not game.js("kept.length")
    game.js("window.steps = []; run(60, () => { const s = Game.OnAscend ? 'heaven' : Game.AscendTimer ? 'rising' : 'earth'; if (steps[steps.length - 1] !== s) steps.push(s); }); 1")
    assert game.js("steps") == ["earth", "rising", "heaven", "earth"]

    point = game.js("({ label: kept[0].label, buildings: kept[0].buildings, ok: kept[0].cookies >= bank, n: kept.length })")
    assert point == {"label": "Before ascending", "buildings": 1200, "ok": True, "n": 1}  # stored before anything was sold
    assert "opened the Chocolate egg" in said(game)
    assert game.js("Game.prestige") >= 368 and game.js("Game.resets") == 1 and game.js("!!Game.HasAchiev('Rebirth')")
    for name in ("Legacy", "Heavenly cookies", "Heralds", "Permanent upgrade slot I", "Heavenly luck", "Tin of british tea biscuits",
                 "Box of macarons", "Box of brand biscuits", "How to bake your dragon"):
        assert game.js(f"has({json.dumps(name)})"), name
    assert game.js("Game.heavenlyChips") < 25
    assert game.js("Game.UpgradesById[Game.permanentUpgrades[0]].name") == "Kitten engineers" and game.js("has('Kitten engineers')")
    assert game.js("Game.cookiesEarned") < 1e6 and game.js("Game.BuildingsOwned") == 0
    assert not game.js("Game.promptOn") and "Started a new run with" in said(game)


def test_the_restore_point_brings_the_old_run_back(game):
    """With the real vault, because nothing else can undo an ascension."""
    source = (install.FILES / "vault.js").read_text(encoding="utf-8")
    game.js(f"{source} window.vault = makeVault(n => notes.push(n)); window.usual = part; window.part = makeAutopilot(n => notes.push(n), vault); 1")
    try:
        ripe(game)
        game.js("Game.fullDate -= 1e9; 1")  # on Steam the vault waits a minute with a game that has only just begun
        game.js("Game.Unlock('Chocolate egg'); window.look = () => [Game.ObjectsById.map(b => b.amount).join(), Object.values(Game.Upgrades).filter(u => u.bought).length, Game.resets, Game.prestige].join('/');"
                f"window.was = look(); set({{ {ALL} }}); run(170); 1")
        assert game.js("Game.resets") == 1 and game.js("look() !== was")
        point = game.js("vault.list().find(p => p.label === 'Before ascending').id")
        assert game.js(f"part.stop(); vault.restore('{point}')") is True
        assert game.js("look()") == game.js("was") and game.js("Game.cookiesEarned") >= 5e19 and game.js("Game.OnAscend") == 0
        game.js(f"set({{ {ALL} }}); run(20); 1")
        assert said(game).count("Ascending in 2 minutes") == 2  # it starts over with the announcement, nothing left from before
    finally:
        game.js("part.stop(); window.part = usual; 1")


def test_the_new_run_is_saved_and_loads_again(game):
    ripe(game)
    game.js(f"set({{ {ALL} }}); run(170); 1")
    assert game.js("Game.resets") == 1 and game.js("Game.T") > 30
    saved = game.js("(() => { const s = localStorageGet(Game.SaveTo); fresh(); return Game.LoadSave(s) && [Game.resets, Game.prestige, Game.heavenlyChips, has('Legacy'), Game.permanentUpgrades[0] > 0]; })()")
    assert saved[0] == 1 and saved[1] >= 368 and saved[3] and saved[4]


def test_nothing_else_acts_on_the_way(game):
    """Everything there is to do is on offer while it goes up, shops and comes back."""
    rich(game)
    game.js("Game.prestige = 1; Game.heavenlyChips = 0; own(['Bingo center/Research facility']); set(part.presets[2].values);"
            "for (let i = 0; i < 40 && !Game.AscendTimer; i++) run(5); 1")
    assert game.js("Game.AscendTimer") > 0
    look = """JSON.stringify([Object.values(Game.Objects).map(b => [b.amount, b.level]), Object.values(Game.Upgrades).filter(u => u.bought && u.pool !== 'prestige').map(u => u.name),
        Game.dragonLevel, Game.dragonAura, Game.santaLevel, Game.lumps, Game.season, Game.wrinklersPopped, Game.cookies, Game.cookiesEarned])"""
    game.js(f"window.look = () => {look}; window.before = look(); window.changes = 0; window.up = 0;"
            "for (let i = 0; i < 900 && (Game.AscendTimer || Game.OnAscend); i++) { if (look() !== before) changes++; up++; run(0.2); } 1")
    assert game.js("changes") == 0 and game.js("up") > 30 and game.js("Game.OnAscend") == 0


@pytest.mark.parametrize("rule, least, prestige, times, goes", [
    ("off", 100, 0, 1, False), ("double", 365, 0, 1, True), ("double", 1000, 0, 1, False), ("double", 100, 1000, 7.9, False),
    ("double", 100, 1000, 8.1, True), ("gain", 365, 1000, 2, False), ("gain", 365, 1000, 2.6, True), ("pace", 100, 1000, 8, False)])
def test_ascends_by_the_players_rule(game, rule, least, prestige, times, goes):
    ripe(game, prestige, times)
    game.js(f"set({{ auto_ascend: '{rule}', auto_ascend_gain: {least} }}); run(3); 1")
    assert ("Ascending in 2 minutes" in said(game)) is goes


def test_an_ascension_can_be_called_off(game):
    ripe(game)
    game.js(f"set({{ {ALL} }}); run(60); set({{}}); run(200); 1")
    assert game.js("Game.resets") == 0 and game.js("Game.AscendTimer") == 0 and "Stayed here" in said(game)
    assert not game.js("kept.length")


def test_pausing_calls_it_off_too(game):
    ripe(game)
    game.js(f"set({{ {ALL} }}); run(100); part.stop(); set({{ {ALL} }}); run(60); 1")
    assert game.js("Game.AscendTimer") == 0 and said(game).count("Ascending in 2 minutes") == 2


def test_no_restore_point_no_ascension(game):
    ripe(game)
    game.js(f"place.works = false; set({{ {ALL} }}); run(300); 1")
    assert game.js("Game.resets") == 0 and game.js("Game.OnAscend") == 0 and said(game).count("Did not ascend") == 1
    game.js("place.works = true; run(700); 1")
    assert game.js("Game.resets") == 1


def test_waits_for_a_frenzy_and_an_open_question(game):
    ripe(game)
    game.js(f"set({{ {ALL} }}); run(110); Game.gainBuff('frenzy', 100, 7); run(60); 1")
    assert game.js("Game.AscendTimer") == 0 and game.js("Game.OnAscend") == 0
    game.js("Game.killBuffs(); Game.HardReset(); run(60); 1")  # the player is asked something
    assert game.js("Game.AscendTimer") == 0 and game.js("Game.promptOn")
    game.js("Game.ClosePrompt(); run(70); 1")
    assert game.js("Game.resets") == 1


def test_a_forgotten_question_does_not_hold_it_up_for_ever(game):
    ripe(game)
    game.js(f"set({{ {ALL} }}); Game.HardReset(); run(600); 1")
    assert game.js("Game.promptOn") and game.js("Game.resets") == 0
    game.js("run(200); 1")
    assert not game.js("Game.promptOn") and game.js("Game.resets") == 1


def test_does_not_ascend_right_before_the_games_own_save(game):
    ripe(game)
    game.js(f"set({{ {ALL} }}); run(118); Game.T = 1800 * 5 - 200; 1")
    game.js("window.at = -1; run(30, () => { if (at < 0 && (Game.AscendTimer || Game.OnAscend)) at = Game.T % 1800; }); 1")
    assert 0 <= game.js("at") < 400


def test_wrinklers_pay_before_it_goes(game):
    ripe(game)
    game.js(FED + f"for (const w of Game.wrinklers) w.sucked = 1e20; set({{ {ALL} }}); window.most = 0; run(140, () => {{ most = Math.max(most, Game.cookiesEarned); }}); 1")
    assert game.js("most") > 1.1e21 and game.js("Game.prestige") > 1000


def test_waits_up_there_if_it_may_not_shop(game):
    ripe(game)
    game.js("set({ auto_ascend: 'double' }); run(400); 1")
    assert game.js("Game.OnAscend") == 1 and game.js("Game.heavenlyChips") >= 368 and game.js("Game.PrestigeUpgrades.every(u => !u.bought)")
    assert said(game).count("heavenly chips to spend") == 1


def test_shops_but_does_not_come_down_when_the_player_went_up(game):
    ripe(game)
    game.js("set({ auto_heavenly: true, auto_slots: true, auto_ascend: 'double', auto_ascend_gain: 1000000 }); Game.Ascend(1); run(60); 1")
    assert game.js("Game.OnAscend") == 1 and game.js("has('Legacy')") and "heavenly upgrades: Legacy, Heavenly cookies, Heralds and" in said(game)
    assert game.js("Game.permanentUpgrades[0]") > 0
    game.js("Game.Reincarnate(1); run(5); 1")
    assert game.js("Game.OnAscend") == 0 and game.js("Game.resets") == 1


def test_does_not_mix_up_its_own_ascension_with_the_players_next_one(game):
    ripe(game)
    game.js("set({ auto_ascend: 'double' }); run(200); 1")
    assert game.js("Game.OnAscend") == 1  # it waits for the player, who pauses it, goes on alone and ascends again
    game.js("part.stop(); Game.Reincarnate(1); Game.cookiesEarned = 1e21; Clock.at += 5000; Game.Ascend(1);"
            "for (let i = 0; i < 160; i++) Game.Logic(); set({ auto_ascend: 'double', auto_heavenly: true }); run(60); 1")
    assert game.js("Game.OnAscend") == 1 and game.js("has('Legacy')")


def test_leaves_the_veil_and_mere_decoration(game):
    ripe(game, 2000000000)
    game.js("Game.heavenlyChips = 2e9; set({ auto_heavenly: true }); Game.Ascend(1); run(90); 1")
    bought = game.js("Game.PrestigeUpgrades.filter(u => u.bought).map(u => u.name)")
    assert "Shimmering veil" not in bought and "Distilled essence of redoubled luck" in bought
    assert "Sugar baking" in bought and "Permanent upgrade slot IV" in bought and "Classic dairy selection" in bought
    assert not game.js("Game.PrestigeUpgrades.some(u => !u.bought && u.canBePurchased && u.getPrice() <= Game.heavenlyChips && u.name !== 'Shimmering veil' && u.getPrice() > Game.heavenlyChips / 100 && !/dairy|wallpaper|sound|Sound|Wrapping/.test(u.name))")


def test_not_in_a_born_again_run(game):
    ripe(game)
    game.js(f"Game.ascensionMode = 1; set({{ {ALL} }}); run(200); 1")
    assert game.js("Game.OnAscend") == 0 and not said(game)


def test_sugar_frenzy_in_the_last_hour(game):
    ripe(game, 1000, 7.2)  # 0.8e21 cookies to go
    game.js("own(['Sugar craving']); Game.lumpsTotal = Game.lumps = 5; Game.Unlock('Sugar frenzy'); window.rate = 1e16; Game.cookiesPs = 0;"
            f"set({{ {ALL}, auto_sugar_frenzy: true }}); run(600, () => {{ Game.Earn(rate); }}); 1")
    assert not game.js("has('Sugar frenzy')")  # a day to go
    game.js("rate = 1e17; run(1900, () => { Game.Earn(rate); }); 1")
    assert game.js("has('Sugar frenzy')") and game.js("Game.lumps") == 4 and "last hour" in said(game)


def test_sugar_frenzy_respects_the_reserve(game):
    ripe(game, 1000, 7.7)
    game.js("own(['Sugar craving', 'Sugar baking']); Game.lumpsTotal = Game.lumps = 100; Game.Unlock('Sugar frenzy');"
            f"set({{ {ALL}, auto_sugar_frenzy: true }}); run(300, () => {{ Game.Earn(1e17); }}); 1")
    assert not game.js("has('Sugar frenzy')") and game.js("Game.lumps") == 100


def test_rebuilds_quickly_but_only_after_an_ascension(game):
    ripe(game, 100000, 1.0001)
    build(game, 0)
    bake(game, 1000)
    game.js("own(['Legacy', 'Heavenly chip secret', 'Heavenly cookie stand', 'Heavenly bakery', 'Heavenly confectionery', 'Heavenly key']); Game.Unlock('Chocolate egg');"
            "Game.ObjectsById.forEach((b, i) => { b.baseCps = bakes[i]; }); Game.resets = 0; Game.CalculateGains(); set({ auto_rebuild: true }); run(10); 1")
    assert game.js("Game.BuildingsOwned") == 0
    game.js("Game.resets = 1; run(60); 1")
    assert game.js("Game.BuildingsOwned") > 100 and not game.js("has('Chocolate egg')")
    game.js("Game.Unlock(['Bingo center/Research facility', 'A crumbly egg']); Game.Earn(1e20); run(10); 1")
    assert not game.js("has('Bingo center/Research facility') || has('A crumbly egg')")  # those have items of their own


# Achievements


def won(game, name):
    return game.js(f"!!Game.HasAchiev({json.dumps(name)})")


def test_rounds_up_only_for_next_to_nothing(game):
    build(game, 0)
    build(game, 47, "Farm")
    build(game, 40, "Factory")
    price = game.js("Game.Objects.Farm.getSumPrice(3)")
    bake(game, price * 19)  # a quarter of the bank would do, but a twentieth has to
    game.js("window.free = Game.Objects.Farm.baseCps; set({ auto_round_up: true }); part.tick(Date.now()); 1")
    assert game.js("Game.Objects.Farm.amount") == 47
    bake(game, price * 21)
    game.js("Clock.at += 6000; part.tick(Date.now()); 1")
    assert game.js("Game.Objects.Farm.amount") == 50 and game.js("Game.Objects.Factory.amount") == 40
    game.js("Clock.at += 50000; part.tick(Date.now()); 1")
    assert "Rounded up for an achievement: 50 farms" in said(game)


def test_buys_in_sell_mode_too(game):
    build(game, 0)
    build(game, 47, "Farm")
    bake(game, 1e12)
    game.js("Game.buyMode = -1; set({ auto_round_up: true }); run(1); 1")
    assert game.js("Game.Objects.Farm.amount") == 50 and game.js("Game.buyMode") == -1
    game.js("Game.buyMode = 1; 1")


@pytest.mark.parametrize("item, achievement", [("auto_win_tiny", "Tiny cookie"), ("auto_win_slot", "Here you go"),
                                               ("auto_win_name", "What's in a name"), ("auto_win_orteil", "God complex")])
def test_wins_the_free_ones(game, item, achievement):
    game.js("Game.bakeryNameSet('Testy'); 1")
    assert not won(game, achievement) and item not in game.js("part.unavailable()")
    assert game.js(f"part.act('{item}')") is True
    assert won(game, achievement) and f'Won "{achievement}"' in said(game)
    assert game.js("Game.bakeryName") == "Testy" and not game.js("Game.promptOn")
    assert game.js(f"part.act('{item}')") is False and game.js("part.unavailable()")[item] == "You already have this one"


def test_clicks_the_news_fifty_times(game):
    assert game.js("part.act('auto_win_news')") is True
    assert 'Working on "Tabloid addiction"' in said(game)  # it isn't done yet
    assert game.js("part.unavailable().auto_win_tiny") == "Still working on Tabloid addiction"
    game.js("run(8); 1")
    assert not won(game, "Tabloid addiction")
    game.js("run(6); 1")
    assert won(game, "Tabloid addiction") and 50 <= game.js("Game.TickerClicks") <= 52


def test_a_job_goes_on_when_the_computers_clock_is_set_back(game):
    game.js("part.act('auto_win_news'); run(3); window.clicks = Game.TickerClicks; Clock.at -= 3600000; run(5); 1")
    assert game.js("Game.TickerClicks - clicks") > 15
    game.js("part.drop(); Clock.at += 3600000; run(1); 1")


def test_a_pause_ends_a_job(game):
    game.js("part.act('auto_win_news'); run(3); part.drop(); window.clicks = Game.TickerClicks; run(10); 1")
    assert game.js("Game.TickerClicks == clicks") and not won(game, "Tabloid addiction") and "Stopped working on" in said(game)
    assert "auto_win_tiny" not in game.js("part.unavailable()")  # and the next one can begin


def test_needs_a_wide_window_for_the_news(game):
    game.js("window.width = Game.windowW; Game.windowW = 800; 1")
    assert "wider" in game.js("part.unavailable().auto_win_news") and game.js("part.act('auto_win_news')") is False
    game.js("Game.windowW = width; 1")


def test_pokes_a_wrinkler_without_popping_it(game):
    build(game, 5)
    assert game.js("part.unavailable().auto_win_poke") == "There is no wrinkler to poke"
    game.js(FED + "window.clicks = Game.cookieClicks; set({ auto_wrinklers: '2' }); Clock.at += 3 * 3600000; 1")
    assert game.js("part.act('auto_win_poke')") is True
    game.js("run(75); 1")
    assert won(game, "Wrinkler poker") and game.js("Game.wrinklersPopped") == 0 and game.js("Game.cookieClicks == clicks")


def test_sells_a_grandma_and_buys_her_back(game):
    build(game, 1, "Grandma")
    assert "two grandmas" in game.js("part.unavailable().auto_win_grandma")
    build(game, 30, "Grandma")
    assert "pay" in game.js("part.unavailable().auto_win_grandma")
    bake(game, 1e6)
    price = game.js("Game.Objects.Grandma.getPrice()")
    assert game.js("part.act('auto_win_grandma')") is True
    assert won(game, "Just wrong") and game.js("Game.Objects.Grandma.amount") == 30
    assert 0 < 1e6 - game.js("Game.cookies") <= price * 0.75


def test_signs_and_tears_a_covenant(game):
    build(game, 20)
    game.js(ANGRY + "1")
    bake(game, 1e14)
    assert "first pledge" in game.js("part.unavailable().auto_win_covenant")
    game.js("Game.Unlock('Elder Pledge'); Game.Upgrades['Elder Pledge'].buy(); 1")
    assert game.js("part.act('auto_win_covenant')") is True
    assert won(game, "Elder calm") and not game.js("has('Elder Covenant')")
    assert 6.6e13 < 1e14 - game.js("Game.cookies") < 6.8e13


@pytest.mark.parametrize("luck, wins", [(0.9, True), (0.1, False)])
def test_picks_a_lump_early_only_when_asked(game, luck, wins):
    sweet(game, 3)
    assert "mature" in game.js("part.unavailable().auto_win_lump")
    game.js(f"Game.lumpT = Date.now() - Game.lumpMatureAge - 60000; Game.lumpCurrentType = 0; window.dice = Math.random; Math.random = () => {luck}; 1")
    assert game.js("part.act('auto_win_lump')") is True
    game.js("Math.random = dice; 1")
    assert won(game, "Hand-picked") is wins and game.js("Game.lumps") == (4 if wins else 3)
    assert wins or "got nothing" in said(game)


def test_no_achievement_while_a_question_is_open_or_while_ascending(game):
    game.js("Game.cookies = Game.cookiesEarned = 1e6; Game.Ascend(); 1")
    assert "question" in game.js("part.unavailable().auto_win_name") and game.js("part.act('auto_win_name')") is False
    game.js("Game.ClosePrompt(); Game.Ascend(1); 1")
    assert game.js("part.unavailable().auto_win_tiny") == "Not while ascending" and game.js("part.act('auto_win_tiny')") is False


# Many ascensions


def eternal(game, prestige=1e10, resets=3):
    """Late in the game, when a new level takes seconds."""
    game.js(f"""Game.prestige = {prestige}; Game.cookiesReset = {prestige ** 3 * 1e12} * (1 + 1e-15); Game.resets = {resets};
        for (const u of Game.PrestigeUpgrades) if (u.pool === 'prestige' && !/veil|membrane|touch|murmur|edge/.test(u.name) && u.basePrice <= 1e9) u.bought = u.unlocked = 1;
        for (const a of Object.values(Game.Achievements)) if (a.pool === 'normal' && !/Resurrection|Reincarnation/.test(a.name) && Game.AchievementsOwned < 500) {{ a.won = 1; Game.AchievementsOwned++; }}
        window.click = () => {{ for (let i = 0; i < 10; i++) {{ Game.lastClick = 0; Game.ClickCookie(0); }} }};
        Game.Reset(); Game.prestige = {prestige}; Game.resets = {resets}; 1""")


def test_ascends_over_and_over_until_the_goal(game):
    eternal(game)
    assert game.js("part.unavailable().auto_many_go") == "Pick a number of ascensions first"
    build(game, 1, "Wizard tower")
    game.js("set({ auto_many: 10, auto_lumps: true, auto_seasons: true }); Game.lumpsTotal = Game.lumps = 130; run(5, click); 1")
    assert game.js("Game.resets") == 3 and game.js("Game.lumps") < 130  # picking a number starts nothing yet
    game.js("window.had = Game.lumps; 1")
    assert game.js("part.act('auto_many_go')") is True
    assert game.js("kept.map(k => k.label)") == ["Before ascending over and over"]
    game.js("window.counts = []; run(40, () => { click(); const c = part.unavailable().auto_many_go; if (c && counts[counts.length - 1] !== c) counts.push(c); }); 1")
    assert game.js("Game.resets") > 3 and re.match(r"\d of 10 ascensions, about \d+ minutes? to go", game.js("counts[counts.length - 1]"))
    assert "auto_many" not in game.js("part.unavailable()") and game.js("Game.lumps") == game.js("had")  # it can be switched off, and nothing else goes on
    game.js("run(300, click); 1")
    assert game.js("Game.resets") == 10 and won(game, "Resurrection") and "Done: you have ascended 10 times" in said(game)
    assert game.js("Game.OnAscend") == 0 and 1e10 + 7 <= game.js("Game.prestige") < 1e10 + 100
    assert game.js("kept.length") == 1 and "You have ascended 10 times already" in game.js("part.unavailable().auto_many_go")
    build(game, 5)
    game.js("run(6); 1")
    assert game.js("Game.lumps") < game.js("had")  # and the rest goes on as before


@pytest.mark.parametrize("where", ["earth", "heaven"])
def test_stops_half_way_in_a_normal_run(game, where):
    eternal(game)
    game.js("set({ auto_many: 1000 }); part.act('auto_many_go'); 1")
    wanted = "Game.AscendTimer" if where == "heaven" else "!Game.AscendTimer && !Game.OnAscend && Game.resets > 3 && Game.T > 60"
    game.js(f"for (let i = 0; i < 1000 && !({wanted}); i++) {{ run(0.2); if (i % 5 === 0) click(); }} 1")
    if where == "heaven":
        game.js("Game.Logic(); Game.Logic(); 1")
        assert game.js("Game.OnAscend") == 1
    game.js("set({}); run(10); window.at = Game.resets; run(60, click); 1")
    assert game.js("Game.OnAscend") == 0 and game.js("Game.resets") == game.js("at") and "Stopped ascending over and over" in said(game)


def test_a_pause_holds_it_and_a_long_break_ends_it(game):
    """A pause reaches this part as everything being switched off, and a stop as well."""
    eternal(game)
    game.js("set({ auto_many: 1000 }); part.act('auto_many_go'); run(60, click); set({}); run(1); window.at = Game.resets; run(120, click); 1")
    assert game.js("Game.resets") == game.js("at")
    game.js("set({ auto_many: 1000 }); run(120, click); 1")
    assert game.js("Game.resets") > game.js("at") and "Going on: " in said(game)
    game.js("set({}); run(1); window.at = Game.resets; Clock.at += 11 * 60000; run(1); set({ auto_many: 1000 }); run(60, click); 1")
    assert game.js("Game.resets") == game.js("at")
    game.js("part.act('auto_many_go'); run(60, click); part.stop(); Clock.at += 11 * 60000; window.at = Game.resets; run(60, click); 1")
    assert game.js("Game.resets") - game.js("at") <= 1 and "long break" in said(game)


def test_a_long_break_in_the_middle_of_an_ascension_ends_it_too(game):
    eternal(game)
    game.js("set({ auto_many: 1000 }); part.act('auto_many_go'); let n = 0; while (!(Game.OnAscend || Game.AscendTimer > 0) && n++ < 3000) { run(0.2); click(); }"
            "window.up = !!(Game.OnAscend || Game.AscendTimer > 0); part.stop(); Clock.at += 11 * 60000; window.at = Game.resets; run(60, click); 1")
    assert game.js("up") and game.js("Game.resets") - game.js("at") <= 1 and "long break" in said(game)


def test_another_save_ends_it(game):
    game.js("window.other = Game.WriteSave(1); 1")
    eternal(game)
    game.js("set({ auto_many: 1000 }); part.act('auto_many_go'); run(5, click); part.stop(); Game.OnAscend = Game.AscendTimer = 0; Game.LoadSave(other);"
            "set({ auto_many: 1000 }); run(60, click); 1")
    assert game.js("Game.resets") == 0 and "because the game changed" in said(game)


def test_no_restore_point_no_many_ascensions(game):
    eternal(game)
    game.js("place.works = false; set({ auto_many: 1000 }); part.act('auto_many_go'); run(30, click); 1")
    assert game.js("Game.resets") == 3 and "Did not start" in said(game)


def test_short_runs_are_saved_once_a_minute(game):
    eternal(game)
    game.js("set({ auto_many: 1000 }); part.act('auto_many_go'); window.saves = 0; window.write = Game.WriteSave;"
            "Game.WriteSave = type => { if (!type) saves++; return write(type); }; run(150, click); Game.WriteSave = write; 1")
    assert 2 <= game.js("saves") <= 4 and game.js("Game.resets") > 5


def test_a_pause_calls_an_ascension_off(game):
    ripe(game)
    game.js(f"set({{ {ALL} }}); run(100); set({{}}); run(300); 1")
    assert game.js("Game.resets") == 0 and game.js("Game.AscendTimer") == 0 and not game.js("kept.length")


# The web version


NEWER = """
    // What is known to differ in 2.058: nothing is earned or spent on the heavenly screen, a buff without time left is gone,
    // upgrades can cost lumps by themselves, and popped wrinklers may drop one more upgrade.
    window.older = {}; for (const n of ['Earn', 'Spend', 'Dissolve', 'hasBuff']) older[n] = Game[n];
    for (const n of ['Earn', 'Spend', 'Dissolve']) Game[n] = amount => { if (!Game.OnAscend) older[n](amount); };
    Game.hasBuff = name => Game.buffs[name] && Game.buffs[name].time > 0 ? Game.buffs[name] : 0;
    if (!Game.Upgrades['Wrinkler ambergris']) { const u = new Game.Upgrade('Wrinkler ambergris', '', 1000, [19, 8]); u.pool = u.ddesc = ''; }
    const frenzy = Game.Upgrades['Sugar frenzy']; older.click = frenzy.clickFunction; frenzy.clickFunction = undefined;
    frenzy.buy = function () { if (Game.lumps < this.priceLumps || this.bought) return 0; Game.lumps -= this.priceLumps; this.bought = 1; Game.gainBuff('sugar frenzy', 3600, 3); return 1; };
"""
OLDER = "for (const n of ['Earn', 'Spend', 'Dissolve', 'hasBuff']) Game[n] = older[n]; delete frenzy.buy; frenzy.clickFunction = older.click;"


def test_works_with_what_is_known_of_the_web_version(game):
    ripe(game, 1000, 7.5)
    game.js(f"(() => {{ {NEWER} window.put = () => {{ {OLDER} }}; }})(); own(['Sugar craving']); Game.lumpsTotal = Game.lumps = 5; Game.Unlock('Sugar frenzy');"
            "Game.Unlock('Wrinkler ambergris'); set(Object.assign({}, part.presets[2].values, { auto_lumps: false })); run(200, () => Game.Earn(2e17)); 1")
    try:
        assert game.js("has('Wrinkler ambergris')") and game.js("Game.lumps") == 4 and "Sugar frenzy" in said(game)
        game.js("Game.buffs['Sugar frenzy'].time = 900; run(400, () => Game.Earn(3e18)); 1")
        assert game.js("Game.resets") == 2 and game.js("Game.OnAscend") == 0 and game.js("Game.prestige") > 2000
    finally:
        game.js("put(); 1")


# A long run

# A stand-in for the fair tier: it clicks, catches what is not wrath, picks ripe lumps and buys what pays off soonest.
FAIR = """
window.leave = ['Chocolate egg', 'Bingo center/Research facility', 'A crumbly egg', 'Sacrificial rolling pins'];
window.fair = clicks => {
    if (Game.OnAscend || Game.AscendTimer > 0) return;
    for (let i = 0; i < clicks; i++) { Game.lastClick = 0; Game.ClickCookie(0); }
    for (const s of Game.shimmers.slice()) if (!s.wrath) s.pop();
    const age = Date.now() - Game.lumpT;
    if (Game.lumpsTotal >= 0 && age >= Game.lumpRipeAge && age < Game.lumpOverripeAge) Game.clickLump();
    const income = 1 + Game.unbuffedCps + clicks * Game.computedMouseCps;
    for (let n = 0; n < 3; n++) {
        const worth = b => b.price / income + b.price / (b.storedCps * Game.globalCpsMult), best = Game.ObjectsById.slice().sort((a, b) => worth(a) - worth(b))[0];
        const most = Math.max(best.price, income * 600), plain = u => !u.bought && (u.pool === '' || u.pool === 'cookie') && !leave.includes(u.name);
        const pick = Game.UpgradesInStore.find(u => plain(u) && u.getPrice() <= most) || best;
        if (pick.getPrice() > Game.cookies) break;
        pick.buy(1);
    }
};
window.play = (seconds, clicks) => {  // for at most 14 seconds of real time; returns the hours played
    const end = performance.now() + 14000, from = Clock.at;
    while (Clock.at - from < seconds * 1000 && performance.now() < end) run(30, () => {
        fair(clicks);
        if (!Number.isFinite(Game.cookies) || Game.cookies < 0 || !Number.isFinite(Game.cookiesPs)) throw new Error('The bank broke');
        const at = [Game.resets, Game.season].join(' '), last = journal[journal.length - 1];
        if (!last || last[0] !== at) journal.push([at, (Clock.at - began) / 3600000]);
    });
    return (Clock.at - began) / 3600000;
};
window.began = Clock.at; window.journal = [];
"""

STATE = """JSON.stringify([Game.resets, Game.prestige, Game.heavenlyChips, Game.cookiesEarned, Game.cookiesReset, Game.ObjectsById.map(b => [b.amount, b.level]), Game.permanentUpgrades,
    Game.AchievementsOwned, Object.values(Game.Upgrades).filter(u => u.bought).map(u => u.id), Game.season, Game.santaLevel, Game.dragonLevel, Game.dragonAura, Game.lumps, Game.elderWrath])"""


def experienced(game, prestige, chips, achievements):
    """A new run of a player who has ascended before and spent the chips on the cheapest heavenly upgrades."""
    game.js(f"""Game.prestige = {prestige}; Game.cookiesReset = {prestige ** 3 * 1e12} * (1 + 1e-12); Game.resets = 2; window.chips = {chips};
        for (const u of Game.PrestigeUpgrades.slice().sort((a, b) => a.basePrice - b.basePrice)) if (u.pool === 'prestige' && !u.showIf && u.basePrice <= chips) {{ chips -= u.basePrice; u.bought = u.unlocked = 1; }}
        for (const a of Object.values(Game.Achievements)) if (a.pool === 'normal' && Game.AchievementsOwned < {achievements}) {{ a.won = 1; Game.AchievementsOwned++; }}
        Game.goldenClicks = 300; Game.lumpsTotal = Game.lumps = 6; Game.lumpT = Date.now(); Game.Reset(); Game.prestige = {prestige}; Game.resets = 2; {FAIR} 1""")


def check_the_save(game):
    """The save the game wrote by itself loads, and nothing is lost by saving and loading."""
    same, cheated = game.js(f"(() => {{ part.stop(); const save = Game.WriteSave(1), was = {STATE}; return [Game.LoadSave(save) && was === {STATE}, Game.HasAchiev('Cheated cookies taste awful')]; }})()")
    assert same and not cheated
    # While time is fast-forwarded the minigames can't finish loading, and the game doesn't save until they have.
    game.js("localStorage.removeItem(Game.SaveTo); 1")
    until(lambda: game.js("Game.toSave = true; Game.Logic(); !!localStorageGet(Game.SaveTo)"))
    assert game.js("Game.LoadSave(localStorageGet(Game.SaveTo)) && Game.resets") >= 2


def test_the_full_autopilot_ascends_again_and_again(game):
    experienced(game, 1e6, 6e5, 240)
    game.js("set(Object.assign({}, part.presets[2].values)); 1")
    hours, times = 0, 2
    while hours < 4 and times < 5:
        hours, times = game.js("[play(1200, 10), Game.resets]")
    assert times >= 5, f"only {times - 2} ascensions in {hours} hours"
    assert game.js("Game.prestige") >= 8e6 and game.js("kept.length") == times - 2
    assert not re.search("wrong|Did not|Gave up", said(game))
    check_the_save(game)


@pytest.mark.skipif(not os.environ.get("SLOW_TESTS"), reason="takes some minutes; set SLOW_TESTS=1 to run it")
def test_the_full_autopilot_through_all_seasons_and_an_ascension(game):
    """Without clicking a run lasts for days, long enough for every season, and then it ascends as well."""
    experienced(game, 2600, 5000, 130)  # enough for the season switcher
    game.js("set(Object.assign({}, part.presets[2].values, { auto_ascend_gain: 1000000 })); 1")
    hours, seasons, allowed = 0, set(), False
    while hours < 120 and game.js("Game.resets") < 4:
        hours = game.js("play(36000, 0)")
        seasons |= {entry[0].split(" ", 1)[1] for entry in game.js("journal")}
        if not allowed and seasons >= {"christmas", "valentines", "halloween", "easter"} and game.js("Game.season") == "christmas":
            allowed = game.js("set(Object.assign({}, part.presets[2].values)); true")
    assert allowed and game.js("Game.resets") >= 4, (hours, seasons)
    assert "opened the Chocolate egg" in said(game) and not re.search("wrong|Did not|Gave up", said(game))
    check_the_save(game)


# Inside the real mod


def test_works_inside_the_real_mod():
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    with linked_game(SOURCE) as (link, game, news):
        until(lambda: heard(news, "catalogue"))
        offered = heard(news, "catalogue")[0]
        assert {i["tier"] for i in offered["items"]} == {"autopilot"} and len(offered["presets"]) == 4
        extras = dict(offered["presets"][2]["values"], auto_share=100)
        link.order(do="suite", values={"extras": extras})
        until(lambda: heard(news, "suite"))
        assert "Season switcher" in heard(news, "suite")[-1]["unavailable"]["auto_seasons"]
        assert heard(news, "suite")[-1]["unavailable"]["auto_win_tiny"] == "Close the open question first"
        game.js("Game.ClosePrompt(); 1")  # the first start asks for a language
        link.order(do="act", id="auto_win_tiny")
        until(lambda: any("Tiny cookie" in n["text"] for n in heard(news, "note")))
        game.js("Game.cookies = Game.cookiesEarned = 1e12; Game.lumpsTotal = Game.lumps = 1; Game.Objects['Wizard tower'].getFree(1); 1")
        until(lambda: any("wizard towers to level 1" in n["text"] for n in heard(news, "note")))
        game.js("Game.windowW = 2000; 1")
        link.order(do="act", id="auto_win_news")
        until(lambda: game.js("Game.TickerClicks") > 2)
        link.order(do="suite", values={"extras": {}, "paused": True})  # that is what a pause looks like
        time.sleep(0.3)
        clicks = game.js("Game.TickerClicks")
        game.js("Game.Unlock('Bat cookies'); 1")  # it would be bought within a second
        time.sleep(1.5)
        assert not game.js("Game.Has('Bat cookies')") and game.js("Game.TickerClicks") == clicks


# What the late game asks for


def test_waits_a_little_for_a_seven(game):
    ripe(game, 5000, 8.05)
    game.js("Game.heavenlyChips = 0; set({ auto_ascend: 'double', auto_heavenly: true }); 1")
    assert game.js("Math.floor(Game.HowMuchPrestige(Game.cookiesReset + Game.cookiesEarned))") == 10020
    game.js("run(300, () => Game.Earn(3e19)); 1")  # about six levels a minute, so 10,032 when it wants to go
    assert game.js("Game.resets") == 2 and game.js("Game.prestige") == 10037 and game.js("has('Lucky digit')")


def test_does_not_wait_for_a_seven_that_is_far_off(game):
    ripe(game, 5000, 8.05)
    game.js("Game.heavenlyChips = 0; set({ auto_ascend: 'double', auto_heavenly: true }); run(200, () => Game.Earn(1e18)); 1")
    assert game.js("Game.resets") == 2 and game.js("Game.prestige") <= 10021 and not game.js("has('Lucky digit')")


@pytest.mark.parametrize("level", [1e15, 1e17, 1e30])
def test_huge_levels_do_not_freeze_the_game(game, level):
    """From 9 quadrillion on, one level more is the same number again, so counting up to one with a seven never ended."""
    ripe(game, level, 8.05)
    game.js("Game.heavenlyChips = 0; set({ auto_ascend: 'double', auto_heavenly: true }); run(300, () => Game.Earn(Game.cookiesEarned / 5000)); 1")
    assert game.js("Game.resets") >= 2


def test_ascends_when_the_run_has_slowed_down(game):
    ripe(game, 1000, 2)
    game.js("Game.startDate = Date.now() - 20 * 3600000; for (const b of Object.values(Game.Objects)) b.amount = 0; Game.CalculateGains();"
            "window.minutes = (n, rate) => { for (let i = 0; i < n * 6; i++) { run(0.4); Clock.at += 9600; Game.Earn(rate * 10); } };"
            "set({ auto_ascend: 'pace', auto_ascend_gain: 100 }); minutes(40, 3e17); 1")
    assert "slowing down" not in said(game)
    game.js("minutes(8, 1e15); 1")
    assert "slowing down" not in said(game)  # a few minutes without luck don't count yet
    game.js("minutes(14, 1e15); 1")
    assert "the run is slowing down" in said(game)


def test_the_egg_is_kept_from_the_games_buy_all(game):
    build(game, 5)
    bake(game, 1e30)
    game.js("own(['Inspired checklist']); Game.Unlock(['Chocolate egg', 'Duck egg']); set({ auto_egg: true }); run(6); Game.storeBuyAll(); 1")
    assert game.js("has('Duck egg')") and not game.js("has('Chocolate egg')") and "vault" in said(game)
    ripe(game)
    game.js(f"Game.Unlock('Chocolate egg'); set({{ {ALL} }}); run(170); 1")
    assert "opened the Chocolate egg" in said(game) and game.js("Game.resets") == 1


def test_hunts_with_mind_over_matter_and_goes_back_after(game):
    """In 2.053 a drop bonus works far better than its text says, so it is worth an aura while a season still hides something."""
    dragon(game, 27, amount=250, cookies=1e45)
    game.js("own(['Heralds', 'Season switcher', 'A festive hat']); own(Game.seasonDrops); Game.santaLevel = 14; Game.Upgrades['Bell biscuits'].lose();"
            "Game.dragonAura = 15; Game.dragonAura2 = 1; season('christmas', 9e6); set({ auto_auras: true, auto_seasons: true }); run(70); 1")
    assert {aura(game), aura(game, "2")} == {"Radiant Appetite", "Mind Over Matter"}
    game.js("own(['Bell biscuits']); Clock.at += 31 * 60000; run(70); 1")
    assert "Mind Over Matter" not in {aura(game), aura(game, "2")} and aura(game) == "Radiant Appetite"


def test_says_that_there_is_no_way_back_from_the_first_stage(game):
    help = next(i["help"] for i in game.js("part.catalogue") if i["id"] == "auto_research")
    assert "only the last research lets you calm them" in help
    build(game, 20)
    bake(game, 1e25)
    game.js("own(['Bingo center/Research facility']); Game.Unlock('One mind'); set({ auto_research: 'first' }); run(6); 1")
    assert "comes with the last research" in said(game)


def test_a_burst_takes_one_line_and_a_single_thing_too(game):
    build(game, 1, "Farm")
    bake(game, 1e20)
    game.js("season('christmas'); set({ auto_seasons: true }); run(100); 1")
    lines = game.js("notes.map(n => n.text)")
    assert "Raised Santa to Final Claus for 11.4 quadrillion cookies" in " | ".join(lines).replace("11.424", "11.4")
    assert any(re.match(r"Bought 1\d seasonal finds: .+, .+, .+ and \d+ more", line) for line in lines) and len(lines) <= 3
    game.js("notes.length = 0; Game.Unlock('Bat cookies'); run(50); 1")
    assert said(game) == "Bought Bat cookies, a seasonal find"


def test_what_is_still_to_be_told_is_told_when_it_stops(game):
    build(game, 1, "Farm")
    bake(game, 1e20)
    game.js("Game.Unlock('Bat cookies'); set({ auto_seasons: true }); run(1.2); 1")
    assert not said(game)
    game.js("part.stop(); 1")
    assert said(game) == "Bought Bat cookies, a seasonal find"
