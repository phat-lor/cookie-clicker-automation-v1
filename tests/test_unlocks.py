"""Try every unlock on the real game code, far away from the player's save."""

import json
import re

import pytest
from real_game import BROWSER, RealGame, stopped_loop, until

from cookie_clicker_automation_v1 import install

CODE = (install.FILES / "unlocks.js").read_text(encoding="utf-8")
BUILDINGS = "Object.values(Game.Objects)"
UPGRADES = "Object.values(Game.UpgradesById)"
ALL_ON = """Object.assign(...part.catalogue.filter(i => i.type === 'toggle').map(i => ({ [i.id]: true })), {
    blatant_aura_first: 'Radiant Appetite', blatant_aura_second: 'Breath of Milk', blatant_season: 'easter',
    blatant_god_diamond: 'mother', blatant_god_ruby: 'none', blatant_god_jade: 'labor' })"""

HELPERS = r"""
window.errors = []; window.notes = []; window.told = []; window.copy = true;
window.addEventListener('error', event => errors.push('page: ' + event.message));

// The game's own frames, by hand, because its loop is stopped.
window.run = n => { for (let i = 0; i < n; i++) Game.Logic(); Game.Draw(); };
window.tick = () => part.tick(Date.now());
window.make = () => makeUnlocks(note => notes.push(note.text), { sandboxed: () => copy, cheating: on => told.push(on) });
window.want = more => {
    const values = {};
    for (const item of part.catalogue) if (item.type !== 'action') values[item.id] = item.default;
    part.apply(Object.assign(values, more));
};

// Anything in the game or its save that is no longer a real number.
window.broken = () => {
    const bad = [], save = Game.WriteSave(2), text = save.match(/.{0,40}(NaN|Infinity|undefined).{0,20}/);
    if (text) bad.push('save: ' + text[0]);
    const look = (thing, name) => {
        for (const key in thing) if (typeof thing[key] === 'number' && !Number.isFinite(thing[key])) bad.push(name + '.' + key);
    };
    look(Game, 'Game');
    for (const me of Object.values(Game.Objects)) { look(me, me.name); if (me.minigame) look(me.minigame, me.name + ' minigame'); }
    Game.Objects.Bank.minigame.goodsById.forEach(good => look(good, 'good ' + good.id));
    return bad;
};

// Every function that can be reached from the game, by the shortest way to it.
window.functions = () => {
    const found = new Map(), seen = new Set([Game]), queue = [[Game, 'Game']];
    for (let n = 0; n < queue.length; n++) {
        const [thing, name] = queue[n];
        for (const key of Object.keys(thing)) {
            let value = thing[key];
            if (typeof value === 'function') { found.set(name + '.' + key, value); value = value.prototype; }
            if (!value || typeof value !== 'object' || seen.has(value) || value instanceof Node || value === window) continue;
            seen.add(value);
            queue.push([value, name + '.' + key]);
        }
    }
    return found;
};
window.changedSince = before => {
    const now = functions(), names = new Set([...before.keys(), ...now.keys()]);
    return [...names].filter(name => before.get(name) !== now.get(name));
};
window.extras = () => [...document.querySelectorAll('#grimoireContent, .bankGood')].map(box => box.children.length).join();
window.lists = () => JSON.stringify([Game.Objects.Farm.minigame.plants, Game.Objects['Wizard tower'].minigame.spells, Game.Objects.Temple.minigame.gods]
    .map(list => Object.values(list).map(one => Object.entries(one).filter(([, value]) => !(value instanceof Node)))));
1"""


class Unlocks:
    """The part by itself in the real game. Whatever it swallows to keep the game going is written down here."""

    def __init__(self, game):
        self.game, self.js = game, game.js
        shown = CODE.replace("catch (problem) {", "catch (problem) { window.errors.push(String(problem && problem.stack));")
        assert shown != CODE
        self.js(HELPERS)
        self.js(shown + "; window.part = make(); 1")
        self.js("Game.ClosePrompt(); want({}); part.act('blatant_levels_1'); 1")
        until(lambda: self.js("['Farm', 'Bank', 'Temple', 'Wizard tower'].every(n => Game.isMinigameReady(Game.Objects[n]))"))
        self.js(f"{BUILDINGS}.forEach(me => {{ Game.cookies = 1e99; me.buyFree(30); }}); Game.cookies = Game.cookiesEarned = 1e12; run(200); 1")
        self.save = self.js("Game.WriteSave(1)")

    def start(self, values="{}"):
        self.js("part.stop(); 1")
        self.load(self.save)
        self.js(f"notes.length = errors.length = told.length = 0; copy = true; want({values}); 1")

    def load(self, save):
        assert self.js(f"Game.LoadSave({json.dumps(save)})") is True

    def act(self, name):
        """Do an action, then live on for a few seconds and load the save that this gives."""
        done = self.js(f"part.act('blatant_{name}')")
        self.js("tick(); run(160); 1")
        self.check()
        return done

    def check(self):
        assert self.js("broken()") == [] and self.js("errors") == []
        self.load(self.js("Game.WriteSave(1)"))
        self.js("run(5); 1")
        assert self.js("broken()") == [] and self.js("errors") == []


@pytest.fixture(scope="module")
def lab():
    if not BROWSER:
        pytest.skip("needs Chromium or Chrome")
    game = RealGame(0, "x")
    try:
        with stopped_loop(game):
            yield Unlocks(game)
    finally:
        game.close()


@pytest.fixture
def unlocks(lab):
    lab.start()
    yield lab
    assert lab.js("errors") == []


# ---- The part as a whole


def test_catalogue_follows_the_contract(unlocks):
    items, presets = unlocks.js("part.catalogue"), unlocks.js("part.presets")
    by_id = {item["id"]: item for item in items}
    assert len(by_id) == len(items) and unlocks.js("part.tier") == "blatant"
    for item in items:
        assert re.fullmatch("blatant_[a-z0-9_]{1,40}", item["id"]) and item["group"]
        assert 0 < len(item["label"]) <= 28 and item["help"][-1] == "." and len(item["help"]) <= 100
        if item["type"] == "action":
            assert "default" not in item and ("?" in item["confirm"] if "confirm" in item else True)
        elif item["type"] == "toggle":
            assert item["default"] is False
        else:
            values = [option["value"] for option in item["options"]]
            assert item["type"] == "choice" and item["default"] in values and len(values) == len(set(values))
            assert all(len(value) <= 60 and option["label"] for value, option in zip(values, item["options"]))
    assert 2 <= len(presets) <= 3
    for preset in presets:
        assert preset["id"].startswith("blatant_") and preset["help"] and len(preset["label"]) <= 28
        for name, value in preset["values"].items():
            item = by_id[name]
            assert value is True if item["type"] == "toggle" else value in [option["value"] for option in item["options"]]


def test_does_nothing_until_it_is_applied_and_after_it_stops(unlocks):
    unlocks.js(f"part.stop(); window.before = functions(); window.save = Game.WriteSave(2); window.other = {ALL_ON}; window.used = part; 1")
    try:
        for part in ("make()", "used"):
            unlocks.js(f"window.part = {part}; for (let i = 0; i < 50; i++) part.tick(Date.now() + i * 1000); part.unavailable(); 1")
            assert not unlocks.js("part.catalogue.some(item => part.act(item.id, true))")
            assert unlocks.js("Game.WriteSave(2) === save") and unlocks.js("changedSince(before)") == []
            assert unlocks.js("notes") == []
    finally:
        unlocks.js("window.part = used; 1")


def test_stop_leaves_the_game_as_it_was(unlocks):
    unlocks.js("""part.stop(); window.M = Game.Objects.Temple.minigame; M.slotGod(M.gods.ruin, 0); M.slotGod(M.gods.labor, 1);
        Game.dragonAura = 3; run(5); window.before = functions(); window.was = [extras(), lists()]; 1""")
    look = "JSON.stringify([Game.dragonAura, Game.dragonAura2, Game.season, Game.seasonT, Game.seasonUses, [...Game.Objects.Temple.minigame.slot]])"
    own = unlocks.js(look)
    unlocks.js(f"want({ALL_ON}); for (let i = 0; i < 20; i++) {{ tick(); run(10); }} 1")
    assert unlocks.js("changedSince(before).length") == 10 and unlocks.js(look) != own  # eight ways to fail, and two for the fees
    assert unlocks.js("extras() !== was[0] && lists() !== was[1]")
    unlocks.js("part.stop(); part.stop(); 1")
    assert unlocks.js("changedSince(before)") == []
    assert unlocks.js("[extras(), lists()]") == unlocks.js("was") and unlocks.js(look) == own
    unlocks.js("run(100); 1")
    unlocks.check()


def test_every_action_gives_a_game_that_loads_again(unlocks):
    actions = unlocks.js("part.catalogue.filter(i => i.type === 'action').map(i => i.id.slice(8))")
    assert len(actions) > 30
    for name in actions:
        unlocks.start()
        if name == "slots":
            unlocks.js("part.act('blatant_heavenly_all'); part.act('blatant_upgrades_normal'); notes.length = 0; 1")
        assert unlocks.act(name), name
        assert len(unlocks.js("notes")) == 1, name


def test_two_actions_of_everything_and_a_reload(unlocks):
    """All of it on one save, twice, with every switch on."""
    unlocks.start(ALL_ON)
    actions = unlocks.js("part.catalogue.filter(i => i.type === 'action').map(i => i.id.slice(8))")
    for name in [name for name in actions if name != "ascend"] * 2:
        unlocks.js(f"part.act('blatant_{name}'); tick(); run(10); 1")
    unlocks.js("run(300); 1")
    unlocks.check()
    assert unlocks.act("ascend")


def test_survives_a_wipe_that_builds_the_minigames_again(unlocks):
    unlocks.js(f"want({ALL_ON}); Game.HardReset(2); tick(); run(5); 1")
    assert unlocks.js("part.unavailable().blatant_garden_fast") == "The garden opens when your farms reach level 1."
    assert unlocks.js("part.act('blatant_levels_1')")
    unlocks.js("tick(); run(40); tick(); window.M = Game.Objects['Wizard tower'].minigame; 1")
    assert unlocks.js("!M.spellsById[0].fail && M.getSpellCost(M.spellsById[0]) === 0")
    assert unlocks.js("Object.values(Game.Objects.Farm.minigame.plants).every(plant => plant.immortal)")
    unlocks.js("part.stop(); 1")
    assert unlocks.js("typeof M.spellsById[0].fail === 'function' && M.getSpellCost(M.spellsById[0]) > 0")


def test_says_why_something_is_unavailable(unlocks):
    assert unlocks.js("part.unavailable()") == {"blatant_slots": "You have no permanent slots yet."}
    unlocks.js("Game.Objects.Farm.level = 0; 1")
    reasons = unlocks.js("part.unavailable()")
    assert {why for name, why in reasons.items() if "garden" in name and "upgrades" not in name} == {"The garden opens when your farms reach level 1."}
    assert not unlocks.js("part.act('blatant_garden_seeds')")
    unlocks.js("Game.Objects.Farm.level = 1; Game.Objects.Farm.minigameLoaded = false; Game.Objects.Farm.minigameLoading = true; 1")
    assert unlocks.js("part.unavailable().blatant_garden_seeds") == "The garden is still loading."
    unlocks.js("Game.Objects.Farm.minigameLoaded = true; Game.Objects.Farm.minigameLoading = false; Game.ascensionMode = 1; 1")
    assert unlocks.js("part.unavailable().blatant_swaps_full") == "Minigames are closed in Born again mode."
    assert unlocks.js("part.unavailable().blatant_jump_mid").startswith("Not in Born again mode")
    unlocks.js("Game.ascensionMode = 0; Game.OnAscend = 1; 1")
    assert unlocks.js("part.unavailable().blatant_buildings_100") == "Come back from ascending first."
    assert not unlocks.js("part.act('blatant_buildings_100')") and unlocks.js("part.act('blatant_chips_add')")
    unlocks.js("Game.OnAscend = 0; 1")


def test_a_broken_game_function_stops_nothing_else(unlocks):
    unlocks.js(f"""window.M = Game.Objects['Wizard tower'].minigame; window.swapped = [Game.forceUnslotGod, M.spells['hand of fate']];
        Game.Objects.Temple.minigame.slotGod(Game.Objects.Temple.minigame.gods.ruin, 1); M.magic = 0;
        Game.forceUnslotGod = null; delete M.spells['hand of fate']; want({ALL_ON}); tick(); 1""")
    assert unlocks.js("M.magic === M.magicM") and unlocks.js("Game.season") == "easter"
    assert unlocks.js("errors.length") > 0
    unlocks.js("[Game.forceUnslotGod, M.spells['hand of fate']] = swapped; errors.length = 0; 1")


# ---- Upgrades and buildings


def test_upgrade_groups_cover_everything_once(unlocks):
    """Every group by itself, and together exactly what the button for all of them gives."""
    names = ("normal", "kittens", "research", "seasonal", "eggs", "santa", "dragon", "rare", "fortunes")
    got, bought = [], f"{UPGRADES}.filter(u => u.bought).map(u => u.id)"
    already = set(unlocks.js(bought))
    for name in names:
        unlocks.start()
        assert unlocks.js(f"part.act('blatant_upgrades_{name}')")
        got.append(set(unlocks.js(bought)) - already)
        assert got[-1] and unlocks.js("Game.UpgradesOwned") == unlocks.js(f"{UPGRADES}.filter(u => u.bought && Game.CountsAsUpgradeOwned(u.pool)).length")
    assert sum(map(len, got)) == len(set.union(*got))
    unlocks.start()
    assert unlocks.act("upgrades_all")
    assert unlocks.js(f"{UPGRADES}.filter(u => ['', 'cookie', 'tech'].includes(u.pool)).every(u => u.bought && u.unlocked)")
    assert not unlocks.js(f"{UPGRADES}.some(u => ['prestige', 'debug'].includes(u.pool) && u.bought)")
    assert set.union(*got) == set(unlocks.js(bought)) - already - set(unlocks.js(f"{UPGRADES}.filter(u => u.pool === 'toggle').map(u => u.id)"))
    unlocks.js("notes.length = 0; part.act('blatant_upgrades_all'); 1")
    assert unlocks.js("notes") == ["You already had all of these."]


def test_research_ends_and_wakes_the_grandmas_only_when_asked(unlocks):
    assert unlocks.act("upgrades_normal") and unlocks.js("Game.elderWrath") == 0
    assert unlocks.act("upgrades_research")
    assert unlocks.js("Game.elderWrath") == 3 and unlocks.js("Game.nextResearch") == 0


@pytest.mark.parametrize("goal", [100, 300, 600])
def test_sets_every_building_up_or_down(unlocks, goal):
    unlocks.js("Game.cookies = 1e99; Game.Objects.Grandma.buyFree(400); Game.cookies = 1e12; 1")
    assert unlocks.act(f"buildings_{goal}")
    assert unlocks.js(f"{BUILDINGS}.every(me => me.amount === {goal} && me.highest >= {goal})")
    assert unlocks.js("Game.BuildingsOwned") == goal * unlocks.js("Game.ObjectsN")
    assert 0 <= unlocks.js("Game.cookies") - 1e12 < unlocks.js("Game.cookiesPs * 10 + 1e12")
    assert unlocks.js("Game.HasUnlocked('Forwards from grandma') && Game.HasAchiev('Centennial')")


def test_levels_are_free_and_never_go_down(unlocks):
    unlocks.js("Game.lumps = 3; Game.Objects.Farm.levelUp(true); Game.Objects.Farm.levelUp(true); 1")
    assert unlocks.act("levels_1") and unlocks.js("Game.Objects.Farm.level") == 3
    assert unlocks.act("levels_more") and unlocks.js(f"{BUILDINGS}.map(me => me.level).join()") == "2,2,4" + ",2" * 17
    assert unlocks.act("levels_10") and unlocks.js(f"{BUILDINGS}.every(me => me.level === 10 && Game.HasAchiev(me.levelAchiev10.name))")
    assert unlocks.js("Game.lumps") == 3


# ---- Ascension


@pytest.mark.parametrize("amount, number", [("thousand", 1e3), ("billion", 1e9), ("plenty", 1e17)])
def test_adds_chips_and_prestige_that_last(unlocks, amount, number):
    unlocks.js(f"want({{ blatant_chips_amount: '{amount}' }}); 1")
    chips, prestige = unlocks.js("Game.heavenlyChips"), unlocks.js("Game.prestige")
    assert unlocks.act("chips_add")
    assert unlocks.js("Game.heavenlyChips") == chips + number and unlocks.js("Game.prestige") == prestige
    assert unlocks.act("prestige_add")
    more = min(number, 1e15 - prestige)  # beyond that the game's own sums give NaN
    assert unlocks.js("Game.prestige") == pytest.approx(prestige + more, rel=1e-12, abs=0)
    assert unlocks.js("Game.heavenlyChips") == pytest.approx(chips + number + more, rel=1e-12)
    assert unlocks.js("Game.gainedPrestige") == 0
    if amount == "plenty":
        assert not unlocks.js("notes.length = 0, part.act('blatant_prestige_add')")
        assert unlocks.js("notes") == ["That's as much prestige as the game can count."]


def test_every_heavenly_upgrade_leaves_the_veil_down(unlocks):
    assert unlocks.act("heavenly_all")
    assert unlocks.js(f"{UPGRADES}.filter(u => u.pool === 'prestige').every(u => u.bought)")
    veiled = "!!(Game.Has('Shimmering veil [off]') || !Game.Has('Shimmering veil [on]'))"  # the way main.js asks
    assert not unlocks.js(veiled) and unlocks.js("Game.HasUnlocked('Shimmering veil [off]')")
    assert unlocks.act("ascend") and not unlocks.js(veiled)
    unlocks.js("Game.cookies = 1e40; Game.Upgrades['Shimmering veil [off]'].buy(); 1")
    assert unlocks.js(veiled)
    assert unlocks.act("ascend") and unlocks.js(veiled)  # the player put this one up


def test_the_free_buildings_of_the_starter_kits_count_at_once(unlocks):
    """The game asks more than it will after the next start otherwise, and the bot can't know that from the save."""
    prices = "[Game.Objects.Cursor.getPrice(), Game.Objects.Grandma.getPrice()]"
    unlocks.js("Game.Objects.Cursor.getFree(40); Game.Objects.Grandma.getFree(30); Game.Objects.Cursor.free = Game.Objects.Grandma.free = 0; 1")
    before = unlocks.js(prices)
    assert unlocks.act("heavenly_all")
    now = unlocks.js(prices)
    unlocks.js("Game.LoadSave(Game.WriteSave(1), true); 1")
    assert now == unlocks.js(prices) and now[0] < before[0] / 4 and now[1] < before[1] / 1.9


def test_permanent_slots_get_the_best_and_the_next_run_has_them(unlocks):
    unlocks.js("part.act('blatant_heavenly_all'); 1")
    assert unlocks.js("notes.length = 0, part.act('blatant_slots')") is False
    assert unlocks.js("notes") == ["Get some upgrades first. The slots hold ones you own."]
    unlocks.js("part.act('blatant_upgrades_all'); part.act('blatant_achievements_normal'); part.act('blatant_buildings_300'); 1")
    before = unlocks.js("Game.UpgradesOwned")
    assert unlocks.act("slots") and unlocks.js("Game.UpgradesOwned") == before
    slots = unlocks.js("Game.permanentUpgrades.map(id => Game.UpgradesById[id].name)")
    assert len(set(slots)) == 5 and "Kitten strategists" in slots
    assert unlocks.js("Game.permanentUpgrades.every(id => Game.UpgradesById[id].kitten)")  # with lots of milk nothing beats them
    assert unlocks.act("ascend")
    assert unlocks.js(f"{json.dumps(slots)}.every(name => Game.Has(name))")


@pytest.mark.parametrize("version", ["2.053", "2.058"])
@pytest.mark.parametrize("where", ["playing", "animation", "heaven"])
def test_ascends_and_comes_back_at_once(unlocks, version, where):
    """In 2.058 cookies can't be earned or spent while ascending."""
    if version == "2.058":
        unlocks.js("""window.originals = {}; for (const name of ['Earn', 'Spend', 'Dissolve']) {
            const old = originals[name] = Game[name]; Game[name] = n => { if (!Game.OnAscend) old(n); }; } 1""")
    try:
        unlocks.js("Game.cookiesEarned = Game.cookies = 1e30; Game.Upgrades['Chocolate egg'].earn(); 1")
        unlocks.js({"playing": "1", "animation": "Game.Ascend(1); run(20); 1", "heaven": "Game.Ascend(1); run(200); 1"}[where])
        resets, baked = unlocks.js("Game.resets"), unlocks.js("Game.cookiesReset + Game.cookiesEarned")
        assert unlocks.js("part.act('blatant_ascend')")
        assert unlocks.js("[Game.OnAscend, Game.AscendTimer, Game.ReincarnateTimer, Game.cookies, Game.BuildingsOwned, Game.cssClasses.filter(c => /ascend|reincarnat/.test(c)).length]") == [0] * 6
        assert unlocks.js("Game.resets") == resets + 1 and unlocks.js("Game.cookiesReset") == pytest.approx(baked)
        assert unlocks.js("Game.prestige") == pytest.approx(1e6, rel=0.02) and unlocks.js("Game.heavenlyChips") == unlocks.js("Game.prestige")
        assert unlocks.js("Game.HasAchiev('Rebirth')") and unlocks.js("Game.Objects.Farm.level") == 1
        unlocks.js("run(100); 1")
        unlocks.check()
    finally:
        unlocks.js("Object.assign(Game, window.originals || {}); 1")


def test_chips_and_slots_work_in_heaven(unlocks):
    unlocks.js("part.act('blatant_upgrades_normal'); Game.Ascend(1); run(200); 1")
    assert unlocks.js("Game.OnAscend") == 1
    for name in ("chips_add", "prestige_add", "heavenly_all", "slots"):
        assert unlocks.js(f"part.act('blatant_{name}')"), name
    assert unlocks.js("Game.permanentUpgrades.every(id => id >= 0)")
    unlocks.js("run(30); 1")
    assert unlocks.act("ascend")


# ---- Dragon, Santa and seasons


def test_dragon_and_santa(unlocks):
    owned = unlocks.js("Game.BuildingsOwned")
    assert unlocks.act("dragon")
    assert unlocks.js("Game.dragonLevel === Game.dragonLevels.length - 1 && Game.HasAchiev('Here be dragon') && Game.HasUnlocked('Dragon cookie')")
    assert unlocks.js("Game.BuildingsOwned") == owned
    assert unlocks.act("santa")
    assert unlocks.js("Game.santaLevel === Game.santaLevels.length - 1 && Game.HasAchiev('All hail Santa') && Game.santaDrops.every(Game.HasUnlocked)")
    unlocks.js("run(2); 1")
    assert unlocks.js("Game.specialTabs") == ["santa", "dragon"]


AURAS = "[Game.dragonAura, Game.dragonAura2]"


def test_auras_are_held_and_put_back(unlocks):
    unlocks.js("Game.dragonLevel = 27; Game.dragonAura = 1; Game.dragonAura2 = 2; run(1); 1")
    cps = unlocks.js("Game.unbuffedCps")
    unlocks.js("want({ blatant_aura_first: 'Radiant Appetite' }); run(1); 1")
    assert unlocks.js(AURAS) == [15, 2] and unlocks.js("Game.unbuffedCps") == pytest.approx(cps * 2, rel=0.1)
    unlocks.js("want({ blatant_aura_first: 'Dragon Guts', blatant_aura_second: 'Dragon God' }); 1")
    assert unlocks.js(AURAS) == [21, 8]
    unlocks.js("want({ blatant_aura_first: 'Dragon Guts', blatant_aura_second: 'Dragon Guts' }); 1")
    assert unlocks.js(AURAS) == [21, 2]
    unlocks.js("want({}); 1")
    assert unlocks.js(AURAS) == [1, 2]


def test_what_is_picked_in_the_game_stays(unlocks):
    """Otherwise the player's own choice would bounce back, and the autopilot would buy the same season over and over."""
    unlocks.js("Game.Upgrades['Season switcher'].earn(); want({ blatant_aura_first: 'Dragon Guts', blatant_season: 'halloween' }); 1")
    unlocks.js("Game.cookies = 1e30; Game.dragonAura = 5; Game.Upgrades['Bunny biscuit'].buy(); tick(); run(5); tick(); 1")
    look = "[Game.dragonAura, Game.season, Game.seasonUses]"
    assert unlocks.js(look) == [5, "easter", 1]
    unlocks.js("want({ blatant_aura_first: 'Dragon Guts', blatant_season: 'halloween', blatant_garden_fast: true }); 1")
    assert unlocks.js(look) == [5, "easter", 1]
    unlocks.js("want({ blatant_aura_first: 'Dragon God', blatant_season: 'fools' }); 1")
    assert unlocks.js(look) == [8, "fools", 1]
    unlocks.js("part.stop(); 1")
    assert unlocks.js(look) == [5, "easter", 1]


def test_going_back_within_a_run_forgets_nothing(unlocks):
    """Like the combo practice does: the same game, loaded as it was a while ago."""
    unlocks.js("Game.dragonAura = 3; window.M = Game.Objects.Temple.minigame; M.slotGod(M.gods.ruin, 0); 1")
    before = unlocks.js("Game.WriteSave(1)")
    unlocks.js("want({ blatant_aura_first: 'Dragon God', blatant_season: 'fools', blatant_god_diamond: 'labor' }); 1")
    look = "[Game.dragonAura, Game.season, M.slot[0]]"
    held, during = unlocks.js(look), unlocks.js("Game.WriteSave(1)")
    for save in (during, before, during):
        unlocks.load(save)
        unlocks.js("tick(); 1")
        assert unlocks.js(look) == held == [8, "fools", 6]
    unlocks.js("part.stop(); 1")
    assert unlocks.js(look) == [3, "christmas", 2]


def test_nothing_from_a_copy_gets_into_another_save(unlocks):
    """The copy was given up while things were held. The real save must keep its own, even if it looks alike."""
    unlocks.js("Game.dragonAura = 15; Game.season = 'easter'; Game.seasonT = 9999; window.M = Game.Objects.Temple.minigame; M.slotGod(M.gods.mother, 0); 1")
    real = unlocks.js("Game.WriteSave(1)")
    for ending in ("part.stop()", "tick(); part.stop()", "want({}); part.stop()"):
        unlocks.start()
        unlocks.js("want({ blatant_aura_first: 'Radiant Appetite', blatant_season: 'easter', blatant_god_diamond: 'mother' }); 1")
        unlocks.load(real)
        unlocks.js("copy = false; 1")
        unlocks.js(f"{ending}; 1")
        assert unlocks.js("[Game.dragonAura, Game.season, Game.Objects.Temple.minigame.slot[0]]") == [15, "easter", 8], ending
        assert unlocks.js("Game.seasonT") <= 9999
        unlocks.js("want({}); 1")


@pytest.mark.parametrize("season", ["christmas", "easter", "halloween", "valentines", "fools", "none"])
def test_any_season_for_free_and_back_again(unlocks, season):
    unlocks.js("Game.baseSeason = ''; Game.season = 'valentines'; Game.seasonT = 5000; Game.Upgrades['Lovesick biscuit'].bought = Game.Upgrades['Lovesick biscuit'].unlocked = 1; 1")
    look = "[Game.season, Game.seasonT, Game.seasonUses, Object.values(Game.seasons).map(s => [s.triggerUpgrade.unlocked, s.triggerUpgrade.bought].join()).join(' ')]"
    own, bank = unlocks.js(look), unlocks.js("Game.cookies")
    try:
        unlocks.js(f"want({{ blatant_season: '{season}' }}); 1")
        wanted = "" if season == "none" else season
        assert unlocks.js("Game.season") == wanted and unlocks.js("Game.cookies") == bank and unlocks.js("Game.seasonUses") == own[2]
        unlocks.js("Game.seasonT = Math.min(Game.seasonT, 3); tick(); run(10); 1")  # it never runs out
        assert unlocks.js("Game.season") == wanted
        assert unlocks.js("Object.values(Game.seasons).filter(s => s.triggerUpgrade.unlocked).length") <= 2
        unlocks.js("run(30); 1")
        unlocks.js("want({}); 1")
        assert unlocks.js(look) == own
    finally:
        unlocks.js("part.stop(); Game.baseSeason = 'christmas'; 1")


def test_a_season_and_auras_last_through_an_ascension(unlocks):
    unlocks.js("want({ blatant_season: 'halloween', blatant_aura_first: 'Dragon God' }); part.act('blatant_ascend'); 1")
    assert unlocks.js("[Game.season === Game.baseSeason, Game.dragonAura]") == [True, 0]
    unlocks.js("tick(); run(20); tick(); 1")
    assert unlocks.js("[Game.season, Game.dragonAura]") == ["halloween", 8]
    unlocks.js("part.stop(); 1")
    assert unlocks.js("[Game.season === Game.baseSeason, Game.dragonAura]") == [True, 0]


# ---- Achievements


def test_achievements_come_in_two_sorts(unlocks):
    won = "Object.values(Game.AchievementsById).filter(a => a.won && a.pool === '%s').length"
    shadow = unlocks.js(won % "shadow")
    assert unlocks.act("achievements_normal")
    assert unlocks.js("Object.values(Game.AchievementsById).filter(a => a.pool === 'normal').every(a => a.won)")
    assert unlocks.js("Game.AchievementsOwned") == unlocks.js(won % "normal") and unlocks.js(won % "shadow") <= shadow + 1
    assert unlocks.act("achievements_shadow")
    assert unlocks.js("Object.values(Game.AchievementsById).every(a => a.won || a.pool === 'dungeon')")


def test_the_vault_hears_about_the_cheating(unlocks):
    """It keeps the achievements of a cheated save away from Steam, so it has to know in time, but not without a reason."""
    unlocks.js("want({ blatant_chips_amount: 'plenty', blatant_garden_plant: 'everdaisy' }); tick(); 1")
    assert unlocks.js("told") == []
    unlocks.js("""window.asked = 0; const win = Game.Win; Game.Win = what => { asked = asked || told.length; win(what); };
        part.act('blatant_achievements_shadow'); Game.Win = win; part.stop(); part.stop(); 1""")
    assert unlocks.js("asked") == 1 and unlocks.js("told") == [True, False]
    for choice in ("blatant_fate_peek: true", "blatant_season: 'none'"):
        assert unlocks.js(f"told.length = 0, want({{ {choice} }}), told") == [True]
    unlocks.js("part.stop(); window.alone = makeUnlocks(() => {}, null); alone.apply({}); alone.act('blatant_dragon'); alone.stop(); 1")
    assert unlocks.js("Game.dragonLevel") == 27


# ---- Garden

GARDEN = "window.M = Game.Objects.Farm.minigame; window.tiles = () => [].concat(...M.plot).filter(t => t[0] > 0); 1"


def test_garden_grows_at_once_and_never_dies(unlocks):
    assert unlocks.act("levels_10") and unlocks.act("garden_seeds")
    unlocks.js(GARDEN)
    assert unlocks.js("M.plantsUnlockedN === M.plantsN && Game.HasAchiev('Keeper of the conservatory')")
    unlocks.js("""want({ blatant_garden_grow: true, blatant_garden_immortal: true });
        M.plantsById.forEach((plant, i) => { M.plot[Math.floor(i / 6)][i % 6] = [plant.id + 1, 0]; }); tick(); 1""")
    planted = unlocks.js("M.plantsN")
    assert unlocks.js("tiles().filter(t => t[1] >= M.plantsById[t[0] - 1].mature).length") == planted
    unlocks.js("for (let i = 0; i < 300; i++) { M.nextStep = 0; run(1); tick(); } 1")
    assert unlocks.js("M.plantsById.every(plant => tiles().some(t => t[0] === plant.id + 1))")
    unlocks.js("want({}); for (let i = 0; i < 300; i++) { M.nextStep = 0; run(1); } 1")
    assert not unlocks.js("M.plantsById.every(plant => tiles().some(t => t[0] === plant.id + 1))")  # mortal again
    unlocks.check()


def test_garden_without_waiting(unlocks):
    unlocks.js(GARDEN)
    unlocks.js("Game.cookies = 1e99; Game.Objects.Farm.buyFree(300); Game.cookies = 1e12; want({ blatant_garden_fast: true }); 1")
    for soil in (1, 2, 3, 4, 0):  # the game itself makes you wait ten minutes in between
        unlocks.js(f"tick(); document.getElementById('gardenSoil-{soil}').click(); 1")
        assert unlocks.js("M.soil") == soil
    assert unlocks.js("tick(), M.nextStep - Date.now()") <= 1000
    unlocks.js("want({}); M.nextStep = 0; run(1); 1")
    assert unlocks.js("M.nextStep - Date.now()") > 200_000


@pytest.mark.parametrize("plant, level", [("bakerWheat", 1), ("queenbeetLump", 10), ("everdaisy", 9)])
def test_fills_the_open_plot(unlocks, plant, level):
    unlocks.js(GARDEN + f"; Game.Objects.Farm.level = {level}; want({{ blatant_garden_plant: '{plant}' }}); 1")
    lumps = unlocks.js("Game.lumps")
    assert unlocks.act("garden_fill")
    assert unlocks.js("tiles().length") == (4 if level == 1 else 36)
    assert unlocks.js(f"tiles().every(t => t[0] === M.plants.{plant}.id + 1 && t[1] >= M.plants.{plant}.mature)")
    if plant == "queenbeetLump":
        unlocks.js("M.harvestAll(); 1")
        assert unlocks.js("Game.lumps") == lumps + 36


def test_every_plant_on_offer_exists(unlocks):
    unlocks.js(GARDEN)
    offered = unlocks.js("part.catalogue.find(i => i.id === 'blatant_garden_plant').options.map(o => o.value)")
    assert offered == unlocks.js("Object.keys(M.plants)")


# ---- Grimoire

GRIMOIRE = """window.M = Game.Objects['Wizard tower'].minigame; window.hand = M.spells['hand of fate'];
    window.cast = name => { Game.killShimmers(); M.magic = Math.max(M.magic, M.magicM); return M.castSpell(M.spells[name]); };
    window.shown = () => [...document.querySelectorAll('#grimoireContent > div:last-child span')]
        .map(s => [s.textContent.replace(/^\\d+\\. /, ''), s.querySelector('b').style.color === 'rgb(255, 136, 136)']); 1"""


def test_spells_are_free_full_and_safe(unlocks):
    unlocks.js(GRIMOIRE)
    unlocks.js("M.magic = 1; want({ blatant_magic_full: true }); 1")
    assert unlocks.js("M.magic === M.magicM")
    unlocks.js("want({ blatant_magic_free: true }); M.magic = 0; 1")
    assert unlocks.js("Object.values(M.spells).every(s => M.getSpellCost(s) === 0)")
    assert unlocks.js("M.castSpell(M.spells['haggler\\'s charm']) && M.magic === 0")
    failed = """(() => { let n = 0; for (const s of Object.values(M.spells)) if (s.fail) { const old = s.fail; s.fail = function () { n++; return old.call(this); }; s.fail.old = old; }
        for (let i = 0; i < 200; i++) { Game.seed = Game.makeSeed(); cast('hand of fate'); M.castSpell(hand, { failChanceMax: 0.5, passthrough: true }); }
        for (const s of Object.values(M.spells)) if (s.fail) s.fail = s.fail.old; Game.killShimmers(); return n; })()"""
    assert unlocks.js(failed) > 50
    unlocks.js("want({ blatant_magic_safe: true }); 1")
    assert unlocks.js(failed) == 0 and "backfire" not in unlocks.js("M.spellTooltip(hand.id)()").lower().replace("likely to backfire", "")
    unlocks.js("want({}); 1")
    assert unlocks.js(failed) > 5 and unlocks.js("M.getSpellCost(hand)") > 0


@pytest.mark.parametrize("season", ["", "christmas", "easter", "halloween", "valentines", "fools"])
@pytest.mark.parametrize("version", ["2.053", "2.058"])
def test_shows_the_fates_that_really_come(unlocks, season, version):
    """Cast ten times for real and compare. In 2.058 two more seasons roll the dice for a picture."""
    unlocks.js(GRIMOIRE)
    if version == "2.058":
        unlocks.js("""window.golden = Game.shimmerTypes.golden; window.plain = golden.initFunc;
            golden.initFunc = function (me) { if (['halloween', 'fools'].includes(Game.season)) Math.random(); return plain.call(this, me); }; 1""")
    try:
        for trouble in ("1", "Game.gainBuff('magic inept', 600, 5)", "Game.gainBuff('dragonflight', 600, 1111)", "Game.BuildingsOwned = 5", "more.blatant_magic_safe = true"):
            told, real, before = unlocks.js(f"""(() => {{
                const more = {{ blatant_fate_peek: true }};
                Game.killBuffs(); Game.killShimmers(); Game.season = '{season}'; Game.seed = Game.makeSeed(); {trouble};
                const state = () => JSON.stringify([Game.shimmers.length, M.spellsCastTotal, M.magic, Game.cookies, Game.chimeType, Game.shimmerTypes.golden.n, Object.keys(Game.buffs)]);
                const before = state(); want(more); tick(); const same = before === state(), told = shown(), real = [];
                const names = {{ 'multiply cookies': 'Lucky', 'blood frenzy': 'Elder frenzy', 'ruin cookies': 'Ruin', 'free sugar lump': 'Sugar lump', 'cookie storm drop': 'Storm drop', 'blab': 'Nothing' }};
                for (let i = 0; i < 10; i++) {{ cast('hand of fate'); const it = Game.shimmers[0]; real.push([names[it.force] || it.force[0].toUpperCase() + it.force.slice(1), it.wrath === 1]); }}
                Game.killShimmers(); return [told, real, same];
            }})()""")
            assert before and len(told) == 10 and told == real
    finally:
        unlocks.js("if (window.plain) { golden.initFunc = plain; window.plain = null; } Game.killBuffs(); 1")
    assert unlocks.js("Game.shimmer.prototype.pop && Math.random() !== Math.random()")


def test_the_list_of_fates_moves_along(unlocks):
    unlocks.js(GRIMOIRE + "; want({ blatant_fate_peek: true }); 1")
    before = unlocks.js("shown()")
    unlocks.js("cast('hand of fate'); Game.killShimmers(); tick(); 1")
    assert unlocks.js("shown()")[:9] == before[1:]
    unlocks.js("want({}); 1")
    assert unlocks.js("shown()") == []


# ---- Stock market

MARKET = "window.M = Game.Objects.Bank.minigame; window.good = M.goodsById[3]; run(20); 1"


def test_market_trends_and_prices(unlocks):
    unlocks.js(MARKET)
    plain = unlocks.js("extras()")
    unlocks.js("good.mode = 3; good.dur = 40; M.goodsById[4].mode = 5; M.goodsById[4].dur = 600; want({ blatant_market_peek: true }); 1")
    assert unlocks.js("good.l.lastChild.textContent") == "fast rise for 40 minrests at $40"
    assert unlocks.js("M.goodsById[4].l.lastChild.textContent") == "chaotic for 10 hrests at $50"
    unlocks.js("good.mode = 4; tick(); 1")
    assert unlocks.js("good.l.lastChild.textContent").startswith("fast fall")
    unlocks.js("want({}); 1")
    assert unlocks.js("extras()") == plain
    for name, price in (("low", 1), ("high", 1000)):
        assert unlocks.js(f"part.act('blatant_market_{name}')") and unlocks.js(f"M.goodsById.every(good => good.val === {price})")
        unlocks.js("run(10); for (let i = 0; i < 100; i++) M.tick(); 1")
        unlocks.check()


def test_market_without_fees(unlocks):
    unlocks.js(MARKET)
    pay = """(() => { good.val = 50; good.last = 0; good.stock = 0; Game.cookiesPsRawHighest = 1e6; Game.cookies = 1e12; M.brokers = 0;
        const text = M.tradeTooltip(3, 10)(), done = M.buyGood(3, 10); return [done, Math.round(1e12 - Game.cookies), M.brokers, /overhead/.test(text), good.stock]; })()"""
    assert unlocks.js(pay) == [True, 6e8, 0, True, 10]
    unlocks.js("want({ blatant_market_fees: true }); 1")
    assert unlocks.js(pay) == [True, 5e8, 0, False, 10]
    unlocks.js("want({}); 1")
    assert unlocks.js(pay) == [True, 6e8, 0, True, 10]


def test_brokers_office_and_warehouses(unlocks):
    assert unlocks.act("buildings_600") and unlocks.act("levels_10")
    unlocks.js(MARKET)
    assert unlocks.act("market_brokers") and unlocks.js("M.brokers === M.getMaxBrokers() && M.brokers") == 70
    assert unlocks.act("market_office") and unlocks.js("M.officeLevel === M.offices.length - 1 && Game.HasAchiev('Pyramid scheme')")
    unlocks.js("good.val = 77; good.last = 2; Game.cookies = 0; 1")
    assert unlocks.js("part.act('blatant_market_full')")
    assert unlocks.js("M.goodsById.every(good => good.stock === M.getGoodMaxStock(good)) && good.val") == 77
    assert unlocks.js("[Game.cookies, M.profit, Game.HasAchiev('Full warehouses'), Game.HasAchiev('No nobility in poverty')]") == [0, 0, 1, 1]
    assert unlocks.js("M.sellGood(3, 10000) && Game.cookies > 0")
    unlocks.check()


# ---- Pantheon

PANTHEON = """window.M = Game.Objects.Temple.minigame;
    window.slots = () => [0, 1, 2].map(n => { const god = M.godsById[M.slot[n]]; return god ? Object.keys(M.gods).find(key => M.gods[key] === god) : ''; });
    // Whether what is drawn in the slots, and what each spirit thinks, agrees with the list
    window.agree = () => [0, 1, 2].every(n => { const div = document.querySelector('#templeSlot' + n + ' [id^=templeGod]:not([id*=Drag])');
        return (div ? div.id : '') === (M.slot[n] === -1 ? '' : 'templeGod' + M.slot[n]); }) && M.godsById.every(god => Number(god.slot) === M.slot.indexOf(god.id));
    window.drop = (key, slot) => { M.dragGod(M.gods[key]); M.slotHovered = slot === -1 ? -1 : String(slot); M.dropGod(); M.slotHovered = -1; }; 1"""


def test_swaps_stay_full(unlocks):
    unlocks.js(PANTHEON + "; M.swaps = 0; want({ blatant_swaps_full: true }); 1")
    assert unlocks.js("M.swaps") == 3
    unlocks.js("drop('mother', 0); drop('ruin', 1); drop('order', 2); tick(); 1")
    assert unlocks.js("M.swaps") == 3 and unlocks.js("slots()") == ["mother", "ruin", "order"]


def test_any_spirit_in_any_slot_and_back(unlocks):
    unlocks.js(PANTHEON + "; M.swaps = 3; drop('ruin', 0); drop('labor', 1); M.swaps = 1; 1")
    steps = [
        ({"diamond": "mother"}, ["mother", "labor", ""]),
        ({"diamond": "labor"}, ["labor", "", ""]),
        ({"diamond": "labor", "jade": "ruin"}, ["labor", "", "ruin"]),
        ({"ruby": "ruin"}, ["", "ruin", ""]),
        ({"diamond": "scorn", "ruby": "scorn", "jade": "ages"}, ["scorn", "", "ages"]),
        ({"diamond": "none", "ruby": "none"}, ["", "", ""]),
        ({"jade": "ruin"}, ["", "labor", "ruin"]),
        ({}, ["ruin", "labor", ""]),
    ]
    for wish, slots in steps:
        unlocks.js(f"want({json.dumps({'blatant_god_' + slot: god for slot, god in wish.items()})}); tick(); 1")
        assert unlocks.js("slots()") == slots and unlocks.js("agree()"), wish
        assert unlocks.js("M.swaps") == 1 and unlocks.js("Object.keys(M.slot).length") == 3
    unlocks.check()


def test_spirits_the_player_moves_meanwhile_are_theirs(unlocks):
    unlocks.js(PANTHEON + "; M.swaps = 3; drop('ruin', 0); want({ blatant_god_diamond: 'mother', blatant_swaps_full: true }); 1")
    unlocks.js("drop('order', 1); tick(); 1")
    assert unlocks.js("slots()") == ["mother", "order", ""]
    unlocks.js("want({ blatant_god_diamond: 'mother', blatant_god_jade: 'scorn', blatant_swaps_full: true }); 1")
    assert unlocks.js("slots()") == ["mother", "order", "scorn"] and unlocks.js("agree()")
    unlocks.js("drop('ages', 0); tick(); tick(); 1")
    assert unlocks.js("slots()") == ["ages", "order", "scorn"] and unlocks.js("agree()")
    unlocks.js("part.stop(); 1")
    assert unlocks.js("slots()") == ["ages", "order", ""] and unlocks.js("agree()")


def test_stop_mends_the_slot_that_keeps_saves_from_loading(unlocks):
    """In 2.053, putting a spirit in the place of another breaks every later loading of a save, the vault's too."""
    unlocks.js(PANTHEON + "; M.swaps = 3; drop('ruin', 0); drop('mother', 0); 1")
    if unlocks.js("Object.keys(M.slot).length") == 4:
        with pytest.raises(RuntimeError):
            unlocks.load(unlocks.save)
        unlocks.js("M.reset(); M.swaps = 3; drop('ruin', 0); drop('mother', 0); 1")
    unlocks.js("part.stop(); 1")
    assert unlocks.js("Object.keys(M.slot).length") == 3 and unlocks.js("slots()") == ["mother", "", ""]
    unlocks.load(unlocks.save)


def test_every_spirit_on_offer_exists(unlocks):
    unlocks.js(PANTHEON)
    offered = unlocks.js("part.catalogue.find(i => i.id === 'blatant_god_ruby').options.map(o => o.value)")
    assert offered[0] == "own" and offered[-1] == "none" and offered[1:-1] == unlocks.js("Object.keys(M.gods)")


# ---- Jumping ahead


@pytest.mark.parametrize("stage, prestige, most, seeds", [("mid", 1e6, 420, 12), ("late", 2154434690032, 730, 34)])
def test_jumps_ahead_without_taking_anything_away(unlocks, stage, prestige, most, seeds):
    unlocks.js(f"part.act('blatant_dragon'); Game.lumps = 500; Game.Objects.You.level = 12; {BUILDINGS}[0].getFree(900); 1")
    shadow = "Object.values(Game.AchievementsById).filter(a => a.pool === 'shadow' && a.won).map(a => a.name)"
    before = unlocks.js(shadow)
    assert unlocks.act(f"jump_{stage}")
    assert unlocks.js("Game.prestige") == pytest.approx(prestige, rel=1e-9) and unlocks.js("Game.lumps") == 500
    assert unlocks.js(f"{BUILDINGS}.map(me => me.amount)")[:2] == [930, most - 10]
    assert unlocks.js("Game.Objects.You.level") == 12 and unlocks.js("Game.dragonLevel") == 27
    assert unlocks.js("Game.Objects.Farm.minigame.plantsUnlockedN") == seeds
    assert unlocks.js(shadow) == before  # no speed baking
    hours = unlocks.js("Game.cookies / Game.unbuffedCps / 3600")
    assert 0.05 < hours < 24, "the bank should be worth a sensible while of baking"
    left = unlocks.js(f"{UPGRADES}.filter(u => ['', 'cookie'].includes(u.pool) && !u.bought).length")
    assert left > 100 and unlocks.js("Game.elderWrath") == 0, "something should be left to do"
