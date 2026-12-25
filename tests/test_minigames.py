"""The minigames part, playing the installed game's own minigames on a clock that the tests move forward."""

import json
import re
import statistics
import time

import pytest
from real_game import BROWSER, RealGame, linked_game, until

from cookie_clicker_automation_v1 import install

SOURCE = (install.FILES / "minigames.js").read_text(encoding="utf-8")
HOMES = ["Farm", "Bank", "Temple", "Wizard tower"]

# Time only passes when a test says so, which makes weeks of garden or market take seconds.
HARNESS = """
const RealDate = Date;
window.Clock = { at: RealDate.now() };
window.Date = class extends RealDate {
    constructor(...parts) { if (parts.length) super(...parts); else super(Math.floor(Clock.at)); }
    static now() { return Math.floor(Clock.at); }
};
Game.Loop = () => {};
window.PlaySound = () => {};
window.game = name => Game.Objects[name].minigame;
window.said = () => notes.map(n => n.text).join(' | ');
window.fresh = () => {
    part.stop();
    Game.ClosePrompt();
    Game.OnAscend = Game.AscendTimer = Game.ReincarnateTimer = 0;
    Game.killBuffs();
    localStorage.clear();
    Game.HardReset(2);
    Clock.at += 3600000;
    for (const name of ['particles', 'numbers', 'fancy', 'milk', 'cursors', 'animate', 'askLumps', 'autosave']) Game.prefs[name] = 0;
    Game.popups = 0;
    Game.baseSeason = Game.season = '';
    Game.T = 1;
    Game.ReincarnateTimer = 0;
    notes.length = 0;
};
// A bakery with this much of everything, its minigames open, and this many hours of baking in the bank.
window.bakery = (amount, level, hours) => {
    for (const b of Game.ObjectsById) { b.amount = b.bought = b.highest = amount; b.refresh(); }
    Game.BuildingsOwned = amount * Game.ObjectsById.length;
    for (const name of ['Farm', 'Bank', 'Temple', 'Wizard tower']) Game.Objects[name].level = level;
    Game.LoadMinigames();
    Game.CalculateGains();
    Game.cookies = Game.cookiesEarned = Game.cookiesPs * 3600 * hours;
    if (!Game.isMinigameReady(Game.Objects.Bank)) return;
    game('Farm').onLevel(level);
    game('Wizard tower').computeMagicM();
    Game.T = 10;
    game('Bank').logic();  // this is when the market takes up the goods of buildings that the player has
};
window.set = values => part.apply(Object.assign({}, part.presets.find(p => p.id === 'auto_no_minigames').values, values));
// Let the part act as often as it likes for a few seconds, in which nothing else happens.
window.act = seconds => { for (let i = 0; i < seconds * 8; i++) { Clock.at += 125; part.tick(Date.now()); } };
// Real frames of the game, with the part called five times a second.
window.frames = (seconds, each) => {
    for (let i = 1; i <= Math.round(seconds * 30); i++) {
        Clock.at += 1000 / 30;
        Game.time = Date.now();
        Game.Logic();
        if (i % 6 === 0) part.tick(Date.now());
        if (each && i % 30 === 0) each();
    }
};
// Days of growing: from one growth tick to the next. What is baked meanwhile goes into the bank, which stays at its size.
window.grow = (days, bakes, most) => {
    const M = game('Farm'), end = Clock.at + days * 86400000, full = most || Infinity;
    while (Clock.at < end) {
        act(5);
        const wait = Math.max(1, M.nextStep - Clock.at);
        Clock.at += wait;
        Game.Earn(Game.unbuffedCps * wait / 1000 * bakes);
        Game.cookies = Math.min(Game.cookies, full);
        M.logic();
    }
};
// Weeks of trading: only the prices move. What the game hides is watched, so that nobody looks at it.
window.trade = (weeks, each) => {
    const M = game('Bank');
    for (let i = 0; i < weeks * 10080; i++) {
        Clock.at += 60000;
        M.tick();
        for (let j = 0; j < 2; j++) { Clock.at += 1; part.tick(Date.now() + j * 1001); }
        if (each) each(M, i);
    }
};
window.worth = () => game('Bank').goodsById.reduce((sum, g) => sum + g.stock * g.val, 0) * Game.cookiesPsRawHighest;
// Hours for the grimoire or the pantheon alone.
window.pass = (name, hours, each) => {
    const M = game(name);
    for (let i = 0; i < hours * 108000; i++) {
        Clock.at += 1000 / 30;
        Game.T++;
        M.logic();
        if (i % 6 === 0) part.tick(Date.now());
        if (each && i % 1800 === 0) each(M);
    }
};
window.spirits = () => game('Temple').slot.slice(0, 3).map(id => id === -1 ? '' : Object.keys(game('Temple').gods)[id]);
window.plants = () => game('Farm').plot.flat().map(([id, age]) => id ? game('Farm').plantsById[id - 1].key : '');
window.put = (x, y, key, age) => { const M = game('Farm'); M.plot[y][x] = [M.plants[key].id + 1, age || 0]; M.toRebuild = true; };
window.know = keys => { const M = game('Farm'); keys.forEach(key => M.unlockSeed(M.plants[key])); };
window.buff = (name, seconds, power) => { Game.gainBuff(name, seconds, power); Game.CalculateGains(); };
window.calm = () => { Game.killBuffs(); Game.CalculateGains(); };
"""


@pytest.fixture(scope="module")
def browser():
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    game = RealGame(0, "x", "1")
    game.js(f"""{SOURCE}
        window.notes = [];
        window.place = {{ copy: false, sandboxed: () => place.copy }};
        window.part = makeMinigames(note => notes.push(note), place);
        {HARNESS} 1""")
    time.sleep(0.6)  # the game's own loop runs once more, and it looks for a save half a second after its start
    game.js("for (const name of ['Farm', 'Bank', 'Temple', 'Wizard tower']) Game.Objects[name].level = 1; Game.LoadMinigames(); 1")
    until(lambda: game.js("['Farm', 'Bank', 'Temple', 'Wizard tower'].every(n => Game.isMinigameReady(Game.Objects[n]))"))
    yield game
    game.close()


@pytest.fixture
def game(browser):
    browser.js("fresh(); Math.seedrandom('cookies'); bakery(300, 9, 24); set({}); 1")
    yield browser
    assert not [n for n in browser.js("notes") if "problem" in n["text"]]


def said(game):
    return game.js("said()")


def do(game, code):
    """Run a few lines in a scope of their own."""
    game.js(f"(() => {{ {code} }})(); 1")


# What it offers


def test_the_catalogue_follows_the_contract(game):
    items = game.js("part.catalogue")
    ids = [i["id"] for i in items]
    assert game.js("part.tier") == "autopilot"
    assert len(ids) == len(set(ids)) and all(re.fullmatch(r"auto_[a-z0-9_]{1,40}", i) for i in ids)
    for item in items:
        assert len(item["label"]) <= 28, item["label"]
        assert item["help"].endswith(".") and ". " not in item["help"], item["help"]
        if item["type"] == "choice":
            assert item["default"] in [o["value"] for o in item["options"]]
        elif item["type"] == "range":
            assert item["min"] <= item["default"] <= item["max"] and item["unit"]
        else:
            assert item["type"] in ("toggle", "action") and item["default"] is False, "everything starts off"


def test_presets_only_use_what_is_offered(game):
    items = {i["id"]: i for i in game.js("part.catalogue") if i["type"] != "action"}
    presets = game.js("part.presets")
    assert {"Gentle gardener", "Run all minigames"} <= {p["label"] for p in presets}
    for preset in presets:
        assert preset["values"].keys() == items.keys() and preset["help"].endswith(".")
        for name, value in preset["values"].items():
            item = items[name]
            if item["type"] == "choice":
                assert value in [o["value"] for o in item["options"]]
            elif item["type"] == "range":
                assert item["min"] <= value <= item["max"]
            else:
                assert isinstance(value, bool)


def test_the_file_is_one_function_and_leaks_nothing(game):
    assert game.js(f"(() => {{ {SOURCE}; return typeof makeMinigames; }})()") == "function"
    assert SOURCE.startswith("function makeMinigames(tell, vault) {") and SOURCE.rstrip().endswith("\n}")
    game.js("""window.names = ''; names = Object.keys(window); set({ auto_garden: true, auto_market: true, auto_brokers: true, auto_spells: true, auto_spirits: true });
        grow(0.1, 1); trade(0.01); 1""")
    assert game.js("Object.keys(window).filter(name => !names.includes(name))") == []


def test_every_line_in_the_log_is_short_and_plain(game):
    game.js("set(part.presets.find(p => p.id === 'auto_all_minigames').values); grow(4, 5, Game.cookies); trade(0.1); game('Wizard tower').magic = game('Wizard tower').magicM; buff('frenzy', 60, 7); act(5); part.act('auto_pack_up'); 1")
    lines = game.js("notes")
    assert {n["kind"] for n in lines} == {"garden", "stocks", "spirits", "magic", "info"} and len(lines) > 60
    for line in lines:
        assert line["type"] == "note" and 10 < len(line["text"]) <= 200 and not re.search(r"[<>&_{}]|undefined|NaN|Infinity|null", line["text"]), line["text"]
    print("\n" + "\n".join(n["text"] for n in lines[:3] + lines[-6:]))


STATE = """JSON.stringify([game('Farm').plot, game('Farm').soil, game('Farm').plantsUnlockedN,
    game('Bank').goodsById.map(g => g.stock), game('Bank').brokers, game('Temple').slot, game('Temple').swaps,
    game('Wizard tower').spellsCast, Game.cookies])"""


def test_does_nothing_while_everything_is_off(game):
    """Everything is tempting: ripe new plants, cheap stocks, a full meter in a Frenzy and empty slots."""
    game.js("""put(2, 2, 'thumbcorn', 90); put(3, 2, 'meddleweed', 60); game('Bank').goodsById.forEach(g => { g.val = 2; g.vals.unshift(2); });
        buff('frenzy', 600, 7); game('Wizard tower').magic = game('Wizard tower').magicM; 1""")
    before = game.js(STATE)
    game.js("act(120); 1")
    assert game.js(STATE) == before and not said(game)
    game.js("part.apply({}); act(60); part.apply(); act(60); 1")
    assert game.js(STATE) == before, "missing values mean off"


def test_does_nothing_after_stopping(game):
    game.js("set({ auto_garden: true, auto_market: true, auto_spells: true, auto_spirits: true }); act(5); part.stop(); part.stop(); notes.length = 0; 1")
    before = game.js(STATE)
    game.js("game('Bank').tick(); buff('frenzy', 600, 7); act(120); calm(); 1")
    assert json.loads(game.js(STATE))[:-1] == json.loads(before)[:-1] and not said(game)


def test_changes_no_function_of_the_game(game):
    before = """window.all = () => ['Farm', 'Bank', 'Temple', 'Wizard tower'].flatMap(n => Object.entries(game(n)).filter(([k, v]) => typeof v === 'function'))
        .concat(Object.entries(Game).filter(([k, v]) => typeof v === 'function')); window.mine = all(); 1"""
    game.js(before + "; set({ auto_garden: true, auto_market: true, auto_spells: true, auto_spirits: true }); grow(0.2, 1); 1")
    assert game.js("all().every(([k, v], i) => mine[i][0] === k && mine[i][1] === v)")


# What is missing


def test_says_what_is_missing(game):
    game.js("for (const name of ['Farm', 'Bank', 'Temple', 'Wizard tower']) Game.Objects[name].level = 0; set({ auto_garden: true, auto_market: true }); act(2); 1")
    why = game.js("part.unavailable()")
    assert why["auto_garden"] == why["auto_garden_goal"] == "Needs a farm at level 1, for one sugar lump"
    assert why["auto_market"].startswith("Needs a bank at level 1") and why["auto_spells"].startswith("Needs a wizard tower at level 1")
    assert why["auto_spirits"].startswith("Needs a temple at level 1") and "auto_pack_up" in why


def test_says_when_a_minigame_is_not_there_yet(game):
    game.js("Game.Objects.Farm.minigameLoaded = false; Game.Objects.Bank.amount = 0; set({ auto_garden: true }); act(2); 1")
    why = game.js("part.unavailable()")
    assert why["auto_garden"] == "The garden is still loading" and why["auto_market"] == "Needs a bank"
    game.js("Game.Objects.Farm.minigameLoaded = true; Game.Objects.Bank.amount = 300; act(3); 1")
    assert "auto_garden" not in game.js("part.unavailable()") and any(game.js("plants()"))


def test_has_nothing_to_do_in_a_born_again_run(game):
    game.js("Game.ascensionMode = 1; set({ auto_garden: true, auto_market: true, auto_spells: true, auto_spirits: true }); act(10); 1")
    assert game.js("part.unavailable().auto_garden") == "There are no minigames in a Born again run"
    assert not any(game.js("plants()"))
    game.js("Game.ascensionMode = 0; 1")


def test_leaves_a_frozen_garden_alone(game):
    game.js("game('Farm').freeze = 1; set({ auto_garden: true }); act(20); 1")
    assert "frozen" in game.js("part.unavailable().auto_garden") and not any(game.js("plants()"))
    game.js("game('Farm').freeze = 0; act(5); 1")
    assert any(game.js("plants()"))


# Garden

# Watches every step of the part and compares what changed with what a player's clicks would have changed.
AUDIT = """
window.audit = { wrong: [], sown: 0, picked: 0, paid: 0, soils: 0 };
(() => {
    const M = game('Farm'), sow = M.useTool, pick = M.harvest, tick = part.tick, calls = [];
    let soilAt = 0, inside = false;
    M.useTool = function (kind, x, y) { calls.push(['sow', x, y, kind, M.getCost(M.plantsById[kind]), Game.cookies]); return sow.apply(this, arguments); };
    M.harvest = function (x, y) { const [id, age] = M.plot[y][x]; if (id) calls.push(['pick', x, y, id - 1, age]); return pick.apply(this, arguments); };
    part.tick = now => {
        const plot = M.plot.map(row => row.map(tile => tile.slice())), known = M.plantsById.map(k => k.unlocked), money = Game.cookies, soil = M.soil;
        calls.length = 0;
        tick(now);
        const wrong = text => { if (audit.wrong.length < 5) audit.wrong.push(text); };
        for (let y = 0; y < 6; y++) for (let x = 0; x < 6; x++) {
            const [id, age] = M.plot[y][x], [was, old] = plot[y][x], here = calls.filter(c => c[1] === x && c[2] === y);
            const sown = here.find(c => c[0] === 'sow'), picked = here.find(c => c[0] === 'pick');
            if (id === was && age === old) continue;
            if (age) wrong('a plant got older');
            if (was && !picked) wrong('a plant went without being picked');
            if (id && !sown && !(picked && M.plantsById[picked[3]].weed)) wrong('a plant came from nowhere');
            if (id && sown && (!known[id - 1] || sown[4] > sown[5])) wrong('a seed that is unknown or too dear');
        }
        M.plantsById.forEach((kind, i) => { if (kind.unlocked && !known[i] && !calls.some(c => c[0] === 'pick' && c[3] === i && c[4] >= kind.mature)) wrong('a seed without a ripe plant'); });
        for (const c of calls) { if (c[0] === 'sow') { audit.sown++; audit.paid += c[4]; } else audit.picked++; }
        const cost = calls.reduce((sum, c) => sum + (c[0] === 'sow' ? c[4] : 0), 0);
        if (Game.cookies < money - cost * 1.0001 || (!calls.length && Game.cookies !== money)) wrong('money went missing');
        if (M.soil !== soil) {
            if (Date.now() - soilAt < 599000 || M.parent.amount < M.soilsById[M.soil].req) wrong('soil that was not allowed yet');
            soilAt = Date.now();
            audit.soils++;
        }
    };
    window.unwatch = () => { M.useTool = sow; M.harvest = pick; part.tick = tick; };
})(); 1"""


def test_discovers_most_seeds_from_scratch_without_cheating(game):
    """Five days with a day of baking in the bank, an income of three times the buildings' and a fifth of it for seeds."""
    found, days = [], 5
    for seed in ("a", "b", "c", "d"):
        game.js(f"fresh(); Math.seedrandom({seed!r}); bakery(300, 9, 24); 1")
        assert game.js("game('Farm').plantsUnlockedN") == 1
        game.js(AUDIT)
        game.js(f"set({{ auto_garden: true, auto_garden_budget: 20 }}); grow({days}, 3, Game.cookies); unwatch(); 1")
        audit = game.js("audit")
        assert audit["wrong"] == [] and audit["sown"] > 100 and audit["soils"] > 3
        found.append(game.js("game('Farm').plantsUnlockedN"))
        assert said(game).count("New seed: ") == found[-1] - 1
    print(f"\nseeds found in {days} days: {found}, mean {statistics.mean(found):.1f} of 34")
    assert min(found) >= 20 and statistics.mean(found) >= 24


def test_finds_all_the_seeds_when_money_is_no_object(game):
    game.js("bakery(300, 9, 240); set({ auto_garden: true, auto_garden_budget: 50 }); grow(5, 10, Game.cookies); 1")
    after_five = game.js("game('Farm').plantsUnlockedN")
    game.js("for (let i = 0; i < 9 && game('Farm').plantsUnlockedN < 34; i++) grow(1, 10, Game.cookies); 1")
    print("\nseeds after five days:", after_five, "and in the end:", game.js("game('Farm').plantsUnlockedN"))
    assert after_five >= 31 and game.js("game('Farm').plantsUnlockedN") >= 33


@pytest.mark.parametrize("level, farms, least", [(1, 20, 4), (3, 100, 12), (5, 300, 14)])
def test_small_gardens_work_too(game, level, farms, least):
    game.js(f"bakery({farms}, {level}, 24); set({{ auto_garden: true, auto_garden_budget: 20 }}); grow(4, 3, Game.cookies); 1")
    print(f"\nlevel {level}, {farms} farms: {game.js('game(`Farm`).plantsUnlockedN')} seeds in 4 days")
    assert game.js("game('Farm').plantsUnlockedN") >= least
    assert game.js("game('Farm').plot.every((row, y) => row.every((tile, x) => !tile[0] || game('Farm').isTileUnlocked(x, y)))")


def test_spends_no_more_than_its_share(game):
    game.js(AUDIT)
    game.js("""window.start = Game.cookiesEarned; know(['queenbeet', 'bakeberry', 'chocoroot', 'thumbcorn', 'elderwort', 'crumbspore']);
        set({ auto_garden: true, auto_garden_budget: 5 }); grow(3, 3); unwatch(); 1""")
    paid, start, baked = game.js("audit.paid"), game.js("start"), game.js("Game.cookiesEarned")
    assert 0 < paid <= 0.05 * (baked + start + game.js("Game.unbuffedCps") * 3600) * 1.01


def test_waits_for_a_frenzy_to_end_before_it_sows(game):
    game.js("buff('frenzy', 120, 7); set({ auto_garden: true }); act(20); 1")
    assert not any(game.js("plants()"))
    game.js("calm(); act(5); 1")
    assert any(game.js("plants()"))


def test_goes_on_when_the_computers_clock_is_set_back(game):
    game.js("set({ auto_garden: true, auto_market: true, auto_spirits: true }); act(20); 1")
    game.js("""window.looks = {}; for (const name of ['Farm', 'Bank', 'Temple']) {
        const M = Game.Objects[name].minigame, key = { Farm: 'plot', Bank: 'goodsById', Temple: 'slot' }[name]; let kept = M[key];
        Object.defineProperty(M, key, { configurable: true, get() { looks[name] = (looks[name] || 0) + 1; return kept; }, set(to) { kept = to; } });
    } 1""")
    try:
        assert set(game.js("looks = {}; act(20); looks")) == {"Farm", "Bank", "Temple"}
        assert set(game.js("looks = {}; Clock.at -= 3600000; act(20); looks")) == {"Farm", "Bank", "Temple"}
    finally:
        game.js("""for (const [name, key] of [['Farm', 'plot'], ['Bank', 'goodsById'], ['Temple', 'slot']]) {
            const M = Game.Objects[name].minigame; Object.defineProperty(M, key, { value: M[key], writable: true, configurable: true, enumerable: true }); }
            Clock.at += 3600000; act(1); 1""")


def test_the_players_plants_are_left_alone(game):
    game.js("set({ auto_garden: true }); act(5); 1")
    game.js("""window.free = game('Farm').plot.flatMap((row, y) => row.map((t, x) => [t[0], x, y])).filter(t => !t[0]).slice(0, 4);
        know(['chimerose']); free.forEach(([, x, y]) => game('Farm').useTool(game('Farm').plants.chimerose.id, x, y)); act(1); 1""")
    roses = "free.filter(([, x, y]) => game('Farm').plot[y][x][0] === game('Farm').plants.chimerose.id + 1).length"
    game.js("grow(0.06, 3, Game.cookies); act(2); 1")
    assert game.js(roses) == 4
    # After a restart of the game the part still knows which plants are its own.
    others = "plants().filter(p => p && p !== 'chimerose').length"
    game.js("part.stop(); set({ auto_garden: true }); act(3); 1")
    assert game.js(roses) == 4 and game.js("JSON.parse(localStorage['cookie clicker automation minigames']).garden.filter(id => id).length") == game.js(others)
    game.js("set({ auto_garden: true, auto_garden_mine: true }); act(5); 1")
    assert game.js(roses) < 4, "allowed to use them now"


def test_plants_from_before_belong_to_the_player(game):
    game.js("know(['clover', 'thumbcorn']); for (let x = 0; x < 6; x++) { put(x, 0, 'clover', 40); put(x, 1, 'thumbcorn', 10); } set({ auto_garden: true }); act(10); 1")
    assert game.js("plants().slice(0, 12).filter(p => p).length") == 12
    assert 'Your own 12 plants are left alone, unless you switch on "Use my own plants too"' in said(game)


def test_says_so_when_the_players_plants_fill_the_garden(game):
    game.js("know(['elderwort']); for (let i = 0; i < 36; i++) put(i % 6, Math.floor(i / 6), 'elderwort', 20); set({ auto_garden: true }); act(5); 1")
    assert game.js("part.unavailable().auto_garden") == "Your own plants fill the garden, and they are left alone"
    assert game.js("plants().filter(p => p === 'elderwort').length") == 36
    game.js("game('Farm').harvest(3, 3); game('Farm').harvest(3, 4); act(5); 1")
    assert "auto_garden" not in game.js("part.unavailable()") and game.js("plants().filter(p => p === 'elderwort').length") == 34


def test_saves_a_new_seed_even_in_the_players_own_rows(game):
    game.js("set({ auto_garden: true }); act(2); put(0, 0, 'thumbcorn', 19); act(3); 1")
    assert not game.js("game('Farm').plants.thumbcorn.unlocked"), "not ripe yet"
    game.js("put(0, 0, 'thumbcorn', 20); act(3); 1")
    assert game.js("game('Farm').plants.thumbcorn.unlocked") and "New seed: Thumbcorn. That makes 2 of 34" in said(game)


def test_takes_spreading_weeds_away_from_a_seedling(game):
    game.js("know(['meddleweed', 'brownMold', 'crumbspore']); set({ auto_garden: true }); act(2); 1")
    game.js("""for (let i = 0; i < 36; i++) game('Farm').plot[Math.floor(i / 6)][i % 6] = [0, 0]; game('Farm').nextStep++;
        put(2, 2, 'queenbeet', 5); put(3, 3, 'elderwort', 5); game('Farm').nextStep++; act(0.2);
        put(3, 2, 'thumbcorn', 1); put(4, 2, 'crumbspore', 80); put(3, 1, 'meddleweed', 70); game('Farm').nextStep++; act(2); 1""")
    assert game.js("plants()[6 * 2 + 3]") == "thumbcorn" and "crumbspore" != game.js("plants()[6 * 2 + 4]")
    assert game.js("plants()[6 * 1 + 3]") != "meddleweed"


def test_keeps_the_players_soil_when_told_to(game):
    game.js("set({ auto_garden: true, auto_garden_soil: true }); grow(0.5, 3, Game.cookies); 1")
    assert game.js("game('Farm').soilsById[game('Farm').soil].key") == "dirt"
    game.js("set({ auto_garden: true }); grow(0.05, 3, Game.cookies); 1")
    assert game.js("game('Farm').soilsById[game('Farm').soil].key") != "dirt"


def test_sells_a_crop_in_a_frenzy(game):
    game.js("""know(['chocoroot']); set({ auto_garden: true, auto_garden_goal: 'income', auto_garden_budget: 50 }); act(1); buff('frenzy', 60, 7); act(1); calm();
        grow(0.1, 1, Game.cookies); window.before = Game.cookies; 1""")
    ready = game.js("plants().filter(p => p === 'chocoroot').length")
    assert ready > 20 and game.js("game('Farm').harvests") == 0, "it waits for a better moment"
    game.js("buff('frenzy', 120, 7); act(10); 1")
    hours = game.js("(Game.cookies - before) / Game.unbuffedCps / 3600")
    assert hours > ready * 0.3 and "Chocoroot for" in said(game)
    assert not any(game.js("plants()")), "seeds would cost seven times as much now"


def test_wheat_keeps_itself_going(game):
    game.js("set({ auto_garden: true, auto_garden_goal: 'income' }); grow(3, 0, Game.cookies); 1")
    assert game.js("plants().filter(p => p === 'bakerWheat').length") > 20 and game.js("game('Farm').soilsById[game('Farm').soil].key") == "clay"
    assert game.js("game('Farm').effs.cps") > 1.15


def test_grows_clover_for_golden_cookies(game):
    game.js("know(['clover']); set({ auto_garden: true, auto_garden_goal: 'golden', auto_garden_budget: 80 }); grow(1.5, 3, Game.cookies); 1")
    assert game.js("game('Farm').effs.goldenCookieFreq") > 1.2


def test_hunts_the_upgrades_that_plants_drop(game):
    game.js("know(['bakeberry']); set({ auto_garden: true, auto_garden_goal: 'drops', auto_garden_budget: 50 }); grow(6, 5, Game.cookies); 1")
    assert game.js("Game.HasUnlocked('Bakeberry cookies') || Game.HasUnlocked('Wheat slims')") and "dropped an upgrade" in said(game)


def test_starts_over_when_the_garden_is_sacrificed(game):
    game.js("bakery(300, 9, 240); set({ auto_garden: true, auto_garden_budget: 50 }); grow(1, 5, Game.cookies); 1")
    assert game.js("game('Farm').plantsUnlockedN") > 15
    game.js(AUDIT)
    game.js("know(Object.keys(game('Farm').plants)); game('Farm').convert(); act(30); grow(0.3, 5, Game.cookies); unwatch(); 1")
    assert game.js("audit.wrong") == [] and 1 < game.js("game('Farm').plantsUnlockedN") < 20


def test_picks_ripe_plants_when_the_player_ascends(game):
    game.js("""set({ auto_garden: true }); act(3); put(1, 1, 'queenbeet', 85); game('Farm').nextStep++; know(['queenbeet']); notes.length = 0;
        Game.cookiesEarned = 1e20; Game.Ascend(1); 1""")
    game.js("part.tick(Date.now()); 1")
    assert game.js("plants()[7]") == "" and "before you ascend" in said(game)
    game.js("frames(6); 1")
    assert game.js("Game.OnAscend") == 1
    game.js("""act(5); Game.Reincarnate(1); Game.ReincarnateTimer = 0; bakery(100, 9, 1); act(5); 1""")
    assert any(game.js("plants()")), "goes on in the next run"


# Stock market


def test_trading_beats_doing_nothing_in_every_week_and_with_every_seed(game):
    """A hundred of every building, a day of baking in the bank, and no income but the market's."""
    gains = []
    for seed in ("a", "b", "c", "d", "e"):
        game.js(f"""fresh(); Math.seedrandom({seed!r}); bakery(100, 1, 24); game('Bank').reset(true); game('Bank').logic();
            set({{ auto_market: true, auto_brokers: true }}); window.start = Game.cookies; window.hour = Game.unbuffedCps * 3600; trade(1); 1""")
        gains.append(game.js("(Game.cookies + worth() - start) / hour"))
        assert game.js("game('Bank').brokers") > 5
    print(f"\nhours of baking gained in a week: {[round(g) for g in gains]}, mean {statistics.mean(gains):.0f}, spread {statistics.stdev(gains):.0f}")
    assert min(gains) > 500


def test_trades_by_the_visible_prices_alone(game):
    game.js("""window.peeks = [];
        (() => {
            let inside = false;
            const tick = part.tick;
            window.untrap = () => { part.tick = tick; };
            part.tick = now => { inside = true; try { tick(now); } finally { inside = false; } };
            for (const good of game('Bank').goodsById) for (const key of ['mode', 'd', 'dur']) {
                let value = good[key];
                Object.defineProperty(good, key, { configurable: true, enumerable: true, get() { if (inside) peeks.push(key); return value; }, set(v) { value = v; } });
            }
        })();
        set({ auto_market: true, auto_brokers: true }); trade(0.1); untrap(); 1""")
    assert game.js("peeks.length") == 0 and "Bought" in said(game) and "Sold" in said(game)
    game.js("game('Bank').goodsById.forEach(g => ['mode', 'd', 'dur'].forEach(key => { const v = g[key]; delete g[key]; g[key] = v; })); 1")


def test_keeps_to_its_budget_and_the_warehouses(game):
    game.js("""window.most = 0; window.over = 0;
        set({ auto_market: true, auto_market_budget: 20 });
        trade(0.3, M => {
            const held = worth(), bought = M.goodsById.some(g => g.last === 1);
            if (bought) most = Math.max(most, held / (Game.cookies + held));
            if (M.goodsById.some(g => g.stock > M.getGoodMaxStock(g) || (!g.active && g.stock))) over++;
        }); 1""")
    assert 0.1 < game.js("most") <= 0.201 and game.js("over") == 0


def test_only_trades_what_the_player_can_see(game):
    game.js("""for (const name of ['Mine', 'Factory']) Game.Objects[name].amount = Game.Objects[name].highest = 0;
        game('Bank').reset(true); game('Bank').logic();
        game('Bank').goodsById.forEach(g => { g.val = 2; g.vals = [2, 3]; }); set({ auto_market: true }); act(3); 1""")
    assert game.js("game('Bank').goodsById.map(g => g.stock > 0).slice(0, 4)") == [True, False, False, True]


def test_a_broker_is_hired_when_he_pays(game):
    game.js("set({ auto_market: true }); trade(0.1); 1")
    assert game.js("game('Bank').brokers") == 0, "nobody asked for brokers"
    game.js("set({ auto_market: true, auto_brokers: true }); trade(0.02); 1")
    assert game.js("game('Bank').brokers") > 5 and "so the fee is down to" in said(game)
    few = "fresh(); bakery(1, 1, 24); game('Bank').goodsById.forEach((g, i) => { if (i > 1) g.building.highest = 0; }); game('Bank').reset(true); game('Bank').logic();"
    game.js(few + "set({ auto_market: true, auto_brokers: true }); trade(0.3); 1")
    assert game.js("game('Bank').brokers") == 0, "too little to trade with"


def test_a_pause_stops_the_selling_half_way(game):
    game.js("set({ auto_market: true }); trade(0.05); 1")
    game.js("window.g = game('Bank').goodsById.find(g => g.stock > 0); g.last = 1; part.act('auto_market_sell'); notes.length = 0; part.drop(); g.last = 0; 1")
    left = game.js("g.stock")
    assert left > 0 and "Stopped selling" in said(game)
    game.js("set({ auto_market: false }); act(130); 1")
    assert game.js("g.stock") == left
    game.js("part.drop(); g.stock = 0; 1")


def test_sells_everything_when_asked(game):
    game.js("set({ auto_market: true }); trade(0.05); game('Bank').goodsById[5].val = 2; game('Bank').tick(); 1")
    assert game.js("worth()") > 0
    assert game.js("part.act('auto_market_sell')") is True
    game.js("notes.length = 0; trade(0.0004); 1")  # what was bought this very minute has to wait for the next one
    assert game.js("worth()") == 0 and "Bought" not in said(game), "and it rests for a while"
    game.js("trade(0.01); 1")
    assert "Bought" in said(game)
    game.js("set({ auto_market: false }); game('Bank').goodsById.forEach(g => { g.stock = 0; }); notes.length = 0; 1")
    assert game.js("part.act('auto_market_sell')") is False and game.js("part.unavailable().auto_market_sell") == "You have no stocks"


# Grimoire


def test_casts_when_magic_is_enough_and_a_good_buff_runs(game):
    do(game, """window.seeds = 0; const seedrandom = Math.seedrandom; let casting = false; const M = game('Wizard tower'), cast = M.castSpell;
        M.castSpell = function () { casting = true; try { return cast.apply(this, arguments); } finally { casting = false; } };
        Math.seedrandom = function () { if (!casting) seeds++; return seedrandom.apply(this, arguments); };
        window.undo = () => { M.castSpell = cast; Math.seedrandom = seedrandom; };
        M.magic = M.magicM; set({ auto_spells: true }); act(60);""")
    assert game.js("game('Wizard tower').spellsCast") == 0, "no buff yet"
    game.js("buff('frenzy', 77, 7); act(2); undo(); 1")
    assert game.js("game('Wizard tower').spellsCast") == 1 and "Cast Force the Hand of Fate during Frenzy" in said(game)
    assert game.js("Game.shimmers.filter(s => s.type === 'golden').length") == 1 and game.js("seeds") == 0, "without working out the result"
    game.js("game('Wizard tower').magic = game('Wizard tower').magicM; act(20); 1")
    assert game.js("game('Wizard tower').spellsCast") == 1, "a golden cookie on screen makes the spell fail more often"
    game.js("Game.killShimmers(); act(8); 1")
    assert game.js("game('Wizard tower').spellsCast") == 2


def test_waits_when_the_buff_is_nearly_over_or_bad(game):
    do(game, "const M = game('Wizard tower'); M.magic = M.magicM; set({ auto_spells: true }); buff('frenzy', 8, 7); act(5); calm(); buff('clot', 66, 0.5); act(5); calm();")
    assert game.js("game('Wizard tower').spellsCast") == 0
    game.js("Game.gainBuff('magic inept', 600, 5); buff('frenzy', 77, 7); act(5); 1")
    assert game.js("game('Wizard tower').spellsCast") == 0, "it would fail three times out of four"


def test_can_wait_for_two_buffs_at_once(game):
    do(game, "const M = game('Wizard tower'); M.magic = M.magicM; set({ auto_spells: true, auto_spell_when: 'two' }); buff('frenzy', 77, 7); act(5);")
    assert game.js("game('Wizard tower').spellsCast") == 0
    game.js("Game.gainBuff('building buff', 60, 5, 2); act(2); 1")
    assert game.js("game('Wizard tower').spellsCast") == 1 and "during Frenzy and Luxuriant harvest" in said(game)


def test_keeps_magic_for_the_next_spell(game):
    do(game, """const M = game('Wizard tower'); window.cost = M.getSpellCost(M.spells['hand of fate']); M.magic = cost + M.magicM * 0.08;
        set({ auto_spells: true, auto_spell_keep: 10 }); buff('frenzy', 600, 7); act(2);""")
    assert game.js("game('Wizard tower').spellsCast") == 0
    game.js("set({ auto_spells: true, auto_spell_keep: 5 }); act(2); 1")
    assert game.js("game('Wizard tower').spellsCast") == 1


def test_casts_about_every_twenty_minutes_with_a_full_meter(game):
    """38 is the best size for the meter: 55 to 57 wizard towers at level 1."""
    do(game, """bakery(56, 1, 24); const M = game('Wizard tower'); M.computeMagicM(); M.magic = M.magicM; M.spellsCast = 0;
        set({ auto_spells: true, auto_spell_when: 'full' }); pass('Wizard tower', 1.1, () => Game.killShimmers());""")
    assert game.js("Math.floor(game('Wizard tower').magicM)") == 38
    assert game.js("game('Wizard tower').spellsCast") == 4 and "with a full meter" in said(game)


@pytest.mark.parametrize("choice, spell", [("goods", "Conjure Baked Goods"), ("time", "Stretch Time"), ("building", "Spontaneous Edifice"), ("wrinkler", "Resurrect Abomination")])
def test_the_other_spells(game, choice, spell):
    do(game, f"""const M = game('Wizard tower'); M.magic = M.magicM; Game.elderWrath = 3; Game.SpawnWrinkler(); Game.Objects.Grandma.amount = 299; buff('frenzy', 600, 7);
        set({{ auto_spells: true, auto_spell: '{choice}' }}); act(2); Game.elderWrath = 0; Game.ResetWrinklers();""")
    assert game.js("game('Wizard tower').spellsCast") == 1 and f"Cast {spell}" in said(game)


def test_calls_no_golden_cookie_that_would_do_harm(game):
    do(game, "const T = game('Temple'); T.slotGod(T.gods.asceticism, 0); const M = game('Wizard tower'); M.magic = M.magicM; buff('frenzy', 600, 7); set({ auto_spells: true }); act(5);")
    assert game.js("game('Wizard tower').spellsCast") == 0 and "Holobore" in game.js("part.unavailable().auto_spells")
    do(game, "const T = game('Temple'); T.slotGod(T.gods.asceticism, -1); Game.Upgrades['Shimmering veil'].bought = 1; act(5);")
    assert game.js("game('Wizard tower').spellsCast") == 0 and "veil" in game.js("part.unavailable().auto_spells")
    game.js("Game.Upgrades['Shimmering veil'].bought = 0; act(5); 1")
    assert game.js("game('Wizard tower').spellsCast") == 1


# Pantheon

# What a player with a bot does in a minute: thirty clicks a second with good mice, and a golden cookie every five minutes.
LUCK = "() => { Game.goldenClicks += 0.2; Game.goldenClicksLocal += 0.2; Game.cookieClicks += 1800; }"
MICE = """['Plastic', 'Iron', 'Titanium', 'Adamantium', 'Unobtainium', 'Eludium', 'Wishalloy', 'Fantasteel'].forEach(name => Game.Upgrades[name + ' mouse'].earn());
    Game.CalculateGains();"""


KITTENS = """for (const name in Game.Achievements) if (Game.AchievementsOwned < 250 && !Game.Achievements[name].won) Game.Win(name);
    for (const name of ['helpers', 'workers', 'engineers', 'overseers', 'managers', 'accountants', 'specialists']) Game.Upgrades['Kitten ' + name].earn();
    Game.CalculateGains();"""


def test_fills_the_slots_and_keeps_a_swap(game):
    game.js(f"{KITTENS} {MICE} set({{ auto_spirits: true }}); act(20); 1")
    assert len([s for s in game.js("spirits()") if s]) == 2 and game.js("game('Temple').swaps") == 1
    assert "in the diamond slot" in said(game)
    game.js(f"pass('Temple', 6, {LUCK}); 1")
    assert all(game.js("spirits()")) and game.js("game('Temple').swaps") >= 1
    game.js(f"notes.length = 0; pass('Temple', 6, {LUCK}); 1")
    assert not said(game), "and then it is content"
    slots = game.js("[0, 1, 2].map(i => document.getElementById('templeSlot' + i).querySelectorAll('.templeIcon').length)")
    assert slots == [1, 1, 1], "the player sees them there"


def test_holobore_needs_proof_that_nobody_clicks_golden_cookies(game):
    unclicked = "() => { Game.killShimmers(); if (Clock.at % 5 < 1) new Game.shimmer('golden').spawnLead = 1; }"
    game.js(f"set({{ auto_spirits: true, auto_spirits_keep: 0 }}); pass('Temple', 5, {unclicked}); Game.killShimmers(); 1")
    assert "asceticism" in game.js("spirits()")
    game.js(f"fresh(); bakery(300, 9, 24); {MICE} set({{ auto_spirits: true, auto_spirits_keep: 0 }}); pass('Temple', 5, {LUCK}); 1")
    assert "asceticism" not in game.js("spirits()") and "industry" in game.js("spirits()")
    for style in ("auto", "active"):
        game.js(f"fresh(); bakery(300, 9, 24); set({{ auto_spirits: true, auto_spirits_style: '{style}' }}); act(30); 1")
        assert "asceticism" not in game.js("spirits()"), "nothing is known yet"


def test_active_play_sends_holobore_away_before_he_takes_the_swaps(game):
    do(game, "const M = game('Temple'); M.dragGod(M.gods.asceticism); M.hoverSlot(1); M.dropGod(); M.hoverSlot(-1); set({ auto_spirits: true, auto_spirits_style: 'active' }); act(6);")
    assert "asceticism" not in game.js("spirits()") and "Took out Holobore" in said(game) and game.js("game('Temple').swaps") >= 1


def test_milk_matters_once_there_are_kittens(game):
    game.js("set({ auto_spirits: true, auto_spirits_keep: 0 }); act(30); 1")
    assert "mother" not in game.js("spirits()")
    game.js(f"{KITTENS} pass('Temple', 17, {LUCK}); 1")
    assert game.js("spirits()[0]") == "mother"


def test_what_a_spirit_is_said_to_bring_is_what_he_brings(game):
    """With only buildings to count, the promise in the log can be checked against the game's own arithmetic."""
    game.js(f"""{KITTENS} window.promises = [];
        set({{ auto_spirits: true, auto_spirits_style: 'idle', auto_spirits_keep: 0 }}); let cps = Game.unbuffedCps, lines = 0;
        pass('Temple', 0.5, () => {{
            Game.CalculateGains();
            const said = notes.filter(n => n.kind === 'spirits');
            if (said.length > lines) promises.push([said.slice(lines).reduce((all, n) => all * (1 + parseFloat(n.text.split('about ')[1]) / 100), 1), Game.unbuffedCps / cps]);
            lines = said.length;
            cps = Game.unbuffedCps;
        }}); 1""")
    promises = game.js("promises")
    assert promises and "asceticism" in game.js("spirits()") and "mother" in game.js("spirits()")
    for promised, brought in promises:
        assert promised == pytest.approx(brought, rel=0.02)


def test_a_spirit_put_in_by_hand_stays(game):
    do(game, """set({ auto_spirits: true, auto_spirits_keep: 0 }); act(6); const M = game('Temple'); M.swaps = 3;
        M.dragGod(M.gods.seasons); M.hoverSlot(0); M.dropGod(); M.hoverSlot(-1); pass('Temple', 5);""")
    assert game.js("spirits()[0]") == "seasons"


def test_the_save_still_loads_after_a_swap(game):
    """In 2.053 a spirit that is dropped onto another leaves a stray entry behind, and then no save loads any more."""
    do(game, f"""const M = game('Temple'); ['order', 'scorn', 'seasons'].forEach((name, slot) => {{ M.dragGod(M.gods[name]); M.hoverSlot(slot); M.dropGod(); }});
        M.hoverSlot(-1); M.swaps = 3; {KITTENS} set({{ auto_spirits: true, auto_spirits_keep: 0, auto_spirits_style: 'active' }}); act(60);""")
    assert game.js("spirits()[0]") == "mother" and game.js("Object.keys(game('Temple').slot)") == ["0", "1", "2"]
    before = game.js("spirits()")
    game.js("part.stop(); Game.LoadSave(Game.WriteSave(1)); 1")
    assert game.js("spirits()") == before and game.js("Game.Objects.Farm.amount") == 300


def test_follows_cyclius_while_his_bonus_lasts(game):
    game.js(f"""Clock.at = Math.ceil(Clock.at / 86400000) * 86400000 + 1800000; game('Temple').swapT = Clock.at;
        set({{ auto_spirits: true, auto_spirits_ages: true, auto_spirits_keep: 0 }}); pass('Temple', 0.5, {LUCK}); 1""")
    slot = game.js("spirits().indexOf('ages')")
    assert slot >= 0
    game.js(f"pass('Temple', 13, () => {{ ({LUCK})(); const at = spirits().indexOf('ages'); if (at >= 0) window.worst = Math.min(window.worst || 1, Math.sin(Date.now() / 1000 / (3600 * [3, 12, 24][at]) * Math.PI * 2)); }}); 1")
    assert "whose bonus is turning bad" in said(game) and game.js("worst") > -0.05
    do(game, """const M = game('Temple'); [0, 1, 2].forEach(slot => { if (M.slot[slot] !== -1) M.slotGod(M.godsById[M.slot[slot]], -1); }); M.slotGod(M.gods.ages, 2); part.stop();
        Clock.at = Math.ceil(Clock.at / 86400000) * 86400000 + 15 * 3600000; notes.length = 0; set({ auto_spirits: false }); set({ auto_spirits: true, auto_spirits_ages: true }); act(6);""")
    assert "Took out Cyclius" in said(game), "also when he was bad to begin with"


def test_is_quiet_unless_the_player_is_watching(game):
    game.js("""window.heard = []; window.quiet = PlaySound; PlaySound = url => { if (Game.volume) heard.push(url); }; Game.volume = 50;
        set({ auto_garden: true, auto_market: true, auto_brokers: true, auto_spirits: true }); act(5); trade(0.02); 1""")
    assert "Planted" in said(game) and "Bought" in said(game) and "Put " in said(game)
    assert game.js("heard") == [] and game.js("Game.volume") == 50
    game.js("Game.Objects.Bank.onMinigame = true; trade(0.05); Game.Objects.Bank.onMinigame = false; PlaySound = quiet; 1")
    assert set(game.js("heard")) >= {"snd/cashIn.mp3", "snd/cashOut.mp3"} and not [url for url in game.js("heard") if "till" in url]


# Before an ascension, afterwards, and with other saves


def test_gets_ready_to_ascend(game):
    do(game, """set({ auto_garden: true, auto_market: true }); act(5); trade(0.05); const M = game('Farm');
        for (let x = 0; x < 6; x++) M.plot[5][x] = [M.plants.queenbeet.id + 1, 90]; window.before = Game.cookies;""")
    assert game.js("part.act('auto_pack_up')") is True
    game.js("trade(0.0004); 1")
    assert game.js("worth()") == 0 and "queenbeet" not in game.js("plants()") and game.js("Game.cookies > before")
    game.js("notes.length = 0; act(600); 1")
    assert not said(game), "everything rests for a quarter of an hour"
    game.js("act(400); 1")
    assert "Planted" in said(game)


def test_goes_on_after_an_ascension_and_a_wipe(game):
    everything = "set({ auto_garden: true, auto_market: true, auto_spells: true, auto_spirits: true });"
    game.js(everything + "grow(0.1, 3); act(5); Game.cookiesEarned = 1e20; Game.Ascend(1); frames(6); 1")
    assert game.js("Game.OnAscend") == 1
    game.js("notes.length = 0; act(30); Game.Reincarnate(1); frames(3); 1")
    assert not [n for n in game.js("notes") if n["kind"] in ("garden", "stocks")], "no farms and no banks yet"
    game.js("bakery(200, 9, 5); act(20); 1")
    assert any(game.js("plants()")) and [s for s in game.js("spirits()") if s]
    game.js("Game.HardReset(2); Game.ReincarnateTimer = 0; act(5); bakery(100, 9, 5); act(20); 1")
    assert any(game.js("plants()"))


def test_goes_on_with_another_save(game):
    game.js("set({ auto_garden: true, auto_spirits: true }); act(20); window.save = Game.WriteSave(1); 1")
    ours = game.js("plants()")
    game.js("Clock.at += 60000; Game.HardReset(2); Game.ReincarnateTimer = 0; act(2); Game.LoadSave(save); act(5); grow(0.03, 1); 1")
    assert [p for p in ours if p] and any(game.js("plants()"))
    assert "Planted" in said(game)


def test_a_copy_of_the_save_leaves_no_traces(game):
    game.js("place.copy = true; localStorage.clear(); set({ auto_garden: true }); act(10); 1")
    assert any(game.js("plants()")) and game.js("localStorage.length") == 0
    game.js("place.copy = false; 1")


def test_a_helper_in_trouble_does_not_stop_the_others(browser):
    browser.js("fresh(); bakery(300, 9, 24); window.real = game('Bank').getGoodMaxStock; game('Bank').getGoodMaxStock = () => { throw new Error('oops'); };"
               "set({ auto_garden: true, auto_market: true }); trade(0.001); act(5); game('Bank').getGoodMaxStock = real; 1")
    assert any(browser.js("plants()")) and said(browser).count("stock market helper ran into a problem") == 1
    browser.js("notes.length = 0; window.real = Game.isMinigameReady; Game.isMinigameReady = () => { throw new Error('oops'); }; window.result = [part.unavailable(), part.act('auto_pack_up'), part.act('nonsense')];"
               "Clock.at += 100000; act(1); part.apply({ auto_garden: true }); part.stop(); Game.isMinigameReady = real; 1")
    assert browser.js("result.slice(1)") == [False, False] and "ran into a problem" in said(browser)


def test_is_light(game):
    game.js("""window.times = []; const tick = part.tick; part.tick = now => { const t = performance.now(); tick(now); times.push(performance.now() - t); };
        set({ auto_garden: true, auto_market: true, auto_spells: true, auto_spirits: true }); grow(1, 3, Game.cookies); trade(0.05); part.tick = tick; times.sort((a, b) => a - b); 1""")
    mean, slow, worst = game.js("[times.reduce((a, b) => a + b, 0) / times.length, times[Math.floor(times.length * 0.999)], times[times.length - 1]]")
    print(f"\nmilliseconds per tick: mean {mean:.3f}, 999 of 1000 below {slow:.1f}, worst {worst:.1f}")
    assert mean < 0.5 and slow < 8


def test_works_behind_the_real_host():
    """Started, changed and stopped by the bot, through the mod."""
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    with linked_game(SOURCE) as (link, game, news):
        game.js("""Game.Objects.Farm.amount = Game.Objects.Farm.highest = 60; Game.Objects.Farm.level = 9; Game.Objects.Farm.refresh(); Game.LoadMinigames();
            Game.cookies = Game.cookiesEarned = 1e12; 1""")
        until(lambda: [m for m in news if m.get("type") == "catalogue" and any(i["id"] == "auto_garden" and i["tier"] == "autopilot" for i in m["items"])])
        link.order(do="suite", values={"blatant": False, "blatant_real": False, "hold_steam": True, "extras": {"auto_garden": True}})
        until(lambda: game.js("Game.Objects.Farm.minigame && Game.Objects.Farm.minigame.plot.flat().some(tile => tile[0]) ? 1 : 0"), 20)
        until(lambda: [m for m in news if m.get("type") == "note" and "Planted" in m["text"]])
