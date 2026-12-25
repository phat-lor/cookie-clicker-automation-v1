"""Restore points, the sandbox and the cheats on the real game code, far away from the player's save."""

import json
import os
import random
import re
import time
from contextlib import contextmanager

import pytest
from real_game import BROWSER, RealGame, until
from steam_game import SteamGame, write_mod

from cookie_clicker_automation_v1 import install

CODE = "\n".join((install.FILES / name).read_text(encoding="utf-8") for name in ("vault.js", "blatant.js"))
SLOT = "localStorage.getItem('CookieClickerGame')"
MARK = "cookie clicker automation v1:cheated"  # in the part of a save that belongs to mods

# A bakery in the middle of the game, with a bit of everything.
BAKE = """
    for (const n of ['Legacy', 'Heavenly cookies', 'How to bake your dragon', 'Twin Gates of Transcendence', 'Starter kit',
        'Season switcher', 'Inspired checklist']) Game.Upgrades[n].earn();
    for (const me of Game.ObjectsById) if (me.id < 14) { me.amount = me.bought = me.highest = 120 - me.id * 6; me.totalCookies = 1e12; }
    Game.Objects.Cursor.free = 10;
    Game.BuildingsOwned = Game.ObjectsById.reduce((sum, me) => sum + me.amount, 0);
    Object.values(Game.UpgradesById).filter(u => (u.pool === '' || u.pool === 'cookie') && u.basePrice < 1e13).slice(0, 150).forEach(u => u.earn());
    Object.values(Game.AchievementsById).filter(a => a.pool === 'normal' && a.id % 3 === 0).forEach(a => { a.won = 1; });
    Object.assign(Game, { cookiesReset: 3e18, prestige: 144, heavenlyChips: 40, heavenlyChipsSpent: 104, resets: 2, lumps: 12, lumpsTotal: 40,
        lumpT: Date.now() - 18e6, lumpCurrentType: 1, cookies: 4.5e15, cookiesEarned: 9.7e16, handmadeCookies: 3e13, cookieClicks: 5321,
        goldenClicks: 88, startDate: Date.now() - 2592e5, fullDate: Date.now() - 5184e6, santaLevel: 5, dragonLevel: 6, dragonAura: 2,
        seasonT: 1e6, elderWrath: 2, vault: [22, 30], recalculateGains: 1 });
    for (const [name, level] of [['Farm', 3], ['Temple', 2], ['Wizard tower', 4], ['Bank', 2], ['Cursor', 5]]) Game.Objects[name].level = level;
    Game.bakeryNameSet('Mine');
    Game.LoadMinigames(); 1"""
FURNISH = """
    const [garden, temple, tower, bank] = ['Farm', 'Temple', 'Wizard tower', 'Bank'].map(name => Game.Objects[name].minigame);
    garden.unlockSeed(garden.plants.clover);
    Object.assign(garden, { harvests: 5, harvestsTotal: 77, soil: 1, nextSoil: Date.now() + 3e5, nextStep: Date.now() + 2e5 });
    garden.plot[2][3] = [2, 30];
    temple.slotGod(temple.gods.asceticism, 0);
    Object.assign(temple, { swaps: 1, swapT: Date.now() - 1e6 });
    Object.assign(tower, { magic: 7, spellsCast: 3, spellsCastTotal: 14 });
    Object.assign(bank, { officeLevel: 2, brokers: 4, profit: 1234 });
    bank.goodsById[0].stock = 17;
    for (const id of [0, 4]) Object.assign(Game.wrinklers[id], { phase: 2, close: 1, sucked: 5e13 });
    Game.gainBuff('sugar frenzy', 3000, 3); 1"""

HELPERS = r"""
window.notes = []; window.errors = [];
window.addEventListener('error', event => errors.push(event.message));
console.error = (...all) => errors.push(all.map(String).join(' '));  // both files write down here whatever they swallow
window.said = () => notes.splice(0).map(note => note.text);
window.tell = note => notes.push(note);
if (!window.vault) {
    window.vault = makeVault(tell);
    Game.registerMod('cookie clicker automation v1', { init: () => {}, save: () => vault.saveMark(), load: text => vault.loadMark(text) });
}
window.part = makeBlatant(tell, vault);
window.values = more => {
    const all = {};
    for (const item of part.catalogue) if ('default' in item) all[item.id] = item.default;
    for (const name in more) all['blatant_' + name] = more[name];
    return all;
};
window.want = more => part.apply(values(more));
window.act = name => part.act('blatant_' + name);
window.run = frames => { for (let n = 0; n < frames; n++) Game.Logic(); };  // the game's own frames, by hand
window.frames = seconds => run(seconds * Game.fps);
window.names = () => Object.keys(Game.buffs).sort();

// Every function that can be reached from the game, by where it is.
window.functions = () => {
    const found = new Map(), seen = new Set();
    const look = (thing, name, depth) => {
        if (!thing || seen.has(thing) || thing instanceof Node || depth > 5) return;
        seen.add(thing);
        for (const key of Object.keys(thing)) {
            const value = key === 'modHooks' ? 0 : thing[key];
            if (typeof value === 'function') { found.set(name + '.' + key, value); look(value.prototype, name + '.' + key + '.prototype', depth + 1); }
            else if (typeof value === 'object') look(value, name + '.' + key, depth + 1);
        }
    };
    look(Game, 'Game', 0);
    for (const name of ['setItem', 'removeItem', 'clear']) found.set('Storage.' + name, Storage.prototype[name]);
    found.set('Date.now', Date.now);
    found.set('getBounds', Game.l.getBounds);
    return found;
};
window.changedSince = before => {
    const now = functions();
    return [...new Set([...before.keys(), ...now.keys()])].filter(name => before.get(name) !== now.get(name));
};
window.hooks = () => Object.keys(Game.modHooks).filter(name => Game.modHooks[name].length > (name === 'reset'));  // one is the vault's
window.word = save => {  // what our mod has left in a save
    const data = b64_to_utf8(unescape(save).split('!END!')[0]).split('|')[9].split(';');
    return data.filter(one => one.startsWith('cookie clicker')).join();
};

// Everything about the game that is a number, a word or a yes, by where it is.
window.everything = () => {
    const found = {}, seen = new Set();
    const skip = /pics|toResize|modHooks|^Game\.(T|loopT|drawT|time|last\w+|accumulated\w+|Loader|Log|particles|textParticles|shimmersN|buffsI|note\w*|Notes\w*|tooltip|fps\w+|frameNumber|\w+Fps|Background|LeftBackground|\w*Sound|Ticker\w*|Milk$|prompt\w*|choice\w*)/;
    const look = (thing, name, depth) => {
        if (skip.test(name) || typeof thing === 'function') return;
        if (thing === null || typeof thing !== 'object') { if (thing) found[name] = String(thing); return; }
        if (seen.has(thing) || depth > 6 || thing instanceof Node || thing instanceof CanvasRenderingContext2D) return;
        seen.add(thing);
        for (const key of Object.keys(thing)) look(thing[key], name + '.' + key, depth + 1);
    };
    look(Game, 'Game', 0);
    for (const id of ['ascend', 'toggleBox', 'debug', 'shimmers', 'buffs']) found['#' + id] = l(id).children.length + l(id).className;
    found.looks = [...Game.l.classList].filter(name => name !== 'noAds').sort().join() + (Game.l.getAttribute('style') || '');
    return found;
};
1"""

# What 2.058 does differently in the places that matter here.
NEWER = """
for (const name of ['Earn', 'Spend', 'Dissolve']) {
    const old = Game[name];
    Game[name] = n => { if (!Game.OnAscend) old(n); };
}
const oldReset = Game.Reset, oldPop = Game.shimmer.prototype.pop;
Game.Reset = hard => {
    oldReset(hard);
    if (!hard) return;
    Object.assign(Game, { goldenClicks: 0, missedGoldenClicks: 0, AchievementsOwned: 0, resets: 0, fullDate: Date.now(), cookiesReset: 0,
        prestige: 0, gainedPrestige: 0, heavenlyChips: 0, heavenlyChipsSpent: 0, permanentUpgrades: [-1, -1, -1, -1, -1], ascensionMode: 0,
        lumps: -1, lumpsTotal: -1, lumpT: Date.now(), lumpRefill: 0, bakeryName: Game.GetBakeryName() });
    Game.bakeryNameRefresh();
};
Game.ImportSaveCode = save => { Game.Reset(1); return save ? Game.LoadSave(save) : false; };
Game.shimmer.prototype.pop = function (event) { if (this.popped) return; this.popped = true; oldPop.call(this, event); };
Game.hasBuff = name => Game.buffs[name] && Game.buffs[name].time > 0 ? Game.buffs[name] : 0;
Object.assign(Game, { baseFps: 30, realT: 0 }); 1"""

pytestmark = pytest.mark.skipif(not BROWSER, reason="needs Chromium or Chrome")


def in_a_block(game):
    """Run JavaScript in the page. Its constants are gone afterwards, so their names can be used again."""
    return lambda code: game.js("{" + code + "\n}")


class Bench:
    """The vault and the cheats in the real game, with the game's loop stopped unless a test wants it."""

    def __init__(self, newer=False):
        self.game = RealGame(0, "x")
        self.js = in_a_block(self.game)
        self.newer = newer
        self.js("Game.ClosePrompt(); " + BAKE)
        self.minigames()
        self.js(f"(() => {{ {FURNISH} }})(); Game.killShimmers(); run = n => {{ while (n--) Game.Logic(); }}; run(30); Game.WriteSave(); 1")
        self.save = self.js(SLOT)
        self.open()

    def minigames(self):
        until(lambda: self.js("['Farm', 'Temple', 'Wizard tower', 'Bank'].every(name => Game.isMinigameReady(Game.Objects[name]))"))

    def open(self):
        """Start the page again from the bakery's save."""
        self.js(f"localStorage.clear(); localStorage.setItem('CookieClickerGame', {json.dumps(self.save)}); 1")
        self.game.reload()
        self.minigames()
        self.js("window.loop = Game.Loop; Game.Loop = () => {}; Game.ClosePrompt(); 1")
        if self.newer:
            self.js(NEWER)
        self.js(f"{CODE}\n{HELPERS}")

    def fresh(self):
        """Back to the bakery as it was, without anything of ours."""
        self.js(f"""part.stop(); vault.leave(); vault.releaseSteam(false); clearInterval(window.host);
            Game.Reset(1); Game.LoadSave({json.dumps(self.save)}, true); Game.killShimmers(); run(2);
            for (const key of Object.keys(localStorage)) if (key !== 'CookieClickerGame') localStorage.removeItem(key);
            Game.WriteSave(); Game.CloseNotes();
            notes.length = errors.length = 0; 1""")

    def points(self):
        return self.js("vault.list()")

    @contextmanager
    def running(self):
        """With the game's own loop, and a host that gives the cheats their turns."""
        self.js("Game.Loop = loop; Game.time = Date.now(); Game.accumulatedDelay = 0; Game.Loop(); window.host = setInterval(() => part.tick(Date.now()), 40); 1")
        try:
            yield
        finally:
            self.js("clearInterval(host); Game.Loop = () => {}; 1")

    def speed_of(self, what, seconds=1.5):
        """How much something grows in a second."""
        start = self.js(f"[{what}, performance.now()]")
        time.sleep(seconds)
        end = self.js(f"[{what}, performance.now()]")
        return (end[0] - start[0]) / (end[1] - start[1]) * 1000


@pytest.fixture(scope="module", params=["2.053", "like 2.058"])
def both(request):
    bench = Bench(newer=request.param != "2.053")
    yield bench
    bench.game.close()


@pytest.fixture
def copy(both):
    """In the sandbox, with the real save as it was on the way in."""
    both.fresh()
    assert both.js("vault.enter()") and both.js("vault.sandboxed()")
    both.real = both.js(SLOT)
    yield both
    assert both.js("errors") == []


@pytest.fixture
def own(both):
    """In the player's own game."""
    both.fresh()
    yield both
    assert both.js("errors") == []


SPOIL = """
    Game.Earn(1e40);
    for (const me of Game.ObjectsById) { me.getFree(300); me.level = 12; }
    for (const u of Object.values(Game.Upgrades)) if (!['toggle', 'debug'].includes(u.pool)) u.earn();
    Game.SetAllAchievs(1);
    Object.assign(Game, { TickerClicks: 49, autoclickerDetected: 9000, elderWrath: 3, PARTY: 1, season: 'halloween',
        lumpCurrentType: 2, lumps: 5000, buyMode: -1, buyBulk: 100, cookiesd: Infinity, fortuneGC: 1 });
    Game.modSaveData.other = 'from the copy';
    Game.gainBuff('blood frenzy', 100, 666); Game.gainBuff('loan 1', 100, 1.5);
    for (let n = 0; n < 5; n++) new Game.shimmer('golden');
    for (const me of Game.wrinklers) Game.SpawnWrinkler(me);
    for (const row of Game.Objects.Farm.minigame.plot) for (const tile of row) tile.splice(0, 2, 4, 50);
    Game.prefs.fancy = Game.prefs.autosave = 0; Game.addClass('noFancy');
    Game.bakeryNameSet('Cheater'); Game.OpenSesame(); 1"""


# Restore points


def test_keeps_and_restores(own):
    first = own.js("vault.keep('First')")
    own.js("Game.Earn(1e20); Game.toSave = true; 1")
    second = own.js("vault.keep('Second')")
    assert own.js("Game.toSave"), "a save that was due must stay due"
    points = own.points()
    assert [p["id"] for p in points] == [second, first] and points[0]["cookies"] > 1e20 > points[1]["cookies"]
    assert set(points[0]) == {"id", "time", "label", "cookies", "cheated"} and not points[0]["cheated"]

    assert own.js(f"vault.restore('{first}')") is True
    assert own.js("Game.cookies") < 1e19
    assert [p["label"] for p in own.points()] == ["Before going back", "Second", "First"]
    assert own.js(f"Game.cookies < 1e19 && {SLOT} === Game.WriteSave(1)"), "it is saved at once"
    assert own.js(f"vault.restore('{own.points()[0]['id']}')") and own.js("Game.cookies") > 1e20


def test_holds_eight_and_never_drops_the_way_back(own):
    fair = own.js("vault.keep('Fair')")
    own.js("vault.cheating(true); vault.cheating(true); 1")  # for real
    for n in range(12):
        own.js(f"vault.keep('Try {n}')")
    points = own.points()
    assert len(points) == 8 and points[-1]["id"] == fair and not points[-1]["cheated"]
    assert [p["label"] for p in points[:3]] == ["Try 11 (cheated)", "Try 10 (cheated)", "Try 9 (cheated)"]


def test_automatic_points_go_before_the_players_own(own):
    mine = own.js("[vault.keep('Stored by you'), vault.keep('Kept by you')]")  # what the button calls them, now and in earlier versions
    for _ in range(9):
        own.js("vault.enter(); vault.leave(); 1")
    kept = [p["id"] for p in own.points()]
    assert len(kept) == 8 and set(mine) <= set(kept)


def test_the_point_that_is_restored_survives(own):
    oldest = own.js("vault.keep('Oldest')")
    own.js("for (let n = 0; n < 7; n++) vault.keep('Later'); 1")
    assert own.js(f"vault.restore('{oldest}')") and oldest in [p["id"] for p in own.points()]


@pytest.mark.parametrize("save", ["", "nonsense", "Mi4wNTM%3D%21END%21", "MXx8YXxifGM%3D%21END%21"])
def test_a_broken_point_changes_nothing(own, save):
    """2.058 empties the bakery before it reads an import, so the text has to be checked first."""
    bad = own.js("vault.keep('Bad')")
    own.js(f"""const key = Object.keys(localStorage).find(key => key.includes('vault')), all = JSON.parse(localStorage.getItem(key));
        all[0].save = {json.dumps(save)}; localStorage.setItem(key, JSON.stringify(all)); 1""")
    before = own.js("Game.WriteSave(2)")
    assert own.js(f"vault.restore('{bad}')") is False and own.js("vault.restore('no such point')") is False
    assert own.js("Game.WriteSave(2)") == before


def test_an_unreadable_vault_is_an_empty_one(own):
    own.js("vault.keep('One'); localStorage.setItem(Object.keys(localStorage).find(key => key.includes('vault')), '{broken'); 1")
    assert own.points() == [] and own.js("vault.keep('Two')") and len(own.points()) == 1


# The sandbox


def by_itself(bench):
    bench.js("Game.T = Game.fps * 120 - 1; run(3); 1")


def by_keys(bench):
    bench.js("window.dispatchEvent(Object.assign(new Event('keydown', { cancelable: true }), { ctrlKey: true, keyCode: 83 })); run(2); 1")


def by_exporting(bench):
    bench.js("Game.ExportSave(); 1")
    code = bench.js("l('textareaPrompt').value")
    assert code != bench.real and bench.js(f"Game.LoadSave({json.dumps(code)}) && Game.cookies > 1e39")
    bench.js("Game.ClosePrompt(); 1")


def by_importing(bench):
    code = bench.js("const name = Game.bakeryName; Game.bakeryNameSet('Imported'); const code = Game.WriteSave(1); Game.bakeryNameSet(name); code")
    assert bench.js(f"Game.ImportSaveCode({json.dumps(code)}) && Game.bakeryName") == "Imported"
    by_itself(bench)


def by_a_bad_import(bench):
    bench.js("Game.ImportSaveCode('nonsense'); 1")
    by_itself(bench)


def by_wiping(bench):
    bench.js("Game.HardReset(2); 1")
    assert bench.js("Game.BuildingsOwned") == 0
    by_itself(bench)


def by_ascending(bench):
    bench.js("Game.Ascend(1); Game.AscendTimer = Game.AscendDuration; run(2); 1")
    assert bench.js("Game.OnAscend")


def by_a_question(bench):
    bench.js("Game.HardReset(1); 1")
    assert bench.js("Game.promptOn")


def by_sleeping(bench):
    bench.js("Game.Timeout(); Game.Resume(); 1")
    assert bench.js("Game.cookies") > 1e39, "it wakes up on the copy"
    by_itself(bench)


def by_hand(bench):
    bench.js("""const other = 'anything'; localStorageSet(Game.SaveTo, other); localStorage.setItem(Game.SaveTo + 'Old', other);
        localStorage.removeItem(Game.SaveTo); localStorage.setItem('someone else', '1'); localStorage.clear(); 1""")
    assert bench.js("localStorage.getItem('someone else')") is None and bench.points(), "only the saves and the vault are locked"


WAYS = {
    "autosave": by_itself, "Ctrl+S": by_keys, "an export": by_exporting, "an import": by_importing, "a bad import": by_a_bad_import,
    "a wipe": by_wiping, "half an ascension": by_ascending, "an open question": by_a_question, "sleep mode": by_sleeping,
    "a script": by_hand, "nothing": lambda bench: None,
}


@pytest.mark.parametrize("way", WAYS)
def test_the_real_game_stays_and_comes_back(copy, way):
    copy.js(SPOIL)
    WAYS[way](copy)
    saves = "Object.keys(localStorage).filter(key => key.startsWith('CookieClickerGame'))"
    assert copy.js(SLOT) == copy.real and copy.js(saves) == ["CookieClickerGame"]

    assert copy.js("vault.leave()") and not copy.js("vault.sandboxed()")
    copy.js("run(3); 1")
    assert copy.js("[Game.bakeryName, Game.promptOn, Game.OnAscend, Game.AscendTimer, Game.ObjectsById.map(me => me.amount).join()]") == [
        "Mine", 0, 0, 0, ",".join(str(120 - n * 6) if n < 14 else "0" for n in range(20))]
    assert 9e16 < copy.js("Game.cookiesEarned") < 1e18
    by_keys(copy)
    assert copy.js(SLOT) != copy.real and ";Mine;" in copy.js(f"b64_to_utf8(unescape({SLOT}).split('!END!')[0])"), "saving works again"


def test_leaves_nothing_of_the_copy_behind(both):
    """After leaving, the game is the same as after a restart from that save."""
    both.open()
    before = both.js("window.before = functions(); before.size")
    assert before > 300 and both.js("vault.enter()")
    both.js(SPOIL + "; run(40); 1")
    assert both.js("vault.leave()")
    both.js("run(5); 1")
    after, real = both.js("everything()"), both.js(SLOT)
    anew = r"\.minigame\.|biscuit\.priceFunc|Game\.(Toy|takeLoan|hasGod|forceUnslotGod|useSwap)"  # by every reset, in the game's own code
    assert [name for name in both.js("changedSince(before)") if not re.search(anew, name)] == []

    both.js(f"localStorage.setItem('CookieClickerGame', {json.dumps(real)}); 1")
    both.game.reload()
    both.minigames()
    both.js(f"Game.Loop = () => {{}}; Game.ClosePrompt(); {CODE}\n{HELPERS}")
    until(lambda: both.js("!Game.cssClasses.includes('noAds')") == ("noAds" not in after.values()))  # half a second after the start
    both.js("run(5); 1")
    fresh = both.js("everything()")
    classes = [sorted(value for name, value in state.items() if name.startswith("Game.cssClasses")) for state in (after, fresh)]
    assert classes[0] == classes[1]  # their order says nothing
    different = {name: (after.get(name), fresh.get(name)) for name in {*after, *fresh} if not nearly(after.get(name), fresh.get(name))}
    different = {name: values for name, values in different.items() if not re.search(
        r"\.(r|hurt|hp|x|y|id|time|n|minTime|maxTime|totalCookies|tickT|lastSwapT)$|toys|BigCookie|ascendMeter|cookies(d|Sucked)$|storeToRefresh"
        r"|cssClasses|realT|baseFps|updateLog|grandmaNames", name)}  # these change by playing, or come from the page
    assert not different, "\n".join(f"{name}: {values}" for name, values in sorted(different.items())[:20])
    both.open()


def nearly(one, other):
    """The same, or numbers that a few seconds of play explain."""
    try:
        one, other = float(one or 0), float(other or 0)
    except ValueError:
        return one == other
    return one == other or abs(one - other) <= max(300, abs(one) * 0.1)  # wrinklers go on while the page loads


def test_time_away_counts_as_time_away(copy):
    copy.js("Game.Earn(1e40); 1")
    real_time = "window.now = Date.now; Date.now = () => now() + 3600e3; 1"
    copy.js(real_time)
    earned = copy.js("vault.leave(); Game.cookiesEarned")
    copy.js("Date.now = now; 1")
    expected = copy.js("Game.unbuffedCps") * 3600 * 0.15  # Twin Gates with Fern tea and Ichor syrup, for the first hour
    assert earned - 9.7e16 == pytest.approx(expected, rel=0.05)


def test_going_in_or_out_twice_is_harmless(copy):
    copy.js("Game.Earn(1e40); window.before = Game.WriteSave; 1")
    assert copy.js("vault.enter()") and copy.js(SLOT) == copy.real and copy.js("Game.WriteSave === before")
    assert copy.js("vault.leave() && vault.leave()") and copy.js("Game.cookies") < 1e17
    copy.js("Game.Earn(5e17); 1")
    assert copy.js("vault.leave()") and copy.js("Game.cookies") > 5e17, "leaving while out must not load anything"


def test_a_reload_in_the_middle(both):
    both.fresh()
    both.js("vault.enter(); 1")
    real = both.js(SLOT)
    both.js(SPOIL)
    by_itself(both)
    both.game.reload()
    assert both.js(SLOT) == real and both.js("Game.bakeryName") == "Mine" and both.js("Game.cookiesEarned") < 1e18
    both.open()


def test_a_copy_that_was_cut_off_is_over(both):
    """In the browser the game may go on for a while before somebody starts the script again."""
    both.fresh()
    both.js("vault.enter(); 1")
    both.game.reload()
    both.minigames()
    time.sleep(0.1)
    both.js(f"Game.WriteSave(); {CODE}\n{HELPERS}")
    assert both.js("vault.keep('Now')") and not both.points()[0]["cheated"]
    both.js("vault.enter(); Game.Earn(1); vault.keep('Copy'); vault.leave(); vault.keep('Real'); 1")
    assert [p["cheated"] for p in both.points()[:3]] == [False, True, False]
    both.open()


def test_starting_over_leaves_a_restore_point(own):
    """Also for a bad import: 2.058 wipes the game first, and only then sees that it can't read the text."""
    own.js("Game.HardReset(2); run(2); 1")
    point = own.points()[0]
    assert point["label"] == "Before starting over" and own.js("Game.BuildingsOwned") == 0
    assert own.js(f"vault.restore('{point['id']}')") and own.js("[Game.bakeryName, Game.Objects.Farm.amount]") == ["Mine", 108]


def test_stopping_takes_everything_out_of_the_game(both):
    both.fresh()
    both.js("""window.parts = () => [Game.WriteSave, Game.LoadSave, Storage.prototype.setItem, Storage.prototype.removeItem, Storage.prototype.clear];
        window.before = parts(); vault.enter(); Game.Earn(1e40); Game.WriteSave(); 1""")
    real = both.js(SLOT)
    assert both.js("Game.modHooks.reset.length === 1 && parts().every((one, n) => one !== before[n])")
    assert both.js("vault.stop()") is True, "and the copy is left first"
    assert both.js("!vault.sandboxed() && Game.cookies < 1e20") and both.js(SLOT) == real
    assert both.js("Game.modHooks.reset.length === 0 && parts().every((one, n) => one === before[n])")
    assert both.js("vault.stop()") is True and both.js("errors") == [], "twice is fine"
    assert both.js("Game.Earn(5); Game.WriteSave(); localStorage.getItem('CookieClickerGame') === Game.WriteSave(1)")
    both.open()


def test_stopping_never_opens_a_lock_that_is_still_needed(both):
    """If the way back is broken, the page has to start again first."""
    both.fresh()
    both.js("vault.enter(); Game.registerHook('cookiesPerClick', () => { throw new Error('oops'); }); 1")
    real = both.js(SLOT)
    assert both.js("vault.stop()") is False
    assert both.js("Game.WriteSave(); vault.sandboxed()") and both.js(SLOT) == real
    time.sleep(0.7)
    both.minigames()
    both.open()


def test_refuses_at_a_bad_moment(own):
    own.js("Game.Objects.Farm.minigameLoading = true; 1")
    assert own.js("vault.enter()") is False and own.js("vault.keep('x')") is None and "still loading" in own.js("said()[0]")
    own.js("Game.Objects.Farm.minigameLoading = false; Game.Ascend(1); 1")
    assert own.js("vault.enter()") is False and own.js("vault.restore('x')") is False and own.js("said()[0]") == "Finish ascending first."
    own.js("Game.AscendTimer = 0; Game.removeClass('ascendIntro'); 1")


FILL = """
    let size = 1 << 20;
    for (let n = 0; size >= 1; n++) try { localStorage.setItem('junk' + n, 'x'.repeat(size)); } catch (full) { size >>= 1; } 1"""


def test_a_full_storage_keeps_the_sandbox_shut(own):
    """The game doesn't notice when its save no longer fits. Without a save there would be no way back."""
    own.js(FILL + "; Game.bakeryNameSet('A much longer name than before'); 1")
    before = own.js(SLOT)
    own.js("Game.WriteSave(); 1")
    assert own.js(SLOT) == before, "the storage really is full"
    assert own.js("vault.enter()") is False and not own.js("vault.sandboxed()") and "storage may be full" in own.js("said()[0]")
    assert own.js("vault.keep('No room')") is None
    assert own.js(SLOT) == before
    own.js("localStorage.clear(); 1")


def test_old_points_make_room_for_the_real_save(own):
    own.js("for (let n = 0; n < 4; n++) vault.keep('Old ' + n);" + FILL + "; Game.bakeryNameSet('A much longer name than before'); 1")
    assert own.js("vault.enter()") and "A much longer name" in own.js(f"b64_to_utf8(unescape({SLOT}).split('!END!')[0])")
    assert 1 <= len(own.points()) < 5
    assert own.js("vault.leave()")
    own.js("localStorage.clear(); 1")


def test_a_second_vault_does_not_break_the_first(copy):
    """Two scripts at once. The second one can't save, but that is no reason to throw restore points away."""
    copy.js("for (const name of ['One', 'Two', 'Three']) vault.keep(name); 1")
    points = copy.points()
    copy.js("Game.Earn(1e40); window.second = makeVault(tell); 1")
    assert copy.js("second.enter()") is False and copy.points() == points and copy.js(SLOT) == copy.real


def test_an_error_in_another_part_brings_the_real_save_back(both):
    both.fresh()
    both.js("vault.enter(); 1")
    real = both.js(SLOT)
    both.js("Game.Earn(1e40); Game.registerHook('cps', () => { throw new Error('oops'); }); window.old = true; 1")
    assert both.js("vault.leave()") is False and both.js("vault.sandboxed()"), "it stays locked"
    both.js("Game.WriteSave(); 1")
    both.game._wait(lambda: 1 / (not both.js("window.old")))
    both.game._wait_until_ready()
    assert both.js(SLOT) == real and both.js("Game.bakeryName") == "Mine"
    both.open()


def test_a_late_spell_stays_on_the_copy(copy):
    """Gambler's Fever Dream casts its second spell after a second."""
    copy.js("""window.casts = 0; const tower = Game.Objects['Wizard tower'].minigame;
        tower.computeMagicM(); tower.magic = tower.magicM = 200; tower.computeMagicM = () => {};
        window.dice = Math.random; tower.castSpell(tower.spells["gambler's fever dream"], { cost: 0 }); 1""")
    assert copy.js("vault.leave()")
    before = copy.js("[Game.Objects['Wizard tower'].minigame.save(), Game.shimmers.length, names().join(), Game.ObjectsById.map(me => me.amount).join()]")
    time.sleep(1.4)
    assert copy.js("[Game.Objects['Wizard tower'].minigame.save(), Game.shimmers.length, names().join(), Game.ObjectsById.map(me => me.amount).join()]") == before
    time.sleep(1.8)
    assert copy.js("""window.done = 0; const again = Game.Objects['Wizard tower'].minigame; again.magic = 50;
        again.castSpell(again.spells['haggler\\'s charm'], { cost: 0 })""") is True, "spells work again"


# The cheats


@pytest.fixture(scope="module")
def shop():
    bench = Bench()
    yield bench
    bench.game.close()


@pytest.fixture
def cheats(shop):
    shop.fresh()
    shop.js("vault.enter(); Game.killBuffs(); notes.length = 0; want({}); 1")
    yield shop
    assert shop.js("errors") == []


@pytest.fixture
def offer(shop):
    return shop.js("({ items: part.catalogue, presets: part.presets, tier: part.tier })")


def test_the_catalogue_follows_the_contract(offer):
    items = {item["id"]: item for item in offer["items"]}
    assert offer["tier"] == "blatant" and len(items) == len(offer["items"]) > 35
    for name, item in items.items():
        assert re.fullmatch(r"blatant_[a-z0-9_]{1,40}", name) and item["group"]
        assert 1 <= len(item["label"]) <= 28 and re.match("[A-Z0-9]", item["label"]), item["label"]
        assert item["help"].endswith(".") and len(item["help"]) <= 90, item["help"]
        assert item["type"] in ("toggle", "range", "choice", "action") and ("default" in item) == (item["type"] != "action")
        if item["type"] == "range":
            assert item["min"] <= item["default"] <= item["max"] and item["step"] > 0 and item["unit"]
        if item["type"] == "choice":
            choices = [option["value"] for option in item["options"]]
            assert item["default"] in choices and len(set(choices)) == len(choices)
            assert all(isinstance(value, (str, int, float)) and len(option["label"]) <= 30 for value, option in zip(choices, item["options"]))
    assert not any(item["default"] for item in items.values() if item["type"] == "toggle")
    for preset in offer["presets"]:
        assert preset["id"].startswith("blatant_") and preset["id"] not in items and preset["label"] and preset["help"].endswith(".")
        for name, value in preset["values"].items():
            item = items[name]
            assert item["type"] != "action"
            assert item["type"] != "range" or item["min"] <= value <= item["max"]
            assert item["type"] != "choice" or value in [option["value"] for option in item["options"]]
    assert [p["label"] for p in offer["presets"]] == ["Spicy", "Wild", "Nuclear", "Back to normal"]
    calm = offer["presets"][-1]["values"]
    assert all(set(preset["values"]) == set(calm) for preset in offer["presets"]), "each one undoes the others"
    assert all(items[name]["default"] == value for name, value in calm.items())


def test_nothing_happens_until_something_is_on(shop):
    shop.fresh()
    shop.js("vault.enter(); window.before = functions(); window.other = makeBlatant(tell, vault); 1")
    assert shop.js("other.tick(Date.now()); other.act('blatant_money_year')") is False
    shop.js("want({}); part.tick(Date.now()); run(10); 1")
    assert shop.js("changedSince(before)") == [] and shop.js("hooks()") == ["logic"]
    shop.js("part.stop(); part.stop(); 1")
    assert shop.js("hooks()") == [] and shop.js("said()") == []


EVERYTHING_ON = """Object.assign({}, ...part.catalogue.map(i => i.type === 'toggle' ? { [i.id]: true } : i.type === 'range' ? { [i.id]: i.max }
    : i.type === 'choice' ? { [i.id]: i.options[i.options.length - 1].value } : {}), { blatant_combo_slow: false })"""


def test_stop_puts_everything_back(cheats):
    cheats.js("part.stop(); window.before = functions(); window.classes = Game.l.className; 1")
    size = "document.querySelectorAll('#game > canvas, head > style, #sectionLeft > div').length"
    before = cheats.js(size)
    for on in (EVERYTHING_ON, "Object.assign(values(), { blatant_combo_slow: true, blatant_free: true })"):
        cheats.js(f"part.apply({on}); part.apply({on}); part.tick(Date.now()); run(5); Game.Draw(); part.tick(Date.now()); act('combo_start'); 1")
        assert cheats.js("changedSince(before).length") >= 2
        cheats.js("part.stop(); Game.killShimmers(); 1")
        assert cheats.js("changedSince(before)") == [] and cheats.js("hooks()") == []
        assert cheats.js(size) == before and cheats.js("[Game.TOYS || 0, Game.WINKLERS || 0, Game.l.getAttribute('style') || '']") == [0, 0, ""]


@pytest.mark.parametrize("rate", [30, 2000])
def test_clicks_far_past_the_games_limit(cheats, rate):
    cheats.js(f"""want({{ clicks: {rate} }}); Game.Upgrades['Shimmering veil'].earn(); Game.Upgrades['Shimmering veil [off]'].earn();
        Game.Upgrades['Shimmering veil [on]'].bought = 0; Game.autoclickerDetected = 0; 1""")
    with cheats.running():
        time.sleep(0.3)
        assert cheats.speed_of("Game.cookieClicks") == pytest.approx(rate, rel=0.1)
    assert cheats.js("!!Game.Has('Shimmering veil [off]')"), "the veil holds"
    assert cheats.js("Game.autoclickerDetected") == 0
    cheats.js("Game.Click = 1; Game.lastClick = 0; part.tick(Date.now() + 500); 1")
    assert cheats.js("[Game.Click, Game.lastClick]") == [1, 0], "the player's own next click still counts"
    assert cheats.js("[Game.prefs.particles, Game.prefs.numbers, Game.volume > 0]") == [1, 1, True]


def test_clicks_never_pile_up(cheats):
    cheats.js("want({ clicks: 2000 }); part.tick(1000); 1")
    before = cheats.js("Game.cookieClicks")
    cheats.js("part.tick(9e9); 1")
    assert cheats.js("Game.cookieClicks") - before <= 501


@pytest.mark.parametrize("name, what", [("click_power", "Game.computedMouseCps"), ("income", "Game.cookiesPs")])
def test_multipliers(cheats, name, what):
    normal = cheats.js(f"Game.CalculateGains(); {what}")
    for times in (2, 1000, 1e6):
        assert cheats.js(f"want({{ {name}: {times} }}); Game.CalculateGains(); {what}") == pytest.approx(normal * times)
    assert cheats.js(f"want({{}}); Game.CalculateGains(); {what}") == pytest.approx(normal)


@pytest.mark.parametrize("times", [10, 100])
def test_speed(cheats, times):
    """Frames, and the things that go by the real clock instead."""
    garden, temple = "Game.Objects.Farm.minigame", "Game.Objects.Temple.minigame"
    cheats.js(f"want({{ speed: {times} }}); {garden}.nextStep = Date.now() + 1e8; {garden}.stepT = 1e9; window.ticks = 0;"
              "const bank = Game.Objects.Bank.minigame, tick = bank.tick; bank.tick = () => { ticks++; tick(); }; 1")
    with cheats.running():
        time.sleep(0.5)
        start = cheats.js(f"[Game.T, Date.now() - Game.lumpT, -{garden}.nextStep, -{temple}.swapT, Game.loopT, ticks, Date.now()]")
        time.sleep(3)
        end = cheats.js(f"[Game.T, Date.now() - Game.lumpT, -{garden}.nextStep, -{temple}.swapT, Game.loopT, ticks, Date.now()]")
    seconds = (end[-1] - start[-1]) / 1000
    frames, lump, plants, swap, loops, ticks = ((b - a) / seconds for a, b in zip(start, end[:-1]))
    if frames < 25 * times:
        pytest.skip(f"this computer is too busy, it managed {frames:.0f} frames a second")
    assert frames == pytest.approx(30 * times, rel=0.1)
    assert lump / 1000 == pytest.approx(times, rel=0.1)
    assert plants / 1000 == pytest.approx(times - 1, rel=0.1) and swap / 1000 == pytest.approx(times - 1, rel=0.1)
    assert ticks == pytest.approx(times / 60, abs=0.5)
    assert loops > 15, "the page stays quick"
    cheats.js("Game.Objects.Bank.minigame.launch(); 1")


def test_speed_grows_lumps_and_plants(cheats):
    cheats.js("want({ speed: 100 }); Game.lumpT = Date.now() - Game.lumpOverripeAge + 60e3; window.lumps = Game.lumps;"
              "const garden = Game.Objects.Farm.minigame; garden.soil = 0; garden.computeStepT(); garden.plot[2][3] = [1, 1]; garden.nextStep = Date.now(); 1")
    with cheats.running():
        until(lambda: cheats.js("Game.lumps > lumps && Game.Objects.Farm.minigame.plot[2][3][1] > 3"), 15)


def test_speed_does_not_flood_the_drive(cheats):
    """The skipped frames would save more than once a second at full speed."""
    cheats.js("want({ speed: 100 }); window.saves = []; window.write = Game.WriteSave;"
              "Game.WriteSave = function (type) { if (!type) saves.push(Date.now()); return write.apply(this, arguments); }; Game.T = 1; 1")
    with cheats.running():
        time.sleep(4)
        if cheats.js("Game.T") < 4000:
            pytest.skip("this computer is too busy")
        assert cheats.js("saves.length") <= 1
        cheats.js("window.now = Date.now; Date.now = () => now() + 61e3; 1")
        until(lambda: cheats.js("saves.length") >= 1)
        cheats.js("Date.now = now; Game.WriteSave = write; 1")
    cheats.js("vault.leave(); 1")


def test_golden_cookies(cheats):
    assert cheats.js("act('golden_now') && Game.shimmers.map(s => [s.type, s.wrath, s.force])") == [["golden", 0, ""]]
    choices = cheats.js("part.catalogue.find(i => i.id === 'blatant_golden_effect').options.map(o => o.value).slice(1)")
    assert set(choices) >= {"frenzy", "multiply cookies", "click frenzy", "blood frenzy", "dragon harvest", "dragonflight", "building special"}
    cheats.js("want({ golden_effect: 'dragonflight' }); const own = new Game.shimmer('golden'); part.tick(Date.now()); 1")
    assert cheats.js("Game.shimmers.map(s => s.force)") == ["dragonflight", "dragonflight"], "also those that come by themselves"
    cheats.js("Game.shimmers[0].pop(); run(1); 1")
    assert cheats.js("names()") == ["Dragonflight"]
    cheats.js("want({}); 1")
    assert cheats.js("Game.shimmers.map(s => s.force)") == [""]


def test_golden_cookies_keep_coming_when_the_computers_clock_is_set_back(cheats):
    cheats.js("Game.killShimmers(); want({ golden_every: 1 }); window.at = Date.now(); for (let s = 0; s < 5; s++) part.tick(at + s * 1000); window.were = Game.shimmers.length; 1")
    cheats.js("for (let s = 0; s < 5; s++) part.tick(at - 3600000 + s * 1000); 1")
    assert cheats.js("[were, Game.shimmers.length]") == [5, 10]
    cheats.js("Game.killShimmers(); want({}); 1")


def test_golden_cookies_every_few_seconds(cheats):
    cheats.js("want({ golden_every: 5 }); const start = Date.now(); for (let s = 0; s < 21; s++) part.tick(start + s * 1000); 1")
    assert cheats.js("Game.shimmers.length") == 5
    cheats.js("for (let s = 21; s < 2000; s++) part.tick(Date.now() + s * 1000); 1")
    assert cheats.js("Game.shimmers.length") == 40, "never more than the screen can take"


def test_catches_everything_once(cheats):
    """2.053 pays twice when the same one is popped twice."""
    cheats.js("""want({ golden_catch: true, golden_effect: 'multiply cookies' }); window.paid = 0; const earn = Game.Earn;
        Game.Earn = n => { if (n > 0) paid++; earn(n); };
        new Game.shimmer('golden'); new Game.shimmer('reindeer'); new Game.shimmer('golden', { wrath: true });
        part.tick(Date.now()); part.tick(Date.now()); Game.Earn = earn; 1""")
    assert cheats.js("[paid, Game.shimmers.length]") == [3, 0]
    assert cheats.js("!!Game.hasGod('asceticism')"), "Holobore stays"
    cheats.js("want({ golden_catch: true }); new Game.shimmer('golden', { wrath: true }); part.tick(Date.now()); 1")
    assert cheats.js("Game.shimmers.length") == 1, "wrath cookies only with a chosen effect"


def test_reindeer_and_storms(cheats):
    cheats.js("Game.season = ''; act('reindeer_now'); act('reindeer_storm'); for (let n = 0; n < 40; n++) part.tick(Date.now() + n * 200); 1")
    assert cheats.js("Game.shimmers.map(s => s.type).join()") == ",".join(["reindeer"] * 21)
    cheats.js("Game.killShimmers(); act('golden_storm'); run(60); 1")
    assert cheats.js("names()") == ["Cookie storm"] and cheats.js("Game.shimmers.length") > 5


def test_every_effect_can_be_given(cheats):
    options = cheats.js("part.catalogue.find(i => i.id === 'blatant_buff').options.map(o => [o.value, o.label])")
    for value, label in options[1:]:
        cheats.js(f"Game.killBuffs(); want({{ buff: '{value}', buff_minutes: 3 }}); 1")
        assert cheats.js("act('buff_give')")
        name, seconds, power = cheats.js("Object.values(Game.buffs).map(b => [b.name, b.time / Game.fps, b.multCpS || b.multClick || b.power || 1])[0]")
        assert seconds == 180 and power > 0 and (name == label or value == "building"), name
    cheats.js("Game.killBuffs(); want({ buff: 'all' }); act('buff_give'); 1")
    assert len(cheats.js("names()")) == 13 and not {"Clot", "Cursed finger"} & set(cheats.js("names()"))


def test_good_effects_stay_and_bad_ones_go(cheats):
    cheats.js("Game.gainBuff('frenzy', 2, 7); Game.gainBuff('clot', 60, .5); Game.gainBuff('cursed finger', 1, 5); Game.gainBuff('loan 1 interest', 60, .5); 1")
    assert cheats.js("act('buffs_clear')") is True
    cheats.js("run(2); 1")
    assert cheats.js("names()") == ["Cursed finger", "Frenzy"] and cheats.js("act('buffs_clear')") is False
    cheats.js("want({ buffs_keep: true, buffs_shield: true }); for (let n = 0; n < 90; n++) { part.tick(Date.now()); run(1); } 1")
    assert cheats.js("names()") == ["Frenzy"]
    cheats.js("Game.gainBuff('building debuff', 60, 5, 2); part.tick(Date.now()); run(1); want({}); frames(3); 1")
    assert cheats.js("names()") == [], "and they run out again once it is off"


@pytest.mark.parametrize("name, hours", [("money_hour", 1), ("money_day", 24), ("money_year", 8760)])
def test_income_in_advance(cheats, name, hours):
    bank, earned, normal = cheats.js("[Game.cookies, Game.cookiesEarned, Game.unbuffedCps]")
    assert cheats.js(f"act('{name}')") and "cookies." in cheats.js("said()[0]")
    assert cheats.js("Game.cookies") - bank == pytest.approx(normal * 3600 * hours)
    assert cheats.js("Game.cookiesEarned") - earned == pytest.approx(normal * 3600 * hours), "so they don't count as cheated in"


def test_multiplies_the_bank(cheats):
    bank = cheats.js("Game.cookies")
    assert cheats.js("act('money_ten') && Game.cookies") == pytest.approx(bank * 10)
    assert cheats.js("act('money_thousand') && Game.cookies") == pytest.approx(bank * 10000)
    assert cheats.js("Game.cookies = 0; act('money_ten')") is False and cheats.js("part.unavailable().blatant_money_ten") == "The bank is empty."


def test_a_new_bakery_gets_something_too(cheats):
    cheats.js("Game.HardReset(2); run(2); 1")
    assert cheats.js("act('money_hour') && Game.cookies") >= 100
    assert cheats.js("part.unavailable().blatant_lump_ripe") == "Sugar lumps start at a billion cookies."
    assert cheats.js("act('lumps_ten') && [Game.lumps, Game.l.classList.contains('lumpsOn')]") == [10, True]


def test_everything_is_free(cheats):
    prices = """[Game.Objects.You.getPrice(), Game.Objects.Cursor.getSumPrice(100), Game.Upgrades['Heavenly bakery'].getPrice(),
        Game.UpgradesInStore[0].getPrice(), Game.Objects.Farm.minigame.getCost(Game.Objects.Farm.minigame.plants.clover)]"""
    normal = cheats.js(prices)
    assert all(normal) and cheats.js(f"want({{ free: true }}); {prices}") == [0] * 5
    assert cheats.js("const bank = Game.cookies; Game.Objects.You.buy(100); [Game.Objects.You.amount, Game.cookies === bank]") == [100, True]
    cheats.js("Game.Objects.Farm.minigame.launch(); part.tick(Date.now()); 1")
    assert cheats.js(prices) == [0] * 5, "also after the garden was made anew"
    cheats.js("Game.Objects.You.amount = 4000; Game.cookies = 1e200; 1")
    assert cheats.js("Game.Objects.You.getPrice()") > 1e250, "but not without end, because later prices are Infinity"
    cheats.js("Game.Objects.You.amount = 0; want({}); 1")
    assert cheats.js(prices)[:4] == pytest.approx(normal[:4])


@pytest.mark.parametrize("bank", [0, 1e15, 1e60])
def test_buys_all_it_can(cheats, bank):
    cheats.js("""window.kept = Game.UpgradesInStore.find(u => !u.isVaulted() && !['toggle', 'tech'].includes(u.pool)); kept.vault(); 1""")
    cheats.js(f"Game.cookies = {bank}; Game.cookiesEarned = 1e61; act('buy_all'); 1")
    slowest = 0
    while not (said := cheats.js("said()")):
        slowest = max(slowest, cheats.js("const start = performance.now(); part.tick(Date.now()); performance.now() - start"))
    assert ("Bought" in said[0]) == (bank > 0) and slowest < 60
    left = cheats.js("""[Game.ObjectsById.filter(me => me.amount < 3990 && me.getPrice() <= Game.cookies).length, Game.cookies >= 0, Game.UpgradesInStore.filter(
        u => !u.bought && u.unlocked && !u.isVaulted() && !['toggle', 'tech'].includes(u.pool) && u.canBuy()).length]""")
    assert left == [0, True, 0]
    assert cheats.js("kept.isVaulted() && !kept.bought"), "what the player has set aside stays there"
    assert cheats.js("Game.elderWrath") == 2, "no research, so no angrier grandmas"


def test_sugar_lumps(cheats):
    assert cheats.js("act('lumps_ten') && act('lumps_thousand') && [Game.lumps, Game.lumpsTotal]") == [1022, 1050]
    assert cheats.js("const own = Game.lumpCurrentType; want({ lump_type: '2' }); part.tick(Date.now()); Game.lumpCurrentType") == 2
    assert cheats.js("act('lump_ripe')")
    age = cheats.js("[Date.now() - Game.lumpT, Game.lumpRipeAge, Game.lumpOverripeAge]")
    assert age[1] < age[0] < age[2]
    cheats.js("Game.clickLump(); part.tick(Date.now()); 1")
    assert 1024 <= cheats.js("Game.lumps") <= 1029 and cheats.js("Game.lumpCurrentType") == 2, "a golden one, and the next one too"
    luck = cheats.js("want({}); const type = Game.lumpCurrentType; Game.computeLumpType(); [type, Game.lumpCurrentType]")
    assert luck[0] == luck[1], "back to what luck had in mind"


def test_wrinklers(cheats):
    cheats.js("Game.ResetWrinklers(); Game.elderWrath = 0; 1")
    assert cheats.js("act('wrinklers_pop')") is False and cheats.js("part.unavailable().blatant_wrinklers_pop") == "There are no wrinklers."
    assert cheats.js("act('wrinklers_fill') && act('wrinklers_shiny') && act('wrinklers_feed')")
    cheats.js("run(2); 1")
    spots = cheats.js("Game.getWrinklersMax()")
    assert cheats.js("Game.wrinklers.filter(w => w.phase === 2 && w.type === 1).length") == spots
    bank, normal = cheats.js("[Game.cookies, Game.unbuffedCps]")
    cheats.js("act('wrinklers_pop'); run(1); 1")
    assert (cheats.js("Game.cookies") - bank) / normal / 86400 == pytest.approx(spots * 3.3, rel=0.03)


# Combo practice


def test_combo_practice(cheats):
    state = "[Game.cookies, Game.cookiesEarned, Game.lumpT - Date.now(), Game.Objects.Farm.minigame.nextStep - Date.now(), Game.Objects.Grandma.amount, Game.Objects.Farm.minigame.plot.join(), Game.buyMode, Game.buyBulk]"
    assert cheats.js("part.unavailable().blatant_combo_retry") == 'Press "Start the combo" first.'
    cheats.js("want({ combo: 'building_click' }); Game.buyMode = -1; Game.buyBulk = 100; 1")
    before = cheats.js(state)
    assert cheats.js("act('combo_start')") and "three seconds" in cheats.js("said()[0]")
    cheats.js("part.tick(Date.now()); 1")
    assert cheats.js("names()") == []
    cheats.js("part.tick(Date.now() + 3001); 1")
    assert len(cheats.js("names()")) == 3 and {"Frenzy", "Click frenzy"} <= set(cheats.js("names()"))

    cheats.js("Game.Objects.Grandma.sell(50); Game.Objects.Farm.minigame.plot[2][2] = [3, 5]; Game.Earn(1e20); run(5); 1")
    time.sleep(0.5)
    assert cheats.js("act('combo_retry')")
    first, ready = cheats.js("said()")
    assert "100" in first and "quintillion cookies, like" in first and "one to beat" in first and "Get ready" in ready
    after = cheats.js(state)
    assert after[:2] == pytest.approx(before[:2], rel=1e-9) and after[2:4] == pytest.approx(before[2:4], abs=60) and after[4:] == before[4:]
    assert cheats.js("names()") == []

    for earned, verdict in ((1e19, "Your best is 100"), (1e21, "Your best so far!")):
        cheats.js(f"part.tick(Date.now() + 3001); Game.Earn({earned}); Game.killBuff('Click frenzy'); run(1); part.tick(Date.now()); 1")
        assert verdict in cheats.js("said()[0]"), "over as soon as one of the effects is"
        cheats.js("act('combo_retry'); said(); 1")


def test_a_retry_after_moving_spirits_around(cheats):
    """A 2.053 bug: a spirit dropped onto a taken slot leaves a stray one behind, and loading a save then fails halfway."""
    drop = "const temple = Game.Objects.Temple.minigame; temple.slotGod(temple.gods.ruin, 0); temple.slot[-1] = temple.gods.asceticism.id;"
    cheats.js(f"act('combo_start'); {drop} act('combo_retry')")
    assert cheats.js("[Game.hasGod('asceticism'), Game.hasGod('ruin'), Object.keys(Game.Objects.Temple.minigame.slot).length]") == [1, False, 3]
    assert cheats.js(f"{drop} part.tick(Date.now()); Game.ImportSaveCode(Game.WriteSave(1))") is True, "the player's own import works too"


def test_time_controls_leave_the_dates_of_the_run_alone(cheats):
    """Other parts tell runs apart by these, and would put held choices such as the season in place again and again."""
    dates = cheats.js("[Game.startDate, Game.fullDate]")
    for on in ("speed: 100", "combo_slow: true"):
        cheats.js(f"want({{ {on} }}); run(20); act('combo_start'); part.tick(Date.now() + 3001); run(20); act('combo_retry'); run(5); 1")
        assert cheats.js("[Game.startDate, Game.fullDate]") == dates


def test_combos_last_as_long_as_from_a_golden_cookie(cheats):
    for upgrades in ([], ["Get lucky"], ["Get lucky", "Lasting fortune", "Lucky digit", "Green yeast digestives"]):
        cheats.js(f"Game.killBuffs(); {upgrades}.forEach(name => Game.Upgrades[name].earn()); const s = new Game.shimmer('golden', {{ noWrath: true }}); s.force = 'click frenzy'; s.pop(); 1")
        real = cheats.js("Game.buffs['Click frenzy'].maxTime")
        cheats.js("Game.killBuffs(); act('combo_start'); part.tick(Date.now() + 3001); 1")
        assert cheats.js("Game.buffs['Click frenzy'].maxTime") == real


def test_combo_practice_needs_the_copy(shop):
    shop.fresh()
    shop.js("want({ combo_slow: true }); 1")
    assert shop.js("act('combo_start')") is False and shop.js("act('combo_retry')") is False
    reasons = shop.js("part.unavailable()")
    assert {reasons["blatant_combo" + end] for end in ("", "_start", "_retry", "_slow")} == {"Only on a copy of your save."}
    assert shop.js("const before = Game.T; run(10); Game.T - before") == 10, "no slow motion either"


def test_slow_motion(cheats):
    cheats.js("want({ combo_slow: true, speed: 50 }); window.lumpAge = Date.now() - Game.lumpT; 1")
    assert cheats.js("const before = Game.T; run(60); Game.T - before") == 30, "half speed, whatever the speed says"
    assert cheats.js("lumpAge - (Date.now() - Game.lumpT)") == pytest.approx(1000, abs=50)


# When things go wrong


@pytest.mark.parametrize("break_it, on, label", [
    ("Game.ClickCookie = () => { throw new Error('oops'); }", "{ clicks: 100 }", "Extra clicks"),
    ("Game.registerHook('logic', window.bad = () => { if (Game.T % 2) throw new Error('oops'); })", "{ speed: 5 }", "Game speed"),
    ("Game.gainBuff = () => { throw new Error('oops'); }", "{ buff: 'frenzy' }", "Give the effect"),
    ("Pic = () => { throw new Error('oops'); }", "{ toy_rain: true }", "Cookie rain"),
])
def test_a_failure_switches_off_only_itself(shop, break_it, on, label):
    """The game's loop catches nothing, so an error that got out of a hook would freeze the game."""
    shop.fresh()
    shop.js(f"vault.enter(); window.olds = [Game.ClickCookie, Game.gainBuff, Pic]; want({on}); {break_it}; 1")
    try:
        shop.js("""act('buff_give'); for (let n = 1; n < 5; n++) {
            part.tick(Date.now() + n * 100); try { Game.Logic(); } catch (theirs) { Game.T++; } Game.runModHook('draw'); } 1""")
        said = [text for text in shop.js("said()") if "ran into a problem" in text]
        assert said == [f"{label} ran into a problem, so it is off for now."]
        assert shop.js("act('money_ten')"), "the rest goes on"
    finally:
        shop.js("[Game.ClickCookie, Game.gainBuff, Pic] = olds; if (window.bad) Game.removeHook('logic', bad); window.bad = 0; part.stop();"
                "vault.leave(); errors.length = 0; 1")
    assert shop.js("hooks()") == []


def test_says_why_something_cannot_be_done(cheats):
    cheats.js("Game.Ascend(1); 1")
    reasons = cheats.js("part.unavailable()")
    actions = cheats.js("part.catalogue.filter(i => i.type === 'action').map(i => i.id)")
    assert all(name in reasons for name in actions) and reasons["blatant_money_hour"] == "Finish ascending first."
    assert not any(cheats.js(f"part.act('{name}')") for name in actions)
    cheats.js("Game.AscendTimer = 0; Game.removeClass('ascendIntro'); Game.ascensionMode = 1; 1")
    assert cheats.js("part.unavailable().blatant_lumps_ten") == "This kind of run has no sugar lumps."


def broken_numbers(bench):
    save = bench.js("Game.WriteSave(2)")
    biggest = max(map(float, re.findall(r"\d+(?:\.\d+)?e\+\d+", save)), default=0)
    return re.findall(r"[^;,|]*(?:NaN|Infinity|undefined)[^;,|]*", save), biggest


def test_numbers_stay_sane_at_the_extremes(cheats):
    """Players have had saves stuck on Infinity, even after wiping them."""
    cheats.js("part.apply(Object.assign(values(), part.presets.find(p => p.label === 'Nuclear').values)); window.loops = Game.loopT; 1")
    presses = "for (let n = 0; n < 12; n++) act('money_thousand');" + "".join(f"act('{name}');" for name in (
        "money_year", "buff_give", "wrinklers_fill", "wrinklers_shiny", "wrinklers_feed", "wrinklers_pop", "buy_all", "lumps_thousand", "golden_storm"))
    with cheats.running():
        for n in range(16):
            cheats.js(presses + "1")
            if n % 5 == 4:
                cheats.js("Game.Ascend(1); Game.AscendTimer = Game.AscendDuration; Game.Logic(); Game.Logic(); Game.OnAscend && Game.Reincarnate(1); 1")
            time.sleep(0.4)
            bad, biggest = broken_numbers(cheats)
            assert not bad and biggest <= 1.0001e250, (bad, biggest)
        assert cheats.speed_of("Game.loopT", 1) > 8, "the page stays quick"
    assert cheats.js("Game.cookiesReset") > 1e200, "it really was extreme"


def test_infinity_never_reaches_a_save(cheats):
    cheats.js("Game.cookies = Game.cookiesEarned = Infinity; Game.prestige = NaN; Game.cookiesReset = Infinity; Game.Objects.Farm.totalCookies = Infinity;"
              "Game.wrinklers[0].sucked = Infinity; Game.lumps = Infinity; Game.cookiesd = NaN; Game.T = Game.fps * 120 - 1; run(3); 1")
    bad, biggest = broken_numbers(cheats)
    assert not bad and biggest <= 1e250 and cheats.js("Number.isFinite(Game.cookiesd)")
    assert cheats.js("vault.leave()") and broken_numbers(cheats)[0] == []


# Steam: what is cheated must never get there

STEAM_HOST = """
window.won = () => Object.values(Game.Achievements).filter(me => me.won && me.vanilla).map(me => me.id === 0 ? 'zero' : String(me.id));
window.blatantOn = false;
window.blatant = (on, real) => {  // in the same order as mod/main.js
    window.blatantOn = on;
    if (on && !real) { vault.holdSteam(true); vault.enter(); }
    if (on && real) vault.keep('Before playing for real');
    if (!on) {
        part.stop();
        if (vault.sandboxed()) { vault.holdSteam(true); vault.leave(); }
    }
    vault.holdSteam(on);
    vault.releaseSteam(false);
    if (on) want({});
};
1"""


# In the same way as mod/main.js.
OUR_MOD = CODE + """
window.vault = makeVault(note => (window.early = window.early || []).push(note.text));
Game.registerMod('cookie clicker automation v1', {
    init: () => {},
    save: () => {
        const mark = vault.saveMark();
        if ((typeof mark === 'string' || mark instanceof String) && mark.length) return mark;
        delete Game.modSaveData['cookie clicker automation v1'];
    },
    load: text => vault.loadMark(text)
});"""


class Steam:
    """The Steam version with the vault and the cheats as a mod, and a small host."""

    def __init__(self, folder, save, before="", after=""):
        """`before` and `after` are the code of other mods, loaded before and after ours."""
        mods = [write_mod(folder / name, code, AllowSteamAchievs=1) for name, code in (("before", before), ("ours", OUR_MOD), ("after", after)) if code]
        self.game = SteamGame(mods=mods, disk={"save.cki": save}, cloud={"save.txt": save})
        self.js = in_a_block(self.game)
        self.ready()

    def ready(self):
        until(lambda: self.js("Game.Objects.Farm.minigameLoaded && Object.values(Game.Objects).every(me => !me.minigameLoading)"), 15)
        self.js("window.want || " + "(() => { " + HELPERS.replace("\n1", "\n").rstrip() + " })(); 1")
        self.js("window.blatant || (() => { " + STEAM_HOST.replace("\n1", "\n") + " })(); part = window.part; 1")
        self.game.settle()

    def restart(self):
        self.game.restart()
        self.ready()

    def bring_in(self, save):
        """Import a save. This version of the game starts again after that."""
        with self.game.reloading():
            self.js(f"setTimeout(() => Game.ImportSaveCode({json.dumps(save)}), 0); 1")
        self.ready()

    def heard(self):
        """What Steam knows, once it has had the time to hear everything."""
        self.game.settle()
        for message in self.game.sent("get achievs", "get achiev"):
            names = message.get("list") or [message.get("achiev")]
            self.game.desktop.achievements.extend(str(name) for name in names)
        return set(map(str, self.game.achievements))

    def win(self, name):
        self.js(f"Game.Win({json.dumps(name)}); 1")
        return self.js(f"String(Game.Achievements[{json.dumps(name)}].id)")


@pytest.fixture(scope="module")
def small_save(shop):
    """A bakery with few achievements, so that the ones that matter stand out."""
    shop.fresh()
    save = shop.js("for (const me of Object.values(Game.Achievements)) me.won = 0; Game.Win('Wake and bake'); Game.WriteSave(1)")
    shop.fresh()
    return save


@pytest.fixture
def steam(tmp_path, small_save):
    bench = Steam(tmp_path, small_save)
    yield bench
    assert bench.game.errors == []
    bench.game.close()


def test_achievements_at_the_moment_of_going_in_and_out(steam):
    """All within one turn, so that there is no time for anything to settle."""
    js = steam.js
    steam.game.forget()
    before = steam.heard()
    ids = js("""(() => {
        const id = name => String(Game.Achievements[name].id);
        Game.Win('Tiny cookie'); blatant(true);
        Game.Win('Here you go'); Game.Earn(1e60); run(200); act('money_year');
        for (const row of Game.Objects.Farm.minigame.plot) for (const tile of row) tile.splice(0, 2, 4, 50);
        Game.RemoveAchiev('In the garden of Eden (baby)'); Game.Win('Olden days'); blatant(false);
        Game.Win('Uncanny clicker'); run(400);
        return ['Tiny cookie', 'Here you go', 'Olden days', 'In the garden of Eden (baby)', 'Uncanny clicker'].map(id);
    })()""")
    real = steam.heard() - before
    assert {ids[0], ids[4]} <= real and not {ids[1], ids[2], ids[3]} & real
    assert js("[Game.HasAchiev('Tiny cookie'), Game.HasAchiev('Here you go'), Steam.allowSteamAchievs]") == [1, 0, True]
    fair = set(js("won()")) | before
    steam.game.forget()
    js("Game.LoadSave(Game.WriteSave(1)); 1")  # the game tells Steam about the whole save again
    steam.game.settle()
    assert steam.game.sent("get achievs") and steam.heard() <= fair


def test_quitting_right_after_entering_waits_for_the_cloud(steam):
    """Trying out the lock must not look like the end of the real save."""
    steam.game.desktop.slow["cloud save"] = 1
    assert steam.js("Game.Earn(1e9); vault.enter()")
    time.sleep(0.3)
    assert steam.js("Game.isSaving"), "the cloud still has the old save"
    steam.js("Game.toSave = Game.toQuit = true; 1")
    steam.game.wait_for_quit()
    assert steam.game.cloud["save.txt"] == steam.game.disk["save.cki"]


def test_trying_out_the_lock_leaves_no_save_under_way(steam):
    """With another mod that keeps saves away from Steam. The game would never quit if it still thought it was saving."""
    steam.js("const save = Game.WriteSave; Game.WriteSave = type => type ? save(type) : localStorageSet(Game.SaveTo, save(1)); 1")
    assert steam.js("vault.enter()")
    time.sleep(0.1)
    assert steam.js("Game.isSaving") is False


def test_the_copy_is_shut_off_from_steam_by_itself(steam):
    """Whatever the host or the player asks for: what is won on a copy isn't won."""
    assert steam.js("vault.enter() && vault.steamHeld()") and steam.js("vault.holdSteam(true); vault.holdSteam(false); vault.steamHeld()")
    steam.js("Game.Win('Olden days'); 1")
    olden = steam.js("String(Game.Achievements['Olden days'].id)")
    assert olden not in steam.heard()
    assert steam.js("vault.releaseSteam(true); vault.steamHeld()") and steam.js("vault.releaseSteam(false); vault.steamHeld()")
    assert steam.js("vault.leave() && Steam.allowSteamAchievs && !Game.HasAchiev('Olden days')")


def test_emptying_the_copy_wins_nothing_on_steam(steam):
    """Even if another mod gives something away at that moment, and the host has already let go of the hold."""
    steam.js("vault.enter(); Game.registerHook('reset', () => { Game.Win('Olden days'); }); 1")
    olden = steam.js("String(Game.Achievements['Olden days'].id)")
    steam.game.forget()
    assert steam.js("vault.leave() && Steam.allowSteamAchievs && !Game.HasAchiev('Olden days')")
    assert olden not in steam.heard()


def test_another_mod_gives_something_away_while_a_cheated_save_is_loaded(steam):
    """The game hands other mods their data before our vault can see what kind of save it is."""
    steam.js("Game.registerMod('other', { init: () => {}, save: () => 'x', load: () => { Game.Win('Olden days'); } }); 1")
    cheated = steam.js("vault.enter(); Game.Earn(1e60); const id = vault.keep('Copy'); vault.leave(); id")
    olden = steam.js("Object.assign(Game.Achievements['Olden days'], { won: 0 }); String(Game.Achievements['Olden days'].id)")
    steam.game.forget()
    assert steam.js(f"Steam.allowSteamAchievs && vault.restore('{cheated}') && Game.HasAchiev('Olden days') && !Steam.allowSteamAchievs")
    steam.game.settle()
    assert olden not in [str(message["achiev"]) for message in steam.game.sent("get achiev")]


def test_a_cheated_save_stays_off_steam_across_restarts(steam):
    js = steam.js
    fair = steam.heard() | set(js("won()"))
    js("blatant(true, true); act('money_year'); act('money_thousand'); 1")
    cheated = steam.win("Tabloid addiction")
    js("blatant(false); Game.cookies = 1; Game.cookiesEarned = 1e30; run(400); Game.WriteSave(); 1")
    assert js("vault.steamHeld() && !Steam.allowSteamAchievs && Game.HasAchiev('Tabloid addiction')")
    for _ in range(2):
        steam.restart()
        assert js("vault.steamHeld()") and steam.heard() <= fair and cheated not in steam.heard()
    late = steam.win("Stifling the press")
    assert late not in steam.heard()

    js("vault.releaseSteam(true); 1")
    assert js("Steam.allowSteamAchievs && !vault.steamHeld()")
    steam.restart()
    assert js("Steam.allowSteamAchievs") and {cheated} <= steam.heard(), "the player decided otherwise"


def test_a_fair_restore_point_sets_steam_free_again(steam):
    js = steam.js
    js("blatant(true, true); act('money_year'); 1")
    cheated = steam.win("Tabloid addiction")
    js("blatant(false); 1")
    fair, = (p["id"] for p in js("vault.list()"))
    assert js(f"vault.restore('{fair}') && Steam.allowSteamAchievs") and not js("Game.HasAchiev('Tabloid addiction')")
    steam.restart()
    assert js("Steam.allowSteamAchievs") and cheated not in steam.heard()
    back = next(p["id"] for p in js("vault.list()") if p["label"] == "Before going back (cheated)")
    steam.game.forget()
    assert js(f"vault.restore('{back}') && Game.HasAchiev('Tabloid addiction') && !Steam.allowSteamAchievs"), "the cheated one is held again"
    assert cheated not in steam.heard()


@pytest.mark.parametrize("order", ["part.stop(); vault.holdSteam(false);", "vault.holdSteam(false); part.stop();"])
def test_even_a_moment_of_cheating_counts(steam, order):
    """On, one press and off again before any timer could run."""
    steam.js(f"vault.holdSteam(true); want({{}}); act('money_year'); {order} 1")
    assert steam.js("vault.steamHeld()")
    time.sleep(0.1)
    assert steam.js("vault.steamHeld()") and steam.js("vault.keep('x') && vault.list()[0].cheated")


def test_the_players_choice_while_cheating_for_real(steam):
    steam.js("blatant(true, true); act('money_day'); 1")
    time.sleep(0.05)
    assert steam.js("vault.holdSteam(false); vault.releaseSteam(true); Steam.allowSteamAchievs"), "the player lets Steam have them"
    assert steam.js("word(Game.WriteSave(1))") == "" and steam.js("act('money_day'); word(Game.WriteSave(1))") == ""
    assert steam.js("vault.holdSteam(true); vault.releaseSteam(false); word(Game.WriteSave(1))") == MARK, "or not after all, and the cheats go on"
    assert steam.js("part.stop(); vault.holdSteam(false); vault.steamHeld()"), "so the hold outlasts them"


def test_going_back_while_the_cheats_go_on(steam):
    """The restore point is fair, but not for long."""
    fair = steam.js("const id = vault.keep('Fair'); blatant(true, true); act('money_ten'); id")
    assert steam.js(f"vault.restore('{fair}') && vault.steamHeld()"), "at once"
    assert steam.js("part.stop(); vault.holdSteam(false); vault.steamHeld()")


def test_stopping_leaves_a_cheated_game_shut_off(steam):
    js = steam.js
    js("blatant(true); window.lookFirst = Steam.justLoadedSave; 1")
    assert js("vault.stop() && !vault.sandboxed() && Steam.allowSteamAchievs && Steam.justLoadedSave !== lookFirst"), "a fair one is open again"
    steam.restart()
    js("blatant(true, true); act('money_year'); 1")
    assert js("vault.stop() && !Steam.allowSteamAchievs")
    assert js("vault.stop() && !Steam.allowSteamAchievs && Game.modHooks.reset.length === 0")
    steam.win("Tiny cookie")
    assert tiny(steam) not in steam.heard()


def test_a_newer_vault_takes_over(steam):
    """In the same page, as when the script is started again."""
    fair = steam.js("vault.keep('Fair')")
    steam.js(CHEAT)
    assert steam.js("vault.stop() && !Steam.allowSteamAchievs")
    steam.js("window.second = makeVault(() => {}); 1")
    assert steam.js("second.steamHeld() && !Steam.allowSteamAchievs && word(Game.WriteSave(1))") == MARK
    assert steam.js(f"second.restore('{fair}') && Steam.allowSteamAchievs && !second.steamHeld()"), "what the game allowed before is not lost"


@pytest.mark.parametrize("place", ["before", "after"])
def test_two_vaults_until_one_steps_aside(tmp_path, small_save, place):
    """The stand-alone mod and the one from the bot are both there when the game loads its save."""
    other = CODE.split("function makeBlatant")[0] + "window.second = makeVault(() => {});"
    steam = Steam(tmp_path, small_save, **{place: other})
    try:
        fair = steam.js("second.stop(); vault.keep('Fair')")
        steam.js(CHEAT)
        steam.game.settle()
        steam.restart()
        assert steam.js("word(Game.WriteSave(1))") == MARK, "neither takes the other's mark for an old one"
        assert steam.js("second.stop() && vault.steamHeld() && !Steam.allowSteamAchievs && word(Game.WriteSave(1))") == MARK
        assert tiny(steam) not in steam.heard()

        cheated = dict(steam.game.desktop.cloud)
        steam.game.desktop.cloud_on = False
        assert steam.js(f"vault.restore('{fair}') && Steam.allowSteamAchievs")
        steam.game.settle()
        steam.game.desktop.cloud_on = True
        steam.game.desktop.cloud = cheated  # a save that was still on its way can have got there after all
        steam.restart()
        until(lambda: not steam.js("Game.HasAchiev('Tiny cookie')"))
        time.sleep(0.3)
        assert sum("From Steam Cloud" in p["label"] for p in steam.js("vault.list()")) == 1, "only one of them goes back"
        assert steam.js("second.stop() && Steam.allowSteamAchievs") and tiny(steam) not in steam.heard()
        assert steam.game.errors == []
    finally:
        steam.game.close()


@pytest.mark.parametrize("early", [True, False])
def test_a_mark_survives_whichever_vault_looks_first(steam, early):
    """One vault can have looked at the empty game from before the save, and the other one at the save already."""
    marked, fair = steam.js(f"{CHEAT}"), steam.js("vault.stop(); Game.WriteSave(1)")
    steam.js("window.first = makeVault(() => {}); window.late = null; 1")
    if early:
        steam.js("late = makeVault(() => {}); 1")
    steam.js(f"Game.LoadSave({json.dumps(marked)}, true); first.loadMark(); 1")
    steam.js("late = late || makeVault(() => {}); late.loadMark(); 1")
    assert steam.js("first.steamHeld() && late.steamHeld() && word(Game.WriteSave(1))") == MARK
    steam.js("first.stop(); late.stop(); 1")
    assert fair


def test_another_mods_ban_on_achievements_is_respected(steam):
    steam.js("Steam.allowSteamAchievs = false; blatant(true); blatant(false); 1")
    assert steam.js("Steam.allowSteamAchievs") is False


def test_a_broken_way_back_keeps_steam_shut(steam):
    """The host thinks that blatant mode is over, but the cheated game still runs until the page starts again."""
    steam.js("blatant(true); Game.Earn(1e60); Game.registerHook('cookiesPerClick', () => { throw new Error('oops'); }); 1")
    steam.game.forget()
    real = steam.game.disk["save.cki"]
    with steam.game.reloading():
        steam.js("blatant(false); Game.WriteSave(); 1")
        assert steam.js("vault.sandboxed() && !Steam.allowSteamAchievs")
        steam.js("Game.Win('Tiny cookie'); 1")
        tiny = steam.js("String(Game.Achievements['Tiny cookie'].id)")
    steam.ready()
    assert steam.game.disk["save.cki"] == real and steam.js("Game.bakeryName") == "Mine"
    assert tiny not in steam.heard()
    steam.game.errors.clear()


def test_a_restore_that_breaks_the_real_game_keeps_steam_shut(steam):
    """Neither the point nor the game from before can be loaded, so the game starts again. Until then it is half empty."""
    point = steam.js("const id = vault.keep('Point'); Game.Earn(1e9); Game.registerHook('cookiesPerClick', () => { throw new Error('oops'); }); id")
    with steam.game.reloading():
        assert steam.js(f"vault.restore('{point}') === false && vault.sandboxed() && !Steam.allowSteamAchievs")
        steam.js("Game.Win('Tiny cookie'); Game.cookies = 0; Game.WriteSave(); 1")
    steam.ready()
    assert steam.js("Game.bakeryName === 'Mine' && Game.cookies > 1e9 && Steam.allowSteamAchievs")
    assert tiny(steam) not in steam.heard()
    steam.game.errors.clear()


def test_a_save_asked_for_on_the_copy_must_not_arrive_later(steam):
    """The game's own backup takes a moment to load. By then the player may be back in the real game."""
    desktop, answer = steam.game.desktop, steam.game.desktop.on_load
    desktop.disk["OLDsave.cki"] = steam.js("Game.bakeryName = 'Backup'; const code = Game.WriteSave(1); Game.bakeryName = 'Mine'; code")
    desktop.on_load = lambda message, callback: desktop.later(0.4, lambda: answer(message, callback))
    steam.js("vault.enter(); Game.bakeryNameSet('RESTORE BACKUP'); vault.leave(); 1")
    time.sleep(1)
    assert steam.js("Game.bakeryName") == "Mine"
    desktop.on_load = answer


def test_waits_until_steam_has_brought_the_save(tmp_path, small_save):
    """Before that the game looks brand new, and saving it would wipe the real one."""
    mod = write_mod(tmp_path / "ours", f"""{CODE}
        window.vault = makeVault(() => {{}});
        window.tries = [];
        setInterval(() => {{ if (Game.ready && !vault.sandboxed()) tries.push([vault.enter(), Game.bakeryName]); }}, 5);""", AllowSteamAchievs=1)
    game = SteamGame(mods=[mod], disk={"save.cki": small_save}, cloud={"save.txt": small_save})
    try:
        game.desktop.slow["cloud read"] = 0.5
        game.restart()
        until(lambda: game.js("vault.sandboxed()"), 10)
        tries = game.js("tries")
        early = [worked for worked, name in tries if name != "Mine"]
        assert len(early) > 5 and not any(early) and tries[-1] == [True, "Mine"]
        saved = game.disk["save.cki"]
        assert game.js(f"b64_to_utf8(unescape({json.dumps(saved)}).split('!END!')[0]).split('|')[2].split(';')[3]") == "Mine"
    finally:
        game.close()


def test_a_new_player_waits_a_minute(tmp_path):
    mod = write_mod(tmp_path / "ours", f"{CODE}\nwindow.vault = makeVault(note => {{ window.why = note.text; }});", AllowSteamAchievs=1)
    game = SteamGame(mods=[mod])
    try:
        assert game.js("vault.enter()") is False and "still loading its save" in game.js("why")
        assert "save.cki" not in game.disk
        assert game.js("Game.T = Game.fps * 60; vault.enter()") is True
    finally:
        game.close()


# The word in a save that was cheated in for real


CHEAT = "blatant(true, true); act('money_year'); Game.Win('Tiny cookie'); blatant(false); Game.WriteSave(); Game.WriteSave(1)"


def tiny(steam):
    return steam.js("String(Game.Achievements['Tiny cookie'].id)")


def test_only_cheating_for_real_leaves_a_mark(steam):
    js, saved = steam.js, "Game.WriteSave(); word(localStorage.getItem('CookieClickerGame'))"
    assert js(saved) == "", "fair play"
    js("blatant(true); want({ income: 100, free: true }); act('money_year'); part.tick(Date.now()); run(30); blatant(false); 1")
    assert js(saved) == "", "the copy"
    js("blatant(true, true); want({ buff: 'clot', buff_minutes: 9, combo: 'everything', toy_rain: true, toy_box: true }); part.tick(Date.now()); 1")
    time.sleep(0.05)
    assert js("act('buffs_clear')") is False and js(saved) == "", "nothing was really used"
    assert js("Steam.allowSteamAchievs") is False, "but Steam waits while blatant mode is on"
    js("want({ income: 2 }); part.tick(Date.now()); part.tick(Date.now()); 1")
    assert js(saved) == MARK and js(f"b64_to_utf8(unescape({SLOT}).split('!END!')[0]).split('cheated').length") == 2, "one short word, once"
    assert js("blatant(false); " + saved) == MARK and js("run(200); " + saved) == MARK


def test_a_cheat_that_breaks_halfway_leaves_a_mark_too(steam):
    steam.js("""blatant(true, true);
        const earn = Game.Earn;
        Game.Earn = amount => { earn(amount); throw new Error('on purpose'); };
        act('money_year'); Game.Earn = earn; blatant(false); 1""")
    assert steam.js("word(Game.WriteSave(1))") == MARK and steam.js("vault.steamHeld()")


@pytest.mark.parametrize("way", ["the cloud", "an export"])
def test_the_mark_travels_to_another_computer(steam, tmp_path, small_save, way):
    """There, nothing is known about the player but what is in the save."""
    marked = steam.js(CHEAT)
    assert steam.js("word(Game.WriteSave(1))") == MARK
    other = Steam(tmp_path / "other", marked if way == "the cloud" else small_save)
    try:
        if way == "the cloud":
            assert other.game.disk["save.cki"] and "gets no achievements" in " ".join(other.js("window.early || []"))
        else:
            other.bring_in(marked)
        assert other.js("Game.HasAchiev('Tiny cookie') && vault.steamHeld() && !Steam.allowSteamAchievs")
        assert tiny(other) not in other.heard() and other.js("word(Game.WriteSave(1))") == MARK
        assert other.game.errors == []
    finally:
        other.game.close()


def test_a_power_cut_right_after_cheating(steam):
    """The save file is on the drive at once, the browser's storage only seconds later."""
    before = steam.js("({ ...localStorage })")
    steam.js(CHEAT)
    steam.game.settle()
    steam.game.restart(storage=before)
    steam.ready()
    assert steam.js("Game.HasAchiev('Tiny cookie') && vault.steamHeld()") and tiny(steam) not in steam.heard()


def test_the_mark_survives_an_ascension_but_not_a_wipe(steam):
    steam.js(CHEAT)
    steam.js("Game.Ascend(1); Game.AscendTimer = Game.AscendDuration; run(2); Game.Reincarnate(1); run(2); 1")
    assert steam.js("Game.resets") > 2 and steam.js("word(Game.WriteSave(1))") == MARK and steam.js("vault.steamHeld()")
    steam.js("Game.HardReset(2); run(2); 1")
    assert steam.js("word(Game.WriteSave(1))") == "" and steam.js("Steam.allowSteamAchievs"), "a new game is a fair one"


def test_the_mark_goes_when_the_player_lets_steam_have_them(steam):
    steam.js(CHEAT)
    steam.js("vault.releaseSteam(true); 1")
    assert steam.js("word(Game.WriteSave(1))") == "" and steam.js("Steam.allowSteamAchievs")
    steam.js("Game.WriteSave(); 1")
    steam.game.settle()
    steam.restart()
    assert tiny(steam) in steam.heard(), "Steam hears about it at the next start"


@pytest.mark.parametrize("version", ["Steam", "web"])
def test_a_marked_save_is_a_normal_save_without_the_mod(steam, version):
    marked = steam.js(CHEAT)
    game = SteamGame(mods=[], disk={"save.cki": marked}) if version == "Steam" else RealGame(0, "x")
    try:
        if version == "web":
            assert game.js(f"Game.ImportSaveCode({json.dumps(marked)})") is True
        assert game.js("[Game.bakeryName, Game.HasAchiev('Tiny cookie'), Game.Objects.Farm.amount, Object.keys(Game.mods).length]") == ["Mine", 1, 108, 0]
        saved = game.js("b64_to_utf8(unescape(Game.WriteSave(1)).split('!END!')[0]).split('|')[9]")
        assert MARK + ";" in saved, "the game keeps it, so putting the mod back brings the hold back"
        assert "NaN" not in game.js("Game.WriteSave(2)")
        if version == "Steam":
            game.settle()
            number = game.js("Game.Achievements['Tiny cookie'].id")
            assert any(number in message["list"] for message in game.sent("get achievs")), "as the player is told: without the mod Steam gets them"
    finally:
        game.close()


def test_a_fair_save_is_not_marked_by_the_game_before_it(own):
    """The game keeps what mods have saved until something new comes, also when another save is loaded."""
    fair = own.js("Game.WriteSave(1)")
    own.js("want({}); act('money_year'); act('money_year'); part.stop(); 1")
    assert own.js("word(Game.WriteSave(1))") == MARK
    time.sleep(0.01)
    assert own.js(f"Game.ImportSaveCode({json.dumps(fair)})") and own.js("word(Game.WriteSave(1))") == ""
    own.js("vault.keep('Fair again'); 1")
    assert not own.points()[0]["cheated"]


def test_a_fair_import_on_steam_opens_it_again(steam, small_save):
    steam.js(CHEAT)
    steam.bring_in(small_save)
    assert steam.js("Steam.allowSteamAchievs") and steam.js("word(Game.WriteSave(1))") == ""


def test_changing_ones_mind_twice_brings_the_mark_back(steam):
    steam.js(CHEAT)
    assert steam.js("vault.releaseSteam(true); word(Game.WriteSave(1))") == ""
    assert steam.js("vault.releaseSteam(false); word(Game.WriteSave(1))") == MARK and steam.js("vault.steamHeld()")


def test_an_exported_copy_is_known_when_it_comes_back(steam):
    """It has no mark, because the copy never leaves one. But its date is from a time of cheating."""
    copy = steam.js("blatant(true); act('money_year'); Game.Win('Tiny cookie'); run(2); Game.WriteSave(1)")
    steam.js("blatant(false); 1")
    assert steam.js(f"word({json.dumps(copy)})") == "" and steam.js("Steam.allowSteamAchievs")
    steam.bring_in(copy)
    assert steam.js("Game.HasAchiev('Tiny cookie') && vault.steamHeld()") and tiny(steam) not in steam.heard()
    fair = next(p["id"] for p in steam.js("vault.list()") if not p["cheated"])
    assert steam.js(f"vault.restore('{fair}') && Steam.allowSteamAchievs")


@pytest.mark.parametrize("released", [False, True])
def test_going_back_counts_even_if_the_cloud_was_out_of_reach(steam, released):
    """The cheated save in the cloud has more cookies, so the game would take that one at the next start."""
    fair = steam.js("vault.keep('Fair')")
    steam.js(CHEAT)
    steam.js(f"vault.releaseSteam({json.dumps(released)}); 1")
    steam.game.settle()
    steam.game.desktop.cloud_on = False
    assert steam.js(f"vault.restore('{fair}')")
    steam.game.settle()
    steam.game.desktop.cloud_on = True
    steam.restart()
    until(lambda: not steam.js("Game.HasAchiev('Tiny cookie')"))
    assert steam.js("Steam.allowSteamAchievs && word(Game.WriteSave(1))") == "" and (tiny(steam) in steam.heard()) == released
    assert any("From Steam Cloud" in p["label"] and p["cheated"] for p in steam.js("vault.list()"))
    steam.game.settle()
    assert steam.game.cloud["save.txt"] == steam.game.disk["save.cki"]


STEPS = {
    "copy": "blatant(false); blatant(true)", "real": "blatant(false); blatant(true, true)", "off": "blatant(false)",
    "flip": "blatant(false); blatant(true); act('money_year'); blatant(false)",
    "money": "act('money_thousand')", "use": "blatantOn && want({ income: 100 })", "frames": "run(160)", "save": "Game.WriteSave()", "keep": "vault.keep('Kept')",
    "back": "(list => list.length && vault.restore(list[dice % list.length].id))(vault.list())",
    "import": "Game.LoadSave(Game.WriteSave(1))", "sleep": "Game.Timeout(); Game.Resume()",
    "win": "(list => Game.Win(list[dice % list.length].name))(Object.values(Game.Achievements).filter(me => !me.won && me.pool === 'normal'))",
}


class Bookkeeper:
    """Knows by itself what Steam may hear about: whatever was won in the real game while nobody had cheated in it."""

    def __init__(self, steam):
        self.steam, self.mode, self.using, self.cheated, self.points = steam, "off", False, False, {}
        self.saved = False  # whether the save on the drive is a cheated one
        self.fair = set()
        self.look()

    def look(self):
        if self.mode != "copy" and not self.cheated:
            self.fair |= set(self.steam.js("won()"))

    def play(self, name, dice):
        points, drive = self.steam.js("vault.list().map(p => p.id)"), self.steam.game.disk["save.cki"]
        self.look()
        self.steam.js(f"window.dice = {dice}; {STEPS[name]}; 1")
        from_copy = self.mode == "copy" and name in ("keep", "back")
        for new in set(self.steam.js("vault.list().map(p => p.id)")) - set(points):
            self.points[new] = from_copy or self.cheated
        if name in ("copy", "real", "off", "flip"):
            self.mode, self.using = {"flip": "off"}.get(name, name), False
        self.using |= name in ("use", "money") and self.mode != "off"  # playing for real without using anything is still fair
        if name == "back" and points and self.mode != "copy":
            self.cheated = self.points[points[dice % len(points)]]
        self.cheated |= self.mode == "real" and self.using
        self.steam.game.settle()
        if self.steam.game.disk["save.cki"] != drive:
            self.saved = self.cheated
        self.look()

    def restart(self):
        self.steam.restart()
        self.mode, self.using, self.cheated = "off", False, self.saved  # whatever wasn't saved is gone
        self.look()


@pytest.mark.parametrize("seed", os.environ.get("SEEDS", "1 2").split())
def test_nothing_cheated_reaches_steam_whatever_the_player_does(steam, seed):
    """Random play. SEEDS="3 4 5" tries others."""
    luck, keeper, done = random.Random(seed), Bookkeeper(steam), []
    for _ in range(4):
        for _ in range(14):
            done.append(luck.choice(list(STEPS)))
            keeper.play(done[-1], luck.randrange(1000))
            if luck.random() < 0.3:
                time.sleep(0.01)
        done.append("restart")
        keeper.restart()
        leaked = steam.heard() - keeper.fair
        assert not leaked, f"{leaked} after {done}"
    assert keeper.fair & steam.heard(), "and what was won fairly did get there"
